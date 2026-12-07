# 社交媒体 & 社区

小红书、Twitter/X、B站、V2EX、Reddit、Facebook、Instagram。

## 小红书 / XiaoHongShu

先运行 `agent-reach doctor --text` 确认 `xiaohongshu` 已接入；首次使用按需执行 `agent-reach add xiaohongshu` 与 `agent-reach login xiaohongshu`（或直接用本机 `tabbit` 技能内置的 `playbooks/xiaohongshu/webmcp.md` 读取 Tabbit 中已打开笔记）。

### Agent Reach 统一命令（v1.6.1 首选，只读 JSON）

```bash
# 搜索笔记
agent-reach xiaohongshu search "query" --limit 10

# 读笔记正文与互动数据（必须传入含 xsec_token 的完整链接）
agent-reach xiaohongshu read "NOTE_URL"

# 读已加载评论与楼中楼回复（不承诺完整导出）
agent-reach xiaohongshu comments "NOTE_URL"
```

### 通用注意事项

> **认证边界**：Agent Reach 不替用户登录，不索要密码或输出 Cookie。登录失效时请用户本人执行 `agent-reach login xiaohongshu`（详见 [sessions.md](sessions.md)）。
>
> **xsec_token 限制**：小红书强制 `xsec_token` 校验，**不能直接用裸 `note_id` 去读**；先从搜索、feed 或页面拿到完整链接再读。
>
> **图文边界与频控**：`read` 只返回文字描述，不声称看懂图片或视频。高频批量请求会触发验证码，遇到 `PLATFORM_BLOCKED` 立即停止并请用户在官方页处理。
>
> **桌面直连备选**：如果目标笔记已在 Tabbit 浏览器打开，优先走 `tabbit` skill 内置 `playbooks/xiaohongshu/webmcp.md`（支持读正文、提取/下载图片、分页读最多 200 条可见评论），无需给 Tabbit 装 OpenCLI 扩展。

## Twitter/X

### Agent Reach 统一命令（v1.6.1 首选，只读 JSON）

```bash
# 搜索推文
agent-reach twitter search "query" --limit 10

# 读取用户资料
agent-reach twitter profile username

# 读取用户最新推文
agent-reach twitter tweets username --limit 10

# 读取单条推文与对话串
agent-reach twitter thread "https://x.com/username/status/ID"
```

> 需要登录时请用户本人运行 `agent-reach login twitter`。若在 Tabbit 内已打开 X 页面，也可直接用 `tabbit` skill 内置 `playbooks/x-com/webmcp.md`。

### 失败时的降级与重试链（按序执行，成功即停）

1. 先核对 `agent-reach doctor --text` 与错误码；偶发超时/上游变动最多重试一次
2. 若返回 `NEED_LOGIN`，请用户本人执行 `agent-reach login twitter` 后再验证
3. 若返回 `UPSTREAM_BROKEN` 且工具过时，经用户同意后运行 `agent-reach update`
4. 仍不可用或无登录态时，立即切换下方「免登录高信噪比穿透链路（Exa + 镜像站 + Jina Reader）」

### 免登录高信噪比穿透链路（Exa + 镜像站 + Jina Reader）

当没有配置 `TWITTER_AUTH_TOKEN`、或官方 GraphQL 端点改动报错时，执行免登录高信噪比三级穿透链路：

1. **第一梯队：Exa 语义检索穿透**
   使用 Exa 语义搜索接口，搭配特定问题描述与大 V 姓名，穿透防爬屏障：
   ```bash
   mcporter call exa.web_search_exa query="花叔 OR AlchainHust worktree" numResults=5
   ```
2. **第二梯队：专业镜像长推展开（Twiscan / UnrollNow / TopicDigg）**
   当拿到 X 链接或 Handle 时，通过镜像平台直接获取完整长推转录与评论互动：
   - Twiscan 快照：`https://twiscan.com/zh_CN/x/<username>/<tweet_id>`
   - UnrollNow 线程展开：`https://unrollnow.com/status/<tweet_id>`
3. **第三梯队：Jina Reader 文本提取**
   将任何 X 帖子链接前置 `https://r.jina.ai/`，直接提取干净纯文本与回复树：
   ```bash
   curl -s "https://r.jina.ai/https://x.com/<username>/status/<id>"
   ```

### 工业级热门推文过滤操作符

在检索推文时，强制带上以下高互动量过滤参数，切断 90% 以上的无意义水帖：
- **互动量门槛**：`min_faves:50`（只看点赞 50 以上的热门讨论），`min_retweets:10`（只看有实质传播的技术贴）
- **结构过滤**：`filter:links -filter:replies`（剔除灌水回复，只看带外链、长文或架构方案的主推）
- **具名定向**：`from:<handle>`（直接查询指定专家或团队账号）
- **组合范例**：`"worktree" (claude OR cursor) min_faves:50 filter:links`

### AI Coding 核心信源名录（KOL Directory）

在遇到 AI 辅助编程、智能体架构、评测争议时，优先使用 `from:<handle>` 或 Handle 组合检索：

| 领域 / 阵营 | 博主姓名 / 机构 | X Handle | 核心关注领域与专长 |
| :--- | :--- | :--- | :--- |
| **中文前沿架构** | 花叔 | `@AlchainHust` | Claude Code 深度实战、FanBox 驾驶舱、多 Agent 架构 |
| **中文工程规范** | dotey (宝玉) | `@dotey` | AGENTS.md 规范、工程踩坑、AI 落地体系化总结 |
| **中文工具链动态** | 向阳 | `@Tisoga` | AI Coding 每日动态、最新开源命令行与 CLI 测评 |
| **中文产品洞察** | 归藏 | `@op7418` | 视觉多模态、新模型评测、智能体工作流设计 |
| **官方与核心作者** | Boris Cherny | `@bcherny` | Claude Code 创始人、官方架构理念与实操技巧 |
| **国际架构意见领袖** | Swyx | `@swyx` | Latent Space 播客、Agent Native、AI 基础设施演进 |
| **国际工程专家** | Lauren Tan | `@poteto` | Cloud Agents、SpaceX / React Core 前沿工程实践 |
| **测试与自治门禁** | Jesse Vincent | `@jessepva` | Superpowers 创始人、The Iron Law 确证门禁 |

### 双层漏斗调研 SOP

```text
明确调研议题与核心争议
↓
第一层：粗排打捞风向（操作符过滤 + 黑话组合）
使用 "议题" min_faves:50 扫描全网争论焦点，提炼争议两派的核心观点
↓
第二层：精排纵深求证（核心名录 Handle 穿透）
根据提炼出的核心关键词，定向检索花名册专家（from:AlchainHust 等）抓取落地长文
↓
形成带原始引用与退出码凭据的工业级调研结论
```

### 重要注意事项

> **登录与风控**：不要在 VPS/数据中心 IP 上高频调用；遇到 `RATE_LIMITED` / `PLATFORM_BLOCKED` 立即停止。
>
> **输出格式**：`agent-reach` 默认输出结构化 JSON（`ok / items / raw / error`），避免手拼解析脚本。

## B站 / Bilibili

> ⚠️ **不要用 yt-dlp 读 B站**（风控已全面 412 拦截，实测无解）。统一用 `agent-reach bilibili`。

```bash
# 搜索 / 热门 / 视频详情（默认渠道，只读无需登录）
agent-reach bilibili search "query" --limit 5
agent-reach bilibili hot --limit 10
agent-reach bilibili read BVxxx

# 字幕（首P已有字幕，可能需要登录：agent-reach login bilibili）
agent-reach bilibili subtitle BVxxx
```

> 详细命令（音频转写、API 直连兜底）见 [references/video.md](video.md)。

## V2EX (公开 API)

无需认证，直接调用公开 API。

### 热门主题

```bash
curl -s "https://www.v2ex.com/api/topics/hot.json" -H "User-Agent: agent-reach/1.0"
```

### 节点主题

```bash
# node_name 如: python, tech, jobs, qna, programmers
curl -s "https://www.v2ex.com/api/topics/show.json?node_name=python&page=1" -H "User-Agent: agent-reach/1.0"
```

### 主题详情

```bash
# topic_id 从 URL 获取，如 https://www.v2ex.com/t/1234567
curl -s "https://www.v2ex.com/api/topics/show.json?id=TOPIC_ID" -H "User-Agent: agent-reach/1.0"
```

### 主题回复

```bash
curl -s "https://www.v2ex.com/api/replies/show.json?topic_id=TOPIC_ID&page=1" -H "User-Agent: agent-reach/1.0"
```

### 用户信息

```bash
curl -s "https://www.v2ex.com/api/members/show.json?username=USERNAME" -H "User-Agent: agent-reach/1.0"
```

### Python 调用示例

```python
from agent_reach.channels.v2ex import V2EXChannel

ch = V2EXChannel()

# 获取热门帖子
topics = ch.get_hot_topics(limit=10)
for t in topics:
    print(f"[{t['node_title']}] {t['title']} ({t['replies']} 回复)")

# 获取节点帖子
node_topics = ch.get_node_topics("python", limit=5)

# 获取帖子详情 + 回复
topic = ch.get_topic(1234567)
print(topic["title"], "—", topic["author"])

# 获取用户信息
user = ch.get_user("Livid")
```

> **节点列表**: https://www.v2ex.com/planes

## Reddit

v1.6.1 优先尝试公开网页路径，站点工具临时失败时也会回退公开网页；如需站内搜索或登录后路径，先执行 `agent-reach add reddit`。

```bash
# 搜索帖子（默认公开优先；--backend opencli 走站内）
agent-reach reddit search "query" --limit 10

# 读帖子正文与热门评论
agent-reach reddit read "https://www.reddit.com/r/LocalLLaMA/comments/POST_ID/"

# 浏览 subreddit 最新帖子
agent-reach reddit subreddit LocalLLaMA --limit 10
```

> 注意：若当前出口 IP 触发 Reddit `blocked by network security`（HTTP 403），属于网络/IP 层拦截，重登无效，切勿反复重试；可改用 `--backend public-web` 或 Exa `site:reddit.com` 兜底。

## Facebook

实验渠道，需先 `agent-reach add facebook` 并按需 `agent-reach login facebook`。当前仅声明 `search` 与 `profile`，不承诺独立帖文全文或评论导出。

```bash
agent-reach facebook search "query" --limit 10
agent-reach facebook profile zuck
```

## Instagram

实验渠道，需先 `agent-reach add instagram` 并按需 `agent-reach login instagram`。`search` 仅搜用户（非全站帖子关键词搜索），没有任意帖子 `read` 或独立 `comments` 动作。

```bash
agent-reach instagram search "query" --limit 10
agent-reach instagram profile nasa
agent-reach instagram posts nasa --limit 12
```

> 若报 `UPSTREAM_BROKEN`（例如上游接口变更返回 404），直接向用户说明平台暂时不可用，不要误诊为未登录或反复重试。
