#!/usr/bin/env bash
# Installe Oshi. Le shell (bash / zsh / tmux) est toujours installé, directement depuis
# le dépôt : l'état vit dans ~/.local/state/oshi, rien n'est créé dans ~/.claude.
# Si Claude Code est présent (commande claude ou dossier ~/.claude), il propose en plus de
# lier la status line et /feed dans ~/.claude (le dépôt reste la source).
# Il demande le nom du chat, son set de dessins, puis, pour les rc (~/.bashrc, ~/.zshrc),
# s'il faut y ajouter Oshi au démarrage. Les fichiers remplacés sont sauvegardés en .bak ;
# settings.json n'est pas modifié.
#
#   ./install.sh           shell, + Claude Code s'il est présent (demande confirmation)
#   ./install.sh shell     shell seul, même si Claude Code est présent
#   ./install.sh claude    shell + Claude Code, sans rien demander
set -euo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DEST="$HOME/.claude"

has_tty() { [ -r /dev/tty ] && { true </dev/tty; } 2>/dev/null; }

name_pet() {  # demande le nom du chat et l'enregistre dans l'état (créé si besoin)
    local cur name=""
    cur=$(OSHI_STATE="${OSHI_STATE:-}" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import statusline_pet as p; print(p._load()["name"])' "$REPO")
    if has_tty; then
        read -r -p "Nom du chat [$cur] : " name </dev/tty || name=""
    fi
    name=$(printf '%s' "${name:-$cur}" | tr -d '\n' | cut -c1-20)
    OSHI_STATE="${OSHI_STATE:-}" python3 - "$REPO" "$name" <<'PY'
import sys, time
sys.path.insert(0, sys.argv[1])
import statusline_pet as p
with p._Locked():
    s = p._load()
    s["name"] = sys.argv[2].strip() or s["name"]
    p._save(s, time.time())
print(f"chat    {s['name']} ({p.STATE})")
PY
}

choose_skin() {  # propose les sets de dessins ; Entrée = garder le set actuel
    local choice="" cur
    has_tty || return 0
    cur=$(OSHI_STATE="${OSHI_STATE:-}" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import statusline_pet as p; print(p._load().get("skin") or p.DEFAULT_SKIN)' "$REPO")
    echo "Sets de dessins (Chaton → Gros chat) :"
    OSHI_STATE="${OSHI_STATE:-}" python3 "$REPO/statusline_pet.py" skin
    while :; do
        read -r -p "Set de dessins, nom ou numéro [$cur] : " choice </dev/tty || choice=""
        OSHI_STATE="${OSHI_STATE:-}" python3 "$REPO/statusline_pet.py" skin "${choice:-$cur}" && break
    done
    echo "(à changer plus tard : oshi skin [nom] dans le shell, ou python3 $REPO/statusline_pet.py skin [nom])"
}

add_rc() {  # add_rc <chemin de oshi.sh> : propose de le charger au démarrage de chaque shell
    local script=$1 rc sh ans default ok=""
    local login
    login=$(basename "${SHELL:-}")
    for sh in bash zsh; do
        rc="$HOME/.${sh}rc"
        # Les rc existants, plus celui du shell par défaut même s'il n'existe pas encore
        [ -f "$rc" ] || [ "$login" = "$sh" ] || continue
        if [ -f "$rc" ] && grep -q "oshi\.sh" "$rc"; then
            echo "rc      $rc : Oshi y est déjà"; ok=1; continue
        fi
        ans=""
        if [ "$login" = "$sh" ]; then default=o; else default=n; fi
        if has_tty; then
            if [ "$default" = o ]; then
                read -r -p "Démarrer Oshi avec chaque session $sh (ajout dans $rc) ? [O/n] " ans </dev/tty || ans=""
            else
                read -r -p "Démarrer Oshi avec chaque session $sh (ajout dans $rc) ? [o/N] " ans </dev/tty || ans=""
            fi
        else
            ans=n  # sans terminal, on ne touche à aucun rc
        fi
        case "${ans:-$default}" in
            [oOyY]*)
                local bak=""
                [ -f "$rc" ] && cp "$rc" "$rc.oshi.bak" && bak=" (sauvegarde : $rc.oshi.bak)"
                printf '\n# Oshi, le chat tamagotchi (ajouté par %s/install.sh)\n[ -f "%s" ] && source "%s"\n' \
                    "$REPO" "$script" "$script" >>"$rc"
                echo "rc      $rc : ajouté$bak"; ok=1 ;;
            *) echo "rc      $rc : non modifié" ;;
        esac
    done
    if [ -z "$ok" ]; then
        echo "Pour le lancer à la main ou l'ajouter plus tard à ton rc :"
        echo "    source $script"
    fi
}

name_pet
choose_skin

add_rc "$REPO/oshi.sh"
echo "état    ${OSHI_STATE:-${XDG_STATE_HOME:-~/.local/state}/oshi/pet.json} (exporte OSHI_STATE avant le source pour en changer)"

# --- Claude Code (facultatif) ---
want_claude() {
    case "${1:-}" in
        shell) return 1 ;;
        claude) return 0 ;;
    esac
    command -v claude >/dev/null 2>&1 || [ -d "$DEST" ] || return 1
    local ans=""
    if has_tty; then
        read -r -p "Claude Code détecté : ajouter Oshi à sa status line et la commande /feed ? [O/n] " ans </dev/tty || ans=""
    fi
    case "${ans:-o}" in [oOyY]*) return 0 ;; *) return 1 ;; esac
}
if ! want_claude "${1:-}"; then
    exit 0
fi

link() {  # link <fichier du dépôt> <destination>
    local src="$REPO/$1" dst="$DEST/$2"
    mkdir -p "$(dirname "$dst")"
    if [ -L "$dst" ] && [ "$(readlink "$dst")" = "$src" ]; then
        echo "ok      $dst"; return
    fi
    if [ -e "$dst" ] || [ -L "$dst" ]; then
        mv "$dst" "$dst.bak"; echo "backup  $dst.bak"
    fi
    ln -s "$src" "$dst"; echo "lié     $dst -> $src"
}

link statusline_pet.py        statusline_pet.py
link oshi_statusline.py       oshi_statusline.py
link .claude/commands/feed.md commands/feed.md
link .claude/commands/skin.md commands/skin.md
link .claude/hooks/feed-local.py hooks/feed-local.py
link .claude/hooks/prompt-timer.py hooks/prompt-timer.py

cat <<MSG

Reste à faire à la main si ce n'est pas déjà le cas, dans $DEST/settings.json :
  - status line (si tu n'en as pas déjà une qui importe statusline_pet) :
      "statusLine": {"type": "command", "command": "python3 \$HOME/.claude/oshi_statusline.py", "refreshInterval": 1}
  - /feed et /skin sans appel au modèle, et Oshi qui s'impatiente quand un prompt traîne (hooks) :
      "hooks": {
        "UserPromptSubmit": [{"hooks": [
          {"type": "command", "command": "python3 \$HOME/.claude/hooks/feed-local.py", "timeout": 10},
          {"type": "command", "command": "python3 \$HOME/.claude/hooks/prompt-timer.py", "timeout": 10}]}],
        "Stop": [{"hooks": [
          {"type": "command", "command": "python3 \$HOME/.claude/hooks/prompt-timer.py", "timeout": 10}]}]}
MSG
