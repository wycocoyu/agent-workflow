#!/usr/bin/env python3
"""Open a new terminal or coding agent session in Herdr (tN) or Orca (term_xxx).

Usage examples:
  # Open a new Herdr terminal tab in ark project (plain shell or claude/codex):
  agent-spawn.sh --backend herdr --cwd ~/projects/my-app --title "调试终端"
  herdr-spawn.sh --cwd ~/projects/my-app --agent claude --title "1110 | 分析 | ISSUE-101测试"

  # Fork an existing Claude session into a new Herdr tab and dispatch a prompt:
  herdr-spawn.sh --cwd ~/projects/my-app --agent claude --resume a42e261f --fork \
    --title "1110 | 分析 | 架构评估" --prompt "请读 /tmp/orca-handoff/x.md" --expect-file /tmp/orca-handoff/out.md --wait

  # Split right/down in Herdr:
  herdr-spawn.sh --place right --cwd ~/projects/my-app --command "htop"

  # Open a new Orca terminal (auto-starts Orca via `orca open` if not running unless --no-open):
  agent-spawn.sh --backend orca --cwd ~/projects/my-app --title "Orca终端" --agent claude
  orca-spawn.sh --cwd ~/projects/my-app --place right
"""

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import time


SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from collab_common import get_opencode_session_meta


def find_bin(name: str, fallbacks=(), env_var: str = None) -> str:
    if env_var:
        override = os.environ.get(env_var, "").strip()
        if override:
            return override
    found = shutil.which(name)
    if found:
        return found
    for p in fallbacks:
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return name


HC_BIN = find_bin("hc", (os.path.expanduser("~/.local/bin/hc"),), env_var="HC_BIN")
HERDR_APP_BIN = find_bin("herdr-app", (os.path.expanduser("~/.local/bin/herdr-app"),), env_var="HERDR_APP_BIN")
ORCA_BIN = find_bin("orca", ("/usr/local/bin/orca", "/opt/homebrew/bin/orca"), env_var="ORCA_BIN")
OPENCODE_BIN = find_bin(
    "opencode",
    ("/opt/homebrew/bin/opencode", os.path.expanduser("~/.gemini/antigravity/bin/opencode")),
    env_var="OPENCODE_BIN",
)
AGENT_ASK = os.path.join(SCRIPT_DIR, "agent-ask.sh")


def run_json(cmd_list):
    res = subprocess.run(cmd_list, capture_output=True, text=True)
    out = (res.stdout or "").strip()
    err = (res.stderr or "").strip()
    parsed = None
    if out:
        try:
            parsed = json.loads(out)
        except Exception:
            parsed = None
    return res.returncode, parsed, out, err


def is_orca_runtime_ready(data) -> bool:
    if not isinstance(data, dict) or not data.get("ok"):
        return False
    res = data.get("result")
    if not isinstance(res, dict):
        return False
    rt = res.get("runtime") or {}
    if isinstance(rt, dict) and rt.get("reachable") is True:
        return True
    app = res.get("app") or {}
    return bool(isinstance(app, dict) and app.get("running") and rt.get("state") == "running")


def detect_backend(explicit_backend: str, prog_name: str) -> str:
    base = os.path.basename(prog_name).lower()
    if explicit_backend in ("herdr", "orca"):
        return explicit_backend
    if base.startswith("herdr-"):
        return "herdr"
    if base.startswith("orca-"):
        return "orca"
    if os.environ.get("HC_TERMINAL_ID"):
        return "herdr"
    if os.environ.get("ORCA_TERMINAL_HANDLE"):
        return "orca"
    rc, data, _, _ = run_json([HERDR_APP_BIN, "status"])
    if rc == 0 and isinstance(data, dict) and "error" not in data:
        return "herdr"
    rc, data, _, _ = run_json([ORCA_BIN, "status", "--json"])
    if rc == 0 and is_orca_runtime_ready(data):
        return "orca"
    return "herdr"


def resolve_target_agent(args) -> str:
    if args.agent:
        return args.agent
    if args.resume:
        raw = args.resume.strip()
        clean = raw.split("resume:", 1)[-1].strip()
        if raw.startswith("opencode:") or clean.startswith("ses_"):
            return "opencode"
        return "claude"
    return "shell"


def parse_opencode_model_ref(spec: str):
    raw = (spec or "").strip()
    if "/" not in raw:
        return None
    provider_id, rest = raw.split("/", 1)
    if not provider_id or not rest:
        return None
    if "#" in rest:
        model_id, variant = rest.split("#", 1)
    else:
        model_id, variant = rest, ""
    if not model_id:
        return None
    ref = {"providerID": provider_id, "id": model_id}
    if variant:
        ref["variant"] = variant
    return ref


def opencode_api_json(method: str, path: str, body=None, timeout: float = 6.0):
    cmd = [OPENCODE_BIN, "api", method, path]
    if body is not None:
        cmd += ["-d", json.dumps(body, ensure_ascii=False)]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception as exc:
        return False, None, str(exc)
    out = (res.stdout or "").strip()
    err = (res.stderr or "").strip()
    if res.returncode != 0:
        return False, None, err or out or f"exit {res.returncode}"
    if not out:
        return True, {}, ""
    try:
        parsed = json.loads(out)
        if isinstance(parsed, dict) and isinstance(parsed.get("data"), dict):
            return True, parsed["data"], ""
        return True, parsed, ""
    except Exception:
        return True, {}, ""


def prepare_opencode_session(args, cwd: str) -> str | None:
    sid = None
    if args.resume:
        raw = args.resume.strip()
        clean = raw.split("resume:", 1)[-1].strip()
        meta = get_opencode_session_meta(clean)
        sid = meta["id"] if meta else (None if clean == "opencode:latest" else clean)
        if not sid:
            print(f"ERROR: could not resolve OpenCode session '{args.resume}'", file=sys.stderr)
            sys.exit(1)

    if args.fork:
        if not sid:
            print("ERROR: --fork with --agent opencode requires --resume <ses_id>", file=sys.stderr)
            sys.exit(2)
        ok, data, err = opencode_api_json("POST", f"/api/session/{sid}/fork", {})
        forked_sid = data.get("id") if isinstance(data, dict) else None
        if not ok or not forked_sid:
            print(f"ERROR: failed to fork OpenCode session {sid}: {err}", file=sys.stderr)
            sys.exit(1)
        sid = forked_sid

    model_ref = None
    if args.model:
        model_ref = parse_opencode_model_ref(args.model)
        if not model_ref:
            print(
                f"agent-spawn: note ignored invalid OpenCode --model '{args.model}' (expected provider/model[#variant])",
                file=sys.stderr,
            )

    if not sid and cwd:
        create_body = {"location": {"directory": cwd}}
        if args.title:
            create_body["title"] = args.title
        if model_ref:
            create_body["model"] = model_ref
        ok, data, err = opencode_api_json("POST", "/api/session", create_body)
        created_sid = data.get("id") if isinstance(data, dict) else None
        if ok and isinstance(created_sid, str) and created_sid.startswith("ses_"):
            return created_sid
        if args.title or model_ref:
            print(
                f"agent-spawn: note OpenCode session pre-create skipped ({err}); launching interactive opencode without --title/-m",
                file=sys.stderr,
            )
        return None

    if sid and args.title:
        ok, _, err = opencode_api_json("PATCH", f"/api/session/{sid}", {"title": args.title})
        if not ok:
            print(f"agent-spawn: note failed to update OpenCode session title ({err})", file=sys.stderr)
    if sid and model_ref:
        ok, _, err = opencode_api_json("POST", f"/api/session/{sid}/model", {"model": model_ref})
        if not ok:
            print(f"agent-spawn: note failed to switch OpenCode model ({err})", file=sys.stderr)
    return sid


def build_agent_argv(args, cwd: str = None):
    agent = resolve_target_agent(args)
    if agent == "shell":
        if args.command:
            return ["zsh", "-lic", f"{args.command}; exec zsh -li"]
        return None
    if agent == "claude":
        argv = ["claude", "--dangerously-skip-permissions"]
        if args.model:
            argv += ["--model", args.model]
        if args.effort:
            argv += ["--effort", args.effort]
        if args.resume:
            clean_sid = args.resume.split("resume:", 1)[-1].strip()
            argv += ["--resume", clean_sid]
        if args.fork:
            argv.append("--fork-session")
        if args.title:
            argv += ["-n", args.title]
        return argv
    if agent == "codex":
        argv = ["codex", "--no-daemon"]
        if args.model:
            argv += ["-m", args.model]
        return argv
    if agent == "opencode":
        sid = prepare_opencode_session(args, cwd) if cwd is not None else None
        argv = ["opencode", "--auto"]
        if sid:
            argv += ["-s", sid]
        return argv
    raise ValueError(f"Unsupported --agent: {agent}")


def match_herdr_space(cwd: str, space_arg: str = None):
    rc, data, _, _ = run_json([HERDR_APP_BIN, "ls"])
    if rc != 0 or not isinstance(data, dict):
        return None
    spaces = data.get("spaces") or []
    if space_arg:
        for sp in spaces:
            if sp.get("id") == space_arg or (sp.get("name") or "").lower() == space_arg.lower():
                return sp.get("id")
    norm_cwd = os.path.realpath(cwd)
    base_name = os.path.basename(norm_cwd).lower()
    # 1. Exact folder match
    for sp in spaces:
        sp_folder = sp.get("folder")
        if sp_folder and os.path.realpath(sp_folder) == norm_cwd:
            return sp.get("id")
    # 2. Space name matches repo basename (e.g. ~/projects/my-app -> space "ark")
    for sp in spaces:
        if (sp.get("name") or "").lower() == base_name:
            return sp.get("id")
    return None


def wait_herdr_ready(term_id: str, is_agent: bool, agent_kind: str = "shell", timeout_sec: float = 20.0):
    start = time.time()
    deadline = start + timeout_sec
    shell_names = {"", "zsh", "bash", "sh", "fish"}
    while time.time() < deadline:
        rc, info, _, _ = run_json([HC_BIN, "get", term_id, "--json"])
        if rc == 0 and isinstance(info, dict):
            if info.get("state") != "live":
                return False
            if not is_agent:
                return True
            st = info.get("status")
            st_val = st.get("state") if isinstance(st, dict) else st
            if st_val in ("idle", "done"):
                return True
            if agent_kind == "opencode":
                fg = info.get("foreground") if isinstance(info.get("foreground"), dict) else {}
                fg_name = str(fg.get("name") or "").strip().lower()
                if fg_name not in shell_names or "opencode" in fg_name:
                    time.sleep(0.8)
                    return True
                if time.time() - start >= min(4.0, timeout_sec):
                    return True
        time.sleep(0.5)
    return True


def spawn_herdr(args, cwd: str, argv, agent_kind: str = "shell"):
    is_agent = agent_kind in ("claude", "codex", "opencode")
    place = args.place or "tab"

    if place == "bg":
        cmd = [HC_BIN, "run", "--bg", "--cwd", cwd]
        if args.title:
            safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in args.title)[:32].strip("-")
            if safe_name:
                cmd += ["--name", safe_name]
        cmd += (argv if argv else ["zsh", "-li"])
        cmd.append("--json")
        rc, data, out, err = run_json(cmd)
        if rc != 0 or not isinstance(data, dict) or "error" in data:
            print(f"ERROR: hc run --bg failed: {err or out}", file=sys.stderr)
            sys.exit(1)
        term_id = data.get("terminal") or data.get("address")
        return {"ok": True, "backend": "herdr", "place": "bg", "terminal": term_id, "cwd": cwd, "raw": data}

    if place == "space":
        payload = {
            "name": args.space or os.path.basename(cwd) or "workspace",
            "folder": cwd,
        }
        if args.title:
            payload["tab"] = args.title
        if argv:
            payload["argv"] = argv
        rc, data, out, err = run_json([HERDR_APP_BIN, "do", "space.new", json.dumps(payload)])
    elif place in ("right", "down"):
        if args.pane:
            payload = {"direction": place, "pane": args.pane}
            if argv:
                payload["argv"] = argv
            rc, data, out, err = run_json([HERDR_APP_BIN, "do", "pane.split", json.dumps(payload)])
        else:
            payload = {"place": place, "folder": cwd}
            if args.title:
                payload["name"] = args.title
            if argv:
                payload["argv"] = argv
            rc, data, out, err = run_json([HERDR_APP_BIN, "do", "terminal.open", json.dumps(payload)])
    else:
        # place == "tab"
        space_id = match_herdr_space(cwd, args.space)
        if space_id:
            payload = {"space": space_id, "folder": cwd}
            if args.title:
                payload["name"] = args.title
            if argv:
                payload["argv"] = argv
            rc, data, out, err = run_json([HERDR_APP_BIN, "do", "tab.new", json.dumps(payload)])
        elif args.space:
            # Requested space doesn't exist yet -> create that space!
            payload = {"name": args.space, "folder": cwd}
            if args.title:
                payload["tab"] = args.title
            if argv:
                payload["argv"] = argv
            rc, data, out, err = run_json([HERDR_APP_BIN, "do", "space.new", json.dumps(payload)])
        else:
            payload = {"place": "tab", "folder": cwd}
            if args.title:
                payload["name"] = args.title
            if argv:
                payload["argv"] = argv
            rc, data, out, err = run_json([HERDR_APP_BIN, "do", "terminal.open", json.dumps(payload)])

    if rc != 0 or not isinstance(data, dict) or "error" in data:
        print(f"ERROR: herdr-app failed to open terminal: {data or err or out}", file=sys.stderr)
        sys.exit(1)

    term_id = data.get("terminal")
    if term_id and (is_agent or args.prompt):
        wait_herdr_ready(term_id, is_agent=is_agent, agent_kind=agent_kind, timeout_sec=20.0)

    if args.focus and term_id:
        run_json([HERDR_APP_BIN, "do", "agent.focus", json.dumps({"terminal": term_id})])

    return {
        "ok": True,
        "backend": "herdr",
        "place": place,
        "terminal": term_id,
        "space": data.get("space"),
        "tab": data.get("tab"),
        "pane": data.get("pane"),
        "cwd": cwd,
    }


def ensure_orca_running(auto_open: bool):
    rc, data, _, _ = run_json([ORCA_BIN, "status", "--json"])
    if rc == 0 and is_orca_runtime_ready(data):
        return True
    if not auto_open:
        print(
            "ERROR: Orca runtime is not running (pass without --no-open to launch Orca automatically via `orca open`).",
            file=sys.stderr,
        )
        sys.exit(1)
    rc, data, out, err = run_json([ORCA_BIN, "open", "--json"])
    if rc != 0:
        print(f"ERROR: `orca open --json` failed: {err or out}", file=sys.stderr)
        sys.exit(1)
    deadline = time.time() + 15.0
    while time.time() < deadline:
        rc2, data2, _, _ = run_json([ORCA_BIN, "status", "--json"])
        if rc2 == 0 and is_orca_runtime_ready(data2):
            return True
        time.sleep(0.5)
    return True


def extract_orca_handle(data: dict):
    if not isinstance(data, dict):
        return None
    res = data.get("result") if isinstance(data.get("result"), dict) else data
    for key in ("terminal", "handle", "terminalHandle"):
        val = res.get(key)
        if isinstance(val, str) and val.startswith("term_"):
            return val
        if isinstance(val, dict):
            for k2 in ("handle", "id", "terminal"):
                v2 = val.get(k2)
                if isinstance(v2, str) and v2.startswith("term_"):
                    return v2
    # Recursive fallback scan for term_xxx
    text = json.dumps(res)
    import re
    m = re.search(r"(term_[A-Za-z0-9_-]+)", text)
    return m.group(1) if m else None


def spawn_orca(args, cwd: str, argv):
    ensure_orca_running(auto_open=not args.no_open)
    worktree = args.worktree or (f"path:{cwd}" if args.cwd else "active")
    place = args.place or "tab"

    cmd_str = args.command
    if not cmd_str and argv:
        # Exclude zsh wrapper if build_agent_argv produced claude/codex/opencode
        if argv[0] in ("claude", "codex", "opencode"):
            cmd_str = " ".join(shlex.quote(x) for x in argv)

    if place in ("right", "down"):
        direction = "vertical" if place == "right" else "horizontal"
        orca_cmd = [ORCA_BIN, "terminal", "split", "--direction", direction, "--json"]
        if args.pane:
            orca_cmd += ["--terminal", args.pane]
        if cmd_str:
            orca_cmd += ["--command", cmd_str]
        rc, data, out, err = run_json(orca_cmd)
    else:
        orca_cmd = [ORCA_BIN, "terminal", "create", "--worktree", worktree, "--json"]
        if args.title:
            orca_cmd += ["--title", args.title]
        if cmd_str:
            orca_cmd += ["--command", cmd_str]
        if args.focus:
            orca_cmd.append("--focus")
        rc, data, out, err = run_json(orca_cmd)
        # Fallback if --cwd is not a registered Orca worktree: open in active worktree and cd into cwd
        if (rc != 0 or not isinstance(data, dict) or not data.get("ok")) and not args.worktree and args.cwd:
            cd_cmd = f"cd {shlex.quote(cwd)}" + (f" && {cmd_str}" if cmd_str else "")
            fallback_cmd = [ORCA_BIN, "terminal", "create", "--worktree", "active", "--command", cd_cmd, "--json"]
            if args.title:
                fallback_cmd += ["--title", args.title]
            if args.focus:
                fallback_cmd.append("--focus")
            rc, data, out, err = run_json(fallback_cmd)
            if rc == 0 and isinstance(data, dict) and data.get("ok"):
                worktree = "active"

    if rc != 0 or not isinstance(data, dict) or not data.get("ok"):
        print(f"ERROR: orca terminal creation failed: {data or err or out}", file=sys.stderr)
        sys.exit(1)

    handle = extract_orca_handle(data)
    if handle and argv and argv[0] in ("claude", "codex", "opencode") and args.prompt:
        time.sleep(3.0)

    return {
        "ok": True,
        "backend": "orca",
        "place": place,
        "terminal": handle,
        "worktree": worktree,
        "cwd": cwd,
        "raw": data.get("result"),
    }


def main():
    parser = argparse.ArgumentParser(description="Open a new terminal or agent in Herdr (tN) or Orca (term_xxx)")
    parser.add_argument("--backend", choices=["herdr", "orca"], default=None, help="Target terminal host (herdr or orca)")
    parser.add_argument("--cwd", default=None, help="Working directory for the new terminal (default: current directory)")
    parser.add_argument("--space", default=None, help="Herdr space name or ID (auto-matched from --cwd if omitted)")
    parser.add_argument("--worktree", default=None, help="Orca worktree selector (default: path:<cwd> or active)")
    parser.add_argument("--place", choices=["tab", "right", "down", "space", "bg"], default="tab", help="Where to open: tab (default), right, down, space, or bg")
    parser.add_argument("--pane", default=None, help="Target Herdr pane ID or Orca terminal handle when splitting")
    parser.add_argument("--title", default=None, help="Tab / session title (e.g. '1110 | 分析 | ISSUE-101排查')")
    parser.add_argument("--agent", choices=["shell", "claude", "codex", "opencode"], default=None, help="Program to start: shell (default), claude, codex, or opencode")
    parser.add_argument("--command", default=None, help="Custom shell command to execute on startup (when --agent shell)")
    parser.add_argument("--resume", default=None, help="Session ID to resume (Claude UUID or OpenCode ses_xxx / opencode:latest)")
    parser.add_argument("--fork", action="store_true", help="Fork session when resuming (Claude --fork-session or OpenCode /fork API)")
    parser.add_argument("--model", default=None, help="Optional model override (provider/model[#variant] for OpenCode/Codex/Claude)")
    parser.add_argument("--effort", default=None, help="Optional effort override for claude (e.g. high)")
    parser.add_argument("--prompt", default=None, help="Optional initial prompt to send once ready")
    parser.add_argument("--expect-file", default=None, help="Handoff file path to wait for (implies --wait)")
    parser.add_argument("--wait", action="store_true", help="Wait for --prompt handoff output via agent-ask.sh")
    parser.add_argument("--timeout-ms", type=int, default=600000, help="Timeout in ms when --wait is enabled")
    parser.add_argument("--focus", action="store_true", help="Focus the newly created terminal in UI")
    parser.add_argument("--no-open", action="store_true", help="Do not auto-launch Orca app if it is currently closed")
    parser.add_argument("--json", action="store_true", help="Print creation result as JSON")
    args = parser.parse_args()

    cwd = os.path.abspath(os.path.expanduser(args.cwd)) if args.cwd else os.getcwd()
    if not os.path.isdir(cwd):
        print(f"ERROR: directory does not exist: {cwd}", file=sys.stderr)
        sys.exit(2)

    backend = detect_backend(args.backend, sys.argv[0])
    agent_kind = resolve_target_agent(args)
    argv = build_agent_argv(args, cwd=cwd)

    if backend == "herdr":
        info = spawn_herdr(args, cwd, argv, agent_kind=agent_kind)
    else:
        info = spawn_orca(args, cwd, argv)

    term_handle = info.get("terminal")
    if args.json and not (args.prompt and (args.wait or args.expect_file)):
        print(json.dumps(info, ensure_ascii=False))
    else:
        print(
            f"[新终端已就绪] backend={info['backend']} terminal={term_handle} place={info['place']} cwd={cwd}",
            file=sys.stderr if (args.prompt and (args.wait or args.expect_file)) else sys.stdout,
        )

    if args.prompt and term_handle:
        ask_cmd = [sys.executable, AGENT_ASK, term_handle, args.prompt, "--timeout-ms", str(args.timeout_ms)]
        if args.expect_file:
            ask_cmd += ["--expect-file", args.expect_file]
        if not (args.wait or args.expect_file):
            ask_cmd.append("--send-only")
        rc = subprocess.call(ask_cmd)
        sys.exit(rc)


if __name__ == "__main__":
    main()
