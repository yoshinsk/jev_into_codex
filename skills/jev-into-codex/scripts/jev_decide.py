#!/usr/bin/env python3
"""skills/jev-into-codex/scripts/jev_decide.py

Jev の System One API を安全に呼び、型付きの応答だけを標準出力へ返す。
入力や API キーは記録しない。キーの未設定、通信障害、応答の不整合、
機密情報の可能性がある入力を検出した場合は、呼び出し元に理由を JSON で返す。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


API_URL = "https://api.typesafe.ai/v1/systemone"
DEFAULT_MODEL = "jev-latest"
MAX_REQUEST_BYTES = 100_000
RETRYABLE_STATUSES = {429, 529}
SENSITIVE_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:gh[pousr]|sk|rk)_[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(
        r"(?i)\b(?:api[_ -]?key|password|passwd|secret|access[_ -]?token|authorization)\b"
        r"\s*(?:[:=]|is)\s*[^\s,]+"
    ),
)
SENSITIVE_FIELD_NAMES = {
    "api_key",
    "apikey",
    "password",
    "passwd",
    "secret",
    "access_token",
    "accesstoken",
    "authorization",
}


def emit(payload: dict[str, Any]) -> None:
    """標準出力を一つの JSON オブジェクトに固定して、後続処理の解析を安定させる。"""

    print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))


def is_json_value(value: Any) -> bool:
    """Python の JSON デコード結果だけを API へ渡せるよう、再帰的に確認する。"""

    if value is None or isinstance(value, (int, float, bool)):
        return True
    if isinstance(value, str):
        return not any("\ud800" <= character <= "\udfff" for character in value)
    if isinstance(value, list):
        return all(is_json_value(item) for item in value)
    if isinstance(value, dict):
        return all(isinstance(key, str) and is_json_value(item) for key, item in value.items())
    return False


def is_number(value: Any) -> bool:
    """bool を数値として受け入れず、確率・確信度の範囲確認に使う。"""

    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_token_count(value: Any) -> bool:
    """API の usage に含まれる、0 以上の整数トークン数だけを受け入れる。"""

    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def validate_question(question_id: str, question: Any) -> str | None:
    """公式 API の Choice・Score・Noul の必須形状を、送信前に局所検証する。"""

    if not isinstance(question, dict):
        return f"question '{question_id}' must be an object"

    question_type = question.get("type")
    instructions = question.get("instructions")
    if question_type not in {"choice", "score", "noul"}:
        return f"question '{question_id}' has an unsupported type"
    if not isinstance(instructions, (str, list, dict)) or not is_json_value(instructions):
        return f"question '{question_id}' must include JSON instructions"

    criteria = question.get("criteria")
    if question_type == "choice":
        if not isinstance(criteria, dict) or not 1 <= len(criteria) <= 255:
            return f"choice '{question_id}' needs 1 to 255 criteria"
        if not all(isinstance(key, str) and is_json_value(value) for key, value in criteria.items()):
            return f"choice '{question_id}' has invalid criteria"
    elif question_type == "score":
        if not isinstance(criteria, list) or not 2 <= len(criteria) <= 10:
            return f"score '{question_id}' needs 2 to 10 ordered criteria"
        if not all(is_json_value(value) for value in criteria):
            return f"score '{question_id}' has invalid criteria"
    elif criteria is not None and (not isinstance(criteria, dict) or not is_json_value(criteria)):
        return f"noul '{question_id}' criteria must be an object when present"

    return None


def validate_request(payload: Any) -> tuple[dict[str, Any] | None, str | None]:
    """入力を API が受け取る形式に整え、質問の形式を送信前に確認する。"""

    if not isinstance(payload, dict):
        return None, "request must be a JSON object"

    state = payload.get("state")
    questions = payload.get("questions")
    model = payload.get("model", DEFAULT_MODEL)
    if not isinstance(state, (str, list, dict)) or not is_json_value(state):
        return None, "state must be a JSON string, array, or object"
    if not isinstance(questions, dict) or not questions:
        return None, "questions must be a non-empty object"
    if not isinstance(model, str) or not model.strip():
        return None, "model must be a non-empty string"

    for question_id, question in questions.items():
        if not isinstance(question_id, str) or not question_id:
            return None, "every question id must be a non-empty string"
        problem = validate_question(question_id, question)
        if problem:
            return None, problem

    request = {"state": state, "model": model, "questions": questions}
    encoded = json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_REQUEST_BYTES:
        return None, f"request exceeds the {MAX_REQUEST_BYTES}-byte safety limit"
    return request, None


def contains_sensitive_input(request: dict[str, Any]) -> bool:
    """既知の資格情報形式を検出し、外部 API 送信前に保守的に停止する。"""

    def has_sensitive_field(value: Any) -> bool:
        """JSON のキーと値をたどり、資格情報を示す非空のフィールドを検出する。"""

        if isinstance(value, dict):
            for key, nested_value in value.items():
                normalized_key = re.sub(r"[ -]", "_", key.lower())
                if normalized_key in SENSITIVE_FIELD_NAMES and nested_value not in (None, ""):
                    return True
                if has_sensitive_field(nested_value):
                    return True
        elif isinstance(value, list):
            return any(has_sensitive_field(item) for item in value)
        return False

    inspectable = {"state": request["state"], "questions": request["questions"]}
    if has_sensitive_field(inspectable):
        return True
    inspected = json.dumps(
        inspectable,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return any(pattern.search(inspected) for pattern in SENSITIVE_PATTERNS)


def validate_probability_map(probabilities: Any, expected_keys: set[str]) -> bool:
    """API 応答の確率分布が候補を過不足なく覆い、合計がおおむね 1 かを確認する。"""

    if not isinstance(probabilities, dict) or set(probabilities) != expected_keys:
        return False
    if not all(isinstance(key, str) and is_number(value) and 0 <= value <= 1 for key, value in probabilities.items()):
        return False
    return abs(sum(float(value) for value in probabilities.values()) - 1.0) <= 0.001


def validate_choice_answer(question_id: str, question: dict[str, Any], answer: dict[str, Any]) -> str | None:
    """候補ごとの確率を確認し、選ばれた候補の確率が最大かを調べる。"""

    expected = set(question["criteria"])
    probabilities = answer.get("probabilities")
    selected = answer.get("choice")
    if selected not in expected or not validate_probability_map(probabilities, expected):
        return f"choice '{question_id}' has invalid options or probabilities"
    if float(probabilities[selected]) + 0.001 < max(float(value) for value in probabilities.values()):
        return f"choice '{question_id}' is not the highest-probability option"
    return None


def validate_score_answer(question_id: str, question: dict[str, Any], answer: dict[str, Any]) -> str | None:
    """評価の段階と確率の対応を確認し、加重平均と採点結果を照合する。"""

    expected = {str(index) for index in range(len(question["criteria"]))}
    score = answer.get("score")
    legend = answer.get("legend")
    probabilities = answer.get("probabilities")
    if not is_number(score) or not 0 <= score <= len(expected) - 1:
        return f"score '{question_id}' is not numeric"
    if not isinstance(legend, dict) or set(legend) != expected or not all(
        isinstance(level, str) and isinstance(description, str)
        for level, description in legend.items()
    ):
        return f"score '{question_id}' has invalid legend"
    if not validate_probability_map(probabilities, expected):
        return f"score '{question_id}' has invalid probabilities"
    weighted_score = sum(int(level) * float(probability) for level, probability in probabilities.items())
    if abs(float(score) - weighted_score) > 0.01:
        return f"score '{question_id}' does not match its probability-weighted value"
    return None


def validate_response(request: dict[str, Any], response: Any) -> str | None:
    """応答全体を確認した後、質問の順に回答を検証し、最初のエラーを返す。"""

    if not isinstance(response, dict) or not isinstance(response.get("model"), str):
        return "response is missing model metadata"
    usage = response.get("usage")
    if not isinstance(usage, dict) or not all(
        is_token_count(usage.get(name)) for name in ("input_tokens", "output_tokens")
    ):
        return "response has invalid usage metadata"
    answers = response.get("answers")
    if not isinstance(answers, dict) or set(answers) != set(request["questions"]):
        return "response answer ids do not match request question ids"

    for question_id, question in request["questions"].items():
        answer = answers[question_id]
        if not isinstance(answer, dict) or answer.get("type") != question["type"]:
            return f"response type does not match question '{question_id}'"

        question_type = question["type"]
        if question_type == "noul":
            if not is_number(answer.get("noul")) or not 0 <= answer["noul"] <= 1:
                return f"noul '{question_id}' is outside the probability range"
            continue

        confidence = answer.get("confidence")
        if not is_number(confidence) or not 0 <= confidence <= 1:
            return f"{question_type} '{question_id}' has invalid confidence"

        if question_type == "choice":
            problem = validate_choice_answer(question_id, question, answer)
        else:
            problem = validate_score_answer(question_id, question, answer)
        if problem:
            return problem

    return None


def call_api(request_payload: dict[str, Any], api_key: str, timeout: float, retries: int) -> tuple[dict[str, Any] | None, str | None]:
    """429 と 529 の場合だけ待ち時間を倍にしながら再試行し、その他のエラーはすぐに返す。"""

    body = json.dumps(request_payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    for attempt in range(retries + 1):
        request = Request(
            os.environ.get("TYPESAFE_API_URL", API_URL),
            data=body,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
                return payload, None
        except HTTPError as error:
            if error.code in RETRYABLE_STATUSES and attempt < retries:
                time.sleep(0.5 * (2**attempt))
                continue
            return None, f"http_{error.code}"
        except (URLError, TimeoutError, json.JSONDecodeError):
            return None, "network_or_response_error"

    return None, "retry_exhausted"


def read_input(input_path: str | None) -> Any:
    """標準入力または UTF-8 JSON ファイルを読み、内容はエラー表示へ再掲しない。

    Windows PowerShell が外部プロセスへのパイプを CP932 で書く環境があるため、
    標準入力だけは UTF-8 を優先し、失敗時に CP932 を後方互換として試す。
    """

    if input_path:
        source = Path(input_path).read_text(encoding="utf-8")
    else:
        raw = sys.stdin.buffer.read()
        try:
            source = raw.decode("utf-8")
        except UnicodeDecodeError:
            source = raw.decode("cp932")
    return json.loads(source)


def record_execution(start: float, request: dict[str, Any], status: str, model: str = "") -> None:
    """判断の内容や任意の識別子を残さず、実行単位で集計用の記録を追記する。"""

    # 外部から受け取るモデル名はバージョン番号と既知の別名に限定する。
    name = model or request.get("model", DEFAULT_MODEL)
    entry = {
        "utc": datetime.now(timezone.utc).isoformat(),
        "types": sorted({q["type"] for q in request.get("questions", {}).values()}),
        "model": name if re.fullmatch(r"jev-(?:latest|preview|[0-9]{1,4}(?:\.[0-9]{1,4}){2})", name) else "other",
        "elapsed_ms": round((time.monotonic() - start) * 1000),
        "status": status,
    }
    try:
        directory = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "logs"
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = directory / "jev-into-codex.jsonl"
        # 1 行をまとめて追記し、記録の失敗で API の結果を失わないようにする。
        with open(path, "ab", opener=lambda p, flags: os.open(p, flags, 0o600)) as log:
            log.write((json.dumps(entry) + "\n").encode("ascii"))
    except OSError:
        print("JEV execution log unavailable", file=sys.stderr)


def main() -> int:
    """入力を確認し、通常の実行時は API の応答も検証して結果を JSON で返す。"""

    parser = argparse.ArgumentParser(description="Call Jev with a validated structured-decision request.")
    parser.add_argument("--input", help="UTF-8 JSON request file; omit to read stdin")
    parser.add_argument("--dry-run", action="store_true", help="Validate without calling the TypeSafe API")
    parser.add_argument("--timeout", type=float, default=10.0, help="HTTP timeout in seconds (1-30)")
    parser.add_argument("--retries", type=int, default=2, help="Retries for HTTP 429/529 only (0-3)")
    args = parser.parse_args()
    start = time.monotonic()

    def finish(result: dict[str, Any]) -> None:
        """検証だけの実行も区別できるよう、結果の状態を記録してから返す。"""

        record_execution(start, request_payload or {}, result["status"], result.get("model", ""))
        emit(result)

    request_payload = None

    if not 1 <= args.timeout <= 30 or not 0 <= args.retries <= 3:
        finish({"status": "invalid_input", "reason": "timeout must be 1-30 and retries must be 0-3"})
        return 2

    try:
        raw_request = read_input(args.input)
    except (OSError, UnicodeError, json.JSONDecodeError):
        finish({"status": "invalid_input", "reason": "request must be readable UTF-8 JSON"})
        return 2

    request_payload, problem = validate_request(raw_request)
    if problem:
        finish({"status": "invalid_input", "reason": problem})
        return 2
    assert request_payload is not None

    if contains_sensitive_input(request_payload):
        finish({"status": "blocked_sensitive", "reason": "sensitive_input_detected"})
        return 0

    if args.dry_run:
        finish(
            {
                "status": "dry_run",
                "model": request_payload["model"],
                "question_ids": list(request_payload["questions"]),
            }
        )
        return 0

    api_key = os.environ.get("TYPESAFE_API_KEY")
    if not api_key:
        finish({"status": "unavailable", "reason": "missing_typesafe_api_key"})
        return 0

    response, failure = call_api(request_payload, api_key, args.timeout, args.retries)
    if failure:
        finish({"status": "unavailable", "reason": failure})
        return 0

    response_problem = validate_response(request_payload, response)
    if response_problem:
        finish({"status": "invalid_response", "reason": response_problem})
        return 0

    finish({"status": "ok", "model": response["model"], "answers": response["answers"], "usage": response.get("usage")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
