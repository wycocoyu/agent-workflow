# Pi 生态活跃开源项目寻单参考（Pi & OMP Ecosystem Reference）

> **核验基线**：2026-12-03（通过 GitHub GraphQL 实查近 14 天真实 `pushedAt`、`defaultBranchRef` 提交数、Open Issues/PRs 及近 20 条 Merged PR 的真实人类外部作者占比）。
> **准入硬标准**：仅收录「近 14 天有真实代码推送（`pushed_days_ago <= 14` 且 `commits_14d > 0`）+ 未归档 + 存在真实人类外部贡献者合入记录」的 Pi / OMP 生态仓库；单人/Bot 自研仓与长期未推代码的“星标伪活跃仓”单独归入避坑表。

---

## 1. 核心主仓与衍生运行时（Core / Fork / Port）

| 仓库 | Stars | 语言 | 近14天提交 | 距上次Push | Open Issue / PR | 近20合入人类外部PR | 寻单策略与门槛 |
|---|---:|---|---:|---:|---|---|---|
| [`earendil-works/pi`](https://github.com/earendil-works/pi) | 125.3k | TypeScript | 2,173 | 0.0d | 278 / 43 | 13/20（6人） | **主仓标杆**：新贡献者 Issue/PR 会被 `github-actions` 自动关闭，需等 Maintainer 回复 `lgtm` 放行；常有评论区隐形 Fork 占坑，务必跑全量评论复核 |
| [`can1357/oh-my-pi`](https://github.com/can1357/oh-my-pi) | 40.4k | TypeScript / Rust | 5,358 | 0.0d | 337 / 935 | 13/20（9人） | **OMP 主仓**：极高活跃度，`roboomp` 自动分诊；`crates/natives` 已要求 `rustc >= 1.101`，切入前先看是否等待 Maintainer 拍板字段契约 |
| [`pulseaiclub/phi`](https://github.com/pulseaiclub/phi) | 1.0k | Go | 82 | 0.4d | 12 / 1 | 17/20（8人） | **Go 轻量衍生**：类 Pi/OMP 的 Go 编码 Agent（含 RPC 插件、sub-agents、MCP），PR 积压极少、外部合入率极高 |
| [`wangmiaozero/pi-harness`](https://github.com/wangmiaozero/pi-harness) | 369 | TypeScript | 58 | 0.5d | 6 / 0 | 1/5（1人） | **运维超集**：在 Pi 之上加可观测性、治理与多 Agent 编排，Open PR 为 0，适合小步切入 |

---

## 2. 高活跃 Web UI、桌面端与远程控制（最推荐外部 PR 切入）

这类项目体量适中、Open PR 积压少、Maintainer 响应快，**单位时间拿到真实 PR 合入的性价比远高于死磕 `pi` / `omp` 主仓**。

| 仓库 | 定位 | Stars | 语言 | 近14天提交 | 距上次Push | Open Issue / PR | 近20合入人类外部PR | 寻单要点 |
|---|---|---:|---|---:|---:|---|---|---|
| [`agegr/pi-web`](https://github.com/agegr/pi-web) | Pi 官方级 Web UI | 8.5k | TypeScript | 107 | 0.7d | 7 / 7 | **13/20（7人）** | **首推**：Owner（`@agegr`）会直接写清改造边界并回复 `A PR is welcome`，测试体系完整（3900+ 用例） |
| [`jacobaraujo7/remote_pi`](https://github.com/jacobaraujo7/remote_pi) | 手机扫码远程控 Pi | 514 | Dart | 24 | 4.5d | 64 / 47 | 17/20（2人） | Flutter/Dart 移动远程客户端，Open Issue 较多，选无关联 PR 的 Bug 切入 |
| [`FaqFirebase/pi-desktop`](https://github.com/FaqFirebase/pi-desktop) | Pi & OMP 跨平台桌面端 | 457 | TypeScript | 30 | 1.3d | 3 / 0 | **20/20（7人）** | 外部贡献极度友好，零 Open PR 积压 |
| [`justhil/pi-app`](https://github.com/justhil/pi-app) | Pi 桌面客户端（含 Git hunk 审阅） | 423 | TypeScript | 125 | 1.9d | 1 / 1 | **20/20（8人）** | 迭代极快、外部合入占比 100%，可盯新开 Issue 或提小步体验修复 |
| [`BlackBeltTechnology/pi-agent-dashboard`](https://github.com/BlackBeltTechnology/pi-agent-dashboard) | Pi 实时多会话 Web 看板 | 357 | TypeScript | 132 | 0.0d | 29 / 8 | **12/20（3人）** | 今日持续推送，与 Pi TUI 共存的看板与移动远程控制，Open Issue 充足 |
| [`the-snowpear/omp-studio`](https://github.com/the-snowpear/omp-studio) | OMP 桌面工作台 | 274 | TypeScript | 128 | 1.5d | 6 / 0 | **10/20（3人）** | 专攻 `oh-my-pi` 多窗口/Subagent/SSH/MCP 桌面端，0 Open PR 竞争 |
| [`bytesbay/pi-gpui`](https://github.com/bytesbay/pi-gpui) | Pi 原生 Rust/GPUI 桌面端 | 222 | Rust | 23 | 0.1d | 4 / 0 | 2/2（2人） | 基于 Zed GPUI 的 macOS/Linux 原生客户端，适合 Rust 方向切入 |
| [`nornzach/oh-my-pi-gui`](https://github.com/nornzach/oh-my-pi-gui) | OMP 桌面 GUI | 211 | TypeScript | 63 | 0.2d | 6 / 0 | **15/16（11人）** | **OMP 生态高星黑马**：11 名不同外部贡献者合入，零 Open PR 积压 |
| [`Dwsy/pi-session-manager`](https://github.com/Dwsy/pi-session-manager) | Pi 会话浏览与检索器 | 207 | TypeScript | 38 | 5.7d | 7 / 1 | **12/20（8人）** | 功能边界清晰，适合做搜索/导出/恢复类独立 PR |
| [`imrj05/orbit`](https://github.com/imrj05/orbit) | Pi 原生 Rust/GPUI 工作台 | 175 | Rust | 28 | 0.3d | 14 / 4 | **10/20（3人）** | 直连 `pi-rpc` stdio，Owner 自建了多条清晰 enhancement / Windows bug 单 |
| [`apoc/omp-desktop`](https://github.com/apoc/omp-desktop) | OMP 桌面应用 | 153 | JavaScript | 66 | 3.2d | 6 / 2 | **18/19（5人）** | 外部合入率高，轻量 JS 桌面端 |

---

## 3. 高活跃 Pi 扩展、协议适配与工具链（Extensions / Adapters）

| 仓库 | 定位 | Stars | 语言 | 近14天提交 | 距上次Push | Open Issue / PR | 近20合入人类外部PR | 寻单要点 |
|---|---|---:|---|---:|---:|---|---|---|
| [`nicobailon/pi-subagents`](https://github.com/nicobailon/pi-subagents) | 异步子 Agent 编排扩展 | 4.3k | TypeScript | 65 | 4.3d | 14 / 7 | 7/20（4人） | Pi 生态第一大扩展，Nico 审查节奏稳定，优先挑明确 Bug |
| [`nicobailon/pi-web-access`](https://github.com/nicobailon/pi-web-access) | 网页搜索与正文抓取扩展 | 1.9k | JavaScript | 14 | 7.1d | 11 / 3 | 7/20（6人） | Open PR 少，适合做提取容错与边界修复 |
| [`nicobailon/pi-mcp-adapter`](https://github.com/nicobailon/pi-mcp-adapter) | Token 高效 MCP 适配器 | 1.7k | TypeScript | 5 | 11.7d | 6 / 8 | 5/20（4人） | 切入前先排查 8 个现有 Open PR 防重叠 |
| [`nicobailon/pi-intercom`](https://github.com/nicobailon/pi-intercom) | 跨会话通信扩展 | 634 | TypeScript | 16 | 8.9d | 1 / 2 | **11/20（10人）** | 外部贡献者分散度极高，小巧易读 |
| [`chandra447/pi-hermes-memory`](https://github.com/chandra447/pi-hermes-memory) | 持久化记忆与学习闭环扩展 | 544 | TypeScript | 2 | 4.1d | 31 / 14 | **13/20（9人）** | 外部合入友好，Issue 池大（31 个），注意避开已有 Open PR 的条目 |
| [`fitchmultz/pi-cursor-sdk`](https://github.com/fitchmultz/pi-cursor-sdk) | 在 Pi 内跑 Cursor SDK Agent | 357 | TypeScript | 16 | 0.7d | 23 / 4 | 5/20（3人） | 持续推送、Issue 较多且 PR 积压少 |
| [`trefeon/pi-freeflow`](https://github.com/trefeon/pi-freeflow) | Pi / OMP 免费模型与中继代理 | 148 | TypeScript | 15 | 1.2d | 3 / 1 | 6/20（5人） | 轻量模型路由与诊断工具，近期持续更新 |

---

## 4. Pi Bot 与 Pi Durable 持久代理生态（Agent Team / IM Bot / Always-on）

基于 Pi / `pi-durable`（`earendil-works/pi/packages/durable`）构建的多 Bot 协作、手机审批、持久化代理与 IM 接入生态：

| 仓库 | 定位 | Stars | 语言 | 近14天提交 | 距上次Push | Open Issue / PR | 近20合入人类外部PR | 寻单要点 |
|---|---|---:|---|---:|---:|---|---|---|
| [`w01fb0ss/PiBot`](https://github.com/w01fb0ss/PiBot) | 本地优先多 Agent 团队 + 手机审批 + 群聊 Bot（支持挂 Claude Code & Codex） | 806 | TypeScript | 212 | 0.0d | 9 / 2 | **12/12（8人）** | **Pi Bot 赛道头号主力**：活跃度与人类外部 PR 合入率双顶格（100% 外部合入、8 名独立贡献者），Owner 响应极快；配套角色库 `w01fb0ss/pibot-roles`（63★） |
| [`TannerMidd/pi-pocket`](https://github.com/TannerMidd/pi-pocket) | 基于 Pi Durable 的多人移动优先 Web App | 929 | TypeScript | 377 | 0.2d | 25 / 9 | 4/20（2人） | 高频推送、Open Issue 池大，可挑明确 Bug 切入 |
| [`HazAT/ultimate`](https://github.com/HazAT/ultimate) | 基于 Pi Durable 的自演进本地 Coding Agent + Web UI | 635 | TypeScript | 1,970 | 0.1d | 37 / 119 | **20/20（14人）** | 外部贡献极度火爆，注意 119 个 Open PR 需防撞车 |
| [`mavam/pi-agents`](https://github.com/mavam/pi-agents) | 基于 Pi 的持久化命名多 Agent 编排图 | 102 | TypeScript | 18 | 5.3d | 0 / 0 | 4/20（3人） | 轻量干净，适合关注后续新单 |

---

## 5. 避坑观察名单（不建议作为外部 PR 寻单主力）

以下仓库在 GitHub 搜索中常因高星或高频提交排在前列，但经 2026-12-03 实查存在明显合入阻力或停更信号：

| 类别 | 仓库 | Stars | 实查现状（避坑原因） |
|---|---|---:|---|
| **Bot / 单人自研主导** | [`rcarmo/piclaw`](https://github.com/rcarmo/piclaw) | 930 | 近 14 天 343 commits，但近 20 条合入 PR **20/20 全由 `piclaw-bot` 提交**，人类外部 PR 为 0 |
| **Bot / 单人自研主导** | [`MichaelKinsy/PiG`](https://github.com/MichaelKinsy/PiG) | 927 | Go 移植版，近 14 天 1,184 commits，但近 20 条合入 PR **外部占 0**（纯作者内部高速推进） |
| **Bot / 单人自研主导** | [`code-yeongyu/senpi`](https://github.com/code-yeongyu/senpi) | 530 | 近 14 天 2,573 commits，但近 20 条合入 PR **外部占 0**，且 1,291 Open Issues / 327 Open PRs |
| **Bot / 单人自研主导** | [`Crokily/pi-durable-bot`](https://github.com/Crokily/pi-durable-bot) / [`FireSpoonYZ/PiBot`](https://github.com/FireSpoonYZ/PiBot) | 258 / 56 | 均在今日有代码推送，但近 20 条合入 PR 全为 Owner + `dependabot`，**0 人类外部 PR 且 0 Open Issues** |
| **Owner 自合为主** | [`jmfederico/pi-web`](https://github.com/jmfederico/pi-web) / [`Jaxton07/percho`](https://github.com/Jaxton07/percho) / [`narumiruna/pi-extensions`](https://github.com/narumiruna/pi-extensions) / [`thecodacus/pithagoras`](https://github.com/thecodacus/pithagoras) | 322~973 | 近 20 条合入中 16~19 条为 Owner/Collaborator 自合，外部合入仅 1~2 条 |
| **PR 积压 / 合并停滞** | [`svkozak/pi-acp`](https://github.com/svkozak/pi-acp) | 802 | 积压 50 个 Open PR，近 14 天 0 个 PR 合入 |
| **星标伪活跃（长期未 Push）** | [`The-Vibe-Company/companion`](https://github.com/The-Vibe-Company/companion) / [`am-will/gooey-pi`](https://github.com/am-will/gooey-pi) / [`jshachm/pi-rs`](https://github.com/jshachm/pi-rs) / [`disler/durable-pi`](https://github.com/disler/durable-pi) / [`finnvoor/PiDurableKit`](https://github.com/finnvoor/PiDurableKit) | 305~2.4k | 距上次代码推送 24~272 天不等（近 14 天均 0 commits / 0 merged PR），仅因点星导致 `updatedAt` 较新 |

---

## 6. 一键巡检与定期刷新命令

### 6.1 用 `verify_unclaimed_issues.py` 快速扫 Pi 衍生优质仓

```bash
# 扫 Pi Bot / Pi Web UI / OMP 桌面端高合入率梯队
for repo in w01fb0ss/PiBot agegr/pi-web nornzach/oh-my-pi-gui the-snowpear/omp-studio imrj05/orbit Dwsy/pi-session-manager; do
  echo "=== $repo ==="
  python3 "${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-oss-issue-finder/scripts/verify_unclaimed_issues.py" \
    --repo "$repo" --limit 5
done

# 扫 Pi 热门扩展梯队
for repo in nicobailon/pi-subagents nicobailon/pi-web-access chandra447/pi-hermes-memory fitchmultz/pi-cursor-sdk; do
  echo "=== $repo ==="
  python3 "${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-oss-issue-finder/scripts/verify_unclaimed_issues.py" \
    --repo "$repo" --limit 5
done
```

### 6.2 复核仓库真实活跃度的判据（防 `updatedAt` 误导）

后续刷新本参考表时，严禁只看 `gh search repos --sort updated` 的 `updatedAt`（点星也会刷新），必须同时核对三项：
1. `pushedAt` 在 14 天内且默认分支近 14 天 `history.totalCount > 0`。
2. 近 20 条 Merged PR 中，扣除 `OWNER` / `MEMBER` / `COLLABORATOR` 与 `*-bot` / `dependabot` 后，仍有真实人类外部作者合入。
3. `open_prs` 未严重积压（一般建议 `< 30`），且最近 14 天仍有 PR 合入记录。
