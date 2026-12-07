#!/usr/bin/env python3
"""Fetch Douyin author works or arbitrary video/share URLs via dtk NativeSigner + wreq.

Run inside ~/tools/douyin-api environment:
  # Author full posts:
  uv run --project ~/tools/douyin-api python \
    ~/.gemini/config/skills/douyin-video-transcript/scripts/fetch_author_urls.py \
    --sec-uid MS4wLjABAAAAj3Etywa3VW4v3bDeR0KUDZul4VJamsaK1aTGU8e7x-8 \
    --keywords 风象 天秤 --prefix taobaibai --from-tabbit

  # Single / batch video URLs, short links, or pasted share text:
  uv run --project ~/tools/douyin-api python \
    ~/.gemini/config/skills/douyin-video-transcript/scripts/fetch_author_urls.py \
    --urls "https://v.douyin.com/xxx/" "https://www.douyin.com/video/6928586051221015815" \
    --prefix batch_pick --from-tabbit
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from format_md import read_skill_version


UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
_URL_FALLBACK_RE = re.compile(r"https?://[^\s\u4e00-\u9fff，。！？；：、（）【】《》「」]+")


def _require_dtk() -> tuple[Any, ...]:
    try:
        import httpx
        import wreq
        from dtk.core.types import Platform
        from dtk.platforms.douyin.adapter import DouyinAdapter
        from dtk.signing.base import RequestSpec as SignRequestSpec, SigningSession, StaticFingerprint
        from dtk.signing.native.signer import NativeSigner
        from dtk.urls import ResourceKind, extract_urls, resolve
    except ImportError as exc:
        raise RuntimeError(
            "dtk/wreq/httpx not available in this Python interpreter. "
            "Run via: uv run --project ~/tools/douyin-api python ..."
        ) from exc
    return (
        httpx,
        wreq,
        Platform,
        DouyinAdapter,
        SignRequestSpec,
        SigningSession,
        StaticFingerprint,
        NativeSigner,
        ResourceKind,
        extract_urls,
        resolve,
    )


def parse_cookie_string(cookie_str: str) -> dict[str, str]:
    return {
        k.strip(): v.strip()
        for part in cookie_str.split(";")
        if "=" in part
        for k, v in [part.strip().split("=", 1)]
    }


def extract_image_urls(item: dict) -> list[str]:
    out: list[str] = []
    for img in item.get("images") or []:
        if not isinstance(img, dict):
            continue
        ulist = img.get("url_list") or []
        if ulist:
            out.append(str(ulist[0]))
    return out


def extract_article_fields(item: dict) -> tuple[str, str]:
    ai = item.get("article_info")
    if not isinstance(ai, dict):
        return "", ""
    title = str(ai.get("article_title") or "").strip()
    raw_content = ai.get("article_content") or ""
    markdown = ""
    if isinstance(raw_content, str) and raw_content.strip():
        try:
            parsed = json.loads(raw_content)
            if isinstance(parsed, dict):
                markdown = str(parsed.get("markdown") or parsed.get("long_article_abstract") or "").strip()
            else:
                markdown = raw_content.strip()
        except json.JSONDecodeError:
            markdown = raw_content.strip()
    elif isinstance(raw_content, dict):
        markdown = str(raw_content.get("markdown") or raw_content.get("long_article_abstract") or "").strip()
    return title, markdown


def aweme_item_to_record(item: dict) -> dict | None:
    aid = item.get("aweme_id")
    if not aid:
        return None
    ct = item.get("create_time") or 0
    aweme_type = int(item.get("aweme_type") or 0)
    image_urls = extract_image_urls(item)
    article_title, article_markdown = extract_article_fields(item)
    is_article = aweme_type == 163 or bool(article_markdown) or isinstance(item.get("article_info"), dict)
    is_album = bool(image_urls) and not is_article
    urls = (item.get("video") or {}).get("play_addr", {}).get("url_list") or []
    stats = item.get("statistics") or {}
    dur_ms = (item.get("video") or {}).get("duration") or 0
    is_non_video = is_article or is_album
    media_type = "article" if is_article else ("album" if is_album else "video")
    desc = item.get("desc") or article_title or ""
    return {
        "id": str(aid),
        "url": f"https://www.douyin.com/video/{aid}",
        "date": datetime.fromtimestamp(ct).strftime("%Y-%m-%d") if ct else "",
        "create_time": ct,
        "aweme_type": aweme_type,
        "media_type": media_type,
        "dur_s": 0 if is_non_video else round(dur_ms / 1000),
        "author": (item.get("author") or {}).get("nickname") or "",
        "desc": desc,
        "digg_count": stats.get("digg_count", 0),
        "comment_count": stats.get("comment_count", 0),
        "share_count": stats.get("share_count", 0),
        "collect_count": stats.get("collect_count", 0),
        "mp4_url": "" if is_non_video else (urls[0] if urls else ""),
        "image_urls": image_urls,
        "article_title": article_title,
        "article_markdown": article_markdown,
    }


def extract_target_tokens(raw_inputs: list[str]) -> list[str]:
    """Normalize arbitrary URLs, Douyin share-copy strings, or bare IDs into URL tokens."""
    try:
        from dtk.urls import extract_urls as dtk_extract
    except ImportError:
        dtk_extract = None

    tokens: list[str] = []
    seen: set[str] = set()
    for raw in raw_inputs:
        for line in raw.splitlines():
            text = line.strip()
            if not text or text.startswith("#"):
                continue
            if re.fullmatch(r"\d{15,22}", text):
                candidates = [f"https://www.douyin.com/video/{text}"]
            elif dtk_extract is not None:
                candidates = dtk_extract(text)
            else:
                candidates = _URL_FALLBACK_RE.findall(text)
            for cand in candidates:
                if cand not in seen:
                    seen.add(cand)
                    tokens.append(cand)
    return tokens


async def resolve_url_targets(tokens: list[str]) -> tuple[list[str], list[str]]:
    """Expand short links via dtk.urls.resolve and split into (video_ids, sec_uids)."""
    httpx, _, Platform, _, _, _, _, _, ResourceKind, _, resolve = _require_dtk()
    video_ids: list[str] = []
    sec_uids: list[str] = []
    seen_v: set[str] = set()
    seen_u: set[str] = set()

    async with httpx.AsyncClient(follow_redirects=False, timeout=15.0, headers={"User-Agent": UA}) as client:
        async def fetch_redirect(url: str) -> str | None:
            resp = await client.get(url)
            if 300 <= resp.status_code < 400:
                return resp.headers.get("location")
            return None

        for tok in tokens:
            kind = await resolve(tok, fetch_redirect)
            if kind.platform is not Platform.DOUYIN:
                raise ValueError(f"Unsupported platform URL for Douyin skill: {tok}")
            if kind.resource is ResourceKind.VIDEO and kind.resource_id:
                if kind.resource_id not in seen_v:
                    seen_v.add(kind.resource_id)
                    video_ids.append(kind.resource_id)
            elif kind.resource is ResourceKind.USER and kind.resource_id:
                if kind.resource_id not in seen_u:
                    seen_u.add(kind.resource_id)
                    sec_uids.append(kind.resource_id)
            else:
                raise ValueError(f"Unsupported Douyin resource ({kind.resource}): {tok}")
    return video_ids, sec_uids


def export_cookie_from_tabbit(seed_url: str = "https://www.douyin.com/") -> str:
    tabbit = Path.home() / ".local/bin/tabbit-cli"
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tmp:
        cookie_file = Path(tmp.name)
    js = f"""
const fs = require('fs');
await page.goto({json.dumps(seed_url)}, {{waitUntil: "domcontentloaded"}});
await page.waitForTimeout(2500);
const cookies = await context.cookies("https://www.douyin.com");
fs.writeFileSync({json.dumps(str(cookie_file))}, cookies.map(c => `${{c.name}}=${{c.value}}`).join('; '));
return {{count: cookies.length}};
"""
    try:
        subprocess.run(
            [str(tabbit), "nodejs", "--task", "Get Cookie", "--request-id", "export-cookie"],
            input=js,
            text=True,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        subprocess.run(
            [str(tabbit), "finish", "--task", "Get Cookie", "--discard"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return cookie_file.read_text(encoding="utf-8").strip()
    finally:
        cookie_file.unlink(missing_ok=True)


async def fetch_all_posts(sec_uid: str, cookie_str: str, max_pages: int = 200) -> list[dict]:
    _, wreq, Platform, DouyinAdapter, SignRequestSpec, SigningSession, StaticFingerprint, NativeSigner, _, _, _ = _require_dtk()
    cookie_dict = parse_cookie_string(cookie_str)
    adapter = DouyinAdapter()
    signer = NativeSigner(Platform.DOUYIN)
    fp = StaticFingerprint(user_agent=UA, browser_platform="Win32", screen_width=1920, screen_height=1080)
    session = SigningSession(cookies=cookie_dict)

    client = wreq.Client(emulation=wreq.Emulation.Chrome131)
    cursor = "0"
    posts: dict[str, dict] = {}
    for page_num in range(1, max_pages + 1):
        raw_spec = adapter.build_request("douyin.author_posts", sec_user_id=sec_uid, cursor=cursor, count=20)
        sign_spec = SignRequestSpec(
            url=raw_spec["url"],
            method=raw_spec.get("method", "GET"),
            params=raw_spec.get("params") or {},
            headers=raw_spec.get("headers") or {},
            body=raw_spec.get("body"),
        )
        signed = await signer.sign(sign_spec, fp, session)
        resp = await client.get(
            f"{raw_spec['url']}?{signed.query}",
            headers={**(raw_spec.get("headers") or {}), **signed.headers, "Cookie": cookie_str, "User-Agent": UA},
        )
        body = await resp.text()
        if resp.status.as_int() != 200 or not body:
            raise RuntimeError(f"Page {page_num} failed: status={resp.status}")
        data = json.loads(body)
        items = data.get("aweme_list") or []
        if not items:
            break
        for item in items:
            rec = aweme_item_to_record(item)
            if rec:
                posts[rec["id"]] = rec
        has_more = data.get("has_more")
        next_cursor = data.get("max_cursor")
        if page_num % 10 == 0 or not has_more:
            print(f"PAGE {page_num}: total={len(posts)} has_more={has_more}", flush=True)
        if not has_more or not next_cursor:
            break
        cursor = str(next_cursor)
        await asyncio.sleep(0.35)

    missing_article_ids = [
        aid for aid, rec in posts.items()
        if rec.get("media_type") == "article" and not rec.get("article_markdown")
    ]
    if missing_article_ids:
        for hydrated in await fetch_posts_by_ids(missing_article_ids, cookie_str):
            posts[hydrated["id"]] = hydrated

    return sorted(posts.values(), key=lambda x: x["create_time"], reverse=True)


async def fetch_posts_by_ids(aweme_ids: list[str], cookie_str: str) -> list[dict]:
    _, wreq, Platform, DouyinAdapter, SignRequestSpec, SigningSession, StaticFingerprint, NativeSigner, _, _, _ = _require_dtk()
    cookie_dict = parse_cookie_string(cookie_str)
    adapter = DouyinAdapter()
    signer = NativeSigner(Platform.DOUYIN)
    fp = StaticFingerprint(user_agent=UA, browser_platform="Win32", screen_width=1920, screen_height=1080)
    session = SigningSession(cookies=cookie_dict)

    client = wreq.Client(emulation=wreq.Emulation.Chrome131)
    records: list[dict] = []
    for idx, aid in enumerate(aweme_ids, 1):
        raw_spec = adapter.build_request("douyin.content_detail", aweme_id=aid)
        sign_spec = SignRequestSpec(
            url=raw_spec["url"],
            method=raw_spec.get("method", "GET"),
            params=raw_spec.get("params") or {},
            headers=raw_spec.get("headers") or {},
            body=raw_spec.get("body"),
        )
        signed = await signer.sign(sign_spec, fp, session)
        resp = await client.get(
            f"{raw_spec['url']}?{signed.query}",
            headers={**(raw_spec.get("headers") or {}), **signed.headers, "Cookie": cookie_str, "User-Agent": UA},
        )
        body = await resp.text()
        if resp.status.as_int() != 200 or not body:
            raise RuntimeError(f"Detail fetch {aid} failed: status={resp.status}, body={body[:200]!r}")
        data = json.loads(body)
        detail = data.get("aweme_detail")
        if not detail:
            raise RuntimeError(f"Detail fetch {aid} returned empty aweme_detail (status_code={data.get('status_code')})")
        rec = aweme_item_to_record(detail)
        if rec:
            records.append(rec)
        if idx % 10 == 0 or idx == len(aweme_ids):
            print(f"DETAIL {idx}/{len(aweme_ids)}: {aid}", flush=True)
        if idx < len(aweme_ids):
            await asyncio.sleep(0.35)
    return records


def build_urls_markdown(*, prefix: str, kw_label: str, source_line: str, total_all: int, matched: list[dict]) -> str:
    video_cnt = sum(1 for m in matched if m.get("dur_s", 0) > 0)
    article_cnt = sum(1 for m in matched if m.get("media_type") == "article")
    album_cnt = len(matched) - video_cnt - article_cnt
    lines = [
        f"# {prefix}（{kw_label}）全量视频 URL 清单",
        "",
        source_line,
        f"- 全量抓取作品数: {total_all} 条",
        f"- 命中总数: {len(matched)} 条（视频 {video_cnt} 条，图文 {album_cnt} 条，长文 {article_cnt} 条）",
        "",
        "| 序号 | 日期 | 时长 | 点赞/评论/转发 | 标题与标签 | 原始 URL |",
        "|---|---|---|---|---|---|",
    ]
    for idx, m in enumerate(matched, 1):
        clean_desc = " ".join(m["desc"].split()).replace("|", "/")[:65]
        stat_str = f"{m.get('digg_count', 0)}/{m.get('comment_count', 0)}/{m.get('share_count', 0)}"
        lines.append(f"| {idx} | {m['date']} | {m['dur_s']}s | {stat_str} | {clean_desc} | {m['url']} |")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch Douyin author posts or specific video URLs via dtk.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {read_skill_version()}")
    parser.add_argument("--sec-uid", action="append", default=[], help="Author sec_user_id from Douyin profile URL")
    parser.add_argument("--urls", nargs="*", default=[], help="Douyin video URLs, v.douyin.com short links, bare IDs, or share text")
    parser.add_argument("--url-file", default="", help="Path to text file with video URLs or pasted share copy")
    parser.add_argument("--keywords", nargs="*", default=[], help="Filter keywords in title/tags")
    parser.add_argument("--prefix", default="douyin", help="Output filename prefix")
    parser.add_argument("--out-dir", default="~/Downloads/douyin-videos", help="Output directory")
    parser.add_argument("--max-pages", type=int, default=200, help="Max author pages to fetch per sec_uid")
    parser.add_argument("--cookie-file", default="", help="Path to Cookie header file")
    parser.add_argument("--from-tabbit", action="store_true", help="Export fresh Cookie from Tabbit browser")
    args = parser.parse_args()

    raw_url_inputs = list(args.urls)
    if args.url_file:
        raw_url_inputs.append(Path(args.url_file).expanduser().read_text(encoding="utf-8"))

    tokens = extract_target_tokens(raw_url_inputs) if raw_url_inputs else []
    if not args.sec_uid and not tokens:
        parser.error("Provide at least one of --sec-uid, --urls, or --url-file")

    video_ids: list[str] = []
    sec_uids: list[str] = list(dict.fromkeys(args.sec_uid))
    if tokens:
        resolved_videos, resolved_users = asyncio.run(resolve_url_targets(tokens))
        video_ids.extend(resolved_videos)
        for u in resolved_users:
            if u not in sec_uids:
                sec_uids.append(u)

    if args.from_tabbit:
        if sec_uids:
            seed = f"https://www.douyin.com/user/{sec_uids[0]}"
        elif video_ids:
            seed = f"https://www.douyin.com/video/{video_ids[0]}"
        else:
            seed = "https://www.douyin.com/"
        cookie_str = export_cookie_from_tabbit(seed)
    elif args.cookie_file:
        cookie_str = Path(args.cookie_file).expanduser().read_text(encoding="utf-8").strip()
    else:
        raise ValueError("Provide --from-tabbit or --cookie-file")

    merged_posts: dict[str, dict] = {}
    for suid in sec_uids:
        for rec in asyncio.run(fetch_all_posts(suid, cookie_str, max_pages=args.max_pages)):
            merged_posts[rec["id"]] = rec
    if video_ids:
        for rec in asyncio.run(fetch_posts_by_ids(video_ids, cookie_str)):
            merged_posts[rec["id"]] = rec

    all_list = sorted(merged_posts.values(), key=lambda x: x["create_time"], reverse=True)
    matched = (
        [v for v in all_list if any(kw in v["desc"] for kw in args.keywords)]
        if args.keywords
        else all_list
    )

    out_dir = Path(args.out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    if sec_uids:
        (out_dir / f"{args.prefix}_all_posts.json").write_text(
            json.dumps(all_list, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    (out_dir / f"{args.prefix}_urls.json").write_text(
        json.dumps(matched, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    kw_label = " / ".join(args.keywords) if args.keywords else "全部"
    if sec_uids and not video_ids:
        source_line = f"- 主页: https://www.douyin.com/user/{sec_uids[0]}"
    elif len(sec_uids) > 1 or (sec_uids and video_ids):
        source_line = f"- 来源: {len(sec_uids)} 个主页 + {len(video_ids)} 条指定链接"
    else:
        source_line = f"- 来源: 指定链接 ({len(video_ids)} 条)"

    md_content = build_urls_markdown(
        prefix=args.prefix,
        kw_label=kw_label,
        source_line=source_line,
        total_all=len(all_list),
        matched=matched,
    )
    (out_dir / f"{args.prefix}_urls.md").write_text(md_content, encoding="utf-8")

    video_cnt = sum(1 for m in matched if m.get("dur_s", 0) > 0)
    print(f"DONE: total_all={len(all_list)} matched={len(matched)} videos={video_cnt}")


if __name__ == "__main__":
    main()
