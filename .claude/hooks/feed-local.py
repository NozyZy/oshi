#!/usr/bin/env python3
"""UserPromptSubmit hook: handle /feed locally (no model call, no tokens).

La réaction d'Oshi s'affiche dans la bulle de la status line : rien n'est écrit
dans la conversation.
"""
import json, os, re, subprocess, sys

try:
    prompt = json.load(sys.stdin).get("prompt", "")
except Exception:
    sys.exit(0)

m = re.match(r"^\s*/feed(?:\s+(.*))?$", prompt, re.S)
if not m:
    sys.exit(0)

try:
    subprocess.run(
        ["python3", os.path.expanduser("~/.claude/statusline_pet.py"), "feed", (m.group(1) or "").strip()],
        capture_output=True, text=True, timeout=5,
    )
except Exception:
    pass

# Bloque le prompt (aucun appel au modèle) sans rien afficher dans la conversation
print(json.dumps({"decision": "block", "reason": "", "suppressOutput": True}))
