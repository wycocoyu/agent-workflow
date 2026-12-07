---
name: team-pr-visual-verify
description: '[前端 PR 视觉验证闭环] 当涉及前端 UI 改动、弹窗/下拉框验证或需要向 GitHub PR 附带「真实服务场景 + 自动截图 + Gist 图床直链」时使用。通过 tabbit-cli 单次会话串联多场景捕获视口截图，再用配套脚本推送二进制图片到 GitHub Gist，输出符合 team-github-bilingual 规范的场景对比表。'
---

# 前端 PR 自动化场景验证与截图闭环（Tabbit + Gist）

## 何时使用

- 前端页面或组件有改动，需要在提交 PR 时附带真实可交互的视觉对比截图（如 LoopForge PR #199 / #403、Resume-Agent PR #66 风格）。
- 用户明确要求「用 Tabbit 跑一下前端」「自动截几个场景图贴到 PR 里」。

## 核心避坑与最佳实践（实测沉淀）

1. **严禁直接改写 `tabbit-cli` 二进制**：`~/.local/bin/tabbit-cli` 为编译后的原生 Arm64 可执行文件，随版本升级会覆盖。所有封装与复用逻辑统一通过本 Skill 及其内置脚本实现。
2. **单次连接串联全部场景**：不要每个场景调一次 `tabbit-cli nodejs`，把所有页面跳转与截图放进同一段脚本里执行，耗时可从 30 秒压缩至 5 秒内。
3. **避开 `networkidle` 轮询阻塞**：本地仅起前端开发服务器时，后端未起的接口可能反复重试导致 `networkidle` 卡死。统一使用 `waitUntil: "domcontentloaded"` + `await page.waitForSelector(...)`。
4. **原生 `<select>` 下拉框展开 Hack**：无头或视口截图拍不到操作系统原生的 `<select>` 弹出菜单，截图前临时注入 `el.setAttribute('size', '10')` 将其转为列表框即可完整拍下所有选项。
5. **通过 Git 方式上传二进制图片到 Gist**：`gh gist create` REST 接口拒绝上传二进制 `.png/.mp4`。必须先创建一个含 `README.md` 的公开 Gist，再通过 `https://x-access-token:$(gh auth token)@gist.github.com/<id>.git` 克隆并 `git push` 图片（直接使用本 Skill 自带的 `scripts/upload-gist-assets.sh`）。
6. **写操作必做第二只读视图持久化核验（禁跨入口冒充）**：表单保存或状态切换后只看到 Toast 提示绝不算通过，必须刷新页面或切到另一只读视图确认数据真实落盘；**严禁因 UI 按钮点不通就改调后端 API/CLI 冒充前端交互通过**。
7. **视觉还原基线对比与禁作弊红线（Visual Parity Anti-Cheat）**：还原设计稿或修样式回归时，改前先在同视口尺寸与缩放比截一张基线 PNG，改后同时核对计算样式（Computed CSS）与渲染截图；**严禁通过 `overflow: hidden` 裁切、缩小字号、删减难排元素或硬塞假 DOM 状态骗取截图好看**。

## 标准执行四步法

### Step 1：后台拉起本地服务与 `Doctor` 上车自检
- 前端单测或开发服务使用后台守护进程拉起（如 `npm run dev -- --port 5173 --host 127.0.0.1`），记录本次启动的精确 `SERVER_PID`。
- **驱动前先跑 `Doctor` 只读检查**：用 `curl -sI` / `lsof -i :<port>` 核对端口确归本轮 `SERVER_PID` 监听、响应构建版本或页面标题属于当前分支（防误测残留旧服务），并确认测试账号或登录态就绪后再开 `tabbit-cli`。

### Step 2：通过 `tabbit-cli` 跑通场景、导出 PNG 并隔离清理
参考模板：

```bash
RUN_ID="$(date +%s)"
TASK_NAME="PR-Visual-Verify-$RUN_ID"
OUT_DIR="/tmp/pr-visual-verify-$RUN_ID"
mkdir -p "$OUT_DIR"

RES="$("$HOME/.local/bin/tabbit-cli" nodejs --task "$TASK_NAME" --request-id "verify-$RUN_ID" <<'JS'
await page.goto("http://127.0.0.1:5173/", { waitUntil: "domcontentloaded" });
await page.waitForSelector("h1", { timeout: 10000 });
await page.screenshot({ path: "/tmp/01-initial.png" });

// 示例：点击按钮打开弹窗或跳转路由
// await page.locator('button:has-text("打开")').first().click({ timeout: 5000 });
// await page.screenshot({ path: "/tmp/02-modal.png" });

return { verified: true };
JS
)"
"$HOME/.local/bin/tabbit-cli" finish --task "$TASK_NAME" >/dev/null 2>&1 || true
```

从 `$RES` 的最后一行 JSON 中的 `result.screenshotsDelta[i].path` 读取实际截图落盘路径并拷贝到 `$OUT_DIR`。清理环境时严禁按进程名全杀（如 `pkill node`），只 `kill "$SERVER_PID"` 清理本轮启动进程及 `$OUT_DIR` 外的临时数据，并在清理后用 `ls -lh "$OUT_DIR"` 复核截图证据依然完好存活。

### Step 3：一键上传图片至 GitHub Gist 获取永久 Raw 链接
直接调用本 Skill 提供的脚本（自动处理 Token HTTPS Push，免手动配置 SSH）：

```bash
~/.gemini/config/skills/team-pr-visual-verify/scripts/upload-gist-assets.sh "PR Visual Verification" /tmp/pr-visual-verify/*.png
```

脚本会直接输出可直接复制进 PR 正文的 Markdown 图片链接（`https://gist.githubusercontent.com/<user>/<gist_id>/raw/<filename>`）。

### Step 4：按 `team-github-bilingual` 规范填入 PR
在 PR 正文的 UI 截图章节使用 Markdown 表格对照展示「场景说明 | Tabbit 自动截图」，底部按团队规则附 `<details><summary>中文说明</summary>` 1:1 中文对照。

### Step 5（可选）：本地回执 HTML 报告
需要向老板交付单文件本地验收回执（`verification-report.html`）时，写入当前任务产物目录或 `/tmp/`（严禁默认落入 `~/Downloads/` 污染下载目录），固定包含：
- 已验证的 Git Commit SHA、环境地址与命令退出码
- 关键场景前后对比或视口截图（可内联 base64 或引用同目录截图）
- 明确标注未测试场景与退化盲区，严禁报喜不报忧

### Step 6（按需）：沉淀仓库级持久化验证技能与 Feature Map
若目标项目尚无跨会话复用的冷启动验收手册（不论 Web、CLI、后端服务或桌面端），调用 `team-verify-app` 在目标业务仓生成并自证 `.agents/skills/verify-<app>/` 与 `features/*.md`（统一绑定 `tabbit-cli` 与 `cua-driver`，严禁启用内置浏览器）。
