---
name: team-grilling
description: '[磨方案与多模型会诊 / 需求与方案澄清] Stress-test requirements and technical plans via Grill decision trees or run divergent Council multi-model synthesis. Triggers: grill, grill me, stress-test this, council, 开磨, 磨一轮, 拷打我, 帮我想清楚, 多模型讨论, 综合讨论, 概念辨析.'
---

Interview the user relentlessly until you reach a shared understanding. Map this as a **design tree**: every decision branches into the decisions that hang off it.

Work the tree in **rounds**. The **frontier** is every decision whose prerequisites are already settled: the questions you can ask _now_ without guessing at answers you haven't heard yet. Ask the whole frontier in one round: number each question and give your recommended answer. Then wait for the user's answers before the next round.

**Positive Question Phrasing (`#1193` Rule)**: Word every question positively so that replying **"yes" / "可以" / "按推荐的来"** unambiguously accepts your `➡️` recommended answer without double negatives or ambiguity. Never ask "Should we skip X? -> Recommended: No (do X)"; instead ask "Should we do X? -> Recommended: Yes, do X because ...".

While grilling, watch the words as well as the decisions. If the user's term
collides with one already settled in this conversation or in the team's rules,
name the collision on the spot — "you settled X to mean A; you're now using it
for B, which is it?" If a term is vague or overloaded, propose one precise
replacement rather than letting both readings ride. A design agreed in two
different vocabularies is not agreed.

When the goal or requirement is not yet settled by the user, the **first question of the first round is necessity**: should this thing exist at all, is the current state already enough, what happens if it is never built. **Exemption for settled goals**: when the user has already explicitly decided or ordered the goal (or reaffirmed it after a prior challenge), do not re-grill necessity unless the underlying premise changes; proceed directly to clarifying design trade-offs and boundaries.

**Preference Alignment & Single-Best Recommendation (No 3-Variant Padding)**: Before implementing new features, UI interactions, or deployment topologies, ask the unclear environment/preference questions first (`Q1..Qn`), then present **1 clear recommended approach** with its key trade-offs and rejection criteria. **Never pad 3 artificial solution versions** unless the user explicitly demands multiple alternatives. When current approaches hit a conceptual dead end, pull 2+ cross-domain or open-source mechanism references (`research`) before locking the design.

Identify the **highest-level testing seam** in the codebase yourself first (CLI / HTTP endpoint / integration flow that proves the change works without mocking the system under test); only include it on the user's frontier if choosing between verification boundaries alters user-visible scope, cost, or environment prerequisites.

Format a round like so. **Numbering starts at Q1, runs consecutively within the round with no gaps, and restarts at Q1 each round; every question carries exactly one recommended answer; questions are separated by `---`.**

```
❓ **Q1** - **<question title (worded positively so "yes / 可以" accepts the recommendation)>**: <question body, might be multiple paragraphs, including multiple choices>

➡️ <your recommended answer and 1-sentence rationale>

---

❓ **Q2** - **<question title>**: <question body, might be multiple paragraphs, including multiple choices>

➡️ <your recommended answer and 1-sentence rationale>
```

Each round the user answers reshapes the tree: settled decisions push the frontier outward and unblock questions that depended on them. Recompute the frontier and ask the next round. A question whose answer depends on another question still open in this round belongs to a _later_ round, not this one.

Finding _facts_ is your job, never the user's. When a frontier question needs a fact from the environment (filesystem, tools, existing reusable helpers, etc.), check it directly or dispatch codebase search / research to find it first; don't ask the user for anything you could look up in the codebase yourself. When an engineering fork can be settled cheaply by running a quick `/tmp` spike or throwaway prototype, run it and report the measured observation instead of asking the user to guess; reserve user questions strictly for product scope, UX preference, and irreversible boundaries. Don't block on it: a running exploration is an unsettled prerequisite, so only the questions downstream of it wait for the sub-agent to report; ask the rest of the frontier now.

**Mode Routing（`Council` 发散会诊 vs `Grill` 收敛决策 vs `Sharpen` 提示词升维）**：
不是所有前置沟通都需要建决策树拍板。先按任务意图分流，完整提示词与台账模板见 [references/herdr-council-and-grill-templates.md](references/herdr-council-and-grill-templates.md)：

| 模式 | 典型问题 | 参与成员 | 核心动作与结束标准 |
| :--- | :--- | :--- | :--- |
| **模式 X · Council 多模型会诊** | 概念辨析（如 Runner vs Runtime）、跨端机制调研、开放探索 | `AGY`（或按老板点名加拉 `Claude` 等外部端，不再默认开 `OpenCode`） | 客观事实种子包 → 独立作答（或 `/swarm` 多视角盲态对比）→ AGY 汇总，止步于讨论结论，不写业务代码 |
| **模式 Y · Grill 需求梳理与决策树** | 要改代码、要定架构、要落地需求 | **默认 `AGY` 独立梳理（仅老板点名时加拉 `Claude`，不使用 `OpenCode`）** | 梳理 `Q1..Qn` 与推荐选项（双端时合并为推荐对照集，分叉 `≤2` 轮辩论）或升级老板拍板 |
| **模式 Z · Sharpen 提示词升维** | 老板说「打磨/升维一下这段需求或 Prompt」（让任务更深而非更大） | `AGY` 单轮直出 | 先答四问（① 领域顶尖专家必做但漏提的事 ② 应直接读取的最原始一手材料 ③ 具体专业方法与工具 ④ 独立于人机的外部客观验收判据），再输出重写后的可执行 Prompt（要求执行者对实验可决分叉先跑原型、仅留主观偏好给老板），**止步于交付重写 Prompt，不直接开工** |

- **Council 转 Grill 条件**：仅当会诊议题确定立项开发或老板明确要二选一拍板时，才把 Council 产出的「分歧焦点」抽提为 `Q1..Qn` 移交 Grill。

**Four Collaboration Control Modes（`Grill` 主控模式、两段式自动化切分与默认独立闭环）**：
- **默认由 AGY 独立闭环（不再默认调用 OpenCode，仅老板点名时拉 Claude）**：常规任务由 `AGY` 自身完成需求澄清、方案设计、写码、独立只读 `Review` 与测试交付；仅当老板明确点名 `Claude` 协同时，由 `Claude` 与 `AGY` 讨论对齐并承担方案拍板（涉业务取舍呈报老板），**全部编码执行、独立 Review 与测试交付仍统一归 `AGY`**。**`OpenCode` 不参与默认流水线**。
- **适用范围切分（支持纯方案设计独立对磨）**：以下控制模式既适用于「模糊需求澄清」，也适用于「需求已明但技术方案/架构选型分叉」——此时无需重跑需求澄清，可直接跳过需求问题，只针对技术方案做收敛。
- **两段式自动化边界（前段人机决策门 + 后段无人值守跑到底）**：只把需要老板拍板的业务取舍、跨契约红线与重大分叉集中锁死在开工前的**「前段人机决策门」**停下来问一次；一旦老板拍板定稿，下游「方案落地 → 写码 → `AGY` 按触发规则执行独立只读 Review → 修正 → 原生确定性测试退出码 `0` 交付」进入**「后段无人值守自动流」**一杆跑完，仅在辩论超 `2` 轮或同类错误连续失败 `2` 次时熔断停机上报。

- **Mode 1 · 老板人机澄清（单端 `grill-me`）**：老板直接在当前端（`AGY`，或老板点名时的 `Claude`）按 `Q1..Qn` 枚举选项与 `➡️` 推荐逐题澄清。需求或方案定稿后，按触发条件由 `AGY` 自身执行独立只读 Review（不再调用 `OpenCode`）。
- **Mode 2 · 姿态 B：`AGY` 控流交左窗格 `Claude` 主导对齐与拍板（仅老板点名 Claude 协同时，`Constrained Self-Grill`）**：`AGY` 只传递原始需求（或已锁板需求）与客观 `file:line` 坐标，不代定架构，由 `Claude` 独立运行本 skill 完成方案梳理与拍板，拍板后交回 `AGY` 执行实施：
  1. **微观自决**：局部数据结构、helper 拆分与单测结构由 `Claude` 按 `Q + 备选 + 选定 + 依据` 自决记账，不逐题打断老板。
  2. **红线升级**：涉及外部契约、新增跨服务依赖、安全权限隐私或改动量倍增时，必须输出选项与 `➡️` 推荐升级回 `AGY` / 老板确认。
  3. **按需加回 `AGY` 视角**：若老板临时点名要求 `AGY` 也参与思考（无论需求澄清还是方案选型），`AGY` 随时可独立跑一次 `grill-me` 并把建议追加成对照表交老板选。
- **Mode 3 · 姿态 A：双端独立 `grill-me` 与对照集碰撞（`AGY` × 左窗格 `Claude`，仅老板点名双端协同时）**：`AGY` 与 `Claude` 都参与需求或技术方案的压测比选，**`OpenCode` 不参与**，且**严禁双方读写同一份 `.md` 当聊天室**，固定四步收敛：
  1. **Round 0 盲态并行起手**：`AGY` 内部独立梳理《需求理解（或仅技术方案比选）+ `Q1..Qn` 推荐》（不剧透给 Claude）；同时把原始需求（或已锁板需求）与客观 `file:line` 发给 Herdr 左窗格 `Claude`，让其独立输出 `C1..Cm` 至 `/tmp/orca-handoff/<task>-r0-claude.md`。
  2. **输出「需求梳理与选项推荐对照集」**：`AGY` 独占编辑 `issue.md`，合并对齐同类问题为统一台账（`问题 Q | 候选选项 | AGY 推荐与理由 | Claude 推荐与理由 | 最终敲定`），一致项标「一致锁定」，真实分歧编号 `D1..Dk`。
  3. **`AGY` × `Claude` `≤ 2` 轮增量辩论**：只通过 `agent-ask.sh` 将未决 `D*` 摘要与证据坐标传给左窗格 `Claude` 增量反驳或认输。
  4. **停火升级老板拍板**：`2` 轮后仍未收敛的技术或业务分叉，立即停火将上述完整对照集呈报老板最终拍板。方案经讨论对齐拍板后统一由 `AGY` 执行实施，并按触发条件由 `AGY` 执行独立只读 Review（不再调右窗格 `OpenCode`）；若 Review 发现设计争议，由 `Claude` 复核拍板后交 `AGY` 修正并验收交付。
- **Mode 4 · `AGY` 独立单端托管（默认模式 / 无外部终端场景）**：`AGY` 独立完成 `grill-me` 拆题与源码核验，撞上用户可感知或业务红线分叉立即停机问老板，定稿后按触发条件由 `AGY` 自身做独立只读 Review（规划态/单模型或 `/swarm` `@verifier`，不再调 `opencode run --agent plan`）。
- **Mandatory Persistence（轻量决策台账）**：无论哪种模式，每轮讨论或澄清结束后必须在 `issue.md`（或讨论纪要）落地 **决策对照台账**（`问题 Q | 候选选项 | AGY 推荐与理由 | Claude 推荐与理由 | 最终敲定`），严禁只留最终结论而丢弃备选与反方依据。
- **Phase Boundary**: Council only synthesizes conceptual understanding; Grilling clarifies requirements and decisions with `AGY` (and `Claude` when requested). Never invite `OpenCode` into the default pipeline, and never mutate business code while frontier questions remain open.
