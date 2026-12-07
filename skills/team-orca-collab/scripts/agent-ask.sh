#!/usr/bin/env python3
"""Unified cross-terminal ask & wait helper: auto-routes to Herdr (hc tN) or Orca (term_xxx).

Usage:
  agent-ask.sh <tN_or_term_handle> "<message>" [--timeout-ms N] [--send-only] [--wake] [--expect-file /path/to/out.md]
  agent-ask.sh <tN_or_term_handle> --poll-only [--since <epoch_sec>] [--timeout-ms N] [--expect-file /path/to/out.md]
"""

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time

SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from collab_common import (
    collect_opencode_entries,
    get_opencode_poll_state,
    hc_get,
    hc_read_screen,
    is_herdr_handle,
    is_herdr_opencode_terminal,
    normalize_herdr_handle,
    resolve_herdr_claude_chain_and_entries,
    resolve_herdr_opencode_candidates,
    resolve_herdr_opencode_session_and_entries,
    run_hc,
)

HANDOFF_DIR = os.environ.get("ORCA_HANDOFF_DIR", "/tmp/orca-handoff")
ANCHOR_RE = re.compile(r"\[产出\]\s+(/\S+)")
HANDOFF_PATH_RE = re.compile(r"(/tmp/orca-handoff/[A-Za-z0-9._-]+\.md)")


def run_orca(args_list):
    res = subprocess.run(["orca", *args_list], capture_output=True, text=True)
    if res.returncode != 0:
        return None
    try:
        return json.loads(res.stdout)
    except Exception:
        return None


def file_stat_sig(path: str):
    if not path or not os.path.isfile(path):
        return None
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def snapshot_handoff_dir():
    if not os.path.isdir(HANDOFF_DIR):
        return {}
    stats = {}
    for p in glob.glob(os.path.join(HANDOFF_DIR, "*")):
        if os.path.isfile(p) and not p.endswith("-prompt.md"):
            sig = file_stat_sig(p)
            if sig is not None:
                stats[os.path.realpath(p)] = sig
    return stats


def is_file_settled(path: str, min_bytes: int = 64, settle_sec: float = 1.2) -> bool:
    if not path or not os.path.isfile(path):
        return False
    try:
        st = os.stat(path)
        if st.st_size < min_bytes:
            return False
        age = time.time() - st.st_mtime
        if age >= settle_sec:
            return True
        time.sleep(max(0.05, min(settle_sec, settle_sec - max(0.0, age))))
        st2 = os.stat(path)
        return (
            st2.st_size >= min_bytes
            and st2.st_size == st.st_size
            and st2.st_mtime_ns == st.st_mtime_ns
        )
    except OSError:
        return False


def is_fresh_output(
    path: str,
    since_epoch: float,
    expected_file: str = None,
    pre_expect_stat=None,
    pre_dir_stats=None,
    slack_sec: float = 1.0,
    min_bytes: int = 64,
    settle_sec: float = 1.2,
) -> bool:
    if not path or not os.path.isfile(path):
        return False
    try:
        st = os.stat(path)
        real_path = os.path.realpath(path)
        if expected_file and pre_expect_stat is not None and real_path == os.path.realpath(expected_file):
            if (st.st_mtime_ns, st.st_size) == pre_expect_stat:
                return False
        elif pre_dir_stats is not None and real_path in pre_dir_stats:
            if (st.st_mtime_ns, st.st_size) == pre_dir_stats[real_path]:
                return False
        if st.st_mtime < since_epoch - slack_sec:
            return False
    except OSError:
        return False
    return is_file_settled(path, min_bytes=min_bytes, settle_sec=settle_sec)


def find_latest_handoff(
    since_epoch: float,
    expected_file: str = None,
    pre_expect_stat=None,
    pre_dir_stats=None,
):
    if expected_file:
        if is_fresh_output(
            expected_file,
            since_epoch,
            expected_file=expected_file,
            pre_expect_stat=pre_expect_stat,
            pre_dir_stats=pre_dir_stats,
            slack_sec=1.0,
        ):
            return expected_file
        return None
    if not os.path.isdir(HANDOFF_DIR):
        return None
    candidates = []
    for p in glob.glob(os.path.join(HANDOFF_DIR, "*")):
        if not os.path.isfile(p) or p.endswith("-prompt.md"):
            continue
        try:
            real_p = os.path.realpath(p)
            st = os.stat(p)
            if pre_dir_stats is not None and real_p in pre_dir_stats:
                if (st.st_mtime_ns, st.st_size) == pre_dir_stats[real_p]:
                    continue
            if st.st_mtime >= since_epoch - 1.0 and st.st_size > 0:
                candidates.append((st.st_mtime, p))
        except OSError:
            pass
    if not candidates:
        return None
    candidates.sort()
    best = candidates[-1][1]
    if is_file_settled(best):
        return best
    return None


def check_terminal_anchor(
    handle: str,
    since_epoch: float,
    expected_file: str = None,
    pre_expect_stat=None,
    pre_dir_stats=None,
    herdr_lines: int = 0,
    screen_text: str = None,
):
    text = screen_text if screen_text is not None else ""
    if screen_text is None:
        if is_herdr_handle(handle):
            text = hc_read_screen(normalize_herdr_handle(handle), lines=herdr_lines)
        else:
            data = run_orca(["terminal", "read", "--terminal", handle, "--json"])
            if data and data.get("ok"):
                res = data.get("result", {})
                text = res.get("text") or res.get("screen") or res.get("output") or ""
    if not text:
        return None
    matches = ANCHOR_RE.findall(str(text))
    for path in reversed(matches):
        path = path.rstrip("`'\".,;)")
        if expected_file and os.path.realpath(path) != os.path.realpath(expected_file):
            continue
        if is_fresh_output(
            path,
            since_epoch,
            expected_file=expected_file,
            pre_expect_stat=pre_expect_stat,
            pre_dir_stats=pre_dir_stats,
            slack_sec=2.0,
            min_bytes=16,
            settle_sec=0.5,
        ):
            return path
    return None


def pick_expected_file(message: str, explicit_file: str, poll_only: bool):
    if explicit_file:
        return explicit_file
    if not message:
        return None
    matches = [m for m in HANDOFF_PATH_RE.findall(message) if not m.endswith("-prompt.md")]
    if not matches:
        return None
    if poll_only:
        return matches[-1]
    non_existing = [m for m in matches if not os.path.exists(m)]
    return non_existing[-1] if non_existing else None


def _fetch_herdr_entries(addr: str, info, cur_screen: str, is_opencode: bool, oc_sid: str = None):
    if is_opencode:
        if oc_sid:
            entries = collect_opencode_entries(oc_sid, assistant_only=True, include_tools=False)
            if entries:
                return entries
        _, entries = resolve_herdr_opencode_session_and_entries(
            info, cur_screen, assistant_only=True, include_tools=False, allow_screen_fallback=True
        )
        return entries

    _, _, entries = resolve_herdr_claude_chain_and_entries(
        info, cur_screen, assistant_only=True, include_tools=False
    )
    if entries:
        return entries
    _, oc_entries = resolve_herdr_opencode_session_and_entries(
        info, cur_screen, assistant_only=True, include_tools=False, allow_screen_fallback=False
    )
    return oc_entries


def collect_herdr_inline_reply(
    addr: str,
    info,
    pre_entries,
    is_poll_only: bool,
    screen_text: str = None,
    is_opencode: bool = False,
    oc_sid: str = None,
) -> str:
    cur_screen = screen_text or ""
    entries = _fetch_herdr_entries(addr, info, cur_screen, is_opencode=is_opencode, oc_sid=oc_sid)
    if not entries and screen_text is None:
        cur_screen = hc_read_screen(addr, lines=0)
        entries = _fetch_herdr_entries(addr, info, cur_screen, is_opencode=is_opencode, oc_sid=oc_sid)
    if not is_poll_only and pre_entries and entries == pre_entries:
        time.sleep(0.35)
        entries = _fetch_herdr_entries(addr, info, cur_screen, is_opencode=is_opencode, oc_sid=oc_sid)
    if entries:
        if (
            not is_poll_only
            and pre_entries
            and len(entries) > len(pre_entries)
            and entries[: len(pre_entries)] == pre_entries
        ):
            fresh = entries[len(pre_entries) :]
            return "\n\n".join(text for _, _, text in fresh[-3:])
        return entries[-1][2]
    if not cur_screen and screen_text is None:
        cur_screen = hc_read_screen(addr, lines=0)
    return cur_screen[-4000:].strip()


def emit_handoff_file(path: str) -> bool:
    if not path or not os.path.isfile(path):
        return False
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        if content.strip():
            print(f"[产出] {path}", file=sys.stderr)
            sys.stdout.write(content)
            if not content.endswith("\n"):
                sys.stdout.write("\n")
            return True
    except OSError:
        pass
    return False


def main():
    parser = argparse.ArgumentParser(description="Unified cross-terminal ask and wait helper (Herdr hc & Orca)")
    parser.add_argument("terminal", help="Herdr terminal address (e.g. t2, T18) or Orca handle (e.g. term_xxx)")
    parser.add_argument("message", nargs="?", default="", help="Prompt text to send")
    parser.add_argument("--timeout-ms", type=int, default=600000, help="Wait timeout in ms (default: 600000)")
    parser.add_argument("--send-only", action="store_true", help="Send message and exit immediately")
    parser.add_argument("--poll-only", action="store_true", help="Poll for output without sending")
    parser.add_argument("--since", type=float, default=None, help="Epoch timestamp floor for output detection")
    parser.add_argument("--expect-file", default=None, help="Explicit handoff file path to watch (e.g. /tmp/orca-handoff/ISSUE-100-r1.md)")
    parser.add_argument("--wake", action="store_true", help="Append wake callback instruction using HC_TERMINAL_ID or ORCA_TERMINAL_HANDLE")
    args = parser.parse_args()

    os.makedirs(HANDOFF_DIR, exist_ok=True)
    sent_at = args.since if args.since is not None else time.time()

    explicit_expect = bool(args.expect_file)
    expected_file = pick_expected_file(args.message, args.expect_file, args.poll_only)

    herdr_mode = is_herdr_handle(args.terminal)
    norm_handle = normalize_herdr_handle(args.terminal) if herdr_mode else args.terminal.strip()

    pre_expect_stat = None
    pre_dir_stats = None
    pre_turn = None
    pre_status_ms = None
    pre_entries = []
    oc_mode = False
    pre_oc_explicit = False
    pre_oc_sid = None
    pre_oc_idle = None
    pre_oc_seq = None

    if not args.poll_only:
        if not args.message:
            print("ERROR: message is required unless --poll-only is set", file=sys.stderr)
            sys.exit(2)
        msg = args.message
        if args.wake:
            my_hc = (os.environ.get("HC_TERMINAL_ID") or os.environ.get("HC_TERMINAL") or "").strip()
            my_orca = os.environ.get("ORCA_TERMINAL_HANDLE", "").strip()
            if my_hc:
                msg += (
                    f"\n\n[唤醒] 写完产物并打出 [产出] 锚后，必须额外执行以下命令回敲唤醒请求方：\n"
                    f'`~/.local/bin/hc send {my_hc} "[产出] <你的产物绝对路径>"`'
                )
            elif my_orca:
                msg += (
                    f"\n\n[唤醒] 写完产物并打出 [产出] 锚后，必须额外执行以下命令回敲唤醒请求方：\n"
                    f'`orca terminal send --terminal {my_orca} --text "[产出] <你的产物绝对路径>" --enter --json`'
                )

        if not args.send_only:
            pre_expect_stat = file_stat_sig(expected_file) if expected_file else None
            pre_dir_stats = snapshot_handoff_dir()
            if herdr_mode:
                pre_info = hc_get(norm_handle) or {}
                pre_turn = pre_info.get("turn")
                pre_status_ms = pre_info.get("status_ms")
                oc_mode = is_herdr_opencode_terminal(pre_info)
                pre_oc_explicit = bool(resolve_herdr_opencode_candidates(pre_info, "", allow_screen=False))
                pre_oc_meta, pre_oc_entries = resolve_herdr_opencode_session_and_entries(
                    pre_info, "", assistant_only=True, include_tools=False, allow_screen_fallback=False
                )
                if pre_oc_meta:
                    oc_mode = True
                    pre_oc_sid = pre_oc_meta["id"]
                    oc_poll = get_opencode_poll_state(pre_oc_sid) or pre_oc_meta
                    pre_oc_idle = oc_poll.get("time_idle")
                    pre_oc_seq = oc_poll.get("max_seq")
                    pre_entries = pre_oc_entries
                else:
                    _, _, pre_entries = resolve_herdr_claude_chain_and_entries(
                        pre_info, "", assistant_only=True, include_tools=False
                    )

        sent_at = time.time()
        print(
            f"agent-ask: backend={'herdr' if herdr_mode else 'orca'} target={norm_handle} sent_at={int(sent_at)}"
            + (f" expect_file={expected_file}" if expected_file else ""),
            file=sys.stderr,
        )

        if herdr_mode:
            send_res = run_hc(["send", norm_handle, msg, "--json"])
            if not send_res or "error" in send_res:
                print(f"ERROR: hc send failed on {norm_handle}: {send_res}", file=sys.stderr)
                sys.exit(1)
        else:
            send_res = run_orca([
                "terminal", "send",
                "--terminal", norm_handle,
                "--text", msg,
                "--enter",
                "--json",
            ])
            if not send_res or not send_res.get("ok"):
                print(f"ERROR: orca terminal send failed: {send_res}", file=sys.stderr)
                sys.exit(1)

            warnings = send_res.get("result", {}).get("warnings") or []
            req_id = send_res.get("result", {}).get("send", {}).get("prompt", {}).get("requestId")
            if warnings and req_id:
                time.sleep(0.6)
                run_orca([
                    "terminal", "send",
                    "--terminal", norm_handle,
                    "--text", msg,
                    "--enter",
                    "--retry-request", req_id,
                    "--wait-submit", "3",
                    "--json",
                ])

        if args.send_only:
            sys.exit(0)

    sent_at_ms = int(sent_at * 1000)
    poll_interval = 0.4 if herdr_mode else 1.5
    saw_working = False
    warned_done_key = None

    deadline = time.time() + (args.timeout_ms / 1000.0)
    while time.time() < deadline:
        path = check_terminal_anchor(
            norm_handle,
            sent_at,
            expected_file,
            pre_expect_stat=pre_expect_stat,
            pre_dir_stats=pre_dir_stats,
            herdr_lines=0,
        ) or find_latest_handoff(
            sent_at,
            expected_file,
            pre_expect_stat=pre_expect_stat,
            pre_dir_stats=pre_dir_stats,
        )
        if emit_handoff_file(path):
            sys.exit(0)

        if herdr_mode:
            cur_info = hc_get(norm_handle)
            if cur_info:
                term_state = cur_info.get("state")
                status_obj = cur_info.get("status") if isinstance(cur_info.get("status"), dict) else {}
                app_state = status_obj.get("state")
                cur_turn = cur_info.get("turn")
                cur_status_ms = cur_info.get("status_ms")
                if app_state == "working":
                    saw_working = True

                if is_herdr_opencode_terminal(cur_info):
                    oc_mode = True

                active_oc_sid = pre_oc_sid if pre_oc_explicit else None
                effective_pre_entries = pre_entries
                effective_pre_idle = pre_oc_idle
                effective_pre_seq = pre_oc_seq
                oc_done = False
                if oc_mode or app_state is None:
                    if not active_oc_sid:
                        cand_meta, _ = resolve_herdr_opencode_session_and_entries(
                            cur_info,
                            "",
                            assistant_only=True,
                            include_tools=False,
                            allow_screen_fallback=False,
                            prefer_since_ms=sent_at_ms - 2000,
                        )
                        if cand_meta:
                            cand_explicit = bool(resolve_herdr_opencode_candidates(cur_info, "", allow_screen=False))
                            cand_updated = cand_meta.get("time_updated") or 0
                            cand_busy = cand_meta.get("time_busy") or 0
                            if cand_explicit or cand_updated >= sent_at_ms - 2000 or cand_busy >= sent_at_ms - 2000:
                                active_oc_sid = cand_meta["id"]
                                oc_mode = True
                                if active_oc_sid != pre_oc_sid:
                                    effective_pre_entries = []
                                    effective_pre_idle = None
                                    effective_pre_seq = None
                    if active_oc_sid:
                        oc_state = get_opencode_poll_state(active_oc_sid)
                        if oc_state:
                            cur_oc_busy = oc_state.get("time_busy")
                            cur_oc_idle = oc_state.get("time_idle")
                            cur_oc_seq = oc_state.get("max_seq")
                            oc_last_completed = bool(oc_state.get("last_completed"))
                            oc_outcome = oc_state.get("idle_outcome")
                            oc_working = isinstance(cur_oc_busy, (int, float)) and (
                                not isinstance(cur_oc_idle, (int, float)) or cur_oc_busy > cur_oc_idle
                            )
                            if oc_working:
                                saw_working = True
                            idle_ready = isinstance(cur_oc_idle, (int, float)) and (
                                not isinstance(cur_oc_busy, (int, float)) or cur_oc_idle >= cur_oc_busy
                            )
                            if idle_ready and app_state != "working":
                                if args.poll_only:
                                    oc_advanced = saw_working or cur_oc_idle >= sent_at_ms - 1000
                                else:
                                    oc_advanced = (
                                        (cur_oc_idle != effective_pre_idle and cur_oc_idle >= sent_at_ms - 1000)
                                        or saw_working
                                        or (
                                            effective_pre_seq is not None
                                            and cur_oc_seq is not None
                                            and cur_oc_seq > effective_pre_seq
                                            and oc_last_completed
                                        )
                                    )
                                if oc_advanced:
                                    if oc_outcome in ("failed", "interrupted"):
                                        app_state = oc_outcome
                                    else:
                                        oc_done = True

                if term_state == "finished" or app_state in ("blocked", "error", "failed", "interrupted"):
                    diag_screen = hc_read_screen(norm_handle, lines=80)
                    final_path = check_terminal_anchor(
                        norm_handle,
                        sent_at,
                        expected_file,
                        pre_expect_stat=pre_expect_stat,
                        pre_dir_stats=pre_dir_stats,
                        screen_text=diag_screen,
                    ) or find_latest_handoff(
                        sent_at,
                        expected_file,
                        pre_expect_stat=pre_expect_stat,
                        pre_dir_stats=pre_dir_stats,
                    )
                    if emit_handoff_file(final_path):
                        sys.exit(0)
                    diag_parts = []
                    screen_tail = diag_screen[-2500:].strip()
                    if screen_tail:
                        diag_parts.append(screen_tail)
                    inline_diag = collect_herdr_inline_reply(
                        norm_handle,
                        cur_info,
                        effective_pre_entries,
                        args.poll_only,
                        screen_text=diag_screen,
                        is_opencode=oc_mode,
                        oc_sid=active_oc_sid,
                    )
                    if inline_diag and inline_diag != screen_tail:
                        diag_parts.append(f"--- latest transcript ---\n{inline_diag}")
                    diag = "\n\n".join(diag_parts)
                    print(
                        f"ERROR: herdr terminal {norm_handle} interrupted (state={term_state}, status={app_state})",
                        file=sys.stderr,
                    )
                    if diag:
                        sys.stdout.write(diag)
                        if not diag.endswith("\n"):
                            sys.stdout.write("\n")
                    sys.exit(2)

                if args.poll_only:
                    turn_advanced = (
                        saw_working
                        and app_state in ("done", "idle")
                    ) or (
                        app_state in ("done", "idle")
                        and isinstance(cur_status_ms, (int, float))
                        and cur_status_ms >= sent_at_ms - 1000
                    )
                else:
                    turn_advanced = (
                        (cur_turn is not None and pre_turn is not None and cur_turn != pre_turn)
                        or (
                            isinstance(cur_status_ms, (int, float))
                            and cur_status_ms != pre_status_ms
                            and cur_status_ms >= sent_at_ms - 1000
                        )
                        or (saw_working and app_state in ("done", "idle"))
                    )

                if (app_state in ("done", "idle") and turn_advanced) or oc_done:
                    final_path = check_terminal_anchor(
                        norm_handle,
                        sent_at,
                        expected_file,
                        pre_expect_stat=pre_expect_stat,
                        pre_dir_stats=pre_dir_stats,
                        herdr_lines=80,
                    ) or find_latest_handoff(
                        sent_at,
                        expected_file,
                        pre_expect_stat=pre_expect_stat,
                        pre_dir_stats=pre_dir_stats,
                    )
                    if emit_handoff_file(final_path):
                        sys.exit(0)
                    if not explicit_expect:
                        reply = collect_herdr_inline_reply(
                            norm_handle,
                            cur_info,
                            effective_pre_entries,
                            args.poll_only,
                            is_opencode=(oc_done or oc_mode),
                            oc_sid=active_oc_sid,
                        )
                        if reply:
                            reported_status = app_state or ("idle" if oc_done else "done")
                            print(f"[内联回复] target={norm_handle} status={reported_status}", file=sys.stderr)
                            sys.stdout.write(reply)
                            if not reply.endswith("\n"):
                                sys.stdout.write("\n")
                            sys.exit(0)
                    else:
                        key = (cur_turn, app_state or ("idle" if oc_done else None))
                        if warned_done_key != key:
                            warned_done_key = key
                            print(
                                f"agent-ask: note {norm_handle} status={key[1]}; continuing wait for {expected_file}",
                                file=sys.stderr,
                            )

        time.sleep(poll_interval)

    print(f"TIMEOUT: no handoff output detected within {args.timeout_ms}ms (since={int(sent_at)})", file=sys.stderr)
    sys.exit(124)


if __name__ == "__main__":
    main()
