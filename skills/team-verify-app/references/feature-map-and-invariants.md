# Feature Map 黄金模板与不变量破损注入规范

## 一、`features/README.md` 索引模板

```markdown
# <App> Verification Map

## Baseline Preconditions
- Launch `<App>` on `127.0.0.1:<PORT>` with `APP_DATA_DIR=/tmp/<app>-verify-$RUN_ID` (record `SERVER_PID`).
- Seed baseline fixtures (`<seed command>`).
- Run `Doctor` check and confirm PID ownership, current branch build hash, and auth readiness.
- Never drive an instance started outside this verification run.

## Proof & Anti-False-Green Rules
- Web UI drives via `~/.local/bin/tabbit-cli`; Desktop UI drives via `cua-driver`; CLI/API drives via native binary.
- Every write/mutation requires a read-only second view confirmation (reload or separate list/detail query).
- Never claim a broken UI entry point passed by calling a CLI/API shortcut instead.
- Unreachable features must be reported as `verified-unreachable` with exact attempted command and missing prerequisite.

## Features
- [create-item](./create-item.md): toolbar/CLI creation, draft cancel, persistence, and teardown.
```

---

## 二、单功能文件 `features/<feature>.md` 固定四段契约

每个功能文件只写**用户视角入口、稳定语义句柄、精确驱动命令与可观测结果**，不抄内部实现细节，严格保持以下 4 个二级标题顺序：

```markdown
# <Feature Name>

<1 段话描述用户可见的核心行为与持久化结果。>

## Sub-features
- `<id>-open`: 从用户入口打开空白态
- `<id>-save`: 提交并持久化数据
- `<id>-cancel`: 取消草稿且不污染列表

## How to get to it (user POV)
- Web：点击顶部工具栏 `新建` 按钮（ARIA `role=button, name="新建"`）
- CLI：执行 `<app> create --title <t> --json`

## Driving it with <tabbit-cli / cua-driver / cli>
Preconditions:
- `Doctor` 检查通过，测试数据目录无同名记录 `Verify-Sample`。

- **打开表单**：通过 `tabbit-cli` 点击 `button[name="新建"]` → 出现标题输入框且保存按钮初始禁用。
- **填写并提交**：填入 `Verify-Sample` 并点击 `保存` → 页面显示已保存状态。
- **第二视图持久化核验**：切回列表页并重新点开 `Verify-Sample` → 详情页完整显示刚保存的字段值，导出视口截图至 `$OUT_DIR/01-persisted.png`。
- **取消草稿负例**：新建填入 `Discard-Me` 后点击 `取消` → 列表页不存在 `Discard-Me`。

## Gotchas
- 保存时服务端会自动 `trim` 首尾空格，断言渲染结果而非原始输入串。
- 仅看到 Toast 提示绝不算通过，必须重回列表页重读确认。
- 清理阶段移除测试条目但保留 `$OUT_DIR/*.png` 证据。
```

---

## 三、高危状态机与不变量检查的 `sync commit` + 破损注入自检（`Able to fail`）

针对并发竞争、幂等重试、配额扣减、权限边界或解析器等单测易漏的高危模块（采用 Property-Based Testing、状态机模型检查或定制不变量校验脚本时）：

1. **覆盖清单与 `sync commit` 锚点**：
   - 在对应的验证说明头显式记录：`Covered Files: [<path/to/file.py>, ...]` 与 `Last Sync Commit: <git-sha>`。
   - 后续凡执行 `git diff <sync_commit>..HEAD -- <Covered Files>` 发现被守护代码发生分支、步序或状态写入口变更，必须先对照新代码审计并更新验证器，严禁拿过时模型跑出的绿灯当证明。
2. **破损注入铁律（A Check Never Seen Failing Proves Nothing）**：
   - 无论是新建不变量检查器，还是随代码演进更新了检查器，跑绿后**必须在工作区临时注入 1 处真实破损变体**（例如注释掉一行幂等锁、颠倒两步状态写入或放行越权分支），实跑确认检查器**当场精准报红拦截**，随后立即还原临时破损并重跑回绿，最后才能推进 `Last Sync Commit`。
