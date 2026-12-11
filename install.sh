#!/usr/bin/env bash
# Installe Oshi en liant les fichiers du dépôt dans ~/.claude (le dépôt devient la source).
# Les fichiers existants sont sauvegardés en .bak. settings.json et les rc ne sont pas modifiés.
#
#   ./install.sh           status line + /feed + shell
#   ./install.sh shell     shell seul (rien n'est lié, affiche juste la ligne à ajouter)
set -euo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DEST="$HOME/.claude"

name_pet() {  # demande le nom du chat et l'enregistre dans l'état (créé si besoin)
    local cur name
    cur=$(OSHI_STATE="${OSHI_STATE:-}" python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import statusline_pet as p; print(p._load()["name"])' "$REPO")
    if [ -r /dev/tty ] && { true </dev/tty; } 2>/dev/null; then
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

name_pet

if [ "${1:-}" = shell ]; then
    echo "Ajoute à ~/.bashrc ou ~/.zshrc :"
    echo "    source $REPO/oshi.sh"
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

cat <<MSG

Reste à faire à la main si ce n'est pas déjà le cas, dans $DEST/settings.json :
  - status line (si tu n'en as pas déjà une qui importe statusline_pet) :
      "statusLine": {"type": "command", "command": "python3 \$HOME/.claude/oshi_statusline.py", "refreshInterval": 1}
  - /feed sans appel au modèle (hook UserPromptSubmit) :
      "hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command",
        "command": "python3 \$HOME/.claude/hooks/feed-local.py", "timeout": 10}]}]}
Et pour le shell, dans ~/.bashrc ou ~/.zshrc :
      source ~/.claude/oshi.sh
MSG
