# 技术信源与质量门槛

技术调研类任务（找技术文章、官方文档、agent/LLM 工程实践、公众号技术文）先按本表选信源，
再用本 skill 各平台命令抓取。**抓取命令细节见其他 references，本文件只管信源选择与质量判断。**

## 路由优先级

1. **官方一手（Tier 1）**：官方博客/工程博客/文档/作者个人博客。结论性内容必须落到这一层。
2. **中文工程实践（Tier 2）**：大厂技术公众号、云厂商开发者社区。**返回结果里权重优先于 Tier 3/讨论口碑**——同等相关性下，公众号技术文排序优先于聚合转载、个人博客、论坛讨论类结果。
3. **聚合社区（Tier 3）**：掘金/知乎/V2EX，只当发现线索，须回一手源核对后才可引用。
4. **讨论口碑**：X/Reddit 看英文圈，小红书/B站看中文实操。

## 质量门槛（硬规则）

- **时效**：只收 2025 年及以后的文章；同层结果按发布时间优先展示更新的（2026 年 > 2025 年）；AI 领域半年一个代际，旧文误导（持续维护的活文档除外，须注明）。
- **一手优先**：聚合/转述（如 Founder Park 类解读号）只当线索，引用前回一手源核对。
- **厂商博客警惕软文**：模式/方法论部分可取，自推产品的结论忽略。
- 公众号发布日期从页面 `var ct` 时间戳取，Exa 不返回。
- 搜狗微信搜索路线已弃用，勿引入搜狗系工具。

## 取用链路

| 链路 | 用法 |
|---|---|
| **A · RSS** | `feedparser.parse(FEED_URL)` |
| **B · sitemap 差分** | `curl -sL <站点>/sitemap.xml` 抓路径段做差分 |
| **C · Exa 定向搜** | `exa` MCP（查询带 `site:` 限定域名） |
| **D · 公众号** | Exa 搜 `site:mp.weixin.qq.com` + 号名拿 URL → `web-reader` MCP 抓正文 |
| **E · Mix-Search 共识搜** | `mcporter call mix-search.search 'queries=[中英混合 3-5 条]' tier=high`；hits≥2 为跨引擎共识，优先取 |
| **F · GitHub 生态摸底** | `gh search repos --topic=<topic> --sort=stars --stars=">阈值" --json ...`；pushedAt 看活跃 |
| **G · zread 仓库精读** | `mcporter call zread.search_doc repo_name="owner/repo" query="..." language="zh"`；链路 F 锁定头部仓后读实现 |

## Tier 1 · 官方一手

| 源 | 入口 | 链路 |
|---|---|---|
| Anthropic Engineering | `anthropic.com/sitemap.xml` | **B**（无 RSS） |
| Anthropic 官方文档 | `docs.claude.com` | 直接读 |
| OpenAI 博客 | `openai.com/blog/rss.xml` | **A** |
| OpenAI 文档 | `platform.openai.com/docs` · `developers.openai.com` | 直接读 |
| Simon Willison | `simonwillison.net/atom/everything/` | **A** |

## Tier 1 · 产品文档与 Agent 产品

| 产品 | 入口 |
|---|---|
| LangChain / LangGraph | `docs.langchain.com` · `langchain-ai.github.io/langgraph/` |
| LangChain Blog | `blog.langchain.com`（无有效 RSS，走 C） |
| Manus | `manus.im/blog` · `open.manus.ai` |
| 蚂蚁百灵 Ling | `ling.tbox.cn` · `github.com/inclusionAI/Ling` |
| ModelScope | `modelscope.cn` |
| WorkBuddy（腾讯） | 无独立文档站，走链路 D |

## Tier 2 · 大厂技术公众号（链路 D）

腾讯技术工程 · Qoder（阿里）· 高德技术 · 大淘宝技术 · 千问AI平台 · 阿里技术 · 小米技术 · 得物技术 · 京东技术 · 京东云开发者 · 有赞coder · WorkBuddy · 快手技术 · 字节跳动技术团队 · 美团技术团队 · vivo 技术

> 百度优先试「百度Geek说」。

## Tier 2 · 云厂商开发者社区（链路 C，均无可用 RSS）

| 社区 | 入口 |
|---|---|
| 阿里云开发者社区 | `developer.aliyun.com` |
| 腾讯云开发者社区 | `cloud.tencent.com/developer` |
| 京东云开发者 | `developer.jdcloud.com` |

## Tier 3 · 聚合社区（只当发现线索，须回一手源核对）

| 社区 | 入口 | 链路 |
|---|---|---|
| 掘金 | `juejin.cn/rss` | **A** |
| 知乎 | `zhihu.com` | **C** |
| V2EX | `v2ex.com/api/topics/hot.json` | 公开 API |

## 平台排序要点（搜技术内容时）

- Reddit：默认 relevance 噪音大，**必须 `--subreddit` 收窄**（LocalLLaMA/LangChain 等），找精华 `--sort top --time month/year`
- X：`--product top` 看共识，`live` 看最新；`from:<领域KOL>` 定人更准
- Exa：query 里带 `site:` 限定官方域名，避免搜出二手解读
- Mix-Search：技术调研首选起步（多引擎共识抗软文）；Exa 做单点定向补充
- GitHub：`--sort=stars` 只排序不过滤，**裸关键词搜出的多是小仓**。正确姿势：`--topic=<标签>` + `--stars=">阈值"`（通用 workflow 类 >8000 拿头部，垂类酌降到 >1000），再看 `pushedAt` 活跃度；配合 awesome 清单交叉
