# agent-workflow

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![CI](https://github.com/wycocoyu/agent-workflow/actions/workflows/ci.yml/badge.svg)](https://github.com/wycocoyu/agent-workflow/actions/workflows/ci.yml)

**Production-hardened AI Coding Agent Workflow: Deterministic Guard Hooks, 29 Modular Skills, Multi-Agent Rules & Git Worktree Lifecycle CLI.**

一套经过高强度实战打磨的多终端 AI 编程 Agent 工程工作流（适配 **Antigravity / AGY**、**Claude Code**、**Codex CLI**、**Cursor** 等），把软性 Prompt 约定升级为**确定性物理 Hooks 防线 + 模块化 Skills + Worktree 三态生命周期管理**。

---

## Core Philosophy · 核心设计理念

Relying purely on system prompts fails under long contexts. This repository enforces engineering discipline with four deterministic layers:

只靠提示词约束在长上下文中必然漂移。本仓库将核心纪律下沉为四层确定性工程防线：

1. **Prove-It-Works Guard (`hooks/prove_it_works_core.py`)**: Physically intercepts agents claiming "fixed / all tests passed" without fresh test execution evidence after the latest code edit.
2. **Primary-Checkout & Tester Isolation (`hooks/tester-guard.py` + `scripts/wt-ctl`)**: Blocks direct edits inside a repo's primary `main`/`master` checkout (enforcing clean `git worktree` isolation) and stops `tester` subagents from modifying product source code.
3. **Single Source of Truth Rules (`rules/team-rules.md` + `rules/session-start.py`)**: Maintain cross-agent rules in one file and automatically project lightweight resident subsets to AGY, Claude Code, Codex, and Cursor.
4. **Composable Skills (`skills/`)**: 29 focused, battle-tested `SKILL.md` playbooks covering architecture grilling, deep-module design, bug diagnosis, 3-axis code review, retro defense loops, OSS issue hunting, and multi-terminal collaboration.

---

## Repository Layout · 目录结构

```text
agent-workflow/
├── hooks/                          # Deterministic PreToolUse / Stop / Invocation guards
│   ├── hooks.example.json          # Antigravity (AGY) hooks template
│   ├── claude-hooks.example.json   # Claude Code settings.json hooks snippet
│   ├── prove_it_works_core.py      # Anti-hallucination verification engine
│   ├── prove-it-works-*.py         # SessionStart / PreInvocation / PostInvocation / Stop wrappers
│   ├── tester-guard.py             # Primary-checkout edit blocker & tester write boundary
│   ├── browser-guard.py            # Unified browser automation routing guard (AGY + Claude/Codex)
│   ├── session-naming-check.py     # Session title convention guard (MMDD | Category | Topic)
│   ├── notify-stop.sh              # Idle turn webhook notification script
│   └── test_*.py                   # Unit tests for hooks
├── rules/                          # Cross-agent resident rules & generator
│   ├── team-rules.md               # Single source of truth engineering standards
│   ├── session-start.py            # Host-specific SessionStart injector & AGY resident sync
│   ├── response-style.md           # Attention-friendly concise output rules
│   └── verify-before-recommend.md  # 5-point evidence checklist before recommendations
├── agents/                         # Per-host thin router instructions & subagent prompts
│   ├── agy/                        # AGENTS.md, worker-contract.md, subagents (coder/research/scout/tester)
│   ├── claude/                     # CLAUDE.md, output-styles (attention-kind/rundown/spartan)
│   └── codex/                      # AGENTS.md
├── skills/                         # 29 curated general-purpose Agent Skills
└── scripts/                        # Engineering CLIs, installer & secret hygiene scanner
    ├── install.py                  # Cross-host symlink installer (--target agy|claude|codex|all)
    ├── audit-secrets.py            # Public-repo privacy & secret scanner (CI gate)
    ├── wt-ctl                      # Git Worktree lifecycle CLI (new / audit / park / resume)
    ├── worktree-audit.sh           # Quick worktree audit wrapper
    ├── decision-log.sh             # Structured decision log appender
    └── agy-rename / agy-spawn / agy-project
```

---

## Deterministic Hooks · 物理防线一览

| Hook | Trigger | What It Enforces |
| :--- | :--- | :--- |
| `prove-it-works-*.py` | `SessionStart` / `PreInvocation` / `PostInvocation` / `Stop` | Blocks false completion claims when code/UI changed without fresh verification evidence after the last edit |
| `tester-guard.py` | `PreToolUse` | Blocks direct edits on remote-backed primary checkouts (enforces `wt-ctl new`), and prevents `tester` subagents from editing product code |
| `browser-guard.py` | `PreToolUse` | Optional guard to block built-in browser/Playwright MCPs and unify browser automation onto a single CLI (e.g. `tabbit-cli`) |
| `session-naming-check.py` | `PreInvocation` / `Stop` | Enforces clean session naming (`MMDD \| 分类 \| 主题`, no `#` prefixes) |
| `notify-stop.sh` | `Stop` | Sends a non-blocking webhook card notification when a long turn reaches `fullyIdle` |

---

## Curated Skills Catalog · 29 个精选 Skills

### Architecture & Design · 架构与设计
- `team-grilling` — Stress-test requirements & technical plans via Grill decision trees or Council multi-model synthesis.
- `team-codebase-design` — Deep-module design (small interface hiding complexity) & archaeological simplification audit.
- `team-improve-codebase-architecture` — Scan codebase for deepening opportunities with interactive HTML reports.
- `team-architecture-boundaries` — System & service boundary decomposition, Single Writer ownership & consistency trade-offs.
- `team-domain-modeling` — Ubiquitous language alignment, `CONTEXT.md`, and ADR authoring.
- `team-app-feature-reverse` — 3-stage routing for OSS source dissection, packaged app inspection, and reverse engineering.

### Debugging, Review & Verification · 排障、评审与验证
- `team-diagnosing-bugs` — Evidence-first bug & performance regression loop (reproducible red test before hypotheses).
- `team-review-governance` — 3-in-1 independent review (Spec Fidelity + Fowler Code Smells + Reuse & Simplification).
- `team-verify-app` — Generate and maintain project-level `verify-<app>` skills & user-centric Feature Maps.
- `team-retro` — 6-layer deterministic defense funnel converting incidents into tests, linters, and hook gates (`retro-audit.py`, `lint_diff_guard.py`).
- `team-pr-visual-verify` — Real-service UI screenshot capture + visual comparison tables for frontend PRs.
- `resolving-merge-conflicts` — Safe Git merge/rebase conflict resolution playbook.

### Collaboration & Open Source · 跨端协作与开源贡献
- `team-handoff` — Pause safely, reconcile decision logs, and emit high-signal handoff briefs across terminals/sessions.
- `team-orca-collab` — Multi-terminal spawning, task dispatch, and transcript recovery (`agent-spawn.sh`, `agent-ask.sh`, `agent-replies.sh`).
- `team-herdr-cli` — Native Herdr terminal host management (spaces, splits, background process trees).
- `team-oss-issue-finder` — Verify truly unclaimed GitHub OSS issues (Timeline PRs, implicit overlap PRs, fork/commit liveness checks).
- `team-github-bilingual` — Bilingual GitHub Issue/PR/Review formatting (English body + collapsible Chinese translation).

### Expression & Docs · 表达与文档治理
- `team-attention-span` — Plain-language, scannable writing foundation.
- `team-i-have-adhd` — Bottom-line-first reply shape with explicit summary & next-step blocks.
- `team-human-writing` — Natural, human-sounding Chinese writing & editing discipline.
- `team-tldr` — Faithful compression of long documents, transcripts, and chats without altering facts.
- `team-lark-doc-governance` — Feishu/Lark Docx & Wiki write governance with revision diff and read-back verification.

### Automation & Platform Toolkits · 工具与专项
- `team-1password-secrets` — Runtime secret injection via `op run` / `op read` (zero plaintext in files or logs).
- `team-agent-reach` — Specialized read-only platform search/fetch routing.
- `team-tabbit-group` — Batch open & group URLs into named color tab groups in Tabbit browser.
- `team-miniprogram-verify` & `miniprogram-dev-playbooks` — WeChat MiniProgram local/device integration, redacted screenshots & verification.
- `utm-windows-test` — Control Windows VMs from macOS hosts via UTM CLI (`utmctl`) without GBK garbling or TCC hangs.
- `douyin-video-transcript` — Douyin video/post extraction & segmented audio transcription pipeline.

---

## Quick Start · 快速上手

### 1. Clone & Preview Installation

```bash
git clone https://github.com/wycocoyu/agent-workflow.git ~/agent-workflow
cd ~/agent-workflow

# Preview symlinks without modifying your local config
python3 scripts/install.py --target agy --dry-run
```

### 2. Install Symlinks

```bash
# Antigravity (AGY): links skills, hooks, rules, subagents, CLIs & syncs team-resident.md
python3 scripts/install.py --target agy

# Claude Code: links skills & output-styles
python3 scripts/install.py --target claude

# Codex CLI: links skills
python3 scripts/install.py --target codex

# Or install for all supported hosts
python3 scripts/install.py --target all
```

> Add `~/.gemini/bin` to your `PATH` to use `wt-ctl`, `agy-rename`, `agy-spawn`, and `agy-project` directly.

### 3. Enable Hooks (Optional & Selective)

- **Antigravity (AGY)**: Copy or merge the guards you want from [`hooks/hooks.example.json`](hooks/hooks.example.json) into `~/.gemini/config/hooks.json`.
- **Claude Code**: Merge [`hooks/claude-hooks.example.json`](hooks/claude-hooks.example.json) into `~/.claude/settings.json` (set `AGENT_WORKFLOW_HOME` in your shell env).

### 4. Manage Worktrees with `wt-ctl`

```bash
# Create an isolated worktree branched cleanly from latest upstream/origin main
wt-ctl new fix/login-race --repo ~/projects/my-app

# Audit all worktrees (detect dirty, unpushed, merged, or idle open-PR worktrees)
wt-ctl audit --repo ~/projects/my-app

# Safely park merged or idle clean+pushed PR worktrees to reclaim disk space (remote PR stays intact)
wt-ctl park --repo ~/projects/my-app --apply

# Restore a parked PR worktree in 1 second when reviewers request changes
wt-ctl resume 123 --repo ~/projects/my-app
```

---

## Customization & Env Vars · 环境变量配置

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `AGENT_WORKFLOW_HOME` | `~/agent-workflow` | Root path of your cloned workflow repository |
| `AGENT_WORKFLOW_EXEMPT_REPOS` | `agent-workflow` | Comma-separated single-branch repo names exempt from primary-checkout edit blocking |
| `WT_CTL_SCAN_ROOTS` | `~/dev:~/projects` | Colon-separated root directories scanned by `wt-ctl audit --all` / `park --all` |
| `WT_CTL_GH_BIN` | `gh` | Override GitHub CLI binary used by `wt-ctl` |
| `BROWSER_GUARD_EXTRA_BLOCKED` | *(empty)* | Extra comma-separated browser tool/MCP names blocked by `hooks/browser-guard.py` |
| `OSS_FINDER_BOT_AUTHORS` | *(empty)* | Comma-separated bot usernames treated as unclaimed in `team-oss-issue-finder` |
| `OSS_FINDER_AUTO_LOOP_AUTHORS` | *(empty)* | Comma-separated automated PR authors flagged for review in `team-oss-issue-finder` |
| `DOUYIN_GDRIVE_FOLDER_ID` | *(empty)* | Optional Google Drive folder ID for `douyin-video-transcript` batch archiving |

---

## Verification & Hygiene Audit · 测试与安全审计

Before committing or publishing changes, run both the built-in unit tests and the public-repo hygiene scanner:

```bash
# 1. Verify zero hardcoded user paths, tokens, internal domains, or private emails
python3 scripts/audit-secrets.py

# 2. Run all 59 unit tests across hooks, wt-ctl, and skill scripts
python3 -m unittest \
  hooks/test_prove_it_works.py \
  hooks/test_browser_guard.py \
  scripts/test_wt_ctl.py \
  skills/team-oss-issue-finder/scripts/test_verify_unclaimed_issues.py \
  skills/team-retro/scripts/test_retro_audit.py \
  skills/team-retro/scripts/test_lint_diff_guard.py \
  skills/douyin-video-transcript/scripts/test_pipeline.py -v
```

---

## License

MIT © [wycocoyu](https://github.com/wycocoyu)
