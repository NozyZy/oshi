<div align="center">

<img src="docs/oshi-header.png" alt="Oshi, le petit chat tamagotchi qui vit dans ton terminal" width="720">

**Un compagnon qui grandit pendant que tu codes, râle quand tu supprimes tout,
réclame à manger et t'engueule quand tu crames ton quota.**

Python 3 · zéro dépendance · bash / zsh / tmux · status line

[Installation](#installation) · [Usage](#usage) · [Sets de dessins](#sets-de-dessins) · [Dans le shell](#dans-le-shell) · [Réglages](#réglages-dans-statusline_petpy)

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
roulé en boule la nuit, et lâche une réplique de temps en temps. Six looks au choix,
de `ᓚ₍ ^•ω•^₎` à `🐾 🐾 😸` : voir [Sets de dessins](#sets-de-dessins).

Tant qu'il est dans l'œuf, il ne parle pas comme un chat : il couve, toque contre la
coquille, « absorbe » ce que tu lui donnes avec `/feed` (pas de secrets ni de caprices
avant l'éclosion), et ça craque de plus en plus en approchant de l'éclosion.

Une pastille rouge `●` devant son nom signale qu'une mise à jour d'Oshi attend sur `origin`
(`git pull` dans le dépôt) ; il le rappelle aussi de temps en temps dans sa bulle. Le dépôt
est vérifié en tâche de fond (`git fetch`) au plus toutes les 6 h (`UPDATE_EVERY`), et la
pastille disparaît dès le `git pull`.

Deux façons de l'héberger, qui partagent le même cœur et le même état :

| Hôte | Activité qui le fait grandir | Affichage | Nourrir |
|---|---|---|---|
| Status line de Claude Code (facultatif) | tokens générés, lignes modifiées | animé, rafraîchi chaque seconde | `/feed [friandise]` |
| Shell bash / zsh | commandes lancées (échecs = il râle) | dernière ligne du terminal, animé en continu | `feed [friandise]` |
| Shell dans tmux | commandes lancées dans tous les panes | ligne en plus dans la barre d'état tmux | `feed [friandise]` |

## Fichiers

- `statusline_pet.py` : le cœur (état, humeurs, sprites, réactions, `feed`, `render`).
- `oshi_statusline.py` : status line minimale qui n'affiche qu'Oshi.
- `.claude/commands/feed.md`, `.claude/commands/skin.md` : commandes `/feed` et `/skin`.
- `.claude/hooks/feed-local.py` : hook `UserPromptSubmit` qui traite `/feed` et `/skin` localement (zéro token).
- `.claude/hooks/prompt-timer.py` : hooks `UserPromptSubmit` et `Stop` qui notent le début et la fin
  de chaque prompt ; quand un prompt traîne, Oshi s'impatiente (7, 15, 30 puis 60 min).
- `oshi_shell.py` : adaptateur shell (traduit l'activité du shell pour le cœur).
- `oshi.sh` : à sourcer dans bash ou zsh ; définit `feed` et `oshi on|off|skin`, lance le dessin de fond.
- `desktop/` : mod pour l'app desktop de Claude Code (bandeau au-dessus du prompt, `/oshi`).
- `install.sh` : installe le shell, et la partie Claude Code si elle est présente (voir ci-dessous).

## Installation

Pas besoin de Claude Code : Oshi vit très bien dans un simple terminal.

```sh
./install.sh          # le shell, + Claude Code s'il est installé (il demande)
./install.sh shell    # le shell seul, même si Claude Code est installé
./install.sh claude   # le shell + Claude Code, sans rien demander
```

Le shell est installé directement depuis le dépôt (les rc chargent `…/oshi/oshi.sh`) et
son état vit dans `~/.local/state/oshi` : rien n'est créé dans `~/.claude`. La partie
Claude Code n'est proposée que si la commande `claude` ou le dossier `~/.claude` existe :
elle lie la status line et `/feed` dans `~/.claude` (sauvegarde en `.bak`), puis affiche
ce qu'il reste à ajouter dans `settings.json`.

Tous les modes demandent d'abord le nom du chat et son [set de dessins](#sets-de-dessins)
(Entrée = garder le choix actuel), puis, pour `~/.bashrc` et `~/.zshrc` (ceux qui existent, plus celui de ton shell par
défaut), s'il faut y ajouter Oshi pour qu'il démarre avec chaque session. Par défaut :
oui pour ton shell par défaut, non pour l'autre. Un rc qui le charge déjà n'est pas
retouché ; chaque rc modifié est sauvegardé en `.oshi.bak`. Sans terminal (script),
aucun rc n'est modifié.

Shell seul, sans rien installer : `source /chemin/vers/oshi/oshi.sh` dans `~/.bashrc` ou `~/.zshrc`.

### App desktop de Claude Code

L'app n'affiche pas de status line : `desktop/` est un mod qui montre Oshi dans un bandeau
au-dessus du prompt (même cœur, même état). Pour le charger dans toutes les sessions, ajoute
dans `~/.claude/settings.json` :

```json
"env": { "CLAUDE_CODE_PLUGIN_DIRS": "/chemin/vers/oshi/desktop" }
```

Puis change `REPO` en haut de `desktop/hooks/register.tsx` si le dépôt est ailleurs.
Il lance `python -X utf8` : Python 3 doit être dans le `PATH` sous ce nom.

## Usage

- `feed` / `/feed` : le nourrir. `feed pizza` : avec une friandise.
- `feed aide` : secrets déjà découverts et indices pour les autres.
- App desktop : `/feed` répond sans passer par le modèle ; `/oshi skin [set]` change de set.
- `oshi off` / `oshi on` (shell) : le cacher / le réafficher.
- `oshi skin` (shell) ou `/skin` (Claude Code) : liste les sets de dessins ; `oshi skin ascii` / `/skin ascii` : en change.

## Sets de dessins

Six looks au choix, tous de profil : ils regardent du côté où ils marchent, et se
retournent (queue, corps et trace de pas passent de l'autre côté) quand ils reviennent.

<p align="center">
  <img src="docs/oshi-skins.png" alt="La commande oshi skin : les six sets (kaomoji, moustaches, pattes, ascii, mignon, emoji), chacun du Chaton au Gros chat" width="800">
</p>

Chaque set a ses propres visages pour toutes les humeurs (ici au stade Matou) :

<p align="center">
  <img src="docs/oshi-skins-humeurs.png" alt="Les six sets dans six humeurs : content, au boulot, à fond, affamé, en rage, endormi" width="900">
</p>

| Set | Le principe |
|---|---|
| `kaomoji` (défaut) | le chat de profil d'origine, `ᓚ₍ ^•ω•^₎` |
| `moustaches` | les moustaches en avant, `ᓚ( ^•⩊•^)≼` |
| `pattes` | une patte tendue vers l'avant, `~( ^•ﻌ•^)ฅ` |
| `ascii` | ASCII pur : la tête en avant, le corps qui s'étoffe, `~((=^.^)>` |
| `mignon` | ASCII pur, tout mignon, `~( ^._.^)` |
| `emoji` | la tête change avec l'humeur (😸 😼 😹 😾 🙀 😿 😻…), la trace de ses pas avance à chaque pas, effets en emoji (💤 💻 💕) |

Les deux sets ASCII s'affichent partout, même avec une police qui ne connaît pas les
autres caractères. Le Chat légendaire garde le dessin du Gros chat, en gras et doré.

Les humeurs, les animations et les secrets marchent avec tous les sets. Le choix se
fait à l'installation, puis à tout moment :

```sh
oshi skin                                   # shell : liste (le set actuel est marqué *)
oshi skin emoji                             # shell : par nom… ou par numéro (oshi skin 6)
/skin ascii                                 # Claude Code : même chose (traité en local, zéro token)
python3 ~/.claude/statusline_pet.py skin    # status line seule (installation complète)
```

ou en changeant `"skin"` dans le fichier d'état. Pour ajouter un set : `SKINS` dans
`statusline_pet.py`.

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
`~/.local/state/oshi/pet.json` par défaut (ou `$XDG_STATE_HOME/oshi/pet.json`), ou `$OSHI_STATE`.
On peut y changer `"name"` et `"skin"`. Rien n'est jamais créé dans `~/.claude` en shell seul :
seule l'installation complète y lie les fichiers de la status line et de `/feed`. Un ancien
état `~/.claude/state/pet.json` est repris tout seul (il est relu tant que le nouveau
fichier n'existe pas, puis le premier enregistrement le recopie au nouvel endroit).
Avec un `OSHI_STATE` différent, on obtient un chat séparé.

## Réglages (dans `statusline_pet.py`)

- `FOOD_DECAY_S` : vitesse à laquelle il a faim (1 cœur toutes les 2 h).
- `RANDOM_RATE`, `FEED_RANDOM` : imprévus au repas (1 sur 6).
- `DISLIKE_RATE`, `FEED_DISLIKE` : il boude la gamelle (1 sur 8).
- `JACKPOT_RATE` : croquette dorée (1 sur 50).
- `SPECIALS` : réactions secrètes.
- `SKINS`, `DEFAULT_SKIN` : sets de dessins.
- `DAILY_XP`, `STAGES` : plafond quotidien et paliers d'évolution.
- `EGG_SAYS`, `EGG_FEED`, `EGG_ACTS` : répliques de l'œuf et ses réactions à `/feed`.
- `UPDATE_EVERY` : intervalle de vérification des mises à jour (6 h).
