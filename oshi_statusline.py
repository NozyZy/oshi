#!/usr/bin/env python3
"""Status line minimale : affiche seulement Oshi.

À utiliser si tu n'as pas déjà ta propre status line. Sinon, ajoute à la tienne :
    from statusline_pet import render as render_pet
    lines.append(render_pet(d, width))   # d = JSON reçu sur stdin
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from statusline_pet import render  # noqa: E402

try:
    d = json.load(sys.stdin)
except Exception:
    d = {}
sys.stdout.reconfigure(encoding="utf-8")
print(render(d, shutil.get_terminal_size((120, 20)).columns), end="")
