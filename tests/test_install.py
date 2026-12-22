"""tests/test_install.py — 一時的な CODEX_HOME に対して配布用コマンドを検証する。"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RULES = (ROOT / "docs/AGENTS.fragment.md").read_text(encoding="utf-8").rstrip()


class InstallTests(unittest.TestCase):
    def setUp(self):
        """実際のユーザー設定から隔離し、空白を含む配置先を使う。"""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "codex home"
        self.agents = self.home / "AGENTS.md"

    def run_install(self, success=True):
        """リポジトリの外から実行し、終了状態も確認する。"""
        result = subprocess.run(
            [sys.executable, ROOT / "install.py"], cwd=self.home.parent,
            env={**os.environ, "CODEX_HOME": str(self.home)}, capture_output=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)

    def test_new_install_and_update(self):
        """初回に実行器を配置し、更新時に指示や独自ファイルを増減させない。"""
        self.run_install()
        skill = self.home / "skills/jev-into-codex"
        runner = skill / "scripts/jev_decide.py"
        runner.write_bytes(b"old")
        (skill / "local.txt").write_bytes(b"local")
        self.run_install()
        self.assertEqual(self.agents.read_bytes(), (RULES + "\n").encode())
        self.assertEqual(runner.read_bytes(), (ROOT / "skills/jev-into-codex/scripts/jev_decide.py").read_bytes())
        self.assertEqual((skill / "local.txt").read_bytes(), b"local")

    def test_existing_instructions(self):
        """末尾改行なし、BOM、CRLF、手動追記済みの節を検証する。"""
        self.home.mkdir()
        for original, expected in [
            ("日本語", "日本語\n\n" + RULES + "\n"),
            ("\ufeff規則\r\n", "\ufeff規則\r\n\r\n" + RULES.replace("\n", "\r\n") + "\r\n"),
            ("# custom\n" + RULES + "\n追記", None),
        ]:
            self.agents.write_bytes(original.encode())
            self.run_install()
            self.run_install()
            self.assertEqual(self.agents.read_bytes(), (expected or original).encode())

    def test_unknown_encoding(self):
        """文字コードを判定できないファイルは書き換えない。"""
        self.home.mkdir()
        self.agents.write_bytes(b"\xff\xfeA\x00")
        self.run_install(False)
        self.assertEqual(self.agents.read_bytes(), b"\xff\xfeA\x00")
