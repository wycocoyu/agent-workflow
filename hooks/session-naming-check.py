#!/usr/bin/env python3
"""Session-Naming Gate Hook (PreInvocation & Stop) for Antigravity (AGY).

Checks whether the current main conversation title matches:
  ^\\d{4} \\| (功能|设计|整改|优化|发布|分析|文档|调试|配置|杂项) \\| (.+)$
with topic length <= 31 characters.
- PreInvocation: injects an ephemeral reminder only when the main session is unnamed/non-compliant.
- Stop: intercepts once (decision: continue) on NO_TOOL_CALL if the main session is still unnamed/non-compliant.
Subagent sessions (parent_conversation_id present) are always skipped.
"""
from __future__ import annotations
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prove_it_works_core as core  # noqa: E402 -- sibling hook module

TITLE_RE = re.compile(r"^(\d{4}) \| (功能|设计|整改|优化|发布|分析|文档|调试|配置|杂项) \| (.+)$")
HASH_ISSUE_RE = re.compile(r"#\d+")
PBTXT_TITLE_RE = re.compile(r'title:"((?:[^"\\]|\\.)*)"')
DATA_DIRS = [
    Path.home() / ".gemini/antigravity",
    Path.home() / ".gemini/antigravity-cli",
    Path.home() / ".gemini/antigravity-ide",
]


def is_valid_title(title: str) -> bool:
    m = TITLE_RE.match((title or "").strip())
    if not m:
        return False
    topic = m.group(3)
    return len(topic) <= 31 and not HASH_ISSUE_RE.search(topic)


def resolve_data_dirs(transcript_path: str) -> list[Path]:
    if transcript_path:
        p = Path(transcript_path)
        for d in DATA_DIRS:
            try:
                p.relative_to(d)
                return [d]
            except ValueError:
                pass
    return DATA_DIRS


def _looks_like_swarm_or_subagent_transcript(transcript_path: str) -> bool:
    if not transcript_path:
        return False
    p = Path(transcript_path)
    if not p.exists():
        return False
    try:
        with p.open("r", encoding="utf-8", errors="ignore") as f:
            for _ in range(3):
                line = f.readline()
                if not line:
                    break
                if "worker in a swarm" in line or "Swarm Worker" in line or "shared message board" in line:
                    return True
    except Exception:
        return False
    return False


def _is_cli_without_daemon(data_dir: Path) -> bool:
    """Headless CLI/ACP sessions under antigravity-cli have no daemon HTTP server for agy-rename."""
    if data_dir.name != "antigravity-cli":
        return False
    daemon_dir = data_dir / "daemon"
    return not daemon_dir.is_dir() or not any(daemon_dir.glob("*.json"))


def inspect_session(
    cid: str,
    transcript_path: str = "",
    brain_root: Path | None = None,
    data_dirs: list[Path] | None = None,
) -> tuple[bool, bool, str, bool]:
    """Return (is_subagent, is_compliant, current_title, found_in_db)."""
    if not cid:
        return False, True, "", False

    if core.lookup_subagent_descriptor(cid, transcript_path=transcript_path, brain_root=brain_root) is not None:
        return True, True, "", True
    if _looks_like_swarm_or_subagent_transcript(transcript_path):
        return True, True, "", True

    dirs = data_dirs if data_dirs is not None else resolve_data_dirs(transcript_path)
    cur_title = ""

    # Fast check via pbtxt first for compliant title
    for d in dirs:
        anno_path = d / "annotations" / f"{cid}.pbtxt"
        if anno_path.exists():
            if _is_cli_without_daemon(d):
                return False, True, "", False
            try:
                text = anno_path.read_text(encoding="utf-8", errors="ignore")
                m = PBTXT_TITLE_RE.search(text)
                if m:
                    raw_title = m.group(1).replace('\\"', '"').replace("\\\\", "\\")
                    cur_title = raw_title
                    if is_valid_title(raw_title):
                        return False, True, raw_title, True
            except Exception:
                pass

    # Check sqlite for parent_conversation_id (subagent detection) and fallback title
    for d in dirs:
        db_path = d / "conversation_summaries.db"
        if not db_path.exists():
            continue
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=0.5)
            row = conn.execute(
                "SELECT title, parent_conversation_id FROM conversation_summaries WHERE conversation_id = ?",
                (cid,),
            ).fetchone()
            if not row:
                parent_row = conn.execute(
                    "SELECT parent_id FROM conversation_parents WHERE conversation_id = ?",
                    (cid,),
                ).fetchone()
                conn.close()
                if parent_row and parent_row[0]:
                    return True, True, "", True
                continue
            conn.close()
            if _is_cli_without_daemon(d):
                return False, True, "", False
            db_title, parent_id = row[0] or "", row[1] or ""
            if parent_id:
                return True, True, db_title, True
            if not cur_title:
                cur_title = db_title
            if is_valid_title(db_title):
                return False, True, db_title, True
            return False, False, cur_title, True
        except Exception:
            continue

    return False, is_valid_title(cur_title), cur_title, False


def build_message(cid: str, cur_title: str, is_stop: bool) -> str:
    cur_desc = repr(cur_title) if cur_title else "<空>"
    if is_stop:
        return (
            f"[SESSION-NAMING 会话命名物理拦截]\n"
            f"检测到当前主会话（{cid}）尚未按规则命名或含禁止的 # 编号（当前标题：{cur_desc}）。\n"
            f"请立即调用 run_command 执行：\n"
            f'agy-rename {cid} "<MMDD | 分类 | 主题>"\n'
            f"规则：分类十选一（功能|设计|整改|优化|发布|分析|文档|调试|配置|杂项），主题 <= 31 字符且严禁带 # 编号（直述需求主题，需编号时用 Issue N / PR N）。"
        )
    return (
        f"[SESSION-NAMING 会话命名门禁提醒]\n"
        f"当前主会话（{cid}）尚未按团队规则命名或含禁止的 # 编号（当前标题：{cur_desc}）。\n"
        f'请先调用 run_command 执行：agy-rename {cid} "<MMDD | 分类 | 主题>"（禁带 # 编号；/boost 模式后移至探底返回后执行）。'
    )


def main() -> None:
    try:
        raw_input = sys.stdin.read()
        payload = json.loads(raw_input) if raw_input.strip() else {}
    except Exception:
        payload = {}

    event = payload.get("hookEventName", "")
    cid = payload.get("conversationId", "")
    transcript_path = payload.get("transcriptPath", "")
    has_parent_in_payload = bool(payload.get("parentConversationId") or payload.get("parent_conversation_id"))

    if event == "Stop" or "terminationReason" in payload:
        if payload.get("terminationReason") != "NO_TOOL_CALL" or payload.get("continuationActive") or has_parent_in_payload:
            sys.stdout.write(json.dumps({}))
            sys.stdout.flush()
            return
        is_subagent, is_compliant, cur_title, found_in_db = inspect_session(cid, transcript_path)
        if not found_in_db or is_subagent or is_compliant:
            sys.stdout.write(json.dumps({}))
        else:
            sys.stdout.write(
                json.dumps(
                    {"decision": "continue", "reason": build_message(cid, cur_title, is_stop=True)},
                    ensure_ascii=False,
                )
            )
        sys.stdout.flush()
        return

    # PreInvocation
    if has_parent_in_payload:
        output = {"injectSteps": [], "terminationBehavior": ""}
    else:
        is_subagent, is_compliant, cur_title, _ = inspect_session(cid, transcript_path)
        if is_subagent or is_compliant:
            output = {"injectSteps": [], "terminationBehavior": ""}
        else:
            output = {
                "injectSteps": [{"ephemeralMessage": build_message(cid, cur_title, is_stop=False)}],
                "terminationBehavior": "",
            }
    sys.stdout.write(json.dumps(output, ensure_ascii=False))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
