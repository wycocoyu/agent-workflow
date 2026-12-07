#!/usr/bin/env python3
"""Hermetic unit & CLI tests for team-orca-collab (agent-ask.sh, agent-replies.sh, collab_common.py)."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

AGENT_ASK = os.path.join(SCRIPT_DIR, "agent-ask.sh")
AGENT_REPLIES = os.path.join(SCRIPT_DIR, "agent-replies.sh")
AGENT_SPAWN = os.path.join(SCRIPT_DIR, "agent-spawn.sh")


class AgentCollabTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.home = os.path.join(self.root, "home")
        self.handoff_dir = os.path.join(self.root, "handoff")
        self.sessions_dir = os.path.join(self.home, ".claude", "sessions")
        self.proj_dir = os.path.join(self.home, ".claude", "projects", "demo")
        os.makedirs(self.sessions_dir, exist_ok=True)
        os.makedirs(self.proj_dir, exist_ok=True)
        os.makedirs(self.handoff_dir, exist_ok=True)
        self.hc_log = os.path.join(self.root, "hc_calls.log")
        self.hc_state = os.path.join(self.root, "hc_state.json")
        self.hc_bin = os.path.join(self.root, "fake_hc")
        self.herdr_app_bin = os.path.join(self.root, "fake_herdr_app")
        self.opencode_bin = os.path.join(self.root, "fake_opencode")
        self.opencode_db = os.path.join(self.root, "opencode.db")

    def tearDown(self):
        self.tmp.cleanup()

    def write_exec(self, path: str, script_body: str):
        with open(path, "w", encoding="utf-8") as f:
            f.write("#!/usr/bin/env python3\n" + textwrap.dedent(script_body))
        os.chmod(path, 0o755)

    def write_fake_hc(self, script_body: str):
        self.write_exec(self.hc_bin, script_body)

    def env(self):
        e = os.environ.copy()
        e["HOME"] = self.home
        e["HC_BIN"] = self.hc_bin
        e["HERDR_APP_BIN"] = self.herdr_app_bin
        e["OPENCODE_BIN"] = self.opencode_bin
        e["OPENCODE_DB_PATH"] = self.opencode_db
        e["ORCA_HANDOFF_DIR"] = self.handoff_dir
        e["HC_TEST_STATE"] = self.hc_state
        e["HC_TEST_LOG"] = self.hc_log
        return e

    def init_opencode_db(self):
        conn = sqlite3.connect(self.opencode_db)
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS session_v2 (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL DEFAULT 'proj_1',
                slug TEXT NOT NULL DEFAULT 'slug',
                directory TEXT NOT NULL,
                title TEXT,
                version TEXT NOT NULL DEFAULT '2',
                time_created INTEGER NOT NULL,
                time_updated INTEGER NOT NULL,
                time_busy INTEGER,
                time_idle INTEGER,
                idle_outcome TEXT
            );
            CREATE TABLE IF NOT EXISTS session_message (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                type TEXT NOT NULL,
                seq INTEGER NOT NULL,
                time_created INTEGER NOT NULL,
                time_updated INTEGER NOT NULL,
                data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS session (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL DEFAULT 'proj_1',
                slug TEXT NOT NULL DEFAULT 'slug',
                directory TEXT NOT NULL,
                title TEXT NOT NULL,
                version TEXT NOT NULL DEFAULT '1',
                time_created INTEGER NOT NULL,
                time_updated INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS message (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                time_created INTEGER NOT NULL,
                time_updated INTEGER NOT NULL,
                data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS part (
                id TEXT PRIMARY KEY,
                message_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                time_created INTEGER NOT NULL,
                time_updated INTEGER NOT NULL,
                data TEXT NOT NULL
            );
            """
        )
        conn.commit()
        conn.close()

    def write_jsonl(self, sid: str, records: list[dict]):
        p = os.path.join(self.proj_dir, f"{sid}.jsonl")
        with open(p, "w", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return p

    def test_replies_pid_session_continued_in_and_tool_filter(self):
        pid_file = os.path.join(self.sessions_dir, "4242.json")
        with open(pid_file, "w", encoding="utf-8") as f:
            json.dump({"pid": 4242, "sessionId": "sid-part1"}, f)

        self.write_jsonl(
            "sid-part1",
            [
                {"message": {"role": "user", "content": "问题一"}},
                {"message": {"role": "assistant", "content": [{"type": "text", "text": "旧回复一段"}]}},
                {"type": "continued-in", "continuedInSessionId": "sid-part2"},
            ],
        )
        self.write_jsonl(
            "sid-part2",
            [
                {"message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Bash"}]}},
                {"message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Read"}]}},
                {"message": {"role": "assistant", "content": [{"type": "text", "text": "最新结论在这里"}]}},
            ],
        )

        self.write_fake_hc(
            """
            import json, os, sys
            args = sys.argv[1:]
            with open(os.environ["HC_TEST_LOG"], "a") as lf:
                lf.write(" ".join(args) + "\\n")
            if args[:1] == ["get"]:
                print(json.dumps({
                    "address": "t2t",
                    "argv": ["/bin/zsh", "-l"],
                    "pid": 9999,
                    "foreground": {"argv": ["claude", "--dangerously-skip-permissions"], "pid": 4242},
                    "state": "live",
                    "status": {"app": "claude-code", "state": "done"},
                    "turn": 3,
                }))
            elif args[:1] == ["read"]:
                print("plain visible footer without resume banner")
            """
        )

        res = subprocess.run(
            [sys.executable, AGENT_REPLIES, "2", "-s", "t2t", "-a"],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("Detected Claude Session ID: sid-part1", res.stdout)
        self.assertIn("sid-part1 -> sid-part2", res.stdout)
        self.assertIn("旧回复一段", res.stdout)
        self.assertIn("最新结论在这里", res.stdout)
        self.assertNotIn("[tool_use:", res.stdout)

        with open(self.hc_log, "r", encoding="utf-8") as lf:
            calls = lf.read()
        self.assertNotIn("--lines 120", calls)

        res_tools = subprocess.run(
            [sys.executable, AGENT_REPLIES, "3", "-s", "t2t", "-a", "-t"],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_tools.returncode, 0, res_tools.stderr)
        self.assertIn("[tool_use: Bash]", res_tools.stdout)
        self.assertIn("最新结论在这里", res_tools.stdout)

    def test_replies_tool_only_session_falls_back_to_tools(self):
        with open(os.path.join(self.sessions_dir, "5151.json"), "w", encoding="utf-8") as f:
            json.dump({"pid": 5151, "sessionId": "sid-tools"}, f)
        self.write_jsonl(
            "sid-tools",
            [{"message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Read"}]}}],
        )
        self.write_fake_hc(
            """
            import json, sys
            args = sys.argv[1:]
            if args[:1] == ["get"]:
                print(json.dumps({"address": "t2a", "foreground": {"pid": 5151}, "state": "live"}))
            elif args[:1] == ["read"]:
                print("working...")
            """
        )
        res = subprocess.run(
            [sys.executable, AGENT_REPLIES, "2", "-s", "t2a", "-a"],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("[tool_use: Read]", res.stdout)

    def test_settled_file_fast_path_skips_unnecessary_sleep(self):
        out_path = os.path.join(self.handoff_dir, "settled.md")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("# Result\n" + ("x" * 120) + "\n")
        old_ts = time.time() - 5.0
        os.utime(out_path, (old_ts, old_ts))

        self.write_fake_hc(
            """
            import json, sys
            if sys.argv[1:2] == ["get"]:
                print(json.dumps({"address": "t2t", "state": "live", "status": {"state": "done"}}))
            else:
                print("")
            """
        )

        t0 = time.monotonic()
        res = subprocess.run(
            [
                sys.executable,
                AGENT_ASK,
                "t2t",
                "--poll-only",
                "--since",
                str(time.time() - 10.0),
                "--expect-file",
                out_path,
                "--timeout-ms",
                "4000",
            ],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        elapsed = time.monotonic() - t0
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("# Result", res.stdout)
        self.assertLess(elapsed, 0.8, f"settled file waited unexpectedly: {elapsed:.2f}s")

    def test_ask_inline_reply_ignores_existing_input_file_mention(self):
        existing_input = os.path.join(self.handoff_dir, "input-r1.md")
        with open(existing_input, "w", encoding="utf-8") as f:
            f.write("# Old input doc\n" + ("a" * 100) + "\n")

        with open(os.path.join(self.sessions_dir, "7001.json"), "w", encoding="utf-8") as f:
            json.dump({"pid": 7001, "sessionId": "sid-inline"}, f)
        jsonl_path = self.write_jsonl(
            "sid-inline",
            [{"message": {"role": "assistant", "content": [{"type": "text", "text": "上一轮旧回答"}]}}],
        )

        now_ms = int(time.time() * 1000)
        with open(self.hc_state, "w", encoding="utf-8") as f:
            json.dump({"poll": 0, "sent": False, "base_ms": now_ms - 5000, "jsonl": jsonl_path}, f)

        self.write_fake_hc(
            """
            import json, os, sys, time
            args = sys.argv[1:]
            sf = os.environ["HC_TEST_STATE"]
            with open(sf, "r") as f:
                st = json.load(f)
            cmd = args[0]
            if cmd == "send":
                st["sent"] = True
                with open(sf, "w") as f:
                    json.dump(st, f)
                print(json.dumps({"ok": True}))
            elif cmd == "get":
                if not st["sent"]:
                    out = {
                        "address": "t2t", "foreground": {"pid": 7001}, "state": "live",
                        "status": {"app": "claude-code", "state": "done"},
                        "status_ms": st["base_ms"], "turn": 5,
                    }
                else:
                    st["poll"] += 1
                    with open(sf, "w") as f:
                        json.dump(st, f)
                    if st["poll"] == 1:
                        out = {
                            "address": "t2t", "foreground": {"pid": 7001}, "state": "live",
                            "status": {"app": "claude-code", "state": "working"},
                            "status_ms": int(time.time() * 1000), "turn": 5,
                        }
                    else:
                        if not st.get("appended"):
                            with open(st["jsonl"], "a") as jf:
                                jf.write(json.dumps({"message": {"role": "assistant", "content": [{"type": "text", "text": "这是新的一轮内联回答"}]}}) + "\\n")
                            st["appended"] = True
                            with open(sf, "w") as f:
                                json.dump(st, f)
                        out = {
                            "address": "t2t", "foreground": {"pid": 7001}, "state": "live",
                            "status": {"app": "claude-code", "state": "done"},
                            "status_ms": int(time.time() * 1000), "turn": 6,
                        }
                print(json.dumps(out))
            elif cmd == "read":
                print("visible screen text")
            """
        )

        res = subprocess.run(
            [
                sys.executable,
                AGENT_ASK,
                "t2t",
                f"请读取 {existing_input} 并在终端直接回答",
                "--timeout-ms",
                "5000",
            ],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("这是新的一轮内联回答", res.stdout)
        self.assertNotIn("Old input doc", res.stdout)
        self.assertNotIn("上一轮旧回答", res.stdout)

    def test_ask_blocked_terminal_aborts_immediately_with_screen(self):
        expect_file = os.path.join(self.handoff_dir, "never-written.md")
        with open(self.hc_state, "w", encoding="utf-8") as f:
            json.dump({"sent": False}, f)

        self.write_fake_hc(
            """
            import json, os, sys, time
            args = sys.argv[1:]
            sf = os.environ["HC_TEST_STATE"]
            with open(sf, "r") as f:
                st = json.load(f)
            if args[0] == "send":
                st["sent"] = True
                with open(sf, "w") as f:
                    json.dump(st, f)
                print(json.dumps({"ok": True}))
            elif args[0] == "get":
                print(json.dumps({
                    "address": "t2t", "state": "live",
                    "status": {"app": "claude-code", "state": "blocked"} if st["sent"] else {"state": "done"},
                    "status_ms": int(time.time() * 1000), "turn": 5,
                }))
            elif args[0] == "read":
                print("Allow running Bash command? [Yes / No]")
            """
        )

        t0 = time.monotonic()
        res = subprocess.run(
            [
                sys.executable,
                AGENT_ASK,
                "t2t",
                "执行命令",
                "--expect-file",
                expect_file,
                "--timeout-ms",
                "5000",
            ],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 2, res.stderr)
        self.assertLess(time.monotonic() - t0, 2.0)
        self.assertIn("Allow running Bash command?", res.stdout)
        self.assertIn("status=blocked", res.stderr)

    def test_ask_explicit_expect_file_waits_past_preexisting_stale_copy(self):
        out_path = os.path.join(self.handoff_dir, "out-r2.md")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("# Stale Pre-Send Output\n" + ("s" * 100) + "\n")

        with open(self.hc_state, "w", encoding="utf-8") as f:
            json.dump({"poll": 0, "sent": False, "out": out_path}, f)

        self.write_fake_hc(
            """
            import json, os, sys, time
            args = sys.argv[1:]
            sf = os.environ["HC_TEST_STATE"]
            with open(sf, "r") as f:
                st = json.load(f)
            if args[0] == "send":
                st["sent"] = True
                with open(sf, "w") as f:
                    json.dump(st, f)
                print(json.dumps({"ok": True}))
            elif args[0] == "get":
                if st["sent"]:
                    st["poll"] += 1
                    with open(sf, "w") as f:
                        json.dump(st, f)
                    if st["poll"] == 2:
                        time.sleep(0.05)
                        with open(st["out"], "w", encoding="utf-8") as out_f:
                            out_f.write("# Fresh Post-Send Output\\n" + ("n" * 100) + "\\n")
                print(json.dumps({
                    "address": "t2t", "state": "live",
                    "status": {"state": "working" if st["sent"] and st["poll"] < 2 else "done"},
                    "status_ms": int(time.time() * 1000), "turn": 5 + (1 if st["poll"] >= 2 else 0),
                }))
            elif args[0] == "read":
                print("")
            """
        )

        res = subprocess.run(
            [
                sys.executable,
                AGENT_ASK,
                "t2t",
                "请写新结论",
                "--expect-file",
                out_path,
                "--timeout-ms",
                "5000",
            ],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("# Fresh Post-Send Output", res.stdout)
        self.assertNotIn("Stale Pre-Send Output", res.stdout)

    def test_poll_only_recovers_inline_reply_after_restart(self):
        with open(os.path.join(self.sessions_dir, "8008.json"), "w", encoding="utf-8") as f:
            json.dump({"pid": 8008, "sessionId": "sid-poll-inline"}, f)
        self.write_jsonl(
            "sid-poll-inline",
            [{"message": {"role": "assistant", "content": [{"type": "text", "text": "重启恢复后的最新内联回复"}]}}],
        )
        self.write_fake_hc(
            """
            import json, sys, time
            cmd = sys.argv[1]
            if cmd == "get":
                print(json.dumps({
                    "address": "t2t",
                    "foreground": {"pid": 8008},
                    "state": "live",
                    "status": {"app": "claude-code", "state": "done"},
                    "status_ms": int(time.time() * 1000),
                    "turn": 7,
                }))
            elif cmd == "read":
                print("screen ok")
            """
        )
        t0 = time.monotonic()
        res = subprocess.run(
            [
                sys.executable,
                AGENT_ASK,
                "t2t",
                "--poll-only",
                "--since",
                str(time.time() - 5.0),
                "--timeout-ms",
                "4000",
            ],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertIn("重启恢复后的最新内联回复", res.stdout)

    def test_spawn_opencode_resume_fork_title_model_and_auto_detect(self):
        repo_dir = os.path.join(self.root, "repo-oc")
        os.makedirs(repo_dir, exist_ok=True)
        self.init_opencode_db()
        now_ms = int(time.time() * 1000)
        conn = sqlite3.connect(self.opencode_db)
        conn.execute(
            "INSERT INTO session_v2 (id, directory, title, time_created, time_updated, time_busy, time_idle, idle_outcome) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("ses_parent1234567890", repo_dir, "Old Title", now_ms - 5000, now_ms - 2000, now_ms - 4000, now_ms - 2000, "succeeded"),
        )
        conn.commit()
        conn.close()

        oc_calls_log = os.path.join(self.root, "oc_calls.log")
        herdr_calls_log = os.path.join(self.root, "herdr_calls.log")
        self.write_exec(
            self.opencode_bin,
            f"""
            import json, sys
            with open({oc_calls_log!r}, "a", encoding="utf-8") as f:
                f.write(json.dumps(sys.argv[1:], ensure_ascii=False) + "\\n")
            if sys.argv[1:4] == ["api", "POST", "/api/session/ses_parent1234567890/fork"]:
                print(json.dumps({{"data": {{"id": "ses_forked4567890123"}}}}))
                sys.exit(0)
            print("{{}}")
            """,
        )
        self.write_exec(
            self.herdr_app_bin,
            f"""
            import json, sys
            with open({herdr_calls_log!r}, "a", encoding="utf-8") as f:
                f.write(json.dumps(sys.argv[1:], ensure_ascii=False) + "\\n")
            if sys.argv[1:2] == ["ls"]:
                print(json.dumps({{"spaces": [{{"id": "sp1", "name": "repo-oc", "folder": {repo_dir!r}}}]}}))
            elif sys.argv[1:3] == ["do", "tab.new"]:
                print(json.dumps({{"terminal": "t3a", "space": "sp1", "tab": "tab1", "pane": "p1"}}))
            else:
                print(json.dumps({{"ok": True}}))
            """,
        )
        self.write_fake_hc(
            """
            import json, sys
            if sys.argv[1] == "get":
                print(json.dumps({
                    "address": "t3a",
                    "state": "live",
                    "status": None,
                    "foreground": {"name": "opencode", "argv": ["opencode", "--auto", "-s", "ses_forked4567890123"]},
                }))
            """
        )

        t0 = time.monotonic()
        res = subprocess.run(
            [
                sys.executable,
                AGENT_SPAWN,
                "--backend",
                "herdr",
                "--cwd",
                repo_dir,
                "--resume",
                "ses_parent1234",
                "--fork",
                "--title",
                "分叉讨论",
                "--model",
                "openai/gpt-6.1-sol#high",
                "--json",
            ],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertLess(time.monotonic() - t0, 8.0)
        spawned = json.loads(res.stdout)
        self.assertEqual(spawned["terminal"], "t3a")

        with open(oc_calls_log, "r", encoding="utf-8") as f:
            oc_calls = [json.loads(line) for line in f if line.strip()]
        self.assertEqual(oc_calls[0][:5], ["api", "POST", "/api/session/ses_parent1234567890/fork", "-d", "{}"])
        self.assertEqual(oc_calls[1][:4], ["api", "PATCH", "/api/session/ses_forked4567890123", "-d"])
        self.assertEqual(json.loads(oc_calls[1][4]), {"title": "分叉讨论"})
        self.assertEqual(oc_calls[2][:4], ["api", "POST", "/api/session/ses_forked4567890123/model", "-d"])
        self.assertEqual(
            json.loads(oc_calls[2][4]),
            {"model": {"providerID": "openai", "id": "gpt-6.1-sol", "variant": "high"}},
        )

        with open(herdr_calls_log, "r", encoding="utf-8") as f:
            herdr_calls = [json.loads(line) for line in f if line.strip()]
        tab_new = [c for c in herdr_calls if c[:2] == ["do", "tab.new"]]
        self.assertEqual(len(tab_new), 1)
        payload = json.loads(tab_new[0][2])
        self.assertEqual(payload["argv"], ["opencode", "--auto", "-s", "ses_forked4567890123"])
        self.assertNotIn("--title", payload["argv"])
        self.assertNotIn("-m", payload["argv"])

    def test_spawn_opencode_gracefully_drops_unsupported_tui_flags_when_service_down(self):
        repo_dir = os.path.join(self.root, "repo-oc-down")
        os.makedirs(repo_dir, exist_ok=True)
        herdr_calls_log = os.path.join(self.root, "herdr_down.log")
        self.write_exec(
            self.opencode_bin,
            """
            import sys
            print("service unreachable", file=sys.stderr)
            sys.exit(1)
            """,
        )
        self.write_exec(
            self.herdr_app_bin,
            f"""
            import json, sys
            with open({herdr_calls_log!r}, "a", encoding="utf-8") as f:
                f.write(json.dumps(sys.argv[1:]) + "\\n")
            if sys.argv[1:2] == ["ls"]:
                print(json.dumps({{"spaces": []}}))
            else:
                print(json.dumps({{"terminal": "t3b"}}))
            """,
        )
        self.write_fake_hc(
            """
            import json, sys
            if sys.argv[1] == "get":
                print(json.dumps({
                    "address": "t3b",
                    "state": "live",
                    "status": None,
                    "foreground": {"name": "opencode", "argv": ["opencode", "--auto"]},
                }))
            """
        )
        res = subprocess.run(
            [
                sys.executable,
                AGENT_SPAWN,
                "--backend",
                "herdr",
                "--cwd",
                repo_dir,
                "--agent",
                "opencode",
                "--title",
                "新会话",
                "--model",
                "openai/gpt-6.1-sol",
                "--json",
            ],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("pre-create skipped", res.stderr)
        with open(herdr_calls_log, "r", encoding="utf-8") as f:
            calls = [json.loads(line) for line in f if line.strip()]
        open_calls = [c for c in calls if c[:2] == ["do", "terminal.open"]]
        self.assertEqual(len(open_calls), 1)
        payload = json.loads(open_calls[0][2])
        self.assertEqual(payload["argv"], ["opencode", "--auto"])

    def test_replies_herdr_opencode_argv_cwd_and_legacy_fallback(self):
        repo_dir = os.path.join(self.root, "repo-replies")
        os.makedirs(repo_dir, exist_ok=True)
        self.init_opencode_db()
        now_ms = int(time.time() * 1000)
        conn = sqlite3.connect(self.opencode_db)
        conn.execute(
            "INSERT INTO session_v2 (id, directory, title, time_created, time_updated, time_busy, time_idle, idle_outcome) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("ses_argv_111111111111", repo_dir, "Argv Session", now_ms - 5000, now_ms - 1000, now_ms - 2000, now_ms - 1000, "succeeded"),
        )
        conn.execute(
            "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("m1", "ses_argv_111111111111", "user", 1, now_ms - 4000, now_ms - 4000, json.dumps({"text": "请查边界"})),
        )
        conn.execute(
            "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("m2", "ses_argv_111111111111", "assistant", 2, now_ms - 3000, now_ms - 3000, json.dumps({"content": [{"type": "tool", "name": "bash"}]})),
        )
        conn.execute(
            "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("m3", "ses_argv_111111111111", "assistant", 3, now_ms - 2000, now_ms - 2000, json.dumps({"content": [{"type": "text", "text": "OpenCode正文结论"}]})),
        )
        conn.execute(
            "INSERT INTO session_v2 (id, directory, title, time_created, time_updated, time_busy, time_idle, idle_outcome) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("ses_cwd_222222222222", repo_dir, "Cwd Session", now_ms - 900, now_ms, now_ms - 200, now_ms, "succeeded"),
        )
        conn.execute(
            "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("m4", "ses_cwd_222222222222", "assistant", 1, now_ms - 100, now_ms - 100, json.dumps({"content": [{"type": "text", "text": "按cwd匹配到的会话"}]})),
        )
        conn.execute(
            "INSERT INTO session (id, directory, title, time_created, time_updated) VALUES (?, ?, ?, ?, ?)",
            ("ses_legacy_3333333333", repo_dir, "Legacy Session", now_ms - 9000, now_ms - 8000),
        )
        conn.execute(
            "INSERT INTO message (id, session_id, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?)",
            ("lm1", "ses_legacy_3333333333", now_ms - 8500, now_ms - 8500, json.dumps({"role": "assistant"})),
        )
        conn.execute(
            "INSERT INTO part (id, message_id, session_id, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?)",
            ("lp1", "lm1", "ses_legacy_3333333333", now_ms - 8400, now_ms - 8400, json.dumps({"type": "text", "text": "旧表OpenCode回答"})),
        )
        conn.commit()
        conn.close()

        self.write_fake_hc(
            f"""
            import json, sys
            cmd = sys.argv[1]
            addr = sys.argv[2] if cmd == "get" else sys.argv[-1]
            if cmd == "get" and addr == "t2k":
                print(json.dumps({{
                    "address": "t2k",
                    "state": "live",
                    "status": None,
                    "cwd": {repo_dir!r},
                    "foreground": {{"name": "opencode", "argv": ["opencode", "--auto", "-s", "ses_argv_111111111111"], "cwd": {repo_dir!r}}},
                }}))
            elif cmd == "get" and addr == "t2m":
                print(json.dumps({{
                    "address": "t2m",
                    "state": "live",
                    "status": None,
                    "cwd": {repo_dir!r},
                    "foreground": {{"name": "opencode", "argv": ["opencode"], "cwd": {repo_dir!r}}},
                }}))
            elif cmd == "read":
                print("opencode tui screen")
            """
        )

        res_argv = subprocess.run(
            [sys.executable, AGENT_REPLIES, "5", "-s", "t2k", "-a"],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_argv.returncode, 0, res_argv.stderr)
        self.assertIn("Detected OpenCode Session ID: ses_argv_111111111111", res_argv.stdout)
        self.assertIn("OpenCode正文结论", res_argv.stdout)
        self.assertNotIn("[tool_use: bash]", res_argv.stdout)

        res_cwd = subprocess.run(
            [sys.executable, AGENT_REPLIES, "5", "-s", "t2m", "-a"],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_cwd.returncode, 0, res_cwd.stderr)
        self.assertIn("Detected OpenCode Session ID: ses_cwd_222222222222", res_cwd.stdout)
        self.assertIn("按cwd匹配到的会话", res_cwd.stdout)

        res_legacy = subprocess.run(
            [sys.executable, AGENT_REPLIES, "5", "-s", "ses_legacy_33333", "-a"],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_legacy.returncode, 0, res_legacy.stderr)
        self.assertIn("旧表OpenCode回答", res_legacy.stdout)

    def test_ask_herdr_opencode_status_null_tracks_db_and_returns_fresh_reply(self):
        repo_dir = os.path.join(self.root, "repo-ask-oc")
        os.makedirs(repo_dir, exist_ok=True)
        self.init_opencode_db()
        old_ms = int((time.time() - 60) * 1000)
        conn = sqlite3.connect(self.opencode_db)
        conn.execute(
            "INSERT INTO session_v2 (id, directory, title, time_created, time_updated, time_busy, time_idle, idle_outcome) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("ses_ask_oc_1111111", repo_dir, "Ask OC", old_ms - 5000, old_ms, old_ms - 1000, old_ms, "succeeded"),
        )
        conn.execute(
            "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("oc_old_1", "ses_ask_oc_1111111", "assistant", 1, old_ms - 500, old_ms - 500, json.dumps({"content": [{"type": "text", "text": "旧OpenCode回复"}]})),
        )
        conn.commit()
        conn.close()

        with open(self.hc_state, "w", encoding="utf-8") as f:
            json.dump({"polls": 0}, f)

        self.write_fake_hc(
            f"""
            import json, os, sqlite3, sys, time
            cmd = sys.argv[1]
            sf = os.environ["HC_TEST_STATE"]
            db = os.environ["OPENCODE_DB_PATH"]
            with open(sf, "r") as f:
                st = json.load(f)
            if cmd == "send":
                now_ms = int(time.time() * 1000)
                conn = sqlite3.connect(db)
                conn.execute("UPDATE session_v2 SET time_busy=?, time_updated=? WHERE id=?", (now_ms, now_ms, "ses_ask_oc_1111111"))
                conn.execute(
                    "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ("oc_u_2", "ses_ask_oc_1111111", "user", 2, now_ms, now_ms, json.dumps({{"text": "请解释边界"}})),
                )
                conn.commit()
                conn.close()
                st["sent"] = True
                with open(sf, "w") as f:
                    json.dump(st, f)
                print(json.dumps({{"ok": True}}))
            elif cmd == "get":
                if st.get("sent"):
                    st["polls"] = st.get("polls", 0) + 1
                    with open(sf, "w") as f:
                        json.dump(st, f)
                    if st["polls"] == 2:
                        now_ms = int(time.time() * 1000) + 10
                        conn = sqlite3.connect(db)
                        conn.execute(
                            "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            ("oc_a_3", "ses_ask_oc_1111111", "assistant", 3, now_ms, now_ms, json.dumps({{"content": [{{"type": "text", "text": "这是OpenCode新回合答复"}}]}})),
                        )
                        conn.execute(
                            "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            ("oc_i_4", "ses_ask_oc_1111111", "idle", 4, now_ms + 1, now_ms + 1, json.dumps({{"outcome": "succeeded"}})),
                        )
                        conn.execute(
                            "UPDATE session_v2 SET time_idle=?, time_updated=?, idle_outcome=? WHERE id=?",
                            (now_ms + 1, now_ms + 1, "succeeded", "ses_ask_oc_1111111"),
                        )
                        conn.commit()
                        conn.close()
                print(json.dumps({{
                    "address": "t2k",
                    "state": "live",
                    "status": None,
                    "turn": 4,
                    "cwd": {repo_dir!r},
                    "foreground": {{"name": "opencode", "argv": ["opencode", "--auto", "-s", "ses_ask_oc_1111111"], "cwd": {repo_dir!r}}},
                }}))
            elif cmd == "read":
                print("opencode screen tail")
            """
        )

        t0 = time.monotonic()
        res = subprocess.run(
            [sys.executable, AGENT_ASK, "t2k", "请解释边界", "--timeout-ms", "6000"],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertLess(time.monotonic() - t0, 3.0)
        self.assertIn("这是OpenCode新回合答复", res.stdout)
        self.assertNotIn("旧OpenCode回复", res.stdout)

    def test_ask_herdr_opencode_expect_file_and_failed_outcome(self):
        repo_dir = os.path.join(self.root, "repo-oc-fail")
        os.makedirs(repo_dir, exist_ok=True)
        self.init_opencode_db()
        old_ms = int((time.time() - 60) * 1000)
        conn = sqlite3.connect(self.opencode_db)
        conn.execute(
            "INSERT INTO session_v2 (id, directory, title, time_created, time_updated, time_busy, time_idle, idle_outcome) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("ses_oc_fail_111111", repo_dir, "Fail OC", old_ms - 5000, old_ms, old_ms - 1000, old_ms, "succeeded"),
        )
        conn.commit()
        conn.close()

        expect_file = os.path.join(self.handoff_dir, "oc-expect.md")
        with open(self.hc_state, "w", encoding="utf-8") as f:
            json.dump({"polls": 0, "mode": "expect"}, f)

        self.write_fake_hc(
            f"""
            import json, os, sqlite3, sys, time
            cmd = sys.argv[1]
            sf = os.environ["HC_TEST_STATE"]
            db = os.environ["OPENCODE_DB_PATH"]
            ef = {expect_file!r}
            with open(sf, "r") as f:
                st = json.load(f)
            if cmd == "send":
                now_ms = int(time.time() * 1000)
                conn = sqlite3.connect(db)
                conn.execute("UPDATE session_v2 SET time_busy=?, time_updated=? WHERE id=?", (now_ms, now_ms, "ses_oc_fail_111111"))
                conn.commit()
                conn.close()
                st["sent"] = True
                with open(sf, "w") as f:
                    json.dump(st, f)
                print(json.dumps({{"ok": True}}))
            elif cmd == "get":
                if st.get("sent"):
                    st["polls"] = st.get("polls", 0) + 1
                    with open(sf, "w") as f:
                        json.dump(st, f)
                    now_ms = int(time.time() * 1000) + 20
                    if st["polls"] == 1:
                        conn = sqlite3.connect(db)
                        outcome = "failed" if st.get("mode") == "fail" else "succeeded"
                        conn.execute("UPDATE session_v2 SET time_idle=?, time_updated=?, idle_outcome=? WHERE id=?", (now_ms, now_ms, outcome, "ses_oc_fail_111111"))
                        conn.commit()
                        conn.close()
                    elif st.get("mode") == "expect" and st["polls"] == 3:
                        with open(ef, "w", encoding="utf-8") as outf:
                            outf.write("# OpenCode Handoff Output\\n" + ("x" * 100) + "\\n")
                        os.utime(ef, (time.time() - 0.8, time.time() - 0.8))
                print(json.dumps({{
                    "address": "t2p",
                    "state": "live",
                    "status": None,
                    "cwd": {repo_dir!r},
                    "foreground": {{"name": "opencode", "argv": ["opencode", "--auto", "-s", "ses_oc_fail_111111"], "cwd": {repo_dir!r}}},
                }}))
            elif cmd == "read":
                print("opencode fail screen details")
            """
        )

        res_expect = subprocess.run(
            [sys.executable, AGENT_ASK, "t2p", "写文件", "--expect-file", expect_file, "--timeout-ms", "6000"],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_expect.returncode, 0, res_expect.stderr)
        self.assertIn("# OpenCode Handoff Output", res_expect.stdout)
        self.assertIn("continuing wait for", res_expect.stderr)

        os.remove(expect_file)
        with open(self.hc_state, "w", encoding="utf-8") as f:
            json.dump({"polls": 0, "mode": "fail"}, f)
        res_fail = subprocess.run(
            [sys.executable, AGENT_ASK, "t2p", "触发失败", "--timeout-ms", "5000"],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_fail.returncode, 2, res_fail.stderr)
        self.assertIn("status=failed", res_fail.stderr)
        self.assertIn("opencode fail screen details", res_fail.stdout)

    def test_replies_and_ask_skip_claude_api_request_blobs(self):
        sid = "claude-blob-0001-0000-0000-000000000001"
        jsonl_path = os.path.join(self.proj_dir, f"{sid}.jsonl")
        self.write_jsonl(
            jsonl_path,
            [
                {"type": "user", "message": {"role": "user", "content": "上一问"}},
                {"type": "api-request-blob", "message": {"role": "assistant", "content": [{"type": "text", "text": "内部回放旧噪点"}]}},
                {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "上一轮真正结论"}]}},
            ],
        )

        with open(self.hc_state, "w", encoding="utf-8") as f:
            json.dump({"sent": False, "polls": 0}, f)

        self.write_fake_hc(
            f"""
            import json, os, sys
            cmd = sys.argv[1]
            sf = os.environ["HC_TEST_STATE"]
            jp = {jsonl_path!r}
            with open(sf, "r") as f:
                st = json.load(f)
            if cmd == "send":
                with open(jp, "a", encoding="utf-8") as jf:
                    jf.write(json.dumps({{"type": "api-request-blob", "message": {{"role": "assistant", "content": [{{"type": "text", "text": "内部回放噪点"}}]}}}}) + "\\n")
                    jf.write(json.dumps({{"type": "assistant", "message": {{"role": "assistant", "content": [{{"type": "text", "text": "本轮干净回答"}}]}}}}) + "\\n")
                st["sent"] = True
                with open(sf, "w") as f:
                    json.dump(st, f)
                print(json.dumps({{"ok": True}}))
            elif cmd == "get":
                st["polls"] = st.get("polls", 0) + 1
                with open(sf, "w") as f:
                    json.dump(st, f)
                turn = 2 if st.get("sent") else 1
                print(json.dumps({{
                    "address": "t2c",
                    "state": "live",
                    "status": {{"app": "claude-code", "state": "idle"}},
                    "turn": turn,
                    "cwd": "/tmp/claude-blob",
                    "foreground": {{"name": "claude.exe", "argv": ["claude", "--resume", {sid!r}], "cwd": "/tmp/claude-blob"}},
                }}))
            elif cmd == "read":
                print("claude screen")
            """
        )

        res_rep = subprocess.run(
            [sys.executable, AGENT_REPLIES, "5", "-s", "t2c", "-a"],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_rep.returncode, 0, res_rep.stderr)
        self.assertIn("上一轮真正结论", res_rep.stdout)
        self.assertNotIn("内部回放旧噪点", res_rep.stdout)

        res_ask = subprocess.run(
            [sys.executable, AGENT_ASK, "t2c", "只看干净回答", "--timeout-ms", "5000"],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_ask.returncode, 0, res_ask.stderr)
        self.assertIn("本轮干净回答", res_ask.stdout)
        self.assertNotIn("内部回放噪点", res_ask.stdout)
        self.assertNotIn("上一轮真正结论", res_ask.stdout)

    def test_ask_herdr_opencode_ignores_streaming_assistant_while_working(self):
        repo_dir = os.path.join(self.root, "repo-oc-stream")
        os.makedirs(repo_dir, exist_ok=True)
        self.init_opencode_db()
        old_ms = int((time.time() - 120) * 1000)
        conn = sqlite3.connect(self.opencode_db)
        conn.execute(
            "INSERT INTO session_v2 (id, directory, title, time_created, time_updated, time_busy, time_idle, idle_outcome) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("ses_oc_stream_11111", repo_dir, "Stream OC", old_ms - 5000, old_ms, old_ms - 1000, old_ms, "succeeded"),
        )
        conn.execute(
            "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("oc_s_old", "ses_oc_stream_11111", "assistant", 10, old_ms - 500, old_ms - 500, json.dumps({"time": {"created": old_ms - 600, "completed": old_ms - 500}, "content": [{"type": "text", "text": "旧的OpenCode回答"}]})),
        )
        conn.execute(
            "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("oc_s_idle", "ses_oc_stream_11111", "idle", 11, old_ms, old_ms, json.dumps({"outcome": "succeeded"})),
        )
        conn.commit()
        conn.close()

        with open(self.hc_state, "w", encoding="utf-8") as f:
            json.dump({"polls": 0, "sent": False}, f)

        self.write_fake_hc(
            f"""
            import json, os, sqlite3, sys, time
            cmd = sys.argv[1]
            sf = os.environ["HC_TEST_STATE"]
            db = os.environ["OPENCODE_DB_PATH"]
            with open(sf, "r") as f:
                st = json.load(f)
            if cmd == "send":
                now_ms = int(time.time() * 1000)
                conn = sqlite3.connect(db)
                conn.execute(
                    "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ("oc_s_u", "ses_oc_stream_11111", "user", 12, now_ms, now_ms, json.dumps({{"text": "新问题"}})),
                )
                conn.execute(
                    "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ("oc_s_a_stream", "ses_oc_stream_11111", "assistant", 13, now_ms + 5, now_ms + 5, json.dumps({{"time": {{"created": now_ms + 5}}, "content": []}})),
                )
                conn.commit()
                conn.close()
                st["sent"] = True
                with open(sf, "w") as f:
                    json.dump(st, f)
                print(json.dumps({{"ok": True}}))
            elif cmd == "get":
                status_payload = {{"app": "opencode", "state": "idle"}}
                turn = 0
                status_ms = {old_ms}
                if st.get("sent"):
                    st["polls"] = st.get("polls", 0) + 1
                    with open(sf, "w") as f:
                        json.dump(st, f)
                    now_ms = int(time.time() * 1000) + 20
                    if st["polls"] == 1:
                        status_payload = None
                        status_ms = None
                    elif st["polls"] == 2:
                        status_payload = {{"app": "opencode", "state": "working"}}
                        status_ms = now_ms
                        conn = sqlite3.connect(db)
                        conn.execute("UPDATE session_v2 SET time_busy=?, time_updated=? WHERE id=?", (now_ms, now_ms, "ses_oc_stream_11111"))
                        conn.commit()
                        conn.close()
                    else:
                        status_payload = {{"app": "opencode", "state": "idle"}}
                        turn = 1
                        status_ms = now_ms + 50
                        conn = sqlite3.connect(db)
                        conn.execute(
                            "UPDATE session_message SET data=?, time_updated=? WHERE id=?",
                            (json.dumps({{"time": {{"created": now_ms - 10, "completed": now_ms + 40}}, "content": [{{"type": "text", "text": "流式完成后的最终回答"}}]}}), now_ms + 40, "oc_s_a_stream"),
                        )
                        conn.execute(
                            "INSERT INTO session_message (id, session_id, type, seq, time_created, time_updated, data) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            ("oc_s_i2", "ses_oc_stream_11111", "idle", 14, now_ms + 45, now_ms + 45, json.dumps({{"outcome": "succeeded"}})),
                        )
                        conn.execute(
                            "UPDATE session_v2 SET time_idle=?, time_updated=?, idle_outcome=? WHERE id=?",
                            (now_ms + 45, now_ms + 45, "succeeded", "ses_oc_stream_11111"),
                        )
                        conn.commit()
                        conn.close()
                print(json.dumps({{
                    "address": "t2s",
                    "state": "live",
                    "status": status_payload,
                    "status_ms": status_ms,
                    "turn": turn,
                    "cwd": {repo_dir!r},
                    "foreground": {{"name": "opencode", "argv": ["opencode", "--auto", "-s", "ses_oc_stream_11111"], "cwd": {repo_dir!r}}},
                }}))
            elif cmd == "read":
                print("opencode streaming screen")
            """
        )

        res = subprocess.run(
            [sys.executable, AGENT_ASK, "t2s", "新问题", "--timeout-ms", "6000"],
            env=self.env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("流式完成后的最终回答", res.stdout)
        self.assertNotIn("旧的OpenCode回答", res.stdout)
        self.assertNotIn("status=working", res.stderr)


if __name__ == "__main__":
    unittest.main()
