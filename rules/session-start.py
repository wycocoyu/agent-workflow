#!/usr/bin/env python3
"""Inject resident Team Rules from the repository, without a network service."""
from __future__ import annotations
import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path


NAMES = {
    "codex": "Codex",
    "claude": "Claude",
    "zcode": "Zcode",
    "qoder": "Qoder",
    "cursor": "Cursor",
    "opencode": "OpenCode",
}
ACTION_PREFIXES = ("二、", "三、", "八、")
AGY_RESIDENT_PATH = Path.home() / ".gemini/config/rules/team-resident.md"
AGY_RESIDENT_HEADER = (
    "---\n"
    "trigger: always_on\n"
    "description: Team Rules AGY 常驻子集（由 rules/session-start.py 从 team-rules.md 单一信源生成）\n"
    "---\n\n"
)
AGY_RESIDENT_NOTE_TMPL = "> 本文件由 rules/session-start.py 从 {rules_path} 生成（AGY 常驻子集，跳过按需章节）。只写当前有效规则，不堆历史。"
AGY_RESIDENT_FOOTER_TMPL = "\n\n> 按需章节（二、分支与 Worktree｜三、留痕与双语｜八、复用与精简）触发对应动作时读取 {rules_path}。\n"


def _resident_parts(rules_path: Path) -> list[str]:
    text = rules_path.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError("Team Rules file is empty")
    parts = re.split(r"\n(?=## )", text)
    return [part for part in parts if not part.startswith("## ") or not part[3:].startswith(ACTION_PREFIXES)]


def render(rules_path: Path | str, terminal: str) -> str:
    resident = _resident_parts(Path(rules_path))
    return (
        f"你是 {NAMES[terminal]}（Terminal）\n\n"
        "=== Team Rules · 常驻组（每轮生效）===\n"
        + "\n".join(resident)
        + f"\n\nTeam Rules 唯一正文：{rules_path}\n"
        "按需章节触发对应动作时直接读取上述仓库文件。\n"
    )


def render_agy_resident(rules_path: Path) -> str:
    resolved = rules_path.resolve()
    body = "\n".join(_resident_parts(rules_path)).rstrip()
    body = re.sub(
        r"^> 本文件是.*$",
        AGY_RESIDENT_NOTE_TMPL.format(rules_path=resolved),
        body,
        count=1,
        flags=re.M,
    )
    return AGY_RESIDENT_HEADER + body + AGY_RESIDENT_FOOTER_TMPL.format(rules_path=resolved)


def _write_atomic(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".team-resident-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(tmp_name, target)
    except BaseException:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("terminal", nargs="?", choices=sorted(NAMES))
    parser.add_argument("--sync-agy-resident", action="store_true", help="Write AGY team-resident.md from team-rules.md")
    parser.add_argument("--check-agy-resident", action="store_true", help="Check whether AGY team-resident.md matches team-rules.md")
    parser.add_argument("--agy-out", type=Path, default=AGY_RESIDENT_PATH, help="Target path for AGY team-resident.md")
    args = parser.parse_args()

    if args.sync_agy_resident and args.check_agy_resident:
        parser.error("--sync-agy-resident and --check-agy-resident cannot be used together")

    rules_path = Path(__file__).resolve().with_name("team-rules.md")

    if args.sync_agy_resident or args.check_agy_resident:
        try:
            expected = render_agy_resident(rules_path)
        except (OSError, ValueError) as error:
            print(f"Team Rules local load failed: {error}", file=sys.stderr)
            return 1
        if args.sync_agy_resident:
            _write_atomic(args.agy_out, expected)
            return 0
        if not args.agy_out.exists() or args.agy_out.read_text(encoding="utf-8") != expected:
            print(f"AGY team-resident mismatch: {args.agy_out} differs from {rules_path}", file=sys.stderr)
            return 1
        return 0

    if not args.terminal:
        parser.error("terminal is required unless --sync-agy-resident or --check-agy-resident is specified")

    if not sys.stdin.isatty():
        sys.stdin.read()
    try:
        context = render(rules_path, args.terminal)
    except (OSError, ValueError) as error:
        print(f"Team Rules local load failed: {error}", file=sys.stderr)
        return 1
    if args.terminal == "cursor":
        output = {
            "additional_context": context,
            "additionalContext": context,
            "hookSpecificOutput": {"hookEventName": "sessionStart", "additionalContext": context},
        }
    else:
        output = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}
    print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
