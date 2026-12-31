<img src="logo.svg" alt="Düppel" width="328">

# Düppel

Essayer et tester l'interface d'une application Mac sans Mac, pendant qu'une IA la développe.

*Düppel lets an AI agent test the web interface of a Mac app on Linux, without a Mac. The tool and its documentation are in French.*

Une application Mac ne s'ouvre pas dans le cloud, où travaillent beaucoup d'agents. Sur un Mac, la tester prend l'écran et la souris. Düppel coupe le problème en deux :

- **sur le Mac**, une fois, il fait tourner l'application cachée, sur des données fictives, et note ses réponses ;
- **partout ailleurs**, il ouvre la vraie interface dans un navigateur et répond à la place de l'application.

L'agent peut alors cliquer partout, comparer l'avant et l'après de chaque modification, et corriger, sans occuper votre ordinateur. Vous ouvrez la même interface dans votre navigateur. La page de présentation, avec des images : [duppel.gildas.fyi](https://duppel.gildas.fyi).

## Pour quelles applications

**Il faut que l'interface soit une page web**, affichée dans la fenêtre par une `WKWebView`, et que tout ce qu'elle demande à l'application passe par un seul endroit. Une interface en SwiftUI ou en AppKit ne s'essaie pas ainsi. Le détail des conditions, et des applications auxquelles Düppel ne convient pas, est dans [METHODE.md](METHODE.md), « L'architecture que cela impose ».

## Premier essai

Le dépôt contient une petite application de tâches, inventée, déjà branchée. Il faut Python 3.10 ou plus récent, et git.

Le copier, puis entrer dans son dossier ; toutes les commandes qui suivent s'y lancent :

```bash
git clone https://github.com/gildasfremont/duppel.git
cd duppel
```

Sur un Mac :

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install playwright
playwright install webkit
```

Sous Linux, rien à préparer : le premier outil qui en a besoin installe ce qui manque (voir « À savoir avant de le lancer »). Pour garder le Python du système intact, créez d'abord le même environnement virtuel que sur un Mac.

Vérifier que le faux Mac répond comme le vrai (quelques secondes) :

```bash
python3 methode/faux_mac.py exemple/contrat/app.json
```

Ouvrir l'interface pour s'en servir ; la commande donne une adresse à ouvrir dans un navigateur, puis rend la main en quelques secondes. La page reste servie par un serveur en arrière-plan, qui se ferme seul après 30 minutes sans personne pour la regarder ; pour le fermer tout de suite :

```bash
python3 methode/fenetre.py exemple/contrat/app.json
python3 methode/fenetre.py --arreter
```

Laisser l'outil cliquer sur tout, dans chaque écran et chaque taille de fenêtre (une à plusieurs minutes) :

```bash
python3 methode/interface.py exemple/contrat/app.json
```

## Sur votre application

Avec Claude Code, déclarez le serveur MCP, une fois pour tous vos projets :

```bash
claude mcp add --scope user duppel -- python3 <chemin de ce dépôt>/methode/serveur_mcp.py
```

Si vous avez créé un environnement virtuel, remplacez `python3` par `<chemin de ce dépôt>/.venv/bin/python3`.

Demandez ensuite à l'agent, dans votre projet : « Utilise Düppel pour tester cette app. » Il lit le guide, dit si l'application s'y prête, puis la branche réglage par réglage. Tout autre agent qui parle MCP peut s'en servir, et chaque outil se lance aussi à la main. La marche à suivre est dans [METHODE.md](METHODE.md), « La reprendre pour une autre application ».

## À savoir avant de le lancer

Düppel exécute du code sur votre machine. Voici ses effets :

- il lance votre application cachée, quand vous essayez le côté Mac. Ses actions sont réelles, sur les données que vous lui donnez : prenez des données fictives. Le réglage `bac` l'enferme (`sandbox-exec`) : elle ne lit plus votre dossier personnel hors du projet, n'écrit que dans les dossiers temporaires, ne joint ni vos contacts, ni votre agenda, ni vos photos, ni le trousseau, et ses connexions sortantes sont refusées. Ce n'est pas une coupure totale du réseau : les noms de domaine se résolvent encore, et elle peut ouvrir un port sur votre poste ;
- sous Linux, s'il manque Playwright ou WebKit, le premier outil qui en a besoin les installe : Playwright par `pip` dans le Python qui le lance (avec `--break-system-packages` si la distribution protège le sien), les bibliothèques du système par `apt-get`, en administrateur ou par `sudo` sans mot de passe, et WebKit depuis le site de Playwright, ou, s'il est refusé, depuis l'image Playwright de Microsoft (`mcr.microsoft.com`). Sur un Mac, rien ne s'installe seul : l'outil dit la commande à lancer ;
- sur un Mac, il compile une petite bibliothèque (`methode/invisible.m`) et la charge dans le WebKit de Playwright, pour que sa fenêtre reste transparente. Il ne touche pas à Safari ;
- `fenetre` laisse tourner un serveur en arrière-plan, un seul par poste, qui n'écoute que votre poste (`127.0.0.1`). Il se ferme après 30 minutes sans personne pour regarder la page, ou par `fenetre.py --arreter` ; son adresse et son journal sont dans le dossier temporaire (`duppel-atelier-<vous>`) ;
- les comparaisons d'écrans gardent leurs images dans le dossier temporaire, pour les 10 dernières versions ;
- `installer` écrit dans votre projet : `outils/duppel`, `.claude/skills` et `.mcp.json` ;
- `ensemble`, pour que plusieurs agents travaillent ensemble, commite et pousse la branche courante de votre projet, jamais une autre. Sur la branche principale, il refuse sans votre demande. La phrase qu'un agent annonce devient un fichier `travaux/*.json` et un message de commit : publics si votre dépôt l'est ;
- `ensemble` et la page d'essai (`fenetre`, toutes les 10 s tant qu'on la regarde) lisent les branches de votre dépôt distant, rangées à part (`refs/duppel/*`) ; pour fusionner, `ensemble` (en prenant le travail des autres) et la page d'essai complètent un clone écourté. `attente`, et le bouton « Mettre à jour » de la page, écrivent `attente.json` dans votre projet. Les autres outils ne joignent pas le réseau ;
- au démarrage, le serveur MCP demande au dépôt d'où vous avez copié Düppel (`git ls-remote`, sur GitHub si vous l'avez pris ici) s'il a une version plus récente ; si oui, il la reçoit dans un dossier temporaire pour dire ce qui a changé ;
- sous Linux, les installations ci-dessus téléchargent leurs paquets. Aucune autre donnée ne part.

Les réponses notées sont enregistrées avec votre projet. Si vous avez pris de vraies données, elles y sont aussi.

`methode/symboles.py` fait dessiner par macOS les icônes SF Symbols que votre interface demande. Ces dessins appartiennent à Apple, qui en limite l'usage : lisez sa licence avant de les publier. Ce dépôt n'en contient aucun.

## État du projet

C'est un projet personnel, publié tel quel, sans garantie ni promesse de suivi. Ses noms et ses réglages peuvent changer sans préavis.

Ce dépôt est une copie, refaite à chaque avancée depuis le dépôt où l'outil se développe. Une demande de fusion ne peut donc pas y être acceptée directement ; une *issue* qui décrit le cas est la bienvenue, sans certitude de réponse.

Düppel n'est lié ni à Apple, ni à Anthropic, ni à Microsoft.

## Licence

[MIT](LICENSE) : vous pouvez l'utiliser, le modifier et le redistribuer, même dans un produit payant, en gardant la mention de l'auteur.

Les polices de `methode/` (`police.woff2`, `police-chasse-fixe.woff2`) ne sont pas sous MIT : chacune garde sa licence, posée à côté d'elle (`police-licence.txt`, `police-chasse-fixe-licence.txt`).
