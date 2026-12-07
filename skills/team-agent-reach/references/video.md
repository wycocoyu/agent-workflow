# 视频/播客

YouTube、B站、小宇宙播客的元数据、字幕和音频转录（v1.6.1 统一命令优先）。

## YouTube

```bash
# 元数据（标题/频道/日期/简介）
agent-reach youtube read "URL"

# 搜索视频
agent-reach youtube search "query" --limit 5

# 字幕正文（人工或自动字幕）
agent-reach youtube subtitle "URL" --lang "zh-Hans,zh,en"

# 无字幕时音频转写（需先配置 groq-key 或 openai-key）
agent-reach youtube transcribe "URL"
```

> 底层使用 `yt-dlp`；原生 `yt-dlp --write-comments --skip-download --write-info-json --extractor-args "youtube:max_comments=20" -o "/tmp/%(id)s" "URL"` 可作为评论 best-effort 补充。
> 配置转写密钥：`agent-reach configure groq-key`（隐藏输入，免费）或 `agent-reach configure openai-key`。

## B站 / Bilibili

> ⚠️ **不要用 yt-dlp 读 B站**：B站风控已全面 412 拦截 yt-dlp（实测最新版、直连/代理/带 Cookie 全部无效）。yt-dlp 只用于 YouTube。

```bash
# 搜索 / 热门 / 视频详情（默认渠道，只读无需登录）
agent-reach bilibili search "query" --limit 5
agent-reach bilibili hot --limit 10
agent-reach bilibili read BVxxx

# 首P已有字幕（可能需要登录：agent-reach login bilibili）
agent-reach bilibili subtitle BVxxx
```

### 零配置兜底：搜索 API 直连

```bash
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
curl -s -c /tmp/bili_ck.txt -o /dev/null -A "$UA" "https://www.bilibili.com/"
curl -s -b /tmp/bili_ck.txt -A "$UA" -e "https://www.bilibili.com/" \
  "https://api.bilibili.com/x/web-interface/search/all/v2?keyword=QUERY&page=1"
```

## 小宇宙播客 / Xiaoyuzhou Podcast

可选渠道，需安装 `ffmpeg` 并配置 Groq Key（`agent-reach configure groq-key`）：

```bash
agent-reach add xiaoyuzhou
agent-reach xiaoyuzhou transcribe "https://www.xiaoyuzhoufm.com/episode/EPISODE_ID"
```

## 选择指南

| 场景 | 推荐命令 |
|---|---|
| YouTube 元数据/字幕 | `agent-reach youtube read / subtitle` |
| B站视频详情/搜索/字幕 | `agent-reach bilibili search / read / subtitle` |
| 小宇宙整集转文字 | `agent-reach xiaoyuzhou transcribe` |
| 无字幕 YouTube 转录 | `agent-reach youtube transcribe` |
