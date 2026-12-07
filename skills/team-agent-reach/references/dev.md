# 开发工具

GitHub CLI 

## zread（GitHub 仓库精读）

把仓库转成结构化知识，**支持中文问答**。与 gh CLI 分工：gh 管元数据/高星搜索/issue 列表，zread 管「这个仓库怎么实现的」。

```bash
# 中文搜仓库的文档/issues/commits（架构、子系统、设计决策）
mcporter call zread.search_doc repo_name="langgenius/dify" query="workflow 编排 节点" language="zh"

# 目录结构导航
mcporter call zread.get_repo_structure repo_name="owner/repo" dir_path="src"

# 读指定文件
mcporter call zread.read_file repo_name="owner/repo" file_path="src/index.ts"
```

> 顺序建议：GitHub 链路（sources.md 链路 F）先用 topic+stars 锁定头部仓 → zread 精读架构 →
> 需要精确 issue/PR 元数据再回 gh CLI。

## GitHub (gh CLI)

GitHub 官方命令行工具，用于仓库、Issue、PR、Actions、Release 以及 API 访问。

```bash
# 认证
gh auth login
gh auth status

# 搜索（仓库默认 ≥500 星过滤，个别优秀/极对口可放宽但须报星数与理由，规则见 search.md）
gh search repos "query" --sort stars --limit 10 --stars=">500"
gh search code "query" --language python

# 仓库
gh repo view owner/repo
gh repo clone owner/repo
gh repo create my-repo --private
gh repo fork owner/repo
gh repo fork owner/repo --clone
gh repo sync owner/repo

# Issues
gh issue list -R owner/repo --state open
gh issue view 123 -R owner/repo
gh issue create -R owner/repo --title "Title" --body "Body"

# Pull Requests
gh pr list -R owner/repo --state open
gh pr view 123 -R owner/repo
gh pr create -R owner/repo --title "Title" --body "Body"
gh pr checks 123 --repo owner/repo

# Actions / CI
gh run list --repo owner/repo --limit 10
gh run view <run-id> --repo owner/repo
gh run view <run-id> --repo owner/repo --log-failed
gh workflow list --repo owner/repo

# Releases
gh release list -R owner/repo
gh release create v1.0.0

# API
gh api /user
gh api repos/owner/repo

# JSON 输出
gh issue list --repo owner/repo --json number,title --jq '.[] | "\(.number): \(.title)"'
```


## 选择指南

| 工具 | 来源 | 用途 |
|-----|------|------|
| gh CLI | agent-reach | Git 操作 |
| zread | my-mcp-tools | 读仓库内容 |
| context7 | my-mcp-tools | 查技术文档 |
