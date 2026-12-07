#!/usr/bin/env python3
"""PreToolUse path guard for Antigravity (AGY):

1. Prevents `tester` subagents from modifying product source code.
2. Prevents any agent (`main` or `coder`) from directly editing files inside a
   remote-backed code repository's PRIMARY checkout (`.git` directory), enforcing
   clean `main`-based Git worktree isolation (`wt-ctl new`), while exempting
   configured single-branch repos (`AGENT_WORKFLOW_EXEMPT_REPOS`, default: `agent-workflow`),
   linked worktrees (`.git` file), and non-Git paths.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prove_it_works_core as core  # noqa: E402 -- sibling hook module

def _exempt_repos() -> frozenset[str]:
    raw = os.environ.get("AGENT_WORKFLOW_EXEMPT_REPOS", "agent-workflow")
    return frozenset(item.strip() for item in raw.split(",") if item.strip())


PRIMARY_EXEMPT_REPOS = _exempt_repos()


def _has_configured_remotes(git_dir: Path) -> bool:
    remotes_dir = git_dir / "refs/remotes"
    if remotes_dir.is_dir() and any(remotes_dir.iterdir()):
        return True
    packed = git_dir / "packed-refs"
    if packed.is_file():
        try:
            return "refs/remotes/" in packed.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return False
    cfg = git_dir / "config"
    if cfg.is_file():
        try:
            return '[remote "' in cfg.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return False
    return False


def find_primary_checkout_violation(path_str: str) -> tuple[Path, str] | None:
    if os.environ.get("AGY_ALLOW_PRIMARY_EDIT") == "1" or not path_str:
        return None
    raw = os.path.abspath(os.path.expanduser(path_str))
    p = Path(raw)
    for parent in (p, *p.parents):
        if parent.name == ".git":
            return None
        git_marker = parent / ".git"
        if git_marker.is_file():
            # Linked Git worktree (`gitdir: ...`) -> isolated, allow immediately!
            return None
        if git_marker.is_dir():
            if parent.name in _exempt_repos():
                return None
            if not _has_configured_remotes(git_marker):
                return None
            return parent, path_str
    return None


def evaluate_tool_call(payload: dict, brain_root: Path | None = None) -> dict:
    tool = payload.get("toolCall") or {}
    name = tool.get("name", "")
    args = tool.get("args") or {}
    write_paths, _ = core.extract_write_operations(name, args)
    if not write_paths:
        return {"decision": "ask"}

    cid = payload.get("conversationId") or ""
    transcript_path = payload.get("transcriptPath") or ""
    desc = core.lookup_subagent_descriptor(cid, transcript_path=transcript_path, brain_root=brain_root)
    if isinstance(desc, dict):
        sub = desc.get("subagentDescriptor") or {}
        type_name = (sub.get("typeName") or "").lower()
        role = (sub.get("role") or "").lower()
        if "tester" in type_name or "tester" in role:
            disallowed = [p for p in write_paths if not core.is_allowed_tester_path(p)]
            if disallowed:
                path_val = ", ".join(disallowed[:3])
                return {
                    "decision": "deny",
                    "reason": (
                        f"tester 子 Agent 仅允许写入测试目录、测试文件或 /tmp 临时脚本（拒绝写入 {path_val}）。"
                        "发现产品实现缺陷请如实汇报主会话，交由主会话或 coder 修复。"
                    ),
                }

    for p in write_paths:
        violation = find_primary_checkout_violation(p)
        if violation is not None:
            repo_root, offending = violation
            return {
                "decision": "deny",
                "reason": (
                    f"禁止在代码仓主目录（{repo_root}）直接修改文件（拦截路径：{offending}），"
                    "以防污染主干或将改动叠在旧未合入 PR 分支上。\n"
                    f"请先执行：wt-ctl new <feat-or-fix-slug> --repo \"{repo_root}\" "
                    "（自动基于最新 upstream/origin 主分支创建独立 worktree），随后切入返回的新 worktree 路径内改码与跑测。"
                ),
            }

    return {"decision": "ask"}


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print(json.dumps({"decision": "ask"}))
        return
    print(json.dumps(evaluate_tool_call(payload), ensure_ascii=False))


if __name__ == "__main__":
    main()
