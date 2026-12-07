#!/usr/bin/env python3
"""Deterministic unit tests for douyin-video-transcript scripts."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import batch_process
import fetch_author_urls
import format_md
import process_video


class FormatMdTests(unittest.TestCase):
    def test_clean_title_and_body_formatting(self):
        title, tags = format_md.clean_title_and_tags("风象星座到底怎么了 #天秤座 #情感 @抖音小助手")
        self.assertEqual(title, "风象星座到底怎么了")
        self.assertEqual(tags, ["天秤座", "情感"])

        raw_body = (
            "0.00-12.50 | SPEAKER_00: 第一句话要足够长以便真实模拟陶白白或同类口播在正常语速下连续说出七八十个字时的段落合并触发条件，"
            "确保前三句总长度能够稳定跨过一百二十个字符的分段门槛并且把跨行切分产生的多余中文空格一并清理干净。\n"
            "12.50-24.00 | SPEAKER_01: 第二句话紧接其后补充完整背景与关系情境说明。\n"
            "24.00-35.00 | SPEAKER_00: 他说“别急着解释。”\n"
            "35.00-48.00 | SPEAKER_00: 第四句应该另起新段。"
        )
        formatted = format_md.format_body(raw_body)
        parts = formatted.split("\n\n")
        self.assertEqual(len(parts), 2)
        self.assertIn("他说“别急着解释。”", parts[0])
        self.assertNotIn("SPEAKER_00", formatted)
        self.assertEqual(parts[1], "第四句应该另起新段。")

    def test_format_directory_respects_custom_dir_and_skips_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "INDEX.md").write_text("# INDEX\n", encoding="utf-8")
            (d / "demo_urls.json").write_text(
                json.dumps(
                    [
                        {
                            "id": "1234567890123456789",
                            "author": "博主甲",
                            "date": "2026-11-24",
                            "dur_s": 95,
                            "desc": "测试标题 #天秤座 @抖音小助手",
                            "digg_count": 100,
                            "comment_count": 12,
                            "share_count": 8,
                            "collect_count": 30,
                        }
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (d / "1234567890123456789.md").write_text(
                "# 旧标题\n\n- 提取模型: mimo-v2.6-flash\n\n---\n\n0.00-5.00 | SPEAKER_00: 原话内容。\n",
                encoding="utf-8",
            )
            formatted = format_md.format_directory(d)
            self.assertEqual(formatted, 1)
            self.assertEqual((d / "INDEX.md").read_text(encoding="utf-8"), "# INDEX\n")
            out = (d / "1234567890123456789.md").read_text(encoding="utf-8")
            self.assertIn("# 测试标题", out)
            self.assertIn("- 作者: 博主甲", out)
            self.assertIn("- 时长: 95s", out)
            self.assertIn("- 互动: 点赞 100 · 评论 12 · 转发 8 · 收藏 30", out)
            self.assertIn("- 标签: #天秤座", out)


class ProcessVideoTests(unittest.TestCase):
    def test_transcribe_audio_chunks_single_and_split(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            c1 = d / "chunk_000.mp3"
            c2 = d / "chunk_001.mp3"
            c1.write_bytes(b"mp3-a")
            c2.write_bytes(b"mp3-b")

            def fake_request(_k, _u, content, **_kw):
                text_prompt = content[0]["text"]
                if "1/2" in text_prompt:
                    return "第一段正文。", {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}
                if "2/2" in text_prompt:
                    return "第二段正文。", {"prompt_tokens": 80, "completion_tokens": 15, "total_tokens": 95}
                return "单段正文。", {"total_tokens": 50}

            t1, u1, m1 = process_video.transcribe_audio_chunks("k", "u", [c1], request_fn=fake_request)
            self.assertEqual((t1, u1["total_tokens"], m1), ("单段正文。", 50, "audio"))

            t2, u2, m2 = process_video.transcribe_audio_chunks("k", "u", [c1, c2], request_fn=fake_request)
            self.assertEqual(m2, "audio-split")
            self.assertEqual(t2, "第一段正文。\n\n第二段正文。")
            self.assertEqual(u2, {"prompt_tokens": 180, "completion_tokens": 35, "total_tokens": 215})

    def test_request_mimo_retries_transient_http_and_fails_fast_on_400(self):
        orig_urlopen = process_video.urllib.request.urlopen
        try:
            attempts = {"n": 0}

            class FakeResp:
                def __init__(self, payload: dict):
                    self._bytes = json.dumps(payload).encode("utf-8")

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

                def read(self):
                    return self._bytes

            def flaky_urlopen(_req, timeout=180):
                attempts["n"] += 1
                if attempts["n"] == 1:
                    raise urllib.error.HTTPError("https://api.test", 429, "rate limit", {}, BytesIO(b"busy"))
                return FakeResp({"choices": [{"message": {"content": "ok"}}], "usage": {"total_tokens": 10}})

            process_video.urllib.request.urlopen = flaky_urlopen
            text, usage = process_video.request_mimo("k", "https://api.test", [{"type": "text", "text": "x"}], sleep_fn=lambda _s: None)
            self.assertEqual((text, usage["total_tokens"], attempts["n"]), ("ok", 10, 2))

            def bad_request_urlopen(_req, timeout=180):
                raise urllib.error.HTTPError("https://api.test", 400, "bad req", {}, BytesIO(b"bad json"))

            process_video.urllib.request.urlopen = bad_request_urlopen
            with self.assertRaises(RuntimeError) as ctx:
                process_video.request_mimo("k", "https://api.test", [], retries=3, sleep_fn=lambda _s: None)
            self.assertIn("HTTP 400", str(ctx.exception))
        finally:
            process_video.urllib.request.urlopen = orig_urlopen

    def test_token_plan_config_and_headers(self):
        orig_urlopen = process_video.urllib.request.urlopen
        orig_default = process_video.DEFAULT_ENV_FILE
        orig_fallback = process_video.FALLBACK_ENV_FILE
        try:
            with tempfile.TemporaryDirectory() as tmp:
                d = Path(tmp)
                tp_env = d / "token_plan.env"
                api_env = d / "env"
                tp_env.write_text('export MIMO_API_KEY="tp-test123"\n', encoding="utf-8")
                api_env.write_text('MIMO_API_KEY="sk-test456"\n', encoding="utf-8")

                process_video.DEFAULT_ENV_FILE = str(tp_env)
                process_video.FALLBACK_ENV_FILE = str(api_env)

                key1, url1 = process_video.load_mimo_config(None)
                self.assertEqual((key1, url1), ("tp-test123", "https://token-plan-cn.xiaomimimo.com/v1"))

                tp_env.unlink()
                key2, url2 = process_video.load_mimo_config(None)
                self.assertEqual((key2, url2), ("sk-test456", "https://api.xiaomimimo.com/v1"))

                seen_headers: list[dict[str, str]] = []

                class FakeResp:
                    def __init__(self, payload: dict):
                        self._bytes = json.dumps(payload).encode("utf-8")

                    def __enter__(self):
                        return self

                    def __exit__(self, *args):
                        return False

                    def read(self):
                        return self._bytes

                def capture_urlopen(req, timeout=180):
                    seen_headers.append({k.lower(): v for k, v in req.header_items()})
                    return FakeResp({"choices": [{"message": {"content": "ok"}}], "usage": {"total_tokens": 5}})

                process_video.urllib.request.urlopen = capture_urlopen
                process_video.request_mimo(
                    "tp-test123",
                    "https://token-plan-cn.xiaomimimo.com/v1",
                    [{"type": "text", "text": "ping"}],
                )
                self.assertEqual(seen_headers[-1].get("api-key"), "tp-test123")
                self.assertNotIn("authorization", seen_headers[-1])

                process_video.request_mimo(
                    "sk-test456",
                    "https://api.xiaomimimo.com/v1",
                    [{"type": "text", "text": "ping"}],
                )
                self.assertEqual(seen_headers[-1].get("authorization"), "Bearer sk-test456")
                self.assertNotIn("api-key", seen_headers[-1])
        finally:
            process_video.urllib.request.urlopen = orig_urlopen
            process_video.DEFAULT_ENV_FILE = orig_default
            process_video.FALLBACK_ENV_FILE = orig_fallback


class FetchAndBatchTests(unittest.TestCase):
    def test_aweme_item_to_record_marks_image_album_zero_dur(self):
        album_item = {
            "aweme_id": "7589229616030082659",
            "create_time": 1763900000,
            "images": [{"url_list": ["https://img.test/1.jpg"]}],
            "video": {"duration": 18000, "play_addr": {"url_list": ["https://audio.test/bgm.mp3"]}},
            "author": {"nickname": "测试博主"},
            "desc": "图文笔记",
            "statistics": {"digg_count": 5, "comment_count": 1, "share_count": 2, "collect_count": 3},
        }
        rec = fetch_author_urls.aweme_item_to_record(album_item)
        self.assertEqual(rec["dur_s"], 0)
        self.assertEqual(rec["mp4_url"], "")
        self.assertEqual(rec["digg_count"], 5)
        self.assertEqual(rec["media_type"], "album")
        self.assertEqual(rec["image_urls"], ["https://img.test/1.jpg"])

    def test_aweme_item_to_record_extracts_article_163_and_tabbit_discards_tab(self):
        article_item = {
            "aweme_id": "7689000000000000001",
            "aweme_type": 163,
            "create_time": 1763900000,
            "author": {"nickname": "长文作者"},
            "desc": "长文简介 #专栏",
            "article_info": {
                "article_title": "深度专栏标题",
                "article_content": json.dumps(
                    {"long_article_abstract": "摘要", "markdown": "第一段正文。\n\n第二段正文。"},
                    ensure_ascii=False,
                ),
            },
            "statistics": {"digg_count": 200, "comment_count": 10, "share_count": 5, "collect_count": 30},
        }
        rec = fetch_author_urls.aweme_item_to_record(article_item)
        self.assertEqual(rec["media_type"], "article")
        self.assertEqual(rec["aweme_type"], 163)
        self.assertEqual(rec["dur_s"], 0)
        self.assertEqual(rec["article_title"], "深度专栏标题")
        self.assertIn("第二段正文。", rec["article_markdown"])

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            md_path = batch_process.write_native_article_md(rec, out)
            rendered = md_path.read_text(encoding="utf-8")
            self.assertIn("# 深度专栏标题", rendered)
            self.assertIn("douyin-article-163", rendered)
            self.assertIn("第一段正文。\n\n第二段正文。", rendered)

        seen_cmds: list[list[str]] = []
        orig_run = fetch_author_urls.subprocess.run
        try:
            def fake_run(cmd, **kw):
                seen_cmds.append(list(cmd))
                if "nodejs" in cmd:
                    m_file = kw.get("input", "")
                    # Write dummy cookie to tempfile extracted from JS
                    import re as _re
                    m = _re.search(r'writeFileSync\("([^"]+)"', m_file)
                    if m:
                        Path(m.group(1)).write_text("sid=abc", encoding="utf-8")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            fetch_author_urls.subprocess.run = fake_run
            cookie = fetch_author_urls.export_cookie_from_tabbit("https://www.douyin.com/")
            self.assertEqual(cookie, "sid=abc")
            finish_cmds = [c for c in seen_cmds if "finish" in c]
            self.assertEqual(len(finish_cmds), 1)
            self.assertIn("--discard", finish_cmds[0])
        finally:
            fetch_author_urls.subprocess.run = orig_run

    def test_extract_target_tokens_handles_share_copy_and_bare_ids(self):
        inputs = [
            "4.89 复制此链接，打开Dou音搜索，直接观看视频！ https://v.douyin.com/iRNBho6U/ 05/12",
            "7423721278772710666",
            "https://www.douyin.com/video/6928586051221015815",
        ]
        tokens = fetch_author_urls.extract_target_tokens(inputs)
        self.assertEqual(
            tokens,
            [
                "https://v.douyin.com/iRNBho6U/",
                "https://www.douyin.com/video/7423721278772710666",
                "https://www.douyin.com/video/6928586051221015815",
            ],
        )

    def test_should_delete_local_mp4_prevents_silent_data_loss(self):
        self.assertFalse(batch_process.should_delete_local_mp4(drive_attempted=True, uploaded=False, delete_mp4_flag=True))
        self.assertTrue(batch_process.should_delete_local_mp4(drive_attempted=True, uploaded=True, delete_mp4_flag=False))
        self.assertFalse(batch_process.should_delete_local_mp4(drive_attempted=False, uploaded=False, delete_mp4_flag=False))
        self.assertTrue(batch_process.should_delete_local_mp4(drive_attempted=False, uploaded=False, delete_mp4_flag=True))

    def test_is_archived_checks_staging_and_archive_dirs(self):
        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            staging, archive = Path(tmp1), Path(tmp2)
            self.assertIsNone(batch_process.is_archived("111", staging, [archive]))
            (archive / "111.md").write_text("archived", encoding="utf-8")
            self.assertEqual(batch_process.is_archived("111", staging, [archive]), archive / "111.md")
            nested = archive / "sub" / "reject" / "222.md"
            nested.parent.mkdir(parents=True, exist_ok=True)
            nested.write_text("rejected", encoding="utf-8")
            self.assertEqual(batch_process.is_archived("222", staging, [archive]), nested)

    def test_drive_dedupe_and_rate_limit_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "6928586051221015815.md"
            p.write_text("ok", encoding="utf-8")

            remote = {"existing.md"}
            ok_skip, st_skip = batch_process.upload_with_retry(Path(tmp) / "existing.md", "F1", remote)
            self.assertEqual((ok_skip, st_skip), (True, "already_in_drive"))

            calls = {"n": 0}

            def fake_run(cmd, **_kw):
                calls["n"] += 1
                if calls["n"] == 1:
                    return SimpleNamespace(returncode=1, stdout="", stderr="googleapi: Error 403: rateLimitExceeded")
                return SimpleNamespace(returncode=0, stdout="id=abc", stderr="")

            ok, st = batch_process.upload_with_retry(p, "F1", remote, run_fn=fake_run, sleep_fn=lambda _s: None)
            self.assertEqual((ok, st, calls["n"]), (True, "uploaded", 2))
            self.assertIn(p.name, remote)

    def test_skill_version_consistency(self):
        version = format_md.read_skill_version()
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        for script_name in ("fetch_author_urls.py", "process_video.py", "batch_process.py", "format_md.py"):
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / script_name), "--version"],
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertIn(version, proc.stdout.strip())


if __name__ == "__main__":
    unittest.main()
