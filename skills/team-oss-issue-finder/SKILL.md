---
name: team-oss-issue-finder
description: "[开源寻单与真未认领核验] 检索并核验真正无人认领的开源 GitHub Issue。融合仓库准入筛查、Timeline 关联 PR 校验、同关键词/同改动文件隐式重叠 PR 探测、评论区全文零截断认领意向扫描（防 300 字截断漏检），以及独有的「口头认领人 PR + Fork 分支 + Commit 活性探测」（区分真正在动工的认领与只评论不动工的僵尸占坑）。用户说 找开源 issue、查未认领 issue、看这个 issue 有没有人做、找 good first issue、筛可贡献的开源任务 时使用。"
---

# 开源未认领 Issue 深度检索与活性核验（team-oss-issue-finder）

专门解决开源贡献寻单中最常见的两类踩坑：
1. **假未认领（漏检）**：只看 GitHub 网页 `Assignees` 为空或只截评论前 300 字符，漏掉别人不说话直接提的关联 PR、未关联但改同一批文件的同主题 Open PR，或长评论后半段的非标认领意向（例如先分析 300 字源码，后半段写 `Two pieces I'd like to send` / `If yes I'll do ... in one PR`）。
2. **僵尸占坑（误杀）**：有人在评论区口头说想做或提了方案等待 Maintainer 回复，但过了 7 天以上既没有提 PR，Fork 仓库里也没有建任何相关分支或提交任何 Commit。

## 常搜开源社区名录（Target Communities）

团队日常固定巡检与寻单的 14 个开源社区（`agentscope`、`qwencode`、`opencode-review`、`teamai`、`weknora`、`deerflow`、`ov`、`agent-memory`，以及新增的重点社区 `pi`、`omp` 和参考社区 `paperclip`、`lobehub`、`mem0`、`cua`）的仓库地址、本机克隆路径、推荐标签与防坑要点统一维护在同目录 [`target-communities.md`](target-communities.md)。当老板只说社区简称（例如「去 ov 找几个 issue」「看看 pi 和 omp 有没有未认领的 bug」）时，直接查阅 [`target-communities.md`](target-communities.md) 或使用脚本的 `--community <简称>` 参数执行扫描。涉及 Pi / OMP 活跃衍生生态寻单时查阅 [`references/pi-ecosystem.md`](references/pi-ecosystem.md)，**涉及 OpenViking (`ov`) 寻单、本机故障交叉排查或在途机器人 PR 评估时必读 [`references/ov-playbooks.md`](references/ov-playbooks.md)**。

## 核心确定性工具杠杆

本技能配备零外部依赖的确定性 Python 核验脚本（基于已认证的 `gh api`）：

```bash
# 0. 按常搜社区简称一键扫描（支持: agentscope, qwencode, opencode-review, teamai, weknora, deerflow, ov, agent-memory, pi, omp, paperclip, lobehub, mem0, cua）
python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-oss-issue-finder/scripts/verify_unclaimed_issues.py \
  --community qwencode --label "type/bug" --limit 5

# 1. 深度体检单个或多个指定 Issue（输出 Markdown 报告）
python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-oss-issue-finder/scripts/verify_unclaimed_issues.py \
  --issue <owner>/<repo>#<number>

# 2. 批量扫描目标仓库的未分配 Open Issue（默认按最近更新取前 N 个逐一跑 5 步核验）
python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-oss-issue-finder/scripts/verify_unclaimed_issues.py \
  --repo <owner>/<repo> --limit 10

# 3. 带标签过滤（如 good first issue / help wanted）或输出结构化 JSON
python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-oss-issue-finder/scripts/verify_unclaimed_issues.py \
  --repo <owner>/<repo> --label "good first issue" --limit 10 --json

# 4. OpenViking 专属：一键执行本机 OV 体检 + 并发寻单（自动分级官方/机器人 PR 与 Issue Origin）
python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-oss-issue-finder/scripts/verify_unclaimed_issues.py \
  --community ov --limit 15

# 5. 仅运行本机 OV 快速体检（检查健康状态、插件开关、失败任务与日志告警）
python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-oss-issue-finder/scripts/verify_unclaimed_issues.py \
  --ov-local-check
```

## 五步物理核验契约（脚本自动执行）

对每一个候选 Issue，脚本固定执行以下 5 道防线，严禁手写截断式临时过滤脚本代替：

1. **仓库准入与显式状态核验**：
   - 检查目标仓库最近 30 个关闭 PR 中是否有外部贡献者（非 `OWNER`/`MEMBER`）成功合入的记录，并检查是否存在 `CONTRIBUTING.md` 与 `AI_POLICY.md`。
   - 检查 Issue 是否 `open`、未 `locked`、无非 Bot 的 `assignees`，且不含 `claimed` / `in progress` / `wip` / `has-pr` 等占坑标签。
2. **Timeline 关联 PR 穿透核验**：
   - 调用 `/repos/{owner}/{repo}/issues/{number}/timeline?per_page=100`（带 `--paginate`），提取所有 `cross-referenced` 事件中的 PR，区分本仓 PR 与外部 Fork 噪音。
3. **隐式重叠 Open PR 探测**：
   - 自动提取 Issue 标题与正文中的核心关键词及源码文件路径（如 `Session.ts`、`cronScheduler.ts`），检索同仓库未挂关联链接但标题命中关键词或修改了相同源码文件的 Open PR。
4. **全量评论零截断认领扫描（防截断漏检）**：
   - 100% 读取每条评论完整正文（**严禁做 `body[:300]` 截断**），自动剥离 `>` 引用行（防止引用他人原话误判为认领），过滤 `[bot]` 与 `*-robot` / `*-triage-bot`。
   - 同时覆盖标准认领短语（`I'll take`、`can I work on`、`/assign`）与非标贡献意向（`I'd like to send`、`pieces I'd like to send`、`I'll do ... in one PR`、`happy to submit`），并精确报告匹配短语所在的字符偏移量（如 `char 365/1325 [BEYOND 300-CHAR TRUNCATION]`）。
5. **口头认领人 PR + Fork 分支 + Commit 活性探测（防僵尸占坑）**：
   - 一旦评论区发现有人表达认领或提交意向，脚本自动对该用户发起三连探测：
     - 查该用户在目标仓库下是否有任何 Open/Closed PR。
     - 查该用户是否存在同名 Fork 仓库 `/repos/{claimant}/{repo}`。
     - 若存在 Fork，枚举其全部分支（看有无包含 Issue 编号或核心关键词的分支），并查该用户在评论时间点之后有无任何新 Commit。

## 五态裁决标准（Verdict）

| 裁决枚举 | 物理含义 | 行动建议 |
|---|---|---|
| `CLEAR_UNCLAIMED` | 0 Assignee、0 本仓关联 Open PR、全文 0 认领评论 | **直接可做**：优先挑选 Maintainer（`OWNER`/`MEMBER`/`COLLABORATOR`）发起或已确认根因的 Issue |
| `AVAILABLE_GHOST_CLAIMED` | 有人在 ≥7 天前口头认领或提议发 PR，但实测 **0 PR + 0 Fork 相关分支 + 评论后 0 Commit** | **可捡漏切入**：属于口头占坑未动工，直接先在本地做好最小可验证修复或礼貌询问跟进 |
| `CAUTION_RECENT_VERBAL_CLAIM` | 有人在 <7 天内刚表达认领意向，暂未看到 PR 或 Fork 分支 | **谨慎观察**：对方可能刚准备建分支，建议换下一个或先在评论区确认 |
| `TAKEN_ACTIVE_CLAIMANT` | 口头认领人虽然还没提正式 PR，但其 Fork 仓库已建相关分支或已有近期 Commit | **果断放弃**：对方已经在实质编码，不要撞车抢单 |
| `AVAILABLE_BOT_PR` *(OV 专属)* | OpenViking 仅有黑名单扫单机器人（带 `oss-scout-job` 标记或配置在 `OSS_FINDER_BOT_AUTHORS`）的 Open PR | **视为未认领**：先在本机最新 `main` 实测复现并按 `ov-book` 复审，确认真 Bug 后可直接重提更优 PR |
| `REVIEWABLE_AUTO_PR` *(OV 专属)* | OpenViking 仅有外部自动循环账号（配置在 `OSS_FINDER_AUTO_LOOP_AUTHORS`）的 Open PR | **实测择优**：本机复现并用 `ov-book` 查出设计漏洞时重提，无阻塞缺陷则跳过 |
| `TAKEN_OFFICIAL_PR` *(OV 专属)* | OpenViking 已有官方维护者 / `COLLABORATOR` 的 Open PR | **尊重归属**：不另开竞争 PR，如实测发现遗漏边界可在原 PR 附证据评论 |
| `TAKEN_ASSIGNED` / `TAKEN_OPEN_PR` / `TAKEN_RESERVED_LABEL` | 已被正式指派、已有本仓人类 Open PR 或带有占坑标签 | **果断放弃**：直接跳过 |

## 人工复核与出手前纪律

1. **大模型语义终审最后 3 条人类评论**：脚本跑出 `CLEAR_UNCLAIMED` 或 `AVAILABLE_GHOST_CLAIMED` 后，通读完整评论区（禁止截断），确认 Maintainer 没有在评论里说「不需要改 / 准备废弃该模块 / 内部已在重构」。
2. **优先非新手标签的真实 Bug**：大热门仓库的 `good first issue` 往往几分钟内就有多人抢单，优先用本脚本扫无新手标签但带有明确复现步骤或 Triage 根因定位的 `type/bug` Issue。
3. **提 PR 前二次复验**：从选定 Issue 到本地改完代码准备提 PR 之间，必须重跑一次 `verify_unclaimed_issues.py --issue <owner>/<repo>#<number>`，确保期间没人抢先提交 Open PR。
