#!/usr/bin/env python3
"""Deterministic unit tests for retro-audit.py (Prompts #7-#10)."""
import datetime as dt
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().with_name("retro-audit.py")
SPEC = importlib.util.spec_from_file_location("retro_audit", SCRIPT_PATH)
retro = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(retro)


class RetroAuditTest(unittest.TestCase):
    def test_analyze_pr_payload_ranks_slowest_and_flags_infra(self):
        now = dt.datetime(2026, 11, 16, 12, 0, tzinfo=dt.timezone.utc)
        prs = [
            {
                "number": 10,
                "title": "fast typo fix",
                "createdAt": "2026-11-15T10:00:00Z",
                "mergedAt": "2026-11-15T10:30:00Z",
                "comments": [],
                "commits": [{"oid": "a"}],
                "files": [{"path": "README.md"}],
                "additions": 2,
                "deletions": 2,
            },
            {
                "number": 11,
                "title": "slow runner dockerfile refactor",
                "createdAt": "2026-11-10T00:00:00Z",
                "mergedAt": "2026-11-15T00:00:00Z",
                "comments": [{}, {}, {}],
                "commits": [{}, {}, {}, {}],
                "files": [{"path": "docker/Dockerfile"}],
                "additions": 200,
                "deletions": 50,
            },
            {
                "number": 9,
                "title": "old pr outside window",
                "createdAt": "2026-09-01T00:00:00Z",
                "mergedAt": "2026-09-05T00:00:00Z",
                "comments": [],
                "commits": [],
                "files": [],
                "additions": 10,
                "deletions": 0,
            },
        ]
        total, slowest, churned, infra = retro.analyze_pr_payload(prs, days=14, now=now)
        self.assertEqual(total, 2)
        self.assertEqual(slowest[0]["number"], 11)
        self.assertEqual(slowest[0]["duration_label"], "5.0d")
        self.assertTrue(slowest[0]["touches_infra"])
        self.assertEqual(churned[0]["number"], 11)
        self.assertEqual([p["number"] for p in infra], [11])

    def test_analyze_git_history_stream_detects_legacy_and_hotspots(self):
        now_ts = 1794800000
        old_ts = now_ts - 120 * 86400
        recent_ts = now_ts - 2 * 86400
        log_text = "\n".join([
            f"COMMIT:aaa111|{recent_ts}|fix: patch parser edge case",
            "src/parser.py",
            f"COMMIT:bbb222|{recent_ts}|fix: revert broken fallback",
            "src/parser.py",
            f"COMMIT:ccc333|{recent_ts}|hotfix: guard null field",
            "src/parser.py",
            f"COMMIT:ddd444|{recent_ts}|fix: retry loop",
            "src/parser.py",
            f"COMMIT:eee555|{old_ts}|chore: legacy migration script",
            "scripts/old_migrate.py",
        ])
        tracked = ["src/parser.py", "scripts/old_migrate.py"]
        fixes, hot_files, legacy = retro.analyze_git_history_stream(log_text, tracked, now_ts=now_ts, days=14)
        self.assertEqual(len(fixes), 4)
        self.assertEqual(hot_files[0], ("src/parser.py", 4))
        legacy_paths = {item[2]: item[3] for item in legacy}
        self.assertIn("src/parser.py", legacy_paths)
        self.assertIn("scripts/old_migrate.py", legacy_paths)
        self.assertIn("沉睡", legacy_paths["scripts/old_migrate.py"])

    def test_scan_sessions_redacts_secrets_and_counts_hits(self):
        with tempfile.TemporaryDirectory() as td:
            brain_dir = Path(td) / "sess1234/.system_generated/logs"
            brain_dir.mkdir(parents=True)
            tfile = brain_dir / "transcript.jsonl"
            now_date = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
            dummy_token = "glpat-" + "exampleToken123"
            tfile.write_text(
                json.dumps({
                    "type": "USER_INPUT",
                    "created_at": f"{now_date}T01:00:00Z",
                    "content": f"<USER_REQUEST>说人话不要比喻，别用 {dummy_token}</USER_REQUEST>",
                }, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            ch_file = Path(td) / "history.jsonl"
            ch_file.write_text(
                json.dumps({
                    "timestamp": int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000),
                    "sessionId": "claudes1",
                    "display": "点击还是不行，没有效果",
                }, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            agy_n, claude_n, counts, samples = retro.scan_sessions(
                14,
                agy_pattern=str(Path(td) / "*/.system_generated/logs/transcript.jsonl"),
                claude_history_path=str(ch_file),
            )
            self.assertEqual(agy_n, 1)
            self.assertEqual(claude_n, 1)
            self.assertEqual(counts["AGY:黑话/比喻/太长"], 1)
            self.assertEqual(counts["Claude:假验证/点击无效"], 1)
            joined = " ".join(samples["黑话/比喻/太长"])
            self.assertIn("<REDACTED_TOKEN>", joined)
            self.assertNotIn(dummy_token, joined)

    def test_scan_skill_opens_identifies_opened_vs_dormant_skills(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sdir = root / "skills"
            (sdir / "team-alpha").mkdir(parents=True)
            (sdir / "team-alpha/SKILL.md").write_text("---\nname: team-alpha\n---\n", encoding="utf-8")
            (sdir / "team-dormant").mkdir(parents=True)
            (sdir / "team-dormant/SKILL.md").write_text("---\nname: team-dormant\n---\n", encoding="utf-8")

            tr = root / "brain/c1/.system_generated/logs/transcript.jsonl"
            tr.parent.mkdir(parents=True)
            tr.write_text("\n".join([
                json.dumps({
                    "type": "SYSTEM_MESSAGE",
                    "content": f"Available skill: {sdir / 'team-dormant/SKILL.md'}",
                }),
                json.dumps({
                    "type": "PLANNER_RESPONSE",
                    "tool_calls": [{"name": "read_file", "args": {"Path": str(sdir / "team-alpha/SKILL.md")}}],
                }),
            ]) + "\n", encoding="utf-8")

            res = retro.scan_skill_opens(14, agy_pattern=str(root / "brain/*/.system_generated/logs/transcript.jsonl"), skills_dir=sdir)
            self.assertEqual(res["opened_counts"], {"team-alpha": 1})
            self.assertEqual(res["dormant"], ["team-dormant"])


if __name__ == "__main__":
    unittest.main()
