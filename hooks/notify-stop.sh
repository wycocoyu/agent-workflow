#!/bin/sh
# Antigravity Stop -> Feishu notification.
# The hook receives camelCase JSON on stdin and must never block AGY.
set -u

CONF="$HOME/.claude/hooks/orca-notify.conf"
[ -r "$CONF" ] || exit 0
# shellcheck disable=SC1090
. "$CONF" 2>/dev/null || exit 0
[ -n "${WEBHOOK_URL:-}" ] || exit 0
export WEBHOOK_URL

PAYLOAD=$(cat 2>/dev/null || printf '{}')
export PAYLOAD

python3 - <<'PY'
import json
import os
import time
import urllib.request

try:
    payload = json.loads(os.environ.get("PAYLOAD", "{}"))
except ValueError:
    payload = {}

# Stop may fire for errors or cancellation. Notify only when the whole turn is idle.
if payload.get("fullyIdle") is not True:
    raise SystemExit(0)

workspace_paths = payload.get("workspacePaths") or []
workspace = workspace_paths[0] if workspace_paths else ""
workspace_name = workspace.rstrip("/").rsplit("/", 1)[-1] or workspace or "unknown"
conversation_id = payload.get("conversationId") or "unknown"
reason = payload.get("terminationReason") or "unknown"

body = {
    "msg_type": "interactive",
    "card": {
        "schema": "2.0",
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": "AGY 已空闲"},
            "template": "green",
        },
        "body": {
            "elements": [
                {"tag": "markdown", "content": f"工作区  {workspace_name}"},
                {"tag": "markdown", "content": f"结束原因  {reason}"},
                {"tag": "markdown", "content": f"<font color='grey'>conversation {conversation_id}</font>", "text_size": "notation"},
            ]
        },
    },
}

request = urllib.request.Request(
    os.environ["WEBHOOK_URL"],
    data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
    headers={"Content-Type": "application/json"},
)
try:
    with urllib.request.urlopen(request, timeout=5) as response:
        response.read()
except Exception:
    # A notification failure must never affect the agent turn.
    pass
PY
printf '{}\n'
exit 0
