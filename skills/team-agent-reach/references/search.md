# 搜索工具

## Mix-Search（多引擎共识搜索）

Ark 的复合搜索抓取服务（mcporter 已配于 `~/.claude.json`）。多查询 × 多引擎并行 + 位次交错合并 + 去重。

```bash
mcporter call mix-search.search 'queries=["AI workflow engine architecture","workflow 编排引擎 设计","langgraph dify comparison"]' tier=high
```

- **hits≥2 = 跨引擎/跨查询共识信号**，天然抗单一引擎的软文偏置；技术调研优先看高 hits 结果
- `source_type`（community/encyclopedia/media/web）+ `published` 可直接做信源甄别
- `tier=high` 关键任务付费引擎起步；自带 3-5 条中英混合 queries 效果最好
- `crawl(urls)` 是 Jina Reader 强化版：本地 crawl4ai → jina/firecrawl 降级链 + 变更协商
- `research(query)` 一站式便利宏（搜索→选取→抓正文）；有判断力时用 search + crawl 自己挑

## web-search-prime（中文优先网页搜索）

通用网页搜索，参数面正中质量门槛：**域名白名单 + 时效过滤内置**。

```bash
mcporter call web-search-prime.web_search_prime search_query="AI agent workflow engine 架构设计" search_recency_filter="oneYear"
```

- `search_recency_filter`：oneDay/oneWeek/oneMonth/oneYear —— 对齐「2025+ 时效门槛」直接用 oneYear
- `search_domain_filter`：限定域名白名单，等价 `site:` 定向
- `location` 默认 cn，中文内容召回明显优于 Exa；`content_size` 控摘要长度

## Exa AI 搜索

高质量 AI 搜索引擎，适合查找技术文档、官方示例和相关网页。

```bash
mcporter call exa.web_search_exa query="query" numResults=5
mcporter call exa.web_search_exa query="library API code example" numResults=5
```

### 使用场景

| 场景 | 参数 |
|-----|------|
| 网页搜索 | `web_search_exa(query: "...", numResults: 5)` |
| 技术/代码资料 | `web_search_exa(query: "框架名 API 示例", numResults: 5)` |
| 官方文档定向 | query 里带 `site:官方域名`，避免二手解读 |

> Exa MCP 的 `get_code_context_exa` 已弃用且默认不注册。代码问题也使用
> `web_search_exa`；需要精确搜索仓库内容时，改用 `dev.md` 中的 GitHub 搜索。

### 特点

- 擅长英文内容和技术文档
- 可通过查询词定位官方文档和代码示例
- 结果质量高

## 与其他搜索工具对比

| 工具 | 来源 | 适用场景 |
|-----|------|---------|
| Mix-Search | ark (`~/.claude.json`) | 多引擎共识搜索、抗软文、技术调研首选起步 |
| web-search-prime | `~/.claude.json` | 中文优先、域名/时效过滤一步到位 |
| Exa | agent-reach | 英文语义单点快搜、site: 定向 |
| 宿主内置 WebSearch | Claude Code / ZCode 自带 | 无 mcporter 依赖的快速起步，适合先摸面再深入 |
| GitHub 搜索 | agent-reach (dev.md) | 仓库/代码搜索 |
| zread | `~/.claude.json` (dev.md) | 仓库精读（中文问答架构/设计） |

## GitHub 仓库星数门槛

涉及 GitHub 仓库的搜索与推荐，**默认只收 500 星以上**：`gh search repos` 直接带 `--stars=">500"` 过滤，不裸搜。个别特别优秀（官方维护、唯一实现、活跃且对口）或极符合任务要求的仓库可放宽下限，但须**标出实际星数与最近提交时间，并说明放宽理由**。代码搜索（`gh search code`）不受此限，但由它定位到的仓库进入推荐前同样过这道门槛。
