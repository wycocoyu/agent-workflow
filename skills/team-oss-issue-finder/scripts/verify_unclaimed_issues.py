#!/usr/bin/env python3
"""
Deterministic 5-Point Open-Source Issue Claim & Liveness Auditor.

Combines:
1. Repo Eligibility & State Check (open, unassigned, no reservation labels, maintainer association)
2. Timeline Cross-Referenced PR Check (open & closed PRs via GitHub Timeline API)
3. Implicit Overlapping Open PR Check (keyword & file-path overlap on unlinked open PRs)
4. Full-Body Comment Claim Scan (ZERO truncation, strips '>' quotes, excludes bots, catches non-standard intent like "Two pieces I'd like to send" or "I'll do ... in one PR")
5. Claimant Fork / Branch / Commit Liveness Probe (inspects whether a verbal claimant actually opened a PR, forked the repo, created a related branch, or pushed commits since claiming)

Usage:
  # Audit one or more specific issues
  python3 verify_unclaimed_issues.py --issue QwenLM/qwen-code#15894
  python3 verify_unclaimed_issues.py --issue https://github.com/QwenLM/qwen-code/issues/15894 --json

  # Scan a repository for unclaimed issues
  python3 verify_unclaimed_issues.py --repo QwenLM/qwen-code --limit 10
  python3 verify_unclaimed_issues.py --repo QwenLM/qwen-code --label "good first issue" --limit 10
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

MAINTAINER_ROLES = {"OWNER", "MEMBER", "COLLABORATOR"}

OV_REPO_LOWER = "volcengine/openviking"
OV_HANDBOOK_MAINTAINERS_PATH = Path(
    os.path.expanduser(
        os.environ.get(
            "OV_HANDBOOK_MAINTAINERS_PATH",
            "",
        )
    )
) if os.environ.get("OV_HANDBOOK_MAINTAINERS_PATH") else Path("/nonexistent/ov-maintainers.md")
OV_REPO_LOCAL_PATH = Path(
    os.path.expanduser(os.environ.get("OV_REPO_LOCAL_PATH", "~/projects/OpenViking"))
)
OV_CONFIG_DIR = Path.home() / ".openviking"

# Built-in fallback list of known maintainers (auto-merged with live file if present)
OV_BUILTIN_MAINTAINERS = {
    "baojun-zhang", "bytedancefu", "caucherwang", "chenjw", "chenxiaobin-monkey",
    "chuanbao666", "cocolord", "dingerchen", "fengluodb", "fujiajie666",
    "hao-yu-la", "heaoxiang-ai", "hezhang-1216", "huangruiteng", "j-strawhat",
    "jiakun-lu", "kchenpengfei", "krsish", "laamginghong", "leowld",
    "linqiang391", "maojiasheng", "mijamind719", "myysy", "qin-ctx",
    "runyunzhou", "shaozegangbyte", "soda-wong", "t0saki", "vikinglbx",
    "yangxinxin-7", "yeshion23333", "yufeng201", "yuyaoyoyo-svg", "zaynjarvis",
    "zhanglistar", "zhoujh01", "zihengli-bytedance", "openviking-superagent",
}
OV_BLACKLIST_BOT_AUTHORS = {
    a.strip().lower()
    for a in os.environ.get("OSS_FINDER_BOT_AUTHORS", "").split(",")
    if a.strip()
}
OV_EXTERNAL_AUTO_LOOP_AUTHORS = {
    a.strip().lower()
    for a in os.environ.get("OSS_FINDER_AUTO_LOOP_AUTHORS", "").split(",")
    if a.strip()
}
OV_BOT_PR_BODY_RE = re.compile(
    r"(<!--\s*oss-scout-job:|authored by an ai agent;\s*no human review)",
    re.I,
)
OV_ISSUE_ORIGIN_RE = re.compile(
    r"###\s*Issue Origin\s*\n+([^\n#]+)",
    re.I,
)

RESERVATION_LABELS = {
    "assigned",
    "claimed",
    "taken",
    "in progress",
    "in-progress",
    "wip",
    "has-pr",
    "pr-open",
    "work in progress",
    "state/in-progress",
    "autofix/in-progress",
    "autofix/takeover",
    "线下活动专属",
    "to be merged",
}

COMMUNITY_PRESETS: dict[str, str] = {
    "agentscope": "agentscope-ai/agentscope",
    "qwencode": "QwenLM/qwen-code",
    "qwen-code": "QwenLM/qwen-code",
    "opencode-review": "alibaba/open-code-review",
    "open-code-review": "alibaba/open-code-review",
    "teamai": "Tencent/teamai-cli",
    "teamai-cli": "Tencent/teamai-cli",
    "weknora": "Tencent/WeKnora",
    "deerflow": "bytedance/deer-flow",
    "deer-flow": "bytedance/deer-flow",
    "ov": "volcengine/OpenViking",
    "openviking": "volcengine/OpenViking",
    "agent-memory": "TencentCloud/TencentDB-Agent-Memory",
    "tencent-agent-memory": "TencentCloud/TencentDB-Agent-Memory",
    "tencentdb-agent-memory": "TencentCloud/TencentDB-Agent-Memory",
    "pi": "earendil-works/pi",
    "pi-mono": "earendil-works/pi",
    "omp": "can1357/oh-my-pi",
    "oh-my-pi": "can1357/oh-my-pi",
    "paperclip": "paperclipai/paperclip",
    "lobehub": "lobehub/lobehub",
    "mem0": "mem0ai/mem0",
    "cua": "trycua/cua",
}

BOT_LOGIN_RE = re.compile(
    r"(\[bot\]$|[-_]bot$|robot$|^bot$|[-_]ci$|triage[-_]bot|review[-_]bot|github-actions)",
    re.I,
)

# Covers standard claims, non-standard contribution offers (e.g. QwenLM/qwen-code#15894),
# and polite pre-PR maintainer-confirmation claims (e.g. QwenLM/qwen-code#15748 & #15660)
CLAIM_INTENT_RE = re.compile(
    r"(?i)\b("
    r"i['’]?ll\s+(take|work|do|handle|fix|tackle|pick\s+up|submit|send|open|prepare)|"
    r"i\s+will\s+(take|work|do|handle|fix|tackle|pick\s+up|submit|send|open|prepare)|"
    r"can\s+i\s+(work\s+on|take|have|be\s+assigned|tackle|pick\s+up|try)|"
    r"may\s+i\s+(work\s+on|take|be\s+assigned|tackle|pick\s+up)|"
    r"(i['’]?d|i\s+would)\s+like\s+to\s+(work\s+on|take|try|tackle|pick\s+up|send|submit|propose|fix|contribute)|"
    r"pieces\s+i['’]?d\s+like\s+to\s+send|"
    r"please\s+assign|"
    r"/assign\b|"
    r"working\s+on\s+(this|it)|"
    r"i\s+(have\s+|['’]?ve\s+)?(opened|raised|submitted|created|drafted|prepared)\s+a\s+(pr|pull\s+request|fix)|"
    r"taking\s+(this|it)\s+(up|on|one)|"
    r"happy\s+to\s+(take|work|submit|send|open|fix|tackle|prepare)|"
    r"in\s+one\s+pr\b|"
    r"mark\s+it\s+`?refs\s+#\d+|"
    r"before\s+(a\s+[a-z0-9_-]+\s+fix\s+is\s+proposed|a\s+fix\s+is\s+proposed|proposing\s+a\s+[a-z0-9_-]+|opening\s+a\s+pr|submitting\s+a\s+pr)|"
    r"acceptable\s+first\s+scope|"
    r"i\s+reproduced\s+the\b|"
    r"i\s+ran\s+a\s+controlled\s+.*reproduction"
    r")"
)

FILE_PATH_RE = re.compile(
    r"(?:`|\b)([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.[A-Za-z0-9]{1,6})(?:`|\b)"
)

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "when", "does", "not",
    "are", "was", "were", "have", "has", "had", "into", "after", "before", "while",
    "bug", "feat", "chore", "fix", "issue", "error", "should", "would", "could",
    "only", "also", "more", "some", "such", "than", "then", "them", "they", "their",
    "what", "which", "where", "there", "here", "just", "like", "make", "made",
}


def gh_api(endpoint: str, paginate: bool = False, retries: int = 2, timeout: int = 18) -> Any:
    """Call `gh api` with bounded timeout and retry on transient transport errors. Returns None on 404/error."""
    cmd = ["gh", "api", endpoint]
    if paginate:
        cmd.append("--paginate")
    for attempt in range(retries + 1):
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=timeout)
        except subprocess.TimeoutExpired:
            if attempt < retries:
                time.sleep(0.5 * (attempt + 1))
                continue
            return None
        if res.returncode != 0:
            err = (res.stderr or "").lower()
            transient = any(tok in err for tok in ("eof", "timeout", "timed out", "connection reset", "502", "503", "504"))
            if transient and attempt < retries:
                time.sleep(0.5 * (attempt + 1))
                continue
            return None
        raw = res.stdout.strip()
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            # When --paginate concatenates multiple JSON arrays: `[...][...]`
            fixed = re.sub(r"\]\s*\[", ",", raw)
            try:
                return json.loads(fixed)
            except json.JSONDecodeError:
                return None
    return None


def load_ov_maintainers(handbook_path: Path = OV_HANDBOOK_MAINTAINERS_PATH) -> set[str]:
    """Load OpenViking maintainers from local ov-book if available, merged with built-in fallback."""
    maintainers = set(OV_BUILTIN_MAINTAINERS)
    if handbook_path.is_file():
        try:
            txt = handbook_path.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r"^\|\s*`([A-Za-z0-9-]+)`\s*\|", txt, re.M):
                maintainers.add(m.group(1).lower())
        except OSError:
            pass
    return maintainers


def parse_ov_issue_origin(body: str) -> str:
    """Extract OV template's Issue Origin classification from issue body."""
    m = OV_ISSUE_ORIGIN_RE.search(body or "")
    if not m:
        return "unknown"
    line = m.group(1).strip().lower()
    if "inferred" in line or "not observed" in line or "ai agent" in line:
        return "ai_inferred"
    if "observed" in line or "reproduced" in line:
        return "real_reproduced"
    return "unknown"


def classify_ov_pr(pr: dict[str, Any], ov_maintainers: set[str]) -> str:
    """Classify an OpenViking PR author/nature per OV competing-PR rules."""
    author_low = str(pr.get("author") or "").lower()
    assoc = str(pr.get("author_association") or "NONE").upper()
    body = str(pr.get("body") or "")
    if assoc in MAINTAINER_ROLES or author_low in ov_maintainers:
        return "OFFICIAL"
    if author_low in OV_BLACKLIST_BOT_AUTHORS or OV_BOT_PR_BODY_RE.search(body):
        return "BLACKLIST_BOT_PR"
    if author_low in OV_EXTERNAL_AUTO_LOOP_AUTHORS:
        return "EXTERNAL_AUTO_LOOP_PR"
    return "EXTERNAL_CONTRIBUTOR_PR"


def run_ov_local_check(
    config_dir: Path = OV_CONFIG_DIR,
    repo_dir: Path = OV_REPO_LOCAL_PATH,
    server_url: str = "http://127.0.0.1:1933",
) -> dict[str, Any]:
    """Read-only local OpenViking diagnostic (health, plugin state, log warnings, failed tasks, CLI drift).

    Never reads or outputs API keys/tokens/secrets.
    """
    diag: dict[str, Any] = {
        "repo_head": None,
        "server_health": "unreachable",
        "server_ready": "unreachable",
        "server_version": None,
        "auth_mode": None,
        "cli_user": None,
        "cli_account": None,
        "plugins_enabled": {},
        "all_plugins_disabled": None,
        "failed_tasks": [],
        "server_log_top_warnings": [],
        "hook_log_errors": {},
        "cli_binary_mtime": None,
        "alerts": [],
    }

    # 1. Repo HEAD
    if (repo_dir / ".git").exists():
        res = subprocess.run(
            ["git", "-C", str(repo_dir), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, check=False, timeout=5,
        )
        if res.returncode == 0:
            diag["repo_head"] = res.stdout.strip()

    # 2. HTTP /health, /ready, /api/v1/tasks (strict 2s timeout, read-only)
    def _http_json(path: str) -> Any:
        try:
            with urllib.request.urlopen(f"{server_url.rstrip('/')}{path}", timeout=2) as resp:
                return json.loads(resp.read().decode("utf-8", errors="ignore"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
            return None

    health = _http_json("/health")
    if isinstance(health, dict):
        diag["server_health"] = "healthy" if health.get("healthy") else str(health.get("status", "unhealthy"))
        diag["server_version"] = health.get("version")
        diag["auth_mode"] = health.get("auth_mode")
    else:
        diag["alerts"].append("Local openviking-server is not reachable at /health")

    ready = _http_json("/ready")
    if isinstance(ready, dict):
        diag["server_ready"] = str(ready.get("status", "unknown"))
        if diag["server_ready"] != "ready":
            diag["alerts"].append(f"Server /ready status is '{diag['server_ready']}'")

    tasks = _http_json("/api/v1/tasks?limit=30")
    if isinstance(tasks, dict) and isinstance(tasks.get("result"), list):
        for t in tasks["result"]:
            if not isinstance(t, dict):
                continue
            status = t.get("status")
            res_obj = t.get("result") if isinstance(t.get("result"), dict) else {}
            errs = res_obj.get("errors") if isinstance(res_obj.get("errors"), list) else []
            if status not in ("completed", "running", "pending") or errs:
                diag["failed_tasks"].append({
                    "task_id": t.get("task_id"),
                    "task_type": t.get("task_type"),
                    "status": status,
                    "error_count": len(errs),
                    "first_error": str(errs[0])[:160] if errs else "",
                })
        if diag["failed_tasks"]:
            diag["alerts"].append(f"{len(diag['failed_tasks'])} recent OV task(s) failed or reported errors")

    # 3. Safe non-secret fields from ovcli.conf
    ovcli_path = config_dir / "ovcli.conf"
    if ovcli_path.is_file():
        try:
            cfg = json.loads(ovcli_path.read_text(encoding="utf-8", errors="ignore"))
            diag["cli_user"] = cfg.get("user")
            diag["cli_account"] = cfg.get("account")
            plugin_cfg = cfg.get("plugin") if isinstance(cfg.get("plugin"), dict) else {}
            plugins_enabled = {
                k: bool(v.get("enabled"))
                for k, v in plugin_cfg.items()
                if isinstance(v, dict) and "enabled" in v
            }
            diag["plugins_enabled"] = plugins_enabled
            if plugins_enabled:
                diag["all_plugins_disabled"] = not any(plugins_enabled.values())
                if diag["all_plugins_disabled"]:
                    diag["alerts"].append(
                        "All host plugins in ovcli.conf are disabled (daily chats are not exercising OV)"
                    )
        except (OSError, json.JSONDecodeError):
            pass

    # 4. server.out.log error/warning digest (tail up to last 4000 lines for speed)
    server_log = config_dir / "logs" / "server.out.log"
    if server_log.is_file():
        try:
            lines = server_log.read_text(encoding="utf-8", errors="ignore").splitlines()[-4000:]
            counts: dict[str, int] = {}
            for ln in lines:
                if " ERROR " in ln or " WARNING " in ln or "error_code=" in ln:
                    sig = re.sub(r"^\S+\s+", "", ln)
                    sig = re.sub(r"\b(pid|request_id|trace_id|span_id)=\S+\s*", "", sig)
                    sig = sig[:110]
                    counts[sig] = counts.get(sig, 0) + 1
            top = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:5]
            diag["server_log_top_warnings"] = [{"count": c, "signature": s} for s, c in top]
        except OSError:
            pass

    # 5. Host hook logs error summary
    logs_dir = config_dir / "logs"
    if logs_dir.is_dir():
        for hp in sorted(logs_dir.glob("*-hooks.log")):
            try:
                lines = hp.read_text(encoding="utf-8", errors="ignore").splitlines()[-1000:]
                err_counts: dict[str, int] = {}
                last_ts = None
                for ln in lines:
                    try:
                        obj = json.loads(ln)
                    except json.JSONDecodeError:
                        continue
                    last_ts = obj.get("ts") or last_ts
                    stage = str(obj.get("stage") or "")
                    if "error" in stage.lower() or "fail" in stage.lower() or "fallback" in stage.lower():
                        err_counts[stage] = err_counts.get(stage, 0) + 1
                if err_counts or last_ts:
                    diag["hook_log_errors"][hp.name] = {"last_ts": last_ts, "errors": err_counts}
            except OSError:
                pass

    # 6. Local ov binary freshness
    ov_bin = Path.home() / ".local" / "bin" / "ov"
    if ov_bin.exists():
        try:
            st = ov_bin.stat()
            diag["cli_binary_mtime"] = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).strftime("%Y-%m-%d")
        except OSError:
            pass

    return diag


def parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def days_ago(ts: str | None, now: datetime) -> float | None:
    dt = parse_iso(ts)
    if dt is None:
        return None
    return round(max(0.0, (now - dt).total_seconds() / 86400.0), 1)


def is_bot_user(user: dict[str, Any] | None) -> bool:
    if not user:
        return True
    if str(user.get("type", "")).lower() == "bot":
        return True
    login = str(user.get("login", ""))
    return bool(BOT_LOGIN_RE.search(login))


def parse_issue_spec(spec: str) -> tuple[str, str, int]:
    """Parse 'owner/repo#123' or 'https://github.com/owner/repo/issues/123'."""
    m_url = re.search(r"github\.com/([^/]+)/([^/]+)/issues/(\d+)", spec)
    if m_url:
        return m_url.group(1), m_url.group(2), int(m_url.group(3))
    m_ref = re.match(r"^([^/]+)/([^#]+)#(\d+)$", spec.strip())
    if m_ref:
        return m_ref.group(1), m_ref.group(2), int(m_ref.group(3))
    raise ValueError(f"Invalid issue reference: {spec}")


def extract_keywords_and_files(title: str, body: str) -> tuple[list[str], list[str]]:
    text = f"{title}\n{body or ''}"
    files = list(dict.fromkeys(FILE_PATH_RE.findall(text)))[:10]
    words = re.findall(r"[A-Za-z_][A-Za-z0-9_.-]{3,}", title)
    keywords = []
    for w in words:
        lw = w.lower().strip(".-_")
        if lw not in STOPWORDS and len(lw) >= 4 and lw not in keywords:
            keywords.append(lw)
    return keywords[:5], files


def check_repo_eligibility(owner: str, repo: str) -> dict[str, Any]:
    """Check if the repository merges external PRs and has contribution/AI policies."""
    pulls = gh_api(f"/repos/{owner}/{repo}/pulls?state=closed&per_page=30") or []
    external_merged = 0
    if isinstance(pulls, list):
        for p in pulls:
            if p.get("merged_at") and p.get("author_association") not in {"OWNER", "MEMBER"}:
                external_merged += 1
    has_contributing = (
        gh_api(f"/repos/{owner}/{repo}/contents/CONTRIBUTING.md") is not None
        or gh_api(f"/repos/{owner}/{repo}/contents/.github/CONTRIBUTING.md") is not None
    )
    has_ai_policy = (
        gh_api(f"/repos/{owner}/{repo}/contents/AI_POLICY.md") is not None
        or gh_api(f"/repos/{owner}/{repo}/contents/.github/AI_POLICY.md") is not None
    )
    return {
        "recent_external_merged_prs_in_last_30_closed": external_merged,
        "accepts_external_prs": external_merged > 0,
        "has_contributing_md": has_contributing,
        "has_ai_policy_md": has_ai_policy,
    }


def scan_comments_full(
    comments: list[dict[str, Any]], issue_author: str, now: datetime
) -> list[dict[str, Any]]:
    """
    Scan 100% of every comment body without prefix truncation.
    Strips '>' quoted lines so quoting someone else does not count as claiming.
    """
    claims: list[dict[str, Any]] = []
    for idx, c in enumerate(comments, 1):
        user = c.get("user") or {}
        if is_bot_user(user):
            continue
        login = user.get("login", "")
        assoc = c.get("author_association", "NONE")
        body = c.get("body") or ""
        total_len = len(body)

        # Scan line by line, skipping Markdown blockquotes
        matched_lines: list[dict[str, Any]] = []
        offset = 0
        for raw_line in body.splitlines(keepends=True):
            stripped = raw_line.lstrip()
            if not stripped.startswith(">"):
                m = CLAIM_INTENT_RE.search(stripped)
                if m:
                    char_pos = offset + raw_line.find(m.group(0))
                    matched_lines.append({
                        "matched_phrase": m.group(0),
                        "line_excerpt": stripped.strip()[:200],
                        "char_offset": char_pos,
                        "total_comment_chars": total_len,
                        "beyond_300_char_truncation": char_pos >= 300,
                    })
            offset += len(raw_line)

        if matched_lines:
            claims.append({
                "comment_index": idx,
                "user": login,
                "author_association": assoc,
                "is_issue_author": login == issue_author,
                "created_at": c.get("created_at"),
                "days_ago": days_ago(c.get("created_at"), now),
                "total_comment_chars": total_len,
                "matches": matched_lines,
            })
    return claims


def probe_claimant_liveness(
    owner: str,
    repo: str,
    issue_num: int,
    claimant: str,
    claim_created_at: str | None,
    keywords: list[str],
    now: datetime,
) -> dict[str, Any]:
    """
    Check if a verbal claimant actually did any work:
    1. Open/Closed PRs by claimant in owner/repo
    2. Claimant's fork repository (claimant/repo)
    3. Branches in claimant's fork matching issue number or keywords
    4. Commits pushed by claimant in their fork since the claim comment
    """
    q_pr = urllib.parse.quote(f"repo:{owner}/{repo} is:pr author:{claimant}")
    pr_search = gh_api(f"/search/issues?q={q_pr}&per_page=10") or {}
    authored_prs = []
    for item in pr_search.get("items", []):
        authored_prs.append({
            "number": item.get("number"),
            "title": item.get("title"),
            "state": item.get("state"),
            "url": item.get("html_url"),
            "updated_days_ago": days_ago(item.get("updated_at"), now),
            "mentions_issue": str(issue_num) in f"{item.get('title', '')} {item.get('body', '')}",
        })

    # Check fork
    fork_info = gh_api(f"/repos/{claimant}/{repo}")
    fork_exists = bool(
        isinstance(fork_info, dict)
        and fork_info.get("fork") is True
        and (fork_info.get("parent") or {}).get("full_name", "").lower()
        == f"{owner}/{repo}".lower()
    )

    related_branches: list[str] = []
    recent_commits: list[dict[str, Any]] = []

    if fork_exists:
        branches = gh_api(f"/repos/{claimant}/{repo}/branches?per_page=100") or []
        other_num_re = re.compile(r"(?:pr|issue|fix|feat|bug)[/_-]?(?#)(\d{3,})", re.I)
        if isinstance(branches, list):
            for b in branches:
                bname = str(b.get("name", ""))
                bname_low = bname.lower()
                if str(issue_num) in bname_low:
                    related_branches.append(bname)
                    continue
                if bname_low.startswith(("archive/", "archived/", "old/", "backup/")):
                    continue
                m_other = other_num_re.search(bname_low)
                if m_other and m_other.group(1) != str(issue_num):
                    continue
                if len(keywords) >= 2 and sum(1 for k in keywords[:4] if k in bname_low) >= 2:
                    related_branches.append(bname)

        since_param = f"&since={claim_created_at}" if claim_created_at else ""
        commits = (
            gh_api(
                f"/repos/{claimant}/{repo}/commits?author={claimant}&per_page=10{since_param}"
            )
            or []
        )
        if isinstance(commits, list):
            for cm in commits:
                c_obj = cm.get("commit") or {}
                c_date = (c_obj.get("author") or {}).get("date")
                c_msg = (c_obj.get("message") or "").splitlines()[0][:120]
                recent_commits.append({
                    "sha": str(cm.get("sha", ""))[:7],
                    "date": c_date,
                    "days_ago": days_ago(c_date, now),
                    "message": c_msg,
                })

    claim_age = days_ago(claim_created_at, now) or 0.0
    related_prs = [p for p in authored_prs if p["mentions_issue"]]
    has_related_pr = bool(related_prs)
    has_fork_work = bool(related_branches or recent_commits)

    if has_related_pr or has_fork_work:
        liveness_status = "ACTIVE_WORK_DETECTED"
    elif claim_age >= 7.0:
        liveness_status = "STALE_GHOST_CLAIM"
    else:
        liveness_status = "RECENT_VERBAL_ONLY"

    return {
        "claimant": claimant,
        "claim_days_ago": claim_age,
        "liveness_status": liveness_status,
        "related_prs_in_repo": related_prs,
        "total_authored_prs_in_repo": len(authored_prs),
        "fork_exists": fork_exists,
        "fork_pushed_at": fork_info.get("pushed_at") if fork_exists else None,
        "related_fork_branches": related_branches,
        "commits_since_claim": recent_commits,
    }


def find_timeline_and_implicit_prs(
    owner: str,
    repo: str,
    issue_num: int,
    keywords: list[str],
    likely_files: list[str],
    now: datetime,
) -> dict[str, Any]:
    timeline = gh_api(f"/repos/{owner}/{repo}/issues/{issue_num}/timeline?per_page=100", paginate=True) or []
    linked_prs: list[dict[str, Any]] = []
    seen_pr_nums: set[int] = set()

    if isinstance(timeline, list):
        for ev in timeline:
            if not isinstance(ev, dict) or ev.get("event") != "cross-referenced":
                continue
            src_issue = (ev.get("source") or {}).get("issue") or {}
            if "pull_request" not in src_issue:
                continue
            pr_num = src_issue.get("number")
            pr_repo = (src_issue.get("repository") or {}).get("full_name", f"{owner}/{repo}")
            key = (pr_repo, pr_num)
            if pr_num and key not in seen_pr_nums:
                seen_pr_nums.add(key)
                if pr_repo.lower() == f"{owner}/{repo}".lower():
                    seen_pr_nums.add(pr_num)
                linked_prs.append({
                    "repo": pr_repo,
                    "same_repo": pr_repo.lower() == f"{owner}/{repo}".lower(),
                    "number": pr_num,
                    "title": src_issue.get("title"),
                    "state": src_issue.get("state"),
                    "author": (src_issue.get("user") or {}).get("login"),
                    "author_association": src_issue.get("author_association", "NONE"),
                    "body": (src_issue.get("body") or "")[-1200:],
                    "url": src_issue.get("html_url"),
                    "updated_days_ago": days_ago(src_issue.get("updated_at"), now),
                })

    # Implicit open PR search (unlinked PRs mentioning issue number or sharing top keywords/files)
    implicit_prs: list[dict[str, Any]] = []
    if keywords:
        q_str = f"repo:{owner}/{repo} is:pr is:open {keywords[0]}"
        if len(keywords) > 1:
            q_str += f" {keywords[1]}"
        q_enc = urllib.parse.quote(q_str)
        res = gh_api(f"/search/issues?q={q_enc}&per_page=3") or {}
        wanted_files = set(likely_files)
        for item in res.get("items", []):
            pnum = item.get("number")
            if not pnum or pnum in seen_pr_nums or is_bot_user(item.get("user")):
                continue
            shared_files: list[str] = []
            if wanted_files:
                pr_files = gh_api(f"/repos/{owner}/{repo}/pulls/{pnum}/files?per_page=100") or []
                if isinstance(pr_files, list):
                    fnames = {f.get("filename") for f in pr_files if isinstance(f, dict)}
                    shared_files = sorted(fnames & wanted_files)
            implicit_prs.append({
                "number": pnum,
                "title": item.get("title"),
                "author": (item.get("user") or {}).get("login"),
                "author_association": item.get("author_association", "NONE"),
                "url": item.get("html_url"),
                "updated_days_ago": days_ago(item.get("updated_at"), now),
                "shared_files": shared_files,
            })

    return {
        "timeline_linked_prs": linked_prs,
        "implicit_keyword_open_prs": implicit_prs,
    }


def audit_issue(
    owner: str,
    repo: str,
    issue_num: int,
    now: datetime | None = None,
    ov_maintainers: set[str] | None = None,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    is_ov = f"{owner}/{repo}".lower() == OV_REPO_LOWER
    if is_ov and ov_maintainers is None:
        ov_maintainers = load_ov_maintainers()

    issue = gh_api(f"/repos/{owner}/{repo}/issues/{issue_num}")
    if not isinstance(issue, dict) or "number" not in issue:
        return {
            "issue_ref": f"{owner}/{repo}#{issue_num}",
            "verdict": "ERROR_NOT_FOUND",
            "summary": "Issue not found or inaccessible via gh api.",
        }

    state = issue.get("state", "unknown")
    locked = bool(issue.get("locked"))
    assignees = [
        a.get("login") for a in (issue.get("assignees") or []) if not is_bot_user(a)
    ]
    labels = [lbl.get("name", "") for lbl in (issue.get("labels") or [])]
    res_labels = [l for l in labels if l.lower() in RESERVATION_LABELS]
    author = (issue.get("user") or {}).get("login", "")
    author_assoc = issue.get("author_association", "NONE")

    title = issue.get("title") or ""
    body = issue.get("body") or ""
    issue_origin = parse_ov_issue_origin(body) if is_ov else "n/a"
    keywords, likely_files = extract_keywords_and_files(title, body)

    comments_raw = (
        gh_api(f"/repos/{owner}/{repo}/issues/{issue_num}/comments?per_page=100", paginate=True)
        if issue.get("comments", 0) > 0
        else []
    ) or []
    claims = scan_comments_full(comments_raw if isinstance(comments_raw, list) else [], author, now)

    pr_checks = find_timeline_and_implicit_prs(owner, repo, issue_num, keywords, likely_files, now)
    open_same_repo_prs = [
        p for p in pr_checks["timeline_linked_prs"] if p["same_repo"] and p["state"] == "open"
    ]
    if is_ov and open_same_repo_prs:
        for p in open_same_repo_prs:
            p["ov_pr_class"] = classify_ov_pr(p, ov_maintainers or OV_BUILTIN_MAINTAINERS)

    # Probe liveness for every distinct claimant
    claimant_probes: list[dict[str, Any]] = []
    seen_claimants: set[str] = set()
    for cl in claims:
        u = cl["user"]
        if u and u not in seen_claimants:
            seen_claimants.add(u)
            claimant_probes.append(
                probe_claimant_liveness(
                    owner, repo, issue_num, u, cl["created_at"], keywords, now
                )
            )

    # Determine final verdict
    blockers: list[str] = []
    notes: list[str] = []

    if state != "open" or locked:
        verdict = "TAKEN_OR_CLOSED"
        blockers.append(f"Issue state={state}, locked={locked}")
    elif assignees:
        verdict = "TAKEN_ASSIGNED"
        blockers.append(f"Assigned to: {', '.join(assignees)}")
    elif res_labels:
        verdict = "TAKEN_RESERVED_LABEL"
        blockers.append(f"Reservation label present: {', '.join(res_labels)}")
    elif open_same_repo_prs:
        if is_ov:
            pr_classes = [p.get("ov_pr_class", "EXTERNAL_CONTRIBUTOR_PR") for p in open_same_repo_prs]
            pr_strs = [f"#{p['number']} by {p['author']} [{p.get('ov_pr_class')}]" for p in open_same_repo_prs]
            if any(c == "OFFICIAL" for c in pr_classes):
                verdict = "TAKEN_OFFICIAL_PR"
                blockers.append(f"Official open PR(s) in repo: {', '.join(pr_strs)}")
            elif all(c == "BLACKLIST_BOT_PR" for c in pr_classes):
                verdict = "AVAILABLE_BOT_PR"
                notes.append(
                    f"Only blacklisted scout-bot PR(s) open ({', '.join(pr_strs)}); per OV rules treat as unclaimed after local repro + ov-book check"
                )
            elif all(c in {"BLACKLIST_BOT_PR", "EXTERNAL_AUTO_LOOP_PR"} for c in pr_classes):
                verdict = "REVIEWABLE_AUTO_PR"
                notes.append(
                    f"External auto-loop PR(s) open ({', '.join(pr_strs)}); reproduce locally and review via ov-book before deciding to supersede"
                )
            else:
                verdict = "TAKEN_OPEN_PR"
                blockers.append(f"External open PR(s) in repo: {', '.join(pr_strs)}")
        else:
            verdict = "TAKEN_OPEN_PR"
            pr_strs = [f"#{p['number']} by {p['author']}" for p in open_same_repo_prs]
            blockers.append(f"Open linked PRs in repo: {', '.join(pr_strs)}")
    elif claimant_probes:
        active_probes = [
            p for p in claimant_probes if p["liveness_status"] == "ACTIVE_WORK_DETECTED"
        ]
        recent_probes = [
            p for p in claimant_probes if p["liveness_status"] == "RECENT_VERBAL_ONLY"
        ]
        stale_probes = [
            p for p in claimant_probes if p["liveness_status"] == "STALE_GHOST_CLAIM"
        ]

        if active_probes:
            verdict = "TAKEN_ACTIVE_CLAIMANT"
            for p in active_probes:
                blockers.append(
                    f"Claimant {p['claimant']} has active PR/fork work (branches={p['related_fork_branches']}, commits={len(p['commits_since_claim'])})"
                )
        elif recent_probes:
            verdict = "CAUTION_RECENT_VERBAL_CLAIM"
            for p in recent_probes:
                notes.append(
                    f"{p['claimant']} expressed intent {p['claim_days_ago']}d ago (0 PRs, 0 fork branches/commits so far)"
                )
        else:
            verdict = "AVAILABLE_GHOST_CLAIMED"
            for p in stale_probes:
                notes.append(
                    f"Ghost claim: {p['claimant']} expressed intent {p['claim_days_ago']}d ago, but has 0 PRs and 0 fork branches/commits"
                )
    else:
        verdict = "CLEAR_UNCLAIMED"
        notes.append("0 assignees, 0 open linked PRs, 0 claim comments across full comment bodies")

    return {
        "issue_ref": f"{owner}/{repo}#{issue_num}",
        "url": issue.get("html_url"),
        "title": title,
        "state": state,
        "issue_origin": issue_origin,
        "created_days_ago": days_ago(issue.get("created_at"), now),
        "updated_days_ago": days_ago(issue.get("updated_at"), now),
        "author": author,
        "author_association": author_assoc,
        "is_maintainer_filed": author_assoc in MAINTAINER_ROLES,
        "labels": labels,
        "assignees": assignees,
        "verdict": verdict,
        "blockers": blockers,
        "notes": notes,
        "extracted_keywords": keywords,
        "extracted_files": likely_files,
        "timeline_linked_prs": pr_checks["timeline_linked_prs"],
        "implicit_keyword_open_prs": pr_checks["implicit_keyword_open_prs"],
        "comment_claims": claims,
        "claimant_liveness": claimant_probes,
    }


def format_ov_local_markdown(diag: dict[str, Any]) -> list[str]:
    lines: list[str] = ["## Local OpenViking Diagnostics"]
    lines.append(
        f"- **Repo HEAD**: `{diag.get('repo_head') or 'unknown'}` | "
        f"**Server**: `{diag.get('server_health')}` (ready=`{diag.get('server_ready')}`, "
        f"version=`{diag.get('server_version')}`, auth=`{diag.get('auth_mode')}`)"
    )
    lines.append(
        f"- **CLI Config**: user=`{diag.get('cli_user')}`, account=`{diag.get('cli_account')}` | "
        f"**ov binary mtime**: `{diag.get('cli_binary_mtime') or 'missing'}`"
    )
    if diag.get("plugins_enabled"):
        p_str = ", ".join(f"{k}={'on' if v else 'off'}" for k, v in sorted(diag["plugins_enabled"].items()))
        lines.append(f"- **Host Plugins**: {p_str}")
    if diag.get("alerts"):
        for a in diag["alerts"]:
            lines.append(f"- **Alert**: {a}")
    if diag.get("failed_tasks"):
        lines.append(f"- **Failed/Error Tasks ({len(diag['failed_tasks'])})**:")
        for t in diag["failed_tasks"][:5]:
            lines.append(
                f"  - `{t['task_type']}` status=`{t['status']}` errors={t['error_count']} `{t['first_error']}`"
            )
    if diag.get("server_log_top_warnings"):
        lines.append("- **Server Log Top Warnings/Errors**:")
        for w in diag["server_log_top_warnings"]:
            lines.append(f"  - `{w['count']}x` `{w['signature']}`")
    if diag.get("hook_log_errors"):
        for fname, info in diag["hook_log_errors"].items():
            if info.get("errors"):
                e_str = ", ".join(f"{k}={v}" for k, v in info["errors"].items())
                lines.append(f"- **Hook Log (`{fname}`, last={info.get('last_ts')})**: {e_str}")
    lines.append("")
    return lines


def format_markdown_report(
    results: list[dict[str, Any]],
    eligibility: dict[str, Any] | None = None,
    local_ov_diag: dict[str, Any] | None = None,
) -> str:
    lines: list[str] = []
    if local_ov_diag:
        lines.extend(format_ov_local_markdown(local_ov_diag))
    if eligibility:
        lines.append("## Repository Contribution Eligibility")
        lines.append(
            f"- **Accepts External PRs**: `{eligibility['accepts_external_prs']}` "
            f"({eligibility['recent_external_merged_prs_in_last_30_closed']}/30 recent closed PRs merged from outside contributors)"
        )
        lines.append(
            f"- **CONTRIBUTING.md**: `{eligibility['has_contributing_md']}` | "
            f"**AI_POLICY.md**: `{eligibility['has_ai_policy_md']}`"
        )
        lines.append("")

    if not results:
        return "\n".join(lines)

    has_ov = any(r.get("issue_origin") not in (None, "n/a") for r in results)
    lines.append("## Issue Audit Summary")
    lines.append("")
    if has_ov:
        lines.append("| Issue | Verdict | Origin | Linked Open PRs | Verbal Claims | Claimant Liveness |")
        lines.append("|---|---|---|---|---|---|")
    else:
        lines.append("| Issue | Verdict | Maintainer Filed | Linked Open PRs | Verbal Claims | Claimant Fork/PR Liveness |")
        lines.append("|---|---|---|---|---|---|")
    for r in results:
        if r.get("verdict") == "ERROR_NOT_FOUND":
            lines.append(f"| `{r['issue_ref']}` | `{r['verdict']}` | - | - | - | - |")
            continue
        open_prs = [p for p in r["timeline_linked_prs"] if p["same_repo"] and p["state"] == "open"]
        if open_prs and has_ov:
            pr_cell = ", ".join(
                f"#{p['number']}({p.get('author')}:{p.get('ov_pr_class', '?')})" for p in open_prs
            )
        else:
            pr_cell = str(len(open_prs))
        claims_str = (
            ", ".join(
                f"{c['user']} ({c['days_ago']}d ago, offset {c['matches'][0]['char_offset']}/{c['total_comment_chars']})"
                for c in r["comment_claims"]
            )
            or "None"
        )
        liveness_str = (
            ", ".join(
                f"{p['claimant']}: {p['liveness_status']} (related_PRs={len(p['related_prs_in_repo'])}, fork_branches={len(p['related_fork_branches'])}, commits={len(p['commits_since_claim'])})"
                for p in r["claimant_liveness"]
            )
            or "N/A"
        )
        col3 = f"`{r.get('issue_origin', 'unknown')}`" if has_ov else f"`{r['is_maintainer_filed']}` ({r['author_association']})"
        lines.append(
            f"| [{r['issue_ref']}]({r['url']}) | **`{r['verdict']}`** | {col3} | {pr_cell} | {claims_str} | {liveness_str} |"
        )

    lines.append("")
    for r in results:
        if r.get("verdict") == "ERROR_NOT_FOUND":
            continue
        lines.append(f"### {r['issue_ref']}: {r['title']}")
        origin_suffix = f" | **Origin**: `{r.get('issue_origin')}`" if has_ov else ""
        lines.append(f"- **Verdict**: `{r['verdict']}`{origin_suffix}")
        lines.append(f"- **URL**: {r['url']}")
        lines.append(
            f"- **Author**: `{r['author']}` (`{r['author_association']}`) | "
            f"**Created**: {r['created_days_ago']}d ago | **Updated**: {r['updated_days_ago']}d ago"
        )
        if r["blockers"]:
            for b in r["blockers"]:
                lines.append(f"- **Blocker**: {b}")
        if r["notes"]:
            for n in r["notes"]:
                lines.append(f"- **Finding**: {n}")
        if r["comment_claims"]:
            for c in r["comment_claims"]:
                for m in c["matches"]:
                    trunc_tag = " [BEYOND 300-CHAR TRUNCATION]" if m["beyond_300_char_truncation"] else ""
                    lines.append(
                        f"- **Comment Claim (`{c['user']}`, {c['days_ago']}d ago, char {m['char_offset']}/{m['total_comment_chars']}{trunc_tag})**: `{m['line_excerpt']}`"
                    )
        if r["claimant_liveness"]:
            for p in r["claimant_liveness"]:
                lines.append(
                    f"- **Liveness Probe (`{p['claimant']}`)**: status=`{p['liveness_status']}`, "
                    f"related_prs={len(p['related_prs_in_repo'])}, fork_exists=`{p['fork_exists']}`, "
                    f"related_branches={p['related_fork_branches']}, commits_since_claim={len(p['commits_since_claim'])}"
                )
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit GitHub issues for true unclaimed availability and claimant fork liveness.")
    ap.add_argument("--issue", action="append", help="Issue ref (owner/repo#123 or URL). Can be passed multiple times.")
    ap.add_argument("--repo", action="append", help="Target repository (owner/repo) to scan open unassigned issues.")
    ap.add_argument(
        "--community",
        action="append",
        help="Target community preset alias (agentscope, qwencode, opencode-review, teamai, weknora, deerflow, ov, ...). Can be passed multiple times.",
    )
    ap.add_argument("--label", help="Optional label filter when scanning --repo/--community (e.g. 'good first issue').")
    ap.add_argument("--limit", type=int, default=5, help="Max issues to audit per repo when scanning (default: 5).")
    ap.add_argument("--workers", type=int, default=4, help="Concurrent workers for issue auditing (default: 4).")
    ap.add_argument(
        "--ov-local-check",
        action="store_true",
        help="Run read-only local OpenViking diagnostics (auto-enabled when scanning --community ov).",
    )
    ap.add_argument(
        "--no-local-check",
        action="store_true",
        help="Disable automatic local OpenViking diagnostics when scanning ov.",
    )
    ap.add_argument("--json", action="store_true", help="Output raw JSON instead of Markdown report.")
    args = ap.parse_args()

    target_repos: list[str] = list(args.repo or [])
    if args.community:
        for alias in args.community:
            key = alias.strip().lower()
            if key not in COMMUNITY_PRESETS:
                valid = ", ".join(sorted(COMMUNITY_PRESETS.keys()))
                ap.error(f"Unknown --community '{alias}'. Valid presets: {valid}")
            resolved = COMMUNITY_PRESETS[key]
            if resolved not in target_repos:
                target_repos.append(resolved)

    if not args.issue and not target_repos and not args.ov_local_check:
        ap.error("Provide at least one --issue, --repo, --community, or --ov-local-check.")

    now = datetime.now(timezone.utc)
    results: list[dict[str, Any]] = []
    eligibility: dict[str, Any] | None = None
    is_ov_target = any(r.lower() == OV_REPO_LOWER for r in target_repos) or any(
        OV_REPO_LOWER in spec.lower() for spec in (args.issue or [])
    )
    ov_maintainers = load_ov_maintainers() if is_ov_target else None
    local_ov_diag = (
        run_ov_local_check()
        if (args.ov_local_check or (is_ov_target and not args.no_local_check))
        else None
    )

    if args.issue:
        specs = [parse_issue_spec(spec) for spec in args.issue]
        if specs and eligibility is None:
            eligibility = check_repo_eligibility(specs[0][0], specs[0][1])
        max_w = max(1, min(args.workers, len(specs)))
        if max_w > 1:
            with ThreadPoolExecutor(max_workers=max_w) as pool:
                results.extend(
                    pool.map(lambda s: audit_issue(s[0], s[1], s[2], now, ov_maintainers), specs)
                )
        else:
            for owner, repo, num in specs:
                results.append(audit_issue(owner, repo, num, now, ov_maintainers))

    for repo_spec in target_repos:
        owner, repo = repo_spec.split("/", 1)
        eligibility = check_repo_eligibility(owner, repo)
        q_parts = [f"repo:{owner}/{repo}", "is:issue", "is:open", "no:assignee"]
        if args.label:
            q_parts.append(f'label:"{args.label}"')
        q_enc = urllib.parse.quote(" ".join(q_parts))
        search_res = gh_api(f"/search/issues?q={q_enc}&per_page={args.limit}&sort=updated&order=desc") or {}
        issue_nums = [item["number"] for item in search_res.get("items", [])[: args.limit]]
        max_w = max(1, min(args.workers, len(issue_nums) or 1))
        if max_w > 1:
            with ThreadPoolExecutor(max_workers=max_w) as pool:
                results.extend(
                    pool.map(lambda n: audit_issue(owner, repo, n, now, ov_maintainers), issue_nums)
                )
        else:
            for num in issue_nums:
                results.append(audit_issue(owner, repo, num, now, ov_maintainers))

    if args.json:
        payload: dict[str, Any] = {"eligibility": eligibility, "results": results}
        if local_ov_diag is not None:
            payload["local_ov_diagnostics"] = local_ov_diag
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(format_markdown_report(results, eligibility, local_ov_diag))

    return 0


if __name__ == "__main__":
    sys.exit(main())
