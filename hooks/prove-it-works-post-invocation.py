#!/usr/bin/env python3
"""Prove-It-Works PostInvocation Hook entrypoint for Antigravity (AGY)."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prove_it_works_core as core  # noqa: E402 -- sibling hook module


def check_turn_transcript(transcript_path: str, last_user_input: str = "", brain_root=None):
    return core.check_turn_transcript(
        transcript_path, last_user_input=last_user_input, is_stop=False, brain_root=brain_root
    )


def main() -> None:
    try:
        raw_input = sys.stdin.read()
        payload = json.loads(raw_input) if raw_input.strip() else {}
    except Exception:
        payload = {}

    transcript_path = core.resolve_transcript_path(payload)
    reason = check_turn_transcript(transcript_path, last_user_input=payload.get("lastUserInput", ""))
    if reason:
        output = {"injectSteps": [{"ephemeralMessage": reason}], "terminationBehavior": "force_continue"}
    else:
        output = {"terminationBehavior": ""}
    sys.stdout.write(json.dumps(output, ensure_ascii=False))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
