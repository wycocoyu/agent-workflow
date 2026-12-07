#!/usr/bin/env python3
"""Public-repository hygiene and secret scanner for agent-workflow.

Exits non-zero if hardcoded personal paths, real tokens, private internal
domains, or non-example personal emails appear in tracked repository files.
Extra custom deny patterns can be supplied via AUDIT_EXTRA_DENY_PATTERNS
(comma-separated regexes).
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules"}
SKIP_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".woff2"}

RULES: list[tuple[str, re.Pattern[str]]] = [
    ("hardcoded_user_path", re.compile(r"/Users/[A-Za-z0-9_.-]+")),
    ("gitlab_pat", re.compile(r"glpat-[A-Za-z0-9_-]{8,}")),
    ("onepassword_sa_token", re.compile(r"ops_eyJ[A-Za-z0-9_-]+")),
    ("github_pat", re.compile(r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{12,}")),
    ("openai_like_key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("slack_token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("internal_domain", re.compile(r"https?://[a-z0-9.-]+\.(?:corp|internal|local)\b|\b[a-z0-9-]+\.(?:corp|internal)\b", re.I)),
]

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_EMAIL_DOMAINS = (
    "example.com",
    "example.org",
    "users.noreply.github.com",
    "test.local",
)


def _active_rules() -> list[tuple[str, re.Pattern[str]]]:
    rules = list(RULES)
    extra = os.environ.get("AUDIT_EXTRA_DENY_PATTERNS", "").strip()
    if extra:
        for idx, raw in enumerate(extra.split(","), 1):
            raw = raw.strip()
            if raw:
                rules.append((f"custom_{idx}", re.compile(raw, re.I)))
    return rules


def scan_repo(root: Path = REPO_ROOT) -> list[str]:
    findings: list[str] = []
    self_path = Path(__file__).resolve()
    rules = _active_rules()

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in SKIP_EXTS:
            continue
        if path.resolve() == self_path:
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue

        rel = path.relative_to(root)
        for lineno, line in enumerate(lines, 1):
            for rule_name, pattern in rules:
                if pattern.search(line):
                    findings.append(f"{rel}:{lineno} [{rule_name}] {line.strip()[:120]}")
            for email in EMAIL_RE.findall(line):
                domain = email.rsplit("@", 1)[-1].lower()
                if not any(domain == d or domain.endswith("." + d) for d in ALLOWED_EMAIL_DOMAINS):
                    findings.append(f"{rel}:{lineno} [non_example_email] {email}")

    return findings


def main() -> int:
    findings = scan_repo()
    if findings:
        print(f"FAIL: {len(findings)} hygiene/secret violation(s) found:", file=sys.stderr)
        for item in findings:
            print(f"  - {item}", file=sys.stderr)
        return 1
    print("OK: 0 hygiene/secret violations across repository.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
