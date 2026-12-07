# 职场招聘

LinkedIn 与 Boss 直聘（v1.6.1 可选渠道，按需 `agent-reach add linkedin` / `agent-reach add boss`）。

## LinkedIn

v1.6.1 已移除旧 LinkedIn MCP 传输，改由统一命令先试公开网页，再按需走站内登录：

```bash
# 搜索公开职位
agent-reach linkedin jobs "AI engineer" --limit 10

# 读取职位详情 JD
agent-reach linkedin read "https://www.linkedin.com/jobs/view/JOB_ID/"
```

> 如需站内登录，请用户本人执行 `agent-reach login linkedin`。当前仅声明 `jobs` 和 `read`，不承诺联系人或动态抓取。

## Boss 直聘

```bash
# 搜索职位
agent-reach boss search "后端 Agent" --limit 10

# 读取职位详情（获取可读薪资与完整 JD）
agent-reach boss read "JOB_URL"
```

> **重要**：搜索结果中若 `salary_encoded=true`，绝不猜薪资数字，必须通过 `agent-reach boss read <链接>` 获取可读薪资。登录不保证平台始终允许访问，详情若因上游误报登录不要让用户反复登录。

## Fallback 方案

公开页面也可直接用 Jina Reader 尝试读取：

```bash
curl -s "https://r.jina.ai/https://linkedin.com/jobs/view/JOB_ID"
```
