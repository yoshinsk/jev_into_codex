"""skills/jev-into-codex/tests/test_jev_decide.py

Jev 実行器の局所安全ゲートと API 応答契約を、ネットワーク接続なしで検証する。
"""

from __future__ import annotations

import importlib.util
import unittest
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
    },
}


class JevDecideContractTests(unittest.TestCase):
    """外部 API に依存しない契約と fail-open の分岐を確認する。"""

    def test_accepts_a_valid_choice_and_noul_response(self) -> None:
        """候補・確率・確信度が整合した応答だけを受け入れる。"""

        response = {
            "model": "jev-1.13.0",
            "answers": {
                "route": {
                    "type": "choice",
                    "choice": "platform",
                    "confidence": 0.8,
                    "probabilities": {"platform": 0.9, "support": 0.1, "other": 0.0},
                },
                "urgent": {"type": "noul", "noul": 0.95},
            },
        }

        self.assertIsNone(jev_decide.validate_response(REQUEST, response))

    def test_rejects_a_choice_that_is_not_the_probability_maximum(self) -> None:
        """API 契約に反する選択を通常の判断へ流入させない。"""

        response = {
            "model": "jev-1.13.0",
            "answers": {
                "route": {
                    "type": "choice",
                    "choice": "support",
                    "confidence": 0.8,
                    "probabilities": {"platform": 0.9, "support": 0.1, "other": 0.0},
                },
                "urgent": {"type": "noul", "noul": 0.95},
            },
        }

        self.assertIn("highest-probability", jev_decide.validate_response(REQUEST, response) or "")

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
