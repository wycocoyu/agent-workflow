#!/usr/bin/env python3
"""Format Douyin transcript markdown files consistently without altering content."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def read_skill_version() -> str:
    skill_md = Path(__file__).resolve().parent.parent / "SKILL.md"
    if not skill_md.exists():
        return "0.0.0"
    for line in skill_md.read_text(encoding="utf-8").splitlines()[:20]:
        if line.startswith("version:"):
            return line.split(":", 1)[1].strip().strip('"').strip("'")
    return "0.0.0"


def clean_title_and_tags(raw_title: str) -> tuple[str, list[str]]:
    tags = re.findall(r"#([^\s#@]+)", raw_title)
    title = re.sub(r"(#[^\s#@]+|@[^\s#@]+)", "", raw_title)
    title = re.sub(r"\s+", " ", title).strip()
    return title, tags


def extract_header_field(header_lines: list[str], key: str) -> str:
    prefix = f"- {key}:"
    for line in header_lines:
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return ""


def format_stats(item: dict) -> str:
    if not any(item.get(k) for k in ("digg_count", "comment_count", "share_count", "collect_count")):
        return ""
    return (
        f"点赞 {item.get('digg_count', 0)} · "
        f"评论 {item.get('comment_count', 0)} · "
        f"转发 {item.get('share_count', 0)} · "
        f"收藏 {item.get('collect_count', 0)}"
    )


def format_body(body: str) -> str:
    lines = []
    for line in body.splitlines():
        cleaned = re.sub(r"\d+\.\d+-\d+\.\d+\s*\|\s*[^:：\n]{1,30}[:：]\s*", "", line).strip()
        if cleaned:
            lines.append(cleaned)
    joined = " ".join(lines)
    # Remove spaces between Chinese chars / quotes introduced by line joining
    joined = re.sub(
        r"(?<=[\u4e00-\u9fff，。！？；：、）】》」”’])\s+(?=[\u4e00-\u9fff（【《「“”‘’0-9A-Za-z])",
        "",
        joined,
    )
    joined = re.sub(r"\s+", " ", joined).strip()

    # Keep closing quotes/brackets attached to sentence end when splitting
    sentences = re.findall(r"[^。！？]+(?:[。！？]+[”」]*|$)", joined)
    paragraphs = []
    buf = ""
    sent_count = 0
    for s in sentences:
        s = s.strip()
        if not s:
            continue
        buf += s
        sent_count += 1
        if sent_count >= 3 and len(buf) >= 120:
            paragraphs.append(buf)
            buf = ""
            sent_count = 0
    if buf:
        paragraphs.append(buf)
    return "\n\n".join(paragraphs)


def render_transcript_md(
    *,
    video_id: str,
    raw_title: str,
    author: str,
    date_str: str = "",
    dur_s: int | float | str | None = None,
    stats_str: str = "",
    tags_line: str = "",
    model_line: str = "- 提取模型: mimo-v2.6-flash",
    body: str = "",
    apply_format: bool = True,
) -> str:
    title, tags = clean_title_and_tags(raw_title)
    if not title:
        title = f"抖音视频 {video_id}"

    dur_str = ""
    if isinstance(dur_s, (int, float)) and dur_s > 0:
        dur_str = f"{int(round(dur_s))}s"
    elif isinstance(dur_s, str) and dur_s.strip():
        dur_str = dur_s.strip()

    resolved_tags = " ".join("#" + t for t in tags) if tags else tags_line
    resolved_author = author.strip() or "未知作者"

    header = [
        f"# {title}",
        "",
        f"- 视频链接: https://www.douyin.com/video/{video_id}",
        f"- 作者: {resolved_author}",
    ]
    if date_str:
        header.append(f"- 发布日期: {date_str}")
    if dur_str:
        header.append(f"- 时长: {dur_str}")
    if stats_str:
        header.append(f"- 互动: {stats_str}")
    if resolved_tags:
        header.append(f"- 标签: {resolved_tags}")
    header.append(model_line)

    rendered_body = format_body(body) if apply_format else body.strip()
    return "\n".join(header) + "\n\n---\n\n" + rendered_body + "\n"


def load_meta_map(out_dir: Path) -> dict[str, dict]:
    meta_map: dict[str, dict] = {}
    json_files = sorted(out_dir.glob("*_all_posts.json")) + sorted(out_dir.glob("*_urls.json"))
    for jf in json_files:
        try:
            items = json.loads(jf.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(items, list):
            continue
        for item in items:
            vid = str(item.get("id") or "")
            if not vid:
                continue
            existing = meta_map.get(vid, {})
            # Merge non-empty values so newer files with stats enrich earlier ones
            merged = {**existing}
            for k, v in item.items():
                if v not in (None, "", 0) or k not in merged:
                    merged[k] = v
            meta_map[vid] = merged
    return meta_map


def format_directory(out_dir: Path) -> int:
    meta_map = load_meta_map(out_dir)
    count = 0
    for md in sorted(out_dir.glob("*.md")):
        if not md.stem.isdigit():
            continue
        vid = md.stem
        text = md.read_text(encoding="utf-8")
        if "---" not in text:
            continue
        header, body = text.split("---", 1)
        header_lines = [l.strip() for l in header.splitlines() if l.strip()]
        raw_title = header_lines[0].lstrip("# ").strip() if header_lines else f"抖音视频 {vid}"

        item = meta_map.get(vid, {})
        if item.get("desc"):
            raw_title = item["desc"]

        author = item.get("author") or extract_header_field(header_lines, "作者") or "未知作者"
        date_str = item.get("date") or extract_header_field(header_lines, "发布日期")
        dur_s = item.get("dur_s") or extract_header_field(header_lines, "时长")
        tags_line = extract_header_field(header_lines, "标签")
        stats_str = format_stats(item) or extract_header_field(header_lines, "互动")
        model_line = next((l for l in header_lines if "提取模型" in l or "提取方式" in l), "- 提取模型: mimo-v2.6-flash")
        is_native_article = "douyin-article-163" in model_line

        rendered = render_transcript_md(
            video_id=vid,
            raw_title=raw_title,
            author=author,
            date_str=date_str,
            dur_s=dur_s,
            stats_str=stats_str,
            tags_line=tags_line,
            model_line=model_line,
            body=body,
            apply_format=not is_native_article,
        )
        md.write_text(rendered, encoding="utf-8")
        count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Format Douyin transcript markdown files in a directory.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {read_skill_version()}")
    parser.add_argument("--dir", default="~/Downloads/douyin-videos", help="Directory containing transcript .md files")
    args = parser.parse_args()

    out_dir = Path(args.dir).expanduser()
    count = format_directory(out_dir)
    print(f"FORMATTED {count} md files")


if __name__ == "__main__":
    main()
