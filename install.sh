#!/usr/bin/env bash
# Installe Oshi en liant les fichiers du dépôt dans ~/.claude (le dépôt devient la source).
# Il demande le nom du chat et son set de dessins. Les fichiers existants sont sauvegardés
# en .bak. settings.json n'est pas modifié ; pour les rc (~/.bashrc, ~/.zshrc), il demande
# s'il faut y ajouter Oshi au démarrage.
#
#   ./install.sh           status line + /feed + shell
#   ./install.sh shell     shell seul (rien n'est lié dans ~/.claude)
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

if [ "${1:-}" = shell ]; then
    add_rc "$REPO/oshi.sh"
    echo "(état : ~/.claude/state/pet.json, ou exporte OSHI_STATE avant le source)"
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
link oshi_shell.py            oshi_shell.py
link oshi.sh                  oshi.sh
link .claude/commands/feed.md commands/feed.md
link .claude/hooks/feed-local.py hooks/feed-local.py
add_rc "$DEST/oshi.sh"

cat <<MSG

Reste à faire à la main si ce n'est pas déjà le cas, dans $DEST/settings.json :
  - status line (si tu n'en as pas déjà une qui importe statusline_pet) :
      "statusLine": {"type": "command", "command": "python3 \$HOME/.claude/oshi_statusline.py", "refreshInterval": 1}
  - /feed sans appel au modèle (hook UserPromptSubmit) :
      "hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command",
        "command": "python3 \$HOME/.claude/hooks/feed-local.py", "timeout": 10}]}]}
MSG
