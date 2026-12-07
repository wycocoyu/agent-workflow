#!/usr/bin/env python3
"""Deterministic unit tests for AGY prove-it-works-stop.py and post-invocation.py."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

RUNTIME_DIR = Path(__file__).resolve().parent


def load_mod(name: str):
    path = RUNTIME_DIR / name
    spec = importlib.util.spec_from_file_location(name.replace(".py", "").replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


stop_hook = load_mod("prove-it-works-stop.py")
post_hook = load_mod("prove-it-works-post-invocation.py")
pre_hook = load_mod("prove-it-works-pre-invocation.py")
naming_hook = load_mod("session-naming-check.py")
tester_guard = load_mod("tester-guard.py")


def run_check(mod, steps, brain_root=None):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
        for step in steps:
            f.write(json.dumps(step, ensure_ascii=False) + "\n")
        path = Path(f.name)
    try:
        return mod.check_turn_transcript(str(path), brain_root=brain_root)
    finally:
        path.unlink(missing_ok=True)


class ProveItWorksHookTest(unittest.TestCase):
    def test_ui_build_only_is_intercepted_on_both_hooks(self):
        steps = [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "修一下按钮点击"},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "正在构建", "tool_calls": [
                {"name": "edit_file", "args": {"Path": "/tmp/app/src/panels/FilterBar.ts"}},
                {"name": "run_command", "args": {"CommandLine": "npm run build"}},
            ]},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "按钮问题已修复！"},
        ]
        self.assertIn("tabbit-cli", run_check(stop_hook, steps) or "")
        self.assertIn("tabbit-cli", run_check(post_hook, steps) or "")

    def test_ui_verified_via_tabbit_passes(self):
        steps = [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "修一下按钮点击"},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "正在验证", "tool_calls": [
                {"name": "edit_file", "args": {"Path": "/tmp/app/src/sidebar/View.tsx"}},
                {"name": "run_command", "args": {"CommandLine": "npm run build && ~/.local/bin/tabbit-cli snapshot"}},
            ]},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "按钮问题已修复！"},
        ]
        self.assertIsNone(run_check(stop_hook, steps))
        self.assertIsNone(run_check(post_hook, steps))

    def test_ui_honest_disclosure_passes(self):
        steps = [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "修一下按钮点击"},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "正在构建", "tool_calls": [
                {"name": "edit_file", "args": {"Path": "/tmp/app/src/sidebar/View.tsx"}},
                {"name": "run_command", "args": {"CommandLine": "npm run build"}},
            ]},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "代码已修改，仅编译通过，未做交互状态验收。"},
        ]
        self.assertIsNone(run_check(stop_hook, steps))

    def test_backend_build_passes(self):
        steps = [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "修一下接口"},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "正在编译", "tool_calls": [
                {"name": "edit_file", "args": {"Path": "/tmp/app/internal/server/handler.go"}},
                {"name": "run_command", "args": {"CommandLine": "go build ./..."}},
            ]},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "服务问题已修复！"},
        ]
        self.assertIsNone(run_check(stop_hook, steps))

    def test_stale_test_before_code_edit_is_intercepted(self):
        steps = [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "修一下接口"},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "先跑测", "tool_calls": [
                {"name": "run_command", "args": {"CommandLine": "go test ./..."}},
            ]},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "再微调代码", "tool_calls": [
                {"name": "edit_file", "args": {"Path": "/tmp/app/internal/server/handler.go"}},
            ]},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "服务问题已修复！"},
        ]
        self.assertIn("已过期", run_check(stop_hook, steps) or "")
        self.assertIn("已过期", run_check(post_hook, steps) or "")

    def test_stale_ui_verify_before_ui_edit_is_intercepted(self):
        steps = [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "修一下按钮"},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "先测旧版", "tool_calls": [
                {"name": "run_command", "args": {"CommandLine": "~/.local/bin/tabbit-cli snapshot"}},
            ]},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "再改组件并只编译", "tool_calls": [
                {"name": "edit_file", "args": {"Path": "/tmp/app/src/sidebar/View.tsx"}},
                {"name": "run_command", "args": {"CommandLine": "npm run build"}},
            ]},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "按钮问题已修复！"},
        ]
        self.assertIn("tabbit-cli", run_check(stop_hook, steps) or "")
        self.assertIn("tabbit-cli", run_check(post_hook, steps) or "")

    def test_edit_then_test_then_markdown_doc_passes(self):
        steps = [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "修接口并记文档"},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "改码并测试", "tool_calls": [
                {"name": "edit_file", "args": {"Path": "/tmp/app/internal/server/handler.go"}},
                {"name": "run_command", "args": {"CommandLine": "go test ./..."}},
                {"name": "edit_file", "args": {"Path": "/tmp/app/docs/note.md"}},
            ]},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "问题已修复，测试通过！"},
        ]
        self.assertIsNone(run_check(stop_hook, steps))
        self.assertIsNone(run_check(post_hook, steps))

    def test_generic_tool_output_never_triggers_false_completion_and_midturn_tool_calls_pass(self):
        steps = [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "修一下接口"},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "", "tool_calls": [
                {"name": "read_file", "args": {"Path": "/tmp/app/test_foo.py"}},
            ]},
            {"type": "GENERIC", "source": "MODEL", "content": "问题已修复，测试通过！"},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "正在编辑文件", "tool_calls": [
                {"name": "edit_file", "args": {"Path": "/tmp/app/internal/handler.go"}},
            ]},
            {"type": "GENERIC", "source": "MODEL", "content": "Made 1 replacement."},
        ]
        self.assertIsNone(run_check(post_hook, steps))

    def test_delegated_coder_and_failed_or_passing_tester_flows(self):
        coder_cid = "11111111-1111-1111-1111-111111111111"
        tester_cid = "22222222-2222-2222-2222-222222222222"
        with tempfile.TemporaryDirectory() as tmp:
            brain = Path(tmp)
            coder_tr = brain / coder_cid / ".system_generated/logs/transcript.jsonl"
            coder_tr.parent.mkdir(parents=True)
            coder_tr.write_text(json.dumps({
                "type": "PLANNER_RESPONSE",
                "tool_calls": [{"name": "edit_file", "args": {"Path": "/tmp/app/src/panels/Bar.tsx"}}],
            }) + "\n", encoding="utf-8")

            steps_coder_only = [
                {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "修 UI"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "", "tool_calls": [
                    {"name": "invoke_subagent", "args": {"TypeName": "coder", "Role": "Coder"}},
                ]},
                {"type": "GENERIC", "source": "MODEL", "content": f'{{"conversationId": "{coder_cid}"}}'},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "已修复完成！"},
            ]
            self.assertIn("NO COMPLETION CLAIMS", run_check(stop_hook, steps_coder_only, brain_root=brain) or "")

            steps_failed_tester = steps_coder_only[:-1] + [
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "", "tool_calls": [
                    {"name": "invoke_subagent", "args": {"TypeName": "tester", "Role": "Tester"}},
                ]},
                {"type": "GENERIC", "source": "MODEL", "content": f'{{"conversationId": "{tester_cid}"}}'},
                {"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "content": f"sender={tester_cid} 退出码: 1 FAIL"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "已修复完成！"},
            ]
            self.assertIn("NO COMPLETION CLAIMS", run_check(stop_hook, steps_failed_tester, brain_root=brain) or "")

            steps_ui_skipped_tester = steps_coder_only[:-1] + [
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "", "tool_calls": [
                    {"name": "invoke_subagent", "args": {"TypeName": "tester", "Role": "Tester"}},
                ]},
                {"type": "GENERIC", "source": "MODEL", "content": f'{{"conversationId": "{tester_cid}"}}'},
                {"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "content": f"sender={tester_cid} pytest passed exit code 0，未做 UI 验证"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "已修复完成！"},
            ]
            self.assertIn("tabbit-cli", run_check(stop_hook, steps_ui_skipped_tester, brain_root=brain) or "")

            steps_ui_ok_tester = steps_coder_only[:-1] + [
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "", "tool_calls": [
                    {"name": "invoke_subagent", "args": {"TypeName": "tester", "Role": "Tester"}},
                ]},
                {"type": "GENERIC", "source": "MODEL", "content": f'{{"conversationId": "{tester_cid}"}}'},
                {"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "content": f"sender={tester_cid} tabbit-cli snapshot 验证通过，退出码 0"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "已修复完成！"},
            ]
            self.assertIsNone(run_check(stop_hook, steps_ui_ok_tester, brain_root=brain))

    def test_tester_guard_blocks_product_code_and_allows_tests_and_tmp(self):
        parent_cid = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        tester_cid = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
        coder_cid = "cccccccc-cccc-cccc-cccc-cccccccccccc"
        with tempfile.TemporaryDirectory() as tmp:
            brain = Path(tmp)
            sub_dir = brain / parent_cid / ".system_generated/subagents"
            sub_dir.mkdir(parents=True)
            (sub_dir / f"{tester_cid}.json").write_text(json.dumps({
                "conversationId": tester_cid,
                "subagentDescriptor": {"typeName": "tester", "role": "Tester"},
            }), encoding="utf-8")
            (sub_dir / f"{coder_cid}.json").write_text(json.dumps({
                "conversationId": coder_cid,
                "subagentDescriptor": {"typeName": "coder", "role": "Coder"},
            }), encoding="utf-8")

            deny_res = tester_guard.evaluate_tool_call({
                "conversationId": tester_cid,
                "toolCall": {"name": "edit_file", "args": {"Path": "/repo/internal/service.go"}},
            }, brain_root=brain)
            self.assertEqual(deny_res["decision"], "deny")

            allow_tmp = tester_guard.evaluate_tool_call({
                "conversationId": tester_cid,
                "toolCall": {"name": "write_file", "args": {"Path": "/tmp/repro_check.py"}},
            }, brain_root=brain)
            self.assertEqual(allow_tmp["decision"], "ask")

            allow_test = tester_guard.evaluate_tool_call({
                "conversationId": tester_cid,
                "toolCall": {"name": "edit_file", "args": {"Path": "/repo/internal/service_test.go"}},
            }, brain_root=brain)
            self.assertEqual(allow_test["decision"], "ask")

            allow_coder = tester_guard.evaluate_tool_call({
                "conversationId": coder_cid,
                "toolCall": {"name": "edit_file", "args": {"Path": "/repo/internal/service.go"}},
            }, brain_root=brain)
            self.assertEqual(allow_coder["decision"], "ask")

    def test_session_naming_skips_swarm_subagent_even_without_db(self):
        parent_cid = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        worker_cid = "dddddddd-dddd-dddd-dddd-dddddddddddd"
        with tempfile.TemporaryDirectory() as tmp:
            brain = Path(tmp)
            sub_dir = brain / parent_cid / ".system_generated/subagents"
            sub_dir.mkdir(parents=True)
            (sub_dir / f"{worker_cid}.json").write_text(json.dumps({
                "conversationId": worker_cid,
                "subagentDescriptor": {"typeName": "worker", "role": "Swarm Worker"},
            }), encoding="utf-8")
            is_sub, ok, _, found = naming_hook.inspect_session(worker_cid, brain_root=brain)
            self.assertTrue(is_sub)
            self.assertTrue(ok)
            self.assertTrue(found)

    def test_session_naming_skips_antigravity_cli_without_daemon(self):
        cid = "ffffffff-ffff-ffff-ffff-ffffffffffff"
        with tempfile.TemporaryDirectory() as tmp:
            cli_dir = Path(tmp) / "antigravity-cli"
            (cli_dir / "annotations").mkdir(parents=True)
            (cli_dir / "annotations" / f"{cid}.pbtxt").write_text('title:"Untitled"\n', encoding="utf-8")
            is_sub, ok, _, found = naming_hook.inspect_session(cid, data_dirs=[cli_dir])
            self.assertFalse(is_sub)
            self.assertTrue(ok)
            self.assertFalse(found)

            (cli_dir / "daemon").mkdir()
            (cli_dir / "daemon" / "hub_123.json").write_text('{"httpPort": 123}\n', encoding="utf-8")
            is_sub2, ok2, title2, found2 = naming_hook.inspect_session(cid, data_dirs=[cli_dir])
            self.assertFalse(is_sub2)
            self.assertFalse(ok2)
            self.assertEqual(title2, "Untitled")
            self.assertFalse(found2)

            desk_dir = Path(tmp) / "antigravity"
            (desk_dir / "annotations").mkdir(parents=True)
            (desk_dir / "annotations" / f"{cid}.pbtxt").write_text('title:"Untitled"\n', encoding="utf-8")
            is_sub3, ok3, title3, _ = naming_hook.inspect_session(cid, data_dirs=[desk_dir])
            self.assertFalse(is_sub3)
            self.assertFalse(ok3)
            self.assertEqual(title3, "Untitled")

    def test_pre_invocation_emits_soft_lint_advisory_once_for_added_slop(self):
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            target_code = tmp_dir / "handler.ts"
            target_code.write_text("export const x = 1;\n// TODO: temporary hack\n", encoding="utf-8")
            tr_path = tmp_dir / "transcript.jsonl"
            readonly_steps = [
                {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "查一下代码"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "", "tool_calls": [
                    {"name": "read_file", "args": {"Path": str(target_code)}},
                ]},
            ]
            tr_path.write_text("\n".join(json.dumps(s, ensure_ascii=False) for s in readonly_steps) + "\n", encoding="utf-8")
            self.assertEqual(pre_hook.build_ephemeral_messages({"transcriptPath": str(tr_path)}), [])

            steps = readonly_steps + [
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "", "tool_calls": [
                    {"name": "edit_file", "args": {
                        "Path": str(target_code),
                        "Target": "export const x = 1;",
                        "Replacement": "export const x = 1;\n// TODO: temporary hack",
                    }},
                ]},
            ]
            tr_path.write_text("\n".join(json.dumps(s, ensure_ascii=False) for s in steps) + "\n", encoding="utf-8")
            msgs = pre_hook.build_ephemeral_messages({"transcriptPath": str(tr_path)})
            self.assertEqual(len(msgs), 1)
            self.assertIn("[LINT-DIFF-GUARD 增量提醒]", msgs[0]["ephemeralMessage"])

            steps.append({"type": "EPHEMERAL_MESSAGE", "content": msgs[0]["ephemeralMessage"]})
            tr_path.write_text("\n".join(json.dumps(s, ensure_ascii=False) for s in steps) + "\n", encoding="utf-8")
            msgs2 = pre_hook.build_ephemeral_messages({"transcriptPath": str(tr_path)})
            self.assertEqual(msgs2, [])

            r_start = subprocess.run(
                [sys.executable, str(RUNTIME_DIR / "prove-it-works-pre-invocation.py"), "--event", "SessionStart"],
                input="{}", capture_output=True, text=True,
            )
            self.assertEqual(r_start.returncode, 0)
            self.assertIn("[PROVE-IT-WORKS 铁律]", r_start.stdout)

    def test_agy_fast_apply_edits_and_run_checks_are_enforced(self):
        steps_unverified = [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "修接口"},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "", "tool_calls": [
                {"name": "mcp_agy-fast_fast_apply_edits", "args": {
                    "cwd": "/tmp/app",
                    "edits": json.dumps([{"path": "src/service.ts", "hunks": [{"target": "a", "replacement": "b"}]}]),
                }},
            ]},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "问题已修复！"},
        ]
        self.assertIn("NO COMPLETION CLAIMS", run_check(stop_hook, steps_unverified) or "")

        steps_run_checks = steps_unverified[:-1] + [
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "", "tool_calls": [
                {"name": "mcp_agy-fast_fast_run_checks", "args": {
                    "commands": [{"command": "npm test"}],
                }},
            ]},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "问题已修复！"},
        ]
        self.assertIsNone(run_check(stop_hook, steps_run_checks))

        steps_inline_verify = [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "修接口"},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "", "tool_calls": [
                {"name": "mcp_agy-fast_fast_apply_edits", "args": {
                    "cwd": "/tmp/app",
                    "edits": [{"path": "src/service.ts", "hunks": [{"target": "a", "replacement": "b"}]}],
                    "verify": "pytest -q",
                }},
            ]},
            {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "问题已修复！"},
        ]
        self.assertIsNone(run_check(stop_hook, steps_inline_verify))

    def test_tester_guard_blocks_agy_fast_apply_edits_on_product_code(self):
        parent_cid = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        tester_cid = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
        with tempfile.TemporaryDirectory() as tmp:
            brain = Path(tmp)
            sub_dir = brain / parent_cid / ".system_generated/subagents"
            sub_dir.mkdir(parents=True)
            (sub_dir / f"{tester_cid}.json").write_text(json.dumps({
                "conversationId": tester_cid,
                "subagentDescriptor": {"typeName": "tester", "role": "Tester"},
            }), encoding="utf-8")
            deny_res = tester_guard.evaluate_tool_call({
                "conversationId": tester_cid,
                "toolCall": {
                    "name": "mcp_agy-fast_fast_apply_edits",
                    "args": {"cwd": "/repo", "edits": [{"path": "internal/service.go", "create": "package internal\n"}]},
                },
            }, brain_root=brain)
            self.assertEqual(deny_res["decision"], "deny")

    def test_primary_checkout_edit_blocked_while_worktree_and_exempt_repo_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Remote-backed primary code repo (.git directory + refs/remotes/origin) -> DENIED
            code_repo = root / "powercontext"
            (code_repo / ".git/refs/remotes/origin").mkdir(parents=True)
            (code_repo / ".git/refs/remotes/origin/main").write_text("0" * 40 + "\n", encoding="utf-8")
            deny_primary = tester_guard.evaluate_tool_call({
                "conversationId": "11111111-1111-1111-1111-111111111111",
                "toolCall": {"name": "edit_file", "args": {"Path": str(code_repo / "src/index.ts")}},
            })
            self.assertEqual(deny_primary["decision"], "deny")
            self.assertIn("wt-ctl new", deny_primary["reason"])

            # 2. Linked Git worktree (.git is a file) -> ALLOWED
            linked_wt = root / "powercontext.worktrees/fix-123"
            linked_wt.mkdir(parents=True)
            (linked_wt / ".git").write_text(f"gitdir: {code_repo}/.git/worktrees/fix-123\n", encoding="utf-8")
            allow_wt = tester_guard.evaluate_tool_call({
                "conversationId": "11111111-1111-1111-1111-111111111111",
                "toolCall": {"name": "edit_file", "args": {"Path": str(linked_wt / "src/index.ts")}},
            })
            self.assertEqual(allow_wt["decision"], "ask")

            # 3. Single-branch exempt config repo (default: agent-workflow) -> ALLOWED
            exempt_repo = root / "agent-workflow"
            (exempt_repo / ".git/refs/remotes/origin").mkdir(parents=True)
            (exempt_repo / ".git/refs/remotes/origin/main").write_text("0" * 40 + "\n", encoding="utf-8")
            allow_exempt = tester_guard.evaluate_tool_call({
                "conversationId": "11111111-1111-1111-1111-111111111111",
                "toolCall": {"name": "edit_file", "args": {"Path": str(exempt_repo / "rules/team-rules.md")}},
            })
            self.assertEqual(allow_exempt["decision"], "ask")

    def test_tester_child_transcript_product_code_edit_intercepted(self):
        tester_cid = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"
        with tempfile.TemporaryDirectory() as tmp:
            brain = Path(tmp)
            tester_tr = brain / tester_cid / ".system_generated/logs/transcript.jsonl"
            tester_tr.parent.mkdir(parents=True)
            tester_tr.write_text(json.dumps({
                "type": "PLANNER_RESPONSE",
                "tool_calls": [
                    {"name": "edit_file", "args": {"Path": "/repo/internal/service.go"}},
                    {"name": "run_command", "args": {"CommandLine": "go test ./..."}},
                ],
            }) + "\n", encoding="utf-8")
            steps = [
                {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "跑测"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "", "tool_calls": [
                    {"name": "invoke_subagent", "args": {"TypeName": "tester", "Role": "Tester"}},
                ]},
                {"type": "GENERIC", "source": "MODEL", "content": f'{{"conversationId": "{tester_cid}"}}'},
                {"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "content": f"sender={tester_cid} 退出码 0 OK"},
                {"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "全部通过！"},
            ]
            reason = run_check(stop_hook, steps, brain_root=brain) or ""
            self.assertIn("违反测试与实现隔离铁律", reason)

    def test_session_start_agy_resident_sync_and_check(self):
        import subprocess
        import sys
        script = RUNTIME_DIR.parent / "rules" / "session-start.py"
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "team-resident.md"
            r_sync = subprocess.run(
                [sys.executable, str(script), "--sync-agy-resident", "--agy-out", str(out_path)],
                capture_output=True, text=True,
            )
            self.assertEqual(r_sync.returncode, 0, r_sync.stderr)
            self.assertTrue(out_path.exists())
            r_ok = subprocess.run(
                [sys.executable, str(script), "--check-agy-resident", "--agy-out", str(out_path)],
                capture_output=True, text=True,
            )
            self.assertEqual(r_ok.returncode, 0, r_ok.stderr)

            out_path.write_text("stale\n", encoding="utf-8")
            r_fail = subprocess.run(
                [sys.executable, str(script), "--check-agy-resident", "--agy-out", str(out_path)],
                capture_output=True, text=True,
            )
            self.assertEqual(r_fail.returncode, 1)

            r_claude = subprocess.run(
                [sys.executable, str(script), "claude"],
                input="{}", capture_output=True, text=True,
            )
            self.assertEqual(r_claude.returncode, 0, r_claude.stderr)
            payload = json.loads(r_claude.stdout)
            self.assertIn("Team Rules", payload["hookSpecificOutput"]["additionalContext"])

if __name__ == "__main__":
    unittest.main()
