#!/usr/bin/env python3
"""UserPromptSubmit hook: handle /feed and /skin locally (no model call, no tokens).

/feed : la réaction d'Oshi s'affiche dans la bulle de la status line, rien dans la conversation.
/skin : la liste des sets (ou le set choisi) s'affiche sous le prompt, sans passer par le modèle.
"""
import json, os, re, subprocess, sys

try:
    prompt = json.load(sys.stdin).get("prompt", "")
except Exception:
    sys.exit(0)

m = re.match(r"^\s*/(feed|skin)(?:\s+(.*))?$", prompt, re.S)
if not m:
    sys.exit(0)
cmd, arg = m.group(1), (m.group(2) or "").strip()

out = ""
try:
    r = subprocess.run(
        ["python3", os.path.expanduser("~/.claude/statusline_pet.py"), cmd, arg],
        capture_output=True, text=True, timeout=5,
    )
    out = re.sub(r"\x1b\[[0-9;]*m", "", (r.stdout or r.stderr).rstrip())
except Exception:
    pass

# Bloque le prompt (aucun appel au modèle) ; /skin affiche son résultat, /feed rien
if cmd == "skin":
    print(json.dumps({"decision": "block", "reason": out or "oups, /skin a échoué"}))
else:
    print(json.dumps({"decision": "block", "reason": "", "suppressOutput": True}))
