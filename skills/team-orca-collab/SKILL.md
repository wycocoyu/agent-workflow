---
name: team-orca-collab
description: '[跨终端协作] 团队跨终端新建终端、任务派发、长产物交接与对话读取协议（AGY × OpenCode × Claude × Codex，按宿主或句柄自动分流至 Herdr hc 或 Orca）。当需要开 Herdr/Orca 新终端（agent-spawn.sh / herdr-spawn.sh / orca-spawn.sh）、跨终端派活等结果文件、穿透 continued-in 链读取某会话或终端（tN / term_xxx / UUID）最近几轮对话时使用。架构会诊、方案拍板与评审产物必须持久归档至 agent-workflow（Projects/ 或 docs/decisions/），禁只留 /tmp。操作特定终端窗口细粒度原生功能请按环境分别加载 team-herdr-cli 或 orca-cli。'
---

# 跨终端协作（统一三件套：`agent-spawn.sh` + `agent-ask.sh` + `agent-replies.sh`）

> **两层职责分界（先分清原生细粒度操控还是跨端标准动作）**
> 1. **底层终端窗口与原生专属功能（按软件分开按需加载）**：
>    - 在 Herdr 环境（存在 `$HC_TERMINAL_ID` 或操作十六进制地址如 `t2`/`t1c` 的布局、插件、子进程树、截图）→ 加载 **`team-herdr-cli`**（执行 `hc --skill` / `herdr-app --skill`）。
>    - 在 Orca 环境（存在 `$ORCA_TERMINAL_HANDLE` 或操作 `term_xxx` 专属功能）→ 加载 **`orca-cli`**（执行 `orca skills get orca-cli`）。
> 2. **上层跨端三大高频标准动作（统一走本技能三件套脚本，自动识别宿主与句柄）**：
>    - **开新终端：`~/.claude/agent-spawn.sh`**（指定宿主快捷入口：开 Herdr 新终端跑 **`~/.claude/herdr-spawn.sh`** 返回 `tN`；开 Orca 新终端跑 **`~/.claude/orca-spawn.sh`** 自动唤醒或复用 Orca 返回 `term_xxx`；传 `--resume ses_xxx` 自动识别为 OpenCode，OpenCode 的 `--fork`、`--title` 与 `--model provider/model[#variant]` 通过 `opencode api` 预建/分叉后再以 `opencode --auto -s <sid>` 拉起）。
>    - **发任务等产物：`~/.claude/agent-ask.sh <tN或term_xxx> "<消息>" [--expect-file <产物路径.md>]`**（传 `t2`/`t1c` 自动走 `hc send/get/read`，同时支持 Claude 与 OpenCode——OpenCode 在 `hc get` 返回 `status: null` 时自动追踪 `opencode.db` `session_v2` 的 `time_busy`/`time_idle`/`idle_outcome` 与新消息序列；不传 `--expect-file` 时在 `done`/`idle` 后自动抓取内联回复，遇 `blocked`/`error`/`failed`/`finished` 立即 `exit 2` 报屏；传 `term_xxx` 走 `orca terminal send/read`；旧名 `herdr-ask.sh` 与 `orca-ask.sh` 保留为兼容入口）。
>    - **决策与评审产物归档红线（严禁只留 `/tmp`）**：凡属需求探讨、架构决策、多模型会诊、方案拍板与独立 Review 等有留存价值的跨端产出，最终必须保存在 `${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}`（项目专属归 `docs/projects/<项目>/...`，跨项目/开源/通用架构归 `docs/decisions/YYYY-MM-DD-<主题>.md`）。若传输时为控制 `[产出]` 锚单行长度（防折行截断）暂经 `/tmp/orca-handoff/*.md` 中转，主控端收包当轮必须迁入 本地文档工作区 归档并清理 `/tmp` 临时文件，严禁在回复、文档或 Issue 中把 `/tmp/orca-handoff/` 当作留档路径引用。
>    - **读历史回复：`~/.claude/agent-replies.sh 20 -s <ID> [-a] [-t]`**（传 `t2`/`T1C` 同时支持 Claude 与 OpenCode：Claude 优先读 `~/.claude/sessions/<foreground.pid>.json` 与 `foreground.argv` 并穿透 `continued-in` 链；OpenCode 优先读 `foreground.argv` `-s ses_xxx` 与工作目录匹配的 `session_v2`/`session_message` 及旧表兼容；默认过滤纯 `[tool_use]` 噪声条目以保留最后 N 条真实文本，加 `-t` 可查看工具调用）。
> - **AGY（Antigravity）派单铁律（严禁裸发甩手 & 严禁手写单文件 JSONL 轮询）**：
>   1. 向跨端终端派单、调用 `herdr-spawn.sh`/`orca-spawn.sh` 带 `--prompt --expect-file` 开新终端派活、或调用 `agy-spawn` 拉起新会话时，**必须当轮以 `WaitMsBeforeAsync: 500` 启动后台等待脚本**。
>   2. **绝对禁止手写内联 Python 循环去盯单个 `.jsonl` 的 `stop_reason == "end_turn"`**：Claude Code v2.1.319 在后台切换时会写入 `continued-in` 并转移到新 `.jsonl` 文件，单文件轮询会永久死等（`ISSUE-100` 实测踩坑）。统一交给 `agent-ask.sh`（支持不滚屏 `hc read --lines 0` `[产出]` 锚检测、`hc get` 状态机感知与按 `mtime` 跳过冗余等待的稳定态判定）。
>   3. **读取即先报 & 重启即续等**：`agent-ask.sh` 唤醒返回或通过 `agent-replies.sh` 读到对侧结论后，AGY 须先向老板汇报 1~3 句首屏要点，再开展长链路下游排查或二次派单，避免读取后长时间沉默；若因 AGY 重启中断等待，立即 `--poll-only --since <sent_at>` 或 `agent-replies.sh` 续接，绝不重复 `send`。
> - **Claude 派单**：用 `Bash(run_in_background)` 起 `~/.claude/agent-ask.sh <tN> "<消息>" --expect-file /tmp/orca-handoff/xxx.md`，脚本抓到锚或产物落盘退出时 harness 自动把产物正文送回会话。
> - **Codex / Cursor 派单**：`~/.claude/agent-ask.sh <tN> --send-only "<消息>" --wake`（脚本自动读取当前环境的 `$HC_TERMINAL_ID` 或 `$ORCA_TERMINAL_HANDLE` 拼接回敲命令），发完结束本轮，等对方回敲 `[产出]` 唤醒。
> - **收到带 `[唤醒]` 段的派单（产出方）**：打完 `[产出]` 锚后**必须真的执行那条回敲命令**（`hc send <请求方tN> "[产出] /路径"` 或 `orca terminal send ...`）。

## 0. 开新终端速查（Herdr 与 Orca 一键创建，默认不再开右窗格 OpenCode）

日常任务默认由 **AGY 独立完成讨论、实施、独立只读 Review 与验证交付**（已移除默认 `OpenCode` 参与）；仅当老板明确点名跨端协同时，优先开 **Herdr `Claude` 终端** 负责讨论对齐与方案拍板（**`AGY` 仍承担全部编码执行、独立只读 Review 与验收交付**，不再默认分屏开 `OpenCode`），完整流程与姿态 A/B 速查见 [references/herdr-dual-pane-pipeline.md](references/herdr-dual-pane-pipeline.md)：

```bash
# 仅在老板点名 Claude 协同时开 Herdr Tab（Claude）
LEFT_T=$(~/.claude/herdr-spawn.sh --cwd $HOME/projects/my-app --agent claude --place tab --title "1115 | 需求 | ISSUE-xxx" --json | python3 -c "import sys,json; print(json.load(sys.stdin)['terminal'])")
```

常规单终端开窗：

```bash
# 单开 Herdr 新终端（自动按 --cwd 匹配对应项目 Space 新建 Tab，返回十六进制地址如 t1d）
~/.claude/herdr-spawn.sh --cwd $HOME/projects/my-app --title "调试终端" --json
~/.claude/herdr-spawn.sh --cwd $HOME/projects/my-app --agent claude --title "1110 | 分析 | ISSUE-xxx排查" --json
~/.claude/herdr-spawn.sh --cwd $HOME/projects/my-app --agent opencode --title "1111 | 功能 | OpenCode构建" --json

# Herdr 分屏 / 恢复或分叉已有 Claude / OpenCode 会话并一键派单等待产物：
~/.claude/herdr-spawn.sh --place right --cwd $HOME/projects/my-app --command "htop"
~/.claude/herdr-spawn.sh --cwd $HOME/projects/my-app --agent claude --resume a42e261f --fork \
  --title "1110 | 分析 | 分叉验证" --prompt "请读 /tmp/in.md 写报告到 /tmp/orca-handoff/out.md" \
  --expect-file /tmp/orca-handoff/out.md --wait
~/.claude/herdr-spawn.sh --cwd $HOME/projects/my-app --resume ses_e2bb45a01ffd --fork \
  --title "1114 | 讨论 | OpenCode分叉讨论" --model openai/gpt-6.1-sol#high --json

# 2. 开一个 Orca 新终端（Orca 未运行时默认通过 `orca open` 自动启动并等待 runtime.reachable 就绪，返回 term_xxx；加 --no-open 则仅在已运行时创建）
~/.claude/orca-spawn.sh --cwd $HOME/projects/my-app --title "Orca终端" --json
~/.claude/orca-spawn.sh --cwd $HOME/projects/my-app --agent claude --title "1110 | 功能 | Orca协同" --focus --json
~/.claude/orca-spawn.sh --place right --agent codex --json
```

**日常协作走 `terminal send` / `~/.claude/orca-ask.sh`，不加载已退役的 orchestration 技能。CLI 参数以 `orca skills get orca-cli` 为准。**

同机的 Claude 会话之间另有内建通道：ListAgents 列会话、SendMessage 直发（名字即地址），不经 Orca。

## 协作规则

**Claude → Codex 的问答统一走 `~/.claude/orca-ask.sh <终端句柄> "<消息>" [--timeout-ms N]`**。
它把 send `--enter`、发出确认、等对方跑完、取产出四步串死，成功时 stdout 就是产物文件的正文，
不要再手拼。两个判据是实测钉死的，别换：**「发出去没」认 `terminal read` 的 `draft` 字段**——
未提交的文本原样留在里面，提交后为空；**「跑完没」只认对方打的 `[产出]` 锚**——
`orca terminal wait --for tui-idle` 在 Codex 正跑着（spinner 显示 `Working 17s`）时照样返回
`satisfied: true`，判不出完成也判不出发出，别拿它当门。

1. **默认 `terminal send`**。只有需要任务归属、完成确认、反向问答、并发区分或失败
   恢复时才用编排。编排的代价不只是复杂：它收到定向信时会在对方空闲那一刻往 PTY 写
   一行指针，等 500ms 再写 `\r` 替对方提交（`orchestration/formatter.ts:111`、
   `mailbox-pointer-submit.ts:71`），等于凭空占掉对方一轮，而写进去的只是指针不是正文，
   对方还得再花一轮去 `check` 取信。
2. 走编排就**在派单的同一刻装唤醒触发器**——常驻会话用 `Monitor` + `persistent`，
   单次派单用后台跑阻塞的 `check --wait`。没装等于没派：消息躺在 mailbox 里，
   看着像对方没回话。
3. 派单三段式：①已核事实与冻结约束（含分支 / SHA / 版本 / 数据时间窗基线）②范围、问题与交付
   ③可选待验证假设，标明非穷尽。偏好和未查证的根因判断不进前两段。
4. **一手材料自取**：给路径、命令、`file:line` 让对方自查，不打包摘要过去；要求
   结论带 `file:line` 或命令输出。
5. **长产出不走终端回显**。`terminal read` 读的是滚动缓冲区，有界，内容一长只剩尾部，
   而且丢了不报错。两条取法按方向选：
   - **产出方推**（评审、方案、架构会诊、排查报告这类专门写给对方、有明确起止的）：终端正常回显
     摘要与结论头，同时把全文写成 markdown，末尾只回文件路径。**路径长度须控制在单行不折行（`<80` 字符）**：可直接写入 `${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/docs/decisions/` 或 `docs/projects/<项目>/` 下的短文件名，或传输期暂写 `/tmp/orca-handoff/<短名>-r<轮次>.md`（先 `mkdir -p`）并由**主控端收包当轮归档迁入 本地文档工作区（`Projects/` 或 `docs/decisions/`）后删除 `/tmp` 副本**，严禁把决策/评审产物只留在 `/tmp` 或对外引用 `/tmp` 路径。
     不要用会话 scratchpad——那种路径 110 字符，在屏幕上必然折行，`[产出]` 锚会被截成两半，
     请求方脚本抓到的是个目录（2026-09-03 实测，历史排查 那轮就是这么丢的）。请求方读文件。
     写完 markdown 后，终端**最后一行**单独回 `[产出] /绝对路径`——这是请求方脚本抓取的锚，
     格式不能变（`[产出]`、一个空格、绝对路径）。**派单末尾带 `[唤醒]` 段的，打完锚还必须
     真的执行那条 `orca terminal send` 回敲命令，这不是可选动作**：请求方开 wake 就是因为它
     没有别的办法醒来（Codex / Cursor 没有 harness 级完成通知），你不敲它就一直睡。2026-09-07
     实测 6 次带唤醒的派单 0 次回敲，请求方被迫轮询到 104 次超时、28 次去 read 屏幕。请求方提问时别把这条锚原样写进消息里，
     回显会跟真回答撞在同一块屏幕上。
   - **消费方拉**（要对方最近几轮的往来做整理，没有专门产物）：直接读会话转录，
     `~/.claude/agent-replies.sh 20 -s <ID>`，识别 AGY / OpenCode / Claude / Codex 会话及 Orca 终端句柄。
     加 `-a` 只取 assistant 回复，也可直接传 `ses_xxx` 或 UUID，OpenCode 支持唯一前缀与 `opencode:latest`。
6. **主审是 Codex**（Codex 主会话讨论与审查，Claude 接 GLM 做代码实施）：该反驳就反驳，不当传声筒；不决则交用户，不自动续轮。
7. **等结果默认后台，前台是例外**。这条原先按预计时长分三档，判据已经换掉：预计时长事前
   估不准，而估错的代价不落在请求方身上，落在人身上。2026-09-07 实测——按「10 分钟内前台
   等」派了一次解释任务，7 分 11 秒还没回来，主会话全程卡住，人只能看着 spinner。「前台等
   零额外轮」那个说法算错了账：省下的是请求方多醒一轮，花掉的是人干等的时间，两者不等价。
   - **默认：后台等**。`run_in_background` 起 `orca-ask.sh`，它后台轮询 `[产出]` 锚，抓到
     就退出并把正文打到 stdout，harness 把 stdout 直接塞进通知叫回请求方。只跑一次、不用再
     cat、不碰输入框。等待期间请求方可以接着干别的活，人也不用盯着屏幕。
     **这一档只对 Claude 侧成立**：`run_in_background` 是 harness 起的 detached 进程，脚本
     退出时 harness 主动叫回会话，人中途发新消息也打不断它（2026-09-07 实测：640 秒探针跨了
     好几轮对话照常完成并通知）。**Codex 与 Cursor 都没有等价机制**，各走本条最后两档。
     **注意这个豁免跟着模式走，不跟着身份走**：Claude 改用 `--send-only` 时脚本立即返回，
     harness 没东西可等，跟 Codex 处境一样——要么带 `--wake`（脚本对这一格已默认开），要么
     随后起 `run_in_background` 的 `--poll-only` 续等。2026-09-09 实测反例：一个 Claude 会话
     从某轮起改用 `--send-only` 且两样都没做，上一轮产物靠事后想起来手动 cat 侥幸捡回，
     下一轮产物打了锚没人收。
   - **前台等只在两个条件同时成立时用**：确定 2 分钟内能回（一句话确认、参数核对这类），
     且必须当轮拿到结果才能往下走。拿不准就走后台——猜错的方向要偏向不占着人。前台跑时
     `--timeout-ms` 必须小于 Bash 的 timeout（Bash 单次上限 600 秒），否则脚本还在轮询
     就被 harness 杀掉，白等一场。
   - **前台等被中断之后不要重发**。消息早就送进对方终端了，被杀掉的只是请求方这边的等待
     进程，对方大概率还在跑。重发等于让它收到第二份一模一样的任务。改成只轮询不再 send：
     `orca-ask.sh <句柄> --poll-only --since <sent_at>`。`sent_at` 从脚本 send 成功那行
     stderr 拿（`orca-ask: sent_at=<epoch>`，默认模式和 `--send-only` 都打），拿不到就取
     发出时刻前后的整秒填进去，它只用来过滤比这个时间旧的产物文件。2026-09-07 实测走通
     过一次：等待进程自己崩了，对方产物早写好了，续等直接拿到正文，对方没收到第二份任务。
   - **`--wake` 分方向**：Claude 作请求方时是兜底，后台监听死了才靠它；**Codex 与 Cursor 作
     请求方时是默认**，两者理由不同，见本条最后两档。给 `orca-ask.sh` 加 `--wake`，**句柄不用手写**——它读
     `$ORCA_TERMINAL_HANDLE`（当前会话自己的终端，只有 orca 托管终端里才有；
     取不到直接 exit 2，不猜也不 fallback 到别的终端），在消息末尾自动追加一段指令，要求产出方
     写完产物后额外 `orca terminal send --terminal <请求方句柄> --text "[产出] /路径" --enter --json`
     回敲一行。`--wake` 之后怎么取产物**分方向**：
     Claude 作请求方时主路径不变——`run_in_background` 照跑、锚照抓，wake 只是兜底。
     **Codex / Cursor 作请求方时发完就收工**：最多起一次长超时的 `--poll-only`（`--timeout-ms`
     给 900000 一档，别 120s 一档连发），超时就结束本轮，等回敲或等人来唤醒；**中途绝不
     `orca terminal read` 对方终端**——read 会把对方整屏进展灌进自己上下文、再被顺手播报给
     用户（2026-09-07 实测：104 次 poll 超时夹着 28 次 read，用户全程被刷进展）。产物一直在
     磁盘上，任何时刻醒来都能 `--poll-only --since` 捡回，等不到不丢东西。
     代价最大：占请求方一轮再加一次 cat，且那行是直接打进请求方输入框再提交的——人类已有半句
     草稿时会被拼成一行一起提交（实测），所以人正在键盘前敲字时别开。可与后台档叠加。
   - **反向（Codex 派给 Claude）对称**：Codex 进程环境里同样有 `$ORCA_TERMINAL_HANDLE`，脚本
     它能跑。差别是 Codex 的 shell 没有硬超时：`exec_command` 约 1 秒就返回、进程留在 session 里
     继续跑，模型用 `write_stdin({session_id, yield_time_ms})` 反复轮询（默认 10 秒一轮，实测
     模型自己设 30 秒），每轮一次工具调用。所以前台等的上限不是秒数，是模型肯轮询多少次——
     15 分钟的活要轮 30 次。
     **所以 Codex 作请求方时 `--wake` 默认开，不是长任务才开。** Codex 那套轮询是模型层的：
     模型被新用户消息打断就不再轮了，没有任何东西会替它把结果捡回来。2026-09-07 实测过一次：
     Claude 最后一行锚打得完全正确（`[产出] /tmp/orca-handoff/ISSUE-102-schema-r1.md`，会话
     780cf7eb），Codex 只开了轮询，轮询被新消息打断，产物就没人收。Claude 侧不适用这条，
     `run_in_background` 是 harness 级的，打不断。
   - **Cursor 侧：进程能跑完，结果不会自己回到会话**（2026-09-07 Cursor 自述 + 实证）。它的
     工具面是 `Shell` / `AwaitShell` / `Task`，没有 `run_in_background` 这个 Bash 参数。后台靠
     `Shell` 的 `block_until_ms`（默认 30000，设 `0` 立刻转后台，返回 `shell_id`，stdout 落到
     会话的 terminals 捕获文件）。差别在通知时机：**未 `AwaitShell` 的后台任务是「你这一轮结束时」
     才通知**，不是进程一退出就叫回；`notify_on_output` 命中正则同样等到轮末；`AwaitShell` 则是
     模型自己再调一次工具堵着，不是 harness 另起一份独立叫回。
     它给的实证：一条后台 poll 跑满 295855ms、`exit_code: 0`、stdout 完整落在捕获文件里，但几小时
     后新一轮提问进来时 harness 没把它当完成通知塞回去，是模型自己去读捕获文件才看到的。
     所以对 Cursor 要同时说清两件事：**产物没丢**（进程跑完了，正文在捕获文件和产物路径里），
     **但没人提醒它去拿**。因此 Cursor 作请求方时 `--wake` 也默认开，让产出方敲回它的终端；
     不开 wake 就得自己记住 `shell_id` 和产物路径，回头主动去捡。
     未确认项：`AwaitShell` 正在阻塞时被新消息打断，当轮工具调用会不会被取消，Cursor 没测过。
8. **读终端的判据以本节第 5 条为准，`orca-cli` skill 只提供命令、不提供判据**。它的
   description 认领了 read / wait / send Orca terminal，照它去 `terminal read` 取正文会撞上
   2000 行环形缓冲的静默截断（实测多个忙过的终端 `latestCursor - oldestCursor` 恒为 2000、
   `truncated: true`，最早的几千行已经没了）。查命令参数去 `orca-cli`，取正文和判完成回这里。
9. **终端与 worktree 的授权和所有权**：默认沿用当前对话审，要隔离就让对方在它那侧派；
   复用已有终端，**新开终端或 worktree 先征得同意**，共享 worktree 写入前先划文件所有权。
10. **什么时候需要独立冷审**：低影响问题由主会话查证。仅在实际改变冻结契约、权限边界、
    并发语义、数据持久化规则或外部写入行为时要求独立冷审，完整触发判据与证据要求见
    `team-review-governance`。主会话已是独立评审方时直接完成，实施方自检不算冷审。
    不默认新派子 Agent 或请对侧，不因加载本 skill 自动派审，沿用用户指定与已有授权。
