#!/usr/bin/env python3
"""Hook UserPromptSubmit + Stop : note le début et la fin de chaque prompt.

Oshi s'impatiente dans la status line quand un prompt traîne (7, 15, 30 puis 60 min).
/feed et /skin sont ignorés : bloqués par feed-local.py, ils n'atteignent jamais le modèle.
"""
import json, os, re, subprocess, sys

try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(0)

event, sid = d.get("hook_event_name", ""), d.get("session_id")
if not sid:
    sys.exit(0)
if event == "UserPromptSubmit":
    if re.match(r"^\s*/(?:feed|skin)(?:\s|$)", d.get("prompt", "")):
        sys.exit(0)
    action = "start"
elif event in ("Stop", "StopFailure"):
    action = "stop"
else:
    sys.exit(0)

try:
    subprocess.run(
        ["python3", os.path.expanduser("~/.claude/statusline_pet.py"), "prompt", action, str(sid)],
        capture_output=True, timeout=5,
    )
except Exception:
    pass
