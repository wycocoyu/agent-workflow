#!/usr/bin/env python3
"""Cross-agent installer for agent-workflow (Antigravity / Claude Code / Codex).

Creates clean symlinks from this repository into each agent's local config
directory without modifying secrets or overwriting non-symlink files unless
`--force` is specified.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def link_item(src: Path, dst: Path, *, dry_run: bool, force: bool) -> str:
    if dst.is_symlink():
        current = dst.resolve()
        if current == src.resolve():
            return f"ok (already linked): {dst}"
        if not dry_run:
            dst.unlink()
            dst.symlink_to(src)
        return f"updated symlink: {dst} -> {src}"

    if dst.exists():
        if not force:
            return f"skipped (existing non-symlink, use --force to backup & replace): {dst}"
        backup = dst.with_name(f"{dst.name}.bak")
        if not dry_run:
            if backup.exists():
                backup = dst.with_name(f"{dst.name}.bak.{os.getpid()}")
            dst.rename(backup)
            dst.symlink_to(src)
        return f"backed up -> {backup.name} and linked: {dst} -> {src}"

    if not dry_run:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.symlink_to(src)
    return f"linked: {dst} -> {src}"


def install_skills(target_dir: Path, *, dry_run: bool, force: bool) -> list[str]:
    logs: list[str] = []
    skills_root = REPO_ROOT / "skills"
    for skill_dir in sorted(skills_root.iterdir()):
        if not skill_dir.is_dir() or not (skill_dir / "SKILL.md").is_file():
            continue
        logs.append(link_item(skill_dir, target_dir / skill_dir.name, dry_run=dry_run, force=force))
    return logs


def install_agy(*, dry_run: bool, force: bool) -> list[str]:
    logs: list[str] = ["=== Target: Antigravity (AGY) ==="]
    cfg = Path.home() / ".gemini/config"
    bin_dir = Path.home() / ".gemini/bin"

    logs.extend(install_skills(cfg / "skills", dry_run=dry_run, force=force))

    for hook_name in (
        "prove_it_works_core.py",
        "prove-it-works-pre-invocation.py",
        "prove-it-works-post-invocation.py",
        "prove-it-works-stop.py",
        "session-naming-check.py",
        "tester-guard.py",
        "browser-guard.py",
        "notify-stop.sh",
    ):
        logs.append(link_item(REPO_ROOT / "hooks" / hook_name, cfg / "hooks" / hook_name, dry_run=dry_run, force=force))

    for rule_name in ("response-style.md", "verify-before-recommend.md"):
        logs.append(link_item(REPO_ROOT / "rules" / rule_name, cfg / "rules" / rule_name, dry_run=dry_run, force=force))

    for sub in sorted((REPO_ROOT / "agents/agy/subagents").glob("*.md")):
        logs.append(link_item(sub, cfg / "agents" / sub.name, dry_run=dry_run, force=force))

    logs.append(link_item(REPO_ROOT / "agents/agy/worker-contract.md", cfg / "worker-contract.md", dry_run=dry_run, force=force))

    for cli_name in ("wt-ctl", "agy-rename", "agy-spawn", "agy-project"):
        logs.append(link_item(REPO_ROOT / "scripts" / cli_name, bin_dir / cli_name, dry_run=dry_run, force=force))

    if dry_run:
        logs.append(f"would run: python3 {REPO_ROOT / 'rules/session-start.py'} --sync-agy-resident")
    else:
        res = subprocess.run(
            [sys.executable, str(REPO_ROOT / "rules/session-start.py"), "--sync-agy-resident"],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0:
            logs.append("synced: ~/.gemini/config/rules/team-resident.md")
        else:
            logs.append(f"warn: sync-agy-resident failed: {res.stderr.strip()}")
    return logs


def install_claude(*, dry_run: bool, force: bool) -> list[str]:
    logs: list[str] = ["=== Target: Claude Code ==="]
    base = Path.home() / ".claude"
    logs.extend(install_skills(base / "skills", dry_run=dry_run, force=force))
    for style in sorted((REPO_ROOT / "agents/claude/output-styles").glob("*.md")):
        logs.append(link_item(style, base / "output-styles" / style.name, dry_run=dry_run, force=force))
    logs.append("note: merge hooks/claude-hooks.example.json into ~/.claude/settings.json as needed.")
    return logs


def install_codex(*, dry_run: bool, force: bool) -> list[str]:
    logs: list[str] = ["=== Target: Codex CLI ==="]
    logs.extend(install_skills(Path.home() / ".codex/skills", dry_run=dry_run, force=force))
    logs.append(f"note: review agents/codex/AGENTS.md and copy/merge into ~/.codex/AGENTS.md.")
    return logs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install agent-workflow skills, rules, hooks, and CLIs")
    parser.add_argument(
        "--target",
        choices=("agy", "claude", "codex", "all"),
        default="agy",
        help="Target agent host to link into (default: agy)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without modifying the filesystem")
    parser.add_argument("--force", action="store_true", help="Backup and replace existing non-symlink files")
    args = parser.parse_args(argv)

    targets = ("agy", "claude", "codex") if args.target == "all" else (args.target,)
    for t in targets:
        if t == "agy":
            out = install_agy(dry_run=args.dry_run, force=args.force)
        elif t == "claude":
            out = install_claude(dry_run=args.dry_run, force=args.force)
        else:
            out = install_codex(dry_run=args.dry_run, force=args.force)
        print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
