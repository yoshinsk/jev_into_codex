"""install.py — Codex に JEV スキルを配置し、共通指示を一度だけ追記する。"""

import os
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parent
NAME = "jev-into-codex"
SOURCE = ROOT / "skills" / NAME
FILES = ("SKILL.md", "agents/openai.yaml", "scripts/jev_decide.py", "tests/test_jev_decide.py")


def addition(original: bytes, fragment: str) -> bytes:
    """既存の節は利用者の編集を優先し、追加分だけ改行を合わせる。"""
    text = original.decode("utf-8-sig")
    if "\x00" in text:
        raise ValueError("AGENTS.md は UTF-8 で保存してください。")
    heading = fragment.splitlines()[0]
    if any(line.strip() == heading for line in text.splitlines()):
        return b""
    newline = "\r\n" if "\r\n" in text else "\n"
    normalized = text.replace("\r\n", "\n")
    gap = ""
    if normalized and not normalized.endswith("\n\n"):
        gap = "\n" if normalized.endswith("\n") else "\n\n"
    return (gap + fragment.rstrip() + "\n").replace("\n", newline).encode("utf-8")


def install(home: Path) -> None:
    """配置先を先に検査し、スキルの配置が成功してから指示を追加する。"""
    agents = home / "AGENTS.md"
    target = home / "skills" / NAME
    fragment = (ROOT / "docs/AGENTS.fragment.md").read_text(encoding="utf-8")
    if agents.is_symlink() or target.is_symlink():
        raise ValueError("AGENTS.md またはスキルの配置先がリンクです。実体を確認してください。")
    original = agents.read_bytes() if agents.exists() else b""
    extra = addition(original, fragment)
    if target.exists() and any(target.iterdir()):
        metadata = (target / "SKILL.md").read_text(encoding="utf-8-sig")
        if f"name: {NAME}" not in metadata.splitlines():
            raise ValueError(f"別のスキルが存在します: {target}")
    for relative in FILES:
        if (target / relative).resolve() != target.resolve() / relative:
            raise ValueError(f"リンク先への上書きを中止しました: {relative}")

    # 配布対象だけを用意し、キャッシュや利用者が追加したファイルには触れない。
    target.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target) as staging:
        for relative in FILES:
            dest = Path(staging) / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE / relative, dest)
        for relative in FILES:
            dest = target / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            (Path(staging) / relative).replace(dest)
    print(f"Installed: {target}")

    # 追記モードで既存バイト列と BOM を保持し、作業中の他の編集を検知する。
    if extra:
        with agents.open("a+b") as stream:
            stream.seek(0)
            if stream.read() != original:
                raise ValueError("AGENTS.md が変更されました。再実行してください。")
            stream.write(extra)
    print(f"{'Appended' if extra else 'Unchanged'}: {agents}")
    if (home / "AGENTS.override.md").is_file():
        print("Check AGENTS.override.md: non-empty overrides take precedence.", file=sys.stderr)


if __name__ == "__main__":
    try:
        install(Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve())
    except (OSError, ValueError) as error:
        sys.exit(f"Installation failed: {error}")
