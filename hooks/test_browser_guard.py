#!/usr/bin/env python3
"""Unit tests for hooks/browser-guard.py."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("browser-guard.py")
SPEC = importlib.util.spec_from_file_location("browser_guard", SCRIPT)
assert SPEC and SPEC.loader
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


class BrowserGuardTest(unittest.TestCase):
    def test_agy_blocks_browser_subagent(self) -> None:
        is_agy, resp = MOD.evaluate({
            "toolCall": {"name": "invoke_subagent", "args": {"TypeName": "browser", "Role": "Web", "Prompt": "open"}}
        })
        self.assertTrue(is_agy)
        self.assertEqual(resp["decision"], "deny")
        self.assertIn("Tabbit", resp["reason"])

    def test_agy_allows_scout_subagent(self) -> None:
        is_agy, resp = MOD.evaluate({
            "toolCall": {"name": "invoke_subagent", "args": {"TypeName": "scout", "Role": "Scout", "Prompt": "find"}}
        })
        self.assertTrue(is_agy)
        self.assertEqual(resp["decision"], "ask")

    def test_agy_blocks_mcp_playwright(self) -> None:
        _, resp = MOD.evaluate({
            "toolCall": {"name": "call_mcp_tool", "args": {"ServerName": "playwright", "ToolName": "navigate"}}
        })
        self.assertEqual(resp["decision"], "deny")

    def test_claude_codex_blocks_builtin_browser_tools(self) -> None:
        for tool_name in ("browser", "browser_subagent", "mcp__playwright__navigate", "mcp__claude-in-chrome__navigate"):
            is_agy, resp = MOD.evaluate({"hook_event_name": "PreToolUse", "tool_name": tool_name, "tool_input": {}})
            self.assertFalse(is_agy)
            self.assertIsNotNone(resp)
            self.assertEqual(resp["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertIn("tabbit-cli", resp["hookSpecificOutput"]["permissionDecisionReason"])

    def test_claude_codex_allows_bash_tabbit(self) -> None:
        is_agy, resp = MOD.evaluate({
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "tabbit-cli diagnose"},
        })
        self.assertFalse(is_agy)
        self.assertIsNone(resp)

    def test_cli_stdin_roundtrip(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=json.dumps({"tool_name": "browser", "tool_input": {"action": "open"}}),
            text=True,
            capture_output=True,
            check=True,
        )
        out = json.loads(proc.stdout)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
