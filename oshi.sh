# Oshi, le chat tamagotchi, dans un shell classique (bash ou zsh).
#
# Installation : ajoute à la fin de ~/.bashrc (ou ~/.zshrc) :
#     source ~/oshi/oshi.sh
#
# Oshi vit en permanence sur la dernière ligne du terminal (animé, chaque seconde)
# et grandit avec les commandes que tu lances. Il se fige pendant qu'une commande
# tourne (pour ne pas abîmer vim, less, htop…) et reprend vie au prompt.
#   feed [friandise]   le nourrir (« feed aide » : secrets découverts + indices)
#   oshi off | on      le cacher / le réafficher
#   oshi skin [nom]    liste les sets de dessins, ou en choisit un
#
# Variables optionnelles (avant le source) :
#   OSHI_STATE   fichier d'état (défaut : ~/.claude/state/pet.json, partagé avec la status line)
#   OSHI_MODE    tmux (défaut dans tmux) : ligne en plus dans la barre d'état tmux, un seul
#                  Oshi pour tout le serveur, animé même pendant les commandes
#                live (défaut hors tmux) : dernière ligne du terminal, animé
#                prompt : une ligne au-dessus de chaque prompt, sans processus de fond
#   OSHI_PY      chemin de oshi_shell.py (défaut : à côté de ce fichier)

case $- in *i*) ;; *) return 0 2>/dev/null ;; esac  # shells interactifs seulement

if [ -n "$BASH_VERSION" ]; then
    _OSHI_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
elif [ -n "$ZSH_VERSION" ]; then
    _OSHI_DIR=${${(%):-%x}:A:h}
fi
OSHI_PY=${OSHI_PY:-$_OSHI_DIR/oshi_shell.py}
if [ -z "$OSHI_MODE" ]; then
    if [ -n "$TMUX" ]; then OSHI_MODE=tmux; else OSHI_MODE=live; fi
fi
_OSHI_ON=1
_OSHI_OK=0
_OSHI_FAIL=0
_OSHI_START=$(date +%s)
_OSHI_SID="$$-$_OSHI_START"
_OSHI_PID=
_OSHI_LINES=
_OSHI_COUNTS="${XDG_RUNTIME_DIR:-/tmp}/oshi-$(id -u)-$_OSHI_SID"
# Le mode live a besoin d'un vrai terminal
if [ "$OSHI_MODE" = tmux ]; then
    # Il faut un tmux >= 2.9 (status-format) ; sinon, dernière ligne du pane
    case "$(tmux -V 2>/dev/null)" in
        "tmux "[3-9]*|"tmux "[1-9][0-9]*|"tmux 2.9"*) ;;
        *) OSHI_MODE=live ;;
    esac
    [ -n "$TMUX" ] || OSHI_MODE=live
fi
if [ "$OSHI_MODE" = live ]; then
    case "$TERM" in dumb|"") OSHI_MODE=prompt ;; esac
    tty -s 2>/dev/null || OSHI_MODE=prompt
fi

feed() {
    python3 "$OSHI_PY" feed "$*" >/dev/null
    # Caché : la réaction s'affiche ici, sinon dans la bulle d'Oshi
    [ "$_OSHI_ON" = 1 ] || python3 -c 'import json,os;f=os.path.expanduser(os.environ.get("OSHI_STATE") or "~/.claude/state/pet.json");print(json.load(open(f))["bubble"]["txt"])' 2>/dev/null
}

oshi() {
    case "$1" in
        off) _OSHI_ON=0; _oshi_stop; [ "$OSHI_MODE" = tmux ] && _oshi_tmux_off ;;
        on|"") _OSHI_ON=1; _OSHI_LINES=; [ "$OSHI_MODE" = tmux ] && _oshi_tmux_on ;;
        skin) shift; python3 "$OSHI_PY" skin "$*" ;;
        *) echo "usage : oshi [on|off|skin [nom]] — feed [friandise|aide]" ;;
    esac
}

# --- Mode prompt : une ligne au-dessus du prompt ---
_oshi_draw() {
    python3 "$OSHI_PY" prompt "$_OSHI_SID" "$_OSHI_OK" "$_OSHI_FAIL" "$_OSHI_START" "${COLUMNS:-80}" 2>/dev/null
}

# --- Mode live : processus de fond qui dessine sur la dernière ligne ---
_oshi_start() {
    [ -n "$_OSHI_PID" ] && kill -0 "$_OSHI_PID" 2>/dev/null && return 0
    local t
    t=$(tty 2>/dev/null) || return 0
    if [ -n "$ZSH_VERSION" ]; then
        eval 'python3 "$OSHI_PY" live "$_OSHI_SID" $$ "$t" "$_OSHI_START" "$_OSHI_COUNTS" </dev/null >/dev/null 2>&1 &!'
        _OSHI_PID=$!
    else
        local m=
        case $- in *m*) m=1; set +m ;; esac  # pas de « [1] 1234 » à l'écran
        python3 "$OSHI_PY" live "$_OSHI_SID" $$ "$t" "$_OSHI_START" "$_OSHI_COUNTS" </dev/null >/dev/null 2>&1 &
        _OSHI_PID=$!
        disown 2>/dev/null
        [ -n "$m" ] && set -m
    fi
    _OSHI_LINES=
}

_oshi_stop() {
    if [ -n "$_OSHI_PID" ]; then
        kill "$_OSHI_PID" 2>/dev/null
        _OSHI_PID=
        # Rend la dernière ligne au terminal
        local l=${LINES:-$(tput lines 2>/dev/null || echo 24)}
        printf '\0337\033[r\033[%d;1H\033[2K\0338' "$l" >/dev/tty 2>/dev/null
    fi
    rm -f "$_OSHI_COUNTS"
}

_oshi_pause() { [ -n "$_OSHI_PID" ] && kill -USR1 "$_OSHI_PID" 2>/dev/null; }

_oshi_live() {
    local fresh=
    [ -n "$_OSHI_PID" ] && kill -0 "$_OSHI_PID" 2>/dev/null || fresh=1
    _oshi_start
    _oshi_save_counts
    local l=${LINES:-$(tput lines 2>/dev/null || echo 24)}
    if [ "$l" -ge 4 ]; then
        if [ "$l" != "$_OSHI_LINES" ]; then
            # Premier affichage ou redimensionnement : libère la dernière ligne si le curseur y est
            printf '\n\033[1A' >/dev/tty
            _OSHI_LINES=$l
        fi
        # (Re)réserve la dernière ligne : une commande (vim, reset…) a pu rendre tout l'écran
        printf '\0337\033[1;%dr\0338' $((l - 1)) >/dev/tty
    fi
    # Un démon tout juste lancé dessine déjà : pas de signal pendant son démarrage
    [ -n "$fresh" ] || kill -USR2 "$_OSHI_PID" 2>/dev/null
}

_oshi_save_counts() { printf '%s %s\n' "$_OSHI_OK" "$_OSHI_FAIL" >"$_OSHI_COUNTS"; }

# --- Mode tmux : une ligne en plus dans la barre d'état, partagée par tous les panes ---
_oshi_tmux_on() {
    local cmd prev idx
    cmd="python3 '$OSHI_PY' tmux '${XDG_RUNTIME_DIR:-/tmp}' #{client_width}"
    [ -n "$OSHI_STATE" ] && cmd="OSHI_STATE='$OSHI_STATE' $cmd"
    idx=$(tmux show -gqv @oshi_idx)
    if [ -z "$idx" ]; then
        # Garde la config d'origine pour « oshi off » ; Oshi prend la ligne d'après
        prev=$(tmux show -gv status 2>/dev/null)
        case "$prev" in off) idx=0 ;; on|"") idx=1 ;; *) idx=$prev ;; esac
        [ "$idx" -ge 5 ] 2>/dev/null && return 0  # déjà 5 lignes : pas de place
        tmux set -g @oshi_prev_status "${prev:-on}" \; \
             set -g @oshi_prev_interval "$(tmux show -gv status-interval 2>/dev/null)" \; \
             set -g @oshi_idx "$idx"
    fi
    if [ "$idx" = 0 ]; then
        tmux set -g status on
    else
        tmux set -g status $((idx + 1))
    fi
    tmux set -g status-interval 1 \; set -g "status-format[$idx]" "#[align=left]#($cmd)"
}

_oshi_tmux_off() {
    local idx
    idx=$(tmux show -gqv @oshi_idx)
    [ -n "$idx" ] || return 0
    tmux set -gu "status-format[$idx]" \; \
         set -g status "$(tmux show -gqv @oshi_prev_status)" \; \
         set -g status-interval "$(tmux show -gqv @oshi_prev_interval)" \; \
         set -gu @oshi_prev_status \; set -gu @oshi_prev_interval \; set -gu @oshi_idx
}

_oshi_count() {  # $1 = code retour de la dernière commande
    if [ "$1" = 0 ] || [ "$1" = 130 ]; then _OSHI_OK=$((_OSHI_OK + 1)); else _OSHI_FAIL=$((_OSHI_FAIL + 1)); fi
}

_oshi_show() {
    [ "$_OSHI_ON" = 1 ] || return 0
    case "$OSHI_MODE" in
        live) _oshi_live ;;
        tmux) _oshi_save_counts ;;  # tmux le redessine tout seul chaque seconde
        *) _oshi_draw ;;
    esac
}

if [ -n "$BASH_VERSION" ]; then
    _OSHI_HIST=$(HISTTIMEFORMAT= history 1 | awk '{print $1}')
    _oshi_prompt() {
        local st=$? n
        # Une entrée d'historique nouvelle = une vraie commande (pas un simple Entrée)
        n=$(HISTTIMEFORMAT= history 1 | awk '{print $1}')
        if [ -n "$n" ] && [ "$n" != "$_OSHI_HIST" ]; then
            _OSHI_HIST=$n
            _oshi_count "$st"
        fi
        _oshi_show
        return $st
    }
    case ";${PROMPT_COMMAND[*]};" in
        *";_oshi_prompt;"*) ;;
        *) PROMPT_COMMAND="_oshi_prompt${PROMPT_COMMAND:+;$PROMPT_COMMAND}" ;;
    esac
    # PS0 s'affiche juste avant l'exécution d'une commande (bash >= 4.4) : pause
    case "$PS0" in *_oshi_pause*) ;; *) PS0="${PS0}"'$(_oshi_pause)' ;; esac
    [ -z "$(trap -p EXIT)" ] && trap '_oshi_stop' EXIT
elif [ -n "$ZSH_VERSION" ]; then
    _OSHI_RAN=0
    _oshi_preexec() { _OSHI_RAN=1; _oshi_pause; }
    _oshi_precmd() {
        local st=$?
        if [ "$_OSHI_RAN" = 1 ]; then
            _OSHI_RAN=0
            _oshi_count "$st"
        fi
        _oshi_show
    }
    autoload -Uz add-zsh-hook
    add-zsh-hook preexec _oshi_preexec
    add-zsh-hook precmd _oshi_precmd
    add-zsh-hook zshexit _oshi_stop
fi

[ "$OSHI_MODE" = tmux ] && _oshi_tmux_on
