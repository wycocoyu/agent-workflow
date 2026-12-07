# No-Prose 规则瘦身与三臂盲测消融规程（适配 AGY）

当常驻规则（`AGENTS.md`、`rules/*.md`）或技能目录越积越厚时执行本规程，把非结构化散文负债替换为确定性代码或直接裁剪。

## 1. 逐条声明级分类与字节账本

先运行 `python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-retro/scripts/retro-audit.py --days 30` 获取各规则字节数与近 30 天技能真实 `read_file` 打开次数。将范围内每条声明（而非整份文件）分为三类：

1. **复述代码、类型或构建脚本（Restates code/types）**：直接删除。
2. **可机器强制（Mechanically enforceable）**：转化为类型签名、带替代提示的 Linter、`lint_diff_guard.py` 规则、Hook 或单测。验证新检查在坏样本上真实报错失败后，**彻底删除原文字声明（严禁保留双份）**。
3. **不可化约的工程判断（Irreducible judgment）**：仅保留精简动作指令（删说教理由，跨 skill 只留路径指针不抄正文）；运行时安全、权限与机密红线在无真实替代代码前严禁盲删。

## 2. 幸存规则的三臂盲测消融（争议大块文本适用）

对拿不准是否值得占用常驻上下文的大段规则或技能，使用 AGY `run_workflow`（`Workspace="branch"` 物理隔离，严禁调 `claude` CLI）做小规模盲测：

1. **预注册淘汰门槛**：开跑前写死淘汰线（例如全量组中位数未领先极简组 `>= 2` 分或出现确定性测试回归，即砍掉多出文本）。
2. **三组干净对照（每组 3 次独立重跑）**：
   - **A 组**：当前全量指令与技能
   - **B 组**：仅保留领域与安全底线指令
   - **C 组**：最小根指令（移除待测额外文档/技能）
   - 候选者可见目录、分支与 Prompt 严禁出现 `eval`/`test`/`rubric`/`benchmark`/`ablation` 等暗示词。
3. **核查真实 `transcript.jsonl` 与去偏盲评**：
   - 扫描各次运行 `transcript.jsonl` 的 `read_file` 调用，区分「真被打开生效的文档」与「从未打开的陪跑文档」，并排查跨分支偷看泄漏。
   - 剥离分支名、Commit SHA 与模型自述，仅凭确定性探针测试与匿名 Diff（A/B 顺序对调防位置与长度偏置）打分，未过预注册门槛的文本当场删除。
