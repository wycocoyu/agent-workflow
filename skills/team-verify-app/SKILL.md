---
name: team-verify-app
description: '[项目验证工程闭环] 为任意代码仓（Web/CLI/后端服务/桌面应用）生成或巡检维护项目级 .agents/skills/verify-<app>/ 验证技能、用户视角 Feature Map 与高危不变量破损注入自检。当用户要求建验证技能、整理功能验收地图、做端到端冷启动验证基建或巡检验证手册漂移时使用。'
---

# 项目级验证工程与防腐巡检规程（`team-verify-app`）

> 吸收 `pstack` 的 `create-verification-skill`、`maintain-verification-skill` 与形式化验证锚点设计，严格绑定本机红线：Web 页面走 `~/.local/bin/tabbit-cli`，原生桌面走 `cua-driver`，纯 CLI/API 走原生确定性命令，**全局禁用任何内置浏览器、Chrome 自动化与 `claude` CLI 跑测**。
> 产物一律落入**目标业务仓自身的 `.agents/skills/verify-<app>/`**（AGY 原生支持项目级自动发现，对其他仓库保持 0 全局上下文开销）。

---

## 模式 A · 生成项目级验证技能（Create Mode）

### 1. 只读采访仓库而非追问用户（Interview the Repo First）
先从代码仓 `package.json`、`Makefile`、`pyproject.toml`、路由表、CLI 入口与现有测试提取以下 5 项事实，仅对代码里不存在的外部凭据或业务前置项提问：
- **交互表面（Surface）**：Web UI / CLI 或 TUI / 桌面客户端 / HTTP 或 RPC 服务 / 库。
- **冷启动路径（Launch）**：如何从**空数据目录**完成迁移、灌入最小种子数据并进入真正可交互态（不能把端口刚监听或 DB 容器刚启动当成业务就绪）。
- **可组合驱动面（Drive）**：优先复用或补齐带 `--dry-run` 与 JSON 输出的 CLI/脚本入口；Web 统一走 `tabbit-cli`（ARIA 语义选择器优先，禁写死脆弱像素坐标），桌面走 `cua-driver`。
- **可观测证据（Observe）**：截图 + ARIA 快照、CLI 退出码与标准输出、落盘文件或第二只读视图持久化记录。
- **多实例隔离（Isolate）**：端口、`DATA_DIR=/tmp/<app>-verify-$RUN_ID` 是否支持并发隔离；不支持时必须在生成的技能首段声明「禁止双开接管用户正在使用的实例」。

### 2. 生成 `.agents/skills/verify-<app>/SKILL.md` 与 `features/` 地图
1. 写入 `.agents/skills/verify-<app>/SKILL.md`（带完整 `name` 与 `description` frontmatter，零占位符），固定包含 6 节：
   - **`Launch`**：从空目录拉起并注入种子数据的精确命令、就绪判据及记录 `SERVER_PID`。
   - **`Doctor`**：单条只读健康自检命令（核验进程存活、端口确归当前 `SERVER_PID`、构建版本属于当前分支、鉴权有效）。
   - **`Drive`**：真实仓库的选择器/CLI 命令配方（若依赖 `--dry-run` 安全模式，必须实测核验其确实未偷发外网请求或修改磁盘，禁盲信参数名）。
   - **`Evidence`**：要求同时捕获「触发动作 + 结果状态」，任何写操作必须经由**第二只读视图**（刷新列表页、重开详情或独立只读查询）确认持久化，严禁用调后端接口冒充坏掉的 UI 按钮通过。
   - **`Cleanup`**：仅清理本轮启动的 `SERVER_PID` 与临时目录（严禁 `pkill node` 全杀），且**绝不删除本轮采集的证据文件**。
   - **`Helpers`**：随附辅助脚本必须 `chmod +x` 并在正文中给出完整调用示例。
2. 生成 `.agents/skills/verify-<app>/features/README.md` 及首批 `3~5` 个核心用户路径 `features/<feature>.md`（标准四段结构与高危不变量锚点见 [references/feature-map-and-invariants.md](references/feature-map-and-invariants.md)）。

### 3. 交付前冷跑自证（Prove the Verifier Before Handover）
未实跑过的验证技能只是草稿。交活前必须严格照着刚生成的 `SKILL.md` 从头执行一遍：
`Launch` → `Doctor` → 完整驱动 `1` 个核心 Feature → 采集双视图证据 → `Cleanup` → **`ls -lh` 复核证据文件在清理后依然完好存活**（若迭代中途失败也必须执行 `Cleanup` 防止残留孤儿进程占端口）。

---

## 模式 B · 防腐巡检与漂移修复（Maintain Mode）

业务代码演进后，过时的验证地图会产生最危险的「假绿放行」。巡检期内**只允许修改 `.agents/skills/verify-<app>/` 目录，严禁顺手改业务源码掩盖回归**：

1. **索引体检（Index Hygiene）**：核对 `features/README.md` 与同目录文件，清理断链与重复项，补齐近期新增的用户入口。
2. **并行只读抓漂移（Source Wave）**：按 Feature 并发派只读 `scout`（`model: flash`，严禁起服务或改文件）对照最新源码检查入口、参数与状态流转是否漂移，返回：`功能摘要 / 源码入口 / 漂移点（附 file:line） / 单条实跑配方`。
3. **单主控真机串行复验（Live Pass）**：即便源码看似未变也必须实跑。由主会话（或单一 `tester`）独享实例串行跑完全部 Feature，全程死守三条不变量：
   - 首次驱动前与任何一次失败后必重跑 `Doctor`（遇到进程活着但 UI 卡死则强制重置数据目录重拉）。
   - 已采集的证据文件跨越每次清理后依然存在。
   - 本轮拉起的一切子进程与临时状态在收尾后零残留。
4. **三分流裁决（Triage & Sync Commit）**：
   - **Map 文档漂移** → 修正 `SKILL.md` 或 `features/*.md`。
   - **驱动脚本缺口** → 修复辅助脚本并**当轮重跑真机验证通过**。
   - **真产品回归 Bug** → 单独如实上报老板（附复现步骤与截图/日志），绝不弱化验收断言凑绿灯。
   - 对带有高危状态机/并发不变量检查的模块，同步执行 `sync commit` 更新与**破损注入自检（`Able to fail`）**（详规见 [references/feature-map-and-invariants.md](references/feature-map-and-invariants.md)）。
