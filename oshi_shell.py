#!/usr/bin/env python3
"""Oshi dans un shell classique (bash / zsh), hors status line.

Adaptateur autour de statusline_pet.py : même chat, mêmes humeurs, mêmes secrets,
même état partagé (~/.claude/state/pet.json, ou $OSHI_STATE).
L'activité du shell remplace celle de la status line (tokens, lignes) :
- chaque commande lancée vaut 1 XP (comme 5 lignes modifiées) ;
- les commandes en échec comptent comme des « lignes supprimées » : s'il y en a
  beaucoup plus que de réussies, il râle ;
- la durée de la session shell fait office de durée de session (il fatigue après 3 h).
Pas de contexte ni de quota : ces humeurs-là n'apparaissent jamais ici.

Usage (normalement via oshi.sh) :
  oshi_shell.py prompt <id_session> <nb_ok> <nb_echecs> <debut_epoch> [largeur]
  oshi_shell.py feed [friandise | aide]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import statusline_pet as pet  # noqa: E402


def prompt(sid, ok, fail, start, width=None):
    d = {
        "session_id": f"sh-{sid}",
        "context_window": {},
        "cost": {
            "total_lines_added": ok * 5,
            "total_lines_removed": fail * 5,
            "total_duration_ms": max(0.0, time.time() - start) * 1000,
        },
    }
    return pet.render(d, width)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) >= 2 and argv[1] == "feed":
        print(pet.feed(" ".join(argv[2:])))
    elif len(argv) >= 6 and argv[1] == "prompt":
        try:
            width = int(argv[6]) if len(argv) > 6 else None
            print(prompt(argv[2], int(argv[3]), int(argv[4]), float(argv[5]), width))
        except Exception:
            pass  # ne jamais casser le prompt
    else:
        print(__doc__.strip().split("\n\n")[-1])


if __name__ == "__main__":
    main(sys.argv)
