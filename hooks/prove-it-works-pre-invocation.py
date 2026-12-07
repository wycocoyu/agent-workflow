#!/usr/bin/env python3
"""Prove-It-Works SessionStart & PreInvocation Hook for Antigravity (AGY).

- SessionStart (--event SessionStart): injects BASE_REMINDER once per session.
- PreInvocation (default): O(1) tail fast-path; stays completely silent unless the
  recent transcript tail contains code-write tool calls with unfixed lint_diff_guard slop.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prove_it_works_core as core  # noqa: E402 -- sibling hook module

BASE_REMINDER = (
    "[PROVE-IT-WORKS 铁律] "
    "1.先查后说（分析源码/结论前必先调只读工具）"
    "2.未在最终改码后实跑确定性命令并核对退出码 0（UI 改动含交互状态断言），禁宣称已修复或通过；无凭据仅报已就绪未验证。"
)
_TAIL_SCAN_BYTES = 131_072
_WRITE_MARKERS = (b'"edit_file"', b'"write_file"', b'apply_edits', b'"call_mcp_tool"')


def _tail_has_write_tool(transcript_path: str) -> bool:
    if not transcript_path:
        return False
    try:
        size = os.path.getsize(transcript_path)
        if size <= 0:
            return False
        with open(transcript_path, "rb") as handle:
            if size > _TAIL_SCAN_BYTES:
                handle.seek(size - _TAIL_SCAN_BYTES)
            chunk = handle.read()
        return any(marker in chunk for marker in _WRITE_MARKERS)
    except OSError:
        return False


def build_ephemeral_messages(payload: dict) -> list[dict]:
    transcript_path = core.resolve_transcript_path(payload)
    if not _tail_has_write_tool(transcript_path):
        return []
    advisory = core.collect_pre_invocation_lint_advisory(
        transcript_path, last_user_input=payload.get("lastUserInput", "")
    )
    return [{"ephemeralMessage": advisory}] if advisory else []


def main(argv: list[str] | None = None) -> None:
    args = argv if argv is not None else sys.argv[1:]
    is_session_start = "--event" in args and "SessionStart" in args
    try:
        raw_input = sys.stdin.read()
        payload = json.loads(raw_input) if raw_input.strip() else {}
    except Exception:
        payload = {}

    if is_session_start or payload.get("hookEventName") == "SessionStart":
        output = {"injectSteps": [{"systemMessage": {"systemMessage": BASE_REMINDER}}]}
    else:
        msgs = build_ephemeral_messages(payload)
        output = {"injectSteps": msgs, "terminationBehavior": ""} if msgs else {}
    sys.stdout.write(json.dumps(output, ensure_ascii=False))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
