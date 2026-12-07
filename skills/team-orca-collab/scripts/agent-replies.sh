#!/usr/bin/env python3
"""Fetch recent conversation turns from AGY, Claude Code (following continued-in chains), Herdr (tN), or Orca terminals.

Usage:
  agent-replies.sh [N] -s <session_id_or_tN_or_term_handle> [-a]
"""

import argparse
import json
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from collab_common import (
    HERDR_ADDR_RE,
    collect_claude_entries,
    collect_opencode_entries,
    get_opencode_session_meta,
    hc_get,
    hc_read_screen,
    is_herdr_opencode_terminal,
    normalize_herdr_handle,
    resolve_claude_jsonl_chain,
    resolve_herdr_claude_chain_and_entries,
    resolve_herdr_opencode_session_and_entries,
)


def read_agy_transcript(cid, limit, assistant_only):
    path = os.path.expanduser(f"~/.gemini/antigravity/brain/{cid}/.system_generated/logs/transcript.jsonl")
    if not os.path.isfile(path):
        return False
    entries = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            t = obj.get("type")
            if assistant_only and t != "PLANNER_RESPONSE":
                continue
            if t in ("USER_INPUT", "PLANNER_RESPONSE"):
                content = (obj.get("content") or "").strip()
                if content:
                    entries.append((t, obj.get("step_index"), content))
    for role, idx, content in entries[-limit:]:
        print(f"=== [AGY {cid} | step {idx} | {role}] ===")
        print(content[:3000])
        print()
    return True


def _print_claude_entries(chain, entries, limit):
    if len(chain) > 1:
        chain_str = " -> ".join(s for s, _ in chain)
        print(f"=== [Claude Session Chain: {chain_str}] ===\n")
    for fname, role, text in entries[-limit:]:
        print(f"=== [Claude {fname} | {role}] ===")
        print(text[:3000])
        print()


def read_claude_jsonl(sid, limit, assistant_only, include_tools=False):
    chain = resolve_claude_jsonl_chain(sid)
    if not chain:
        return False
    entries = collect_claude_entries(chain, assistant_only=assistant_only, include_tools=include_tools)
    _print_claude_entries(chain, entries, limit)
    return True


def _print_opencode_entries(meta, entries, limit):
    print(f"=== [OpenCode {meta['id']} | {meta.get('title') or ''}] ===\n")
    for _, role, text in entries[-limit:]:
        print(f"--- [{role}] ---")
        print(text[:3000])
        print()


def read_herdr_terminal(handle, limit, assistant_only, include_tools=False):
    if not HERDR_ADDR_RE.match(handle.strip()):
        return False
    addr = normalize_herdr_handle(handle)
    info = hc_get(addr)
    visible_screen = hc_read_screen(addr, lines=0)
    if info is None and not visible_screen:
        return False

    print(f"=== [Herdr Terminal {addr}] ===")
    screen_text = visible_screen
    prefer_opencode = is_herdr_opencode_terminal(info)

    if prefer_opencode:
        meta, oc_entries = resolve_herdr_opencode_session_and_entries(
            info, visible_screen, assistant_only=assistant_only, include_tools=include_tools, allow_screen_fallback=True
        )
        if not meta:
            hist_screen = hc_read_screen(addr, lines=120)
            if hist_screen:
                screen_text = hist_screen
                meta, oc_entries = resolve_herdr_opencode_session_and_entries(
                    info, screen_text, assistant_only=assistant_only, include_tools=include_tools, allow_screen_fallback=True
                )
        if meta:
            print(f"Detected OpenCode Session ID: {meta['id']}\n")
            if oc_entries:
                _print_opencode_entries(meta, oc_entries, limit)
                return True

    sid, chain, entries = resolve_herdr_claude_chain_and_entries(
        info, visible_screen, assistant_only=assistant_only, include_tools=include_tools
    )
    if not chain:
        hist_screen = hc_read_screen(addr, lines=120) if screen_text == visible_screen else screen_text
        if hist_screen:
            screen_text = hist_screen
            sid, chain, entries = resolve_herdr_claude_chain_and_entries(
                info, screen_text, assistant_only=assistant_only, include_tools=include_tools
            )

    if sid and chain:
        print(f"Detected Claude Session ID: {sid}\n")
        if entries:
            _print_claude_entries(chain, entries, limit)
            return True

    if not prefer_opencode:
        meta, oc_entries = resolve_herdr_opencode_session_and_entries(
            info, screen_text, assistant_only=assistant_only, include_tools=include_tools, allow_screen_fallback=True
        )
        if meta:
            print(f"Detected OpenCode Session ID: {meta['id']}\n")
            if oc_entries:
                _print_opencode_entries(meta, oc_entries, limit)
                return True

    print(screen_text[-4000:])
    return True


def read_orca_terminal(handle):
    res = subprocess.run(["orca", "terminal", "read", "--terminal", handle, "--json"], capture_output=True, text=True)
    if res.returncode != 0:
        return False
    try:
        data = json.loads(res.stdout)
    except Exception:
        return False
    if not data.get("ok"):
        return False
    r = data.get("result", {})
    text = r.get("text") or r.get("screen") or r.get("output") or ""
    print(f"=== [Orca Terminal {handle}] ===")
    print(str(text)[-4000:])
    return True


def read_opencode_session(sid, limit, assistant_only, include_tools=False):
    meta = get_opencode_session_meta(sid)
    if not meta:
        return False
    entries = collect_opencode_entries(
        meta["id"], assistant_only=assistant_only, include_tools=include_tools, source=meta["source"]
    )
    _print_opencode_entries(meta, entries, limit)
    return True


def main():
    parser = argparse.ArgumentParser(description="Read recent turns from AGY / OpenCode / Claude / Herdr (tN) / Orca sessions")
    parser.add_argument("limit", nargs="?", type=int, default=20, help="Number of recent messages to fetch")
    parser.add_argument("-s", "--session", required=True, help="Session UUID, ses_xxx / opencode:latest, Herdr terminal (t2/T2), or Orca terminal handle")
    parser.add_argument("-a", "--assistant-only", action="store_true", help="Only show assistant responses")
    parser.add_argument("-t", "--tools", action="store_true", help="Include standalone [tool_use: ...] entries")
    args = parser.parse_args()

    sid = args.session.strip()
    if sid == "opencode:latest" or sid.startswith("ses_"):
        if read_opencode_session(sid, args.limit, args.assistant_only, include_tools=args.tools):
            sys.exit(0)
    if HERDR_ADDR_RE.match(sid):
        if read_herdr_terminal(sid, args.limit, args.assistant_only, include_tools=args.tools):
            sys.exit(0)
    if sid.startswith("term_"):
        if read_orca_terminal(sid):
            sys.exit(0)
    if read_claude_jsonl(sid, args.limit, args.assistant_only, include_tools=args.tools):
        sys.exit(0)
    if read_agy_transcript(sid, args.limit, args.assistant_only):
        sys.exit(0)

    print(f"ERROR: Could not locate session or terminal for '{sid}'", file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
