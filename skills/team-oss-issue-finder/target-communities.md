# 常搜开源社区清单（Target Open-Source Communities）

本文件维护团队日常重点关注、寻找未认领 Issue（或开展代码审查与贡献）的开源社区名录。新发现常逛社区时直接追加到本表，并同步更新 `scripts/verify_unclaimed_issues.py` 中的 `COMMUNITY_PRESETS`。

## 1. 核心目标社区总表

| 编号 | 常用简称 / 别名 | GitHub 仓库 (`owner/repo`) | 主技术栈 | 本机已有克隆路径 | 推荐优先筛查标签 | 需避开的占坑/自动修复标签 |
|---|---|---|---|---|---|---|
| 1 | `agentscope` | [`agentscope-ai/agentscope`](https://github.com/agentscope-ai/agentscope) | Python | 按需克隆至 `~/projects/agentscope` | `Bug`, `good first issue`, `Help Wanted`, `state/todo` | `state/in-progress`, `state/done`, `state/wontfix` |
| 2 | `qwencode` (`qwen-code`) | [`QwenLM/qwen-code`](https://github.com/QwenLM/qwen-code) | TypeScript / Node | `~/projects/qwen-code` | `type/bug`, `status/ready-for-human`, `good first issue` | `autofix/in-progress`, `autofix/takeover`, `autofix/approved` |
| 3 | `opencode-review` (`open-code-review`) | [`alibaba/open-code-review`](https://github.com/alibaba/open-code-review) | Go / JavaScript | 按需克隆至 `~/projects/open-code-review` | `bug`, `verified`, `good first issue`, `help wanted`, `enhancement` | `To be merged`, `duplicate`, `invalid`, `wontfix` |
| 4 | `teamai` (`teamai-cli`) | [`Tencent/teamai-cli`](https://github.com/Tencent/teamai-cli) | TypeScript / Node | `~/projects/teamai-cli` | `bug`, `good first issue`, `help wanted`, `enhancement` | `duplicate`, `invalid`, `wontfix` |
| 5 | `weknora` | [`Tencent/WeKnora`](https://github.com/Tencent/WeKnora) | Go / Python | 按需克隆至 `~/projects/WeKnora` | `bug`, `good first issue`, `help wanted`, `犀牛鸟-低难度` | `duplicate`, `invalid`, `wontfix` |
| 6 | `deerflow` (`deer-flow`) | [`bytedance/deer-flow`](https://github.com/bytedance/deer-flow) | Python / TypeScript | `~/projects/deer-flow` | `bug`, `good first issue`, `help wanted`, `first-time-contributor` | `duplicate`, `invalid` |
| 7 | `ov` (`openviking`) | [`volcengine/OpenViking`](https://github.com/volcengine/OpenViking) | Python / Rust / C++ | `~/projects/OpenViking` | `bug`, `urgency:bug`, `good first issue`, `help wanted` | `duplicate`, `invalid`, `wontfix` |
| 8 | `agent-memory` (`tencent-agent-memory`) | [`TencentCloud/TencentDB-Agent-Memory`](https://github.com/TencentCloud/TencentDB-Agent-Memory) | TypeScript | `~/projects/TencentDB-Agent-Memory` | `bug`, `good first issue`, `help wanted`, `犀牛鸟-低难度`, `犀牛鸟-中高难度` | `线下活动专属`, `duplicate`, `invalid`, `wontfix` |
| 9 | `pi` (`pi-mono`) **[重点]** | [`earendil-works/pi`](https://github.com/earendil-works/pi) | TypeScript | `~/projects/pi-mono` | `bug`, `pkg:agent`, `pkg:coding-agent`, `pkg:tui`, `pkg:ai` | `duplicate`, `invalid`, `wontfix` |
| 10 | `omp` (`oh-my-pi`) **[重点]** | [`can1357/oh-my-pi`](https://github.com/can1357/oh-my-pi) | TypeScript | `~/projects/oh-my-pi` | `bug`, `good first issue`, `help wanted`, `tui`, `providers`, `cli` | `duplicate`, `invalid`, `wontfix` |
| 11 | `paperclip` | [`paperclipai/paperclip`](https://github.com/paperclipai/paperclip) | TypeScript | `~/projects/paperclip` | `bug`, `good first issue`, `help wanted`, `testers wanted` | `duplicate`, `invalid`, `wontfix`, `unclear value` |
| 12 | `lobehub` | [`lobehub/lobehub`](https://github.com/lobehub/lobehub) | TypeScript | `~/projects/lobehub` | `😇 Help Wanted`, `🕙 Todo`, `⚡️ Performance`, `📝 Documentation` | `👷🏻‍♂️ Working On`, `Duplicate`, `Inactive`, `🙅🏻‍♀️ WON'T DO` |
| 13 | `mem0` | [`mem0ai/mem0`](https://github.com/mem0ai/mem0) | Python | `~/projects/mem0` | `bug`, `good first issue`, `help wanted`, `size:XS`, `size:S` | `duplicate`, `invalid`, `wontfix`, `spam` |
| 14 | `cua` | [`trycua/cua`](https://github.com/trycua/cua) | Rust / Python | `~/projects/cua` | `bug`, `good first issue`, `help wanted`, `enhancement` | `duplicate`, `invalid`, `wontfix`, `auto-fix` |

---

## 2. 各社区寻单与贡献要点

### 2.1 AgentScope (`agentscope-ai/agentscope`)
- **社区定位**：阿里通义实验室开源的多智能体框架（Python），结构清晰，单测完备。
- **高效寻单策略**：
  - 优先扫带 `Bug` 或 `state/todo` 标签且无 `state/in-progress` 的 Issue。
  - 模块标签分得很细（`module/agent`, `module/memory`, `module/model`, `module/pipeline`, `module/rag`, `module/tool`），适合按单模块切入做小范围闭环修复。

### 2.2 Qwen Code (`QwenLM/qwen-code`)
- **社区定位**：通义千问开源终端 AI Coding Agent（TypeScript），维护极度活跃（外部 PR 合入率高，近 30 个关闭 PR 中外部合入占 28 个）。
- **高效寻单策略**：
  - 机器人 `qwen-code-review-bot` 会自动对新 Issue 做 Stage 1 静态源码 Triage 并标出精确源码文件与行号，优先找带 `type/bug` 且机器人已给出源码定位、但尚无人提 PR 的单。
  - **特别注意**：该社区常有高水平贡献者（如 `Sumire-no-kai`、`Xander-AJ`）发长篇复现报告并在文末写 `before a focused fix is proposed` 或 `Two pieces I'd like to send` 探路，必须用 `verify_unclaimed_issues.py` 穿透其评论全文与 Fork 仓库活性。
  - 避开带有 `autofix/in-progress` 或 `autofix/takeover` 的单（官方自动修复流水线正在接管）。

### 2.3 OpenCode Review (`alibaba/open-code-review`)
- **社区定位**：阿里巴巴开源的企业级混合架构代码审查工具（确定性静态流水线 + LLM Agent，内置多语言 NPE/线程安全/XSS/SQL 注入规则集，Go 语言为主，49.8k Stars）。
- **高效寻单策略**：
  - 优先扫带 `bug`、`verified`（维护者已确认有效）、`good first issue`、`help wanted` 标签的 Issue。
  - 避开带有 `To be merged` 标签的 Issue（代表已有修复准备合入），可从 `config`、`go`、`javascript`、`i18n` 或静态规则与 LLM Agent 衔接层切入。

### 2.4 TeamAI (`Tencent/teamai-cli`)
- **社区定位**：腾讯开源的 AI Native 团队协作 CLI 工具（TypeScript），Open Issues 数量较少（约 20~30 个），竞争度远低于超大型仓库。
- **高效寻单策略**：
  - 直接全量扫描当前全部 Open Issue（无需加标签过滤），重点挑 `bug` 与 `enhancement` 类任务。

### 2.5 WeKnora (`Tencent/WeKnora`)
- **社区定位**：腾讯开源的 LLM 知识库、自主推理 Agent 与自维护 Wiki 平台（Go + Python）。
- **高效寻单策略**：
  - 优先扫 `bug`、`good first issue`、`help wanted` 以及 `犀牛鸟-低难度` / `犀牛鸟-中高难度` 标签。
  - 留意区分普通使用提问（`question`）与真实代码缺陷（`bug`）。

### 2.6 DeerFlow (`bytedance/deer-flow`)
- **社区定位**：字节跳动开源的长程 SuperAgent Harness（支持沙盒、记忆、Skill、Subagent 与消息网关，Python + 前端）。
- **高效寻单策略**：
  - 按子域标签切入：`area:agents`、`area:backend`、`area:mcp`、`area:sandbox`、`area:skills`。
  - 留意 `AI Submitted` 标签与 `needs-validation` 标签，优先挑选 Maintainer 已确认复现或标有 `P1`/`P2` + `bug` 的单。

### 2.7 OpenViking (`volcengine/OpenViking`)
- **社区定位**：火山引擎开源的 AI Agent 上下文数据库（统一 Agent Memory、Knowledge RAG 与 Skills，Python + Rust/C++ 内核组件）。
- **专属寻单与确认手册**：**必须同步遵循 [`references/ov-playbooks.md`](references/ov-playbooks.md)**。
- **高效寻单策略**：
  - 直接跑 `verify_unclaimed_issues.py --community ov --limit 15`：脚本会自动执行本机 OV 体检（服务健康、插件开关、失败任务、日志告警）、4 并发防超时扫描、解析 `Issue Origin`（优先 `real_reproduced`，警惕 `ai_inferred`），并按 `ov-book` 维护者名单与黑名单将 Open PR 细分为 `TAKEN_OFFICIAL_PR` / `AVAILABLE_BOT_PR` / `REVIEWABLE_AUTO_PR` / `TAKEN_OPEN_PR`。
  - 优先扫 `bug`、`urgency:bug`、`scenario:mcp`、`scenario:plugins`、`scenario:kernel`，或无标签但正文标注 `Observed or reproduced in a real environment` 的新单。
  - 社区自带难度评估标签（`Review effort 1/5` ~ `Review effort 5/5`），快速切入可优先筛 `Review effort 1/5` 或 `2/5` 的单。

### 2.8 TencentDB Agent Memory (`TencentCloud/TencentDB-Agent-Memory`)
- **社区定位**：腾讯云开源的团队级 AI Agent 记忆中枢（将对话、文档、代码沉淀为 Chat Memory、Skill、LLM-Wiki、Code-Graph 四类可治理共享的记忆资产，TypeScript）。
- **高效寻单策略**：
  - 优先扫 `bug`、`good first issue`、`help wanted`、`犀牛鸟-低难度`、`犀牛鸟-中高难度`。
  - **特别注意**：避开标有 `线下活动专属` 的 Issue（通常留给现场 Hackathon 或特定活动参与者），重点切入 Chat Memory / Skill / LLM-Wiki / Code-Graph 四大核心模块的真实 `bug` 与 `enhancement`。

### 2.9 Pi (`earendil-works/pi`) **[重点关注]**
- **社区定位**：Pi Coding Agent / Mono-repo（TypeScript，122k Stars），模块划分清晰（`pkg:agent`、`pkg:ai`、`pkg:coding-agent`、`pkg:tui`、`pkg:mom`、`pkg:pods`、`pkg:proxy`、`pkg:web-ui`）。
- **高效寻单策略**：
  - 优先扫 `bug` 搭配具体模块标签（如 `pkg:coding-agent`、`pkg:tui`、`pkg:agent`），本机已有 `~/projects/pi-mono` 克隆，可直接本地复现与跑单测。

### 2.10 Oh My Pi / OMP (`can1357/oh-my-pi`) **[重点关注]**
- **社区定位**：基于 Pi 的高活跃终端 Coding Agent 增强版（TypeScript，40k Stars）。
- **高效寻单策略**：
  - 优先扫 `bug`、`good first issue`、`help wanted` 以及 `tui`、`providers`、`cli`、`auth`、`setup` 模块标签，本机已有 `~/projects/oh-my-pi` 克隆。
- **Pi / OMP 活跃衍生生态参考**：除两大主仓外，Pi / OMP 周边高活跃且外部 PR 友好的 Web/桌面端、扩展与衍生项目清单（含近 14 天真实推送活跃度、人类外部合入占比与避坑名单）维护在 [`references/pi-ecosystem.md`](references/pi-ecosystem.md)。

### 2.11~2.14 其余参考社区（`paperclip` / `lobehub` / `mem0` / `cua`）
- **Paperclip (`paperclipai/paperclip`)**：TypeScript（113.8k Stars），优先扫 `bug`、`good first issue`、`help wanted`、`testers wanted`。
- **LobeHub (`lobehub/lobehub`)**：TypeScript（85.5k Stars），优先扫 `😇 Help Wanted`、`🕙 Todo`、`⚡️ Performance`，避开 `👷🏻‍♂️ Working On`、`Inactive`、`🙅🏻‍♀️ WON'T DO`。
- **Mem0 (`mem0ai/mem0`)**：Python（68.9k Stars），优先扫 `bug` 搭配 `size:XS` / `size:S` 或 `good first issue`。
- **Cua (`trycua/cua`)**：Rust / Python（32.3k Stars），优先扫 `bug`、`good first issue`、`help wanted`，避开 `auto-fix`。

---

## 3. 一键按社区简称扫描命令

`scripts/verify_unclaimed_issues.py` 已内置上述 14 个社区简称（`agentscope` / `qwencode` / `opencode-review` / `teamai` / `weknora` / `deerflow` / `ov` / `agent-memory` / `pi` / `omp` / `paperclip` / `lobehub` / `mem0` / `cua`），支持一键调用：

```bash
# 按社区简称扫描（自动映射到对应 owner/repo）
python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-oss-issue-finder/scripts/verify_unclaimed_issues.py \
  --community qwencode --label "type/bug" --limit 5

# 一次巡检多个常搜社区（如 ov + agentscope + teamai）
python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-oss-issue-finder/scripts/verify_unclaimed_issues.py \
  --community ov --community agentscope --community teamai --limit 3
```
