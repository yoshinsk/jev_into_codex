"""install.py — Codex の JEV スキルと共通指示を追加・削除する。"""

import argparse
import os
import re
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parent
NAME = "jev-into-codex"
SOURCE = ROOT / "skills" / NAME
FILES = ("SKILL.md", "agents/openai.yaml", "scripts/jev_decide.py", "tests/test_jev_decide.py")
BEGIN = "<!-- jev-into-codex:begin"
END = "<!-- jev-into-codex:end -->"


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
    # 追記前に補った改行の数を残し、削除時に既存の末尾改行と区別する。
    block = f"{BEGIN} gap={len(gap)} -->\n{fragment.rstrip()}\n{END}\n"
    return (gap + block).replace("\n", newline).encode("utf-8")


def remove_rules(original: bytes, fragment: str) -> bytes:
    """配布した本文だけを照合する。旧版では由来が不明な前後の空行を残す。"""
    text = original.decode("utf-8")
    body = r"\r?\n".join(re.escape(line) for line in fragment.rstrip().split("\n"))
    boundary = r"(?m)(?:\A\ufeff|^)"
    marked = BEGIN in text or END in text
    if marked:
        body = re.escape(BEGIN) + r" gap=(?P<gap>[012]) -->(?P<nl>\r?\n)" + body + r"\r?\n" + re.escape(END)
    matches = list(re.finditer(boundary + "(?P<block>" + body + r")(?:\r?\n|\Z)", text))
    if not matches and not marked and fragment.splitlines()[0] not in text:
        return original
    if len(matches) != 1 or (marked and (text.count(BEGIN) != 1 or text.count(END) != 1)):
        raise ValueError("JEV の節が編集済みか重複しています。削除せずに停止しました。")
    match = matches[0]
    prefix = text[:match.start("block")]
    suffix = text[match.end():]
    # 後から別の指示が続いた場合は、前後の行が連結しないよう区切りを保つ。
    if marked:
        gap = match["nl"] * int(match["gap"])
        if gap and prefix.endswith(gap):
            before = prefix[:-len(gap)]
            if not suffix or before.endswith("\n") or suffix.startswith(("\n", "\r\n")):
                prefix = before
            else:
                prefix = before + match["nl"]
    return (prefix + suffix).encode("utf-8")


def uninstall(home: Path) -> None:
    """共通指示と配布ファイルだけを削除し、独自ファイルや別のスキルを残す。"""
    agents = home / "AGENTS.md"
    target = home / "skills" / NAME
    if agents.is_symlink() or target.resolve() != target:
        raise ValueError("リンク先の削除を中止しました。")
    original = agents.read_bytes() if agents.exists() else b""
    updated = remove_rules(original, (ROOT / "docs/AGENTS.fragment.md").read_text(encoding="utf-8"))
    files = []
    for relative in FILES:
        path = target / relative
        if path.resolve() != path or path.is_symlink():
            raise ValueError(f"リンク先の削除を中止しました: {relative}")
        if path.exists():
            if path.read_text(encoding="utf-8") != (SOURCE / relative).read_text(encoding="utf-8"):
                raise ValueError(f"配布版と異なるため削除を中止しました: {relative}")
            files.append(path)

    # 元ファイルと同じディスクで書き込みを完了してから置き換える。
    if updated != original:
        with TemporaryDirectory(dir=home) as staging:
            temp = Path(staging) / agents.name
            temp.write_bytes(updated)
            shutil.copymode(agents, temp)
            if agents.read_bytes() != original:
                raise ValueError("AGENTS.md が変更されました。再実行してください。")
            temp.replace(agents)
    print(f"{'Removed rules' if updated != original else 'Unchanged'}: {agents}")
    for path in files:
        path.unlink()
    for folder in (target / "agents", target / "scripts", target / "tests", target):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    print(f"Removed {len(files)} files: {target}")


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uninstall", action="store_true", help="JEV スキルと共通指示を削除する")
    args = parser.parse_args()
    try:
        action = uninstall if args.uninstall else install
        action(Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve())
    except (OSError, ValueError) as error:
        sys.exit(f"{action.__name__} failed: {error}")
