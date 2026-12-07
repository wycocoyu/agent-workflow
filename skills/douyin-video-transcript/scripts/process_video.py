#!/usr/bin/env python3
"""Download a Douyin MP4 (if URL given) and transcribe it via Xiaomi MiMo API."""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from format_md import read_skill_version, render_transcript_md


DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
DEFAULT_ENV_FILE = "~/.config/mimo/token_plan.env"
FALLBACK_ENV_FILE = "~/.config/mimo/env"
DEFAULT_API_BASE_URL = "https://api.xiaomimimo.com/v1"
DEFAULT_TOKEN_PLAN_BASE_URL = "https://token-plan-cn.xiaomimimo.com/v1"
RETRYABLE_HTTP_CODES = {429, 500, 502, 503, 504}


def resolve_env_file(env_path: str | Path | None = None) -> Path:
    if env_path:
        return Path(env_path).expanduser()
    primary = Path(DEFAULT_ENV_FILE).expanduser()
    if primary.exists():
        return primary
    fallback = Path(FALLBACK_ENV_FILE).expanduser()
    if fallback.exists():
        return fallback
    return primary


def is_token_plan(api_key: str, base_url: str) -> bool:
    return api_key.startswith(("tp-", "ttp-")) or "token-plan" in base_url.lower()


def build_mimo_headers(api_key: str, base_url: str) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if is_token_plan(api_key, base_url):
        headers["api-key"] = api_key
        headers["User-Agent"] = "MiMoTokenPlanClient/1.0"
    else:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def load_mimo_config(env_path: str | Path | None = None) -> tuple[str, str]:
    p = resolve_env_file(env_path)
    if not p.exists():
        raise FileNotFoundError(f"MiMo env file not found: {p}")
    api_key = ""
    explicit_base_url = ""
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.replace("export ", "").strip()
        v = v.strip().strip('"').strip("'")
        if "KEY" in k.upper() and v:
            api_key = v
        elif "BASE_URL" in k.upper() and v:
            explicit_base_url = v.rstrip("/")
    if not api_key:
        raise ValueError(f"No API key found in {p}")
    if explicit_base_url:
        base_url = explicit_base_url
    elif api_key.startswith(("tp-", "ttp-")):
        base_url = DEFAULT_TOKEN_PLAN_BASE_URL
    else:
        base_url = DEFAULT_API_BASE_URL
    return api_key, base_url


def download_mp4(mp4_url: str, dest: Path) -> None:
    cmd = [
        "curl",
        "-fsSL",
        "-A",
        DEFAULT_UA,
        "-e",
        "https://www.douyin.com/",
        mp4_url,
        "-o",
        str(dest),
    ]
    subprocess.run(cmd, check=True)


def get_media_duration_sec(media_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return 0.0
    try:
        return max(0.0, float(proc.stdout.strip()))
    except ValueError:
        return 0.0


def extract_audio_mp3(mp4_path: Path, mp3_path: Path) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(mp4_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-b:a",
        "64k",
        str(mp3_path),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def split_audio_chunks(mp3_path: Path, chunk_dir: Path, *, segment_time: int = 130) -> list[Path]:
    pattern = chunk_dir / "chunk_%03d.mp3"
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(mp3_path),
        "-f",
        "segment",
        "-segment_time",
        str(segment_time),
        "-c",
        "copy",
        str(pattern),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    chunks = sorted(p for p in chunk_dir.glob("chunk_*.mp3") if p.stat().st_size > 0)
    return chunks if len(chunks) >= 2 else [mp3_path]


def merge_usage(usages: list[dict]) -> dict:
    merged: dict[str, int] = {}
    for u in usages:
        if not isinstance(u, dict):
            continue
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            val = u.get(k)
            if isinstance(val, int):
                merged[k] = merged.get(k, 0) + val
    return merged


def request_mimo(
    api_key: str,
    base_url: str,
    content: list[dict],
    *,
    timeout: int = 180,
    retries: int = 3,
    sleep_fn=time.sleep,
) -> tuple[str, dict]:
    payload = {
        "model": "mimo-v2.6-flash",
        "messages": [{"role": "user", "content": content}],
        "temperature": 0.1,
        "thinking": {"type": "disabled"},
    }
    body_bytes = json.dumps(payload).encode("utf-8")
    url = f"{base_url.rstrip('/')}/chat/completions"

    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(
            url,
            data=body_bytes,
            headers=build_mimo_headers(api_key, base_url),
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = data["choices"][0]["message"]["content"].strip()
            return text, data.get("usage", {})
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:400]
            exc.close()
            err = RuntimeError(f"MiMo API HTTP {exc.code}: {detail}")
            if exc.code not in RETRYABLE_HTTP_CODES or attempt >= retries:
                raise err from exc
            last_err = err
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_err = exc
            if attempt >= retries:
                raise RuntimeError(f"MiMo API request failed after {retries} attempts: {exc}") from exc
        sleep_fn(2 * attempt)

    raise RuntimeError(f"MiMo API request failed: {last_err}")


def transcribe_audio_chunks(
    api_key: str,
    base_url: str,
    chunks: list[Path],
    *,
    timeout: int = 180,
    retries: int = 3,
    request_fn=request_mimo,
) -> tuple[str, dict, str]:
    if len(chunks) == 1:
        b64 = base64.b64encode(chunks[0].read_bytes()).decode("utf-8")
        content = [
            {
                "type": "text",
                "text": "请精确逐字听写这段中文音频，保留原本的口语表达，修正明显同音错别字，按自然段落分段，不要遗漏任何句子。",
            },
            {"type": "input_audio", "input_audio": {"data": b64, "format": "mp3"}},
        ]
        text, usage = request_fn(api_key, base_url, content, timeout=timeout, retries=retries)
        return text, usage, "audio"

    parts: list[str] = []
    usages: list[dict] = []
    total = len(chunks)
    for idx, chunk in enumerate(chunks, 1):
        b64 = base64.b64encode(chunk.read_bytes()).decode("utf-8")
        content = [
            {
                "type": "text",
                "text": (
                    f"这是长音频的第 {idx}/{total} 段，请精确逐字听写这段中文音频，"
                    "保留原本口语表达并修正明显同音错别字，直接输出正文，不要输出分段编号或多余说明。"
                ),
            },
            {"type": "input_audio", "input_audio": {"data": b64, "format": "mp3"}},
        ]
        part_text, usage = request_fn(api_key, base_url, content, timeout=timeout, retries=retries)
        if part_text:
            parts.append(part_text)
        usages.append(usage)
    return "\n\n".join(parts), merge_usage(usages), "audio-split"


def call_mimo(
    api_key: str,
    base_url: str,
    mp4_path: Path,
    mode: str,
    *,
    split_threshold: int = 240,
    segment_time: int = 130,
    timeout: int = 180,
    retries: int = 3,
) -> tuple[str, dict, str, float]:
    if mode == "video":
        dur = get_media_duration_sec(mp4_path)
        b64 = base64.b64encode(mp4_path.read_bytes()).decode("utf-8")
        content = [
            {
                "type": "text",
                "text": "请完整、逐字提取这个视频里的所有口播语音和画面字幕文字，按自然段落整理成清晰的中文文本，不要遗漏任何内容，也不要自己编造。",
            },
            {"type": "video_url", "video_url": {"url": f"data:video/mp4;base64,{b64}"}},
        ]
        text, usage = request_mimo(api_key, base_url, content, timeout=timeout, retries=retries)
        return text, usage, "video", dur

    with tempfile.TemporaryDirectory(prefix="mimo_audio_") as tmp:
        tmp_dir = Path(tmp)
        full_mp3 = tmp_dir / "full.mp3"
        extract_audio_mp3(mp4_path, full_mp3)
        dur = get_media_duration_sec(full_mp3)
        chunks = (
            split_audio_chunks(full_mp3, tmp_dir, segment_time=segment_time)
            if dur > split_threshold > 0
            else [full_mp3]
        )
        text, usage, mode_label = transcribe_audio_chunks(
            api_key, base_url, chunks, timeout=timeout, retries=retries
        )
        return text, usage, mode_label, dur


def main() -> None:
    parser = argparse.ArgumentParser(description="Download Douyin MP4 and transcribe via MiMo.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {read_skill_version()}")
    parser.add_argument("--video-id", required=True, help="Douyin aweme/video ID")
    parser.add_argument("--mp4-url", help="Direct MP4 URL intercepted from browser")
    parser.add_argument("--local-mp4", help="Existing local MP4 path (skip download)")
    parser.add_argument("--title", default="", help="Video title/description")
    parser.add_argument("--author", default="", help="Author nickname")
    parser.add_argument("--date", default="", help="Publish date YYYY-MM-DD")
    parser.add_argument("--dur-s", type=float, default=0.0, help="Known video duration in seconds")
    parser.add_argument("--stats", default="", help="Preformatted engagement stats string")
    parser.add_argument("--out-dir", default="~/Downloads/douyin-videos", help="Output directory")
    parser.add_argument("--mode", choices=["audio", "video"], default="audio", help="Transcription mode")
    parser.add_argument("--split-threshold", type=int, default=240, help="Auto-split audio longer than N seconds")
    parser.add_argument("--segment-time", type=int, default=130, help="Segment duration in seconds when auto-splitting")
    parser.add_argument("--timeout", type=int, default=180, help="MiMo API HTTP timeout per request in seconds")
    parser.add_argument("--no-format", action="store_true", help="Keep raw paragraph line breaks without format_body")
    parser.add_argument(
        "--env-file",
        default="",
        help="Path to MiMo env file (defaults to ~/.config/mimo/token_plan.env, fallback ~/.config/mimo/env)",
    )
    parser.add_argument("--base-url", default="", help="Override MiMo API Base URL")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    mp4_path = Path(args.local_mp4).expanduser() if args.local_mp4 else out_dir / f"{args.video_id}.mp4"
    if not args.local_mp4:
        if not args.mp4_url:
            raise ValueError("Must provide --mp4-url when --local-mp4 is not set")
        download_mp4(args.mp4_url, mp4_path)

    api_key, base_url = load_mimo_config(args.env_file or None)
    if args.base_url:
        base_url = args.base_url.rstrip("/")
    transcript, usage, mode_label, measured_dur = call_mimo(
        api_key,
        base_url,
        mp4_path,
        args.mode,
        split_threshold=args.split_threshold,
        segment_time=args.segment_time,
        timeout=args.timeout,
    )
    final_dur = args.dur_s if args.dur_s > 0 else measured_dur

    md_path = out_dir / f"{args.video_id}.md"
    raw_title = args.title.strip() or f"抖音视频 {args.video_id}"
    model_line = f"- 提取模型: mimo-v2.6-flash (mode={mode_label}, total_tokens={usage.get('total_tokens', 'n/a')})"
    md_text = render_transcript_md(
        video_id=args.video_id,
        raw_title=raw_title,
        author=args.author,
        date_str=args.date,
        dur_s=final_dur,
        stats_str=args.stats,
        model_line=model_line,
        body=transcript,
        apply_format=not args.no_format,
    )
    md_path.write_text(md_text, encoding="utf-8")

    print(
        json.dumps(
            {
                "ok": True,
                "video_id": args.video_id,
                "mp4_path": str(mp4_path),
                "md_path": str(md_path),
                "mode": mode_label,
                "duration_sec": round(final_dur),
                "usage": usage,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
