<div align="center">

<img src="docs/oshi-header.png" alt="Oshi, le petit chat tamagotchi qui vit dans ton terminal" width="720">

**Un compagnon qui grandit pendant que tu codes, râle quand tu supprimes tout,
réclame à manger et t'engueule quand tu crames ton quota.**

Python 3 · zéro dépendance · bash / zsh / tmux · status line

[Installation](#installation) · [Usage](#usage) · [Dans le shell](#dans-le-shell) · [Réglages](#réglages-dans-statusline_petpy)

</div>

# Oshi

Petit chat façon tamagotchi qui vit dans ton terminal. Il grandit avec ton
activité, a faim avec le temps, change d'humeur, et réagit à ce que tu lui donnes
à manger (avec des réactions secrètes à découvrir, des imprévus et des caprices).

<p align="center">
  <img src="docs/oshi-preview.png" alt="Oshi à différents stades et humeurs : chaton content, minou au boulot, matou à fond, gros chat affamé, chat légendaire furieux" width="900">
</p>

Œuf, Chaton, Minou, Matou, Gros chat, puis Chat légendaire : il évolue en
quelques mois d'activité. Il se balade, cligne des yeux, lève la patte, dort
roulé en boule la nuit, et lâche une réplique de temps en temps.

Deux façons de l'héberger, qui partagent le même cœur et le même état :

| Hôte | Activité qui le fait grandir | Affichage | Nourrir |
|---|---|---|---|
| Status line (`~/.claude`) | tokens générés, lignes modifiées | animé, rafraîchi chaque seconde | `/feed [friandise]` |
| Shell bash / zsh | commandes lancées (échecs = il râle) | dernière ligne du terminal, animé en continu | `feed [friandise]` |
| Shell dans tmux | commandes lancées dans tous les panes | ligne en plus dans la barre d'état tmux | `feed [friandise]` |

## Fichiers

- `statusline_pet.py` : le cœur (état, humeurs, sprites, réactions, `feed`, `render`).
- `oshi_statusline.py` : status line minimale qui n'affiche qu'Oshi.
- `.claude/commands/feed.md` : commande `/feed`.
- `.claude/hooks/feed-local.py` : hook `UserPromptSubmit` qui traite `/feed` localement (zéro token).
- `oshi_shell.py` : adaptateur shell (traduit l'activité du shell pour le cœur).
- `oshi.sh` : à sourcer dans bash ou zsh ; définit `feed` et `oshi on|off`, lance le dessin de fond.
- `install.sh` : lie les fichiers dans `~/.claude` (sauvegarde en `.bak`).

## Installation

```sh
./install.sh          # tout, puis suivre les instructions affichées (settings.json, rc)
./install.sh shell    # shell seul : affiche la ligne `source …/oshi.sh` à ajouter
```

Les deux modes demandent d'abord le nom du chat (Entrée = garder le nom actuel),
puis, pour `~/.bashrc` et `~/.zshrc` (ceux qui existent, plus celui de ton shell par
défaut), s'il faut y ajouter Oshi pour qu'il démarre avec chaque session. Par défaut :
oui pour ton shell par défaut, non pour l'autre. Un rc qui le charge déjà n'est pas
retouché ; chaque rc modifié est sauvegardé en `.oshi.bak`. Sans terminal (script),
aucun rc n'est modifié.

Shell seul, sans rien installer : `source /chemin/vers/oshi/oshi.sh` dans `~/.bashrc` ou `~/.zshrc`.

## Usage

- `feed` / `/feed` : le nourrir. `feed pizza` : avec une friandise.
- `feed aide` : secrets déjà découverts et indices pour les autres.
- `oshi off` / `oshi on` (shell) : le cacher / le réafficher.

## Dans le shell

Par défaut (`OSHI_MODE=live`), Oshi vit sur la dernière ligne du terminal, réservée
pour lui (le texte défile au-dessus). Un petit processus par shell le redessine
chaque seconde, et s'arrête tout seul quand le shell se ferme. Pendant qu'une
commande tourne, il se fige pour ne pas abîmer les applis plein écran (vim, less,
htop…), puis reprend au prompt suivant. Après un redimensionnement, la ligne se
recale au prompt suivant (Ctrl+L si besoin).

### Dans tmux

Détecté tout seul (`$TMUX`, tmux >= 2.9) : Oshi s'installe sur une ligne en plus de
la barre d'état tmux (`status 2`, `status-format[1]`, `status-interval 1`), sans
toucher à la ligne existante. Un seul Oshi pour tout le serveur : il additionne les
commandes de tous les panes et reste animé même pendant une commande (vim, make…).
`oshi off` remet la configuration tmux d'origine (pour tous les panes) ; `oshi on`
le réinstalle. Pour garder la dernière ligne de chaque pane : `OSHI_MODE=live`.

`OSHI_MODE=prompt` (avant le `source`) : une ligne au-dessus de chaque prompt,
sans processus de fond (utilisé d'office si le terminal n'en est pas un vrai).

## État

Un seul fichier JSON, partagé par toutes les sessions et les deux hôtes :
`~/.claude/state/pet.json` par défaut, ou `$OSHI_STATE`. On peut y changer `"name"`.
Avec un `OSHI_STATE` différent, on obtient un chat séparé.

## Réglages (dans `statusline_pet.py`)

- `FOOD_DECAY_S` : vitesse à laquelle il a faim (1 cœur toutes les 2 h).
- `RANDOM_RATE`, `FEED_RANDOM` : imprévus au repas (1 sur 6).
- `DISLIKE_RATE`, `FEED_DISLIKE` : il boude la gamelle (1 sur 8).
- `JACKPOT_RATE` : croquette dorée (1 sur 50).
- `SPECIALS` : réactions secrètes.
- `DAILY_XP`, `STAGES` : plafond quotidien et paliers d'évolution.
