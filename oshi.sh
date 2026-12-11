# Oshi, le chat tamagotchi, dans un shell classique (bash ou zsh).
#
# Installation : ajoute à la fin de ~/.bashrc (ou ~/.zshrc) :
#     source ~/.claude/oshi.sh
#
# Oshi s'affiche sur une ligne au-dessus de chaque prompt et grandit avec les
# commandes que tu lances.
#   feed [friandise]   le nourrir (« feed aide » : secrets découverts + indices)
#   oshi off | on      le cacher / le réafficher
#
# Variables optionnelles (avant le source) :
#   OSHI_STATE   fichier d'état (défaut : ~/.claude/state/pet.json, partagé avec la status line)
#   OSHI_PY      chemin de oshi_shell.py (défaut : à côté de ce fichier)

case $- in *i*) ;; *) return 0 2>/dev/null ;; esac  # shells interactifs seulement

if [ -n "$BASH_VERSION" ]; then
    _OSHI_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
elif [ -n "$ZSH_VERSION" ]; then
    _OSHI_DIR=${${(%):-%x}:A:h}
fi
OSHI_PY=${OSHI_PY:-$_OSHI_DIR/oshi_shell.py}
_OSHI_ON=1
_OSHI_OK=0
_OSHI_FAIL=0
_OSHI_START=$(date +%s)
_OSHI_SID="$$-$_OSHI_START"

feed() { python3 "$OSHI_PY" feed "$*" >/dev/null; [ "$_OSHI_ON" = 1 ] || python3 -c 'import json,os,sys;f=os.path.expanduser(os.environ.get("OSHI_STATE") or "~/.claude/state/pet.json");print(json.load(open(f))["bubble"]["txt"])' 2>/dev/null; }

oshi() {
    case "$1" in
        off) _OSHI_ON=0 ;;
        on|"") _OSHI_ON=1 ;;
        *) echo "usage : oshi [on|off] — feed [friandise|aide]" ;;
    esac
}

_oshi_draw() {
    [ "$_OSHI_ON" = 1 ] || return 0
    python3 "$OSHI_PY" prompt "$_OSHI_SID" "$_OSHI_OK" "$_OSHI_FAIL" "$_OSHI_START" "${COLUMNS:-80}" 2>/dev/null
}

if [ -n "$BASH_VERSION" ]; then
    _OSHI_HIST=$(HISTTIMEFORMAT= history 1 | awk '{print $1}')
    _oshi_prompt() {
        local st=$? n
        # Une entrée d'historique nouvelle = une vraie commande (pas un simple Entrée)
        n=$(HISTTIMEFORMAT= history 1 | awk '{print $1}')
        if [ -n "$n" ] && [ "$n" != "$_OSHI_HIST" ]; then
            _OSHI_HIST=$n
            if [ "$st" = 0 ] || [ "$st" = 130 ]; then _OSHI_OK=$((_OSHI_OK + 1)); else _OSHI_FAIL=$((_OSHI_FAIL + 1)); fi
        fi
        _oshi_draw
        return $st
    }
    case ";${PROMPT_COMMAND[*]};" in
        *";_oshi_prompt;"*) ;;
        *) PROMPT_COMMAND="_oshi_prompt${PROMPT_COMMAND:+;$PROMPT_COMMAND}" ;;
    esac
elif [ -n "$ZSH_VERSION" ]; then
    _OSHI_RAN=0
    _oshi_preexec() { _OSHI_RAN=1; }
    _oshi_precmd() {
        local st=$?
        if [ "$_OSHI_RAN" = 1 ]; then
            _OSHI_RAN=0
            if [ "$st" = 0 ] || [ "$st" = 130 ]; then _OSHI_OK=$((_OSHI_OK + 1)); else _OSHI_FAIL=$((_OSHI_FAIL + 1)); fi
        fi
        _oshi_draw
    }
    autoload -Uz add-zsh-hook
    add-zsh-hook preexec _oshi_preexec
    add-zsh-hook precmd _oshi_precmd
fi
