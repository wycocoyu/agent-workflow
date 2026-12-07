#!/usr/bin/env python3
"""Deterministic unit tests for verify_unclaimed_issues.py covering all 6 verdicts and edge cases."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import verify_unclaimed_issues as vui  # noqa: E402


class TestVerifyUnclaimedIssues(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 11, 10, 16, 0, 0, tzinfo=timezone.utc)

    def test_scan_comments_full_beyond_300_chars_and_quote_stripping(self) -> None:
        long_prefix = "A" * 350 + "\n"
        comments = [
            {
                "user": {"login": "qwen-code-review-bot", "type": "User"},
                "author_association": "COLLABORATOR",
                "created_at": "2026-11-01T00:00:00Z",
                "body": "I'll take this issue!",  # Bot must be ignored
            },
            {
                "user": {"login": "quoter-user", "type": "User"},
                "author_association": "NONE",
                "created_at": "2026-11-01T00:00:00Z",
                "body": "> I'd like to work on this\nJust quoting someone else.",  # Quote must be ignored
            },
            {
                "user": {"login": "Xander-AJ", "type": "User"},
                "author_association": "NONE",
                "created_at": "2026-11-01T21:18:10Z",
                "body": long_prefix + "Two pieces I'd like to send, and one question first:\nIf yes I'll do 1 + 2 in one PR.",
            },
        ]
        claims = vui.scan_comments_full(comments, issue_author="reporter", now=self.now)
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["user"], "Xander-AJ")
        self.assertEqual(len(claims[0]["matches"]), 2)
        self.assertTrue(claims[0]["matches"][0]["beyond_300_char_truncation"])
        self.assertGreaterEqual(claims[0]["matches"][0]["char_offset"], 350)

    def test_scan_comments_catches_polite_pre_pr_reproduction_claims(self) -> None:
        long_prefix = "B" * 3500 + "\n"
        comments = [
            {
                "user": {"login": "Sumire-no-kai", "type": "User"},
                "author_association": "CONTRIBUTOR",
                "created_at": "2026-11-10T02:27:09Z",
                "body": long_prefix + "@yiliang114, could you help confirm the intended policy before a focused fix is proposed?",
            }
        ]
        claims = vui.scan_comments_full(comments, issue_author="Lancelotbronner", now=self.now)
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["user"], "Sumire-no-kai")
        self.assertTrue(claims[0]["matches"][0]["beyond_300_char_truncation"])

    def test_community_presets_cover_all_seven_communities(self) -> None:
        expected = {
            "agentscope": "agentscope-ai/agentscope",
            "qwencode": "QwenLM/qwen-code",
            "opencode-review": "alibaba/open-code-review",
            "open-code-review": "alibaba/open-code-review",
            "teamai": "Tencent/teamai-cli",
            "weknora": "Tencent/WeKnora",
            "deerflow": "bytedance/deer-flow",
            "ov": "volcengine/OpenViking",
            "agent-memory": "TencentCloud/TencentDB-Agent-Memory",
            "tencent-agent-memory": "TencentCloud/TencentDB-Agent-Memory",
            "pi": "earendil-works/pi",
            "pi-mono": "earendil-works/pi",
            "omp": "can1357/oh-my-pi",
            "oh-my-pi": "can1357/oh-my-pi",
            "paperclip": "paperclipai/paperclip",
            "lobehub": "lobehub/lobehub",
            "mem0": "mem0ai/mem0",
            "cua": "trycua/cua",
        }
        for k, v in expected.items():
            self.assertEqual(vui.COMMUNITY_PRESETS.get(k), v)
        self.assertIn("state/in-progress", vui.RESERVATION_LABELS)
        self.assertIn("autofix/in-progress", vui.RESERVATION_LABELS)
        self.assertIn("线下活动专属", vui.RESERVATION_LABELS)
        self.assertIn("to be merged", vui.RESERVATION_LABELS)

    @patch.object(vui, "gh_api")
    def test_probe_claimant_liveness_ignores_archived_and_other_pr_branches(self, mock_gh: unittest.mock.MagicMock) -> None:
        def fake_gh(endpoint: str, paginate: bool = False):
            if endpoint.startswith("/search/issues"):
                return {
                    "items": [
                        {
                            "number": 10458,
                            "title": "fix(loop): round 14",
                            "body": "Fixes #10458",
                            "state": "closed",
                            "html_url": "https://github.com/QwenLM/qwen-code/pull/10458",
                            "updated_at": "2026-10-15T00:00:00Z",
                        }
                    ]
                }
            if endpoint == "/repos/Xander-AJ/qwen-code":
                return {
                    "fork": True,
                    "pushed_at": "2026-10-20T00:00:00Z",
                    "parent": {"full_name": "QwenLM/qwen-code"},
                }
            if endpoint.startswith("/repos/Xander-AJ/qwen-code/branches"):
                return [
                    {"name": "main"},
                    {"name": "archive/pr10458-loop-round14"},
                    {"name": "fix/issue-9999-loop"},
                ]
            if endpoint.startswith("/repos/Xander-AJ/qwen-code/commits"):
                return []
            return None

        mock_gh.side_effect = fake_gh
        res = vui.probe_claimant_liveness(
            "QwenLM",
            "qwen-code",
            15894,
            "Xander-AJ",
            "2026-11-01T21:18:10Z",
            ["loop", "wakeup", "stop"],
            self.now,
        )
        self.assertEqual(res["liveness_status"], "STALE_GHOST_CLAIM")
        self.assertEqual(res["related_fork_branches"], [])
        self.assertEqual(res["related_prs_in_repo"], [])

    @patch.object(vui, "gh_api")
    def test_probe_claimant_liveness_detects_active_branch(self, mock_gh: unittest.mock.MagicMock) -> None:
        def fake_gh(endpoint: str, paginate: bool = False):
            if endpoint.startswith("/search/issues"):
                return {"items": []}
            if endpoint == "/repos/alice/qwen-code":
                return {
                    "fork": True,
                    "pushed_at": "2026-11-09T00:00:00Z",
                    "parent": {"full_name": "QwenLM/qwen-code"},
                }
            if endpoint.startswith("/repos/alice/qwen-code/branches"):
                return [{"name": "main"}, {"name": "fix-15894-wakeup"}]
            if endpoint.startswith("/repos/alice/qwen-code/commits"):
                return [
                    {
                        "sha": "abcdef1234567",
                        "commit": {
                            "author": {"date": "2026-11-09T12:00:00Z"},
                            "message": "fix: cancel pending wakeup on stop (#15894)",
                        },
                    }
                ]
            return None

        mock_gh.side_effect = fake_gh
        res = vui.probe_claimant_liveness(
            "QwenLM",
            "qwen-code",
            15894,
            "alice",
            "2026-11-08T00:00:00Z",
            ["loop", "wakeup"],
            self.now,
        )
        self.assertEqual(res["liveness_status"], "ACTIVE_WORK_DETECTED")
        self.assertEqual(res["related_fork_branches"], ["fix-15894-wakeup"])
        self.assertEqual(len(res["commits_since_claim"]), 1)

    def test_parse_ov_issue_origin(self) -> None:
        self.assertEqual(
            vui.parse_ov_issue_origin("### Issue Origin\n\nObserved or reproduced in a real environment.\n"),
            "real_reproduced",
        )
        self.assertEqual(
            vui.parse_ov_issue_origin("### Issue Origin\n\nInferred by an AI agent and not observed or reproduced\n"),
            "ai_inferred",
        )
        self.assertEqual(vui.parse_ov_issue_origin("No origin heading here"), "unknown")

    @patch.object(vui, "gh_api")
    def test_ov_verdict_classifies_blacklist_bot_and_official_prs(self, mock_gh: unittest.mock.MagicMock) -> None:
        def make_fake_gh(pr_author: str, pr_assoc: str, pr_body: str):
            def fake_gh(endpoint: str, paginate: bool = False):
                if endpoint == "/repos/volcengine/OpenViking/issues/8974":
                    return {
                        "number": 8974,
                        "title": "[Bug]: Legacy links break migration",
                        "body": "### Issue Origin\n\nObserved or reproduced in a real environment.\n",
                        "state": "open",
                        "locked": False,
                        "assignees": [],
                        "labels": [],
                        "comments": 0,
                        "user": {"login": "liuz0010", "type": "User"},
                        "author_association": "NONE",
                        "html_url": "https://github.com/volcengine/OpenViking/issues/8974",
                        "created_at": "2026-12-06T05:00:00Z",
                        "updated_at": "2026-12-06T05:00:00Z",
                    }
                if endpoint.startswith("/repos/volcengine/OpenViking/issues/8974/timeline"):
                    return [
                        {
                            "event": "cross-referenced",
                            "source": {
                                "issue": {
                                    "number": 8975,
                                    "title": "fix: resolve legacy links",
                                    "state": "open",
                                    "pull_request": {},
                                    "repository": {"full_name": "volcengine/OpenViking"},
                                    "user": {"login": pr_author, "type": "User"},
                                    "author_association": pr_assoc,
                                    "body": pr_body,
                                    "html_url": "https://github.com/volcengine/OpenViking/pull/8975",
                                    "updated_at": "2026-12-06T06:00:00Z",
                                }
                            },
                        }
                    ]
                if endpoint.startswith("/search/issues"):
                    return {"items": []}
                return None

            return fake_gh

        # 1. Automated bot PR (marker or configured bot list) -> AVAILABLE_BOT_PR
        mock_gh.side_effect = make_fake_gh(
            "example-bot-user", "CONTRIBUTOR", "<!-- oss-scout-job:job-123 -->"
        )
        r_bot = vui.audit_issue("volcengine", "OpenViking", 8974, now=self.now)
        self.assertEqual(r_bot["verdict"], "AVAILABLE_BOT_PR")
        self.assertEqual(r_bot["issue_origin"], "real_reproduced")

        # 2. Configured external auto-loop author PR -> REVIEWABLE_AUTO_PR
        with patch.object(vui, "OV_EXTERNAL_AUTO_LOOP_AUTHORS", {"example-auto-user"}):
            mock_gh.side_effect = make_fake_gh("example-auto-user", "CONTRIBUTOR", "automated fix")
            r_auto = vui.audit_issue("volcengine", "OpenViking", 8974, now=self.now)
            self.assertEqual(r_auto["verdict"], "REVIEWABLE_AUTO_PR")

        # 3. Official collaborator PR -> TAKEN_OFFICIAL_PR
        mock_gh.side_effect = make_fake_gh("qin-ctx", "COLLABORATOR", "official fix")
        r_off = vui.audit_issue("volcengine", "OpenViking", 8974, now=self.now)
        self.assertEqual(r_off["verdict"], "TAKEN_OFFICIAL_PR")

        # 4. Other external contributor PR -> TAKEN_OPEN_PR
        mock_gh.side_effect = make_fake_gh("xiaofeng025019", "CONTRIBUTOR", "human fix")
        r_ext = vui.audit_issue("volcengine", "OpenViking", 8974, now=self.now)
        self.assertEqual(r_ext["verdict"], "TAKEN_OPEN_PR")

    def test_run_ov_local_check_redacts_and_detects_disabled_plugins(self) -> None:
        import json as _json
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            cfg_dir = Path(td)
            (cfg_dir / "logs").mkdir()
            (cfg_dir / "ovcli.conf").write_text(
                _json.dumps({
                    "account": "default",
                    "user": "default",
                    "api_key": "SUPER_SECRET_NEVER_PRINT",
                    "plugin": {
                        "antigravity": {"enabled": False},
                        "codex": {"enabled": False},
                    },
                }),
                encoding="utf-8",
            )
            (cfg_dir / "logs" / "server.out.log").write_text(
                "2026-12-05T10:00:00Z WARNING root pid=1 message=\"test warn\"\n"
                "2026-12-05T10:01:00Z WARNING root pid=2 message=\"test warn\"\n",
                encoding="utf-8",
            )
            (cfg_dir / "logs" / "antigravity-hooks.log").write_text(
                '{"ts":"2026-12-02T08:33:31-08:00","hook":"antigravity:pre-invocation","stage":"recall_context_face_error"}\n',
                encoding="utf-8",
            )
            diag = vui.run_ov_local_check(
                config_dir=cfg_dir,
                repo_dir=Path(td) / "nonexistent",
                server_url="http://127.0.0.1:1",
            )
            dumped = _json.dumps(diag)
            self.assertNotIn("SUPER_SECRET_NEVER_PRINT", dumped)
            self.assertTrue(diag["all_plugins_disabled"])
            self.assertEqual(diag["server_log_top_warnings"][0]["count"], 2)
            self.assertEqual(
                diag["hook_log_errors"]["antigravity-hooks.log"]["errors"]["recall_context_face_error"],
                1,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
