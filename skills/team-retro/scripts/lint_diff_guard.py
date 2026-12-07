#!/usr/bin/env python3
"""Scan added lines in a git diff for escape-hatch comments, suppressions, and dead code."""
from __future__ import annotations
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import sys

CODE_EXTS = {
    ".go", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".rs", ".java",
    ".c", ".cpp", ".cc", ".h", ".hpp", ".sh", ".bash", ".zsh", ".rb", ".php",
    ".swift", ".kt", ".scala", ".vue", ".css", ".scss", ".less", ".html",
}

HASH_COMMENT_EXTS = {".py", ".sh", ".bash", ".zsh", ".rb"}
CSS_BLOCK_ONLY_EXTS = {".css"}
HTML_EXTS = {".html"}
MULTILINE_BACKTICK_EXTS = {".go", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
MULTILINE_TRIPLE_QUOTE_EXTS = {".py"}
SLASH_COMMENT_EXTS = CODE_EXTS - HASH_COMMENT_EXTS - CSS_BLOCK_ONLY_EXTS - HTML_EXTS

HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

TODO_RE = re.compile(r"(?:\b(?:TODO|FIXME|XXX)\b|临时绕过|先这样绕)")
SUPPRESSION_PATTERNS = (
    re.compile(r"@ts-ignore\b|@ts-nocheck\b"),
    re.compile(r"@ts-expect-error(?:\s*$|\s*//\s*$)"),
    re.compile(r"eslint-disable(?:-next-line|-line)?(?:\s+[A-Za-z0-9_@/-]+)?\s*$"),
    re.compile(r"\bnolint(?::[A-Za-z0-9_,-]+)?\s*$"),
    re.compile(r"\bnoqa(?::\s*[A-Z0-9,]+)?\s*$"),
    re.compile(r"\btype:\s*ignore(?:\[[A-Za-z0-9_,-]+\])?\s*$"),
)
CODE_STMT_RE = re.compile(
    r"^(?:return|const|let|var|func|def|class|import|export|if|else|for|while|switch|case|try|catch)\b"
)
CODE_PUNCT_RE = re.compile(r"(?:[;{}]|=>|:=|\([^)]*\)\s*\{?|=\s*[^=])")
DEBUG_RE = re.compile(r"\b(?:debugger\s*;|pdb\.set_trace\s*\(|breakpoint\s*\(|console\.debug\s*\()")
TS_AS_ANY_EXTS = {".ts", ".tsx", ".mts", ".cts"}
TS_AS_ANY_RE = re.compile(r"\bas\s+any\b")
QUOTED_STR_RE = re.compile(r"""(['"`])(?:\\.|(?!\1).)*\1""")


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    rule: str
    text: str
    hint: str


def is_code_file(rel_path: str) -> bool:
    return Path(rel_path).suffix.lower() in CODE_EXTS


def strip_quoted_literals(line: str) -> str:
    return QUOTED_STR_RE.sub('""', line)


HASH_PATTERNS = (re.compile(r"^\s*#\s*(.*)$"), re.compile(r"\s+#\s*(.*)$"))
CSS_PATTERNS = (re.compile(r"^\s*/\*\s*(.*)$"), None)
HTML_PATTERNS = (re.compile(r"^\s*<!--\s*(.*)$"), re.compile(r"\s+<!--\s*(.*)$"))
SLASH_PATTERNS = (re.compile(r"^\s*(?://|/\*)\s*(.*)$"), re.compile(r"\s+//\s*(.*)$"))


def comment_patterns(ext: str) -> tuple[re.Pattern[str], re.Pattern[str] | None]:
    if ext in HASH_COMMENT_EXTS:
        return HASH_PATTERNS
    if ext in CSS_BLOCK_ONLY_EXTS:
        return CSS_PATTERNS
    if ext in HTML_EXTS:
        return HTML_PATTERNS
    return SLASH_PATTERNS


def _strip_comments_trailer(body: str, ext: str) -> str:
    if ext in HTML_EXTS and body.endswith("-->"):
        return body[:-3].strip()
    if body.endswith("*/"):
        return body[:-2].strip()
    return body


def strip_line_with_multiline_state(line: str, ext: str, in_delim: str | None) -> tuple[str, str | None]:
    """Mask string-literal content (including multi-line templates/docstrings) while preserving real comments."""
    out: list[str] = []
    i = 0
    n = len(line)
    supports_triple = ext in MULTILINE_TRIPLE_QUOTE_EXTS
    supports_backtick = ext in MULTILINE_BACKTICK_EXTS

    while i < n:
        if in_delim is not None:
            if in_delim != "`" or ext != ".go":
                if line[i] == "\\":
                    i += 2
                    continue
            if line.startswith(in_delim, i):
                i += len(in_delim)
                out.append('""')
                in_delim = None
            else:
                i += 1
            continue

        if ext in HASH_COMMENT_EXTS and line[i] == "#":
            out.append(line[i:])
            break
        if ext in SLASH_COMMENT_EXTS and (line.startswith("//", i) or line.startswith("/*", i)):
            out.append(line[i:])
            break
        if ext in CSS_BLOCK_ONLY_EXTS and line.startswith("/*", i):
            out.append(line[i:])
            break
        if ext in HTML_EXTS and line.startswith("<!--", i):
            out.append(line[i:])
            break

        if supports_triple and (line.startswith('"""', i) or line.startswith("'''", i)):
            in_delim = line[i:i + 3]
            i += 3
            continue

        ch = line[i]
        if ch in ('"', "'") or (ch == "`" and supports_backtick):
            if ch == "`":
                in_delim = "`"
                i += 1
                continue
            j = i + 1
            closed = False
            while j < n:
                if line[j] == "\\":
                    j += 2
                    continue
                if line[j] == ch:
                    j += 1
                    closed = True
                    break
                j += 1
            out.append('""' if closed else line[i:])
            i = j
            continue

        out.append(ch)
        i += 1

    return "".join(out), in_delim


def extract_comment_body(line: str, ext: str) -> str | None:
    prefix_re, inline_re = comment_patterns(ext)
    m = prefix_re.match(line.lstrip())
    if m:
        return _strip_comments_trailer(m.group(1).strip(), ext)
    if not inline_re:
        return None
    m = inline_re.search(strip_quoted_literals(line))
    if not m:
        return None
    return _strip_comments_trailer(m.group(1).strip(), ext)


def looks_like_commented_code(body: str) -> bool:
    if not body or body.startswith(("http://", "https://", "file://", "TODO", "FIXME")):
        return False
    if CODE_STMT_RE.match(body) and CODE_PUNCT_RE.search(body):
        return True
    if body.endswith((";", "{", "}")) and ("=" in body or "(" in body or "." in body):
        return True
    return False


def scan_diff_text(diff_text: str) -> list[Finding]:
    findings: list[Finding] = []
    cur_file = ""
    cur_line = 0
    commented_code_streak = 0
    in_delim: str | None = None

    for raw in diff_text.splitlines():
        if raw.startswith("+++ "):
            target = raw[4:].strip()
            cur_file = target[2:] if target.startswith("b/") else ("" if target == "/dev/null" else target)
            cur_line = 0
            commented_code_streak = 0
            in_delim = None
            continue

        if raw.startswith("@@ "):
            m = HUNK_RE.match(raw)
            cur_line = int(m.group(1)) if m else 0
            commented_code_streak = 0
            in_delim = None
            continue

        if not cur_file or not is_code_file(cur_file):
            continue

        ext = Path(cur_file).suffix.lower()

        if raw.startswith(" "):
            _, in_delim = strip_line_with_multiline_state(raw[1:], ext, in_delim)
            cur_line += 1
            commented_code_streak = 0
            continue

        if not raw.startswith("+") or raw.startswith("+++"):
            continue

        added = raw[1:]
        line_no = cur_line
        cur_line += 1
        was_in_multiline = in_delim is not None
        masked, in_delim = strip_line_with_multiline_state(added, ext, in_delim)
        if was_in_multiline and not masked.strip():
            commented_code_streak = 0
            continue

        comment_body = extract_comment_body(masked, ext)

        if comment_body is None:
            commented_code_streak = 0
            no_strings = strip_quoted_literals(masked)
            if DEBUG_RE.search(no_strings):
                findings.append(Finding(
                    file=cur_file,
                    line=line_no,
                    rule="debug-leftover",
                    text=added.strip(),
                    hint="移除调试断点和 console.debug，可改用正式日志或断言后删除。",
                ))
            if ext in TS_AS_ANY_EXTS and TS_AS_ANY_RE.search(no_strings):
                findings.append(Finding(
                    file=cur_file,
                    line=line_no,
                    rule="ts-as-any",
                    text=added.strip(),
                    hint="禁止用 as any 绕过类型系统，改用 unknown + 边界窄化或 satisfies。",
                ))
            continue

        if TODO_RE.search(comment_body):
            findings.append(Finding(
                file=cur_file,
                line=line_no,
                rule="todo-workaround",
                text=added.strip(),
                hint="遇卡点停下上报或写入 GitHub Issue，禁止留 TODO / FIXME / 临时绕行注释。",
            ))

        if any(rx.search(comment_body) for rx in SUPPRESSION_PATTERNS):
            findings.append(Finding(
                file=cur_file,
                line=line_no,
                rule="lint-suppression",
                text=added.strip(),
                hint="先修根因或收窄边界类型，禁止无具体规则与原因的屏蔽注释。",
            ))

        if looks_like_commented_code(comment_body):
            commented_code_streak += 1
            if commented_code_streak == 2 or (
                commented_code_streak == 1 and CODE_STMT_RE.match(comment_body) and ";" in comment_body
            ):
                findings.append(Finding(
                    file=cur_file,
                    line=line_no,
                    rule="commented-out-code",
                    text=added.strip(),
                    hint="直接删除注释死代码，Git 历史已保留全部旧实现。",
                ))
        else:
            commented_code_streak = 0

    return findings


def scan_added_lines(file_path: str, lines: list[str]) -> list[Finding]:
    """Scan an ordered list of newly added/written lines for a single file path."""
    if not file_path or not lines or not is_code_file(file_path):
        return []
    diff = [f"+++ b/{file_path}", f"@@ -0,0 +1,{len(lines)} @@", *(f"+{line}" for line in lines)]
    return scan_diff_text("\n".join(diff))


def read_git_diff(repo: Path, base: str | None, staged: bool) -> str:
    cmd = ["git", "-C", str(repo), "diff", "--no-color", "-U0"]
    if base:
        cmd.append(f"{base}...HEAD")
    elif staged:
        cmd.append("--cached")
    else:
        has_head = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--verify", "HEAD"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode == 0
        if has_head:
            cmd.append("HEAD")
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return res.stdout


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check added git diff lines for slop comments and suppressions.")
    parser.add_argument("--repo", default=".", help="Target git repository path")
    parser.add_argument("--base", default=None, help="Compare <base>...HEAD instead of working tree")
    parser.add_argument("--staged", action="store_true", help="Inspect staged diff only")
    parser.add_argument("--stdin", action="store_true", help="Read unified diff from stdin")
    parser.add_argument("--warn", action="store_true", help="Print findings but exit 0")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    diff_text = sys.stdin.read() if args.stdin else read_git_diff(Path(args.repo).resolve(), args.base, args.staged)
    findings = scan_diff_text(diff_text)

    if args.json:
        print(json.dumps([f.__dict__ for f in findings], ensure_ascii=False, indent=2))
    elif findings:
        for f in findings:
            print(f"{f.file}:{f.line}: [{f.rule}] {f.text}\n  fix: {f.hint}")
    else:
        print("lint_diff_guard: clean (0 findings)")

    if findings and not args.warn:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
