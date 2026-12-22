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

    def run_install(self, success=True, uninstall=False):
        """リポジトリの外から実行し、終了状態も確認する。"""
        result = subprocess.run(
            [sys.executable, ROOT / "install.py", *(["--uninstall"] if uninstall else [])], cwd=self.home.parent,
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
        self.assertEqual(self.agents.read_bytes().count(RULES.encode()), 1)
        self.assertEqual(runner.read_bytes(), (ROOT / "skills/jev-into-codex/scripts/jev_decide.py").read_bytes())
        self.assertEqual((skill / "local.txt").read_bytes(), b"local")
        self.run_install(uninstall=True)
        self.run_install(uninstall=True)
        self.assertEqual(self.agents.read_bytes(), b"")
        self.assertFalse(runner.exists())
        self.assertEqual((skill / "local.txt").read_bytes(), b"local")

    def test_existing_instructions(self):
        """末尾改行なし、BOM、CRLF、手動追記済みの節を検証する。"""
        self.home.mkdir()
        for original in ["日本語", "\ufeff規則\r\n", "\ufeff", "line\n\n", "# custom\n" + RULES + "\n追記"]:
            self.agents.write_bytes(original.encode())
            self.run_install()
            self.run_install()
            data = self.agents.read_bytes()
            self.assertTrue(data.startswith(original.encode()))
            self.assertEqual(data.decode().replace("\r\n", "\n").count(RULES), 1)
            if RULES in original:
                self.assertEqual(data, original.encode())
            else:
                self.run_install(uninstall=True)
                self.assertEqual(self.agents.read_bytes(), original.encode())

    def test_later_edits_and_legacy(self):
        """追加後の別の指示や、旧版の直後にある独自の文章を残す。"""
        self.home.mkdir()
        self.agents.write_bytes(b"before")
        self.run_install()
        self.agents.write_bytes(self.agents.read_bytes().replace(b"before", b"edited") + b"after")
        self.run_install(uninstall=True)
        self.assertEqual(self.agents.read_bytes(), b"edited\nafter")
        self.agents.write_bytes(("\ufeff" + RULES.replace("\n", "\r\n") + "\r\n独自の指示").encode())
        self.run_install(uninstall=True)
        self.assertEqual(self.agents.read_bytes(), "\ufeff独自の指示".encode())

    def test_edited_block_stops_removal(self):
        """独自の指示が節内に混ざったら、スキルも設定も変更しない。"""
        self.run_install()
        edited = self.agents.read_bytes().replace(b"<!-- jev-into-codex:end", b"custom\n<!-- jev-into-codex:end")
        self.agents.write_bytes(edited)
        self.run_install(success=False, uninstall=True)
        self.assertEqual(self.agents.read_bytes(), edited)
        self.assertTrue((self.home / "skills/jev-into-codex/SKILL.md").is_file())

    def test_unknown_encoding(self):
        """文字コードを判定できないファイルは書き換えない。"""
        self.home.mkdir()
        self.agents.write_bytes(b"\xff\xfeA\x00")
        self.run_install(False)
        self.assertEqual(self.agents.read_bytes(), b"\xff\xfeA\x00")
