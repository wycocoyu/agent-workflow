#!/usr/bin/env python3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lint_diff_guard as guard  # noqa: E402 -- test sibling module import


class LintDiffGuardTest(unittest.TestCase):
    def test_catches_todo_suppression_dead_code_and_debugger(self):
        diff = "\n".join([
            "+++ b/src/handler.ts",
            "@@ -10,0 +11,7 @@",
            "+// TODO: handle null later",
            "+// @ts-ignore",
            "+// eslint-disable-next-line",
            "+// const oldVal = fetchData();",
            "+// return oldVal;",
            "+debugger;",
            "+const ok = run();",
        ])
        findings = guard.scan_diff_text(diff)
        rules = [f.rule for f in findings]
        self.assertIn("todo-workaround", rules)
        self.assertEqual(rules.count("lint-suppression"), 2)
        self.assertIn("commented-out-code", rules)
        self.assertIn("debug-leftover", rules)

    def test_ignores_string_literals_markdown_and_valid_constraint_comments(self):
        diff = "\n".join([
            "+++ b/src/parser_test.py",
            "@@ -1,0 +2,6 @@",
            '+sample = "// TODO: should not trigger"',
            '+sample2 = "@ts-ignore"',
            "+# upstream api #42 returns 404 on trailing slash, strip before request",
            "+# noqa: E402 -- module path injected above",
            "+++ b/README.md",
            "@@ -1,0 +1,2 @@",
            "+// TODO inside markdown should be ignored",
        ])
        self.assertEqual(guard.scan_diff_text(diff), [])

    def test_block_comment_eslint_disable_caught(self):
        diff = "\n".join([
            "+++ b/src/view.tsx",
            "@@ -5,0 +6,1 @@",
            "+/* eslint-disable react-hooks/exhaustive-deps */",
        ])
        findings = guard.scan_diff_text(diff)
        self.assertEqual([f.rule for f in findings], ["lint-suppression"])

    def test_ignores_css_id_selectors_in_css_and_js_templates(self):
        diff = "\n".join([
            "+++ b/compat/inline-widget.cjs",
            "@@ -980,0 +980,2 @@",
            "+#speed-card:not([hidden]) .bar { display: block; }",
            "+#guide-open > span { display: grid; }",
            "+++ b/sidecars/panel/styles.css",
            "@@ -50,0 +51,2 @@",
            "+#cache-card .cache-stats { border-top: 1px solid #ccc; }",
            "+:root #latest-tps { font-size: 28px; }",
        ])
        self.assertEqual(guard.scan_diff_text(diff), [])

    def test_single_line_semicolon_commented_code_and_nolint_bare_caught(self):
        diff = "\n".join([
            "+++ b/internal/service.go",
            "@@ -20,0 +21,3 @@",
            "+// return nil;",
            "+x := call() //nolint",
            "+y := ok() //nolint:errcheck // best-effort telemetry",
        ])
        findings = guard.scan_diff_text(diff)
        self.assertEqual([f.rule for f in findings], ["commented-out-code", "lint-suppression"])
        self.assertEqual([f.line for f in findings], [21, 22])

    def test_real_git_repo_cli_red_and_green_exit_codes(self):
        script = Path(__file__).resolve().parent / "lint_diff_guard.py"
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init"], cwd=repo, check=True, stdout=subprocess.DEVNULL)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
            f = repo / "app.ts"
            f.write_text("export const a = 1;\n", encoding="utf-8")
            subprocess.run(["git", "add", "app.ts"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, stdout=subprocess.DEVNULL)

            clean = subprocess.run([sys.executable, str(script), "--repo", str(repo)], capture_output=True, text=True)
            self.assertEqual(clean.returncode, 0)

            f.write_text("export const a = 1;\n// @ts-ignore\nexport const b = 2;\n", encoding="utf-8")
            dirty = subprocess.run([sys.executable, str(script), "--repo", str(repo)], capture_output=True, text=True)
            self.assertEqual(dirty.returncode, 1)
            self.assertIn("app.ts:2: [lint-suppression]", dirty.stdout)

    def test_ignores_multiline_strings_and_checks_html_comments(self):
        diff = "\n".join([
            "+++ b/src/prompt_sample.py",
            "@@ -1,0 +1,5 @@",
            '+PROMPT = """',
            "+# TODO: inside python docstring should be ignored",
            "+breakpoint()",
            '+"""',
            "+# TODO: outside docstring is real",
            "+++ b/src/template.ts",
            "@@ -1,0 +1,5 @@",
            "+const snippet = `",
            "+// TODO: inside js template literal should be ignored",
            "+debugger;",
            "+`;",
            "+// TODO: outside template literal is real",
            "+++ b/index.html",
            "@@ -1,0 +1,2 @@",
            "+<!-- TODO: fix layout -->",
        ])
        findings = guard.scan_diff_text(diff)
        self.assertEqual(
            [(f.file, f.line, f.rule) for f in findings],
            [
                ("src/prompt_sample.py", 5, "todo-workaround"),
                ("src/template.ts", 5, "todo-workaround"),
                ("index.html", 1, "todo-workaround"),
            ],
        )

    def test_scan_added_lines_helper(self):
        findings = guard.scan_added_lines("app/main.ts", ["const x = 1;", "debugger;", "const y = val as any;"])
        self.assertEqual(
            [(f.file, f.line, f.rule) for f in findings],
            [("app/main.ts", 2, "debug-leftover"), ("app/main.ts", 3, "ts-as-any")],
        )


if __name__ == "__main__":
    unittest.main()
