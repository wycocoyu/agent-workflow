# OpenViking (`volcengine/OpenViking`) 专属寻单、本机体检与核验手册

本文档补充 `SKILL.md` 的通用 5 步核验，专门解决 OpenViking 社区高频遇到的 4 类问题：**本机已有故障未先发现**、**机器人扫单 PR 占坑误杀**、**纯 AI 猜测单混杂**与**违背架构契约被拒**。如本机配置了自定义维护者手册，可通过环境变量 `$OV_HANDBOOK_DIR` 指定。

## 1. 一键命令（OV 专属模式）

扫描 `--community ov` 或 `--issue volcengine/OpenViking#<N>` 时，脚本自动启用 OV 专属通道（自动合并本机诊断、PR 身份分级与 `Issue Origin` 识别）：

```bash
# 1. OV 寻单 + 本机体检一键执行（4 并发防超时，默认附本机体检报告）
python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-oss-issue-finder/scripts/verify_unclaimed_issues.py \
  --community ov --limit 15

# 2. 仅跑本机 OV 快速体检（1 秒内输出服务、插件开关、失败任务与日志告警摘要）
python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-oss-issue-finder/scripts/verify_unclaimed_issues.py \
  --ov-local-check

# 3. 精准复核单个 OV Issue（提交 PR 前必跑）
python3 ${AGENT_WORKFLOW_HOME:-$HOME/agent-workflow}/skills/team-oss-issue-finder/scripts/verify_unclaimed_issues.py \
  --issue volcengine/OpenViking#8974 --no-local-check
```

## 2. OV 专属五步确认清单（出手前必核）

1. **先查本机现场，再看 GitHub Issue（防「本机已有坑却被别人先提」）**
   - 拉取 `$OV_REPO_LOCAL_PATH（默认 ~/projects/OpenViking）` 最新 `main`（`git fetch --all --prune && git pull --ff-only`）。
   - 查看 `--ov-local-check` 输出：
     - 若 `all_plugins_disabled=true`（例如本机切去跑 PowerContext 关掉了 OV 宿主插件），先明确告知老板「当前日常对话未走 OV」，不要把无新日志误判为「新版零问题」。
     - 检查 `failed_tasks`（`/api/v1/tasks` 失败或 `result.errors` 非空）、`server.out.log` 高频 `WARNING`/`ERROR` 与 `*-hooks.log` 报错（如 `recall_context_face_error`），并和近 7 天新 Issue 做交叉比对。
     - 如需实测新版主干，按 `launchctl` 托管方式重启 `com.openviking.server`（严禁手工 `nohup` 抢锁）。

2. **按作者身份分级在途 PR，不把扫单机器人当成已被认领**
   - 脚本自动读取 `$OV_HANDBOOK_MAINTAINERS_PATH` 维护者名单（内置 38 位已知 Collaborator 兜底）并识别 PR 正文中的 `<!-- oss-scout-job:... -->` 标记：
     - `TAKEN_OFFICIAL_PR`：存在官方维护者 / `COLLABORATOR` / `openviking-superagent` 的在途 Open PR -> **尊重归属，直接跳过**（如实测发现遗漏边界，在原 PR 下附复现证据评论即可）。
     - `AVAILABLE_BOT_PR`：仅有带 `oss-scout-job` 标记或配置在 `OSS_FINDER_BOT_AUTHORS` 的账号的 Open PR -> **视为未认领**，本机实测确认真 Bug 后可直接写出更扎实方案提 PR 替代。
     - `REVIEWABLE_AUTO_PR`：仅有配置在 `OSS_FINDER_AUTO_LOOP_AUTHORS` 的外部自动循环账号 的 Open PR -> **先复现再按 `ov-book` 审查**，查实设计缺陷时重提更优 PR，无阻塞缺陷则跳过。
     - `TAKEN_OPEN_PR`：其余外部人类贡献者（如 `xiaofeng025019`、`Leeminjing` 等）已有在途 PR -> 默认跳过，除非复核发现严重架构漏洞且有必要提供替代方案。

3. **优先切入真实复现单（`Issue Origin` 过滤）**
   - OV Issue 模板包含 `### Issue Origin` 字段，脚本自动解析为：
     - `real_reproduced`（`Observed or reproduced in a real environment`）：**最高优先级**，优先挑选。
     - `ai_inferred`（`Inferred by an AI agent and not observed or reproduced`）：**必须先在本机最新 `main` 实测证伪**，确认真实存在且非误报后再动码。
     - `unknown`：未按模板填写，按常规人工通读确认复现步骤。

4. **动手前必对照 `ov-book` 五问复核架构边界**
   - 查阅 `$OV_HANDBOOK_DIR/AGENTS.md` 路由表与 `review/competing-pr-evaluation.md`，重点核对五件事：
     - 规则由哪个组件持有，是否漏掉跨端宿主（插件 `recall-core.mjs`、SDK、CLI、服务端）同一调用链。
     - 旧数据升级与瞬时读错时，是否会覆写或破坏既有状态。
     - 高频空请求是否引入多余写盘、路径锁或全量维护。
     - 与 `session.commit()`、compaction、归档轮转、并发锁的联动是否闭合。
     - 回归测试能否在改错时真实翻红。

5. **提 PR 前实测三段式凭证与二次复验**
   - 在隔离临时会话中用最新 `main` 实跑复现与修复后重测，按团队规范提供「① 触发操作与现象 -> ② 修复前复现凭证 -> ③ 修复后同路径红转绿对照」。
   - 提 PR 前再跑一次 `--issue volcengine/OpenViking#<N>`，确认期间没有官方维护者抢先提交或合入修复。
