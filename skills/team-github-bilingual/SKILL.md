---
name: team-github-bilingual
description: "[GitHub 全场景双语折叠与按需模型署名规范] 凡是关于 GitHub 的任何内容（提 Issue、提 PR 正文、回复评论、PR 修复说明 comment、PR Review 等）一律提供「英文正文 + 底部 <details><summary>中文说明</summary> 1:1 折叠对照」中英双版（wycocoyu/agent-workflow 仓除外：该仓 Issue 与 PR 全场景直接使用纯中文）；末尾模型署名根据具体情况按需附上。"
---

# GitHub 全场景中英双版折叠与按需模型署名规范（`team-github-bilingual`）

## 1. 核心铁律（GitHub 全场景必双语 + 模型署名按具体情况）

> **例外仓（置顶）：`wycocoyu/agent-workflow` 仅用纯中文**
> 本仓 `wycocoyu/agent-workflow` 的所有 GitHub Issue、PR 与评论**全部豁免中英双语折叠**，按对应结构规范编写，**直接使用纯中文**（不写英文正文，也不加 `<details><summary>中文说明</summary>` 折叠块）。

1. **凡涉 GitHub 必提供中英双版（纯中文例外仓除外）**：
   - 以后**关于 GitHub 的无论什么内容**（包括但不限于：提 Issue、提 PR 描述正文、回复 Issue/PR 评论、在 PR 下发修复说明 comment、发 PR Review 评论等），**一律必须提供「上方英文正文 + 底部 `<details><summary>中文说明</summary>` 1:1 完整中文对照」的中英双版**。
2. **模型署名根据具体情况按需附上**：
   - **需要写模型的场景**：如在 PR 下说明 `coder` 修复了什么、或输出 `review` 评审结论、或老板点名要求标明模型时，在末行附上真实执行模型与执行端署名（如 `_— Fixed by <实际模型名称/ID> via AGY /coder_` 或 `_— Reviewed by <实际模型名称/ID> via AGY /review_`；若由老板点名的外部端执行，如实写实际执行端）。
   - **不需要写模型的场景**：普通提 Issue、常规社区问题交流等无需标模型的场景，只输出「英文正文 + 底部折叠中文说明」，不强行塞入模型落款。
3. **老板点名才往 GitHub 发（严禁后台自动代发评论）**：
   - 日常编码与本地 Review 默认保存在本机 本地文档工作区；只有当老板明确要求提 Issue、提 PR 或去 GitHub 发 comment 时，才执行 GitHub 写入操作。

---

## 2. 双语折叠标准结构（English Body + `<details>` Chinese Mirror）

每一条 GitHub Issue 正文或评论固定由**「上方英文正文」**与**「底部 `<details><summary>中文说明</summary>` 折叠块」**两部分组成：

### 2.1 模板骨架（提 Issue 场景）

```markdown
### Summary

<1-2 sentences stating the concrete bug/request, who is affected, and the observable symptom.>

### Environment & Reproduction

- **Environment**: <OS, arch, runtime/CLI version, package version, commit SHA>
- **Steps / Root Cause**: <Concrete reproduction steps or exact code path `path/to/file.ts:line` causing the issue>

### Expected Behavior / Proposed Approach

1. **<Point 1 title>**
   <Concrete technical explanation with `symbol` / `file:line` anchors.>
2. **<Point 2 title>**
   <Concrete technical explanation or verification condition.>

<details>
<summary>中文说明</summary>

### 问题概述

<与上方 Summary 1:1 对应的完整中文表述>

### 复现环境与根因定位

- **复现环境**：<OS、架构、运行时与版本号、commit SHA>
- **复现路径 / 根因**：<与上方严格对应的复现步骤与 `path/to/file.ts:line` 源码定位>

### 预期效果 / 修复方案建议

1. **<要点 1 标题>**
   <与上方第 1 点逐句对应的完整中文技术说明，保留原代码标识符与文件名。>
2. **<要点 2 标题>**
   <与上方第 2 点逐句对应的完整中文技术说明。>

</details>
```

### 2.2 模板骨架（回复 Issue / PR 评论场景，对标 `OpenViking#6422#issuecomment-6792659678`）

```markdown
Confirming that this reproduces on **<environment/account scope>** (plus root-cause trace):

- **Environment**: <OS, CLI/app versions, relevant config state>.
- **Why this happens**: In `<file:line>`, `<function/module>` does `<exact mechanism>`, which causes `<observable symptom / error string>`.

### Proposed Fix (<Short Goal>)

1. **<Change 1: specific seam or filter>**
   <Explain why current code triggers the issue and how the targeted change fixes it cleanly.>

2. **<Change 2: state / fallback / test coverage>**
   <Explain how state or edge cases are handled without breaking existing invariants.>

Would this approach make sense to the maintainers? Happy to put together a PR with tests if this direction looks good!

<details>
<summary>中文说明</summary>

补充确认：这个问题在**<环境/账号范围>**下同样稳定复现（附源码根因追踪）：

- **复现环境**：<OS、CLI/客户端版本、关键配置状态>。
- **触发根因**：在 `<file:line>` 中，`<函数/模块>` 执行了 `<具体机制>`，导致 `<实际观测到的异常现象或报错原文>`。

### 修复方案建议（<简短目标>）

1. **<改动 1：具体接缝或过滤条件>**
   <完整翻译上方第 1 点的技术推导与修改方式，保留代码符号不乱译。>

2. **<改动 2：状态衔接 / 兜底 / 单测覆盖>**
   <完整翻译上方第 2 点的技术细节与边界保障。>

想请教维护者这个修复方向是否合适？如果方向认可，我们很乐意补齐单测并提交 PR！

</details>
```

### 2.3 模板骨架（PR 修复说明 Comment 场景 · 标明 Coder 代码模型）

当老板要求「去 PR 新 comment 一下，说一下大概修复了什么，中英双版，然后写一下 coder 是什么代码模型修复的」时使用：

```markdown
### Summary of Fix

- **What was fixed**: <1-3 concise points explaining the root cause and what was changed in `path/to/file:line`>
- **Verification**: <Test or build commands executed and pass status>

<details>
<summary>中文说明</summary>

### 修复内容说明

- **修复摘要**：<与上方 1:1 对应的中文说明，简述修复了什么问题及涉及的 `path/to/file:line`>
- **验证结果**：<实际执行的测试或构建命令及通过结果>

</details>

_— Fixed by <actual-model> via AGY /coder_
```

### 2.4 模板骨架（Review 评审说明场景 · 标明 Reviewer 模型）

当老板要求输出带模型署名的中英双版 Review（默认写本地 本地文档工作区 的 `.md` 文档，老板点名时贴到 GitHub PR comment）时使用：

```markdown
### Review Summary

- **Verdict & Key Findings**: <Free-form review findings citing exact `path/to/file:line` and concrete scenarios>
- **Verification / Notes**: <Any edge cases, simplification notes, or test checks>

<details>
<summary>中文说明</summary>

### 评审说明

- **评审结论与发现**：<与上方英文 1:1 完整对应的中文评审说明，保留全部 `path/to/file:line`>
- **补充说明**：<边界风险、精简建议或验证情况>

</details>

_— Reviewed by <actual-model> via AGY /review_
```

- **模型署名规则（根据具体情况按需添加）**：
  - **PR 修复说明 / 标明代码模型时**：末行附 `_— Fixed by <实际模型名称/ID> via <实际执行端> /coder_`（默认 AGY 为 `via AGY /coder_`）。
  - **Review 评审说明 / 标明评审模型时**：末行附 `_— Reviewed by <实际模型名称/ID> via <实际执行端> /review_`（默认 AGY 为 `via AGY /review_`）。
  - **普通 Issue / 普通讨论无需标模型时**：省略末行模型署名，仅保留「英文正文 + `<details><summary>中文说明</summary>`」。

---

## 3. 五条硬性质量铁律

1. **1:1 逐段完整镜像（严禁缩水摘要）**：
   - `<details><summary>中文说明</summary>` 内部必须与上方英文正文**逐段、逐标题、逐编号 1:1 对齐**。
   - 保留全部文件路径、函数名、配置键名、版本号与报错字符串，严禁把 30 行英文技术分析敷衍浓缩成两句中文摘要。
2. **Markdown 折叠渲染防炸（必修空行）**：
   - `<summary>中文说明</summary>` 下方**必须留出一行空行**再写中文 Markdown（如 `### 标题` 或 `- 列表`），`</details>` 上方也**必须留出一行空行**，否则 GitHub 不会把折叠块内的 Markdown 渲染成标题、列表和代码块，而是挤成纯文本。
3. **修改已有评论一律原位 `PATCH`（免重发邮件骚扰）**：
   - 当对已发出的评论补充 `<details><summary>中文说明</summary>` 或修订内容时，**严禁新建第二条评论或删掉重发**，必须对该 `comment_id` 执行 `PATCH` 原位更新，既保持讨论串干净，又避免给仓库全体订阅者重发通知邮件。
4. **英文正文去 AI 腔与一分钟高信噪比简报（English Unslop & 1-Minute Briefing）**：
   - PR 与 Issue 首段 3 行内直说「改了什么外部行为、落在哪个 `file:line`、影响半径多大」，让维护者 1 分钟内抓准重点。
   - 英文正文严禁出现高频 AI 套话词汇（`delve`、`foster`、`pivotal`、`leverage`、`serves as`、`tapestry`、`seamless`、`underscores`、`testament`）、反问句铺垫与空洞比喻。
5. **数字与覆盖结论必有实跑命令背书（Command-Backed Counts）**：
   - 正文中凡写到具体数字（如「涉及 4 个调用方」「提速 32%」「25 个单测通过」），必须源自当前工作区实跑命令的真实计数，严禁凭记忆估算。

---

## 4. 标准执行与回读验证命令

一律先将完整双语 Markdown 写入临时文件（如 `/tmp/gh-bilingual-body.md`），通过文件挂载发送并回读确证：

```bash
# 1. 新建双语 Issue
gh issue create --repo <owner>/<repo> \
  --title "<type>(<scope>): <concise English title>" \
  --body-file /tmp/gh-bilingual-body.md

# 2. 发表新双语评论（Issue 或 PR 通用）
gh issue comment <number> --repo <owner>/<repo> \
  --body-file /tmp/gh-bilingual-body.md

# 3. 原位更新已有评论（推荐：不重发订阅邮件）
gh api --method PATCH repos/<owner>/<repo>/issues/comments/<comment_id> \
  -F body=@/tmp/gh-bilingual-body.md \
  --jq '{html_url: .html_url, updated_at: .updated_at, has_zh_details: (.body | contains("<summary>中文说明</summary>"))}'
```

> **身份注意**：在外部开源仓库及个人仓库统一使用本机默认 `gh` CLI（若团队配置了专用 GitHub App CLI 可按仓库规范切换）。
