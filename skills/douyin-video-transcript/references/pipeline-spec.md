# 抖音抓链、分段转写清洗与归档技术规范（v2.0.0）

> 版本演进：`v2.0.0`（2026-11-24）新增单链/短链/口令直抓（`dtk.urls` + `douyin.content_detail`）、`ffprobe`+`ffmpeg` 长音频自动分段与重试、转写即排版、`gdrive` 凭据预检去重防误删、`--sync-drive`、`--archive-dir` 与 `format_md --dir`；`v1.0.0` 仅覆盖博主整号抓链、单段转写与手动排版。

## 1. 抓链技术选型（`dtk + Tabbit`）

| 方案 | 实测结果 | 适用场景 |
|---|---|---|
| `yt-dlp`（2026.08.19） | 带最新 Cookie 仍报 `403` | 不适用抖音详情与主页 |
| `f2`（0.0.1.7） | 主页接口第 0 页即报 `403` | 签名参数已过时 |
| `Tabbit` 滚动/JS 截包 | 易受 20s 脚本限制与页面改动影响 | 仅应急人工排查 |
| `Tabbit` 登录态 + `dtk` | `88` 页 `1,741 / 1,741` 且单视频 `content_detail` 200 OK | **整号与单条/短链统一入口** |

关键细节：
- **为什么 `douyin.content_detail` 必须带浏览器 Cookie**：`/aweme/v1/web/aweme/detail/` 受 `x-secsdk-web-signature` 保护，裸访客 Cookie 缺少 `UIFID_TEMP` 会直接返回 `403 Blocked by ArgusSecurityPlugin Uifid Not Found`。传 `--from-tabbit` 从 Tabbit 导出真实 Cookie 后，`NativeSigner` 自动生成 `web_signed=True` 签名并稳定拿到 `aweme_detail`。
- **短链与分享口令解析**：`fetch_author_urls.py` 通过 `dtk.urls.extract_urls` + `dtk.urls.resolve` 跟踪 `v.douyin.com` 重定向，兼容裸 ID、标准 `/video/<id>`、`/note/<id>`、`/user/<sec_uid>` 与完整抖音分享口令。
- **图文笔记判定**：部分抖音图文笔记会在 `video.duration` 携带背景音乐时长，必须结合 `bool(item.get("images"))` 判定图文并将 `dur_s` 置 `0`、清空 `mp4_url`，避免误当有声口播下载。

## 2. MiMo Token Plan 实测与分段规程（默认 `https://token-plan-cn.xiaomimimo.com/v1`）

- **凭据与协议格式**：脚本默认优先读取 `~/.config/mimo/token_plan.env`（不存在时回退 `~/.config/mimo/env`）。检测到 Token Plan（`tp-`/`ttp-` 密钥或 `token-plan` 域名）时自动走 `https://token-plan-cn.xiaomimimo.com/v1/chat/completions` 并发送 `api-key` 请求头（按量付费 `sk-` 密钥仍走 `api.xiaomimimo.com/v1` + `Authorization: Bearer`）。实测 Token Plan 对中文语音 `input_audio` 与短视频 `video_url` 均原生支持。

- **`mimo-v2.6-flash`（推荐，纯音频模式 `--mode audio`）**：
  - `ffmpeg -vn -ac 1 -ar 16000 -b:a 64k` 抽单声道 MP3 后以 `input_audio` 传入，关闭思考（`"thinking": {"type": "disabled"}`），比直传整段视频省约 31 倍 token 且减少同音误字。
  - **自动分段阈值**：实盘中 285 条存档里有 82 条超过 `240s`（最长 `621s`），单次请求易触 `180s` 超时。`process_video.py` 现用 `ffprobe` 读取真实时长，超过 `--split-threshold 240` 秒自动以 `ffmpeg -f segment -segment_time 130 -c copy` 切片逐段转写并累加 token，输出标注 `mode=audio-split`。
  - **瞬态重试**：对 HTTP `429`、`5xx`、网络超时期默认最多重试 3 次（退避 `2s / 4s`），对参数错误 `400` / 鉴权失败 `401` 立即失败不空耗。
- **`mimo-v2.6-flash`（全模态视频模式 `--mode video`）**：
  - 仅用于无口播、纯画面字幕或 PPT 录屏视频。

## 3. 转写即清洗与统一格式化（`format_md.py`）

- **单源渲染**：`process_video.py` 直接调用 `format_md.render_transcript_md`，新产出的 `.md` 立即完成标题 `#标签` / `@提及` 剥离、互动数据（`点赞/评论/转发/收藏`）补全、`SPEAKER_XX:` 时间戳去除及每 `3+` 句且 `>=120` 字拆段。
- **目录复洗**：支持 `format_md.py --dir <目录>` 对任意目录批量重排与 JSON 元数据回填（自动跳过 `INDEX.md`、`*_urls.md` 等非纯数字文件名）。

## 4. Google Drive 归档防线（`batch_process.py`）

- **Drive 文件夹**：默认 `<YOUR_GDRIVE_FOLDER_ID>`（`Douyin-Videos-Archive`），可通过 `--drive-folder` 覆盖。
- **启动预检与防误删**：启动先执行 `gdrive readonly ls <folder_id> --max 0 --json`。既检测运行环境是否持有有效 OAuth 凭据，又一次性拉取云端现有文件名集合。
  - 已在云端的文件直接跳过（避免重复对象副本）。
  - 遇 `rateLimitExceeded`（HTTP 403/429/503）自动退避重试最多 3 次。
  - **安全删档铁律**：启用了 Drive 上传且本次上传失败时，**强制保留本地 `.mp4`**（即使传入 `--delete-mp4`），杜绝静默丢片。
- **增量补传**：无凭据环境跑完本地转写后，切到有授权 Agent 环境运行 `--sync-drive` 自动补传缺失的 `.md` / `*_urls.json` / `*_all_posts.json` / `.mp4`，确认 `.mp4` 与同名 `.md` 双双上云后再删本地 `.mp4`。
- **暂存区退场与跨仓去重**：个人或业务文字稿迁出 `~/Downloads/douyin-videos/` 进入下游归档仓后，下次批量跑时可传 `--archive-dir <归档目录>` 避免重复下载同一视频。

## 5. 下游女娲蒸馏衔接

- 蒸馏阶段：`agy-spawn` 拉起 `Gemini 4 Hydrogen (XHigh)` 会话，读取 [nuwa-skill/SKILL.md](~/.gemini/config/skills/nuwa-skill/SKILL.md)，最后用 `quality_check.py <skill_dir>` 机检验收（`EXIT=0`）。
