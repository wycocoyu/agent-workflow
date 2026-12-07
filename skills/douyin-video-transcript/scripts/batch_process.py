#!/usr/bin/env python3
"""Standalone batch processor for Douyin URL JSON lists (zero agent quota)."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from format_md import format_stats, read_skill_version, render_transcript_md


DRIVE_FOLDER_ID = os.environ.get("DOUYIN_GDRIVE_FOLDER_ID", "")
RETRYABLE_DRIVE_TOKENS = ("ratelimitexceeded", "403", "429", "503", "timeout", "timed out")


def inspect_drive_folder(folder_id: str, *, run_fn=subprocess.run) -> tuple[bool, set[str], str]:
    if shutil.which("gdrive") is None:
        return False, set(), "gdrive binary not found in PATH"
    try:
        proc = run_fn(
            ["gdrive", "readonly", "ls", folder_id, "--max", "0", "--json"],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except Exception as exc:
        return False, set(), str(exc)

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or f"exit={proc.returncode}").strip().splitlines()[0]
        return False, set(), err

    try:
        items = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return False, set(), f"invalid gdrive json output: {exc}"

    names = {item["name"] for item in items if isinstance(item, dict) and item.get("name")}
    return True, names, "ok"


def upload_with_retry(
    path: Path,
    folder_id: str,
    remote_names: set[str],
    *,
    retries: int = 3,
    run_fn=subprocess.run,
    sleep_fn=time.sleep,
) -> tuple[bool, str]:
    if path.name in remote_names:
        return True, "already_in_drive"

    last_err = ""
    for attempt in range(1, retries + 1):
        proc = run_fn(
            ["gdrive", "mutate", "upload", str(path), "--parent", folder_id],
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            remote_names.add(path.name)
            return True, "uploaded"
        last_err = (proc.stderr or proc.stdout or f"exit={proc.returncode}").strip()
        retryable = any(tok in last_err.lower() for tok in RETRYABLE_DRIVE_TOKENS)
        if not retryable or attempt >= retries:
            break
        sleep_fn(5 * (2 ** (attempt - 1)))
    return False, last_err[:300]


def should_delete_local_mp4(*, drive_attempted: bool, uploaded: bool, delete_mp4_flag: bool) -> bool:
    """Never silently discard a local MP4 when Drive upload was attempted and failed."""
    if drive_attempted:
        return uploaded
    return delete_mp4_flag


def is_archived(video_id: str, out_dir: Path, archive_dirs: list[Path]) -> Path | None:
    target_name = f"{video_id}.md"
    local_md = out_dir / target_name
    if local_md.exists():
        return local_md
    for arch in archive_dirs:
        if not arch.exists():
            continue
        direct = arch / target_name
        if direct.exists():
            return direct
        for hit in arch.rglob(target_name):
            if ".git" not in hit.parts and "__pycache__" not in hit.parts:
                return hit
    return None


def write_native_article_md(item: dict, out_dir: Path) -> Path:
    vid = str(item["id"])
    raw_title = item.get("article_title") or item.get("desc") or f"抖音长文 {vid}"
    md_text = render_transcript_md(
        video_id=vid,
        raw_title=raw_title,
        author=str(item.get("author") or ""),
        date_str=str(item.get("date") or ""),
        dur_s="长文",
        stats_str=format_stats(item),
        model_line="- 提取方式: douyin-article-163 (native markdown)",
        body=str(item.get("article_markdown") or ""),
        apply_format=False,
    )
    md_path = out_dir / f"{vid}.md"
    md_path.write_text(md_text, encoding="utf-8")
    return md_path


def sync_drive_directory(
    out_dir: Path,
    folder_id: str,
    remote_names: set[str],
    *,
    dry_run: bool = False,
    run_fn=subprocess.run,
    sleep_fn=time.sleep,
) -> int:
    candidates = sorted(
        p
        for p in out_dir.iterdir()
        if p.is_file()
        and (
            p.suffix == ".md"
            or p.name.endswith("_urls.json")
            or p.name.endswith("_all_posts.json")
            or p.suffix == ".mp4"
        )
    )
    missing = [p for p in candidates if p.name not in remote_names]
    print(f"Drive remote={len(remote_names)}, local={len(candidates)}, missing={len(missing)}", flush=True)
    if dry_run:
        for idx, p in enumerate(missing, 1):
            print(f"  {idx}. {p.name}")
        return 0

    failed = 0
    for idx, p in enumerate(missing, 1):
        ok, status = upload_with_retry(p, folder_id, remote_names, run_fn=run_fn, sleep_fn=sleep_fn)
        if not ok:
            failed += 1
            print(f"[{idx}/{len(missing)}] FAIL {p.name}: {status}", file=sys.stderr, flush=True)
        elif idx % 20 == 0 or idx == len(missing) or len(missing) <= 20:
            print(f"[{idx}/{len(missing)}] OK {p.name} ({status})", flush=True)

    for p in candidates:
        if p.suffix == ".mp4":
            md_name = f"{p.stem}.md"
            if p.name in remote_names and md_name in remote_names:
                p.unlink(missing_ok=True)
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Batch download, transcribe, and sync Douyin videos from JSON.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {read_skill_version()}")
    parser.add_argument("--input", default="~/Downloads/douyin-videos/taobaibai_urls.json", help="Input JSON path")
    parser.add_argument("--out-dir", default="~/Downloads/douyin-videos", help="Output/staging directory")
    parser.add_argument(
        "--archive-dir",
        action="append",
        default=[],
        help="Optional archived transcript directory to check for duplicates (repeatable)",
    )
    parser.add_argument(
        "--env-file",
        default="",
        help="MiMo env file (defaults to ~/.config/mimo/token_plan.env, fallback ~/.config/mimo/env)",
    )
    parser.add_argument("--mode", choices=["audio", "video"], default="audio", help="Transcription mode")
    parser.add_argument("--since", default="", help="Only process items on or after YYYY-MM-DD")
    parser.add_argument("--limit", type=int, default=0, help="Max items to process (0 = unlimited)")
    parser.add_argument("--split-threshold", type=int, default=240, help="Auto-split audio longer than N seconds")
    parser.add_argument("--segment-time", type=int, default=130, help="Segment duration in seconds")
    parser.add_argument("--drive-folder", default=DRIVE_FOLDER_ID, help="Google Drive folder ID")
    parser.add_argument("--no-drive", action="store_true", help="Disable Google Drive preflight and upload")
    parser.add_argument("--delete-mp4", action="store_true", help="Delete local MP4 after transcription when not using Drive")
    parser.add_argument("--sync-drive", action="store_true", help="Sync missing files from --out-dir to Google Drive and exit")
    parser.add_argument("--dry-run", action="store_true", help="Print planned items without executing")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.sync_drive:
        drive_ready, remote_names, reason = inspect_drive_folder(args.drive_folder)
        if not drive_ready:
            print(f"ERROR: gdrive unavailable ({reason})", file=sys.stderr, flush=True)
            return 1
        return sync_drive_directory(out_dir, args.drive_folder, remote_names, dry_run=args.dry_run)

    in_path = Path(args.input).expanduser()
    archive_dirs = [Path(p).expanduser() for p in args.archive_dir]
    process_script = Path(__file__).resolve().parent / "process_video.py"

    items = json.loads(in_path.read_text(encoding="utf-8"))
    todo = []
    skipped_archived = 0
    for item in items:
        has_article = bool(str(item.get("article_markdown") or "").strip())
        if item.get("dur_s", 0) == 0 and not has_article:
            continue
        if args.since and item.get("date", "") < args.since:
            continue
        if is_archived(str(item["id"]), out_dir, archive_dirs) is not None:
            skipped_archived += 1
            continue
        todo.append(item)
        if args.limit and len(todo) >= args.limit:
            break

    if args.dry_run:
        print(f"Queue: {len(todo)} items (skipped_existing_or_archived={skipped_archived})", flush=True)
        for idx, it in enumerate(todo, 1):
            print(f"  {idx}. {it.get('date')} {it['id']} ({it.get('dur_s')}s) {it.get('desc','')[:50]}")
        return 0

    drive_ready = False
    remote_names: set[str] = set()
    if not args.no_drive:
        drive_ready, remote_names, reason = inspect_drive_folder(args.drive_folder)
        if not drive_ready:
            print(
                f"[WARN] Drive unavailable ({reason}): skipping Drive upload, keeping local .mp4 unless --delete-mp4",
                flush=True,
            )

    print(
        f"Queue: {len(todo)} items (skipped={skipped_archived}, drive_ready={drive_ready}, remote_cached={len(remote_names)})",
        flush=True,
    )

    ok_count = 0
    for idx, it in enumerate(todo, 1):
        vid = str(it["id"])
        if str(it.get("article_markdown") or "").strip():
            print(f"[{idx}/{len(todo)}] Exporting native article {vid} ({it.get('date')})...", flush=True)
            md_path = write_native_article_md(it, out_dir)
            uploaded = False
            if drive_ready:
                uploaded, st_md = upload_with_retry(md_path, args.drive_folder, remote_names)
                if not uploaded:
                    print(f"  WARN Drive upload failed for {vid}: md={st_md}", flush=True)
            ok_count += 1
            print(f"  OK {vid}: mode=article-163, tokens=0, drive_uploaded={uploaded}", flush=True)
            continue

        local_mp4 = out_dir / f"{vid}.mp4"
        cmd = [
            sys.executable,
            str(process_script),
            "--video-id",
            vid,
            "--title",
            it.get("desc", ""),
            "--author",
            it.get("author", ""),
            "--date",
            it.get("date", ""),
            "--dur-s",
            str(it.get("dur_s", 0)),
            "--stats",
            format_stats(it),
            "--out-dir",
            str(out_dir),
            "--mode",
            args.mode,
            "--split-threshold",
            str(args.split_threshold),
            "--segment-time",
            str(args.segment_time),
        ]
        if args.env_file:
            cmd.extend(["--env-file", args.env_file])
        if local_mp4.exists() and local_mp4.stat().st_size > 10240:
            cmd.extend(["--local-mp4", str(local_mp4)])
        else:
            cmd.extend(["--mp4-url", it["mp4_url"]])

        print(f"[{idx}/{len(todo)}] Processing {vid} ({it.get('date')})...", flush=True)
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(f"  ERROR {vid}: {res.stderr.strip()[:300]}", flush=True)
            continue

        info = json.loads(res.stdout.strip().splitlines()[-1])
        mp4_path = Path(info["mp4_path"])
        md_path = Path(info["md_path"])
        tokens = info.get("usage", {}).get("total_tokens", "n/a")

        uploaded = False
        drive_attempted = drive_ready
        if drive_ready:
            ok1, st1 = upload_with_retry(mp4_path, args.drive_folder, remote_names)
            ok2, st2 = upload_with_retry(md_path, args.drive_folder, remote_names)
            uploaded = ok1 and ok2
            if not uploaded:
                print(f"  WARN Drive upload failed for {vid}: mp4={st1}, md={st2}", flush=True)

        if should_delete_local_mp4(drive_attempted=drive_attempted, uploaded=uploaded, delete_mp4_flag=args.delete_mp4):
            mp4_path.unlink(missing_ok=True)

        ok_count += 1
        print(
            f"  OK {vid}: mode={info.get('mode')}, tokens={tokens}, drive_uploaded={uploaded}, mp4_kept={mp4_path.exists()}",
            flush=True,
        )

    print(f"DONE: {ok_count}/{len(todo)} succeeded", flush=True)
    return 0 if ok_count == len(todo) else 1


if __name__ == "__main__":
    raise SystemExit(main())
