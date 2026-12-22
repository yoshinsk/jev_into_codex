"""skills/jev-into-codex/tests/test_jev_decide.py

外部に接続せずに、送信前の機密情報の検出と Jev の応答の検証をテストする。
"""

from __future__ import annotations

import importlib.util
import io
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "jev_decide.py"
SPEC = importlib.util.spec_from_file_location("jev_decide", SCRIPT_PATH)
assert SPEC and SPEC.loader
jev_decide = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(jev_decide)


REQUEST = {
    "state": {"message": "The service is slow and customers cannot sign in."},
    "model": "jev-latest",
    "questions": {
        "route": {
            "type": "choice",
            "instructions": "Which team should investigate this incident?",
            "criteria": {
                "platform": "Availability and sign-in failures",
                "support": "General customer questions",
                "other": "None of the listed teams fit",
            },
        },
        "urgent": {
            "type": "noul",
            "instructions": "Does the message state an urgent service incident?",
        },
        "severity": {
            "type": "score",
            "instructions": "How severe is the user impact?",
            "criteria": ["No impact", "Limited impact", "Users are blocked"],
        },
    },
}


class JevDecideContractTests(unittest.TestCase):
    """API の仕様に合う応答と、採用しない応答を区別できるか確認する。"""

    def test_default_and_explicit_models(self) -> None:
        """モデルを省略すると安定版を選び、指定した場合はその値を保つ。"""

        payload = {"state": REQUEST["state"], "questions": REQUEST["questions"]}
        for model in (None, "jev-preview", "jev-1.16.0"):
            with self.subTest(model=model):
                request, error = jev_decide.validate_request(
                    payload if model is None else {**payload, "model": model}
                )
                self.assertIsNone(error)
                self.assertEqual(request["model"], model or "jev-latest")

    def test_fractional_score_and_validation_order(self) -> None:
        """小数の加重平均を受け入れ、複数の誤りがあれば最初の質問のエラーを返す。"""

        response = self.valid_response()
        answers = response["answers"]
        answers["severity"].update(score=1.25, probabilities={"0": 0, "1": 0.75, "2": 0.25})
        self.assertIsNone(jev_decide.validate_response(REQUEST, response))
        answers["urgent"]["noul"] = 1.1
        answers["severity"]["confidence"] = -1
        self.assertEqual(jev_decide.validate_response(REQUEST, response),
                         "noul 'urgent' is outside the probability range")

    def valid_response(self) -> dict:
        """全質問型と必須メタデータを満たす API 応答の基準値を作る。"""

        return {
            "model": "jev-1.14.0",
            "answers": {
                "route": {
                    "type": "choice",
                    "choice": "platform",
                    "confidence": 0.8,
                    "probabilities": {"platform": 0.9, "support": 0.1, "other": 0.0},
                },
                "urgent": {"type": "noul", "noul": 0.95},
                "severity": {
                    "type": "score",
                    "score": 1.0,
                    "confidence": 0.8,
                    "legend": {"0": "No impact", "1": "Limited impact", "2": "Users are blocked"},
                    "probabilities": {"0": 0.1, "1": 0.8, "2": 0.1},
                },
            },
            "usage": {"input_tokens": 120, "output_tokens": 30},
        }

    def test_accepts_a_complete_typed_response(self) -> None:
        """全型、usage、Score の対応表と確率加重値が整合した応答を受け入れる。"""

        response = self.valid_response()
        self.assertIsNone(jev_decide.validate_response(REQUEST, response))

    def test_rejects_a_choice_that_is_not_the_probability_maximum(self) -> None:
        """API 契約に反する選択を通常の判断へ流入させない。"""

        response = self.valid_response()
        response["answers"]["route"]["choice"] = "support"

        self.assertIn("highest-probability", jev_decide.validate_response(REQUEST, response) or "")

    def test_rejects_a_score_without_its_required_legend(self) -> None:
        """Score の水準との対応が欠ける応答を採用しない。"""

        response = self.valid_response()
        del response["answers"]["severity"]["legend"]

        self.assertIn("invalid legend", jev_decide.validate_response(REQUEST, response) or "")

    def test_rejects_a_score_that_disagrees_with_its_probability_map(self) -> None:
        """確率加重値と異なる Score を通常の判断へ流入させない。"""

        response = self.valid_response()
        response["answers"]["severity"]["score"] = 0.0

        self.assertIn("probability-weighted", jev_decide.validate_response(REQUEST, response) or "")

    def test_rejects_a_response_without_required_usage(self) -> None:
        """応答の必須利用量メタデータがない場合は fail-open にする。"""

        response = self.valid_response()
        del response["usage"]

        self.assertIn("usage", jev_decide.validate_response(REQUEST, response) or "")

    def test_blocks_recognizable_credentials_before_network_use(self) -> None:
        """検出できる API キーを含む状態は送信しない。"""

        request, problem = jev_decide.validate_request(
            {
                **REQUEST,
                "state": {"password": "example-only-password"},
            }
        )

        self.assertIsNone(problem)
        self.assertIsNotNone(request)
        self.assertTrue(jev_decide.contains_sensitive_input(request))

    def test_execution_log_excludes_content_and_distinguishes_skips(self) -> None:
        """複数の質問を一度だけ送り、送信しなかった場合も本文なしで区別する。"""

        payload = {**REQUEST, "model": "private-model-name"}
        with tempfile.TemporaryDirectory() as directory, (
            patch.dict(jev_decide.os.environ, {"CODEX_HOME": directory, "TYPESAFE_API_KEY": "test-only"})
        ), patch.object(jev_decide, "call_api", return_value=(self.valid_response(), None)) as api:
            for args, data in [([], payload), (["--dry-run"], payload),
                               ([], {**payload, "state": {"password": "example-only"}})]:
                with patch("sys.argv", ["jev", *args]), patch("sys.stdout", new_callable=io.StringIO), patch.object(
                    jev_decide, "read_input", return_value=data
                ):
                    self.assertEqual(jev_decide.main(), 0)
            api.assert_called_once()
            lines = (Path(directory) / "logs/jev-into-codex.jsonl").read_text().splitlines()
            rows = [json.loads(line) for line in lines]
            self.assertEqual([row["status"] for row in rows], ["ok", "dry_run", "blocked_sensitive"])
            self.assertEqual([row["model"] for row in rows], ["jev-1.14.0", "other", "other"])
            for row in rows:
                self.assertEqual(set(row), {"utc", "elapsed_ms", "types", "model", "status"})
                self.assertEqual(row["types"], ["choice", "noul", "score"])

    def test_declares_implicit_coding_agent_activation(self) -> None:
        """Codex が発見時に暗黙起動条件を受け取れるパッケージ構成を保つ。"""

        skill_root = SCRIPT_PATH.parents[1]
        skill_metadata = (skill_root / "SKILL.md").read_text(encoding="utf-8")
        agent_metadata = (skill_root / "agents" / "openai.yaml").read_text(encoding="utf-8")

        self.assertIn("without waiting for an explicit $jev-into-codex mention", skill_metadata)
        self.assertIn('products:\n    - "CODEX"', agent_metadata)
        self.assertIn("allow_implicit_invocation: true", agent_metadata)
