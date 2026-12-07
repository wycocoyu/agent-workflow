---
name: team-lark-doc-governance
description: "飞书 Wiki/Docx 写入治理：任何终端 Agent 创建、编辑、润色、重组或追加飞书云文档正文时，完整融合用户要求落文档的多轮讨论产出，维护标题下方的最新更新 formatter，并用 revision diff 与回读验证写入。纯读取、摘要、评论、表格或 Base 数据操作不触发。"
metadata:
  requires:
    bins: ["lark-cli", "jq"]
    skills: ["lark-doc"]
---

# 飞书文档写入治理

与 `lark-doc` 一起使用：`lark-doc` 负责正文操作，本 Skill 负责每次正文写入后的版本留痕。适用于 `/wiki/` 和 `/docx/` URL；Wiki URL 由 `lark-cli docs` 自动解析到底层 Docx。

## 顶部 formatter

标题下方只保留一份最新记录，不在正文累积更新日志：

```text
更新人：codex
正文版本：revision 9 → 10
改动摘要：一句话说明正文实际改了什么
关联事项：Issue #123 / 工单 #12345（可选）
```

- 不记录更新时间。飞书原生历史版本已有准确时间，手写一份只会失真，要看时间走 `docs +history-list`。
- 更新人写实际 Agent 类型的小写名：`codex`、`claude`、`zcode`、`cursor`；人工编辑写真实姓名。
- 正文版本只记录业务正文写入前后的 revision，不把随后单独更新 formatter 产生的 revision 混进去。
- 改动摘要根据实际 diff 写一句，回答“改了什么”，不用“优化文档”这类空话。
- 关联事项有明确卡号、工单号或事故号时填写；没有就省略整行。
- 旧文档若带「最后更新时间」「具体更新时间 / 改动人 / 改了什么」等旧字段，本次写入时一并迁移成上述三格加可选的关联事项，时间行直接删掉，不并存两套。

使用飞书 XML callout，放在标题后的第一个正文块：

```xml
<callout emoji="🎯" background-color="light-red" border-color="red">
  <p><b>更新人：</b>codex</p>
  <p><b>正文版本：</b>revision 9 → 10</p>
  <p><b>改动摘要：</b>一句话说明正文实际改了什么</p>
</callout>
```

## 讨论产出同步

用户在多轮讨论后说“写进文档”“更新文档”时，默认目标是把已经讲清楚、可供后续实施或评审使用的内容完整融合进正文，不是另写一份结论摘要。

1. 回看从上一次文档版本到本次写入之间，Agent 已向用户给出的详细定义、流程、字段、规则、示例，以及用户随后作出的修正和拍板。
2. 默认保留这些可复用信息：
   - 已采用的术语、定义及弃用旧术语的理由；
   - 节点职责、输入、输出、字段名和字段间关系；
   - 优先级、裁决、降级、校验、兼容和失败处理规则；
   - 能说明边界的正例、反例和关键场景；
   - 已拍板内容、尚未拍板问题及当前状态。
3. 可以去重、重排、统一术语，也可以把对话语气整理成文档语气；不得只保留一句结论，删掉后续实施或评审仍需要的契约细节。
4. 用户点名“把你刚刚的输出写进去”时，先把该输出拆成逐项清单，确保每一项在文档中都有明确落点。某项因范围冲突不能写入时，必须向用户说明，不能静默遗漏。
5. 长期维护的需求、设计、规则或 Issue 文档，应达到“新 Agent 不读聊天记录也能继续讨论、实施或评审”的信息密度；只有用户明确要求摘要时才压缩。
6. 回读时除核对 formatter 和目标段落外，再用本次清单逐项验收；revision diff 中看不到的项目视为未写入。

## 写入流程

1. **读取基线**：按 `lark-doc` 的编辑流程读取目标范围，同时记录最新 `revision_id` 为 `BEFORE_REV`。用关键词 `最后更新时间|具体更新时间|更新人|改动人|正文版本|改动摘要|改了什么` 定位 formatter（关键词保留已废弃的时间字段，用于认出旧 formatter 并迁移）；读取 `with-ids`，确认最多一份。
2. **写业务正文**：所有 `docs +update` 都带 `--revision-id "$BEFORE_REV"`。创建文档时以创建响应的 revision 为正文结果；媒体或画板更新同样算正文写入。
3. **取得正文版本**：从成功响应读取 revision 为 `BODY_REV`。`partial_success`、warning、空响应或 revision conflict 都不进入下一步，先按 `lark-doc` 规则核验或停止。
4. **查看实际差异**：执行 `bash <本 Skill 目录>/scripts/diff-docx-revisions.sh <doc> "$BEFORE_REV" "$BODY_REV"`。创建文档没有旧 revision 时，根据已写入正文生成摘要，不调用 diff。
5. **更新 formatter**：根据 diff 生成一句摘要，再取当前最新 revision；只有它仍等于 `BODY_REV` 才写 formatter。已有 formatter 用其最新 block ID 做 `block_replace`；没有则用 `block_insert_after --block-id 0` 插到标题后。该写入带 `--revision-id "$BODY_REV"`。
6. **回读验证**：重新读取顶部，确认 formatter 恰好一份、字段完整、摘要与 diff 一致；再确认正文目标范围仍符合要求。formatter 自身的维护不递归触发 formatter。

## 并发与边界

- 业务正文写入后、formatter 写入前若最新 revision 已不等于 `BODY_REV`，说明有人并发修改。停止 formatter 写入并报告冲突，不把别人的改动署名给自己。
- formatter 是人眼入口，不替代飞书历史版本。完整版本列表用 `docs +history-list`；`revision_id` 用于读取正文，`history_version_id` 只用于回滚。
- 纯读取、摘要、diff、历史查询和回滚检查不更新 formatter；真正执行回滚成功后视为正文写入，需要更新。
- 本 Skill 约束 Agent 工作流，不拦截人工直接执行的裸 `lark-cli`。
- **不要把本规则并进 `lark-doc` Skill**。官方 skill 的 SKILL.md 与 references 编译在 lark-cli 二进制里（`lark-cli skills --help`："embedded in the CLI binary at build time"），磁盘上那份只是跟 CLI 版本走的投影，改了会在下次升级被抹掉，`skillFolderHash` 为空也说明同步端不记录本地状态。另外 `lark-doc` 的触发面覆盖纯读取，并进去会让每次读文档都加载本 Skill 的写入流程。官方 skill 的 `scripts/` 同样不进内嵌链路，本 Skill 的 diff 脚本放不进去。

## 查看两个版本差异

先定位 revision：

```bash
lark-cli docs +history-list --doc "$DOC" --page-size 20 --as user --format table
```

再运行：

```bash
# 路径相对本 SKILL.md 所在目录。一律用 bash 调用：分发只同步内容不带执行位，./ 直接跑会 Permission denied
bash scripts/diff-docx-revisions.sh "$DOC" 20 21
```

脚本使用 Markdown 视图做适合人读的正文 diff；需要核对表格样式、资源或画板结构时，另外读取 XML `--detail full` 检查，不用 Markdown diff 代替结构验证。
