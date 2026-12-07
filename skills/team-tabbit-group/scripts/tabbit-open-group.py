#!/usr/bin/env python3
"""Open multiple URLs and/or group matching tabs into a single Tabbit tab group.

Uses Tabbit's stable `tabbit-cli` launcher and Tabbit's privileged internal newtab
extension surface (`chrome.tabs` + `chrome.tabGroups`) so tabs open in the
background without stealing window focus, deduplicate existing tabs, and land
together in a named, colored, expanded Tabbit tab group.
"""
import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

VALID_COLORS = ("grey", "blue", "red", "yellow", "green", "pink", "purple", "cyan", "orange")


def strip_fragment(url: str) -> str:
    return url.split("#", 1)[0].rstrip("/")


def run_cli(launcher: str, args: list[str], stdin_text: str | None = None, timeout: int = 90) -> tuple[int, str, str]:
    proc = subprocess.run(
        [launcher, *args],
        input=stdin_text,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def parse_last_json(stdout: str) -> dict:
    lines = [ln.strip() for ln in stdout.splitlines() if ln.strip()]
    if not lines:
        raise RuntimeError("empty stdout from tabbit-cli")
    return json.loads(lines[-1])


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Open URLs or collect existing tabs into a named Tabbit tab group."
    )
    parser.add_argument("--title", required=True, help="Visible title of the Tabbit tab group.")
    parser.add_argument(
        "--color",
        default="blue",
        choices=VALID_COLORS,
        help="Tab group color (default: blue).",
    )
    parser.add_argument(
        "--collapsed",
        action="store_true",
        help="Collapse the group after organizing (default: expanded).",
    )
    parser.add_argument(
        "--match",
        action="append",
        default=[],
        help="Substring to match existing open tab URLs (repeatable).",
    )
    parser.add_argument(
        "--activate-first",
        action="store_true",
        help="Make the first grouped tab active inside its window (still does not raise the app).",
    )
    parser.add_argument("urls", nargs="*", help="URLs to open (or reuse if already open) inside the group.")
    args = parser.parse_args()

    if not args.urls and not args.match:
        parser.error("provide at least one URL or one --match pattern")

    launcher = os.environ.get("TABBIT_CLI") or str(Path.home() / ".local/bin/tabbit-cli")
    if not Path(launcher).is_file():
        print(json.dumps({"ok": False, "error": f"tabbit-cli not found at {launcher}"}, ensure_ascii=False), file=sys.stderr)
        return 2

    task_name = f"tabgroup-{uuid.uuid4().hex[:8]}"
    req_id = f"group-{uuid.uuid4().hex[:8]}"

    payload = {
        "title": args.title,
        "color": args.color,
        "collapsed": args.collapsed,
        "matches": args.match,
        "urls": args.urls,
        "activateFirst": args.activate_first,
    }

    js_program = f"""
const cfg = {json.dumps(payload, ensure_ascii=False)};
await page.goto("https://web.tabbit.ai/newtab", {{ waitUntil: "domcontentloaded", timeout: 30000 }});

return await page.evaluate(async (c) => {{
  const stripHash = (u) => (u || "").split("#")[0].replace(/\\/+$/, "");
  const selfTab = chrome.tabs.getCurrent ? await chrome.tabs.getCurrent() : null;
  const selfId = selfTab ? selfTab.id : -1;

  const existingGroups = await chrome.tabGroups.query({{ title: c.title }});
  const allTabsRaw = await chrome.tabs.query({{}});
  const allTabs = allTabsRaw.filter((t) => t.id !== selfId);

  let targetWindowId = existingGroups.length > 0 ? existingGroups[0].windowId : null;
  if (targetWindowId === null) {{
    const activeTab = allTabs.find((t) => t.active) || allTabs[0];
    targetWindowId = activeTab ? activeTab.windowId : (selfTab ? selfTab.windowId : undefined);
  }}

  const winTabs = targetWindowId !== undefined
    ? allTabs.filter((t) => t.windowId === targetWindowId)
    : allTabs;

  const orderedIds = [];
  const pushUnique = (id) => {{
    if (typeof id === "number" && id >= 0 && id !== selfId && !orderedIds.includes(id)) {{
      orderedIds.push(id);
    }}
  }};

  const reused = [];
  const created = [];

  for (const targetUrl of c.urls) {{
    const exact = winTabs.find((t) => t.url === targetUrl);
    if (exact) {{
      pushUnique(exact.id);
      reused.push({{ id: exact.id, url: targetUrl }});
      continue;
    }}
    const base = stripHash(targetUrl);
    const sameBase = base ? winTabs.find((t) => stripHash(t.url) === base) : null;
    if (sameBase) {{
      await chrome.tabs.update(sameBase.id, {{ url: targetUrl }});
      pushUnique(sameBase.id);
      reused.push({{ id: sameBase.id, url: targetUrl, updatedHash: true }});
      continue;
    }}
    const createOpts = {{ url: targetUrl, active: false }};
    if (targetWindowId !== undefined) {{
      createOpts.windowId = targetWindowId;
    }}
    const newTab = await chrome.tabs.create(createOpts);
    pushUnique(newTab.id);
    created.push({{ id: newTab.id, url: targetUrl }});
  }}

  for (const pattern of c.matches) {{
    for (const t of winTabs) {{
      if ((t.url || "").includes(pattern)) {{
        pushUnique(t.id);
      }}
    }}
  }}

  if (orderedIds.length === 0) {{
    return {{ ok: false, error: "no tabs matched or created" }};
  }}

  const sameWinGroup = existingGroups.find((g) => g.windowId === targetWindowId) || existingGroups[0];
  const groupOpts = sameWinGroup
    ? {{ groupId: sameWinGroup.id, tabIds: orderedIds }}
    : (targetWindowId !== undefined
        ? {{ createProperties: {{ windowId: targetWindowId }}, tabIds: orderedIds }}
        : {{ tabIds: orderedIds }});

  const groupId = await chrome.tabs.group(groupOpts);
  const updatedGroup = await chrome.tabGroups.update(groupId, {{
    title: c.title,
    color: c.color,
    collapsed: Boolean(c.collapsed),
  }});

  if (c.activateFirst && orderedIds.length > 0) {{
    await chrome.tabs.update(orderedIds[0], {{ active: true }});
  }}

  return {{
    ok: true,
    chromeGroupId: groupId,
    windowId: updatedGroup.windowId,
    title: updatedGroup.title,
    color: updatedGroup.color,
    collapsed: updatedGroup.collapsed,
    tabIds: orderedIds,
    createdCount: created.length,
    reusedCount: reused.length,
  }};
}}, cfg);
"""

    code, out, err = run_cli(
        launcher,
        ["nodejs", "--task", task_name, "--request-id", req_id, "--timeout-ms", "120000"],
        stdin_text=js_program,
        timeout=130,
    )
    # Always discard the temporary newtab helper page
    run_cli(launcher, ["finish", "--task", task_name, "--discard"], timeout=30)

    if code != 0:
        print(json.dumps({"ok": False, "exitCode": code, "stdout": out, "stderr": err}, ensure_ascii=False), file=sys.stderr)
        return code or 1

    action_res = parse_last_json(out).get("result", {}).get("value", {})
    if not action_res.get("ok"):
        print(json.dumps(action_res, ensure_ascii=False), file=sys.stderr)
        return 1

    # Independent verification via tabbit-cli diagnose
    v_code, v_out, v_err = run_cli(launcher, ["diagnose"], timeout=30)
    if v_code != 0:
        print(json.dumps({"ok": False, "stage": "verify", "stderr": v_err}, ensure_ascii=False), file=sys.stderr)
        return v_code or 1

    inv = parse_last_json(v_out)
    candidate_groups = []
    if "available" in inv or "claimed" in inv:
        candidate_groups.extend((inv.get("available") or {}).get("groups", []))
        for c in inv.get("claimed", []):
            candidate_groups.extend(c.get("groups", []))
    else:
        candidate_groups.extend(inv.get("groups", []))

    target_win = action_res.get("windowId")
    groups = [
        g for g in candidate_groups
        if g.get("title") == args.title and (target_win is None or g.get("windowId") == target_win)
    ]

    grouped_tabs = []
    for g in groups:
        for t in g.get("tabs", []):
            grouped_tabs.append({
                "tabId": t.get("tabId"),
                "index": t.get("index"),
                "url": t.get("url"),
                "title": t.get("title"),
            })
    if not grouped_tabs and inv.get("tabs"):
        grouped_tabs = [
            {"tabId": t.get("tabId"), "index": t.get("index"), "url": t.get("url"), "title": t.get("title")}
            for t in inv.get("tabs", [])
            if (t.get("group") or {}).get("title") == args.title
            and (target_win is None or t.get("windowId") == target_win)
        ]

    if not groups or len(grouped_tabs) < len(action_res.get("tabIds", [])):
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": "independent verification did not observe expected group count",
                    "action": action_res,
                    "observedGroups": groups,
                    "observedTabCount": len(grouped_tabs),
                },
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1

    print(
        json.dumps(
            {
                "ok": True,
                "group": groups[0],
                "color": action_res.get("color"),
                "collapsed": action_res.get("collapsed"),
                "createdCount": action_res.get("createdCount"),
                "reusedCount": action_res.get("reusedCount"),
                "tabs": grouped_tabs,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
