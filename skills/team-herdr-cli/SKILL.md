---
name: team-herdr-cli
description: '[终端宿主操控] 使用 Herdr 原生 CLI（hc 与 herdr-app）管理持久化终端、分屏、项目空间（Spaces）、标签页、父子子进程树（hc run --bg / hc wait --children）、操控相邻窗格（如 SSH 终端 t15）、窗口截图与 UI 插件校验。当身处 Herdr 终端（存在 $HC_TERMINAL_ID）、用户提到 Herdr / hc / herdr-app / 分屏 / 新建项目空间 / 终端皮肤，或需在 Herdr 内直接操控相邻窗格时使用。跨软件长报告交接（AGY ↔ Claude ↔ Codex）走 team-orca-collab（agent-ask.sh / agent-replies.sh）。'
---

# Herdr CLI（`hc` + `herdr-app`）

本文件是 Herdr 桌面工作台与守护进程的**按需发现入口（Discovery Stub）**。完整且与当前安装二进制版本严格对齐的命令手册由二进制自身实时输出，因此绝不会与本机版本漂移。

> **职责边界（与 `orca-cli` 及 `team-orca-collab` 的分工）**
> - **正在使用 Herdr（存在环境变量 `$HC_TERMINAL_ID` 或目标为 `t2`、`t1c` 等十六进制编号）且要操作终端本身**（细粒度分屏、管理 Space/Tab、同机派生受管子进程、操控隔壁已登录 MFA 的 SSH 窗格、远程 `--on <machine>`、改布局或截图）：使用本技能（`team-herdr-cli`）。
> - **正在使用 Orca（存在 `$ORCA_TERMINAL_HANDLE` 或目标为 `term_xxx`）且要操作 Orca 自身功能**：使用 `orca-cli`。
> - **跨宿主一键开新终端、长任务派发（`/tmp/orca-handoff/*.md`）、防 `continued-in` 断链与拉取历史对话 JSONL**：统一使用 `team-orca-collab` 三件套——`~/.claude/herdr-spawn.sh`（或 `orca-spawn.sh` / `agent-spawn.sh` 开新终端）、`~/.claude/agent-ask.sh`（派活等产物）与 `~/.claude/agent-replies.sh`（读历史回复）。

---

## 1. 执行前先加载当前二进制内置权威手册

Herdr 由两个各司其职的 CLI 组成（二进制位于 `~/.local/bin/`）：

1. **操作终端、进程、父子 Agent、跨窗格发命令与等待（用 `hc`）**：
   ```bash
   ~/.local/bin/hc --skill
   ```
2. **操作桌面窗口、Spaces、Tabs、Panes 分屏、切换布局、校验插件与截图（用 `herdr-app`）**：
   ```bash
   ~/.local/bin/herdr-app --skill
   ```

> **防踩坑警示**：
> - 当前终端在 Herdr 中的自身地址存放在环境变量 **`$HC_TERMINAL_ID`**（如 `t2`，不是 `$HC_TERMINAL`，也不是 Pane ID `p...`）。
> - 严禁直接照搬开源源码仓 `skills/herdr/SKILL.md` 中的旧版 TUI `herdr` 命令（`HERDR_ENV=1`），本机运行的是新版 GPUI 桌面端（`herdr-app` + `hc`）。
> - 严禁裸跑不带参数的 `herdr-app`（会强行唤起窗口抢焦点）或裸跑 `hc`（会进入交互式 TUI 选择器）。探查状态统一用 `hc ls --all --json`、`herdr-app ls`、`herdr-app status`。

---

## 2. 本机高频操作速查与本地定制约定

```bash
# 1. 查看所有存活与历史终端（注意：终端编号 t1..tN 单调递增永不复用，防发错窗口）
~/.local/bin/hc ls --all --json
~/.local/bin/herdr-app ls

# 2. 同屏操控隔壁终端（例如操控已手工完成堡垒机 / SSH MFA 登录的窗格 t15）
~/.local/bin/hc send t15 "hostname && docker ps"
~/.local/bin/hc read --lines 60 t15

# 3. 使用预置模板在后台派生受管子 Agent（完成时自动向父终端推送 <hc> 通知）
~/.local/bin/hc templates   # 当前已配：reviewer (codex) / claude-worker (claude)
~/.local/bin/hc run --bg --name review --cwd "$PWD" reviewer "只读审查当前改动，完成后用 hc send $HC_TERMINAL_ID 汇报"
~/.local/bin/hc wait --children any

# 4. 本机定制双暗黑布局与 UI 验真（严禁直接改内置 main / mods/pane，重启会被覆盖）
# - main-id：左侧按项目分类显示 [tN] + Working/Idle 状态徽标（mods/agents-id），分屏顶栏显示 会话名 + [tN]（mods/pane-id）
# - board：暗黑四列看板（Needs you / Working / Done / Idle），卡片与顶栏均显示会话名 + [tN]
~/.local/bin/herdr-app check ~/.config/herdr-app/mods/agents-id
~/.local/bin/herdr-app shot /tmp/herdr-verify.png
```
