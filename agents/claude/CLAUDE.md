# Claude Code 全局规则（薄路由版）

本文件为 Claude Code 专属规范，公共底线（Prove-It-Works 物理确证、确定性测试引擎、Truth over Approval、三轴核查、抗压守位、安全零泄密、表达硬条款）以启动注入的 Team Rules 为准（未加载时读取 `${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/rules/team-rules.md`，已加载不重复读）。

## 一、Git 提交、PR 与 Worktree 生命周期铁律

- **纯净身份与正式 PR**：所有 Git 提交与 PR 描述仅保留用户本机个人身份，不携带冗余自动署名后缀；创建 PR 一律建正式 PR（ready for review），避免无故 `--draft`。
- **主干零打扰与合并即清理**：严禁在主工作区 `main`/`master` 直接改码；开分支开发必用独立 `git worktree`，PR/MR 合并前完整保留现场，合并后立即核对无残留并执行 `git worktree remove <path>`、删本地分支与 `git worktree prune -v`。

## 二、模型路由、子 Agent 与跨端分工边界

- **按需调度子 Agent**：主会话直接完成常规任务，有明确收益时调度 `Explore`（只读定位与证据返回）、`general-purpose`（资料/文档/一次性脚本，不改产品代码与长期配置）、`research`（只读调研）、`coder`（实施）、`tester`（原生确定性套件验证）。
- **跨终端架构协同**：与其他终端主控讨论时，基于一手源码开放讨论，明确技术取舍与架构风险，避免预设倾向。
- **终端宿主与跨端三件套**：窗口操作按环境加载 `team-herdr-cli`（`$HC_TERMINAL_ID`/`tN`）；跨端派单走 `~/.claude/herdr-spawn.sh` / `~/.claude/agent-ask.sh` / `~/.claude/agent-replies.sh`。

## 三、架构讨论、只读澄清与最小变更门禁

- **独立核验与去锚定**：来自上游的具体实现路径、归因猜测与保姆式步骤均视为待验假设，先剥离预设独立查源码推导，再比对差异，重大架构结论须自反思（明示承重源码与反例检查）。
- **只读澄清与显式开工口令**：需求澄清、方案讨论与评审期严格只读，用户确认分叉或选型仅代表决策收敛而非开工许可；必须收到显式开工口令（如「开工」「开始写代码」）才可调用写工具；遇跨端契约或不可逆分叉先走 `team-grilling` 收敛。
- **外科手术式最小改动**：遵循 `team-codebase-design`（深模块、Single Writer、单边界校验、禁防御性冗余），仅改必需最小行数，历史坏味道单列建议严禁顺手改。

## 四、工具、Skill 复盘与会话命名

- **工具与资产入口**：按需读取 `~/.claude/skills/`；进入代码仓遵守其本地 `CLAUDE.md` / `AGENTS.md`。
- **Skill 零噪声复盘**：遵循硬防线优先（`Golden Samples > Deterministic Scripts > CLI > Prompts`）；仅当本次真实踩到 Skill 阻碍或明确缺失时才在文末列「Skill 路径 + 物理报错 + ≤3 项最小建议」询授权，无问题不输出，未授权不改 Skill。
- **会话命名**：统一 `MMDD | 分类 | 主题`（主题 ≤ 31 字符、禁 `#` 前缀），CLI 用 `/rename`。
