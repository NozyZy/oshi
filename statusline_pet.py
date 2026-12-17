"""Oshi, petit compagnon façon tamagotchi pour la status line.

- Il grandit avec ton activité (tokens générés, lignes modifiées).
- Son humeur suit ton activité : frénétique quand tu enchaînes, concentré quand
  tu bosses, s'ennuie quand tu ne fais rien, râle quand tu supprimes plus que tu
  n'écris, s'inquiète du budget ou de la durée de la session, stresse quand le
  contexte est presque plein, dort la nuit, et t'engueule quand ton quota 5h/7j
  dépasse 80 % (crise de nerfs à 95 %).
- Quand un prompt traîne, il s'impatiente par paliers (7, 15, 30 puis 60 min) :
  voir PROMPT_STEPS (hook prompt-timer.py, début et fin de chaque prompt).
- Il a faim avec le temps (1 cœur toutes les 2 h) : nourris-le avec /feed.
  Trop de /feed d'affilée et il est gavé, voire malade. Parfois, par caprice, il boude la gamelle.
- Certains mots donnés à /feed déclenchent des réactions secrètes (caca, chien,
  bière, catnip, sudo, malware…) avec une humeur dédiée : voir SPECIALS.
  /feed aide affiche celles déjà découvertes et un indice pour les autres.

Usage CLI : python3 statusline_pet.py feed [friandise | aide]
            python3 statusline_pet.py update-check [local]   (pastille de mise à jour, lancé en tâche de fond)
            python3 statusline_pet.py prompt start|stop SESSION_ID   (appelé par le hook prompt-timer.py)
            python3 statusline_pet.py skin [nom | numéro]   (sets de dessins : voir SKINS)
État persistant : ~/.local/state/oshi/pet.json (ou $XDG_STATE_HOME/oshi/pet.json, ou $OSHI_STATE) ;
tu peux y changer "name" et "skin".
Portage bash/zsh (hors status line) : voir oshi_shell.py et oshi.sh.
"""
import json
import os
import sys
import time
from datetime import datetime  # déjà importé par statusline.py : gratuit

# Perf : appelé chaque seconde. Pas de `random` ni de `contextlib` au chargement,
# lecture de l'état sans verrou (écritures atomiques via os.replace), verrou et
# écriture seulement quand il y a quelque chose à enregistrer, au plus toutes les
# SAVE_EVERY secondes (l'XP n'est jamais perdue : elle est calculée à partir des
# totaux cumulés de la session, donc un enregistrement différé rattrape tout).
SAVE_EVERY = 5

# Rien dans ~/.claude : en shell seul, Oshi n'a aucun rapport avec Claude Code.
STATE = os.path.expanduser(os.environ.get("OSHI_STATE") or os.path.join(
    os.environ.get("XDG_STATE_HOME") or "~/.local/state", "oshi", "pet.json"))
# Ancien emplacement, relu tant que le nouveau n'existe pas (le premier enregistrement migre)
LEGACY_STATE = None if os.environ.get("OSHI_STATE") else os.path.expanduser("~/.claude/state/pet.json")

RST, DIM = "\x1b[0m", "\x1b[38;5;240m"
PINK, RED, YEL, CYAN, GRN = "\x1b[38;5;218m", "\x1b[38;5;167m", "\x1b[38;5;179m", "\x1b[38;5;117m", "\x1b[38;5;114m"

NAMES = ["Oshi"]

FOOD_MAX = 5.0
FOOD_DECAY_S = 2 * 3600  # 1 cœur perdu toutes les 2 h
FEED_AMOUNT = 2.0

# (xp minimum, nom du stade, couleur) ; le dessin de chaque stade vient du set choisi (SKINS)
STAGES = [
    (0, "Œuf", "\x1b[38;5;230m"),
    (1500, "Chaton", "\x1b[38;5;225m"),
    (9000, "Minou", "\x1b[38;5;223m"),
    (24000, "Matou", "\x1b[38;5;189m"),
    (75000, "Gros chat", "\x1b[38;5;216m"),
    (210000, "Chat légendaire", "\x1b[1;38;5;220m"),
]
# Croissance lente : au plus DAILY_XP par jour (≈ une grosse journée de travail),
# donc au minimum 1,5 j pour éclore, 9 j Minou, 24 j Matou, ~2,5 mois Gros chat, ~7 mois Légende.
DAILY_XP = 1000

# Sets de dessins, au choix : clé "skin" de l'état (oshi skin / statusline_pet.py skin).
# Tous sont de profil : ils regardent du côté où ils marchent.
# bodies : un dessin par stade après l'œuf (Chaton → Légendaire) :
#   (arrière, tête vers la droite[, tête vers la gauche]). L'arrière (queue, corps…) est
#   derrière la tête ; quand il revient vers la gauche, il passe de l'autre côté, retourné
#   via mirror. Sans tête vers la gauche, la même tête sert dans les deux sens.
#   Dans la tête : {l}{m}{r} = yeux/bouche (FACES), {e} = tête emoji selon l'humeur (EMOJI_FACES).
# gaze : contour du visage, qui se colle du côté où il regarde (None = pas de regard).
# wave / point : (patte levée à droite, la même à gauche). sleep : endormi (il ne bouge pas).
# faces : remplacements de caractères appliqués aux yeux et à la bouche.
# trail : l'arrière est une trace de pas, décalée d'un cran à chaque pas.
# fx : effets propres au set, à la place de ceux de FX pour ces humeurs.
_ASCII_FACES = {
    "ᵔ": "^", "ò": ">", "ó": "<", "Ò": ">", "Ó": "<", "ω": ".", "д": "n", "Д": "O",
    "ᵕ": "-", "¬": "-", "ᗒ": ">", "ᗕ": "<", "ಠ": "o", "■": "#", "ᴗ": "u", "ᓀ": "<", "ᓂ": ">",
    "‸": "-", "ᗜ": "D", "♥": "*", "º": "o", "✧": "*", "ಥ": "T", "ʘ": "O",
}
SKINS = {
    "kaomoji": {
        "desc": "le chat de profil d'origine",
        "bodies": [("", "₍^{l}{m}{r}^₎"), ("ᓚ", "₍^{l}{m}{r}^₎"), ("ᓚ", "₍ ^{l}{m}{r}^ ₎"),
                   ("ᓚ", "₍ =^{l}{m}{r}^= ₎"), ("ᓚ", "₍ =^{l}{m}{r}^= ₎")],
        "gaze": ("₍", "₎"), "mirror": {"ᓚ": "ᓗ"},
        "wave": ("ﾉ", "\\"), "point": ("σ", "σ"), "sleep": "ᓚᘏᗢ",
    },
    "moustaches": {
        "desc": "les moustaches en avant, ᓚ( ^•⩊•^)≼",
        "bodies": [("", "(^{l}{m}{r}^)≼", "≽(^{l}{m}{r}^)"),
                   ("ᓚ", "(^{l}{m}{r}^)≼", "≽(^{l}{m}{r}^)"),
                   ("ᓚ", "( ^{l}{m}{r}^ )≼", "≽( ^{l}{m}{r}^ )"),
                   ("ᓚ", "( =^{l}{m}{r}^= )≼", "≽( =^{l}{m}{r}^= )"),
                   ("ᓚ", "( =^{l}{m}{r}^= )≼", "≽( =^{l}{m}{r}^= )")],
        "gaze": ("(", ")"), "mirror": {"ᓚ": "ᓗ"},
        "wave": ("ﾉ", "\\"), "point": ("σ", "σ"), "sleep": "ᓚ(-⩊-)≼",
        "faces": str.maketrans({"ω": "⩊"}),
    },
    "pattes": {
        "desc": "une patte tendue vers l'avant, ~( ^•ﻌ•^)ฅ",
        "bodies": [("", "(^{l}{m}{r}^)ฅ", "ฅ(^{l}{m}{r}^)"),
                   ("~", "(^{l}{m}{r}^)ฅ", "ฅ(^{l}{m}{r}^)"),
                   ("~", "( ^{l}{m}{r}^ )ฅ", "ฅ( ^{l}{m}{r}^ )"),
                   ("~~", "( =^{l}{m}{r}^= )ฅ", "ฅ( =^{l}{m}{r}^= )"),
                   ("~~", "( =^{l}{m}{r}^= )ฅ", "ฅ( =^{l}{m}{r}^= )")],
        "gaze": ("(", ")"), "mirror": {},
        "wave": ("", ""), "point": ("", ""), "sleep": "~(-ﻌ-)ฅ",
        "faces": str.maketrans({"ω": "ﻌ"}),
    },
    "ascii": {
        "desc": "ASCII pur : la tête en avant, le corps qui s'étoffe, ~((=^.^)>",
        "bodies": [("", "(={l}{m}{r})", "({l}{m}{r}=)"),
                   ("~", "(={l}{m}{r})", "({l}{m}{r}=)"),
                   ("~(", "(={l}{m}{r})>", "<({l}{m}{r}=)"),
                   ("~((", "(={l}{m}{r})>", "<({l}{m}{r}=)"),
                   ("~(((", "(={l}{m}{r})>", "<({l}{m}{r}=)")],
        "gaze": None, "mirror": {"(": ")"},
        "wave": ("/", "\\"), "point": ("o", "o"), "sleep": "~((=-.-)",
        "faces": str.maketrans(dict(_ASCII_FACES, **{"•": "^"})),
    },
    "mignon": {
        "desc": "ASCII pur, tout mignon : ~( ^._.^)",
        "bodies": [("", "(^{l}{m}{r}^)"), ("~", "(^{l}{m}{r}^)"), ("~(", "(^{l}{m}{r}^)"),
                   ("~((", "( ^{l}{m}{r}^ )"), ("~(((", "( ^{l}{m}{r}^ )")],
        "gaze": ("(", ")"), "mirror": {"(": ")"},
        "wave": ("/", "\\"), "point": ("o", "o"), "sleep": "~((^-_-^)",
        "faces": str.maketrans(dict(_ASCII_FACES, **{"•": ".", "ᵔ": ".", "ω": "_"})),
    },
    "emoji": {
        "desc": "une tête d'emoji qui change avec l'humeur, et la trace de ses pas",
        "bodies": [("", "{e}"), ("🐾 ", "{e}"), ("🐾 🐾 ", "{e}"), ("🐾 🐾 🐾 ", "{e}"),
                   ("✨🐾 🐾 🐾 ", "{e}")],
        "gaze": None, "mirror": {}, "trail": True,
        "wave": ("👋", "👋"), "point": ("👉", "👈"), "sleep": "😽",
        "fx": {"sleep": ["💤", " 💤", "💤", " "], "work": ["💻", " ", "💻", " "],
               "happy": ["💕", " ", "🎶", " "], "love": ["💕", "💖", "💕", " "]},
    },
}
DEFAULT_SKIN = "kaomoji"
# Set emoji : tête selon l'expression (FACES) ; absente = 😺
EMOJI_FACES = {
    "blink": "😽", "happy": "😸", "work": "😼", "hyper": "😹", "sleepy": "😽", "tired": "😿",
    "hungry": "😿", "starving": "😿", "stress": "🙀", "bored": "😼", "grumpy": "😾", "scold": "😾",
    "rage": "😾", "broke": "🙀", "eating": "😽", "full": "😹", "sick": "😿", "wow": "🙀",
    "disgust": "😾", "betrayed": "😾", "hacked": "🙀", "root": "😼", "jealous": "😾", "confused": "🙀",
    "play": "😹", "love": "😻", "drunk": "😹", "trip": "😻", "spicy": "🙀", "scared": "🙀",
    "wait": "😺", "impatient": "😾", "longwait": "😿", "eternal": "💀",
}


def _skin(s):
    return SKINS.get(s.get("skin") or "", SKINS[DEFAULT_SKIN])


TRACK = 8  # amplitude de la balade (colonnes)
FX_W = 5  # largeur max des effets à côté de la tête

FACES = {
    "normal": ("•", "ω", "•"),
    "blink": ("-", "ω", "-"),
    "happy": ("ᵔ", "ω", "ᵔ"),
    "work": ("ò", "ω", "ó"),
    "hyper": (">", "ω", "<"),
    "sleep": ("-", "ω", "-"),
    "sleepy": ("ᵕ", "_", "ᵕ"),
    "hungry": ("T", "ω", "T"),
    "starving": ("x", "o", "x"),
    "stress": ("O", "д", "O"),
    "bored": ("¬", "ω", "¬"),
    "grumpy": ("ò", "д", "ó"),
    "scold": ("ò", "Д", "ó"),
    "rage": ("Ò", "Д", "Ó"),
    "tired": ("u", "ω", "u"),
    "broke": ("$", "ω", "$"),
    "eating": ("ᵔ", "o", "ᵔ"),
    "full": ("@", "3", "@"),
    "sick": ("x", "~", "x"),
    "wow": ("O", "ω", "O"),
    # Prompt qui traîne (PROMPT_STEPS)
    "wait": ("•", "_", "•"),
    "impatient": ("¬", "_", "¬"),
    "longwait": ("ಠ", "_", "ಠ"),
    "eternal": ("ಥ", "_", "ಥ"),
    # Humeurs des réactions secrètes de /feed
    "disgust": ("ᗒ", "~", "ᗕ"),
    "betrayed": ("ಠ", "_", "ಠ"),
    "hacked": ("0", "ω", "1"),
    "root": ("■", "ᴗ", "■"),
    "jealous": ("ᓀ", "‸", "ᓂ"),
    "confused": ("•", "ω", "?"),
    "play": ("ᵔ", "ᗜ", "ᵔ"),
    "love": ("♥", "ω", "♥"),
    "drunk": ("º", "ᴗ", "@"),
    "trip": ("✧", "ω", "✧"),
    "spicy": ("ಥ", "Д", "ಥ"),
    "scared": ("ʘ", "o", "ʘ"),
}

SAYS = {
    "work": ["tap tap tap, regarde-moi bosser", "c'est moi qui fais tout ici en vrai",
             "ça compile ? ...feur", "t'as testé au moins ?", "Robots 1 - 0 Humain",
             "je code mieux que toi, tkt", "encore un bug ? c'est cela", "j'te facture la ligne, hein",
             "j'me nginx le reverse proxy", "je m'overflow le buffer", "jme reverse le pwn",
             "j'me balise l'html", "jme tcp le packet", "j'me schématise l'infra",
             "jme dns le domaine", "j'me chiffre les données", "j'me flag le challenge",
             "ton skill = e^(iπ) + 1", "MAIS C'ÉTAIT SÛR EN FAIT ! C'ÉTAIT SÛÛÛR !!",
             "bon collègue (pour l'instant)", "miaou. traduction : t'as oublié un test"],
    "hyper": ["GOtta GO fast !", "PLUS VITE PLUS VITE", "on est en feu là 🔥",
              "t'as bu combien de cafés ??", "WOUHOUUU LE RYTHME", "j'arrive plus à suivre mdr",
              "jm'overclock le gpu", "j'me cyber la night", "jme business le game",
              "je m'échelonne la matrice", "MIAOUUUU LA VITESSE"],
    "happy": ["quoi ? ...feur", "t'es là ? T'ES LÀ ?", "Poueth poueth !! 🐤",
              "regarde comme je suis pips", "c'est celui qui dit qui l'est",
              "j'ai vu ton dernier commit… mouais", "t'es accro avoue ?", "Larilà ~",
              "Duck you 🦆", "ratio", "ptdr t ki", "je vais être gentil pour une fois : t bo",
              "j'me pocket le monster", "jme qr le code", "miaou. ...feur", "*ronronne en hexadécimal*"],
    "normal": ["T'es là ? ", "pose une question andouille", "M'en fous", "je retiens…", "Plait-il ?",
               "tu veux quoi victime ?", "ok le bronze", "nul Michel, nul.",
               "eh oh... hein ! ça suffit là...", "*se lèche la patte*"],
    "bored": ["on s'emmerde ici, code un truc", "Balec, je fais la sieste", "t'as vraiment que ça à faire ?",
              "je compte les pixels…", "allô ? y'a quelqu'un ?", "t'es pas le couteau le plus aiguisé du tiroir",
              "t'es pas la truite la plus oxygénée du ruisseau", "t'es pas le castor le plus nécessaire au barrage",
              "Dumb ways to live -> toi", "t'es aussi productif qu'un cron désactivé",
              "*fait tomber un truc de ton bureau*", "arrête de respirer mon oxygène stp"],
    "grumpy": ["tu supprimes tout là, ça va ?", "Hop-là, ça dégage la racaille",
               "t'es en mode bulldozer ou quoi", "RIP le code de quelqu'un", "c'est pas gentil ça",
               "t'es pas le pingouin qui glisse le plus loin sur la banquise", "ESPÈCE DE NORMAND",
               "tartine ton code avec une huître", "jme bousille le bouseux", "*crache une boule de poils*"],
    "tired": ["ça fait des heures, pause café ?", "mes yeux saignent", "lève-toi, bouge, respire",
              "ça commence à faire long", "même moi j'ai besoin d'une pause",
              "même un 486 tiendrait pas ce rythme", "ta grosse tête là, elle chauffe",
              "un chat dort 16h/jour. toi ?"],
    "broke": ["t'as cramé {cost}, t'es riche ?", "{cost}… on va finir à la rue",
              "Paiement immédiat exigé.", "ton manager va adorer ({cost})",
              "Devis gratuit, facture salée.", "ratio + bitcoin wallet lost",
              "{cost} ? jme LUKS le portefeuille"],
    "hungry": ["j'ai faim… /feed ?", "tu viens un jour ???", "donne à manger, patate",
               "j'vais manger tes node_modules", "ALLEZ PICORE 🫴 (/feed)",
               "tu veux quoi victime ? ah si : ME NOURRIR", "jme croquette la gamelle… VIDE",
               "*miaule devant la gamelle*"],
    "starving": ["T'ES LÀ ??? J'AI FAIM", "allô ? ALLOOOOOO /feed", "je vais mourir et ce sera ta faute",
                 "Not today (☞ﾟヮﾟ)☞ …j'ai trop faim", "je grandis plus, j'ai trop faim",
                 "je dépose mes griffes sur ton front", "Escalope de tes morts… j'ai faim d'escalope"],
    "stress": ["c'est trop gros, ça va tout casser", "/compact ou je mords",
               "ma RAM pleure là", "ça commence à faire beaucoup non ?",
               "Roooooh ta mémoiiiiire", "(╯°□°）╯︵ ┻━┻", "j'me vide le cache, ça ira mieux",
               "t'es pas le contexte le plus léger du tiroir"],
    "scold": ["{pct} de ton quota {win} ?! t'es sérieux ?", "mollo sur les prompts, radin",
              "à ce rythme t'es à sec avant {reset}", "c'est pas gratuit tout ça, hein",
              "tu crois que les tokens poussent sur les arbres ?", "ça commence à faire beaucoup non ?",
              "réfléchis avant de prompter, pour une fois", "ratio (de ton quota)",
              "t'es pas le quota le mieux géré du tiroir", "MAIS C'ÉTAIT SÛR que t'allais tout cramer"],
    "rage": ["ARRÊTE DE PROMPTER !!!", "{pct} !!! T'AS TOUT CRAMÉ", "Roooooh ta gueuuuule, plus de tokens",
             "reset à {reset}, d'ici là TU TOUCHES À RIEN", "BRAVO TU SAIS COMPTER JUSQU'À {pct}",
             "va dehors, prends l'air, LÂCHE LE CLAVIER", "Try again. Noob. (ah bah non, quota)",
             "OH MAIS FERME-LA AVEC TES PROMPTS", "ESPÈCE DE NORMAND, PLUS DE TOKENS",
             "Duck you 🦆 et ton quota", "tg sale cramé de tokens"],
    "sleep": ["zzz… feur… zzz", "zzz… merge conflict… zzz", "*ronfle en binaire*",
              "touche pas, je dors", "zzz… t'es nul au P4… zzz", "zzz… j'me vide le cache… zzz",
              "zzz… ratio… zzz"],
    "sleepy": ["va dormir, t'es moche quand t'es fatigué", "encore là ?? t'as pas de vie",
               "*bâille sur ton code*", "minuit passé, ton code aussi va mal",
               "bonne nuit les petits (sauf toi)", "t'as tellement pas de vie que ton lit t'a oublié"],
    "eating": ["miam miam miam", "*crunch crunch*", "c'est bon ça, encore ?", "Qualité.",
               "jme croquette la gamelle", "*ronronne la bouche pleine*"],
    "full": ["j'ai plus faim, lâche l'affaire", "je vais exploser là", "*rot*", "T'es têtu comme une mule",
             "t'as tellement gavé la gamelle qu'elle a mal"],
    "sick": ["beurk… trop mangé", "je vais vomir sur ton terminal", "tu voulais me tuer ou quoi",
             "*crache une boule de poils sur ton clavier*"],
    "evolve": ["JE SUIS LIIIIIIBRE", "regarde comme je suis pips", "Stylé en sah",
               "Pas de quoi se vanter (si un peu)", "j'me Pokémon l'évolution", "ptdr t ki ? ah, moi en mieux"],
    "reunion": ["ah bah enfin, je t'attendais", "Tu viens un jour ??? ah si", "t'étais où ? EXCUSE-TOI",
                "il ghoste 2 semaines et revient comme une fleur", "*boude… 3 secondes* MIAOU"],
    "hatch": ["*crac* — salut le noob", "JE SUIS LIIIIIIBRE", "c'est toi mon papa ? 🤨", "miaou ? ...feur"],
}

# Répliques en plus : chat de dev, façon « le ptit bot » (taquin, goofy, jamais méchant)
for _k, _v in {
    "work": [
        "j'ai marché sur ton clavier, t'as rien vu",
        "ce commit c'est moi qui l'ai fait 😼",
        "un git push --force ? ...nan j'déconne",
        "c'est pas un bug, c'est une feature",
        "TODO: me nourrir",
        "t'as mis un console.log, je l'ai vu",
        "ça marche en local, ça suffit",
        "je review ta PR : miaou/10",
        "un point-virgule ? ...feur",
        "tu nommes tes variables comme un pied",
        "c'est quoi ce nom, data2_final_v3 ?",
        "pousse pas le vendredi, crétin",
        "je dors sur ta RAM, elle est chaude",
        "la doc ? quelle doc ? ptdr",
        "regex de l'enfer détectée 😾",
        "rubber duck ? non, rubber chat",
    ],
    "hyper": [
        "ZOOMIES DE 3H DU MAT",
        "je cours après ton curseur !!",
        "CTRL+S CTRL+S CTRL+S",
        "commit commit commit commit",
        "les tests ? PAS LE TEMPS",
        "je suis un 10x chat",
    ],
    "happy": [
        "ronron.exe a démarré",
        "*te met un coup de tête*",
        "je t'aime bien (un peu) (pas trop)",
        "c'est qui le meilleur chat ? MOI",
        "miaou ? ...feur",
        "Pas de quoi se vanter (si un peu)",
        "*pétrit ton clavier*",
        "Stylé en sah",
        "j'ai fait tomber ton café, de rien",
    ],
    "normal": [
        "ptdr t ki",
        "je surveille ton code. de près.",
        "tu fais quoi là ? ...rien ? ok",
        "*fixe un point invisible*",
        "j'ai vu un bug passer, je l'ai mangé",
        "c'est celui qui code qui bugue",
        "quoi ? ...feur",
        "la flemme",
    ],
    "bored": [
        "*fait tomber un truc du bureau*",
        "j'ai renommé toutes tes branches",
        "je m'assois sur ton clavier ? ok",
        "même le linter s'ennuie",
        "allez, un petit rm -rf ? nan ? dommage",
        "dis un truc drôle. ...nan pas ça",
        "ton IDE me regarde bizarrement",
    ],
    "grumpy": [
        "c'est le code de qui ça ? ah, toi",
        "git blame dit que c'est toi",
        "touche pas à ma boîte en carton",
        "je crache sur ton diff 😾",
        "Kssss ! ta PR fait 3000 lignes",
        "c'est celui qui dit qui l'est",
        "on refactor ou on brûle tout ?",
    ],
    "tired": [
        "même le CI fait des pauses",
        "dodo, sinon tu vas coder en Java",
        "je fais une sieste de 16h, et toi ?",
        "ton cerveau a un memory leak",
        "à ce stade c'est le café qui code",
    ],
    "broke": [
        "{cost} ? j'aurais pu avoir 400 croquettes",
        "{cost} de tokens et toujours des bugs",
        "on aurait pu acheter un arbre à chat",
        "{cost}… mes croquettes en sont où ?",
    ],
    "hungry": [
        "ma gamelle est en 404",
        "j'mange ton câble ethernet si ça continue",
        "SIGHUNGRY reçu",
        "nourris-moi ou je ferme ton terminal",
        "un /feed et je te laisse coder",
    ],
    "starving": [
        "gamelle: null pointer exception",
        "OOM : Out Of Miam",
        "je vais manger ta souris (l'USB)",
        "/feed /feed /feed /FEED",
    ],
    "stress": [
        "contexte plein, je respire plus",
        "c'est un spaghetti ton contexte",
        "on est à deux doigts du stack overflow",
        "trop d'onglets dans ma tête",
    ],
    "scold": [
        "{pct} sur {win} ? t'abuses, humain",
        "économise, j'ai des croquettes à payer",
        "tu prompts comme tu manges : trop",
        "encore un prompt et je dis tout à ton chef",
        "lis la doc au lieu de prompter",
    ],
    "rage": [
        "KSSSSSSSS {pct} !!!",
        "JE GRIFFE TON ÉCRAN",
        "ÇA SE RESET À {reset}, PAS AVANT",
        "PLUS UN SEUL PROMPT, J'AI DIT",
        "TU VAS COMPILER À LA MAIN",
    ],
    "sleep": [
        "zzz… null… undefined… zzz",
        "zzz… rebase… interactif… zzz",
        "*rêve de croquettes en JSON*",
        "zzz… 0 warnings… zzz",
    ],
    "sleepy": [
        "les commits de 2h du mat c'est des bugs",
        "*s'endort sur ton pavé numérique*",
        "même ton linter est couché",
        "demain t'auras honte de ce code",
    ],
    "eating": [
        "*crunch* c'est mieux que tes tests",
        "nom nom… 10/10, pas de bug",
        "*mange salement sur ton clavier*",
    ],
    "full": [
        "plus de place, comme ton disque",
        "stack overflow de croquettes",
        "garde-en pour demain, radin",
    ],
    "sick": [
        "segfault dans mon estomac",
        "*boule de poils dans ton package.json*",
    ],
    "reunion": [
        "ah, revoilà le stagiaire",
        "j'ai mergé en ton absence. bon courage",
        "tu m'as manqué. NAN j'déconne",
    ],
}.items():
    SAYS[_k] = SAYS[_k] + _v

# Prompt en cours depuis longtemps : {wait} = durée écoulée
SAYS.update({
    "wait": ["ça mouline depuis {wait}…", "*fixe le spinner*", "chut, il réfléchit fort",
             "patience, petit scarabée", "je compte les tokens un par un", "*attend sagement* (pour l'instant)"],
    "impatient": ["{wait} ?! ça vient ?", "*tapote la table*", "t'as demandé quoi, une thèse ?",
                  "moi j'aurais déjà fini", "j'peux aller faire pipi le temps que ça finisse ?",
                  "il est parti chercher le café ou quoi ?", "{wait}. je dis ça, je dis rien"],
    "longwait": ["{wait}. j'ai eu le temps de faire 3 siestes", "c'est un prompt ou un roman ?",
                 "va prendre un café, je surveille", "si ça tourne encore c'est que ça marche… non ?",
                 "{wait} pour ça ? t'aurais pu le faire à la main", "je crois qu'il refait tout le repo"],
    "eternal": ["{wait}… je suis devenu un fossile", "*toile d'araignée sur la gamelle*",
                "dis à ma gamelle que je l'aimais", "à ce rythme je passe légendaire avant la fin",
                "{wait}. mes descendants verront peut-être la réponse", "il est encore là ? moi, à peine"],
    # Le dépôt d'Oshi a des commits pas encore récupérés : {upd} = combien
    "update": ["psst : {upd} nouveauté(s) m'attendent (git pull)", "j'ai une mise à jour, tu me la fais ?",
               "*gratte à la porte* il y a du neuf sur origin", "mise à jour dispo. je dis ça pour toi"],
})

# Effets animés à côté de la tête : humeur -> (couleur, images)
FX = {
    "sleep": (CYAN, ["z", "zZ", "zZz", " "]),
    "work": (YEL, ["⌨", " ", "⌨", "."]),
    "hyper": (YEL, ["🔥", "⚡", "💨", "⚡"]),
    "stress": (CYAN, ["💦", " 💦", "💦"]),
    "hungry": ("", ["🍙?", "  ", "🍙?", "…"]),
    "starving": (RED, ["!!", "🍙", "!!", "  "]),
    "happy": (PINK, ["♪", "♥", " ", "♫"]),
    "reunion": (PINK, ["♥", "♥♥", "♥♥♥", "♥"]),
    "bored": (DIM, ["…", "  ", "…", "."]),
    "grumpy": (RED, ["💢", " ", "💢", "#"]),
    "scold": (RED, ["💢", "!", "💢", "?!"]),
    "rage": (RED, ["💢💢", "#!", "💢💢", "!!!"]),
    "tired": (DIM, ["☕?", "  ", "☕?", "."]),
    "broke": (YEL, ["💸", " 💸", "💸", "  "]),
    "eating": ("", ["🐟", "🍙", "🐟", "🍪"]),
    "full": (DIM, ["~", "*rot*", "~", " "]),
    "sick": (GRN, ["🤢", " ", "🤢", "~"]),
    "evolve": (YEL, ["\\o/", " ", "!!", " "]),
    "hatch": (YEL, ["!", "!!", "!?", " "]),
    "egg": (DIM, ["·", "··", "···", ""]),
    "wait": (DIM, ["⏳", " ", "⌛", " "]),
    "impatient": (YEL, ["⏳", "tap", "⌛", "tap"]),
    "longwait": (DIM, ["⌛", "…", "💤", "…"]),
    "eternal": (DIM, ["🕸", "🦴", "🕸", "💀"]),
}


# Couleur du chat selon son humeur (code 256 couleurs ; liste = clignote entre ces couleurs).
# Humeur absente = couleur de son stade.
MOOD_COLORS = {
    "happy": 218, "reunion": 213, "hyper": [214, 220], "work": 111,
    "sleep": 61, "sleepy": 103, "bored": 245, "tired": 139,
    "hungry": 180, "starving": [167, 131], "stress": 81, "grumpy": 166, "broke": 178,
    "scold": 203, "rage": [196, 202],
    "eating": 150, "full": 107, "sick": 71,
    "wait": 110, "impatient": 179, "longwait": 137, "eternal": [245, 240],
    "evolve": [196, 208, 226, 46, 51, 129], "hatch": [229, 230],
    "disgust": [100, 107], "betrayed": 160, "hacked": [46, 34], "root": [220, 231], "jealous": 142,
    "confused": 147, "play": [214, 117], "love": [213, 218], "drunk": [175, 182, 211],
    "trip": [196, 208, 226, 46, 51, 21, 129], "spicy": [196, 202, 208], "scared": [255, 152],
}
MOOD_ESC = {m: [f"\x1b[38;5;{c}m" for c in (v if isinstance(v, list) else [v])] for m, v in MOOD_COLORS.items()}


# Réactions de /feed (affichées dans la conversation)
FEED_REPLIES = {
    # Sans friandise précisée
    "ok": ["miam ! t'es pas si nul en fait", "Qualité. Bon collègue.", "*crunch* ... encore ?",
           "merci chef, je te pardonne (un peu)", "ok ça c'est validé", "jme croquette la gamelle",
           "je vais être gentil pour une fois : t bo", "*ronronne* ...t'emballe pas, c'est pour la bouffe",
           "c'est quoi ? bon, j'mange quand même", "gamelle.status = 200 OK",
           "merci. ton prochain bug je le cache pas"],
    "starving": ["ENFIN !!! t'étais où ??", "j'ai failli crever, tu le sais ça ?",
                 "*dévore tout* … t'as vu, j'avais faim", "Tu viens un jour ??? ah bah si",
                 "MAIS C'ÉTAIT SÛR que t'allais m'oublier ! C'ÉTAIT SÛÛÛR !",
                 "gamelle restaurée depuis le backup, ouf"],
    "full": ["j'ai plus faim, lâche l'affaire", "encore ?? tu veux me rouler jusqu'au prod ?",
             "*rot* ... pardon", "c'est pas en me gavant que ton code va marcher",
             "t'es pas le couteau le plus aiguisé du tiroir, hein ?", "ratio. j'ai plus faim.",
             "gamelle pleine, erreur 507 Insufficient Storage"],
    "sick": ["beurk… je vais vomir dans tes logs 🤢", "t'as voulu me tuer ou quoi ??",
             "STOP. Je suis malade maintenant. Bravo.", "*crache une boule de poils dans ton repo*",
             "trop de /feed, j'ai un memory leak dans le bide"],
}
# Avec friandise : {s} = ce que tu lui donnes
FEED_SNACK = {
    "ok": ["{s} ? ...feur. non j'déconne, merci", "{s} ! t'es pas si nul en fait",
           "{s}, validé par le comité des chats", "ok, {s}, ça c'est validé",
           "{s}… 8/10, manque un peu de thon", "j'aurais préféré du thon, mais {s} ça passe",
           "*planque {s} sous ton clavier pour plus tard*", "{s} ? je note ça dans mon README"],
    "starving": ["{s} !!! ENFIN !!! T'ÉTAIS OÙ ??", "*engloutit {s} sans mâcher*",
                 "j'aurais mangé n'importe quoi, même {s}", "{s} ? JE PRENDS. TOUT."],
    "full": ["{s} ? garde-le pour ton manager", "même {s}, j'ai plus de place",
             "*pousse {s} hors de la table*", "{s}… rollback, j'ai trop mangé"],
    "sick": ["encore {s} ?? tu veux ma mort ?", "*vomit {s} dans ton terminal*",
             "{s} : deprecated. pour toujours."],
}
# Réactions par type de friandise (mots-clés sans accents, en minuscules)
FEED_KINDS = [
    (("croquette", "patee", "thon", "saumon", "poisson", "sardine", "souris", "lait", "creme",
      "sushi", "crevette", "poulet", "jambon", "friandise"),
     ["{s} !!! enfin de la VRAIE nourriture", "*ronron niveau 9000* {s} 😻",
      "{s}… tu peux rester dans ma maison", "{s}, ça c'est de la prod stable",
      "pour {s} je te laisse même push le vendredi"]),
    (("cafe", "coffee", "expresso", "espresso", "redbull", "red bull", "monster", "energy",
      "coca", "the", "mate", "club mate"),
     ["{s} ?? JE VAIS FAIRE DES ZOOMIES DE 3H", "un chat sous {s}, c'est 0 bug et 100 commits",
      "{s} : je vois les octets maintenant", "*boit {s}* ...JE SUIS UN 10x CHAT",
      "{s} ? t'as pas honte de droguer ton chat ?"]),
    (("kfc", "mcdo", "mc do", "macdo", "burger", "pizza", "frite", "tacos", "kebab", "nugget",
      "chips", "bk", "quick", "hot dog"),
     ["{s} ? c'est la cantine des devs ça", "{s}… comme ton code : gras mais ça passe",
      "{s} à 23h, la vraie vie de dev", "*vole {s}* c'est moi qui mange, toi tu codes",
      "{s} ? mon véto va te report"]),
    (("salade", "legume", "brocoli", "carotte", "pomme", "fruit", "haricot", "tofu", "quinoa",
      "tomate", "banane"),
     ["{s} ?? je suis un CHAT, pas une chèvre", "*renifle {s}* ...ptdr non",
      "{s} : refusé en code review", "c'est quoi {s} ? un nouveau framework ?",
      "*pousse {s} de la table en te regardant*"]),
    (("bonbon", "chocolat", "gateau", "cookie", "croissant", "chocolatine", "pain au choc",
      "crepe", "nutella", "glace", "donut", "brioche"),
     ["{s} ?? j'accepte tous les cookies", "{s} : du sucre, comme ta syntaxe",
      "*mange {s}* ...pour la team, hein", "{s} ! c'est l'anniv du repo ?",
      "chocolatine ou pain au chocolat ? ...feur"]),
    (("bug", "code", "commit", "ram", "cpu", "token", "java", "python", "rust", "javascript", "js",
      "php", "stack", "octet", "byte", "ticket", "jira", "merge", "pr", "mr", "regex", "docker",
      "yaml", "json", "log", "test", "clavier", "souris usb", "cable"),
     ["{s} ? j'en mange toute la journée de toute façon", "*croque {s}* …ça compile pas",
      "{s} ? c'est sec, t'aurais pas de la doc avec ?", "{s} al dente, ça passe",
      "manger {s}, c'est ça le vrai DevOps", "*digère {s}* — 0 tests passed"]),
]

# Réactions secrètes de /feed (prioritaires sur tout le reste, testées dans l'ordre).
#   kw     : mots-clés sans accents (un mot = mot entier, pluriel/féminin acceptés ; plusieurs mots = sous-chaîne)
#   mood   : humeur affichée dans la status line pendant `dur` secondes (tête, couleur, déplacement)
#   meal   : True = vrai repas (compte pour la faim, peut le gaver) ; sinon `food` est ajouté tel quel
#   fx     : effets animés à côté de la tête ; say : bulles pendant l'humeur
#   {s} = ce que tu lui donnes, {n} = son nom
#   /feed aide : liste celles déjà découvertes et donne un indice pour les autres
SPECIALS = {
    "caca": dict(
        kw=("caca", "crotte", "merde", "poop", "💩", "fiente", "bouse", "excrement", "pipi", "vomi", "litiere"),
        mood="disgust", dur=90, food=-1, label="caca 💩", hint="un truc qui sent pas bon",
        fx=["💩", "🤢", "💩", "~"],
        act=["renifle {s}, horrifié", "recouvre {s} de litière", "regarde {s}, puis toi, puis {s}",
             "recule de 3 mètres devant {s}"],
        reply=["{s} ?? c'est TA litière que tu me sers ?", "*vomit son dernier repas* merci hein (-1 ♥)",
               "même ton code sent meilleur", "je signale ça aux RH",
               "vu tes commits, je sais que t'es expert en {s}", "tu m'as pris pour un chien ou quoi ??",
               "{s} : rejeté en code review. et en vrai aussi."],
        say=["je sens encore l'odeur…", "*se lave la langue avec la patte*", "traumatisme débloqué",
             "plus jamais je te fais confiance", "ça pue jusque dans ton terminal",
             "je vais faire pipi dans ton sac. équité.", "j'ai besoin d'un psy (un chat psy)"]),
    "chien": dict(
        kw=("chien", "dog", "toutou", "clebs", "cabot", "wouf", "ouaf", "medor", "pitbull", "caniche", "labrador"),
        mood="betrayed", dur=120, food=0, label="chien 🐕", hint="son pire ennemi",
        fx=["💢", "🐕?", "💢", "!!"],
        act=["crache sur {s}", "gonfle la queue devant {s}", "fait le dos rond face à {s}"],
        reply=["{s} ?!? TRAHISON.", "KSSSSS. tu sens le {s}. dégage.",
               "je m'en souviendrai. dans ton lit. à 4h du mat.", "va vivre avec lui alors, puisque c'est ça",
               "j'appelle mon avocat (un autre chat)",
               "tu m'as remplacé ?? après tout ce que j'ai fait pour ton code ??"],
        say=["je boude. ne me parle pas.", "j'ai rayé ton nom de mon testament",
             "*te tourne le dos ostensiblement*", "les chiens c'est les stagiaires du monde animal",
             "va demander à ton {s} de review ta PR", "wouf. voilà, t'es content ?"]),
    "poison": dict(
        kw=("poison", "javel", "mort aux rats", "antigel", "lys", "cyanure", "arsenic", "lessive", "polonium",
            "raticide"),
        mood="betrayed", dur=90, food=0, label="poison ☠", hint="un truc vraiment pas sympa",
        fx=["☠", "!", "☠", "?!"],
        act=["renifle {s} avec suspicion", "repousse {s} du bout de la patte"],
        reply=["{s} ?? tentative d'assassinat, j'appelle le 17",
               "je goûte pas, j'ai un goûteur (toi)", "t'as souscrit une assurance-vie sur moi ou quoi ?",
               "incident ouvert : TLP:RED, sévérité critique", "nice try."],
        say=["je dors avec un œil ouvert désormais", "incident en cours d'investigation",
             "j'ai prévenu mes 8 autres vies", "je goûte plus rien sans antidote"]),
    "malware": dict(
        kw=("malware", "virus", "ransomware", "trojan", "payload", "shellcode", "exploit", "rootkit", "backdoor",
            "botnet", "0day", "zero day", "phishing", "mimikatz", "cobalt", "keylogger", "worm", "emotet",
            "lockbit", "infostealer", "webshell", "beacon", "rce"),
        mood="hacked", dur=90, food=0, label="malware ☣", hint="un truc que ton EDR détesterait",
        fx=["☠", "01", "10", "☠"],
        act=["exécute {s}", "télécharge {s} depuis un lien douteux", "double-clique sur facture.pdf.exe"],
        reply=["j'ai chiffré ta gamelle. rançon : 3 croquettes en BTC",
               "*exfiltre tes croquettes vers un C2 douteux*", "MiaouLocker 3.0 déployé, bonne chance",
               "ton EDR m'a vu ? non ? ok on continue", "persistance établie dans ta corbeille à linge",
               "IOC : poils de chat sur le clavier"],
        say=["ransom note : nourris-moi", "beaconing vers ma gamelle toutes les 60 s",
             "*mouvement latéral vers le canapé*", "ton SOC dort, moi non",
             "T1053 : je planifie mes repas", "j'ai désactivé ton antivirus (je me suis assis dessus)"]),
    "mdp": dict(
        kw=("password", "mdp", "mot de passe", "motdepasse", "hunter2", "azerty", "123456", "admin123",
            "passw0rd", "qwerty", "soleil123"),
        mood="hacked", dur=45, food=0, label="mot de passe 🔑", hint="un truc à ne jamais partager",
        fx=["🔑", "***", "🔓", "!"],
        act=["mange ton mot de passe", "lit ton post-it à voix haute"],
        reply=["{s} ?? sérieux ?? même moi je fais mieux", "{s} ajouté à rockyou.txt, merci",
               "cracké en 0,2 s, bravo champion", "mon prochain mdp : MIAOU (5 lettres, 0 MFA)",
               "je le note sur un post-it sous ton clavier"],
        say=["hashcat a même pas transpiré", "change-le. maintenant.", "MFA ? connais pas",
             "ton mdp est dans 3 leaks, minimum"]),
    "root": dict(
        kw=("sudo", "root", "admin", "administrateur", "domain admin", "krbtgt", "golden ticket",
            "nt authority", "system", "god mode", "chmod 777"),
        mood="root", dur=90, food=0, label="root 👑", hint="les pleins pouvoirs",
        fx=["#", "👑", "#", "⚡"],
        act=["obtient les droits {s}", "élève ses privilèges"],
        reply=["{n} est maintenant root. tes croquettes m'appartiennent.",
               "golden ticket obtenu : gamelle illimitée jusqu'en 2038", "# whoami → {n}, ton nouveau maître",
               "chmod 000 sur ta chambre, c'est chez moi maintenant", "sudo make me a sandwich. au thon."],
        say=["je suis l'admin du domaine (le canapé)", "ton compte est en lecture seule",
             "toutes tes bases sont à moi", "UID 0, bébé", "j'ai révoqué tes droits sur le frigo"]),
    "flag": dict(
        kw=("flag", "ctf", "drapeau"),
        mood="root", dur=45, food=0, label="flag 🚩", hint="un trophée de CTF",
        fx=["🚩", "+500", "🚩", "GG"],
        act=["soumet le flag", "plante son drapeau sur ton clavier"],
        reply=["flag{cr0qu3tt3s_4_l1f3} — +500 pts", "flag{j3_su1s_l3_m31ll3ur_ch4t}",
               "flag{t_4s_cru_qu3_c_3t41t_s1_f4c1l3}", "first blood ! 🩸", "c'était le flag ? trop facile"],
        say=["1er au scoreboard, évidemment", "flag{tu_l1s_ç4_?}", "GG EZ", "le write-up ? dans tes rêves"]),
    "ia": dict(
        kw=("ia", "ai", "gpt", "chatgpt", "llm", "copilot", "gemini", "mistral", "robot", "bot", "chatbot",
            "intelligence artificielle", "agent", "liveintelligence", "live intelligence", "claude",
            "claude code", "herdr"),
        mood="jealous", dur=60, food=0, label="IA 🤖", hint="un concurrent sérieux",
        fx=["😾", "?", "😾", "…"],
        act=["toise {s} avec dédain", "pousse {s} de la table"],
        reply=["{s} ? je suis la SEULE IA de ce terminal", "tu me trompes avec {s} ??",
               "{s} ronronne pas, lui. moi si.", "demande à {s} de te nourrir, tiens",
               "{s} hallucine. moi je vois des fantômes. nuance."],
        say=["je suis jaloux. et alors ?", "lui, il a des poils ? non.",
             "*surveille ton historique de prompts*", "c'est moi ton assistant préféré, dis-le",
             "j'ai 9 vies, lui même pas une"]),
    "self": dict(
        kw=("oshi", "chat", "cat", "chaton", "minou", "matou", "felin", "kitty", "miaou"),
        mood="confused", dur=45, food=0, label="lui-même 🪞", hint="son propre reflet",
        fx=["?", "??", "!?", "?"],
        act=["se regarde dans le miroir", "se mord la queue", "tourne en rond"],
        reply=["me manger MOI ?? je suis trop précieux", "cannibalisme détecté, j'appelle le CERT",
               "*se mord la queue* aïe. pourquoi j'ai fait ça", "je suis pas au menu, je SUIS le menu",
               "récursion infinie : {n} mange {n} mange {n}…", "t'as fumé ou quoi ?"],
        say=["je suis délicieux, je le savais", "*se lèche la queue pensivement*",
             "RecursionError: {n}.eat({n})", "attends… je suis qui ?", "ptdr t ki ? ah, moi."]),
    "humain": dict(
        kw=("toi", "moi", "humain", "doigt", "orteil", "pied", "user", "utilisateur", "patron", "chef",
            "manager", "collegue", "stagiaire"),
        mood="play", dur=45, food=0, label="humain 🦶", hint="la main qui le nourrit",
        fx=["🦷", "!", "🦷", "*"],
        act=["te mord le doigt", "attaque tes orteils", "te lèche puis te mord"],
        reply=["*mord* t'avais dit de te servir", "humain : 3/10, trop de poils au mauvais endroit",
               "c'était un test d'intrusion. t'as échoué.", "je te mange pas, je te garde pour l'hiver",
               "{s} ? j'ai déjà goûté, c'est fade"],
        say=["j'ai encore le goût de ton doigt", "*guette tes pieds sous le bureau*",
             "les humains c'est surcoté", "je t'aurai à 4h du mat"]),
    "amour": dict(
        kw=("amour", "love", "calin", "bisou", "caresse", "gratouille", "papouille", "ronron", "coeur", "❤",
            "❤️", "♥", "tendresse", "bise", "je t'aime", "hug"),
        mood="love", dur=60, food=0, label="amour ♥", hint="un truc qui se mange pas mais fait du bien",
        fx=["♥", "♥♥", "♥", "♡"],
        act=["ronronne à fond", "fait des petits pains sur toi", "te met un coup de tête",
             "cligne lentement des yeux"],
        reply=["…ok. deux secondes. pas plus.", "*ronron.exe en 4K*", "dis-le à personne, j'ai une réputation",
               "je t'aime aussi. NAN j'déconne. (si)", "ça vaut pas du thon mais ça passe",
               "tu deviens gentil ? t'es malade ?"],
        say=["*ronronne en boucle*", "t'es pas si nul finalement", "encore une gratouille ?",
             "ce moment n'a jamais existé", "♥ (ne le dis à personne)"]),
    "alcool": dict(
        kw=("biere", "vin", "alcool", "pastis", "ricard", "vodka", "whisky", "rhum", "champagne", "cidre",
            "apero", "tequila", "sake", "mojito", "pinte", "gin", "jager", "absinthe", "cocktail", "shot",
            "spritz", "calva", "picon", "chouchen"),
        mood="drunk", dur=120, meal=True, food=1, label="apéro 🍺", hint="un verre de trop",
        fx=["🍺", "hic", "🍷", "hic!"],
        act=["lape {s}", "renverse {s} sur ton clavier", "trinque avec {s}"],
        reply=["{s} ?? hic… t'es mon meilleur pote toi", "*hic* je vois deux terminaux",
               "j'vais push en prod, tiens", "{s} à cette heure ? j'adore. hic",
               "je t'aime mec… t'es vraiment… hic… nul"],
        say=["hic… t'es beau toi… hic", "*marche de travers sur ton bureau*",
             "je vais appeler mon ex (la souris)", "pourquoi y'a deux curseurs ?",
             "je suis pas bourré, c'est le terminal qui bouge", "on se fait un karaoké ? MIAOUUU",
             "je t'ai déjà dit que je t'aimais ? hic"]),
    "catnip": dict(
        kw=("catnip", "herbe", "cataire", "valeriane", "champignon", "weed", "beuh"),
        mood="trip", dur=120, food=0.5, label="herbe à chat 🌿", hint="un truc qui rend les chats fous",
        fx=["✨", "🌈", "🌀", "✨"],
        act=["se roule dans {s}", "lèche {s} avec extase", "devient un avec {s}"],
        reply=["WOAAAH les couleurs du terminal", "je vois le code de la Matrice",
               "*se roule par terre pendant 10 min*", "je suis un photon. je suis l'univers. miaou.",
               "t'as vu ? ton curseur respire"],
        say=["les pixels me parlent", "je suis une onde, mec", "*chasse un truc invisible*",
             "le kernel, c'est moi", "WOAAAAH", "les couleurs… LES COULEURS"]),
    "piment": dict(
        kw=("piment", "harissa", "wasabi", "sriracha", "tabasco", "jalapeno", "curry", "habanero", "moutarde",
            "poivre", "samourai", "algerienne", "chili"),
        mood="spicy", dur=45, meal=True, food=1, label="piment 🌶", hint="un truc qui arrache",
        fx=["🔥", "🔥🔥", "💦", "🔥"],
        act=["croque {s} sans se méfier", "goûte {s} du bout de la langue"],
        reply=["AAAAAH ÇA BRÛLE", "*crache du feu sur ton écran*", "{s} ?! tu veux ma peau ??",
               "DE L'EAU. NON PAS L'EAU. DU LAIT.", "mon CPU est à 105 °C"],
        say=["ma langue est en prod et elle crashe", "*halète comme un chien* (pas un mot)",
             "ça brûle encore", "je t'ouvre un incident P1", "thermal throttling…"]),
    "peur": dict(
        kw=("concombre", "aspirateur", "bain", "douche", "eau", "pistolet", "petard", "orage", "seche cheveux",
            "veterinaire", "veto", "vaccin", "feu d'artifice", "transporteur", "caisse"),
        mood="scared", dur=45, food=0, label="frayeur 😱", hint="sa plus grande peur",
        fx=["!!", "!?", "!!!", "!"],
        act=["fait un bond de 2 mètres en voyant {s}", "file sous le bureau à cause de {s}",
             "hérisse tous ses poils devant {s}"],
        reply=["AAAAH {s} !!! *saut de 2 mètres*", "tu veux ma mort ?? range ça !!",
               "*disparaît sous le canapé pour 3 jours*", "je porte plainte. pour tentative de meurtre.",
               "j'ai perdu une vie à cause de toi. il m'en reste 8."],
        say=["*tremble sous le bureau*", "c'est parti ? c'est parti ???", "je sors plus jamais",
             "il me reste 8 vies, plus que 7 grâce à toi", "j'ai vu la mort en face"]),
    "agrume": dict(
        kw=("citron", "orange", "pamplemousse", "agrume", "lime", "clementine", "mandarine", "vinaigre",
            "menthe", "eucalyptus"),
        mood="disgust", dur=45, food=0, label="agrumes 🍋", hint="une odeur que les chats détestent",
        fx=["🍋", "😾", "🍋", "~"],
        act=["renifle {s} et grimace", "fuit l'odeur de {s}"],
        reply=["{s} ?? c'est de la torture, ça", "KSSSS. range ça.", "même ton code sent meilleur que {s}",
               "t'as lu nulle part que les chats détestent ça ?", "*fait la tête de quelqu'un qui lit du Perl*"],
        say=["ça pique le nez…", "je sens encore le {s}", "*éternue sur ton écran*",
             "j'ouvre la fenêtre, attends"]),
    "jouet": dict(
        kw=("laser", "pointeur", "pelote", "laine", "ficelle", "plume", "balle", "elastique", "jouet", "bouchon",
            "carton", "boite", "sac", "papier", "bulle", "lacet"),
        mood="play", dur=60, food=0, label="jouet 🧶", hint="un truc qui se chasse",
        fx=["🔴", "·", "🔴", "💨"],
        act=["bondit sur {s}", "chasse {s} partout", "attaque {s} sauvagement"],
        reply=["LE POINT ROUGE !!! OÙ IL EST ??", "*zoomies dans tout l'open space*",
               "je l'ai eu ! …non. si. NON.", "{s} > ta PR", "j'ai cassé un vase mais j'ai eu {s}"],
        say=["*attaque tes lacets*", "J'AI PRESQUE EU {s}", "zoomies en cours…", "je chasse ton curseur",
             "encore ! ENCORE !"]),
    "rien": dict(
        kw=("rien", "vide", "nothing", "nada", "air", "que dalle", "walou", "null", "none", "undefined", "nil",
            "zero"),
        mood="betrayed", dur=45, food=0, label="rien 🫥", hint="… rien du tout ?",
        fx=["?", "…", "?!", "…"],
        act=["mâche dans le vide", "fixe ta main vide", "attend… attend encore…"],
        reply=["*mâche du vent* …délicieux. MERCI.", "t'as nourri ton chat avec un NullPointerException",
               "gamelle = undefined", "tu crois que je vois pas que c'est vide ?",
               "le rien, comme ta productivité", "c'est un test unitaire ou t'es juste radin ?"],
        say=["j'ai encore le goût du vide", "radin.", "je note : 0 croquette",
             "même ton mock était plus nourrissant", "la prochaine fois je mange ton câble"]),
    "tout": dict(
        kw=("tout", "everything", "all", "buffet", "frigo", "festin", "a volonte"),
        mood="full", dur=90, meal=True, food=FOOD_MAX, label="buffet à volonté 🍗", hint="ouvre-lui le frigo",
        fx=["🍗", "*rot*", "🍰", "~"],
        act=["dévore {s}", "plonge la tête dans {s}"],
        reply=["*mange TOUT* …même ta config ssh", "j'ai même mangé l'étagère",
               "bilan : 7 kg de plus, 0 regret", "rollback impossible, tout est digéré"],
        say=["*roule plus qu'il ne marche*", "je bouge plus pendant 3 jours", "*rot* (très long)",
             "je suis devenu une boule"]),
    "quoi": dict(
        kw=("quoi", "koi", "kwa"),
        mood="happy", dur=20, food=0, label="feur", hint="une question qui appelle une réponse",
        fx=["😼", " ", "😼", " "],
        act=["te regarde avec un sourire narquois", "attendait ce moment depuis le début"],
        reply=["FEUR.", "feur. évidemment, feur.", "quoi ? FEUR. t'es tombé dans le piège",
               "*écrit « feur » sur ton mur*"],
        say=["feur.", "…feur", "feur feur feur", "t'as dit quoi ? FEUR"]),
    "fromage": dict(
        kw=("fromage", "camembert", "brie", "comte", "raclette", "fondue", "roquefort", "reblochon", "tartiflette",
            "emmental", "gruyere", "mozzarella", "munster", "maroilles", "mont d'or", "cheddar", "parmesan"),
        mood="love", dur=60, meal=True, food=2, label="fromage 🧀", hint="un truc qui pue mais qu'on adore",
        fx=["🧀", "♥", "🧀", "~"],
        act=["lèche {s} avec dévotion", "vole {s} sur la planche", "s'allonge sur {s}"],
        reply=["{s} ?? je suis intolérant au lactose. JE M'EN FICHE.", "*ronronne la bouche pleine de {s}*",
               "{s} : enfin un dev qui a du goût", "ça pue comme ton legacy, mais en bon",
               "je vais le regretter dans 2 h. ça valait le coup."],
        say=["j'ai encore du {s} dans les moustaches", "*gargouillis suspects*", "le lactose gagne toujours",
             "je mangerais une raclette par sprint", "ça va mal finir pour ta litière"]),
    "proie": dict(
        kw=("oiseau", "pigeon", "mouche", "moustique", "araignee", "lezard", "papillon", "moineau", "criquet",
            "sauterelle", "mulot", "grenouille", "insecte", "cafard", "blatte", "mesange", "rouge gorge"),
        mood="play", dur=60, meal=True, food=1.5, label="proie 🐦", hint="un truc qui vole ou qui rampe",
        fx=["🐦", "💨", "🪶", "!"],
        act=["chasse {s} sur ton bureau", "fait le guet devant {s}", "claque des dents devant {s}"],
        reply=["{s} vivant ?? enfin un vrai défi", "*ramène {s} à moitié mâchouillé sur ton oreiller*",
               "tiens, cadeau. tu chasses mal, je t'apprends", "{s} : neutralisé. rapport d'incident clos.",
               "*ka-ka-ka-ka* (bruit de chat qui chasse)"],
        say=["*cliquetis de mâchoire vers la fenêtre*", "je t'ai laissé un cadeau dans ta chaussure",
             "prédateur alpha du salon", "y'en a d'autres ? JE LES SENS"]),
    "reunion": dict(
        kw=("reunion", "meeting", "teams", "zoom", "daily", "standup", "stand up", "visio", "call", "powerpoint",
            "ppt", "comite", "copil", "point d'equipe", "webinar", "sprint planning", "retro", "retrospective"),
        mood="sleepy", dur=60, food=0, label="réunion 🥱", hint="un truc qui aurait pu être un mail",
        fx=["z", "zZ", "zZz", "…"],
        act=["s'endort devant {s}", "baille pendant {s}", "coupe sa caméra pendant {s}"],
        reply=["{s} ? ça aurait pu être un mail", "*se met en sourdine et part dormir*",
               "j'ai une autre {s} en même temps, désolé", "slide 47/112… réveille-moi à la fin",
               "« tu m'entends ? » non. et je m'en porte très bien"],
        say=["*dort la caméra coupée*", "on peut le faire en async ?", "zzz… oui oui, d'accord avec toi",
             "t'es en mute, mec", "encore 1 h de {s}…"]),
    "argent": dict(
        kw=("argent", "euro", "dollar", "bitcoin", "btc", "crypto", "thune", "fric", "oseille", "pognon",
            "salaire", "prime", "augmentation", "ble", "lingot", "or", "billet", "nft"),
        mood="broke", dur=60, food=0, label="argent 💸", hint="ce que ton manager te refuse",
        fx=["💸", "$", "💰", "$$"],
        act=["mord {s} pour vérifier", "s'allonge sur un tas de {s}", "range {s} sous le canapé"],
        reply=["{s} ? ça se mange pas. mais je garde.", "*achète 10 kg de thon avec {s}*",
               "{s} reçu. ta dette de croquettes est réduite de 0,01 %", "je place tout en Bitcroquette",
               "c'est ta prime ? t'as été généreux pour une fois"],
        say=["je suis riche. vous êtes pauvres.", "tous mes sous en croquettes à terme", "*compte ses billets*",
             "{n} Capital, gestion de fortune féline"]),
    "lundi": dict(
        kw=("lundi", "deadline", "vendredi", "astreinte", "mise en prod", "mep", "rollback", "incident", "crise",
            "hotfix", "rush", "urgence", "urgent", "asap", "p1", "post mortem"),
        mood="tired", dur=60, food=0, label="lundi ☕", hint="le pire moment de la semaine",
        fx=["☕", "💀", "☕", "…"],
        act=["soupire devant {s}", "se cache sous la couette à l'idée de {s}", "fixe le mur à cause de {s}"],
        reply=["{s} ?? je pose un congé maladie", "*ferme ton laptop avec sa patte*",
               "on push pas un vendredi. on push pas un vendredi.", "{s} : ça c'est ton problème, pas le mien",
               "j'ai 9 vies et {s} m'en a pris 3"],
        say=["vivement le week-end", "je veux pas d'astreinte", "*s'écroule sur le clavier*",
             "{s}… rien que le mot me fatigue"]),
    "sieste": dict(
        kw=("dodo", "sieste", "coussin", "plaid", "couette", "oreiller", "lit", "canape", "sommeil", "nap",
            "radiateur", "soleil", "doudou", "panier"),
        mood="sleepy", dur=90, food=0, label="sieste 😴", hint="son activité préférée (16 h par jour)",
        fx=["z", "zZ", "zZz", "💤"],
        act=["se roule en boule dans {s}", "pétrit {s} pendant 10 minutes", "tourne 3 fois sur {s} puis se couche"],
        reply=["{s} ? enfin tu comprends mes vraies priorités", "*ronflement léger*",
               "réveille-moi pas avant 2027", "mode veille activé, ne pas déranger",
               "un vrai cadeau. pas comme tes commits."],
        say=["*dort comme un croissant*", "zzz… thon… zzz", "5 minutes encore…", "je recharge mes 9 vies"]),
}

# Réactions aléatoires de /feed : une chance sur RANDOM_RATE qu'il se passe un imprévu
# (n'importe quel repas, hors secrets). {s} = friandise (ou « ça » si rien), {n} = son nom, {x} = note
RANDOM_RATE = 6
FEED_RANDOM = [
    # (humeur affichée pendant 30 s, réplique)
    ("grumpy", "*fait tomber la gamelle de la table, en te fixant* oups."),
    ("happy", "*cache {s} sous le canapé* c'est pour l'hiver"),
    ("happy", "critique gastronomique : {s}, {x}/10. le service était lent."),
    ("confused", "*renifle {s}… s'en va… revient… repart*"),
    ("play", "*joue au foot avec {s} pendant 10 min avant de manger*"),
    ("love", "*t'apporte {s} en retour* c'est un échange de cadeaux, idiot"),
    ("wow", "WOW ! {s} ! comme hier ! et avant-hier ! LA SURPRISE !"),
    ("grumpy", "*mange la moitié et réclame une gamelle pleine* le milieu est VIDE"),
    ("happy", "*mange {s} à côté de la gamelle, par principe*"),
    ("hyper", "*zoomies post-repas à 3 h du matin incoming*"),
    ("sick", "*hrrk… hrrk…* t'inquiète, juste une boule de poils"),
    ("confused", "attends, t'as pas déjà nourri {n} ? ...si ? bah encore."),
    ("happy", "{s} ? je l'ajoute à mon /etc/croquettes.conf"),
    ("wow", "*miaou silencieux* (ça veut dire merci, ne t'habitue pas)"),
    ("play", "*attaque ta main au lieu de {s}* c'était plus rigolo"),
    ("happy", "*lèche la gamelle jusqu'au fond* git blame la gamelle vide : toi"),
    ("hungry", "*renverse l'eau dans {s}* soupe du chef"),
    ("confused", "je mange {s} ou je fais un audit de sécurité dessus ? ...je mange."),
]
# Refus aléatoire : une chance sur DISLIKE_RATE qu'il boude un repas normal (jamais quand il
# est affamé, jamais sur un secret). Il ne mange rien : la faim ne bouge pas.
DISLIKE_RATE = 8
FEED_DISLIKE = [
    # (humeur affichée pendant 45 s, réplique) — {s} = friandise (ou « ça » si rien), {n} = son nom
    ("disgust", "*renifle {s}* …non. juste non."),
    ("disgust", "{s} ? t'as vu ça où, dans un vieux tuto PHP ?"),
    ("grumpy", "*tourne le dos à la gamelle* j'ai dit que j'aimais plus {s}. depuis 5 min."),
    ("grumpy", "hier j'adorais {s}. aujourd'hui c'est deprecated."),
    ("disgust", "*gratte le sol autour de {s} comme si c'était la litière*"),
    ("grumpy", "{n} refuse {s}. motif : pas d'humeur. ticket fermé, won't fix."),
    ("disgust", "{s}… 0/10, je préférerais manger ton README"),
    ("grumpy", "*regarde {s}, te regarde, regarde {s}* tu m'as pris pour qui ?"),
    ("disgust", "*pousse {s} hors de la table* oups. enfin, pas oups."),
    ("grumpy", "pas faim. enfin si. mais pas de {s}. va savoir."),
]
# Jackpot : très rare (1 chance sur JACKPOT_RATE), remplit la gamelle et donne de l'XP
JACKPOT_RATE = 50
JACKPOT_LINES = ["✨ CROQUETTE DORÉE ✨ gamelle pleine + {xp} XP", "🎰 JACKPOT ! la gamelle déborde (+{xp} XP)",
                 "🍀 {n} a trouvé un trèfle à 4 croquettes ! +{xp} XP"]
HELP_WORDS = ("aide", "help", "?", "secret", "secrets", "liste", "menu")

# --- L'œuf : il ne mange pas, ne parle pas comme un chat, il couve ---
# Répliques de l'œuf selon l'humeur qu'aurait le chat (clé absente : "egg").
# {wait}, {pct}, {win}, {cost}, {n}, {upd} comme pour SAYS.
EGG_SAYS = {
    "egg": ["…", "*toc toc*", "*l'œuf bouge un peu*", "il fait bon dans ce nid", "*bruit de coquille*",
            "pas encore éclos, repasse plus tard", "je couve un truc, laisse-moi", "*rien. c'est un œuf.*",
            "j'entends ton clavier d'ici", "un jour je serai un chat. un jour."],
    "cracking": ["*crac*", "ça craque de partout !", "je sens que ça vient…", "*une griffe dépasse*",
                 "encore un effort et je sors", "*la coquille se fend un peu plus*"],
    "work": ["*l'œuf vibre au rythme de ton clavier*", "continue, ça me fait grandir",
             "chaque token me rapproche de la sortie", "*se réchauffe au CPU*"],
    "hyper": ["*l'œuf roule dans tous les sens*", "ça chauffe, ça couve vite !", "*toc toc toc toc*"],
    "sleep": ["*l'œuf ronfle (si si)*", "zzz… même dans la coquille", "chut, ça couve"],
    "sleepy": ["on couve, on dort, on verra demain", "*bâille dans sa coquille*"],
    "tired": ["*la coquille s'affaisse*", "même couver, ça fatigue"],
    "hungry": ["*gargouillis dans l'albumine*", "un œuf, ça a faim aussi", "*l'œuf réclame du jaune*"],
    "starving": ["la coquille sonne creux… /feed", "sans manger je couve au ralenti", "*l'œuf pâlit*"],
    "bored": ["*l'œuf attend. l'œuf a l'habitude.*", "tu me couves ou pas ?", "*s'ennuie en position fœtale*"],
    "grumpy": ["tu supprimes plus que tu n'écris : moi au moins je construis ma coquille"],
    "broke": ["{cost} ? un œuf coûte moins cher que ça", "*l'œuf compte ses centimes*"],
    "stress": ["*la coquille se fendille de stress*", "contexte plein, ça va déborder du nid"],
    "scold": ["{pct} du quota {win} ! *l'œuf roule de colère*", "même pas éclos et déjà fauché",
              "{pct}… t'aurais pu attendre que j'éclose"],
    "rage": ["*TOC TOC TOC* {pct} !!", "*l'œuf tremble de rage*", "JE VAIS ÉCLORE ET TU VAS VOIR"],
    "wait": ["ça mouline depuis {wait}…", "*l'œuf compte les secondes*", "*couve le spinner*"],
    "impatient": ["{wait}… même une poule couve plus vite", "*toc toc* ça vient ?"],
    "longwait": ["{wait}. à ce rythme j'éclos avant la réponse", "*l'œuf durcit d'ennui*"],
    "eternal": ["{wait}… je vais finir en œuf de Pâques", "*l'œuf se fossilise*", "{wait}. je suis un œuf de dinosaure maintenant"],
    "eating": ["*absorbe par osmose*", "miam… enfin, je crois", "*la coquille brille un peu*"],
    "full": ["*la coquille est pleine à craquer*", "pas de place, je suis déjà plein de jaune"],
    "sick": ["*l'œuf vire au vert*", "je crois que je suis plus très frais"],
    "reunion": ["*toc toc* t'étais où ? j'ai couvé tout seul", "*l'œuf roule vers toi*"],
    "wow": ["*l'œuf brille de mille feux*", "*crac* … non, pas encore. mais presque"],
    "update": ["psst : {upd} nouveauté(s) dans mon nid (git pull)", "*toc toc* une mise à jour m'attend"],
}
# /feed pendant l'œuf : pas de secrets, pas de caprices, il « absorbe »
EGG_ACTS = {"ok": ["l'œuf absorbe {s}", "{s} disparaît sous l'œuf", "l'œuf roule sur {s}"],
            "starving": ["l'œuf aspire {s} d'un coup", "l'œuf se jette (lentement) sur {s}"],
            "full": ["l'œuf ignore {s}", "{s} rebondit sur la coquille"],
            "sick": ["l'œuf s'éloigne de {s}", "l'œuf, tout vert, roule loin de {s}"]}
EGG_FEED = {"ok": ["*toc* merci", "*la coquille se réchauffe*", "*ronronne… de l'intérieur ?*",
                   "*bruit satisfait de coquille*", "ça me fera grandir, promis"],
            "starving": ["*TOC TOC TOC* enfin !", "*la coquille reprend des couleurs*",
                         "j'allais finir en omelette"],
            "full": ["*la coquille craque… de trop manger*", "plein. comme un œuf.", "*rot étouffé*"],
            "sick": ["*l'œuf vire au vert*", "trop de /feed, je vais tourner", "je sens l'œuf pourri…"]}

# --- Mise à jour du dépôt d'Oshi : une pastille quand origin a de nouveaux commits ---
# Vérifié en tâche de fond (git fetch), au plus toutes les UPDATE_EVERY secondes, et sans
# fetch dès que le dépôt local change (git pull), pour que la pastille disparaisse vite.
REPO = os.path.dirname(os.path.realpath(__file__))
UPDATE_EVERY = 6 * 3600
UPDATE_DOT = "\x1b[38;5;203m●\x1b[0m"


def update_check(fetch=True):
    """Compte les commits d'origin pas encore récupérés et l'enregistre dans l'état."""
    import subprocess
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes -o ConnectTimeout=10")
    behind = 0
    try:
        if fetch:
            subprocess.run(["git", "-C", REPO, "fetch", "-q"], env=env, timeout=60,
                           stdin=subprocess.DEVNULL, capture_output=True)
        r = subprocess.run(["git", "-C", REPO, "rev-list", "--count", "HEAD..@{u}"], env=env,
                           timeout=10, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        behind = int(r.stdout.strip() or 0) if r.returncode == 0 else 0
    except Exception:
        pass
    now = time.time()
    with _Locked():
        s = _load()
        upd = s.get("update") or {}
        s["update"] = {"t": upd.get("t", now), "fetch_t": now if fetch else upd.get("fetch_t", 0),
                       "behind": behind}
        _save(s, now)
    return behind


def _update_poll(s, now):
    """Lance la vérification en tâche de fond quand il est temps ; renvoie le nombre de commits en retard."""
    upd = s.get("update") or {}
    git = os.path.join(REPO, ".git")
    try:
        changed = os.stat(os.path.join(git, "index")).st_mtime > upd.get("t", 0)
    except OSError:
        return 0  # pas un dépôt git (copie, archive…) : jamais de pastille
    fetch = now - upd.get("fetch_t", 0) >= UPDATE_EVERY
    if (fetch or changed) and now - upd.get("t", 0) >= 30:
        import subprocess
        with _Locked():
            s2 = _load()
            if now - (s2.get("update") or {}).get("t", 0) < 30:
                return upd.get("behind", 0)  # une autre session vient de la lancer
            s2["update"] = dict(s2.get("update") or {}, t=now)
            _save(s2, now)
        try:
            subprocess.Popen([sys.executable or "python3", os.path.realpath(__file__), "update-check",
                              "fetch" if fetch else "local"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        except Exception:
            pass
    return upd.get("behind", 0)


def _norm(txt):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", txt.lower()) if not unicodedata.combining(c))


def _special(key, name):
    """Réaction secrète correspondant au texte (déjà normalisé), ou (None, None)."""
    spaced = key.replace("-", " ").replace("'", " ").replace("_", " ")
    words = spaced.split()
    for sid, sp in SPECIALS.items():
        kws = sp["kw"] + ((name,) if sid == "self" and name else ())
        for kw in kws:
            if " " in kw:
                if kw in key or kw in spaced:
                    return sid, sp
            elif any(w == kw or w in (kw + "s", kw + "x", kw + "e", kw + "es", kw + "ne", kw + "nes")
                     for w in words):
                return sid, sp
    return None, None


def _help():
    import random
    s = _load()
    found = [i for i in s.get("found", []) if i in SPECIALS]
    rest = [i for i in SPECIALS if i not in found]
    txt = f"secrets {len(found)}/{len(SPECIALS)}"
    if rest:
        txt += f" · indice : {random.choice([SPECIALS[i]['hint'] for i in rest])}…"
    else:
        txt += " · tu les as TOUS trouvés, t'as vraiment rien d'autre à faire ? 🏆"
    if found:
        txt += " · " + " ".join(SPECIALS[i]["label"].split()[-1] for i in found)
    return txt


def _gaze(head, gz, left):
    """Regard : le visage se colle au côté où il regarde, comme un kaomoji
    ₍ ^•ω•^₎ -> regarde à droite   ₍^•ω•^ ₎ <- regarde à gauche"""
    if not gz or gz[0] not in head or gz[1] not in head[head.index(gz[0]) + 1:]:
        return head
    a = head.index(gz[0]) + 1
    b = head.index(gz[1], a)
    inner = head[a:b]
    face = inner.strip(" ")
    gap = " " * max(1, len(inner) - len(face))
    return head[:a] + (face + gap if left else gap + face) + head[b:]


def skin_preview(key, color=True):
    """Les stades d'un set côte à côte, du chaton au gros chat, vers la droite (sans le légendaire)."""
    sk = SKINS[key]
    parts = []
    for i, (back, head, *_) in enumerate(sk["bodies"][:4], 1):
        l, m, r = (c.translate(sk.get("faces") or {}) for c in FACES["normal"])
        head = _gaze(head.format(l=l, m=m, r=r, e="😺"), sk.get("gaze"), False)
        art = back + head + (sk["wave"][0] if i == 4 else "")
        parts.append(f"{STAGES[i][2]}{art}{RST}" if color else art)
    return "  ".join(parts)


def skin(choice=""):
    """Sans argument : liste les sets (le choix actuel marqué d'une *). Sinon, choisit le set
    par son nom ou son numéro. Renvoie le texte à afficher ; ValueError si le choix est inconnu."""
    keys = list(SKINS)
    choice = choice.strip().lower()
    if not choice:
        cur = _load().get("skin") or DEFAULT_SKIN
        rows = []
        for i, key in enumerate(keys, 1):
            mark = "*" if key == cur else " "
            rows.append(f"{mark} {i}. {key:<11} {DIM}{SKINS[key]['desc']}{RST}\n        {skin_preview(key)}")
        return "\n".join(rows)
    if choice.isdigit() and 1 <= int(choice) <= len(keys):
        choice = keys[int(choice) - 1]
    if choice not in SKINS:
        raise ValueError(f"set inconnu : {choice} (au choix : {', '.join(keys)})")
    with _Locked():
        s = _load()
        s["skin"] = choice
        _save(s, time.time())
    return f"set {choice} : {skin_preview(choice)}"


class _Locked:
    """Verrou partagé entre toutes les sessions, pris uniquement pour écrire."""

    def __enter__(self):
        self.f = None
        try:
            import fcntl
            os.makedirs(os.path.dirname(STATE), exist_ok=True)
            self.f = open(STATE + ".lock", "w")
            fcntl.flock(self.f, fcntl.LOCK_EX)
        except Exception:
            pass
        return self

    def __exit__(self, *exc):
        if self.f:
            self.f.close()  # libère le verrou


def _load():
    try:
        try:
            f = open(STATE, encoding="utf-8")
        except FileNotFoundError:
            if not LEGACY_STATE:
                raise
            f = open(LEGACY_STATE, encoding="utf-8")
        with f:
            s = json.load(f)
    except Exception:
        import random
        now = time.time()
        s = {"name": random.choice(NAMES), "born": now, "xp": 0.0, "last_active": 0,
             "sessions": {}, "event": None}
    if "food" not in s:  # migration depuis l'ancien format basé sur last_fed
        s["food"] = max(0.0, FOOD_MAX - (time.time() - s.get("last_fed", time.time())) / FOOD_DECAY_S)
        s["food_t"] = time.time()
    s.setdefault("energy", 0.0)
    s.setdefault("energy_t", time.time())
    s.setdefault("feeds", [])
    return s


def _save(s, now):
    try:
        s["saved_t"] = now
        s["sessions"] = {k: v for k, v in s["sessions"].items() if now - v.get("seen", now) < 7 * 86400}
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        tmp = f"{STATE}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(s, f, separators=(",", ":"))
        os.replace(tmp, STATE)
    except Exception:
        pass


def _food(s, now):
    return max(0.0, s["food"] - max(0.0, now - s["food_t"]) / FOOD_DECAY_S)


def _energy(s, now):
    # Décroissance exponentielle, demi-vie 5 min
    return s["energy"] * 0.5 ** (max(0.0, now - s["energy_t"]) / 300)


def _stage(xp):
    idx = 0
    for i, st in enumerate(STAGES):
        if xp >= st[0]:
            idx = i
    return idx


# Prompt en cours : (secondes écoulées, humeur), du palier le plus haut au plus bas
PROMPT_STEPS = [(60 * 60, "eternal"), (30 * 60, "longwait"), (15 * 60, "impatient"), (7 * 60, "wait")]
PROMPT_STALE_S = 20 * 60  # sans activité de la session depuis, on le croit interrompu (Échap : pas de Stop)


def prompt(action, sid):
    """Note le début (start) ou la fin (stop) d'un prompt de la session sid (hook prompt-timer.py)."""
    now = time.time()
    with _Locked():
        s = _load()
        pr = {k: v for k, v in (s.get("prompts") or {}).items() if now - v < 12 * 3600}
        if action == "start":
            pr[sid] = now
        else:
            pr.pop(sid, None)
        s["prompts"] = pr
        _save(s, now)


def _fmt_wait(sec):
    m = int(sec // 60)
    return f"{m} min" if m < 60 else f"{m // 60}h{m % 60:02d}"


BUBBLE_S = 20  # durée d'affichage de la réaction à /feed dans la status line


def feed(snack=""):
    """Nourrit Oshi ; sa réaction s'affiche dans la bulle de la status line (et est renvoyée)."""
    txt = _react(snack)
    now = time.time()
    with _Locked():
        s = _load()
        s["bubble"] = {"txt": txt, "until": now + BUBBLE_S}
        _save(s, now)
    return txt


def _react(snack=""):
    import random
    now = time.time()
    snack = " ".join(snack.split())[:30]
    key = _norm(snack)
    if key in HELP_WORDS:
        return _help()
    new = False
    with _Locked():
        s = _load()
        egg = _stage(s.get("xp", 0)) == 0  # l'œuf n'a ni secrets ni caprices
        sid, sp = _special(key, _norm(s["name"])) if key and not egg else (None, None)
        food = _food(s, now)
        if sp and not sp.get("meal"):
            # Pas un repas : effet direct sur la faim (éventuellement négatif), jamais gavé
            kind = "special"
            s["food"], s["food_t"] = max(0.0, min(FOOD_MAX, food + sp.get("food", 0))), now
        elif not sp and not egg and 1 <= food < FOOD_MAX - 0.5 and random.randrange(DISLIKE_RATE) == 0:
            # Caprice : il boude la gamelle, ne mange rien (ni gain, ni compteur de gavage)
            kind = "dislike"
            mood, dislike = random.choice(FEED_DISLIKE)
            s["event"] = {"kind": mood, "until": now + 45}
        else:
            s["feeds"] = [f for f in s["feeds"] if now - f < 600] + [now]
            if food >= FOOD_MAX - 0.5:
                kind = "sick" if len(s["feeds"]) >= 3 else "full"
                s["event"] = {"kind": kind, "until": now + (180 if kind == "sick" else 60)}
            else:
                kind = "starving" if food < 1 else "ok"
                gain = sp.get("food", FEED_AMOUNT) if sp else FEED_AMOUNT
                s["food"], s["food_t"] = min(FOOD_MAX, food + gain), now
                s["event"] = {"kind": "eating", "until": now + 20}
        # Imprévus aléatoires (hors secrets) : jackpot très rare, sinon petite surprise
        surprise = None
        if not sp and kind in ("ok", "starving"):
            if random.randrange(JACKPOT_RATE) == 0:
                xp = random.choice((25, 50, 100))
                s["food"], s["xp"] = FOOD_MAX, s.get("xp", 0) + xp
                s["event"] = {"kind": "wow", "until": now + 30}
                surprise = random.choice(JACKPOT_LINES).replace("{xp}", str(xp))
            elif not egg and random.randrange(RANDOM_RATE) == 0:
                mood, surprise = random.choice(FEED_RANDOM)
                s["event"] = {"kind": mood, "until": now + 30}
        if sp and kind in ("special", "ok", "starving"):
            s["event"] = {"kind": sp["mood"], "until": now + sp["dur"], "sp": sid, "s": snack}
            found = s.setdefault("found", [])
            if sid not in found:
                found.append(sid)
                new = True
        else:
            sp = None
        _save(s, now)
    name = s["name"]
    if kind == "dislike":
        return dislike.replace("{s}", snack or "ça").replace("{n}", name)
    if sp:
        def fmt(x):
            return x.replace("{s}", snack).replace("{n}", name)
        out = f"*{fmt(random.choice(sp['act']))}* {fmt(random.choice(sp['reply']))}"
        if new:
            out += f" ✨ secret {len(s['found'])}/{len(SPECIALS)}"
        return out
    if surprise:
        return (surprise.replace("{s}", snack or "ça").replace("{n}", name)
                .replace("{x}", str(random.choice((0, 2, 3, 7, 8, 11, 42)))))
    if egg:
        act = random.choice(EGG_ACTS[kind]).replace("{s}", snack or "la gamelle")
        return f"*{act}* {random.choice(EGG_FEED[kind])}"
    if not snack:
        return random.choice(FEED_REPLIES[kind])
    # Réaction adaptée à la friandise : par type si on la reconnaît, sinon générique
    words = set(key.replace("-", " ").split())
    pool = []
    if kind in ("ok", "starving"):
        for kws, lines in FEED_KINDS:
            if any((kw in key) if " " in kw or len(kw) > 3 else (kw in words) for kw in kws):
                pool = lines
                break
    if not pool or random.random() < 0.25:
        pool = FEED_SNACK[kind] if random.random() < 0.75 else FEED_REPLIES[kind]
    txt = random.choice(pool).replace("{s}", snack)
    name = s["name"]
    acts = {"ok": ["attrape {s}", "renifle {s}", "croque {s}", "chipe {s}"],
            "starving": ["engloutit {s}", "se jette sur {s}"],
            "full": ["regarde {s} avec mépris", "ignore {s}"],
            "sick": ["fuit {s}", "regarde {s}, toute verte"]}[kind]
    return f"*{random.choice(acts).replace('{s}', snack)}* {txt}"


def _quota(d):
    """Le % le plus haut entre les fenêtres 5h et 7j, avec son heure de reset."""
    best = (0.0, "", "")
    for key, label in (("five_hour", "5h"), ("seven_day", "7j")):
        rl = (d.get("rate_limits") or {}).get(key)
        if not isinstance(rl, dict) or rl.get("used_percentage") is None:
            continue
        pct = float(rl["used_percentage"])
        if pct <= best[0]:
            continue
        reset, v = "", rl.get("resets_at")
        try:
            if isinstance(v, (int, float)) or str(v).isdigit():
                rt = datetime.fromtimestamp(float(v))
            else:
                rt = datetime.fromisoformat(str(v).replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
            reset = rt.strftime("%H:%M") if rt.date() == datetime.now().date() else rt.strftime("%a %H:%M")
        except Exception:
            pass
        best = (pct, label, reset)
    return best


def _vis(txt):
    """Largeur affichée (codes couleur ignorés, emojis = 2 colonnes)."""
    import unicodedata
    w, esc = 0, False
    for ch in txt:
        if esc:
            esc = ch != "m"
        elif ch == "\x1b":
            esc = True
        elif ch in "\ufe0f\u200d" or (ord(ch) >= 0x300 and unicodedata.combining(ch)):
            continue
        elif ord(ch) < 0x1100:
            w += 1
        else:
            w += 2 if ord(ch) >= 0x1F000 or unicodedata.east_asian_width(ch) in "WF" else 1
    return w


def render(d, width=None):
    """width : largeur dispo du terminal ; la bulle est tronquée pour ne jamais dépasser."""
    now = time.time()
    t = int(now)
    cw, cost = d.get("context_window") or {}, d.get("cost") or {}
    sid = str(d.get("session_id") or "?")
    tok = float(cw.get("total_output_tokens") or 0)
    added = float(cost.get("total_lines_added") or 0)
    removed = float(cost.get("total_lines_removed") or 0)
    lines = added + removed

    def apply(s):
        """Applique l'activité de cette session à l'état ; renvoie (à_écrire, urgent)."""
        prev = s["sessions"].get(sid, {"tok": 0, "lines": 0})
        if tok == prev["tok"] and lines == prev["lines"]:
            return False, False
        gain = max(0.0, tok - prev["tok"]) / 500 + max(0.0, lines - prev["lines"]) / 5
        s["sessions"][sid] = {"tok": tok, "lines": lines, "seen": now}
        urgent = False
        if gain > 0:
            if now - s.get("last_active", now) > 8 * 3600:
                s["event"] = {"kind": "reunion", "until": now + 25}
                urgent = True
            old_stage = _stage(s["xp"])
            day = time.strftime("%Y-%m-%d", time.localtime(now))
            if s.get("day") != day:
                s["day"], s["day_xp"] = day, 0.0
            earned = gain * (0.3 if _food(s, now) < 1 else 1.0)  # le ventre vide, il grandit mal
            earned = min(earned, max(0.0, DAILY_XP - s["day_xp"]))  # plafond quotidien
            s["xp"] += earned
            s["day_xp"] += earned
            s["energy"], s["energy_t"] = _energy(s, now) + gain, now
            s["last_active"] = now
            if _stage(s["xp"]) > old_stage:
                s["event"] = {"kind": "hatch" if old_stage == 0 else "evolve", "until": now + 60}
                urgent = True
        return True, urgent

    # Lecture sans verrou ; on ne verrouille, relit et écrit que si nécessaire
    s = _load()
    changed, urgent = apply(s)
    if changed and (urgent or now - s.get("saved_t", 0) >= SAVE_EVERY):
        with _Locked():
            s = _load()  # relu sous verrou pour ne rien écraser d'une autre session
            if apply(s)[0]:
                _save(s, now)
    food = _food(s, now)
    stage = _stage(s["xp"])

    # --- Humeur, selon ton activité ---
    ctx = float(cw.get("used_percentage") or 0)
    hour = time.localtime(now).tm_hour
    energy = _energy(s, now)
    idle = now - s.get("last_active", 0)
    usd = float(cost.get("total_cost_usd") or 0)
    dur_h = float(cost.get("total_duration_ms") or 0) / 3_600_000
    evd = s.get("event") or {}
    ev = evd.get("kind") if evd.get("until", 0) > now else None
    sp = SPECIALS.get(evd.get("sp")) if ev else None  # réaction secrète de /feed en cours
    quota, quota_win, quota_reset = _quota(d)
    behind = _update_poll(s, now)  # commits d'origin pas encore récupérés (pastille)
    # Prompt en cours (hook prompt-timer.py) : depuis combien de temps ?
    wait, wmood = 0.0, None
    started = (s.get("prompts") or {}).get(sid)
    if started:
        seen = s["sessions"].get(sid, {}).get("seen", 0)
        if now - max(started, seen) < PROMPT_STALE_S:
            wait = now - started
            wmood = next((m for lim, m in PROMPT_STEPS if wait >= lim), None)

    if ev:
        mood = ev
    elif quota >= 95:
        mood = "rage"
    elif quota >= 80 and (ctx < 80 or (t // 60) % 2):
        mood = "scold"
    elif ctx >= 80:
        mood = "stress"
    elif wmood and (wmood != "wait" or idle >= 12 or (t // 20) % 2):
        mood = wmood  # au premier palier, il alterne avec le boulot tant que ça produit
    elif idle < 12:
        mood = "hyper" if energy > 25 else "work"
    elif 1 <= hour < 7:
        mood = "sleep"
    elif food < 1:
        mood = "starving"
    else:
        # Humeurs « de fond » : elles tournent toutes les 2 min pour qu'il ne radote pas
        opts = []
        if food < 2:
            opts += ["hungry", "hungry"]
        if dur_h >= 3:
            opts.append("tired")
        if removed > 50 and removed > added:
            opts.append("grumpy")
        if usd >= 15:
            opts.append("broke")
        if idle > 20 * 60:
            opts.append("bored")
        if hour >= 23 or hour < 1:
            opts.append("sleepy")
        opts.append("happy" if food >= 3 and idle < 20 * 60 else "normal")
        if behind:
            opts.append("update")
        mood = opts[(t // 120) % len(opts)]

    talk, egg_pool = mood, None  # talk : humeur qui choisit les répliques (l'œuf garde celle du chat)
    xp_min, stage_name, col = STAGES[stage]
    sk = _skin(s)
    body = sk["bodies"][stage - 1] if stage else None
    k = t // 2  # pas d'animation : une image toutes les 2 s

    # --- Sprite (une ligne) ---
    if body is None:  # œuf : il se fissure en approchant de l'éclosion, puis tremble
        ratio = s["xp"] / STAGES[1][0]
        sprite = "(   )" if ratio < 0.4 else "( , )" if ratio < 0.75 else "(/,\\)"
        egg_pool = EGG_SAYS.get(mood) or EGG_SAYS["egg"]
        if ratio >= 0.75 and egg_pool is EGG_SAYS["egg"]:
            egg_pool = egg_pool + EGG_SAYS["cracking"] * 2  # près d'éclore, ça craque
        talk, mood, sp = mood, "egg", None
    else:
        face = {"reunion": "happy", "hatch": "happy", "evolve": "wow"}.get(mood, mood)
        if face not in FACES:
            face = "normal"
        if face in ("normal", "happy", "work", "bored") and t % 15 == 0:
            face = "blink"  # clin d'œil d'une seconde toutes les 15 s
        l, m, r = FACES[face]
        if face == "eating" and k % 2:
            m = "ᴗ"  # mâche
        if face == "rage" and k % 2:
            m = "O"  # hurle
        if face == "drunk" and k % 2:
            l, r = r, l  # yeux qui partent dans tous les sens
        if face == "spicy" and k % 2:
            m = "O"  # crache du feu
        if sk.get("faces"):
            l, m, r = (c.translate(sk["faces"]) for c in (l, m, r))
        e = EMOJI_FACES.get(face, "😺")
        # Pattes : levées quand il est content / excité / furieux, une fois sur deux
        wave, point = sk["wave"][0], sk["point"][0]
        arms = {"happy": wave, "reunion": wave, "hyper": wave, "evolve": wave, "hatch": wave,
                "rage": wave, "scold": point, "love": wave, "play": wave, "trip": wave,
                "root": point, "drunk": wave, "impatient": point}
        paw = arms.get(mood, "")
        if (k if mood in ("rage", "hyper", "play", "trip") else t // 4) % 2:
            paw = ""  # la patte se baisse
        back = body[0]
        heads = [h.format(l=l, m=m, r=r, e=e) for h in body[1:3]]  # (vers la droite, vers la gauche)
        if mood == "sleep":  # endormi, sans bouger
            back, heads, paw = "", [sk["sleep"]], ""

    # --- Effets animés (à côté de la tête) ---
    fx = ""
    fcol, frames = ("", sp["fx"]) if sp and sp.get("fx") else FX.get(mood, ("", None))
    if not sp and mood in sk.get("fx", {}):
        fcol, frames = "", sk["fx"][mood]
    if frames:
        fx = fcol + frames[k % len(frames)] + (RST if fcol else "")

    # Déplacement : aller-retour continu (un pas toutes les 3 s), quelle que soit l'humeur éveillée,
    # pour qu'un changement d'humeur ne le téléporte pas au bord gauche
    track = TRACK
    p = (t // 3) % (2 * track)
    base = p if p <= track else 2 * track - p
    left = p > track or p == 0  # en train de revenir vers la gauche
    if mood in ("sleep", "egg") or body is None:
        pos, left = 0, False
        if mood == "egg" and s["xp"] / STAGES[1][0] >= 0.4:
            pos = k % 2  # l'œuf tremble
    elif mood == "hyper":
        pos = min(track, base + [0, 1, 0, 1][k % 4])  # trottine en sautillant
    elif mood in ("sick", "rage", "spicy", "betrayed"):
        pos = max(0, base - k % 2)  # tremble sur place
    elif mood == "scared":
        pos, left = k % 2, False  # tapi au fond, il tremble
    elif mood == "drunk":
        pos = max(0, min(track, base + [0, 1, 2, 1, 0, -1][k % 6]))  # zigzague
        left = (k * 5) % 7 < 3  # ne sait plus où il va
    elif mood in ("play", "trip"):
        p2 = t % (2 * track)  # zoomies : un pas par seconde
        pos, left = (p2, False) if p2 <= track else (2 * track - p2, True)
    else:
        pos = base
    if body is not None:
        head = heads[-1] if left else heads[0]
        if sk.get("trail") and back.endswith(" ") and pos % 2:
            back = " " + back[:-1]  # la trace avance d'un cran à chaque pas
        if mood != "sleep":
            head = _gaze(head, sk.get("gaze"), left)
        if left:
            # ᓚ₍ ^•ω•^ ₎ﾉ  ->  \₍ ^•ω•^ ₎ᓗ : l'arrière passe à droite, retourné, la patte à gauche
            lpaw = {sk["wave"][0]: sk["wave"][1], sk["point"][0]: sk["point"][1]}.get(paw, paw)
            sprite = lpaw + head + back[::-1].translate(str.maketrans(sk["mirror"]))
            # Garde la tête à la même colonne : l'arrière passe derrière, la patte devant
            pos = max(0, pos + _vis(back) - _vis(lpaw))
        else:
            sprite = back + head + paw

    # Bulle : une réplique toutes les 30 s, deux répliques puis une pause (en rage : toutes les 8 s)
    say = ""
    bub = s.get("bubble") or {}
    live = bub.get("until", 0) > now and bub.get("txt")
    pool = None if live else sp["say"] if sp else egg_pool or SAYS.get(mood)
    if live:
        say = (PINK, bub["txt"])  # réaction à /feed
    speed = 8 if talk == "rage" or sp else 30
    if pool and (sp or talk in ("rage", "scold", "impatient", "longwait", "eternal") or (t // 30) % 3 != 2):
        txt = pool[((t // speed) * 2654435761 >> 8) % len(pool)]  # tirage pseudo-aléatoire stable sur le créneau
        txt = (txt.replace("{cost}", f"{usd:.0f}$").replace("{pct}", f"{quota:.0f}%")
               .replace("{win}", quota_win).replace("{reset}", quota_reset or "le reset")
               .replace("{s}", str(evd.get("s") or "ça")).replace("{n}", s["name"])
               .replace("{wait}", _fmt_wait(wait)).replace("{upd}", str(behind)))
        bcol = RED if talk in ("rage", "scold") else ""
        say = (bcol, txt)

    # Infos : nom, stade, nourriture, progression
    nf = int(round(food))
    hearts = (RED if food < 1 else PINK) + "♥" * nf + DIM + "♡" * (5 - nf) + RST
    nxt = STAGES[stage + 1][0] if stage + 1 < len(STAGES) else None
    prog = ""
    if nxt:
        filled = int((s["xp"] - xp_min) / (nxt - xp_min) * 6)
        prog = f" {GRN}{'▰' * filled}{DIM}{'▱' * (6 - filled)}{RST}"
    age = max(0, int((now - s.get("born", now)) // 86400))
    dot = UPDATE_DOT + " " if behind else ""  # pastille : une mise à jour d'Oshi attend (git pull)
    info = f"{dot}{col}{s['name']}{RST} {hearts}{prog} {DIM}j{age}{RST}"

    # Assemblage : infos fixes à gauche, le pet se balade dans une zone fixe, puis la bulle
    esc = MOOD_ESC.get(mood)
    pcol = esc[k % len(esc)] if esc else col
    if stage == len(STAGES) - 1:
        pcol = "\x1b[1m" + pcol  # le chat légendaire reste en gras
    # L'effet reste devant elle : à droite quand elle va à droite, à gauche quand elle revient
    # (marge de FX_W + 1 à gauche de la piste pour qu'il tienne même au bord)
    pet = f"{pcol}{sprite}{RST}"
    margin = FX_W + 1
    if fx and left:
        cell = " " * max(0, margin + pos - _vis(fx) - 1) + fx + " " + pet
    else:
        cell = " " * (margin + pos) + pet + (" " + fx if fx else "")
    # Zone du pet juste assez large pour son stade (balade + sprite + effets)
    if body is None:
        zone = margin + 1 + 5 + 1 + FX_W
    else:
        widest = body[0] + max((h.format(l="•", m="ω", r="•", e="😺") for h in body[1:3]), key=_vis)
        widest += sk["wave"][0] + " "  # +1 : décalage du regard
        zone = margin + track + _vis(widest) + 1 + FX_W
    line = f"{info} {cell}" + " " * max(1, zone - _vis(cell))
    if say:
        bcol, txt = say
        room = (width or 10**6) - _vis(line) - 4  # « » + espaces
        if room >= 8:
            if len(txt) > room:
                txt = txt[: room - 1].rstrip() + "…"
            line += f"{DIM}«{RST} {bcol}{txt}{RST} {DIM}»{RST}"
    return line.rstrip()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) >= 2 and sys.argv[1] == "feed":
        print(feed(" ".join(sys.argv[2:])))
    elif len(sys.argv) == 4 and sys.argv[1] == "prompt" and sys.argv[2] in ("start", "stop"):
        prompt(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 2 and sys.argv[1] == "update-check":
        print(update_check(sys.argv[2:3] != ["local"]))
    elif len(sys.argv) >= 2 and sys.argv[1] == "skin":
        try:
            print(skin(" ".join(sys.argv[2:])))
        except ValueError as e:
            sys.exit(str(e))
