# AGY 默认单端与 Herdr 协同流水线速查

本指南定义 AGY 默认独立流水线及老板点名跨端协同时的最小实操规范。**随着 AGY 能力提升，已移除默认右窗格 `OpenCode` Review 环节，默认由 AGY 自身独立完成实施、Review 与验证交付**；仅老板当轮点名外部协同（如 `Claude`）时再开启对应终端。

## 1. 角色默认矩阵与灵活边界

| 终端与位置 | 角色定位 | 适用条件与边界 |
| :--- | :--- | :--- |
| **AGY 主控（默认全链路）** | 需求澄清、方案设计、代码实施、**独立只读 `Review`**、原生测试与交付 | 默认全流程由 AGY 独立闭环（不再默认调 `OpenCode`） |
| **Herdr `Claude`（按需协同）** | 老板点名协同时与 AGY 讨论对齐、承担方案拍板（及关键复核） | 仅在老板当轮点名时拉起，只接受客观事实与需求，不被 AGY 提前剧透锚定；不接管写码 |

## 2. 一键开 Herdr 协同终端命令（仅按需开启）

`herdr-spawn.sh` 对分屏定位必须使用 `herdr-app ls` 查出的 `pane` ID（形如 `p...`），严禁直接传 `tN`。

```bash
# 在项目 Space 下新开协同 Tab（Claude）
LEFT_T=$(~/.claude/herdr-spawn.sh --cwd "<repo>" --agent claude --place tab --title "<标题>" --json | python3 -c "import sys,json; print(json.load(sys.stdin)['terminal'])")

# 如需在同一 Tab 右侧分屏，先查 pane ID
LEFT_PANE=$(herdr-app ls --json | python3 -c "import sys,json; t='$LEFT_T'; d=json.load(sys.stdin); print(next(item['pane'] for item in d['terminals'] if item['terminal']==t))")
```

若超时退出但任务仍在运行，直接改用 `--poll-only` 续等而不重发；凡属需求探讨、架构会诊、方案拍板与评审报告，收包当轮必须归档落盘至 本地文档工作区（`docs/projects/<项目>/` 或 `docs/decisions/YYYY-MM-DD-<主题>.md`）并清理 `/tmp` 中转副本，严禁只留 `/tmp`：

```bash
~/.claude/agent-ask.sh "$LEFT_T" --poll-only --expect-file /tmp/orca-handoff/<task>-r0-claude.md --wait 180
```

## 3. 两段式自然语言双姿态速查（前段决策门 + 后段无人值守自动流）

把需要老板拍板的交互锁死在**前段决策门（仅此一次确认）**，且同时支持**「模糊需求澄清」**与**「需求已明但只比对技术方案」**；一旦老板拍板定稿，下游进入**后段无人值守执行流**一杆跑到底（仅同类错误 2 次熔断时停机问人）。

**默认单端流 · `AGY` 独立闭环（无外部终端）**：

```text
[前段 · 人机决策门（遇红线或分叉才停下问老板）]
  ↓
AGY 核验源码与客观事实，梳理需求/方案并呈报推荐方案
  ↓
[后段 · 无人值守自动执行流]
  ↓
AGY（或 invoke_subagent coder / /swarm）实施写码
  ↓
按触发条件由 AGY 自身执行独立只读 Review（规划态/单模型或 /swarm @verifier，不调 OpenCode）
  ↓
AGY 修正后跑项目原生测试与真机检查，拿退出码 0 一次性交付成品
```

**姿态 A · `AGY` × `Claude` 双端 `grill-me`（仅老板点名双端协同，支持需求澄清或纯方案比选）**：

```text
[前段 · 人机决策门（只在此阶段停下问老板）]
  ↓
原始需求（或已锁板需求 + 待比选方案）与 file:line 客观事实
  ↓
[并行盲态] AGY 内部跑 grill-me ∥ 左 Claude 跑 grill-me（不拉 OpenCode）
  ↓
AGY 单写者合并为「需求/方案梳理与选项推荐对照集」（最多 2 轮 diff 辩论）
  ↓
呈报老板拍板锁板（需求已明时可跳过需求重审，仅就方案选型拍板）
  ↓
[后段 · 无人值守自动执行流（不打扰老板，除非 2 次熔断）]
  ↓
AGY（或 invoke_subagent coder / /swarm）按已拍板方案执行写码
  ↓
按触发条件由 AGY 执行独立只读 Review（不再调右 OpenCode）
  ↓
AGY 直接修正实现问题（涉架构或方案争议时回左 Claude 对齐拍板后再由 AGY 修正）
  ↓
AGY 跑项目原生测试与真机检查，拿退出码 0 一次性交付成品
```

**姿态 B · `AGY` 控流交左窗格 `Claude` 讨论对齐与拍板（仅老板点名由 Claude 拍板时）**：

```text
[前段 · 人机决策门（遇红线才停下问老板）]
  ↓
原始需求（或已锁板需求）+ file:line 客观事实
  ↓
交给左 Claude 理解并走受限自决 grill-me（技术方案对齐并拍板，涉外部契约与红线分叉升级老板；按需可点名补 AGY 视角）
  ↓
[后段 · 无人值守自动执行流（老板确认红线或无红线后一杆跑到底）]
  ↓
AGY（或 invoke_subagent coder / /swarm）按已拍板方案执行写码
  ↓
按触发条件由 AGY 执行独立只读 Review（不再调右 OpenCode）
  ↓
AGY 直接修正实现问题（涉架构或方案争议时回左 Claude 对齐拍板后再由 AGY 修正）
  ↓
AGY 跑项目原生测试与真机检查，拿退出码 0 一次性交付成品
```
