---
name: team-1password-secrets
description: 当 Agent 需要获取或注入 API Key、MCP Token、GitLab/GitHub 凭据，或从 1Password AI 保险库读取/运行时注入密钥时使用。只允许访问 AI 库（禁止读取 Personal 库），严禁把任何明文密钥打印到对话、日志或提交进 Git。
---

# 1Password AI 密钥调用与运行时注入规范

将开发与 AI 相关密钥统一托管在 1Password 的专用 `AI` 保险库中。Agent 需要取用未在当前环境变量中提供的密钥时，按本规范从 `AI` 库运行时注入，做到零明文落盘、零日志打印。

## 一、保险库权限边界

- **`AI` 库（允许）**：存放 API Key、MCP Token、研发平台凭据，供脚本与 Agent 按需通过 `op run` / `op read` 注入。
- **`Personal` 库（禁止）**：存放个人账号、邮箱、银行卡等隐私资产，Agent 严禁读取或列举。
- **按需索引**：需要确认当前库内条目名称时，仅运行只读标题查询（严禁打印密钥值）：

```bash
op item list --vault AI --format json </dev/null
```

## 二、标准调用方式（按优先级）

### 1. 首选：`op run` 运行时内存注入（推荐）

在模板文件（如 `.env.template`，可安全入库或放 `/tmp`）中只写 `op://` 引用占位符，不写任何明文：

```env
OPENAI_API_KEY=op://AI/OPENAI_API_KEY/credential
GITHUB_TOKEN=op://AI/GITHUB_TOKEN/credential
```

通过 `op run` 启动目标命令，密钥仅注入子进程环境变量，不落盘且自动脱敏 stdout/stderr：

```bash
op run --env-file=.env.template -- <目标命令>
```

### 2. 次选：`op read` 赋值给临时变量

仅在单条脚本确实需要单个变量时使用，严禁 `echo` 或打印变量值：

```bash
TOKEN="$(op read 'op://AI/GITHUB_TOKEN/credential' </dev/null)"
```

## 三、鉴权与异常处置

- **无头/后台自动化**：优先配置最小权限的 `OP_SERVICE_ACCOUNT_TOKEN`（仅授权 `AI` 库只读），避免弹出桌面端 Touch ID。
- **遇到 `authorization timeout`**：说明未配置 `OP_SERVICE_ACCOUNT_TOKEN` 且桌面端未解锁，立即停下提示用户解锁 `1Password.app` 或配置 Service Account，严禁反复重试死循环。
- **零泄密红线**：严禁将 `op read` / `op item get` 返回的密钥值输出到终端日志、对话回复、Issue、PR 或配置文件中。
