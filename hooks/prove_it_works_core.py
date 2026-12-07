#!/usr/bin/env python3
"""Shared verification, subagent inspection, and incremental lint core for AGY hooks."""
from __future__ import annotations
import difflib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys

CODE_EXTS = {
    ".go", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".rs", ".java",
    ".c", ".cpp", ".cc", ".h", ".hpp", ".sh", ".bash", ".zsh", ".rb", ".php",
    ".swift", ".kt", ".scala", ".vue", ".css", ".scss", ".less", ".html",
}

UI_VIEW_EXTS = {".tsx", ".jsx", ".vue", ".css", ".scss", ".less", ".html"}
UI_PATH_HINTS = (
    "/webview/", "/sidebar/", "/ui/", "/components/", "/pages/", "/views/",
    "/panel/", "/panels/", "/widgets/", "/popup/", "extension.ts",
)
UI_VERIFY_CMD_HINTS = (
    "tabbit-cli", "cua-driver", "playwright", "cypress", "vitest", "jest",
    "pytest", "go test", "cargo test", "unittest", "curl ",
)
UI_HONEST_DISCLOSURE_PATTERNS = (
    r"未做\s*UI",
    r"未做交互",
    r"仅编译通过",
    r"待真机",
    r"尚未在浏览器",
)

COMPLETION_PATTERNS = (
    r"已修复",
    r"测试已通过",
    r"已通过测试",
    r"全部通过",
    r"测试全部通过",
    r"已全部通过",
    r"tests? pass(?:ing|ed)?",
    r"all tests? pass(?:ing|ed)?",
    r"bug fixed",
    r"已解决此问题",
    r"修复完成",
    r"验证通过",
    r"大功告成",
    r"顺利跑通",
)

QUERY_USER_PATTERNS = (
    r"查一下", r"查查", r"去查", r"认真查", r"多查", r"排查", r"核实",
    r"检索", r"搜一下", r"搜索", r"看看代码", r"代码里怎么写", r"找一下",
    r"调研一下", r"查相关的", r"查出处", r"定位一下",
    r"check the code", r"search for", r"investigate", r"look up",
)
NEG_QUERY_PATTERNS = (r"(?:不|别|无需|不用)(?:用|需要|去)?(?:查|搜|看|排查|检索)",)
CLAIM_CHECKED_PATTERNS = (
    r"经查实", r"经核查", r"已查明", r"经检索", r"已核实",
    r"查看了源码", r"读了代码", r"查到源码", r"根据源码", r"根据实际代码",
)

READ_QUERY_TOOLS = {
    "read_file", "run_command", "search_web", "search_marketplace",
    "call_mcp_tool", "list_resources", "read_resource", "invoke_subagent",
    "mcp_agy-fast_fast_batch_search", "mcp_agy-fast_fast_read_slices",
    "mcp_agy-fast_fast_quick_outline", "mcp_agy-fast_fast_run_checks",
}

INTERCEPT_MARKER = "[PROVE-IT-WORKS 物理门禁拦截]"
LINT_WARN_MARKER = "[LINT-DIFF-GUARD 增量提醒]"

TEST_FILE_RE = re.compile(r"(?:^|/)(?:tests?|__tests__|fixtures|scratch)/|_test\.[^/]+$|\.test\.[^/]+$|\.spec\.[^/]+$|^test_[^/]+\.py$")
SUBAGENT_CREATED_CID_RE = re.compile(r'"conversationId"\s*:\s*"([0-9a-f-]{36})"')
SYSTEM_SENDER_RE = re.compile(r"sender=([0-9a-f-]{36})\b")

ZERO_FAIL_RE = re.compile(r"(?:0\s*failed|failed\s*[:：]\s*0|失败(?:数|项)?\s*[:：]?\s*0|无失败|未失败)", re.I)
TESTER_FAIL_RE = re.compile(
    r"(?:\bFAIL\b|\bFAILED\b|测试失败|验证失败|未通过|运行报错|未做物理验证|退出码\s*[:：]?\s*[1-9]\d*|exit\s*code\s*[:：]?\s*[1-9]\d*|returncode\s*=\s*[1-9]\d*)",
    re.I,
)
TESTER_PASS_RE = re.compile(
    r"(?:exit\s*code\s*[:：]?\s*0\b|退出码\s*[:：]?\s*0\b|returncode\s*=?\s*0\b|\bpassed\b|Ran\s+\d+\s+tests?|\bOK\b|全部通过|验证通过|测试通过)",
    re.I,
)
TESTER_UI_PASS_RE = re.compile(r"(?:tabbit-cli|cua-driver|playwright|cypress|截图|snapshot|\bDOM\b)", re.I)
TESTER_UI_SKIP_RE = re.compile(r"(?:未做\s*UI|未做交互|跳过\s*UI|UI\s*未验)", re.I)

DATA_DIRS = (
    Path.home() / ".gemini/antigravity",
    Path.home() / ".gemini/antigravity-cli",
    Path.home() / ".gemini/antigravity-ide",
)
LINT_GUARD_PATHS = (
    Path(__file__).resolve().parents[1] / "skills/team-retro/scripts/lint_diff_guard.py",
    Path.home() / ".gemini/config/skills/team-retro/scripts/lint_diff_guard.py",
)


def is_code_file(path_str: str) -> bool:
    if not path_str:
        return False
    return os.path.splitext(path_str.lower())[1] in CODE_EXTS


def is_ui_view_file(path_str: str) -> bool:
    if not path_str:
        return False
    low = path_str.lower().replace("\\", "/")
    ext = os.path.splitext(low)[1]
    if ext in UI_VIEW_EXTS:
        return True
    return ext in (".ts", ".js") and any(h in low for h in UI_PATH_HINTS)


def is_ui_verify_command(cmd_str: str) -> bool:
    if not cmd_str:
        return False
    low = cmd_str.lower()
    return any(h in low for h in UI_VERIFY_CMD_HINTS)


def _parse_maybe_json(val):
    if isinstance(val, str):
        s = val.strip()
        if s and s[0] in "[{\"":
            try:
                return json.loads(s)
            except Exception:
                return val
    return val


def _unwrap_mcp_call(name: str, args: dict) -> tuple[str, dict]:
    args = _parse_maybe_json(args)
    if not isinstance(args, dict):
        args = {}
    if name == "call_mcp_tool":
        srv = str(_parse_maybe_json(args.get("ServerName") or "")).strip()
        tname = str(_parse_maybe_json(args.get("ToolName") or "")).strip()
        inner = _parse_maybe_json(args.get("Arguments") or {})
        if not isinstance(inner, dict):
            inner = {}
        if srv == "agy-fast_fast" and tname:
            return f"mcp_agy-fast_fast_{tname}", inner
    return name, args


def extract_write_operations(name: str, raw_args: dict) -> tuple[list[str], dict[str, list[str]]]:
    """Extract modified file paths and newly added lines across native and agy-fast edit tools."""
    eff_name, args = _unwrap_mcp_call(name, raw_args)
    paths: list[str] = []
    added_by_file: dict[str, list[str]] = {}

    if eff_name in ("edit_file", "write_file"):
        path_val = str(_parse_maybe_json(args.get("Path") or args.get("TargetFile") or args.get("path") or "")).strip()
        if path_val:
            paths.append(path_val)
            if eff_name == "write_file":
                content = _parse_maybe_json(args.get("Content") or "")
                if isinstance(content, str) and content:
                    added_by_file.setdefault(path_val, []).extend(content.splitlines())
            else:
                edits_list = _parse_maybe_json(args.get("Edits"))
                pairs = edits_list if isinstance(edits_list, list) else [args]
                for item in pairs:
                    if not isinstance(item, dict):
                        continue
                    target = str(_parse_maybe_json(item.get("Target") or "")).splitlines()
                    repl = str(_parse_maybe_json(item.get("Replacement") or "")).splitlines()
                    diff_lines = list(difflib.unified_diff(target, repl, lineterm="", n=0))
                    new_lines = [dl[1:] for dl in diff_lines if dl.startswith("+") and not dl.startswith("+++")]
                    if new_lines:
                        added_by_file.setdefault(path_val, []).extend(new_lines)
    elif eff_name == "mcp_agy-fast_fast_apply_edits":
        dry_run = _parse_maybe_json(args.get("dryRun"))
        if dry_run is True or str(dry_run).lower() == "true":
            return paths, added_by_file
        cwd = str(_parse_maybe_json(args.get("cwd") or "")).strip()
        edits = _parse_maybe_json(args.get("edits") or [])
        if isinstance(edits, list):
            for entry in edits:
                entry = _parse_maybe_json(entry)
                if not isinstance(entry, dict):
                    continue
                rel = str(entry.get("path") or "").strip()
                if not rel:
                    continue
                full_p = rel if os.path.isabs(rel) or not cwd else os.path.normpath(os.path.join(cwd, rel))
                paths.append(full_p)
                if isinstance(entry.get("create"), str) and entry["create"]:
                    added_by_file.setdefault(full_p, []).extend(entry["create"].splitlines())
                hunks = _parse_maybe_json(entry.get("hunks") or [])
                if isinstance(hunks, list):
                    for hk in hunks:
                        if not isinstance(hk, dict):
                            continue
                        t_lines = str(hk.get("target") or "").splitlines()
                        r_lines = str(hk.get("replacement") or "").splitlines()
                        diff_lines = list(difflib.unified_diff(t_lines, r_lines, lineterm="", n=0))
                        new_lines = [dl[1:] for dl in diff_lines if dl.startswith("+") and not dl.startswith("+++")]
                        if new_lines:
                            added_by_file.setdefault(full_p, []).extend(new_lines)
    return paths, added_by_file


def extract_executed_commands(name: str, raw_args: dict) -> list[str]:
    """Extract shell commands executed via run_command, agy-fast run_checks, or apply_edits(verify)."""
    eff_name, args = _unwrap_mcp_call(name, raw_args)
    cmds: list[str] = []
    if eff_name == "run_command":
        cmd = str(_parse_maybe_json(args.get("CommandLine") or args.get("command") or "")).strip()
        if cmd:
            cmds.append(cmd)
    elif eff_name == "mcp_agy-fast_fast_run_checks":
        items = _parse_maybe_json(args.get("commands") or [])
        if isinstance(items, list):
            for it in items:
                it = _parse_maybe_json(it)
                if isinstance(it, dict):
                    c = str(it.get("command") or "").strip()
                    if c:
                        cmds.append(c)
    elif eff_name == "mcp_agy-fast_fast_apply_edits":
        dry_run = _parse_maybe_json(args.get("dryRun"))
        if dry_run is not True and str(dry_run).lower() != "true":
            v = str(_parse_maybe_json(args.get("verify") or "")).strip()
            if v:
                cmds.append(v)
    return cmds


def is_allowed_tester_path(path_str: str) -> bool:
    """Allow tester writes only to /tmp, test directories, or explicit test filenames."""
    if not path_str:
        return False
    norm = os.path.normpath(path_str).replace("\\", "/")
    if norm == "/tmp" or norm.startswith("/tmp/") or norm.startswith("/private/tmp/"):
        return True
    base = norm.rsplit("/", 1)[-1]
    if base.startswith("test_") and base.endswith(".py"):
        return True
    return bool(TEST_FILE_RE.search(norm))


def resolve_transcript_path(payload: dict) -> str:
    tp = payload.get("transcriptPath") or ""
    if tp and os.path.exists(tp):
        return tp
    conv_id = payload.get("conversationId") or ""
    if not conv_id:
        return ""
    for d in DATA_DIRS:
        candidate = d / "brain" / conv_id / ".system_generated/logs/transcript.jsonl"
        if candidate.exists():
            return str(candidate)
    return ""


def _candidate_brain_roots(transcript_path: str = "", brain_root: Path | None = None) -> list[Path]:
    roots: list[Path] = []
    if brain_root is not None:
        roots.append(Path(brain_root))
    if transcript_path:
        p = Path(transcript_path)
        for parent in p.parents:
            if parent.name == "brain":
                roots.append(parent)
                break
    for d in DATA_DIRS:
        b = d / "brain"
        if b not in roots and b.exists():
            roots.append(b)
    return roots


def lookup_subagent_descriptor(cid: str, transcript_path: str = "", brain_root: Path | None = None) -> dict | None:
    if not cid:
        return None
    for root in _candidate_brain_roots(transcript_path, brain_root):
        # Sort newest parent brains first so recently spawned workers resolve in <1ms.
        try:
            entries = sorted(
                (e for e in root.iterdir() if e.is_dir()),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )[:40]
        except OSError:
            continue
        for parent_dir in entries:
            meta = parent_dir / ".system_generated" / "subagents" / f"{cid}.json"
            if meta.exists():
                try:
                    return json.loads(meta.read_text(encoding="utf-8"))
                except Exception:
                    return {}
    return None


def _load_turn_steps(transcript_path: str, last_user_input: str = "") -> tuple[list[dict], str] | None:
    if not transcript_path or not os.path.exists(transcript_path):
        return None
    try:
        with open(transcript_path, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f if line.strip()]
    except Exception:
        return None
    if not lines:
        return None

    turn_steps: list[dict] = []
    user_prompt = last_user_input or ""
    for line in reversed(lines):
        try:
            step = json.loads(line)
        except Exception:
            continue
        turn_steps.append(step)
        if step.get("type") == "USER_INPUT" or step.get("source") == "USER_EXPLICIT":
            if not user_prompt:
                user_prompt = step.get("content", "")
            break
    turn_steps.reverse()
    return turn_steps, user_prompt


def _inspect_child_transcript(child_cid: str, brain_roots: list[Path]) -> dict:
    info = {
        "exists": False,
        "code_modified": False,
        "ui_modified": False,
        "has_run_command": False,
        "has_ui_command": False,
        "stale_code_edit": False,
        "stale_ui_edit": False,
        "disallowed_tester_paths": [],
    }
    if not child_cid:
        return info
    tr_path = None
    for root in brain_roots:
        cand = root / child_cid / ".system_generated/logs/transcript.jsonl"
        if cand.exists():
            tr_path = cand
            break
    if not tr_path:
        return info

    info["exists"] = True
    try:
        steps = [json.loads(l) for l in tr_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    except Exception:
        return info

    for st in steps:
        for tc in st.get("tool_calls") or []:
            name = tc.get("name", "")
            args = tc.get("args") or {}
            write_paths, _ = extract_write_operations(name, args)
            for pv in write_paths:
                if is_code_file(pv):
                    info["code_modified"] = True
                    info["stale_code_edit"] = True
                    if not is_allowed_tester_path(pv):
                        info["disallowed_tester_paths"].append(pv)
                if is_ui_view_file(pv):
                    info["ui_modified"] = True
                    info["stale_ui_edit"] = True
            exec_cmds = extract_executed_commands(name, args)
            if exec_cmds:
                info["has_run_command"] = True
                info["stale_code_edit"] = False
                if any(is_ui_verify_command(c) for c in exec_cmds):
                    info["has_ui_command"] = True
                    info["stale_ui_edit"] = False
    return info


def _evaluate_tester_result(reply_texts: list[str], child_info: dict) -> tuple[bool, bool, str | None]:
    """Return (passed_command, passed_ui, error_reason_if_violated)."""
    if child_info["disallowed_tester_paths"]:
        paths = ", ".join(child_info["disallowed_tester_paths"][:3])
        return False, False, (
            f"{INTERCEPT_MARKER}\n"
            f"检测到 tester 子 Agent 直接修改了非测试/产品代码文件（{paths}），违反测试与实现隔离铁律。\n"
            "请核查工作区 diff，回滚 tester 对产品源码的改动并由主会话或 coder 修复后重新验证。"
        )

    combined = "\n".join(reply_texts)
    cleaned_for_fail = ZERO_FAIL_RE.sub("", combined)
    has_failure = bool(TESTER_FAIL_RE.search(cleaned_for_fail))
    has_pass_text = bool(TESTER_PASS_RE.search(combined))

    if has_failure:
        return False, False, None

    cmd_ok = has_pass_text or (child_info["exists"] and child_info["has_run_command"] and not child_info["stale_code_edit"])
    if not cmd_ok:
        return False, False, None

    ui_skipped = bool(TESTER_UI_SKIP_RE.search(combined))
    ui_ok = (not ui_skipped) and (
        bool(TESTER_UI_PASS_RE.search(combined))
        or (child_info["exists"] and child_info["has_ui_command"] and not child_info["stale_ui_edit"])
    )
    return True, ui_ok, None


def _collect_subagent_replies(turn_steps: list[dict]) -> dict[str, list[str]]:
    replies: dict[str, list[str]] = {}
    for st in turn_steps:
        if st.get("type") == "SYSTEM_MESSAGE" or st.get("source") == "SYSTEM":
            content = st.get("content", "")
            if isinstance(content, str):
                m = SYSTEM_SENDER_RE.search(content)
                if m:
                    replies.setdefault(m.group(1), []).append(content)
    return replies


def check_turn_transcript(
    transcript_path: str,
    last_user_input: str = "",
    is_stop: bool = False,
    brain_root: Path | None = None,
) -> str | None:
    loaded = _load_turn_steps(transcript_path, last_user_input=last_user_input)
    if not loaded:
        return None
    turn_steps, user_prompt = loaded

    for step in turn_steps:
        content = step.get("content", "")
        if isinstance(content, str) and (INTERCEPT_MARKER in content or "[PROVE-IT-WORKS 回复前物理拦截]" in content):
            return None

    planner_steps = [s for s in turn_steps if s.get("type") == "PLANNER_RESPONSE"]
    if not is_stop and planner_steps:
        # Never block mid-turn while the model is emitting tool calls; check when replying to user.
        if planner_steps[-1].get("tool_calls"):
            return None

    brain_roots = _candidate_brain_roots(transcript_path, brain_root)
    subagent_replies = _collect_subagent_replies(turn_steps)

    code_modified = False
    ui_modified = False
    command_executed = False
    ui_verified = False
    code_stale_after_edit = False
    ui_stale_after_edit = False
    completion_claimed = False
    honest_ui_disclosure = False
    query_tool_executed = False
    model_claimed_checked = False

    for idx, step in enumerate(turn_steps):
        tool_calls = step.get("tool_calls") or []
        for tc in tool_calls:
            name = tc.get("name", "")
            args = tc.get("args") or {}

            if name in READ_QUERY_TOOLS:
                query_tool_executed = True

            write_paths, _ = extract_write_operations(name, args)
            for path_val in write_paths:
                if is_code_file(path_val):
                    code_modified = True
                    code_stale_after_edit = True
                if is_ui_view_file(path_val):
                    ui_modified = True
                    ui_stale_after_edit = True

            exec_cmds = extract_executed_commands(name, args)
            if exec_cmds:
                command_executed = True
                code_stale_after_edit = False
                if any(is_ui_verify_command(c) for c in exec_cmds):
                    ui_verified = True
                    ui_stale_after_edit = False

            if name == "invoke_subagent":
                role = (args.get("Role") or "").lower()
                typename = (args.get("TypeName") or "").lower()
                child_cid = ""
                for nxt in turn_steps[idx + 1:idx + 5]:
                    if nxt.get("type") == "GENERIC":
                        m = SUBAGENT_CREATED_CID_RE.search(nxt.get("content", ""))
                        if m:
                            child_cid = m.group(1)
                            break
                child_info = _inspect_child_transcript(child_cid, brain_roots)

                if "tester" in role or "tester" in typename:
                    cmd_ok, ui_ok, tester_err = _evaluate_tester_result(
                        subagent_replies.get(child_cid, []), child_info
                    )
                    if tester_err:
                        return tester_err
                    if cmd_ok:
                        command_executed = True
                        code_stale_after_edit = False
                    if ui_ok:
                        ui_verified = True
                        ui_stale_after_edit = False
                elif "coder" in role or "coder" in typename or "worker" in typename:
                    # Unknown child transcript conservatively assumes coder modified code until verified.
                    if not child_info["exists"] or child_info["code_modified"]:
                        code_modified = True
                        code_stale_after_edit = True
                    if child_info["ui_modified"]:
                        ui_modified = True
                        ui_stale_after_edit = True

        # Only scan actual model prose (PLANNER_RESPONSE), never GENERIC tool outputs.
        if step.get("type") == "PLANNER_RESPONSE":
            content = step.get("content", "")
            if isinstance(content, str) and content.strip():
                if any(re.search(p, content, re.IGNORECASE) for p in COMPLETION_PATTERNS):
                    completion_claimed = True
                if any(re.search(p, content, re.IGNORECASE) for p in UI_HONEST_DISCLOSURE_PATTERNS):
                    honest_ui_disclosure = True
                if any(re.search(p, content, re.IGNORECASE) for p in CLAIM_CHECKED_PATTERNS):
                    model_claimed_checked = True

    if code_modified and completion_claimed and (not command_executed or code_stale_after_edit):
        detail = (
            "最后一次验证命令之后又改过代码（含子 Agent 委派），先前测试证据已过期"
            if code_stale_after_edit and command_executed
            else "未执行有效的物理验证命令或测试未通过"
        )
        return (
            f"{INTERCEPT_MARKER}\n"
            f"检测到你在{detail}的情况下，正准备向用户输出完成/修复结论。\n"
            "最高执行铁律：NO COMPLETION CLAIMS WITHOUT FRESH VERIFICATION EVIDENCE。\n"
            "请立即基于最新代码执行验证命令（或复核 tester 通过回执），在取得真实退出码 0 与断言凭证后再回复，或如实说明“代码已就绪，未做物理验证”。"
        )

    if ui_modified and completion_claimed and (not ui_verified or ui_stale_after_edit) and not honest_ui_disclosure:
        return (
            f"{INTERCEPT_MARKER}\n"
            "检测到本轮修改了前端/插件/UI 视图文件并宣称修复完成，但最后一次 UI 修改后仅执行了构建或未执行最新交互状态断言（tabbit-cli / cua-driver / 单测断言）！\n"
            "请立即基于最新改动使用 tabbit-cli、cua-driver 或状态断言测试验证点击前后真实差异，或如实声明“仅编译通过，未做交互状态验收”。"
        )

    user_demanded_query = False
    if user_prompt and not any(re.search(p, user_prompt) for p in NEG_QUERY_PATTERNS):
        if any(re.search(p, user_prompt) for p in QUERY_USER_PATTERNS):
            user_demanded_query = True

    if (user_demanded_query or model_claimed_checked) and not query_tool_executed:
        return (
            f"{INTERCEPT_MARKER}\n"
            "检测到用户提出了查询/检索/排查要求，或你宣称了“经查实/经核查/查看了源码”，但本轮未调用任何只读或查询工具！\n"
            "请立即调用 read_file / run_command / search_web / MCP 取得第一手真实凭据后再给出结论。"
        )

    return None


def _load_lint_diff_guard():
    cached = sys.modules.get("lint_diff_guard")
    if cached is not None:
        return cached
    for path in LINT_GUARD_PATHS:
        if path.exists():
            try:
                spec = importlib.util.spec_from_file_location("lint_diff_guard", path)
                mod = importlib.util.module_from_spec(spec)
                # Python 3.9 dataclasses resolves cls.__module__ via sys.modules.
                sys.modules[spec.name] = mod
                spec.loader.exec_module(mod)
                return mod
            except Exception:
                sys.modules.pop("lint_diff_guard", None)
                return None
    return None


def collect_pre_invocation_lint_advisory(transcript_path: str, last_user_input: str = "") -> str | None:
    """Return a non-blocking soft advisory for unfixed slop introduced in the current turn's edits."""
    loaded = _load_turn_steps(transcript_path, last_user_input=last_user_input)
    if not loaded:
        return None
    turn_steps, _ = loaded

    guard = _load_lint_diff_guard()
    if guard is None:
        return None

    # Deduplicate by (file, rule, text) already surfaced in this turn.
    already_warned: set[str] = set()
    for st in turn_steps:
        content = st.get("content", "")
        if isinstance(content, str) and LINT_WARN_MARKER in content:
            already_warned.add(content)

    added_by_file: dict[str, list[str]] = {}
    for st in turn_steps:
        for tc in st.get("tool_calls") or []:
            name = tc.get("name", "")
            args = tc.get("args") or {}
            _, per_call_added = extract_write_operations(name, args)
            for path_val, lines in per_call_added.items():
                if is_code_file(path_val) and lines:
                    added_by_file.setdefault(path_val, []).extend(lines)

    if not added_by_file:
        return None

    active_findings = []
    for path_val, lines in added_by_file.items():
        added_stripped = {ln.strip() for ln in lines if ln.strip()}
        if not added_stripped:
            continue
        scan_target = lines
        if os.path.exists(path_val) and os.path.getsize(path_val) < 512_000:
            try:
                scan_target = Path(path_val).read_text(encoding="utf-8", errors="ignore").splitlines()
            except Exception:
                scan_target = lines
        for finding in guard.scan_added_lines(path_val, scan_target):
            if finding.text not in added_stripped:
                continue
            sig = f"{Path(finding.file).name}: [{finding.rule}] {finding.text}"
            if any(sig in warned for warned in already_warned):
                continue
            active_findings.append((sig, finding.hint))

    if not active_findings:
        return None

    body = "\n".join(f"- {sig}（建议：{hint}）" for sig, hint in active_findings[:4])
    return (
        f"{LINT_WARN_MARKER} 本轮增量编辑检测到可疑残留（仅软提醒，不阻断）：\n"
        f"{body}"
    )
