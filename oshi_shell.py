#!/usr/bin/env python3
"""Oshi dans un shell classique (bash / zsh), hors status line.

Adaptateur autour de statusline_pet.py : même chat, mêmes humeurs, mêmes secrets,
même état partagé (~/.local/state/oshi/pet.json, ou $OSHI_STATE).
L'activité du shell remplace celle de la status line (tokens, lignes) :
- chaque commande lancée vaut 1 XP (comme 5 lignes modifiées) ;
- les commandes en échec comptent comme des « lignes supprimées » : s'il y en a
  beaucoup plus que de réussies, il râle ;
- la durée de la session shell fait office de durée de session (il fatigue après 3 h).
Pas de contexte ni de quota : ces humeurs-là n'apparaissent jamais ici.

Usage (normalement via oshi.sh) :
  oshi_shell.py prompt <id_session> <nb_ok> <nb_echecs> <debut_epoch> [largeur]
  oshi_shell.py live <id_session> <pid_shell> <tty> <debut_epoch> <fichier_compteurs>
  oshi_shell.py tmux <dossier_compteurs> [largeur]
  oshi_shell.py feed [friandise | aide]
  oshi_shell.py skin [nom | numéro]
"""
import os
import signal
import sys
import time

# Mode live : signaux pris en charge avant tout import lent, sinon un SIGUSR1/2
# reçu pendant le démarrage tuerait le processus (action par défaut)
_LIVE = {"run": True, "now": True}
if len(sys.argv) > 1 and sys.argv[1] == "live":
    signal.signal(signal.SIGUSR1, lambda *_: _LIVE.update(run=False))
    signal.signal(signal.SIGUSR2, lambda *_: _LIVE.update(run=True, now=True))
    signal.signal(signal.SIGINT, signal.SIG_IGN)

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


def _counts(path):
    try:
        with open(path) as f:
            ok, fail = f.read().split()[:2]
        return int(ok), int(fail)
    except Exception:
        return 0, 0


def live(sid, shell_pid, tty, start, counts):
    """Oshi vit sur la dernière ligne du terminal, redessiné chaque seconde.

    Le shell réserve cette ligne (zone de défilement réduite d'une ligne), met le
    dessin en pause pendant les commandes (SIGUSR1) pour ne pas abîmer vim/less/htop
    et le relance au prompt (SIGUSR2). S'arrête tout seul quand le shell meurt.
    """
    st = _LIVE
    try:
        fd = os.open(tty, os.O_WRONLY | os.O_NOCTTY)
    except OSError:
        return
    rows, last = None, 0
    while True:
        try:
            os.kill(shell_pid, 0)
        except ProcessLookupError:
            break
        except PermissionError:
            pass
        now = time.time()
        if st["run"] and (st["now"] or int(now) != last):
            st["now"], last = False, int(now)
            try:
                cols, r = os.get_terminal_size(fd)
                if r < 4:
                    time.sleep(0.1)
                    continue
                ok, fail = _counts(counts)
                line = prompt(sid, ok, fail, start, cols - 1)
                out = "\x1b7"  # sauve le curseur
                if r != rows:  # (re)taille : zone de défilement = tout sauf la dernière ligne
                    out += f"\x1b[1;{r - 1}r"
                    rows = r
                # Dernière ligne, sans retour à la ligne automatique (sinon tout l'écran défile)
                out += f"\x1b[?7l\x1b[{r};1H\x1b[2K{line}\x1b[0m\x1b[?7h\x1b8"
                os.write(fd, out.encode())
            except OSError:
                break  # terminal fermé
            except Exception:
                pass  # ne jamais mourir pour un rendu raté
        time.sleep(0.1)


def _tmux_colors(line):
    """Codes couleur ANSI -> styles tmux (#[fg=colourN]) ; les # du texte sont doublés."""
    import re
    out, pos = [], 0
    for m in re.finditer(r"\x1b\[([0-9;]*)m", line):
        out.append(line[pos:m.start()].replace("#", "##"))
        pos = m.end()
        codes = m.group(1).split(";")
        i = 0
        while i < len(codes):
            c = codes[i]
            if c in ("", "0"):
                out.append("#[default]")
            elif c == "1":
                out.append("#[bold]")
            elif c == "38" and i + 2 < len(codes) and codes[i + 1] == "5":
                out.append(f"#[fg=colour{codes[i + 2]}]")
                i += 2
            i += 1
    out.append(line[pos:].replace("#", "##"))
    return "".join(out)


def tmux(counts_dir, width=None):
    """Ligne de la barre d'état tmux : un seul Oshi pour tout le serveur.

    L'activité est la somme des compteurs de tous les shells (fichiers
    oshi-<uid>-<pid>-<debut> écrits à chaque prompt) ; ceux des shells morts sont supprimés.
    """
    import glob
    ok = fail = 0
    start = time.time()
    for f in glob.glob(os.path.join(counts_dir, f"oshi-{os.getuid()}-*")):
        try:
            _, _, pid, t0 = os.path.basename(f).split("-")
            os.kill(int(pid), 0)
        except ProcessLookupError:
            try:
                os.remove(f)
            except OSError:
                pass
            continue
        except Exception:
            continue
        o, k = _counts(f)
        ok, fail, start = ok + o, fail + k, min(start, float(t0))
    return _tmux_colors(prompt("tmux", ok, fail, start, width))


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) >= 2 and argv[1] == "feed":
        print(pet.feed(" ".join(argv[2:])))
    elif len(argv) >= 2 and argv[1] == "skin":
        try:
            print(pet.skin(" ".join(argv[2:])))
        except ValueError as e:
            sys.exit(str(e))
    elif len(argv) >= 6 and argv[1] == "prompt":
        try:
            width = int(argv[6]) if len(argv) > 6 else None
            print(prompt(argv[2], int(argv[3]), int(argv[4]), float(argv[5]), width))
        except Exception:
            pass  # ne jamais casser le prompt
    elif len(argv) >= 3 and argv[1] == "tmux":
        try:
            width = int(argv[3]) if len(argv) > 3 and argv[3].isdigit() else None
            print(tmux(argv[2], width))
        except Exception:
            pass
    elif len(argv) >= 7 and argv[1] == "live":
        live(argv[2], int(argv[3]), argv[4], float(argv[5]), argv[6])
    else:
        print(__doc__.strip().split("\n\n")[-1])


if __name__ == "__main__":
    main(sys.argv)
