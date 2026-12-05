#!/usr/bin/env python3
"""PreToolUse hook (Bash): blocks risky publishing/secret actions inside Claude Code sessions.

Exit code 2 blocks the tool call and shows the reason to Claude.
- `studio.py approve` by an agent: approvals must come from a human (dashboard/terminal).
- `studio.py control APPROVED_PUBLICATION`: owner-only mode change.
- staging secrets (.env, token/client_secret JSON) or raw media intermediates in git.
"""
import json
import re
import sys


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    cmd = (data.get("tool_input") or {}).get("command", "")
    rules = [
        (r"studio\.py\s+approve\b", "Approvals must be recorded by a human (dashboard or their own terminal), not by an agent."),
        (r"studio\.py\s+control\s+APPROVED_PUBLICATION", "Only the owner may enable APPROVED_PUBLICATION mode."),
        (r"git\s+add\b.*(\.env\b|token\.json|client_secret)", "Refusing to stage secrets."),
        (r"git\s+add\b.*(mix\.wav|/tts/|\.part\.mp4)", "Refusing to stage intermediate media; see .gitignore."),
        (r"(curl|wget)\b.*\|\s*(ba)?sh", "Piping downloaded code into a shell is not allowed; review it first."),
    ]
    for pat, why in rules:
        if re.search(pat, cmd):
            print(f"GHAZI KIDS guard: {why}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
