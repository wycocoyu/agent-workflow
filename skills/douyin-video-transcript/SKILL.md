---
name: douyin-video-transcript
version: 2.1.0
description: 抖音全量博主与单条/短链抓链（含视频、图文原图与 aweme_type=163 原生长文直取）、批量无水印下载、MiMo 分段转写清洗、Google Drive 凭据校验与嵌套目录去重归档、以及下游 LLM Wiki 差量缝合或女娲蒸馏的完整端到端 SOP：用 Tabbit 登录态（抓完自动 --discard 回收页签）+ dtk（NativeSigner + dtk.urls）抓博主全量或解析分享短链/口令，batch_process.py 对原生长文 0 Token 直落 .md、对视频自动按时长分段调用 MiMo 2.6 Flash 转写排版，预检 Drive 凭据与云端去重列表后才清理本地 MP4，最终迁入下游归档目录。
---

# 抖音抓链、分段转写清洗与归档 SOP（v2.1.0）

将「抓链（整号或零散链接/口令，覆盖视频 + 图文 + `163` 长文） → 嵌套去重与下载/`>240s` 自动分段转写（长文 `0` Token 直出） → Drive 去重备份 → 暂存区迁出与下游 LLM Wiki 差量归档（或可选女娲蒸馏）」沉淀为标准流水线。

## 固定资产与通用边界

- **进行时暂存目录**：`~/Downloads/douyin-videos/`（仅作下载、转写、排版与待上传暂存区，全部上云校验完成后迁出至目标归档目录，保持暂存区洁净）
- **dtk 签名运行环境**：`~/tools/douyin-api`（`uv run --project ~/tools/douyin-api python ...`，可在任意目录执行，无需先 `cd`）
- **Google Drive 默认归档目录**：`Douyin-Videos-Archive`（Folder ID：`<YOUR_GDRIVE_FOLDER_ID>`，可用 `--drive-folder` 覆盖）
- **MiMo 凭据文件**：优先读取 `~/.config/mimo/token_plan.env`（Token Plan 格式：`tp-` 密钥 + `https://token-plan-cn.xiaomimimo.com/v1` + `api-key` 请求头），不存在时回退 `~/.config/mimo/env`（严禁打印、落盘到 `.md` 或提交进 Git）
- **详细技术规范与排坑记录**：见 [references/pipeline-spec.md](references/pipeline-spec.md)

## 四段式标准 SOP

### 阶段一：抓链与元信息提取（`fetch_author_urls.py`）

同时支持**整号全量抓取**与**单条/零散链接/抖音分享口令**，统一导出含互动 4 指标的标准 `*_urls.json` 与 `*_urls.md`：

```bash
# 模式 A：抓取博主全量作品（可选 --keywords 筛选）
uv run --project ~/tools/douyin-api python \
  ~/.gemini/config/skills/douyin-video-transcript/scripts/fetch_author_urls.py \
  --sec-uid "<SEC_USER_ID>" \
  --keywords 关键词1 关键词2 \
  --prefix author_batch \
  --from-tabbit

# 模式 B：直接传单条链接、v.douyin.com 短链或整段分享口令（--urls 或 --url-file）
uv run --project ~/tools/douyin-api python \
  ~/.gemini/config/skills/douyin-video-transcript/scripts/fetch_author_urls.py \
  --urls "https://v.douyin.com/xxx/" "https://www.douyin.com/video/6928586051221015815" \
  --prefix single_batch \
  --from-tabbit
```

产出 `*_urls.json`（自动识别 `media_type`：`video` 带 `mp4_url` 直链、`album` 带高清 `image_urls`、`article` 即 `aweme_type=163` 自动补全完整 `article_markdown` 正文；`export_cookie_from_tabbit` 抓完自动 `--discard` 关闭临时抖音页签防内存泄漏）与 `*_urls.md`。若直链隔日过期报 `403`，按原命令重跑一次即可刷新直链。

### 阶段二：批量下载、分段转写与 Drive 归档（`batch_process.py`）

自动执行四道保护：**① 递归去重跳过**（同时检查暂存目录与可重复传入的 `--archive-dir` 及其子目录，避免已归档或已隔离稿重复花 token）**② 原生长文直出**（含 `article_markdown` 的 `aweme_type=163` 帖子直接 `0` Token 生成标准 `.md`）**③ 超长分段**（`>240s` 自动调 `ffmpeg -f segment -segment_time 130` 切片转写并无缝拼接，单条直接调用 `format_md` 排版输出）**④ Drive 预检与防误删**（先查云端已有文件名再上传，遇到 `403 rateLimitExceeded` 退避重试，**上传失败绝不静默删本地 `.mp4`**）：

```bash
# Agent 环境运行（自动校验 Drive 凭据、去重上传并清理已上云 MP4）
python3 ~/.gemini/config/skills/douyin-video-transcript/scripts/batch_process.py \
  --input ~/Downloads/douyin-videos/single_batch_urls.json \
  --archive-dir "<可选: 既有文字稿归档目录>"

# 本机普通终端独立运行（无 Drive 凭据时跳过上传，如需转完即删加 --delete-mp4）
python3 ~/.gemini/config/skills/douyin-video-transcript/scripts/batch_process.py \
  --input ~/Downloads/douyin-videos/single_batch_urls.json \
  --no-drive \
  --delete-mp4

# 离线跑完后在已授权 Agent 环境一键补传 Drive 缺失的 .md / .json / .mp4 并清理已上云 MP4
python3 ~/.gemini/config/skills/douyin-video-transcript/scripts/batch_process.py \
  --out-dir ~/Downloads/douyin-videos \
  --sync-drive
```

### 阶段三：全量复洗排版与暂存区迁出（`format_md.py`）

虽然 `process_video.py` 已在转写时直接应用排版，若需批量回填新抓回的 JSON 互动数据或清洗历史目录，可执行：

```bash
python3 ~/.gemini/config/skills/douyin-video-transcript/scripts/format_md.py \
  --dir ~/Downloads/douyin-videos
```

核验新批次 `.md` 与清单均已 `--sync-drive` 上云后，按目标项目规定把文字稿与 `*_urls.json` / `*_urls.md` 从 `~/Downloads/douyin-videos/` 迁入对应的业务或知识库归档目录并刷新索引，保持暂存区清空待命。

### 阶段四：下游知识库差量归档或可选独立蒸馏

- **模式 A（推荐 · 持续演进的 LLM Wiki 知识库）**：按目标知识库规程在单篇 `.md` 顶部写入分层元数据（如 `tier` / `stage`），将高信净稿、低置信观察稿与重复/剔除稿物理分流落盘，并仅对真增量向主题卡做差量缝合（附原稿路径与行号），避免静态大提示词重复蒸馏。
- **模式 B（一次性静态角色/方法论 Skill）**：通过 `agy-spawn` 拉起独立会话，读取 [nuwa-skill/SKILL.md](~/.gemini/config/skills/nuwa-skill/SKILL.md)，以「本地语料模式」读取目标归档目录下的 `.md` 逐字稿（排除 `INDEX.md` 与 `*_urls.md`），蒸馏完成后运行 `quality_check.py` 机检验收。

## 注意事项

- 严禁把 `~/.config/mimo/env` 或任何 API Key 写入 `.md`、日志或 Git。
- 团队共享技能仓库内不得写死个人隐私目录路径，私人归档路径统一通过 `--archive-dir` 与 `--dir` 参数传入。
- `gdrive` 在无 OAuth Token 的普通子进程中会报 `no credentials found`，`batch_process.py` 已改为预检提示一次并自动保留 `.mp4`，切到已授权 Agent 环境跑 `--sync-drive` 即可补齐云端。
