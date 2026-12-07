#!/usr/bin/env python3
"""Shared Herdr (hc), Claude JSONL, and OpenCode SQLite helpers for team-orca-collab scripts."""

import glob
import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
from pathlib import Path

HERDR_ADDR_RE = re.compile(r"^(?!term_)[tT]([0-9a-zA-Z]{1,5})$", re.IGNORECASE)
RESUME_UUID_RE = re.compile(r"resume:([0-9a-fA-F-]{8,36})")
OPENCODE_SID_RE = re.compile(r"\bses_[A-Za-z0-9]{10,}\b")
OPENCODE_ARG_SID_RE = re.compile(r"(?:^|\s)(?:-s|--session)(?:=|\s+)(ses_[A-Za-z0-9]{10,})\b")
OPENCODE_BIN_RE = re.compile(r"(?:^|[/\s])opencode(?:-cli)?(?:\s|$)")


def is_herdr_handle(handle: str) -> bool:
    return bool(HERDR_ADDR_RE.match(handle.strip()))


def normalize_herdr_handle(handle: str) -> str:
    m = HERDR_ADDR_RE.match(handle.strip())
    return f"t{m.group(1).lower()}" if m else handle.strip()


def find_hc_bin() -> str:
    """Resolve hc binary, honoring HC_BIN and PATH before the default user install path."""
    candidates = [
        os.environ.get("HC_BIN", ""),
        shutil.which("hc") or "",
        os.path.expanduser("~/.local/bin/hc"),
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return "hc"


def run_hc(args_list, raw: bool = False):
    """Execute hc with given arguments, returning stdout text (raw=True) or parsed JSON."""
    hc_bin = find_hc_bin()
    res = subprocess.run([hc_bin, *args_list], capture_output=True, text=True)
    if raw:
        return res.stdout if res.returncode == 0 else ""
    if not res.stdout.strip():
        return None
    try:
        return json.loads(res.stdout)
    except Exception:
        return None


def hc_get(addr: str):
    data = run_hc(["get", addr, "--json"])
    return data if isinstance(data, dict) else None


def hc_read_screen(addr: str, lines: int = 0) -> str:
    return run_hc(["read", "--lines", str(lines), addr], raw=True) or ""


def read_claude_session_id_by_pid(pid) -> str | None:
    """Read active Claude sessionId from ~/.claude/sessions/<pid>.json when available."""
    if pid is None or isinstance(pid, bool):
        return None
    try:
        pid_int = int(pid)
    except (TypeError, ValueError):
        return None
    session_file = os.path.expanduser(f"~/.claude/sessions/{pid_int}.json")
    if not os.path.isfile(session_file):
        return None
    try:
        with open(session_file, "r", encoding="utf-8", errors="replace") as f:
            data = json.load(f)
        sid = data.get("sessionId")
        return sid.strip() if isinstance(sid, str) and sid.strip() else None
    except Exception:
        return None


def extract_resume_from_argv(argv) -> str | None:
    if not isinstance(argv, list):
        return None
    for idx, arg in enumerate(argv):
        if not isinstance(arg, str):
            continue
        if arg == "--resume" and idx + 1 < len(argv) and isinstance(argv[idx + 1], str):
            val = argv[idx + 1].strip()
            if val:
                return val
        if arg.startswith("--resume="):
            val = arg.split("=", 1)[1].strip()
            if val:
                return val
    return None


def resolve_herdr_session_candidates(info, screen_text: str = "") -> list[str]:
    """Return candidate Claude session IDs ordered from most authoritative (live PID) to screen tail."""
    candidates = []
    if isinstance(info, dict):
        fg = info.get("foreground") if isinstance(info.get("foreground"), dict) else {}
        for pid in (fg.get("pid"), info.get("pid")):
            sid = read_claude_session_id_by_pid(pid)
            if sid:
                candidates.append(sid)
        for argv in (fg.get("argv"), info.get("argv")):
            sid = extract_resume_from_argv(argv)
            if sid:
                candidates.append(sid)
    if screen_text:
        for sid in reversed(RESUME_UUID_RE.findall(screen_text)):
            candidates.append(sid)

    seen = set()
    unique = []
    for sid in candidates:
        if sid and sid not in seen:
            seen.add(sid)
            unique.append(sid)
    return unique


def resolve_claude_jsonl_chain(sid: str):
    """Find Claude JSONL by session ID prefix and follow any continuedInSessionId chain."""
    clean_sid = sid.strip()
    if clean_sid.startswith("resume:"):
        clean_sid = clean_sid.split("resume:", 1)[1].strip()
    if not clean_sid:
        return []
    visited = []
    current_sid = clean_sid
    for _ in range(16):
        pattern = os.path.expanduser(f"~/.claude/projects/**/{current_sid}*.jsonl")
        matches = glob.glob(pattern, recursive=True)
        if not matches:
            break
        matches.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        path = matches[0]
        visited.append((current_sid, path))
        next_sid = None
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
            for line in reversed(lines[-30:]):
                if '"continued-in"' in line or '"continuedInSessionId"' in line:
                    obj = json.loads(line)
                    if obj.get("type") == "continued-in" and obj.get("continuedInSessionId"):
                        cand = obj["continuedInSessionId"]
                        if all(cand != prev_sid for prev_sid, _ in visited):
                            next_sid = cand
                            break
        except Exception:
            pass
        if not next_sid:
            break
        current_sid = next_sid
    return visited


def _format_content_blocks(content, include_tools: bool = False):
    """Extract (rendered_text, has_text) from Claude or OpenCode structured message content."""
    text_parts = []
    tool_parts = []
    if isinstance(content, str):
        stripped = content.strip()
        if stripped:
            text_parts.append(stripped)
    elif isinstance(content, list):
        for item in content:
            if not isinstance(item, dict):
                continue
            itype = item.get("type")
            if itype == "text" and item.get("text"):
                stripped = item["text"].strip()
                if stripped:
                    text_parts.append(stripped)
            elif itype in ("tool_use", "tool"):
                tname = item.get("name") or item.get("tool") or "tool"
                tool_parts.append(f"[tool_use: {tname}]")
    if text_parts:
        return "\n".join(text_parts + (tool_parts if include_tools else [])), True
    if tool_parts:
        return "\n".join(tool_parts), False
    return None, False


def collect_claude_entries(chain, assistant_only: bool = False, include_tools: bool = False):
    """Collect (basename, role, text) tuples across a Claude JSONL session chain.

    When include_tools is False, pure tool-use-only records are omitted unless the
    session contains no text replies at all.
    """
    text_entries = []
    all_entries = []
    for _, path in chain:
        fname = os.path.basename(path)
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                rec_type = obj.get("type")
                if rec_type is not None and rec_type not in ("user", "assistant"):
                    continue
                msg = obj.get("message")
                if not isinstance(msg, dict):
                    continue
                role = msg.get("role")
                if assistant_only and role != "assistant":
                    continue
                if role not in ("user", "assistant"):
                    continue
                rendered, has_text = _format_content_blocks(msg.get("content"), include_tools=include_tools)
                if not rendered:
                    continue
                entry = (fname, role, rendered)
                all_entries.append(entry)
                if has_text:
                    text_entries.append(entry)
    if include_tools:
        return all_entries
    return text_entries if text_entries else all_entries


def resolve_herdr_claude_chain_and_entries(info, screen_text: str = "", assistant_only: bool = False, include_tools: bool = False):
    """Resolve the first Herdr Claude session candidate with readable JSONL entries."""
    for sid in resolve_herdr_session_candidates(info, screen_text):
        chain = resolve_claude_jsonl_chain(sid)
        if not chain:
            continue
        entries = collect_claude_entries(chain, assistant_only=assistant_only, include_tools=include_tools)
        return sid, chain, entries
    return None, [], []


def get_opencode_db_path() -> str:
    """Resolve OpenCode SQLite DB path, honoring OPENCODE_DB_PATH before ~/.local/share."""
    override = os.environ.get("OPENCODE_DB_PATH", "").strip()
    if override:
        return os.path.expanduser(override)
    return os.path.expanduser("~/.local/share/opencode/opencode.db")


def open_opencode_db():
    """Open OpenCode SQLite database read-only when present."""
    db_path = get_opencode_db_path()
    if not os.path.isfile(db_path):
        return None
    try:
        uri = Path(os.path.abspath(db_path)).as_uri() + "?mode=ro"
        return sqlite3.connect(uri, uri=True, timeout=1.5)
    except Exception:
        return None


def _table_exists(conn, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (table_name,),
    ).fetchone()
    return row is not None


def _flatten_argv_tokens(argv) -> list[str]:
    if not isinstance(argv, list):
        return []
    tokens = []
    for item in argv:
        if isinstance(item, str) and item.strip():
            tokens.append(item.strip())
    if len(tokens) >= 3 and os.path.basename(tokens[0]).lower() in ("zsh", "bash", "sh", "fish") and any("opencode" in t for t in tokens[2:]):
        try:
            tokens = tokens[:2] + shlex.split(" ".join(tokens[2:]))
        except Exception:
            pass
    return tokens


def extract_opencode_session_from_argv(argv) -> str | None:
    """Extract ses_... session ID from direct or shell-wrapped opencode argv."""
    tokens = _flatten_argv_tokens(argv)
    if not tokens:
        return None
    runs_opencode = any(os.path.basename(tok).lower() in ("opencode", "opencode-cli") or OPENCODE_BIN_RE.search(tok) for tok in tokens)
    for idx, arg in enumerate(tokens):
        if arg in ("-s", "--session") and idx + 1 < len(tokens):
            val = tokens[idx + 1].strip()
            if val.startswith("ses_") or (runs_opencode and val):
                return val
        for prefix in ("--session=", "-s="):
            if arg.startswith(prefix):
                val = arg[len(prefix):].strip()
                if val.startswith("ses_") or (runs_opencode and val):
                    return val
    joined = " ".join(tokens)
    m = OPENCODE_ARG_SID_RE.search(joined)
    return m.group(1) if m else None


def is_herdr_opencode_terminal(info) -> bool:
    """Return True when Herdr terminal metadata indicates an active OpenCode process."""
    if not isinstance(info, dict):
        return False
    status_obj = info.get("status") if isinstance(info.get("status"), dict) else {}
    if status_obj.get("app") == "opencode":
        return True
    fg = info.get("foreground") if isinstance(info.get("foreground"), dict) else {}
    fg_name = str(fg.get("name") or "").strip().lower()
    if fg_name in ("opencode", "opencode-cli") or fg_name.startswith("opencode"):
        return True
    for argv in (fg.get("argv"), info.get("argv")):
        if extract_opencode_session_from_argv(argv):
            return True
        tokens = _flatten_argv_tokens(argv)
        if any(os.path.basename(tok).lower() in ("opencode", "opencode-cli") or OPENCODE_BIN_RE.search(tok) for tok in tokens):
            return True
    return False


def resolve_herdr_opencode_candidates(info, screen_text: str = "", allow_screen: bool = False) -> list[str]:
    """Return candidate OpenCode ses_... IDs from Herdr argv and (optionally) screen text."""
    candidates = []
    is_oc = is_herdr_opencode_terminal(info)
    if isinstance(info, dict):
        fg = info.get("foreground") if isinstance(info.get("foreground"), dict) else {}
        for argv in (fg.get("argv"), info.get("argv")):
            sid = extract_opencode_session_from_argv(argv)
            if sid:
                candidates.append(sid)
    if screen_text and (is_oc or allow_screen):
        for sid in reversed(OPENCODE_SID_RE.findall(screen_text)):
            candidates.append(sid)
    seen = set()
    unique = []
    for sid in candidates:
        if sid and sid not in seen:
            seen.add(sid)
            unique.append(sid)
    return unique


def _row_to_opencode_meta(row, source: str) -> dict:
    if source == "v2":
        sid, title, directory, created, updated, busy, idle, outcome = row
    else:
        sid, title, directory, created, updated = row
        busy, idle, outcome = None, None, None
    return {
        "id": sid,
        "title": title or "",
        "directory": directory or "",
        "time_created": created,
        "time_updated": updated,
        "time_busy": busy,
        "time_idle": idle,
        "idle_outcome": outcome,
        "source": source,
    }


def get_opencode_session_meta(sid: str, conn=None) -> dict | None:
    """Resolve OpenCode session metadata by 'opencode:latest' or exact/prefix ses_ ID."""
    clean = (sid or "").strip()
    if not clean:
        return None
    own_conn = conn is None
    if own_conn:
        conn = open_opencode_db()
    if conn is None:
        return None
    try:
        if _table_exists(conn, "session_v2"):
            cols = "id, title, directory, time_created, time_updated, time_busy, time_idle, idle_outcome"
            if clean == "opencode:latest":
                row = conn.execute(f"SELECT {cols} FROM session_v2 ORDER BY time_updated DESC LIMIT 1").fetchone()
                if row:
                    return _row_to_opencode_meta(row, "v2")
            elif clean.startswith("ses_"):
                row = conn.execute(f"SELECT {cols} FROM session_v2 WHERE id = ? LIMIT 1", (clean,)).fetchone()
                if not row:
                    row = conn.execute(
                        f"SELECT {cols} FROM session_v2 WHERE id LIKE ? ORDER BY time_updated DESC LIMIT 1",
                        (f"{clean}%",),
                    ).fetchone()
                if row:
                    return _row_to_opencode_meta(row, "v2")

        if _table_exists(conn, "session"):
            lcols = "id, title, directory, time_created, time_updated"
            if clean == "opencode:latest":
                row = conn.execute(f"SELECT {lcols} FROM session ORDER BY time_updated DESC LIMIT 1").fetchone()
                if row:
                    return _row_to_opencode_meta(row, "legacy")
            elif clean.startswith("ses_"):
                row = conn.execute(f"SELECT {lcols} FROM session WHERE id = ? LIMIT 1", (clean,)).fetchone()
                if not row:
                    row = conn.execute(
                        f"SELECT {lcols} FROM session WHERE id LIKE ? ORDER BY time_updated DESC LIMIT 1",
                        (f"{clean}%",),
                    ).fetchone()
                if row:
                    return _row_to_opencode_meta(row, "legacy")
        return None
    finally:
        if own_conn:
            conn.close()


def find_opencode_session_by_cwd(cwd: str, created_ms=None, prefer_since_ms=None, conn=None) -> dict | None:
    """Best-effort OpenCode session lookup by working directory when -s is absent from argv."""
    if not cwd:
        return None
    own_conn = conn is None
    if own_conn:
        conn = open_opencode_db()
    if conn is None:
        return None
    raw_cwd = str(cwd).strip()
    real_cwd = os.path.realpath(raw_cwd)
    dirs = (raw_cwd,) if raw_cwd == real_cwd else (raw_cwd, real_cwd)
    placeholders = ",".join("?" for _ in dirs)
    try:
        if _table_exists(conn, "session_v2"):
            cols = "id, title, directory, time_created, time_updated, time_busy, time_idle, idle_outcome"
            rows = conn.execute(
                f"SELECT {cols} FROM session_v2 WHERE directory IN ({placeholders}) ORDER BY time_updated DESC LIMIT 15",
                dirs,
            ).fetchall()
            metas = [_row_to_opencode_meta(r, "v2") for r in rows]
            if metas:
                if prefer_since_ms is not None:
                    recent = [m for m in metas if (m["time_updated"] or 0) >= prefer_since_ms]
                    if recent:
                        return recent[0]
                busy = [
                    m for m in metas
                    if m["time_busy"] is not None and (m["time_idle"] is None or m["time_busy"] > m["time_idle"])
                ]
                if busy:
                    return busy[0]
                if created_ms is not None:
                    born_after = [m for m in metas if (m["time_created"] or 0) >= created_ms - 5000]
                    if born_after:
                        return born_after[0]
                return metas[0]
        if _table_exists(conn, "session"):
            lcols = "id, title, directory, time_created, time_updated"
            row = conn.execute(
                f"SELECT {lcols} FROM session WHERE directory IN ({placeholders}) ORDER BY time_updated DESC LIMIT 1",
                dirs,
            ).fetchone()
            if row:
                return _row_to_opencode_meta(row, "legacy")
        return None
    finally:
        if own_conn:
            conn.close()


def collect_opencode_entries(sid: str, assistant_only: bool = False, include_tools: bool = False, source: str | None = None, conn=None):
    """Collect (msg_label, role, text) tuples from OpenCode session_v2 or legacy tables."""
    own_conn = conn is None
    if own_conn:
        conn = open_opencode_db()
    if conn is None:
        return []
    try:
        resolved_source = source
        if not resolved_source:
            meta = get_opencode_session_meta(sid, conn=conn)
            if not meta:
                return []
            sid = meta["id"]
            resolved_source = meta["source"]

        text_entries = []
        all_entries = []
        if resolved_source == "v2" and _table_exists(conn, "session_message"):
            rows = conn.execute(
                "SELECT seq, type, data FROM session_message WHERE session_id = ? AND type IN ('user', 'assistant') ORDER BY seq ASC",
                (sid,),
            ).fetchall()
            for seq, mtype, raw in rows:
                if assistant_only and mtype != "assistant":
                    continue
                try:
                    obj = json.loads(raw)
                except Exception:
                    continue
                if mtype == "user":
                    txt = (obj.get("text") or (obj.get("metadata") or {}).get("displayText") or "").strip()
                    if txt:
                        entry = (str(seq), "user", txt)
                        text_entries.append(entry)
                        all_entries.append(entry)
                else:
                    rendered, has_text = _format_content_blocks(obj.get("content"), include_tools=include_tools)
                    if not rendered:
                        continue
                    entry = (str(seq), "assistant", rendered)
                    all_entries.append(entry)
                    if has_text:
                        text_entries.append(entry)
        elif _table_exists(conn, "message") and _table_exists(conn, "part"):
            msgs = conn.execute(
                "SELECT id, data FROM message WHERE session_id = ? ORDER BY time_created ASC, id ASC",
                (sid,),
            ).fetchall()
            parts_by_msg = {}
            for msg_id, raw_part in conn.execute(
                "SELECT message_id, data FROM part WHERE session_id = ? ORDER BY time_created ASC, id ASC",
                (sid,),
            ).fetchall():
                try:
                    parts_by_msg.setdefault(msg_id, []).append(json.loads(raw_part))
                except Exception:
                    pass
            for msg_id, raw_msg in msgs:
                try:
                    mobj = json.loads(raw_msg)
                except Exception:
                    continue
                role = mobj.get("role")
                if assistant_only and role != "assistant":
                    continue
                if role not in ("user", "assistant"):
                    continue
                rendered, has_text = _format_content_blocks(parts_by_msg.get(msg_id, []), include_tools=include_tools)
                if not rendered:
                    continue
                entry = (msg_id, role, rendered)
                all_entries.append(entry)
                if has_text:
                    text_entries.append(entry)
        if include_tools:
            return all_entries
        return text_entries if text_entries else all_entries
    finally:
        if own_conn:
            conn.close()


def resolve_herdr_opencode_session_and_entries(
    info,
    screen_text: str = "",
    assistant_only: bool = False,
    include_tools: bool = False,
    allow_screen_fallback: bool = False,
    prefer_since_ms=None,
):
    """Resolve Herdr terminal's OpenCode session meta and entries via argv, screen, or cwd."""
    conn = open_opencode_db()
    if conn is None:
        return None, []
    try:
        meta = None
        for sid in resolve_herdr_opencode_candidates(info, screen_text, allow_screen=allow_screen_fallback):
            meta = get_opencode_session_meta(sid, conn=conn)
            if meta:
                break
        if meta is None and is_herdr_opencode_terminal(info) and isinstance(info, dict):
            fg = info.get("foreground") if isinstance(info.get("foreground"), dict) else {}
            cwd = fg.get("cwd") or info.get("cwd")
            meta = find_opencode_session_by_cwd(
                cwd,
                created_ms=info.get("created_ms"),
                prefer_since_ms=prefer_since_ms,
                conn=conn,
            )
        if not meta:
            return None, []
        entries = collect_opencode_entries(
            meta["id"],
            assistant_only=assistant_only,
            include_tools=include_tools,
            source=meta["source"],
            conn=conn,
        )
        return meta, entries
    finally:
        conn.close()


def get_opencode_poll_state(sid: str) -> dict | None:
    """Read lightweight busy/idle/seq state from OpenCode session_v2 for agent-ask polling."""
    if not sid:
        return None
    conn = open_opencode_db()
    if conn is None:
        return None
    try:
        meta = get_opencode_session_meta(sid, conn=conn)
        if not meta:
            return None
        max_seq = None
        last_type = None
        last_completed = False
        if meta["source"] == "v2" and _table_exists(conn, "session_message"):
            row = conn.execute(
                "SELECT seq, type, data FROM session_message WHERE session_id = ? ORDER BY seq DESC LIMIT 1",
                (meta["id"],),
            ).fetchone()
            if row:
                max_seq, last_type, raw_data = row
                if last_type == "idle":
                    last_completed = True
                elif last_type == "assistant" and raw_data:
                    try:
                        payload = json.loads(raw_data)
                    except Exception:
                        payload = {}
                    time_obj = payload.get("time") if isinstance(payload, dict) else None
                    if isinstance(time_obj, dict) and time_obj.get("completed"):
                        last_completed = True
        meta["max_seq"] = max_seq
        meta["last_type"] = last_type
        meta["last_completed"] = last_completed
        return meta
    finally:
        conn.close()
