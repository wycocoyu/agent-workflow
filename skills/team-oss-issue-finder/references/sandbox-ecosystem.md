# 沙箱与隔离运行时活跃开源项目寻单参考（Sandbox Ecosystem Reference）

> **核验基线**：2026-12-04（通过 GitHub GraphQL 实查近 14 天真实 `pushedAt`、`defaultBranchRef` 提交数、Open Issues/PRs 及近 20 条 Merged PR 的真实人类外部作者占比）。
> **准入硬标准**：仅收录「近 14 天有真实代码推送（`pushed_days_ago <= 14` 且 `commits_14d > 0`）+ 未归档 + 存在真实人类外部贡献者合入记录」的沙箱运行时与生命周期管理仓库；已归档或长期停更的“高星僵尸仓”单独归入避坑表。

---

## 1. 主力高活跃沙箱运行时（最推荐外部 PR 切入）

| 仓库 | 定位 | Stars | 主语言 | 近14天提交 | 距上次Push | Open Issue / PR | 近20合入人类外部PR | 寻单策略与门槛 |
|---|---|---:|---|---:|---:|---|---|---|
| [`opensandbox-group/OpenSandbox`](https://github.com/opensandbox-group/OpenSandbox)（`alibaba/OpenSandbox`） | 企业级通用沙箱运行时（K8s Pool / execd cgroup QoS / egress） | 18.2k | Go / Python | 713 | 0.0d | 125 / 140 | **19/20（11人）** | **首推主力**：外部合入率与贡献者分散度双高，挂有一批 `execd` cgroup、K8s 生命周期竞态与 Pool 隔离硬题 |
| [`kubernetes-sigs/agent-sandbox`](https://github.com/kubernetes-sigs/agent-sandbox) | K8s SIGs 官方 Agent 沙箱控制器（CRD / WarmPool） | 4.8k | Go | 67 | 0.7d | 137 / 84 | **15/20（6人）** | **K8s 标准件**：社区规范严格、Open Issue 充足（137 个），适合从控制器调谐与状态边界切入 |
| [`superradcompany/microsandbox`](https://github.com/superradcompany/microsandbox) | 自托管微虚拟机（microVM）沙箱运行时 | 9.3k | Rust | 79 | 0.1d | 112 / 79 | **9/20（9人）** | **Rust 隔离首选**：9 名独立外部贡献者合入，日更活跃，适合做运行时稳定性与 SDK/CLI 修复 |
| [`nolabs-ai/nono`](https://github.com/nolabs-ai/nono) | 零信任、零延迟 Agent 运行时内核级沙箱（Landlock / Seatbelt） | 5.2k | Rust | 29 | 1.1d | 259 / 59 | **8/20（4人）** | **OS 原生沙箱**：Open Issue 池极大（259 个），聚焦系统调用拦截、策略配置与跨平台兼容 |
| [`openkruise/agents`](https://github.com/openkruise/agents) | OpenKruise 生态 Agent 沙箱生命周期 Operator | 326 | Go | 91 | 0.2d | 128 / 195 | **9/20（5人）** | 高频迭代但 Open PR 较多（195 个），切入前务必排查重叠 PR |

---

## 2. 商业/特定生态沙箱与早期观察仓

| 仓库 | 定位 | Stars | 主语言 | 近14天提交 | 距上次Push | Open Issue / PR | 近20合入人类外部PR | 观察说明 |
|---|---|---:|---|---:|---:|---|---|---|
| [`e2b-dev/E2B`](https://github.com/e2b-dev/E2B) | E2B SDK 与控制面入口 | 15.1k | Python / TS | 32 | 0.0d | 48 / 75 | 3/20（3人） | 以内部团队开发为主，外部 PR 合入比例较低 |
| [`e2b-dev/runtime`](https://github.com/e2b-dev/runtime) | E2B 核心 Firecracker 运行时（原 `e2b-dev/infra`） | 1.9k | Go | 170 | 0.0d | 82 / 95 | 5/20（3人） | 提交极高频但偏内部驱动，适合源码参考与架构对照 |
| [`deeplethe/sandstorm`](https://github.com/deeplethe/sandstorm) | 轻量高密 AI Agent 沙箱引擎 | 6.1k | Rust | 78 | 0.8d | 5 / 30 | 20/20（2人） | 仅 2 名作者高频提交且 Open Issue 极少（5 个），暂不作为主要寻单池 |
| [`earendil-works/gondolin`](https://github.com/earendil-works/gondolin) | Pi 作者实验性 Linux microVM + TS 控制面沙箱 | 2.5k | Rust | 2 | 7.1d | 33 / 17 | 4/20（3人） | 近期推进较慢（14 天仅 2 提交），可作设计参考 |

---

## 3. 避坑名单（已归档 / 停更）

| 仓库 | Stars | 实测现状 | 避坑原因 |
|---|---:|---|---|
| [`daytonaio/daytona`](https://github.com/daytonaio/daytona) | 71.2k | `archived: true`，距上次 Push 133.4d，14 天 0 提交 | 仓库已正式归档只读，严禁浪费时间寻单 |
