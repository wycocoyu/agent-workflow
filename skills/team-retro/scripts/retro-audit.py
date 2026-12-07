#!/usr/bin/env python3
"""Deterministic Periodic Retro & Codebase Audit CLI (Prompts #7, #8, #9, #10).

Scans recent N days of:
1. AGY & Claude local conversation transcripts for recurring user corrections (Prompt #10).
2. Merged GitHub PRs via `gh pr list` (with local `git log --merges` fallback) to rank slowest PRs & CI/runtime hotspots (Prompt #9).
3. Git commit history in a single pass to surface rework hotspots, dormant patch-only legacy files, and oversized files (Prompts #7, #8).
4. AGY per-turn rule & skill budget telemetry (preventing silent rule exclusion).
Outputs a compact Markdown report + dynamic 6-Layer Defense Proposal Table (`team-retro`).
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import subprocess
import time
from collections import Counter, defaultdict
from pathlib import Path

FRICTION_RULES = [
    ("黑话/比喻/太长", re.compile(r"(人话|大白话|比喻|太长|啰嗦|看不懂|射程|人机|分号)")),
    ("假验证/点击无效", re.compile(r"(根本没|没有任何区别|没效果|对不上|假通过|没测|还是不行|打不开)")),
    ("抢跑改码/越权拍板", re.compile(r"(擅自|不要直接改|先别改|别动代码|先讨论|没让你改|不要做主)")),
    ("顺从滑跪/脑补合理", re.compile(r"(顺从|滑跪|迎合|改口|讨好|脑补|自己编)")),
    ("治标补丁/漏算二阶", re.compile(r"(治标|打补丁|根本原因|第一性|二阶|三阶|历史包袱|冗余|过度设计)")),
]

FIX_RE = re.compile(r"\b(fix|revert|bug|hotfix|workaround|patch)\b|修复|回滚|兜底", re.I)
INFRA_PATH_RE = re.compile(r"(dockerfile|\.gitlab-ci|\.github/workflows|docker-compose|runner|ci/|scripts/.*test)", re.I)
CODE_EXTS = {".py", ".go", ".ts", ".tsx", ".js", ".jsx", ".md", ".sh", ".vue", ".rs"}


def redact(text: str) -> str:
    text = re.sub(r"glpat-[A-Za-z0-9_.-]+", "<REDACTED_TOKEN>", text)
    text = re.sub(r"sk-[A-Za-z0-9_.-]+", "<REDACTED_KEY>", text)
    text = re.sub(r"\b(?:10|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d+\.\d+\b", "<PRIVATE_IP>", text)
    return text


def scan_sessions(days: int, agy_pattern: str | None = None, claude_history_path: str | None = None):
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    cutoff_iso = cutoff.strftime("%Y-%m-%d")
    cutoff_ms = int(cutoff.timestamp() * 1000)

    counts = Counter()
    samples = {name: [] for name, _ in FRICTION_RULES}
    agy_turns = 0
    claude_turns = 0

    pattern = agy_pattern or os.path.expanduser("~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl")
    for tf in glob.glob(pattern):
        cid = Path(tf).parts[-4][:8] if len(Path(tf).parts) >= 4 else "unknown"
        try:
            with open(tf, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if '"USER_INPUT"' not in line:
                        continue
                    obj = json.loads(line)
                    if obj.get("type") != "USER_INPUT":
                        continue
                    created = obj.get("created_at", "")[:10]
                    if created and created < cutoff_iso:
                        continue
                    raw = obj.get("content", "")
                    m = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", raw, re.S)
                    txt = redact((m.group(1) if m else raw).strip())
                    if not txt or len(txt) > 600:
                        continue
                    agy_turns += 1
                    one_line = " / ".join(x.strip() for x in txt.splitlines() if x.strip())
                    for label, rx in FRICTION_RULES:
                        if rx.search(txt):
                            counts[f"AGY:{label}"] += 1
                            if len(samples[label]) < 3:
                                samples[label].append(f"AGY({created} {cid}): {one_line[:110]}")
        except Exception:
            continue

    ch_path = claude_history_path or os.path.expanduser("~/.claude/history.jsonl")
    if os.path.exists(ch_path):
        try:
            with open(ch_path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if not line.strip():
                        continue
                    obj = json.loads(line)
                    ts = obj.get("timestamp", 0)
                    if ts and ts < cutoff_ms:
                        continue
                    txt = redact((obj.get("display") or "").strip())
                    if not txt or txt.startswith("[Pasted") or len(txt) > 600:
                        continue
                    claude_turns += 1
                    sid = (obj.get("sessionId") or "")[:8]
                    one_line = " / ".join(x.strip() for x in txt.splitlines() if x.strip())
                    for label, rx in FRICTION_RULES:
                        if rx.search(txt):
                            counts[f"Claude:{label}"] += 1
                            if len(samples[label]) < 3:
                                samples[label].append(f"Claude({sid}): {one_line[:110]}")
        except Exception:
            pass

    return agy_turns, claude_turns, counts, samples


def scan_skill_opens(
    days: int,
    agy_pattern: str | None = None,
    skills_dir: Path | None = None,
) -> dict:
    """Count real read_file opens per installed AGY skill across recent transcripts (no-prose audit)."""
    sdir = skills_dir if skills_dir is not None else (Path.home() / ".gemini/config/skills")
    if not sdir.is_dir():
        return {"installed": [], "opened_counts": {}, "dormant": []}

    installed: dict[str, set[str]] = {}
    for sk in sorted(sdir.iterdir()):
        sm = sk / "SKILL.md"
        if not sm.exists():
            continue
        markers = {f"/skills/{sk.name}/"}
        try:
            markers.add(str(sk.resolve()))
        except OSError:
            pass
        installed[sk.name] = markers

    cutoff_ts = time.time() - days * 86400
    pattern = agy_pattern or os.path.expanduser("~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl")
    open_counts: Counter = Counter()

    for tf in glob.glob(pattern):
        try:
            if os.path.getmtime(tf) < cutoff_ts:
                continue
            lines = Path(tf).read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        opened_in_session: set[str] = set()
        for line in lines:
            if '"read_file"' not in line and '"mcp_agy-fast_fast_read_slices"' not in line:
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if obj.get("type") != "PLANNER_RESPONSE":
                continue
            for tc in obj.get("tool_calls") or []:
                tname = tc.get("name", "")
                if tname not in ("read_file", "mcp_agy-fast_fast_read_slices"):
                    continue
                args_str = json.dumps(tc.get("args") or {}, ensure_ascii=False)
                for name, markers in installed.items():
                    if any(m in args_str for m in markers):
                        opened_in_session.add(name)
        for name in opened_in_session:
            open_counts[name] += 1

    dormant = sorted(n for n in installed if open_counts[n] == 0)
    ranked = open_counts.most_common()
    return {
        "installed": sorted(installed),
        "opened_counts": dict(ranked),
        "dormant": dormant,
    }


def run_cmd(args: list[str], cwd: Path | None = None, timeout: int = 12) -> tuple[int, str]:
    try:
        res = subprocess.run(
            args,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return res.returncode, res.stdout.strip()
    except Exception:
        return 1, ""


def run_git(repo: Path, args: list[str]) -> str:
    _, out = run_cmd(["git", "-c", "core.quotepath=false", "-C", str(repo)] + args)
    return out


def parse_iso_utc(ts: str) -> dt.datetime:
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))


def format_duration(hours: float) -> str:
    if hours < 1:
        return f"{int(round(hours * 60))}m"
    if hours < 48:
        return f"{hours:.1f}h"
    return f"{hours / 24:.1f}d"


def analyze_pr_payload(prs: list[dict], days: int, now: dt.datetime | None = None):
    now = now or dt.datetime.now(dt.timezone.utc)
    cutoff = now - dt.timedelta(days=days)
    recent = []
    for pr in prs:
        merged_str = pr.get("mergedAt") or ""
        created_str = pr.get("createdAt") or ""
        if not merged_str or not created_str:
            continue
        try:
            merged_at = parse_iso_utc(merged_str)
            created_at = parse_iso_utc(created_str)
        except ValueError:
            continue
        if merged_at < cutoff:
            continue
        dur_h = max(0.0, (merged_at - created_at).total_seconds() / 3600.0)
        commits = pr.get("commits")
        commit_cnt = len(commits) if isinstance(commits, list) else int(commits or 0)
        internal_fixes = 0
        if isinstance(commits, list):
            internal_fixes = sum(
                1 for c in commits
                if isinstance(c, dict) and FIX_RE.search(c.get("messageHeadline") or "")
            )
        comments = pr.get("comments")
        comment_cnt = len(comments) if isinstance(comments, list) else int(comments or 0)
        files = pr.get("files") or []
        file_paths = [f.get("path", "") if isinstance(f, dict) else str(f) for f in files]
        touches_infra = any(INFRA_PATH_RE.search(p) for p in file_paths)
        recent.append({
            "number": pr.get("number"),
            "title": (pr.get("title") or "").strip(),
            "duration_hours": dur_h,
            "duration_label": format_duration(dur_h),
            "comments": comment_cnt,
            "commits": commit_cnt,
            "internal_fixes": internal_fixes,
            "churn": int(pr.get("additions") or 0) + int(pr.get("deletions") or 0),
            "touches_infra": touches_infra,
        })
    slowest = sorted(recent, key=lambda x: (x["duration_hours"], x["comments"], x["commits"]), reverse=True)
    most_churned = sorted(recent, key=lambda x: (x["comments"] + x["commits"] + x["internal_fixes"], x["churn"]), reverse=True)
    infra_prs = [p for p in recent if p["touches_infra"]]
    return len(recent), slowest[:5], most_churned[:5], infra_prs[:5]


def fetch_pr_metrics(repo: Path, days: int):
    remote_url = run_git(repo, ["remote", "get-url", "origin"])
    if "github.com" in remote_url:
        # Keep --limit <= 30 when requesting nested commits/files/comments to stay under GitHub GraphQL's 500k node cap
        for limit, fields in (
            ("30", "number,title,createdAt,mergedAt,comments,commits,files,additions,deletions"),
            ("60", "number,title,createdAt,mergedAt,additions,deletions"),
        ):
            rc, out = run_cmd([
                "gh", "pr", "list", "--state", "merged", "--limit", limit, "--json", fields,
            ], cwd=repo, timeout=15)
            if rc == 0 and out:
                try:
                    prs = json.loads(out)
                    total, slowest, churned, infra = analyze_pr_payload(prs, days)
                    return {"source": "github_pr", "total": total, "slowest": slowest, "churned": churned, "infra": infra}
                except json.JSONDecodeError:
                    pass

    # Fallback: local git merge commits in window
    merge_out = run_git(repo, ["log", f"--since={days}.days.ago", "--merges", "--pretty=format:%h|%ct|%s"])
    merges = []
    for line in merge_out.splitlines():
        parts = line.split("|", 2)
        if len(parts) == 3:
            merges.append({"sha": parts[0], "ts": int(parts[1]), "subject": parts[2]})
    return {"source": "git_merges", "total": len(merges), "merges": merges[:5]}


def analyze_git_history_stream(log_text: str, tracked_files: list[str], now_ts: int | None = None, days: int = 14):
    now_ts = now_ts or int(time.time())
    window_cutoff = now_ts - days * 86400
    dormant_cutoff = now_ts - 90 * 86400

    recent_fix_commits = []
    recent_fix_files = Counter()
    file_stats = defaultdict(lambda: {"commits": 0, "fixes": 0, "last_ts": 0})

    cur_ts = 0
    cur_subj = ""
    cur_sha = ""
    cur_is_fix = False

    for raw in log_text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("COMMIT:"):
            parts = line[7:].split("|", 2)
            if len(parts) == 3:
                cur_sha = parts[0]
                cur_ts = int(parts[1]) if parts[1].isdigit() else 0
                cur_subj = parts[2]
                cur_is_fix = bool(FIX_RE.search(cur_subj))
                if cur_is_fix and cur_ts >= window_cutoff:
                    recent_fix_commits.append(f"{cur_sha} {cur_subj}")
            continue
        st = file_stats[line]
        st["commits"] += 1
        if cur_ts > st["last_ts"]:
            st["last_ts"] = cur_ts
        if cur_is_fix:
            st["fixes"] += 1
            if cur_ts >= window_cutoff:
                recent_fix_files[line] += 1

    tracked_set = set(tracked_files)
    legacy_candidates = []
    for rel, st in file_stats.items():
        if rel not in tracked_set:
            continue
        is_dormant = 0 < st["last_ts"] < dormant_cutoff
        high_fix_ratio = st["commits"] >= 4 and (st["fixes"] / st["commits"]) >= 0.6
        if is_dormant or high_fix_ratio:
            age_days = int((now_ts - st["last_ts"]) / 86400) if st["last_ts"] else 0
            reason = f"沉睡{age_days}天" if is_dormant else f"修补占比{st['fixes']}/{st['commits']}"
            legacy_candidates.append((st["fixes"], st["commits"], rel, reason))
    legacy_candidates.sort(reverse=True)
    return recent_fix_commits[:10], recent_fix_files.most_common(8), legacy_candidates[:8]


def scan_repo(repo: Path, days: int):
    log_text = run_git(repo, ["log", "--since=180.days.ago", "--name-only", "--pretty=format:COMMIT:%h|%ct|%s"])
    tracked = run_git(repo, ["ls-files"]).splitlines()
    fix_commits, hot_files, legacy_candidates = analyze_git_history_stream(log_text, tracked, days=days)

    large_files = []
    for rel in tracked:
        p = repo / rel
        if p.suffix.lower() not in CODE_EXTS or not p.is_file():
            continue
        try:
            with p.open("r", encoding="utf-8", errors="ignore") as f:
                nlines = sum(1 for _ in f)
            if nlines >= 300:
                large_files.append((nlines, rel))
        except Exception:
            continue
    large_files.sort(reverse=True)
    return fix_commits, hot_files, legacy_candidates, large_files[:8]


def measure_agy_budget():
    home = Path.home()
    agents_md = home / ".gemini/AGENTS.md"
    rules_dir = home / ".gemini/config/rules"
    plugins_dir = home / ".gemini/config/plugins"
    skills_dir = home / ".gemini/config/skills"
    if not agents_md.exists():
        return None

    agents_b = agents_md.stat().st_size
    rules_b = sum(p.stat().st_size for p in rules_dir.glob("*.md")) if rules_dir.exists() else 0
    plugin_rules_b = sum(p.stat().st_size for p in plugins_dir.glob("*/rules/*.md")) if plugins_dir.exists() else 0
    skill_cnt = 0
    skill_b = 0
    broken_skills = []
    if skills_dir.exists():
        for sk in sorted(skills_dir.iterdir()):
            f = sk / "SKILL.md"
            if f.exists():
                skill_cnt += 1
                m = re.match(r"^---\n(.*?)\n---", f.read_text(errors="ignore"), re.S)
                if m:
                    skill_b += len(m.group(1).encode("utf-8"))
            elif sk.is_symlink():
                broken_skills.append(sk.name)
    return {
        "agents_b": agents_b,
        "rules_b": rules_b,
        "plugin_rules_b": plugin_rules_b,
        "skill_cnt": skill_cnt,
        "skill_b": skill_b,
        "broken_skills": broken_skills,
        "total_b": agents_b + rules_b + plugin_rules_b + skill_b,
    }


def build_proposals(counts, pr_metrics, hot_files, legacy_candidates, budget):
    proposals = []
    if counts["AGY:假验证/点击无效"] > 0:
        proposals.append(("前端/插件编译过但交互无效", "第二层：Hook 物理阻断", "核查 `prove-it-works` Check 3 UI 路径覆写", "拦截只构建不验点击状态的假通过"))
    if counts["AGY:黑话/比喻/太长"] > 0 or (budget and budget["total_b"] > 60000):
        total_kb = f"{budget['total_b'] / 1024:.1f}KB" if budget else "过高"
        proposals.append((f"AGY 规则注入偏重（{total_kb}）引发表达跑偏", "第六层：规则减法瘦身", "摘除重叠规则与冗长技能描述", "降低每轮上下文稀释，拉齐说人话表现"))
    if budget and budget.get("broken_skills"):
        proposals.append((f"检测到 {len(budget['broken_skills'])} 个无效死技能软链", "第六层：规则减法瘦身", "清理 `~/.gemini/config/skills/` 悬空软链", "消除无效目录污染"))
    if pr_metrics.get("source") == "github_pr" and pr_metrics.get("slowest"):
        top = pr_metrics["slowest"][0]
        proposals.append((f"PR #{top['number']} 周期最慢（{top['duration_label']}）", "第二层：CI/流水线检查", "拆解慢 PR 评论与 CI 卡点并缩短反馈环", "缩短合入耗时并减少本地并发卡顿"))
    if hot_files:
        proposals.append((f"`{hot_files[0][0]}` 近期修复密集（{hot_files[0][1]} 次）", "第一层：单测硬断言", f"为 `{hot_files[0][0]}` 补充最小回归单测", "锁定高频返工边界防止二次倒退"))
    if legacy_candidates:
        proposals.append((f"历史包袱候选 `{legacy_candidates[0][2]}`（{legacy_candidates[0][3]}）", "第三层：深模块/考古清理", "按 `team-codebase-design/COGNITIVE-AUDIT.md` 评估移除", "清理原问题已消失的旧逻辑降低认知税"))
    if not proposals:
        proposals.append(("近期未发现显著高频返工瓶颈", "第六层：保持基线", "维持当前单测与 Hook 门禁", "零额外复杂度开销"))
    return proposals


def main():
    ap = argparse.ArgumentParser(description="Periodic Retro & Codebase Audit (Prompts #7-#10)")
    ap.add_argument("--days", type=int, default=14, help="Lookback window in days (default: 14)")
    ap.add_argument("--repo", type=str, default=os.getcwd(), help="Target Git repository path")
    args = ap.parse_args()

    repo = Path(args.repo).resolve()
    agy_turns, claude_turns, counts, samples = scan_sessions(args.days)
    pr_metrics = fetch_pr_metrics(repo, args.days)
    fix_commits, hot_files, legacy_candidates, large_files = scan_repo(repo, args.days)
    budget = measure_agy_budget()
    skill_usage = scan_skill_opens(args.days)

    print(f"# 周期复盘与代码库体检报告（近 {args.days} 天）\n")
    print(f"- **扫描范围**：AGY `{agy_turns}` 轮输入 / Claude `{claude_turns}` 轮输入 / 仓库 `{repo.name}`")
    if budget:
        broken_note = f"，死软链 `{len(budget['broken_skills'])}` 个（`{', '.join(budget['broken_skills'][:5])}`）" if budget.get("broken_skills") else ""
        print(f"- **AGY 每轮基础载荷**：总计 `{budget['total_b'] / 1024:.1f} KB`（AGENTS `{budget['agents_b'] / 1024:.1f}KB` + rules `{budget['rules_b'] / 1024:.1f}KB` + plugin-rules `{budget['plugin_rules_b'] / 1024:.1f}KB` + `{budget['skill_cnt']}` 技能摘要 `{budget['skill_b'] / 1024:.1f}KB`{broken_note}）")
    if skill_usage["installed"]:
        top_used = ", ".join(f"`{k}`({v})" for k, v in list(skill_usage["opened_counts"].items())[:8]) or "无"
        print(f"- **近 {args.days} 天 AGY 技能真实打开率（No-Prose 审计）**：已装 `{len(skill_usage['installed'])}` 个，真实打开 `{len(skill_usage['opened_counts'])}` 个（Top: {top_used}），`0` 次打开躺尸候选 `{len(skill_usage['dormant'])}` 个")

    print("\n## 一、双端交互纠偏热词榜（Prompt 10 · 共性根因）\n")
    print("| 痛点分类 | AGY 命中 | Claude 命中 | 典型原句抽样 |")
    print("| :--- | :--- | :--- | :--- |")
    for label, _ in FRICTION_RULES:
        a_cnt = counts[f"AGY:{label}"]
        c_cnt = counts[f"Claude:{label}"]
        sample_str = " / ".join(samples[label][:2]).replace("|", "/") if samples[label] else "无"
        print(f"| {label} | {a_cnt} | {c_cnt} | {sample_str[:90]} |")

    print("\n## 二、最慢 PR 与卡顿瓶颈（Prompt 9）\n")
    if pr_metrics.get("source") == "github_pr":
        print(f"- **近 {args.days} 天已合并 PR**：`{pr_metrics['total']}` 个")
        if pr_metrics["slowest"]:
            print("- **合入耗时最慢 Top 5**：")
            for p in pr_metrics["slowest"]:
                tag = " [CI/容器]" if p["touches_infra"] else ""
                fix_tag = f"，内含fix:{p['internal_fixes']}" if p.get("internal_fixes") else ""
                print(f"  - `PR #{p['number']}`（耗时 `{p['duration_label']}`，评论 `{p['comments']}`，提交 `{p['commits']}`{fix_tag}{tag}）：{p['title'][:60]}")
        if pr_metrics["infra"]:
            print("- **涉及 CI / 容器 / Runner 卡顿排查候选**：")
            for p in pr_metrics["infra"]:
                print(f"  - `PR #{p['number']}`（{p['duration_label']}）：{p['title'][:60]}")
    else:
        print(f"- **本地合并提交数**：`{pr_metrics.get('total', 0)}` 笔（非 GitHub 远端或无 `gh` 响应，已退回本地 `git log --merges`）")

    print("\n## 三、代码历史演变包袱与认知成本热点（Prompts 7 & 8）\n")
    print(f"- **近期 fix/revert 提交数**：`{len(fix_commits)}` 笔")
    if hot_files:
        print("- **高频返工文件 Top 5**：")
        for path_str, cnt in hot_files[:5]:
            print(f"  - `{path_str}`（修复涉及 `{cnt}` 次）")
    if legacy_candidates:
        print("- **历史包袱候选（高修补占比或 >90 天沉睡）**：")
        for _, _, rel, reason in legacy_candidates[:5]:
            print(f"  - `{rel}`（`{reason}`）")
    if large_files:
        print("- **高认知成本/超长文件 Top 5（≥300 行）**：")
        for nlines, rel in large_files[:5]:
            print(f"  - `{rel}`（`{nlines}` 行）")

    proposals = build_proposals(counts, pr_metrics, hot_files, legacy_candidates, budget)
    print("\n## 四、动态防线固化提案表（Team Retro 六层漏斗）\n")
    print("| 序号 | 故障与失误根因 | 命中防御层级 | 具体落地动作与文件 | 预期防御收益 |")
    print("| :--- | :--- | :--- | :--- | :--- |")
    for idx, (cause, layer, action, gain) in enumerate(proposals, 1):
        print(f"| {idx} | {cause} | {layer} | {action} | {gain} |")


if __name__ == "__main__":
    main()
