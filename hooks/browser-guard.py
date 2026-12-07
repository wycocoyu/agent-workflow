#!/usr/bin/env python3
"""Global PreToolUse guard blocking built-in Agent browsers in favor of Tabbit (tabbit-cli).

Supports both Antigravity (toolCall payload -> decision: deny/ask) and
Claude Code / Codex CLI (tool_name + tool_input payload -> hookSpecificOutput).
"""
from __future__ import annotations

import json
import os
import re
import sys

BLOCKED_TOOL_EXACT = frozenset({
    "browser",
    "browser_subagent",
})

BLOCKED_TOOL_RE = re.compile(
    r"^(?:mcp__claude-in-chrome__|"
    r"mcp__chrome-devtools__|mcp__playwright__|mcp__puppeteer__|"
    r"browser_(?:navigate|click|type|snapshot|screenshot|open|tabs|act))",
    re.IGNORECASE,
)

SUBAGENT_TOOLS = frozenset({"invoke_subagent", "Agent", "Task"})


def _extra_blocked_servers() -> tuple[str, ...]:
    raw = os.environ.get("BROWSER_GUARD_EXTRA_BLOCKED", "")
    return tuple(item.strip().lower() for item in raw.split(",") if item.strip())


def _is_blocked_browser_call(name: str, args: dict) -> str | None:
    if not name:
        return None
    low = name.lower()
    extras = _extra_blocked_servers()

    if low in BLOCKED_TOOL_EXACT or BLOCKED_TOOL_RE.match(name) or any(e in low for e in extras):
        return name

    if name in SUBAGENT_TOOLS:
        sub_type = str(
            args.get("TypeName")
            or args.get("subagent_type")
            or args.get("type")
            or ""
        ).strip().lower()
        if sub_type == "browser":
            return f"{name}(browser)"

    if low == "call_mcp_tool":
        server = str(args.get("ServerName") or "").lower()
        tool = str(args.get("ToolName") or "").lower()
        blocked_servers = ("claude-in-chrome", "chrome-devtools", "playwright", "puppeteer", *extras)
        if any(k in server for k in blocked_servers):
            return f"call_mcp_tool({server}/{tool})"

    return None


def _deny_reason(hit: str) -> str:
    return (
        f"全局规则禁止使用任何 Agent 内置浏览器或 Chrome 自动化（已拦截：{hit}）。"
        "所有网页浏览、点击交互与截图统一改用本机 Tabbit（~/.local/bin/tabbit-cli，配合 tabbit 技能）。"
    )


def evaluate(payload: dict) -> tuple[bool, dict | None]:
    """Return (is_agy, response_dict_or_none)."""
    if isinstance(payload.get("toolCall"), dict):
        tool = payload["toolCall"]
        name = str(tool.get("name") or "")
        args = tool.get("args") if isinstance(tool.get("args"), dict) else {}
        hit = _is_blocked_browser_call(name, args)
        if hit:
            return True, {"decision": "deny", "reason": _deny_reason(hit)}
        return True, {"decision": "ask"}

    name = str(payload.get("tool_name") or payload.get("toolName") or "")
    args = payload.get("tool_input") or payload.get("input") or {}
    if not isinstance(args, dict):
        args = {}
    hit = _is_blocked_browser_call(name, args)
    if hit:
        return False, {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": _deny_reason(hit),
            }
        }
    return False, None


def main() -> None:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        return
    if not isinstance(payload, dict):
        return
    _, resp = evaluate(payload)
    if resp is not None:
        print(json.dumps(resp, ensure_ascii=False))


if __name__ == "__main__":
    main()
