#!/usr/bin/env bash
# Read-only Git worktree audit wrapper delegating to scripts/wt-ctl.
# Usage: worktree-audit.sh [-b|--base <ref>] [--skip-chats] [--all] [repo-path]
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$SCRIPT_DIR/wt-ctl" audit "$@"
