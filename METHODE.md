# La méthode

Le texte de référence de Düppel. Pour le découvrir et faire un premier essai : [README.md](README.md). L'outil `guide` du serveur MCP lit ce texte section par section.

Düppel teste une application Mac développée avec une IA, en deux moitiés. Tout ce qui dépend de la machine se vérifie sur le Mac, application cachée. Tout ce qui se voit et se clique se vérifie sous Linux, dans une machine du cloud, sans Mac.

Les outils sont dans `methode/`. `exemple/` est une petite application de tâches, inventée, qui sert à les voir marcher.

## Le problème

Une IA écrit du code vite, et elle a besoin de savoir aussi vite si ce code marche. Pour un site web, elle ouvre un navigateur dans sa machine du cloud, clique, regarde, recommence. Pour une application Mac, ce chemin est fermé, pour trois raisons.

- **Le cœur de l'application est lié à l'ordinateur.** Écrit en Swift, ou relié d'une autre façon à macOS (des fichiers, un appareil, une autorisation du système), il ne tourne que sur un Mac. Les machines du cloud où travaille une IA, celles de Claude par exemple, sont sous Linux.
- **L'essayer prend l'écran.** Un essai qui ouvre la fenêtre, déplace la souris et tape au clavier empêche la personne de se servir de son ordinateur. Il ne peut donc ni durer, ni se répéter à chaque changement, ni se faire à plusieurs en même temps.
- **Les essais écrits comme des parcours meurent avec l'écran qu'ils décrivent.** « Cliquer sur le deuxième bouton, puis vérifier que le panneau de droite s'ouvre » devient faux dès que l'interface change. Or, avec une IA, elle change souvent.

## L'idée

Tout repose sur une coupure et sur ce qui passe à travers.

```
        SUR LE MAC                                        DANS LE CLOUD (LINUX)

   ┌──────────────────┐                                 ┌──────────────────┐
   │ interface (web)  │                                 │ interface (web)  │   la même,
   └────────┬─────────┘                                 └────────┬─────────┘   au fichier près
            │  contrat                                           │  contrat
   ┌────────┴─────────┐        relevé des réponses      ┌────────┴─────────┐
   │ le vrai cœur     │ ──────────────────────────────▶ │ le faux Mac      │
   └──────────────────┘                                 └──────────────────┘

   Le cœur tient-il le contrat ?                         L'interface tient-elle debout ?
```

L'interface est une page web. Le cœur est un programme Mac. Entre les deux, un seul passage, décrit par un **contrat** : la liste des *objets* que l'interface peut lire et des *actions* qu'elle peut demander. Chaque côté se teste alors seul, face au contrat.

Il reste à répondre pour le Mac quand il n'est pas là. Sur le Mac, on note ce que la vraie application répond, sur des données fictives : c'est le **relevé**. Dans le cloud, un petit programme sert ce relevé à la vraie interface : c'est le **faux Mac**. L'interface ne voit pas la différence.

Un faux Mac peut mentir, et des essais réussis devant un menteur ne prouvent rien. C'est pourquoi **les mêmes essais se jouent contre le vrai et contre le faux** : la même action doit rendre la même chose, changer les mêmes objets et leur donner la même valeur. C'est la pièce qui fait tenir les autres.

### Tester des règles, pas des parcours

Aucun essai ne nomme un écran, un bouton ou une suite de clics. Cela vaut des deux côtés.

- **Côté Mac**, un essai dit : « depuis ce lieu, cette action change ces objets, et aucun autre ». Un *lieu* est une situation de l'application, atteinte par des actions du contrat.
- **Côté interface**, l'outil trouve seul tout ce qui s'offre au clic, clique, et applique des règles vraies pour n'importe quelle interface : un bouton visible s'atteint, un clic a un effet, rien ne se cache sous les boutons de la fenêtre.

L'interface peut donc être refaite de fond en comble sans qu'un seul essai soit à réécrire. Seul un changement du contrat en demande, et un changement du contrat mérite qu'on s'y arrête.

## L'architecture que cela impose

La méthode ne s'ajoute pas à n'importe quelle application. Elle exige quatre choses.

| Exigence | Raison |
|---|---|
| **L'interface est une page web**, affichée dans la fenêtre Mac par une `WKWebView` (la vue de macOS qui affiche du web avec le moteur de Safari, WebKit) | WebKit existe aussi sous Linux. Une interface écrite avec les outils d'Apple (SwiftUI, AppKit) ne se dessine que sur un Mac |
| **Un seul passage entre l'interface et le cœur**, avec trois gestes : lire un objet, le suivre, faire une action | Ce qui passerait à côté ne serait ni vérifié sur le Mac, ni imité par le faux Mac |
| **Le cœur décide, l'interface montre.** L'endroit où l'on se trouve dans l'application est lui-même un objet du contrat | Un lieu doit s'atteindre sans interface, pour que le Mac puisse le relever |
| **Le cœur sait repartir à neuf** sur des données fictives, à une heure donnée | Un essai qui dépend de ce que le précédent a laissé, ou du jour qu'il est, échoue sans qu'on sache pourquoi |

Le prix est réel. Une interface web dans une application Mac doit reproduire elle-même ce que les composants d'Apple donnent d'office : l'aspect des contrôles, les menus, une partie du clavier et de l'accessibilité. Il faut aussi écrire deux fois l'effet de chaque action, une fois en vrai dans le cœur, une fois en abrégé pour le faux Mac.

Ce prix se justifie quand l'interface change souvent et qu'une IA fait l'essentiel du travail, puisqu'elle peut alors essayer l'interface seule, autant de fois qu'il le faut, sans attendre un Mac.

### Applications auxquelles elle ne convient pas

- **Celles dont l'interface est en SwiftUI ou en AppKit**, et doit le rester. Rien de ce qui se voit ne se testerait dans le cloud. La moitié Mac garde un intérêt si le cœur est bien séparé.
- **Celles dont l'intérêt est dans le geste ou dans l'image** : dessin, montage, jeu, 3D. Les règles générales disent qu'un clic agit, pas qu'un trait suit la main.
- **Celles qui vivent dans le système** : une extension du Finder, un économiseur d'écran, un utilitaire qui n'est qu'un menu dans la barre du haut. Presque tout y est hors de portée des outils d'ici.
- **Celles qui n'ont presque pas de cœur lié au Mac.** Une page web ordinaire suffit, avec les outils du web.
- **Les très petites**, faites une fois et rarement reprises. Le contrat, le relevé et les règles coûteraient plus que l'application.

## Les pièces

L'application d'exemple est une liste de tâches ordinaire. Elle ne sert pas à s'organiser : elle réunit les cas qu'on retrouve dans la plupart des applications.

| Cas | Dans l'exemple |
|---|---|
| Des panneaux | Les listes à gauche, le détail d'une tâche à droite |
| Des modales, l'une sur l'autre | Modifier une tâche, puis confirmer sa suppression |
| Un menu et son sous-menu | ⋯ sur une tâche, puis « Déplacer vers » |
| Un historique | Revenir et avancer, comme dans un navigateur |
| Une action qu'on reprend | Annuler après une suppression |
| Une recherche | En haut à droite |
| Un état vide | La liste « Un jour peut-être » |
| Un calendrier | Les tâches posées sur leur date |
| Une barre qui flotte sur une liste qui défile | « Nouvelle tâche » |
| Une mise en page qui change avec la fenêtre | Étroite, le détail prend la place de la liste ; en plein écran, la colonne de gauche remonte |

Son cœur, en Swift, garde tout en mémoire : il répond pour de vrai à l'interface, et n'écrit rien sur le disque. Les exemples ci-dessous viennent d'elle.

### Le contrat

Un fichier (`exemple/contrat/contrat.json`), écrit une fois, vérifié des deux côtés :

```json
"objets": {
  "historique": {"champs": {"retour": "oui-non", "avance": "oui-non"}}
},
"actions": {
  "tache.modifier": {"args": {"id": "texte", "titre": "texte", "liste": "texte", "note": "texte?", "echeance": "texte?"},
                     "change": ["taches", "modale"],
                     "refus": ["introuvable", "invalide"]}
}
```

Il se lit ainsi : modifier une tâche demande son identifiant, un titre et une liste ; cela peut changer les tâches et fermer la modale, rien d'autre ; l'application peut refuser pour deux raisons nommées. `change` est une permission, donc une limite : une action qui touche un objet qu'elle n'annonce pas est une faute.

Les types sont `texte`, `nombre`, `oui-non`, `liste` et `objet`. Un `?` à la fin permet l'absence. Plusieurs types se séparent par `|` : `texte|nombre|oui-non`.

Un objet qui n'est qu'une valeur (une version, un réglage, une traduction) porte `valeur` à la place de `champs` : `"version": {"valeur": "texte"}`, `"reglage": {"params": {"cle": "texte"}, "valeur": "texte|nombre|oui-non?"}`. Il se lit, se juge (M1, F2), se relève et se sert à la page comme les autres ; une règle le change en lui donnant une nouvelle valeur (`m.zoom += 1`). C'est la forme des canaux d'Electron et des commandes Tauri qui rendent un texte, un nombre ou un oui-non.

### Les essais

Un fichier aussi (`exemple/contrat/essais.json`), avec trois listes :

- **les lieux** : des suites d'actions qui mènent à une situation, par exemple « le calendrier » ou « une suppression à confirmer ». Le premier est l'état de départ, sans aucune action ;
- **les essais** : une action, le lieu d'où elle part, ce qu'elle rend, les objets qu'elle change ;
- **les lectures** : les objets qui se demandent avec une clé, comme les jours fériés d'une année.

Un argument s'écrit `$taches.0.id` : la première tâche, *telle que l'application vient de la donner*. Aucune donnée n'est recopiée à la main dans un essai.

Certains objets bougent sans qu'aucune action n'y soit pour rien, ou dépendent du Mac où l'on est, comme le premier jour de la semaine réglé dans macOS. On les déclare *ambiants* : leur forme est vérifiée, leur valeur ne l'est pas, et le relevé en garde une d'exemple.

### Le relevé, à une heure figée

`exemple/contrat/releve.json` garde ce que le vrai Mac a répondu dans chaque lieu, et la nouvelle valeur de ce que chaque essai a changé. Il s'écrit par une commande et ne se retouche jamais à la main.

L'application d'essai reçoit l'heure au lieu de la demander au système, et le navigateur de l'essai part de cette même heure. Sans cela, une tâche « pour demain » deviendrait en retard à mesure que le relevé vieillit, et l'interface s'essaierait sur une situation qui n'a jamais existé.

Le relevé contient aussi deux mesures prises sur la vraie fenêtre : la place des trois boutons de couleur, et la plus petite taille permise.

### Le faux Mac

`methode/faux-mac.js` est général : il sert le relevé, retient ce que l'interface suit, et lui redit ce qui change. L'effet de chaque action est écrit par l'application, une règle courte par action (`exemple/contrat/regles.js`).

Certaines règles ont besoin d'une mémoire qu'aucun objet ne donne : pour revenir en arrière, il faut savoir d'où l'on vient. Le faux Mac se rend donc dans un lieu par le même chemin que le vrai, action après action, puis s'en remet au relevé. Au passage, on vérifie que ce chemin l'a mené au bon endroit : c'est ce qui prouve que plusieurs actions de suite s'enchaînent comme sur le vrai Mac.

Quand l'interface demande une chose que le relevé ne contient pas, le faux Mac ne l'invente pas et ne se tait pas : l'essai échoue en disant quelle lecture ajouter.

### Simuler l'extérieur

Certaines actions sortent de l'application : envoyer un courriel, se connecter à un service, ouvrir le micro. Dans le cloud, il n'y a ni micro ni messagerie, et c'est normal. L'écran, lui, doit s'essayer jusqu'au bout, réussite et échecs. Ces actions se simulent donc : rien ne part, et la page le dit.

L'application les déclare dans un fichier, que sa fiche nomme (`"simulations": "externe.json"`). L'exemple est `exemple/contrat/app-externe.json` : une connexion, un envoi, une dictée.

```json
"actions": {
  "envoi.lancer": {
    "imite": "l'envoi d'une liste par courriel",
    "avant": [{"action": "envoi.ouvrir"}],
    "args": {"vers": "sacha@exemple.fr"},
    "issues": {
      "envoyé": "L'envoi avance, puis arrive.",
      "adresse refusée": "Refusé tout de suite : l'adresse n'existe pas.",
      "coupure en route": "L'envoi commence, puis la connexion tombe."
    }
  }
}
```

- `issues` : les réactions possibles, chacune avec sa phrase. La première est celle par défaut. `avant` et `args` disent comment l'essayer : ils servent à la vérification.
- `regles` : le fichier des règles de ces actions. La règle reçoit l'issue choisie en quatrième argument. Pour une action qui dure, `f.plusTard("envoi", 700, (m) => …)` pose une étape, et `f.arreter("envoi")` les retire quand on annule.
- `contrat` et `depart` : seulement si le cœur ne connaît pas encore ces objets et ces actions. Le contrat du vrai cœur et le relevé restent intacts, et `cote_mac.py` ne juge pas cette part. Une fois le cœur écrit, elle passe dans le contrat ordinaire.

**Quelles actions simuler :** toutes celles qui dépendent du réseau, d'un appareil, d'une autorisation du système ou d'une autre application, et celles qui durent. Pour chacune, se demander comment elle réussit, comment elle est refusée tout de suite, et comment elle casse en route. `faux_mac.py` nomme celles que le contrat marque `mac` et que rien ne simule.

Il vérifie aussi chaque issue (F4) : elle va jusqu'au bout, reste dans les limites du contrat, et ne se confond avec aucune autre. Il ne vérifie pas que le vrai service réagirait ainsi : une simulation est une hypothèse, écrite par celui qui développe.

Une personne et une session ont le même pouvoir, chacune à sa manière :

| | La personne (`fenetre.py`) | La session (`piloter.py`) |
|---|---|---|
| Savoir que c'est simulé | Un bandeau, sous la barre « Essai » | La réponse à chaque geste : « SIMULÉ, rien n'est parti », avec les autres issues |
| Choisir la réaction | « Choisir le résultat », dans le bandeau | `issue envoi.lancer > coupure en route` |
| Remplir un formulaire | Il se remplit seul ; le bandeau propose les autres jeux | `remplir Compte expiré` |
| Attendre | Les étapes durent, comme en vrai | `finir` mène à la fin tout de suite |
| Aller droit au but | | `faire <action> <args>`, sans passer par l'écran |

Sans geste, `piloter.py` donne d'un coup toutes les actions simulées, leurs issues et les jeux de données.

### Des données fictives

Le relevé se prend sur des données fictives, et les formulaires se remplissent avec des jeux déclarés au même endroit que les simulations :

```json
"remplir": [
  {"nom": "Compte normal", "champs": {"username": "camille@exemple.fr", "current-password": "tournesol"}},
  {"nom": "Compte expiré", "champs": {"username": "ancien@exemple.fr", "current-password": "coquelicot"},
   "issues": {"compte.connecter": "compte expiré"}}
]
```

Un champ se reconnaît à son `autocomplete`, à son `name` ou à son `id`. Le premier jeu remplit seul les champs vides qui apparaissent, une fois : une valeur qu'on tape ou qu'on efface reste comme on l'a laissée. Un jeu peut porter ses `issues` : choisir « Compte expiré » suffit pour voir la connexion refusée.

L'esprit : qu'on entre dans l'application comme si quelqu'un s'en servait depuis des mois, sans rien avoir à inventer. Ce sont des conseils ; aucun outil ne les impose.

| Conseillé | Déconseillé |
|---|---|
| Des noms, des titres et des dates plausibles, qui racontent une même vie | « Test 1 », « aaa », du faux latin |
| Les extrêmes à côté de l'ordinaire : un titre très long, un champ absent, une liste vide, une liste pleine | Que des cas propres et de la même longueur |
| Des dates placées autour de l'heure figée : hier, aujourd'hui, dans un mois | Des dates loin de cette heure |
| Un jeu par situation : compte normal, vide, plein, expiré, refusé | Un seul compte, qui réussit toujours |
| Des adresses en `exemple.fr` ou `example.com`, le numéro de carte d'essai que publie le service de paiement | De vraies données : rien ne les vérifie ici, donc elles n'apportent rien, et elles partent avec le dépôt et avec la page qu'on partage |

Une personne qui préfère ses vraies données les met : c'est son choix. La session le lui dit une fois, sans bloquer.

### L'essai d'interface

`methode/interface.py` ouvre la vraie interface dans WebKit, dans chaque lieu du relevé, et clique avec une souris simulée, à la place exacte de chaque élément. Cinq règles, sans aucune connaissance de l'application :

| | Règle | Exemple de faute trouvée |
|---|---|---|
| **R1** | Ce qui s'offre au clic s'atteint : ni couvert, ni hors de la fenêtre | Un bandeau posé sur le dernier bouton d'une petite fenêtre |
| **R2** | Un clic a un effet : une demande au Mac, ou l'écran change | Un bouton qui n'est plus relié à rien |
| **R3** | Ce qui part au Mac est au contrat, et l'interface ne mène pas ailleurs | Une action renommée d'un seul côté |
| **R4** | Aucune erreur, aucun lieu vide, aucun texte présent dans la page qui ne se dessine pas, aucun `null`, `undefined` ou `{variable}` à l'écran ni dans les noms lus par l'accessibilité | Une note absente, affichée « null » ; « Tâche confiée à {qui} » ; un titre blanc sur blanc |
| **R5** | Rien ne se trouve sous les boutons de la fenêtre | Un titre qui passe sous le bouton rouge |

Ces règles demandent quelques distinctions, sans quoi elles accuseraient des interfaces saines.

- **Une ligne sous une barre flottante** n'est pas couverte si un défilement la dégage. L'outil fait défiler avant de juger, mais seulement ce qu'une personne pourrait faire défiler. La barre doit aussi se voir : une bande transparente avale le clic d'un bouton qu'on croit libre, et c'est une faute.
- **Une modale couvre la fenêtre exprès.** Elle est donc un objet du contrat, vide quand elle est fermée, et la fiche la déclare comme *calque*. L'outil juge ce qu'elle offre, la ferme par le faux Mac, puis juge la fenêtre qu'elle couvrait. Un bouton couvert qui disparaît avec elle lui appartenait : c'est une faute.
- **Un menu qui n'existe que dans l'interface** n'est pas au contrat. L'interface déclare alors inerte (`inert`) tout ce qu'il couvre. Le clavier et les lecteurs d'écran en ont besoin aussi.
- **Le survol n'est pas l'effet d'un clic**, ni le focus que ce clic donne à un bouton.
- **Des accolades montrées exprès** (un modèle de texte qu'on apprend à écrire, par exemple) ne sont pas une variable oubliée : la fiche le dit (`"accoladesVoulues": true`), et R4 ne les relève plus.
- **Un texte se dessine s'il change l'image.** Dans chaque état au repos, l'outil photographie la place de chaque texte qui devrait se voir, rend son encre transparente, et photographie de nouveau : deux photos identiques, et le texte ne se voyait pas. Un texte pâle se dessine. Un bloc rendu transparent exprès (`opacity: 0`) ne compte pas : c'est une façon courante de cacher. Un texte qui finit par se dessiner, au plus tard une seconde après le calme, l'était en retard : l'outil le dit à part, sans en faire une faute.
- **Un choix déjà fait n'attend aucun effet** : l'onglet choisi (`aria-selected`), le bouton radio coché, la page où l'on est (`aria-current`). Le cliquer ne fait rien, et c'est normal. Une case à cocher et un bouton qui s'enfonce (`aria-pressed`) changent à chaque clic : eux restent jugés.
- **Une interface faite de plusieurs pages**, une page hôte et des pages emboîtées (`iframe`), s'essaie entière, telle que la fenêtre la montre. Les boutons de chaque cadre se cherchent dans le cadre, leur place se compte dans la fenêtre, et un calque de la page hôte posé sur un cadre couvre ses boutons. Un seul faux Mac, dans la page hôte : chaque cadre lui parle et reçoit ses propres réponses.
- **Une fenêtre que le Swift assemble de plusieurs pages**, chacune dans sa vue web, côte à côte ou l'une sur l'autre, n'a aucune page qui contienne les autres. Düppel refait alors la fenêtre : il fabrique la page hôte et y pose chaque page à la place que la vraie fenêtre lui donnait. Ensuite, tout se passe comme pour des pages emboîtées : une page posée par-dessus une autre couvre ses boutons, même transparente, comme une vue de macOS qui reçoit les clics sur toute sa surface (voir « Une fenêtre faite de plusieurs vues web »).

La plupart des états d'une application s'atteignent par le contrat, et un seul clic par lieu les explore. Les états propres à l'interface, comme un sous-menu, demandent plusieurs clics de suite. La fiche dit combien, forme par forme et lieu par lieu.

### Savoir avant de modifier

Une remarque sur l'application n'a pas toujours la même conséquence. Une couleur, un mot, une disposition se changent dans l'interface et se voient aussitôt. Une donnée que le cœur ne donne pas, ou une action qu'il ne sait pas faire, demandent de recompiler. La personne qui commente a besoin de le savoir avant, pas en attendant.

`methode/prevoir.py` classe chaque remarque avant qu'on touche au code. La session dit ce que la remarque demande, des noms du contrat ou des fichiers ; l'outil répond, avec la phrase à dire à la personne.

| Verdict | Quand | Suite |
|---|---|---|
| Immédiat | Le relevé montre que le cœur fait déjà tout ce qu'il faut | La session le fait, sans attendre |
| Recompilation | Seul le cœur change | Elle ne compile pas sans accord, et regroupe : une compilation pour toutes les remarques, au moment que la personne choisit |
| Les deux | Un objet, un champ ou une action manquent au contrat, ou les deux côtés changent | L'écran d'abord, devant le faux Mac, en disant ce qui est simulé ; le cœur ensuite |
| Sans effet | Des essais, de la documentation | |
| Inconnu | Un nom au contrat que le relevé n'a jamais montré, un fichier que la fiche ne range pas | Lire le code avant d'annoncer |

Être au contrat ne suffit pas : on peut y avoir écrit un champ avant que le cœur ne le donne. C'est le relevé qui fait foi. Et le contrat ne dit que des noms : une valeur nouvelle ou un calcul changé sont du cœur, ce que l'outil rappelle sans pouvoir le voir.

« Immédiat » vaut dans la page d'essai. Dans l'application ouverte, cela dépend de la façon dont elle lit son interface, et la fiche le dit dans `portee` :

```json
"portee": {
  "coeur": ["../Sources", "../Package.swift"],
  "sansEffet": ["../donnees"],
  "dansLApp": "relance",
  "duree": {"secondes": 28, "mesure": "compilation complète, Mac M1, 30 décembre 2026"}
}
```

- `coeur` : les chemins compilés dans l'application ; `sansEffet` : ceux qui n'y entrent pas ; `interface` : les sources de l'interface, si un outil la construit ailleurs que dans son dossier.
- `dansLApp` : `rechargement` si recharger sa page suffit, `relance` s'il faut la relancer, `recompilation` si elle embarque son interface. Sans lui, l'outil répond « inconnu ».
- `duree` : seulement une durée mesurée, avec le poste et la date. Sans elle, l'outil dit qu'elle ne l'a jamais été.

Avec `--depuis=<commit>`, l'outil classe les fichiers déjà modifiés : une recompilation glissée en cours de route se voit avant d'être lancée.

#### La liste d'attente

Les modifications qui ne sont pas encore dans l'application s'accumulent dans une liste (`methode/attente.py`), que la session tient et que la personne lit dans la barre de la page d'essai : « Mise à jour · 3 ». Une icône de portable marque celles qui passent par le Mac, donc par une recompilation ; les autres n'ont rien. Le menu montre chaque modification en une phrase, « En préparation » si son code n'est pas écrit, et la durée si elle a été mesurée. « Mettre à jour » donne l'accord pour toutes celles qui sont affichées ; une modification inscrite après attend le sien. La conversation n'a pas à les résumer.

- Page servie sur le poste (`fenetre.py`) : la liste se tient à jour seule, et le go arrive à la session, qui l'attend avec `attente.py --attendre`.
- Page ouverte par un lien : la liste est celle du moment de l'export, avec son heure, et le bouton copie un message à coller dans la conversation.

La liste est dans `attente.json`, à côté de la fiche. Elle ne contient que les modifications inscrites par la session : du code du cœur changé sans être inscrit n'y paraît pas (`prevoir --depuis` le trouve). Une session qui pilote la page ne peut pas y donner le go.

Les sessions l'apprennent par trois chemins : la consigne que le serveur MCP donne à la connexion, sans rien appeler ; le skill `web-ou-recompilation`, que `installer` pose dans le projet ; et le guide.

### Avant et après une modification

L'essai d'interface dit si l'interface tient debout. Il ne dit pas si la modification qu'on vient de faire a l'effet voulu, ni si elle a touché autre chose. `methode/comparer.py` répond à cela. Celui qui modifie dit d'abord s'il attend un écart ; l'outil compare ensuite les deux versions.

| Attente | L'outil trouve | Verdict |
|---|---|---|
| Aucun écart (du code réécrit, une dépendance changée) | Rien | Tenue. Personne n'a rien à regarder |
| | Un écart | Faute, avec l'écart |
| Un écart | Rien | Faute : la modification ne se voit pas |
| | Un écart, là où il est voulu | La session le juge, avec les mots et l'image avant et après |
| | Un écart dans un autre lieu que ceux qu'elle a nommés (`--dans`) | Faute |

Trois choses se comparent : les mots et les commandes (apparus, partis, renommés, déplacés, inactifs), l'aspect au pixel, et l'effet des clics (les demandes au Mac, puis l'écran obtenu). Un bouton « Annuler » qui demande une autre action a donc un écart, même s'il a gardé son nom et sa couleur.

Un même changement vu dans cinquante écrans se dit une fois. Un écran qui diffère est repris une seconde fois : s'il ne se ressemble pas à lui-même (une animation, un nombre au hasard), il est dit instable et ne compte pas pour un écart.

La version d'avant est le dernier commit, une branche ou une autre copie. Ses écrans se gardent dans le dossier temporaire du poste : à la modification suivante, seul l'après se rejoue.

### Voir tous les écrans

Comparer demande de savoir ce qu'on a changé. Pour revoir une interface entière, ou y chercher des défauts, `methode/visiter.py` montre tous ses écrans d'un coup d'œil : chaque lieu du relevé, dans chaque réglage, sur des planches que la session regarde, et dans une page pour une personne.

Les réglages viennent de l'application. Sa fiche en déclare autant qu'elle veut, dans `parametres`, et chacun a ses valeurs ; la première est celle de départ, dans tous les essais. Les tailles restent dans `formes`.

```json
"parametres": {
  "langue": ["fr-FR", "en-US"],
  "densité": {"aérée": {}, "serrée": {"stockage": {"densite": "serree"}}},
  "compte": {"gratuit": {}, "payant": {"poser": {"compte.payant": true}}}
}
```

| Moyen | Il pose |
|---|---|
| `langue`, `theme` (`light`, `dark`), `contraste` (`more`) | Le réglage du navigateur, que l'interface lit comme celui du Mac |
| `adresse`, `stockage` | Un paramètre dans l'adresse de la page, une valeur dans `localStorage` |
| `poser` | Un champ d'un objet du faux Mac, une fois la page ouverte |
| `script` | Un fichier joué avant la page, pour tout autre réglage |

Düppel connaît d'office le thème et le contraste : si l'interface contient `prefers-color-scheme` ou `prefers-contrast`, ils s'ajoutent sans rien déclarer. L'application les redéfinit en les déclarant, ou les retire par `"thème": false`. L'outil signale aussi une langue suivie mais non déclarée, et une largeur où la mise en page change sans qu'aucune taille de la fiche ne soit de l'autre côté.

Un seul paramètre change à la fois. `--fixer` part d'une autre valeur (l'anglais dans la plus petite fenêtre), `--croiser` joue toutes les combinaisons. Un réglage qui ne change aucun écran se dit : il est mal déclaré, ou l'interface l'ignore.

### Les captures d'écran d'une version

Un site montre l'application, et ses images vieillissent à chaque version. `methode/photographier.py` les refait. Un fichier décrit ce qu'on veut voir, une fois ; il se garde avec le code (`exemple/contrat/captures.json`) :

```json
{
  "fiche": "app.json",
  "vers": "../captures",
  "commun": {"taille": "fenêtre", "echelle": 2, "fenetre": {"rayon": 12}},
  "captures": {
    "accueil": {"lieu": "liste"},
    "deplacer": {"lieu": "liste", "gestes": ["clic Autres actions : Changer l'ampoule du couloir", "survol Déplacer vers"]},
    "supprimer": {"lieu": "confirmation", "autour": "[role=alertdialog]"}
  }
}
```

Chaque capture part d'un lieu du relevé, joue des gestes s'il en faut (ceux de `piloter.py`), et prend une image qui porte son nom. `commun` vaut pour toutes. Les autres champs (réglage, élément seul, vraies images, WebP) sont dans l'en-tête de l'outil.

- **À chaque version**, on relance : seules les images qui changent sont réécrites, et l'outil les nomme. Si `vers` est le dossier d'images du site, le site a les siennes à jour. `--verifier` dit seulement lesquelles ne le sont plus.
- **Une version passée** : `--version=v1.2` photographie l'interface telle qu'elle était, avec les descriptions d'aujourd'hui. Les anciennes images n'ont donc pas à être archivées, tant que l'interface et le relevé sont dans git.
- **Une description qui ne tient plus** (un bouton renommé, un lieu disparu) rate en disant pourquoi, et l'ancienne image reste. Un clic sans effet se signale.

Les images à publier se prennent sur un Mac. Ailleurs, avec `prive/police-apple.woff2`, les lettres sont celles d'Apple, aux largeurs du Mac, mais lissées par le poste ; sans ce fichier, ce sont celles de la remplaçante. L'application n'a pas à être compilée, ni ouverte.

### Trouver les incohérences

Une interface écrite morceau par morceau finit par dire la même chose de deux façons : « 14:45 » ici, « 2:45 PM » là ; un titre noir sur un écran, gris sur le suivant. Aucun écran n'est faux seul, et aucune règle ne le voit. `methode/incoherences.py` lit tous les lieux ensemble et rapproche.

| Genre | Rapprochements |
|---|---|
| Écrit, dans chaque langue de la fiche | Les heures, les dates, les durées, les points de suspension et les apostrophes, les majuscules d'un même libellé |
| Dessiné | Une commande de même nom qui change d'aspect d'un lieu à l'autre ; des titres semblables à un trait près ; un rayon ou une hauteur de bouton à un pixel de l'usage ; des titres ou des onglets presque alignés |

Un texte du relevé (un nom, un titre de tâche) appartient aux données : il ne se juge pas. Le reste se montre, chaque façon avec son compte et un morceau d'écran, et la session tranche. Une faute se corrige. Une différence voulue se déclare dans la fiche avec sa raison, et ne revient plus :

```json
"voulues": {"dates (mois quantième)": "abrégée dans une ligne, entière dans un en-tête"}
```

Le nom à recopier est entre crochets dans la sortie. Quand la différence n'est plus là, l'outil le dit, et la ligne se retire.

### Prendre la main

`methode/fenetre.py` montre l'interface seule dans un navigateur, à une personne qui s'en sert elle-même, sans Mac et sans rien compiler. Un fichier qui change se voit en une ou deux secondes, sans recharger et sans perdre l'écran où l'on était. Exportée en fichiers (`--exporter`), elle s'ouvre par un lien ; c'est alors une copie figée.

Elle a deux états, les deux que l'interface distingue. **En fenêtre**, elle se redimensionne par ses bords, dans la page, jusqu'à la plus petite taille mesurée sur le vrai Mac. La taille s'affiche près de la poignée, au survol. **En pleine taille**, elle prend toute la place. Rien n'imite un Mac : ce qu'on essaie est l'intérieur de la fenêtre, et la page se donne pour un essai. À la place des trois feux, trois ronds de couleur montrent le vide que l'interface doit leur laisser ; ils ne se cliquent pas. En pleine taille, ils sont dans un volet, qu'un bouton fait descendre ou range ; l'interface se tasse dessous. Que le vrai Mac la tasse ou la couvre n'a pas été vérifié.

L'app d'exemple a les gestes d'une app de bureau (`exemple/interface/gestes.js`) : élargir les panneaux par leur bord, glisser une tâche vers une liste ou un jour, clic droit, double-clic, clavier. Aucun n'ajoute rien au contrat : chacun finit par une action qui y est déjà.

`methode/piloter.py` donne la même chose à une session : elle clique, écrit, change la taille, et voit l'image après ses gestes. L'interface reste ouverte d'un appel à l'autre, et se recharge quand un de ses fichiers change. Elle se ferme par `fermer`, avec celle qui est reliée à la vraie application, quand l'agent qui s'en sert s'arrête, ou après `VEILLE` minutes sans geste ; l'appel suivant dit pourquoi. Une demande hors du contrat ou une erreur se dit au passage.

Chacun a la sienne : les gestes de la session ne se voient pas dans la page de la personne. Ses modifications, si.

#### Une adresse, une page par branche

La page d'essai a une seule adresse par poste, `http://127.0.0.1:8791`, quel que soit le nombre de travaux et d'applications (`methode/atelier.py`). Lancer `fenetre.py` depuis un deuxième dossier l'ajoute à celle qui est ouverte. Si un autre programme tient ce port, elle en prend un autre et le dit.

| Page | Contenu | Mise à jour |
|---|---|---|
| Une branche ouverte dans un dossier de ce poste | Les fichiers tels qu'ils sont, même pas commités | À chaque fichier écrit |
| Une branche annoncée d'ailleurs (cloud, autre poste) | Son dernier envoi | À chaque envoi |
| **Ensemble** | La branche principale et tous les travaux annoncés, assemblés | À chaque commit d'ici, à chaque envoi d'ailleurs |

Chaque page porte le nom de son travail, sa branche, son âge et les fichiers touchés. Elle a sa propre adresse : on peut en garder plusieurs dans des onglets du navigateur.

« Ensemble » ne touche à aucune branche ni à aucun dossier : l'assemblage se fait dans les objets de git (`git merge-tree`, git 2.38 ou plus). Un travail qui change les mêmes lignes qu'un autre en est laissé dehors, et la page nomme les deux. Deux travaux qui changent les mêmes fichiers sans se contredire sont signalés « à vérifier ». Un travail à part n'y entre que si on le coche.

Le serveur vit tant qu'on regarde la page ; sans personne pendant `VEILLE` minutes, il se ferme seul. `fenetre.py --arreter` le ferme tout de suite. Il n'écoute que ce poste. `--port=<n>` ouvre une page seule, comme avant.

### Reliée à la vraie application

Sur un Mac où l'application est compilée, la même page peut lui parler pour de vrai :

```bash
python3 methode/fenetre.py exemple/contrat/app-externe.json --vrai
python3 methode/piloter.py exemple/contrat/app-externe.json --vrai "clic Nouvelle tâche"
```

Une page web ne peut pas atteindre un programme. Le serveur de la page fait donc le passeur (`methode/relier.py`) : il lance l'application cachée, sur ses données fictives, et lui transmet chaque demande. Un WebSocket n'apporterait rien ici : la page et son serveur sont sur le même poste, et des requêtes ordinaires suffisent, sans rien installer.

**Rien à ajouter à l'application.** Elle est interrogée comme par `cote_mac.py` : `lancer` dans la fiche, puis les ordres `neuf` et `message`. À l'ouverture, une poignée de main lit tous les objets du contrat, et la page s'arrange de la réponse :

| L'application | La page |
|---|---|
| Donne un objet, même écarté du contrat | Le montre tel quel ; le juger revient à `cote_mac.py` |
| Ne connaît pas un objet ou une action | Le simule, et le dit |
| Fait une action sans y répondre | La tient pour faite, et relit les objets |
| Change d'elle-même | Le voit à la relecture suivante (`RELIRE`, `faux-mac.js`) |
| N'est pas compilée, ou s'arrête | Continue devant le faux Mac, en disant pourquoi ; recharger la page réessaie |

Une application qui a son propre faux Mac se relie aussi, avec ou sans contrat (« Une application qui a déjà son faux Mac »).

**`bac`, pour enfermer l'application.** Des données d'essai dans un dossier jetable ne suffisent pas toujours : macOS sert les contacts et l'agenda par des services, quel que soit le dossier. Avec `"bac": true` dans la fiche, l'application cachée tourne sous les interdits de `methode/bac.sb` : du dossier personnel, elle ne lit que son dépôt ; elle n'écrit que dans les dossiers temporaires ; elle n'atteint ni les contacts, l'agenda, le presse-papiers et le trousseau, ni le réseau. À mettre dès que l'application sait lire de vraies données. Elle ne peut alors plus rien faire « pour de vrai ».

`lancer` peut nommer un petit programme qui lance l'application et lui traduit les ordres, si son banc parle un autre langage. À la fin, tout ce qu'il a lancé s'arrête avec lui.

Une action qui agit au-dehors (`mac` au contrat) ne le fait que si on le demande : « pour de vrai », dans « Choisir le résultat » ou par `issue <action> > pour de vrai`. C'est vrai au sens plein : le courriel part, le micro s'ouvre.

La liaison reste sur le poste. Une page exportée, ouverte par un lien, reste devant le faux Mac : le navigateur lui interdit de joindre un autre serveur. Une session du cloud laisse cette part à une session qui tourne sur le Mac. Une seule application par serveur : deux pages ouvertes sur la même adresse la partagent.

### Une fenêtre faite de plusieurs vues web

Quand l'assemblage est dans le Swift, l'écrire aussi en page web pour l'essai le ferait vivre en deux exemplaires, qui divergeraient. La fiche nomme donc les pages, au lieu d'une entrée :

```json
"fenetreFaite": {
  "titre": "Tâches",
  "pages": {"listes": "cadre-cote.html", "barre": "page-barre.html", "centre": "page-centre.html", "detail": "page-detail.html", "calques": "page-calques.html"},
  "selon": ["ouverte?", "modale?", "confirmation?"]
}
```

La place de chaque page vient du relevé (`places`), pris sur le Mac par le banc, dans chaque lieu et chaque forme de la fenêtre : la page, son sujet si une même page se montre plusieurs fois, son cadre en points depuis le coin haut gauche du contenu, son rang d'empilement, et si elle se voit. Une page absente d'un lieu n'a pas de place : son cadre disparaît, et revient neuf quand elle revient, comme une vue que SwiftUI recrée.

```json
{"lieu": "detail", "taille": [620, 440], "pleinEcran": false, "pages": [
  {"page": "listes", "cadre": [0, 0, 72, 440], "z": 0, "visible": true},
  {"page": "centre", "cadre": [72, 52, 548, 388], "z": 0, "visible": false},
  {"page": "detail", "cadre": [72, 52, 548, 388], "z": 1, "visible": true}]}
```

Après une action, la fenêtre se refait aussitôt, d'après l'état et non d'après le lieu de départ : les places sont celles d'un lieu relevé où les objets de `selon` valent ce qu'ils valent maintenant (`objet?` : seulement qu'il soit là ou vide). Entre deux tailles relevées, ou dans un état qu'aucun lieu ne montre, la place n'est pas connue : l'essai prend la plus proche, par l'état, puis par la taille, puis par le nom du lieu (l'ordre où le relevé range ses lieux ne compte pas), et le dit (« place des pages non vérifiée »), sans en faire une faute ni une preuve.

Le relevé des places entre dans M3 comme le reste : une vraie fenêtre qui place ses pages autrement qu'au jour du relevé le rend périmé, et l'essai le refuse (l'épreuve de `cote_mac.py` le vérifie par une casse « M3 places », une page décalée de 10 points).

Côté Mac, l'application ouvre ses autres pages par `Fenetre.page(_:transparente:)` du pont, qui les relie au même cœur, et les place dans sa propre vue de contenu (SwiftUI ou AppKit). `cote_mac.py --relever` va dans chaque lieu, puis donne au banc l'ordre `places <largeur> <hauteur> <plein écran>` pour chaque forme de la fiche : le banc met la fenêtre cachée à cette taille, laisse la mise en page se poser (deux relevés de suite identiques), puis rend chaque vue web, dans l'ordre où elles se recouvrent. Le nom d'une page vient de son adresse, rapportée aux fichiers de `fenetreFaite` ; son rang `z` vaut 0 si elle ne recouvre aucune page, sinon un de plus que la plus haute de celles qu'elle recouvre. `cote_mac.py --photos=<dossier>` photographie en plus la fenêtre cachée à chaque lieu et chaque forme. Limites :

- le plein écran n'est pas celui de macOS : le banc dit à l'application qu'elle y est (comme `windowDidEnterFullScreen`), sans que la fenêtre y passe, ce qui la montrerait ;
- une page se voit si ni elle ni une vue qui la contient n'est cachée ou d'opacité nulle (`isHidden`, `alphaValue`, l'opacité du calque) ; une page que SwiftUI éteint autrement compte comme visible ;
- la photo est faite des pages rendues par WebKit, posées à leur place : la barre de titre et ses feux n'y sont pas. Chaque page n'est photographiée qu'une fois son document chargé et ses polices prêtes.

`methode/confronter.py <app.json> <dossier des photos>`, sans Mac, pose chaque photo à côté de la fenêtre refaite par Düppel, même lieu, même taille, et mesure deux écarts par page : la place (le cadre où Düppel l'a posée contre celui du relevé, en points ; une page en trop, en moins ou visible d'un côté seulement) et le rendu (la part de ses points qui diffèrent d'une teinte à plus de `TEINTE`). Une place qui diffère, ou une page d'une seule teinte sur sa photo (pas encore dessinée), est une faute ; le rendu se montre sans se juger, puisque la photo vient de la vraie app et la fenêtre refaite du navigateur d'essai. Sur la variante de l'exemple : 55 places sur 55 au point près ; le rendu diffère au plus de 6 % des points d'une page, surtout par les dates dites en jours (« hier » devant le faux Mac, « 13 mai » dans la vraie app, qui n'a pas la même date) et par l'anneau de focus.

La variante de l'exemple (`Taches --fenetre-faite`, `exemple/Sources/Taches/FenetreFaite.swift`) place ses cinq pages par SwiftUI. Une vue SwiftUI posée comme vue de contenu donne à la fenêtre sa propre taille la plus petite (0×0) : elle est donc posée dans une vue AppKit.

`exemple/contrat/app-fenetre.json` essaie ainsi la même interface faite de cinq pages : les listes à gauche, la barre en haut, le centre, le détail à côté du centre ou par-dessus quand la fenêtre est étroite, et les calques par-dessus toute la fenêtre, à fond transparent, tant qu'une modale est ouverte.

### Une app à plusieurs fenêtres

Une application peut ouvrir un de ses objets dans une fenêtre de plus : une note, un enregistrement, une tâche. Pour Düppel, c'est un lieu comme les autres, qui a sa page et sa taille. La fiche le dit :

```json
"aPart": {
  "tâche à part": {
    "entree": "tache.html?id=$id",
    "objet": "aPart",
    "fermer": {"action": "tache.fermerAPart", "args": {"id": "$id"}}
  }
}
```

- La clé est le lieu des essais où la fenêtre est ouverte. `entree` est sa page.
- `objet` est la liste du contrat qui dit quelles fenêtres sont ouvertes, et `$id` prend le champ `id` de celle qu'on montre.
- Un faux Mac qui range ses objets par page écrit `page/objet` (`cadre/fenetresAPart`) : la liste se cherche sous ce nom, puis sous la page, puis à plat, comme le relevé l'a lue ; seul le dernier morceau est au contrat.
- `fermer` est l'action qui la ferme.
- `depuis` évite d'écrire un lieu de plus : celui-ci reprend l'état d'un autre lieu du relevé, montré dans l'autre fenêtre.
- `taille`, `tailleMin` et `feux` viennent du relevé, mesurés sur la vraie fenêtre. Une app qui a son propre faux Mac les écrit ici.

**Le cœur dit quelles fenêtres sont ouvertes, et l'application le suit.** Supprimer une tâche la retire de la liste, donc sa fenêtre se ferme. La règle se vérifie alors par le contrat, comme les autres, sans toucher une fenêtre. Côté Swift, chaque fenêtre est une `Fenetre` sur le même `Pont`, qui répond à toutes (`exemple/Sources/Taches/FenetresAPart.swift`).

Trois outils s'en servent :

- **L'essai d'interface** ouvre la page de ce lieu, seule, et y clique partout. Ses formes sont celles de la fiche, à deux près : la première est la taille où cette fenêtre s'ouvre, et « la plus petite » est la sienne. Les captures, la comparaison et les planches font de même.
- **`cote_mac.py`** vérifie que l'app a autant de fenêtres à part que le cœur en dit, après chaque lieu et chaque essai, et que la page de chacune parle au cœur (M4).
- **La page d'essai** montre ces fenêtres par-dessus la principale, devant le même faux Mac : ce qu'on fait dans l'une se voit dans l'autre. Une barre au-dessus de chacune la déplace et la ferme. Il faut pour cela que la fiche donne `objet`.

La place des fenêtres à l'écran, et celle qui passe devant, ne s'essaient pas : c'est l'affaire de macOS.

### Une app sans fenêtre principale

Pour `cote_mac.py`, l'interface principale est la première fenêtre que l'app ouvre. Une app de barre des menus ouvre souvent d'abord une page de travail cachée, sans texte (des sons, des notifications), et ne montre son interface, des préférences par exemple, qu'à la demande. Jugée sur la page de travail, elle serait en faute M4 sans raison. La fiche dit alors où est son interface :

```json
"principale": {"ouvrir": {"action": "preferences.ouvrir", "args": {}}}
```

- **`principale`** fait chercher la page d'entrée (`entree`) parmi toutes les fenêtres ouvertes, la première comme les autres. `{}` suffit quand elle est déjà ouverte au lancement.
- **`ouvrir`** est l'action du contrat qui l'ouvre, jouée à la fin du passage, après le retour à neuf. M4 se juge alors sur cette page, et la taille la plus petite et les feux du relevé sont les siens.
- **`"principale": false`** : l'app n'a pas d'interface principale. M4 ne juge que ses fenêtres à part, et le relevé ne mesure aucune fenêtre principale.
- Avec `principale`, seules les fenêtres qui montrent une page d'`aPart` comptent comme fenêtres à part : la page de travail n'en est pas une.

Sans `principale`, rien ne change. Une première fenêtre muette le dit dans sa faute M4, avec le mot de la fiche à écrire. Les ponts Electron et Tauri suivent la même règle : pour Tauri, la première fenêtre est celle qui s'appelle `main`, sinon la première par son nom.

### Les formes de la fenêtre

Une application Mac diffère d'une page web par sa fenêtre. On la rétrécit, on l'agrandit, on la passe en plein écran. L'interface se voit donc essayée dans plusieurs formes, que l'application choisit, dont la plus petite permise.

Le plein écran n'est pas une grande taille : les trois boutons de couleur en haut à gauche, les *feux*, y disparaissent. En fenêtre, l'interface leur laisse la place ; en plein écran, elle la reprend. La règle R5 ne vaut donc qu'en fenêtre, et l'interface apprend par un objet du contrat dans quel cas elle est.

### L'épreuve

Un essai qui ne trouve rien peut vouloir dire que tout va bien, ou que l'essai est aveugle. Chaque outil a donc une option `--epreuve`, qui pose une casse exprès par règle (un voile sur toute la page, des clics avalés, un message inventé…) et vérifie que chacune se voit. Contre le faux Mac, l'épreuve retire la règle d'une action et vérifie que l'essai de cette action échoue. À relancer quand on touche aux outils.

### L'attente d'un effet, jamais un délai

« Cliquer, attendre une demi-seconde, regarder » marche sur une machine au repos et échoue sur une machine chargée. L'échec dit alors que l'application est cassée, alors que l'ordinateur était occupé. On perd confiance dans l'essai, puis on cesse de l'écouter.

Les outils d'ici attendent l'effet lui-même. Sur le Mac, l'application accuse réception de chaque ordre une fois qu'il est fini. Dans le navigateur, la page se surveille elle-même : on regarde jusqu'à ce que l'écran change, puis jusqu'à ce qu'il ne bouge plus. Une limite existe, pour ne pas attendre sans fin ce qui n'arrivera pas ; seul un clic mort l'atteint.

## Le côté Mac, sans prendre l'écran

L'application a un mode d'essai, le *banc*. Elle y démarre sans icône dans le Dock et sans pouvoir devenir l'application active. Elle crée sa vraie fenêtre, avec la vraie interface dedans, sans jamais l'afficher. Elle obéit ensuite à des ordres écrits, une ligne chacun (`methode/pont/Sources/Pont/Banc.swift`).

Un ordre `message` entre par la même fonction que les messages de la page. L'essai passe donc par le chemin réel, sans page ni souris. Cinq règles :

- **M1** chaque objet rend ce que le contrat déclare ;
- **M2** chaque essai change exactement les objets annoncés ;
- **M3** le relevé est à jour : si l'application répond autrement qu'au jour du relevé, le faux Mac imite une application qui n'existe plus ;
- **M4** la vraie interface, dans la vraie fenêtre cachée, rejoint bien le cœur, et chacune de ses pages emboîtées montre ce qu'il lui répond ;
- **M5** aucune fenêtre visible, aucun focus pris, à aucun moment de l'essai : la faute nomme la fenêtre, et l'ordre après lequel elle est apparue.

macOS peut lui-même amener la fenêtre cachée à l'écran : dès qu'un texte y est sélectionné, WebKit accroche à cette fenêtre la pastille des Outils d'écriture, ce qui l'affiche. Le banc refuse cette pastille, et elle seule (`sansPastille`, `Banc.swift`). Un banc qui n'utilise pas `methode/pont` doit s'en garder lui-même.

Certains postes n'affichent aucune page : une session enfermée dans un bac à sable, par exemple. Une interface vide n'y accuse pas l'application. Une page témoin, sans rien de l'application, le distingue : si elle reste vide elle aussi, la sortie le dit (« poste ») et indique par où passer. De même, `installer` essaie tout ce qu'il doit écrire avant de copier quoi que ce soit.

## S'en servir

Sur un Mac, avec Xcode ou ses outils en ligne de commande :

```bash
swift build --package-path exemple
python3 methode/cote_mac.py exemple/contrat/app.json
```

Après un changement voulu du cœur ou du contrat, `--relever` réécrit le relevé et les effets attendus. Ils se relisent avant d'être gardés : ils deviennent la référence.

Partout, Linux compris :

```bash
python3 methode/faux_mac.py exemple/contrat/app.json
python3 methode/interface.py exemple/contrat/app.json
```

`exemple/contrat/app-cadres.json` essaie la même interface faite de trois pages : la barre du haut et les calques dans `cadres.html`, les listes et le centre chacun dans son cadre.

`exemple/contrat/app-fenetre.json` essaie la même interface faite de cinq pages que le Swift assemble, sans page hôte (« Une fenêtre faite de plusieurs vues web »).

Sous Linux, WebKit s'installe seul la première fois. L'environnement du cloud doit donc pouvoir le télécharger, d'une de ces deux sources :

- le site de Playwright, l'outil qui pilote le navigateur : `cdn.playwright.dev` ou `playwright.download.prss.microsoft.com` ;
- à défaut, son image Docker officielle, sur `mcr.microsoft.com`. L'outil y passe de lui-même et n'a pas besoin de Docker, mais le téléchargement est plus lourd (866 Mo, taille lue sur le registre pour la version 1.66.1).

PyPI et les dépôts de paquets de la distribution doivent être ouverts aussi. Si tout est refusé, l'essai s'arrête en le disant. Chromium ne remplace pas WebKit : c'est un autre moteur.

Avant une modification, sa conséquence :

```bash
python3 methode/prevoir.py exemple/contrat/app.json "Dates en gris => exemple/interface/taches.css" "Épingler une tâche => taches.epinglee, tache.epingler"
```

Les modifications en attente, à inscrire puis à lire dans la barre de la page d'essai :

```bash
python3 methode/attente.py exemple/contrat/app.json --ajouter "Épingler une tâche en haut de sa liste"
```

À chaque modification, l'écart avec le dernier commit ; `--vite` s'en tient aux écrans, et des noms de lieux à ces lieux :

```bash
python3 methode/comparer.py exemple/contrat/app.json --attendu=aucun
python3 methode/comparer.py exemple/contrat/app.json --attendu=ecart --dans=calendrier --vite
```

Tous les écrans, dans tous les réglages :

```bash
python3 methode/visiter.py exemple/contrat/app.json
```

Les captures d'écran du site, à chaque version :

```bash
python3 methode/photographier.py exemple/contrat/captures.json
```

Les incohérences, une même chose écrite ou dessinée de deux façons :

```bash
python3 methode/incoherences.py exemple/contrat/app.json
```

Pour prendre la main, une session d'abord, une personne ensuite :

```bash
python3 methode/piloter.py exemple/contrat/app.json "clic Nouvelle tâche" "clic Titre" "taper Arroser les plantes" "touche Entrée"
python3 methode/fenetre.py exemple/contrat/app.json
```

`interface.py --servir` ouvre la même interface, sans ces deux états dans un navigateur ordinaire, devant le faux Mac, pour la regarder et s'en servir.

### Travailler à plusieurs

Plusieurs agents peuvent changer la même application en même temps, les uns dans le cloud, les autres sur un poste. Par défaut ils travaillent **ensemble** : chacun sait ce que font les autres, prend leur travail au fur et à mesure et donne le sien. Les conflits se règlent un par un, pendant que ceux qui les ont causés sont là, et non tous à la fin.

```bash
python3 methode/ensemble.py exemple/contrat/app.json --annoncer "Refaire le calendrier"
python3 methode/ensemble.py exemple/contrat/app.json --prendre
python3 methode/ensemble.py exemple/contrat/app.json --envoyer
```

| Moment | Geste | Effet |
|---|---|---|
| En arrivant | `annoncer` | Les autres savent qui fait quoi |
| Avant chaque petit pas, puis une fois ce pas commité | `prendre` | Le travail des autres est fusionné ici. Pris avant d'écrire, il évite le conflit |
| L'application tient encore (`comparer`, `interface`) | `envoyer` | Les autres peuvent le prendre |
| Terminé | `fini` | Il reste à prendre jusqu'à ce que la branche principale l'ait |
| Abandonné | `retirer` | Personne ne le prendra plus ; les commits restent sur la branche |
| À tout moment | sans geste | Qui travaille, sur quels fichiers, ce qu'il reste à prendre, ce qui se croise |

**Ce sont les branches de git, et rien d'autre.** Chaque agent garde la sienne, parce qu'une session du cloud n'a souvent le droit d'envoyer que celle-là ; elles se prennent entre elles et finissent par porter le même travail. Une annonce est un petit fichier du dossier `travaux/`, à côté de la fiche. Une branche sans annonce n'est jamais prise : les vieilles branches du dépôt ne reviennent pas.

**Ce qui s'écrit et ce qui part.** Chaque geste commite dans la branche courante et l'envoie au dépôt distant ; `prendre` y fusionne aussi le travail des autres. La phrase annoncée devient un fichier de `travaux/` et un message de commit : dans un dépôt public, tout le monde la lit. Chaque appel à `ensemble`, geste ou non, reçoit les branches du dépôt distant, rangées à part (`refs/duppel/*`) ; `prendre`, comme la page d'essai qui les relit toutes les `RELEVER` secondes tant qu'on la regarde, complète aussi une copie écourtée, sans quoi rien ne se fusionne. Les autres outils ne joignent pas le réseau et n'écrivent rien dans le dépôt : les nouvelles qu'ils donnent datent du dernier appel à `ensemble`.

**Jamais sur la branche principale sans demande.** Les gestes y refusent, sans rien commiter ni envoyer : l'agent prend une branche à lui (`git switch -c <nom>`). `--principale` les y autorise, seulement si la personne a demandé d'y travailler.

**À part, seulement sur demande.** `--annoncer "Nouvelle navigation" --a-part="<raison>"` : personne ne prend ce travail, et il ne prend que la branche principale. Les autres le voient, avec sa raison. `--rejoindre` le ramène. Un agent qui trouverait plus sûr de s'isoler le propose, il ne le décide pas.

**Pour voir** tous les travaux, un par un ou assemblés : la page d'essai, « Une adresse, une page par branche ».

**En conflit**, l'outil laisse la fusion ouverte et dit ce que chacun voulait faire. L'agent garde les deux intentions, commite, et relance `--prendre`. La liste d'attente se réunit toute seule ; deux modifications qui portaient le même repère en reçoivent deux, et c'est dit.

Par MCP, les nouvelles viennent sans être demandées : la réponse de chaque outil dit à la suite ce qu'il y a à prendre et ce qui se croise.

À savoir :

- entre deux machines, le travail arrive à chaque envoi, pas à chaque frappe ; et un agent l'apprend quand il se sert de Düppel ;
- git voit deux mains sur les mêmes lignes, pas deux idées qui se contredisent dans deux fichiers : d'où la vérification entre `prendre` et `envoyer` ;
- livrer une branche livre aussi le travail pris aux autres, même pas fini. `fini` le rappelle, avec les noms ;
- deux agents dans un même dossier partagent les mêmes fichiers : commiter souvent, avec des chemins explicites.

### Qui lance quoi, quand une IA développe

| Ce qui change | Où l'IA travaille | Ce qu'elle lance |
|---|---|---|
| L'interface | Dans le cloud, sans Mac | `piloter.py` pendant, `comparer.py` après chaque modification, `faux_mac.py` et `interface.py` avant de livrer |
| Le cœur, sans changer ses réponses | Sur le Mac | `cote_mac.py` |
| Le contrat | Sur le Mac d'abord, puis dans le cloud | `cote_mac.py --relever`, une règle du faux Mac, puis les deux autres |

Le relevé est gardé avec le code. C'est lui qui voyage du Mac au cloud : une IA qui ouvre le dépôt sous Linux a de quoi essayer l'interface, sans rien demander à personne.

### Depuis un autre projet, par MCP

Un projet n'a pas à connaître ce dossier : il demande. Sur un poste, une fois pour tous les projets :

```bash
claude mcp add --scope user duppel -- python3 <chemin de ce dépôt>/methode/serveur_mcp.py
```

On dit ensuite à une session, dans n'importe quel projet : « Utilise Düppel pour tester cette app. »

| Outil | Rôle |
|---|---|
| `guide` | Par où commencer, si l'application s'y prête, et chaque section de ce texte |
| `prevoir` | Avant de modifier : web tout de suite, ou recompilation |
| `ensemble` | Travailler à plusieurs agents : qui fait quoi, prendre le travail des autres, envoyer le sien |
| `attente` | Les modifications pas encore dans l'app, web ou recompilation, et le go de la personne |
| `installer` | Copier Düppel dans le projet, y poser son skill et le déclarer dans son `.mcp.json`. Une session du cloud, qui n'a que ce projet, l'a alors aussi |
| `comparer` | L'avant et l'après d'une modification, avec les images des écarts |
| `photographier` | Refaire les captures d'écran du site, décrites une fois |
| `piloter` | Prendre la main sur l'application, au pointeur et au clavier |
| `fenetre` | Ouvrir la page d'essai sur le poste de la personne, toutes les branches à la même adresse ; ou écrire l'interface en fichiers, pour un lien |
| `symboles` | Sur un Mac, dessiner les icônes du système que l'interface demande, et les garder avec l'application |
| `faux_mac`, `interface`, `cote_mac` | Lancer l'essai et rendre sa sortie, ou son épreuve |

Relancer `installer` met la copie à jour, sans écraser un fichier retouché dans le projet.

`guide` et `installer` disent d'abord la version servie : le commit du clone d'où part le serveur et, si son dépôt se joint, son retard sur `main`, avec la commande qui le rattrape. Le clone est lu, jamais mis à jour par le serveur. Hors réseau, ou depuis la copie d'un projet, ils disent que ce n'est pas vérifié. La vérification part au démarrage, à côté : le serveur répond aussitôt, et l'attend au plus `ATTENTE` secondes (`methode/serveur_mcp.py`).

### Proposer une amélioration

Une faute de Düppel, un cas qu'il ne couvre pas ou une étape trop longue se corrige dans son dépôt, `gildasfremont/duppel`, et non dans la copie d'un projet : la prochaine mise à jour ne reprendrait pas la correction. Ouvrir une *issue* sur ce dépôt, avec :

- la commande lancée et sa sortie ;
- le résultat attendu ;
- la version, que donnent l'outil `guide` et le fichier `COPIE.json` d'un projet.

Décrire le cas sur l'application d'exemple ou sur un objet inventé : l'*issue* est publique, et ni nom, ni écran, ni donnée d'un projet n'y ont leur place. Un agent demande à la personne avant de l'ouvrir en son nom.

## La reprendre pour une autre application

`methode/` ne change pas. L'application fournit le reste :

| À fournir | Exemple |
|---|---|
| Une fiche : comment lancer l'app cachée, où sont ses fichiers, ses calques, les formes de sa fenêtre, les fichiers qui se compilent (`portee`) | `exemple/contrat/app.json` |
| Le contrat, les essais | `contrat.json`, `essais.json` |
| L'effet de chaque action, en abrégé | `regles.js` |
| Des données fictives | `exemple/donnees/taches.json` |
| Au besoin, les simulations et les jeux pour remplir | `exemple/contrat/externe.json`, `externe-regles.js` |
| Un cœur qui répond à trois fonctions : lire, faire, repartir à neuf | `exemple/Sources/Coeur/Taches.swift` |
| Une interface qui passe par un seul fichier pour parler au cœur | `exemple/interface/pont.js`, à copier |

### Configurer, la première fois comme après une mise à jour

```bash
python3 methode/configurer.py exemple/contrat/app.json
```

L'outil lit la fiche telle qu'elle est, même absente, et dit réglage par réglage ce qui est en place (✓), ce qui reste à faire (→) et ce qui se choisit (·), avec la section à lire. On règle, on relance, jusqu'à ce qu'il ne reste rien à faire.

Il ne sait ni ce qui a été fait avant, ni depuis quelle version. Une application branchée depuis longtemps reçoit donc la même liste qu'une nouvelle venue, moins ce qu'elle a déjà. Pour la mettre à jour, il suffit de demander à une session de son projet : « mets-toi à jour de Düppel ». Elle prend la dernière version (`guide` dit le retard, `installer` renouvelle la copie du projet), puis appelle `configurer`.

**Un changement de Düppel qui demande quelque chose aux applications s'ajoute à `methode/configurer.py`**, en un réglage de plus, dans le même commit. Jamais une consigne écrite pour une seule application : la suivante ne la verrait pas.

L'outil lit, il n'essaie rien : que la vraie application réponde se prouve ensuite, par `cote_mac`, `interface` et `piloter`.

### Le cœur et son passage

Pour un cœur en Swift, le paquet `methode/pont` donne le passage, la fenêtre et le banc. Pour un cœur écrit autrement, il doit parler le même langage sur son entrée et sa sortie, décrit en tête de `Banc.swift`.

### Un cœur fait avec Tauri

Une application Tauri 2 s'essaie des deux côtés : `cote_mac` interroge son vrai cœur, cachée, et `interface.py` essaie ses pages devant le faux Mac, sans traduction du lien écrite à la main.

Le même essai passe aussi sous Linux, avec WebKitGTK, pour vérifier le cœur sans Mac : dans le cloud, `xvfb-run -a python3 methode/cote_mac.py <app.json>`, une fois l'app compilée (`libwebkit2gtk-4.1-dev`, par apt). Une fenêtre GTK n'a pas de feux et sa plus petite taille ne se relit pas : ces mesures sont reprises du relevé, et la sortie le dit ; seul un Mac les juge. Un premier relevé pris sous Linux les laisse vides ; d'ici au passage sur un Mac, la fiche les donne (`"fenetre": {"feux": […], "tailleMin": […]}`), et l'essai d'interface dit lequel manque. L'application n'en devient pas une app Linux : elle ne fait que s'y compiler.

L'application lancée par `cote_mac` doit porter ses pages en elle. Une app dont `tauri.conf.json` a une adresse de développement (`devUrl`) va la chercher quand elle est compilée par `cargo build` : la compiler avec `--features tauri/custom-protocol`, comme le fait `tauri build`.

L'application ajoute l'extension `methode/pont-tauri`, comme dans `exemple/tauri/` :

- `.plugin(duppel::banc(…))`, qui reçoit de quoi revenir aux données de départ ;
- `duppel::noter(…)` autour de `generate_handler![…]`, pour savoir ce que ses pages demandent ;
- `.visible(!duppel::essai())` et `.focused(!duppel::essai())` sur chaque fenêtre qu'elle crée. Lancée sans `--banc`, l'application n'en voit aucun effet.

Une page qui montre elle-même sa fenêtre (`getCurrentWindow().show()`) ou prend le focus le demande en vain pendant l'essai : le banc refuse ces demandes-là aux pages (`core:window:deny-show`, `deny-set-focus`), leur promesse est rejetée et la fenêtre reste cachée. Le cœur n'est pas retenu : une commande qui montre une fenêtre depuis Rust la montre, et c'est une faute M5.

L'extension suit la version de Tauri de l'application, de 2.11 à 2.13 (essayé) : l'ajouter ne la fait pas changer de version.

Un cœur qui finit une action après l'avoir rendue (il la passe à un fil à part, une minuterie) est lu trop tôt : l'essai le voit d'un passage à l'autre, par une faute M3 qui revient sans changement de l'app. Les données de départ peuvent l'éviter (une minuterie à l'arrêt) ; sinon, la commande doit répondre une fois l'effet fait.

Sa fiche porte `"tauri": true`. Chaque objet et chaque action du contrat est alors une commande du même nom, à la façon de Rust : `tache.ouvrirAPart` est `tache_ouvrir_a_part`. Quand un nom ne suit pas cette règle, la fiche le dit : `"tauri": {"taches": "lister_les_taches"}`. Une commande refuse en rendant le code du refus comme erreur (`Err("introuvable")`).

Dans l'essai d'interface, la page n'a pas Tauri : la méthode pose à sa place ce que Tauri y pose (`methode/lien-tauri.js`), que la bibliothèque `@tauri-apps/api` appelle, comme une page qui s'en passe. Une commande d'objet le lit, une autre fait l'action, et un refus rejette la promesse avec son code. Écouter l'événement qui porte le nom de la commande d'un objet (`listen("taches", …)`), c'est le suivre : l'événement arrive à chaque changement, comme le cœur l'émet (`app.emit("taches", …)`). Une commande que le contrat ne connaît pas part sous son nom, et c'est une faute R3. Les extensions de Tauri (`plugin:log|log`, `plugin:window|is_maximized`…) ne sont pas le cœur de l'application mais le système : la page leur répond elle-même, comme une fenêtre cachée qui ne bouge pas (« non » à une question, rien à une demande, sa seule fenêtre quand elle cherche les autres). La page d'entrée se sert à sa place dans l'interface, comme Tauri la sert : ce qu'elle charge à côté d'elle s'y trouve.

La demande entre par la fonction de Tauri qui reçoit celles des pages (`on_message`) : mêmes commandes, mêmes arguments, mêmes droits. `places` (une fenêtre que l'application assemble de plusieurs pages) n'est pas faite pour Tauri.

### Un cœur fait avec Electron

Le côté Mac marche aussi avec une application Electron : `cote_mac` interroge son vrai cœur, cachée. Le même essai passe sous Linux, pour vérifier le cœur sans Mac : `xvfb-run -a python3 methode/cote_mac.py <app.json>`, une fois Electron installé (`npm install` dans le dossier de l'app). Electron ne dit pas où sont les feux d'une fenêtre : sur un Mac, le banc les mesure sur la vraie fenêtre (`feux.m`, compilé au premier essai avec les outils d'Apple) ; sous Linux, ou sans ces outils, ils sont repris du relevé, et la sortie le dit.

L'application ajoute le module `methode/pont-electron`, comme dans `exemple/electron/` :

- `duppel.banc({neuf})`, avant son premier `ipcMain.handle`, avec de quoi revenir aux données de départ ; le banc retient ainsi chaque gestionnaire, et note au passage ce que les pages demandent ;
- `show: !duppel.essai()` sur chaque fenêtre qu'elle crée, et `if (!duppel.essai())` devant chaque `show()` qu'elle fait elle-même (une fenêtre créée cachée, montrée à `ready-to-show`). Lancée sans `--banc`, l'application n'en voit aucun effet.

Pendant l'essai, le banc retient ce qui viendrait à l'écran : une fenêtre que le cœur montre ou met devant (`show()`, `focus()`…), un dialogue du système (`dialog`), une adresse ou un fichier ouvert dans une autre app (`shell`). Rien de cela n'agit, et c'est une faute M5, avec ce qui l'a demandé. Un dialogue retenu ne répond jamais : l'action qui l'attendait ne va pas plus loin. Une app en modules (`import`) prend le banc de même : `import duppel from "…/pont-electron/index.js"`, et l'appel à `banc` avant tout `ipcMain`.

Sa fiche porte `"electron": true`. Chaque objet et chaque action du contrat est alors un canal du même nom (`ipcMain.handle("tache.ouvrirAPart", …)`), qui reçoit les arguments du contrat en un seul objet. Quand un canal porte un autre nom, la fiche le dit : `"electron": {"taches": "lister-taches"}`. Un canal qui prend ses arguments un par un les nomme, dans leur ordre : `"electron": {"reglage.changer": {"canal": "save-setting", "args": ["cle", "valeur"]}}`. Un canal refuse en levant une erreur dont le message est le code du refus (`throw new Error("introuvable")`). Un canal sans réponse (`ipcMain.on`, que la page appelle par `ipcRenderer.send`) est une action comme une autre.

Les canaux qu'une bibliothèque pose entre la page et l'app, et non le cœur (le journal d'`electron-log`, `__ELECTRON_LOG__`), se nomment dans `"horsCoeur"` : ni l'essai du cœur ni celui de l'interface ne les jugent, et, dans l'interface, rien ne leur répond.

La demande entre par le gestionnaire que l'application a donné à `ipcMain.handle`, avec la page principale pour envoyeur : même canal, mêmes arguments, mêmes vérifications. `places` n'est pas faite pour Electron.

L'interface s'essaie dans Chromium, le moteur d'Electron, sans traduction écrite à la main : la même fiche suffit.

```bash
python3 methode/interface.py exemple/electron/app.json
```

Le preload de l'application (`preload.js`, à côté de la fiche ; sinon `"preload": "<chemin>"`, un `.mjs` par exemple) se joue tel quel en tête de chaque page, avant elle, comme dans Electron. Ce qu'il prend se joue avec lui, en modules (`import`, `export`) comme en CommonJS (`require`) : ses fichiers voisins et les paquets de son `node_modules`, trouvés comme Node les trouve (`methode/preload.py`). Ce qu'il demande à `electron` parle au faux Mac (`methode/lien-electron.js`) :

- `contextBridge.exposeInMainWorld` pose son objet sur la page, gelé, comme Electron ;
- `ipcRenderer.invoke(canal, args)` devient une lecture si le canal est un objet du contrat, une action sinon, sous le nom que donne la fiche. Un refus rejette la promesse d'une erreur au message d'Electron : `Error invoking remote method 'tache.supprimer': Error: introuvable` ;
- `ipcRenderer.on(canal, f)` suit l'objet du même nom : `f(événement, valeur)` à chaque changement, jamais à l'inscription.

Un canal qui n'est pas au contrat part sous son nom, et se juge en faute R3. La page n'a pas Node : un module de Node (`fs`, `path`, `node:…`) se charge, et la première chose que le preload en sert lève une faute qui la nomme, `duppel : le preload se sert de fs.readFileSync, de Node, que la page n'a pas` ; le reste du preload se joue. Un `require` au nom calculé, ou un fichier introuvable, lève aussi sa faute. Les autres apps restent dans WebKit, le moteur de leurs vues web.

La règle de sécurité que la page déclare (`Content-Security-Policy`) ne s'applique pas dans l'essai : elle refuserait ce que l'essai pose dans la page (la police, les matières). Une page qui la heurte elle-même ne se voit donc pas ici.

Ce lien imité a été comparé au vrai Electron, sur deux preloads : celui de l'app d'exemple, et un preload en modules qui prend un fichier voisin et trois paquets npm, en CommonJS et en modules. Une même page y voit la même chose, refus et changements compris.

### Une application qui a déjà son lien

Une application existante a souvent son propre passage vers le cœur, sous un autre nom que `mac` et avec des messages d'une autre forme. Elle le garde : sa fiche le déclare, et l'essai d'interface s'en accommode sans rien changer à la page.

- **`lien.nom`** : le nom du lien dans `webkit.messageHandlers`.
- **`lien.traduction`** : un petit fichier qui fait passer les messages de l'application à la forme de la méthode, et les réponses en sens inverse (`window.LIEN`, décrit en tête de `methode/faux-mac.js`). Il ne sert qu'à l'essai. Ce qui part au Mac se juge après traduction : un message que la traduction ne sait pas lire est une faute R3.
- **`servis`** : les chemins que l'application sert elle-même à son interface, comme les images qu'elle fabrique (`/vignettes/`). L'essai y répond par une image neutre, un carré gris, sauf pour les symboles du système (« Les symboles du système »). Un fichier absent hors de ces chemins reste une faute R4, dite par son chemin, une fois par lieu ; l'épreuve en pose un exprès.

L'exemple en a une version ainsi faite, `exemple/autre-lien/` : la même interface, un pont d'une autre forme, une image servie par l'application. Elle passe l'essai par sa seule fiche :

```bash
python3 methode/interface.py exemple/autre-lien/app.json
```

Le côté Mac ne lit pas cette traduction : le banc de l'application reçoit et rapporte les messages sous la forme de la méthode (`Banc.swift`).

### Les symboles du système

macOS fournit aux applications une bibliothèque d'icônes, les SF Symbols. Une page web n'y a pas accès : elle les demande à l'application, qui les dessine et les lui sert. Sans application, la page d'essai n'en montrait qu'un carré gris. La fiche les déclare :

```json
"symboles": {"chemin": "/img/sf-", "dossier": "symboles", "taille": 26, "graisse": "regular"}
```

- **`chemin`** : le début de leur adresse. Le nom du symbole suit : `/img/sf-mic`, ou `/img/sf-mic.png`.
- **`dossier`** : où ils sont gardés, à commiter avec l'application.
- **`taille`, `graisse`** : celles que l'application demande au système. Sans elles, 26 points et `regular`.

Puis, sur un Mac :

```bash
python3 methode/symboles.py <app.json>
```

macOS dessine lui-même tous les symboles que nomment l'interface, le cœur et le faux Mac, sans rien compiler ni montrer. Un mot ordinaire qui se trouve être un nom de symbole est dessiné aussi : c'est sans conséquence. Une fois le dossier commité, la page d'essai montre les vrais symboles partout, y compris dans le cloud et dans l'export de `fenetre.py`.

Un symbole ajouté ensuite :

- **sur un Mac**, est dessiné dès que la page le demande, et rejoint le dossier. Si macOS ne connaît pas ce nom, c'est une faute R4 ;
- **sous Linux**, se montre par un cadre vide en pointillé, et `interface` le nomme à la fin de l'essai. Il reste à relancer `symboles` sur un Mac.

Ces dessins appartiennent à Apple, qui en réserve l'usage aux interfaces d'applications pour ses systèmes : les garder avec l'application, ne pas s'en servir ailleurs. Les autres images que l'application fabrique (logos, vignettes, photos) restent des carrés gris.

### Les matières du Mac

Une interface peut avoir des surfaces translucides : du verre dépoli, ou Liquid Glass. Düppel les montre comme l'application les montre dans sa fenêtre, dans la page d'essai et dans toutes ses images. Deux cas, selon l'application.

**Elle demande la matière à macOS**, en CSS : `-apple-visual-effect: -apple-system-blur-material`. Il faut pour cela qu'elle active, en Swift, un réglage privé d'Apple (`_setUseSystemAppearance:` sur sa `WKWebView`) ; d'après ceux qui l'ont documenté, l'App Store le refuse. La fiche le dit :

```json
"matieres": "macos"
```

Düppel met alors la recette de chaque matière, mesurée sur le vrai : cinq verres dépolis (`-apple-system-blur-material`, et `-ultra-thin`, `-thin`, `-thick`, `-chrome`) et quatre Liquid Glass (`-apple-system-glass-material`, et `-clear`, `-subdued`, `-media-controls`), en clair et en sombre. Sans cette ligne, il ne montre rien à leur place : macOS ne montrerait rien non plus.

**Elle écrit son flou elle-même**, avec `backdrop-filter`. Rien à déclarer : Düppel montre ce que WebKit en fait, même dans Chrome. Les deux navigateurs diffèrent sur deux points, qu'il corrige : un `backdrop-filter` qui contient `url()` ne dessine rien dans WebKit, et l'ancienne écriture `-webkit-backdrop-filter` y marche encore.

À savoir pour l'application : dans WebKit, Liquid Glass remplit toute la couche de l'élément, jusqu'au bout de son ombre, de son contour et des enfants qui dépassent. Une boîte en verre avec une `box-shadow` a donc un second cadre de verre autour d'elle. Düppel le montre ; un verre dépoli n'a pas ce défaut.

**Sur un Mac, les images prennent les matières à macOS lui-même.** `photographier.py`, `piloter.py` et `confronter.py` font dessiner chaque matière par une vraie `WKWebView`, avec le réglage d'Apple, dans une fenêtre posée sous le fond d'écran : rien ne se voit, ni l'écran ni le clavier ne sont pris. Elle reçoit ce qu'il y a derrière la matière et, pour Liquid Glass, ce qui l'entoure. Ailleurs, ou si macOS ne peut pas (écran en veille ou verrouillé, enregistrement de l'écran refusé, réglage disparu, pas de réponse en 30 s), toute l'image suit les recettes, et l'outil dit pourquoi. `comparer.py` garde les recettes, exprès : une image à comparer à une autre ne doit dépendre ni du poste, ni de son écran.

Limites :

- dans une page d'essai ouverte dans Safari, Liquid Glass n'a pas sa déformation au bord ni son adaptation au fond, car Safari ne sait pas les refaire. Chrome les montre, et les images de Düppel aussi ;
- en sombre, les recettes de Liquid Glass s'écartent davantage du vrai qu'en clair ; dessiné par macOS, il est aussi près du vrai dans les deux thèmes. Sur une grande boîte en verre de l'app d'exemple, il n'est pas encore plus près que la recette (Preuves) ;
- dessinée par macOS, une matière coûte une demi-seconde environ par image et par matière, sur un Mac chargé ;
- une page qui ne dit pas son `color-scheme` reste claire dans une vraie `WKWebView` sans le réglage d'Apple, mais s'assombrit dans le WebKit des essais quand le thème est sombre ;
- la matière qu'une vue native pose derrière la page, et qui laisse voir le bureau, ne se voit pas. Photographiée seule, la fenêtre n'a là qu'une teinte fixe : l'application peut la donner comme fond à sa page hors du Mac ;
- la couleur que macOS donne au texte posé sur une matière (`-apple-system-vibrancy-…`) ne se reproduit pas : la console du navigateur le dit ;
- dans une fenêtre faite de plusieurs vues web, Düppel montre à travers une matière les vues posées dessous, comme macOS (vérifié) ;
- le nom de la matière doit se lire dans les fichiers de l'interface : `-apple-visual-effect`, tel quel.

### La police du système

`system-ui` et `-apple-system` donnent San Francisco sur un Mac, et une autre police ailleurs. Celle des postes Linux est de 5 à 25 % plus large, selon la taille et la graisse (mesuré avec DejaVu Sans) : un texte qui tient dans l'application débordait dans l'essai, et l'inverse.

Rien à déclarer :

- **sur un Mac**, la page d'essai montre la vraie. Elle a les mêmes largeurs que dans l'application ; Chrome, qui ne connaît pas `-apple-system`, reçoit `system-ui` à la place ;
- **ailleurs**, Düppel prend la police d'Apple dans `prive/police-apple.woff2`, si elle y est. macOS serre ou desserre son texte selon la taille ; elle a reçu ce réglage, que rien ne ferait hors d'un Mac ;
- **sans ce fichier, et dans une page exportée**, une remplaçante, `methode/police.woff2` : les dessins d'Inter, police libre très proche, aux mêmes largeurs, serrage compris.

`ui-monospace`, la version à chasse fixe (SF Mono), a sa remplaçante hors d'un Mac, exports compris : `methode/police-chasse-fixe.woff2`, les dessins de JetBrains Mono, police libre (sa licence est à côté, `methode/police-chasse-fixe-licence.txt`), à la largeur de SF Mono, graisse par graisse. Dans une chasse fixe, tous les signes ont la même largeur, proportionnelle à la taille : chaque signe se centre dans celle de SF Mono, sans changer de dessin.

La licence d'Apple permet San Francisco pour maquetter une application destinée à ses systèmes, et interdit de la redistribuer : elle n'est pas fournie ici. La licence de la remplaçante, celle d'Inter, est à côté : `methode/police-licence.txt`.

Limites :

- les deux ont les lettres latines, accents compris, et la ponctuation. Le reste (cyrillique, grec, arabe, chinois…) garde la police du poste ;
- l'italique est la même, penchée ;
- `ui-rounded` et `ui-serif` ne sont pas remplacées ;
- Chrome ne connaît pas `ui-monospace`, `ui-rounded` ni `ui-serif`, même sur un Mac.

### Une application qui a déjà son faux Mac

Elle le garde aussi. Sa fiche le nomme, et `methode/faux-mac.js` ne sert pas :

- **`fauxMac`** : ses fichiers, dans l'ordre. Le dernier, le raccord, donne à `window.FAUX_MAC` ce que les outils lui demandent : `recus` (les demandes reçues, sous la forme de la méthode), `poser(objet, champ, valeur)`, et s'il y a des calques `ouverts()` et `fermer()`. Une page emboîtée charge les mêmes fichiers : sans `FAUX_MAC` à elle, le raccord n'y fait rien. Pour `piloter.py`, `monde` (ou, s'il est rangé autrement, `lire`) et `faire` servent aussi.
- **`fenetre`** : `feux` et `tailleMin`, si le relevé ne les porte pas.
- **`contrat`, `essais`, `regles`, `lancer`** deviennent facultatifs. Sans eux, `faux_mac.py` et `cote_mac.py` ne s'appliquent pas, et les demandes au Mac ne sont pas jugées (R3) : l'application a ses propres essais pour cela. L'outil le dit.

Pour la relier à la vraie application (`--vrai`), la fiche ajoute `lancer`, et la méthode greffe la liaison sur ce faux Mac, qui reste en place. Si ses objets et ses actions ne portent pas les noms du contrat, ou s'il n'y a pas de contrat, le raccord ajoute :

- **`objets()`** : les noms des objets à lire, tels que l'application les comprend. Sans contrat, il est nécessaire ;
- **`accorder(vrai)`** : range dans le faux Mac les valeurs reçues, `{nom: valeur}`, puis rafraîchit la page ;
- **`simuler(action, args)`** : joue l'action devant le faux Mac, quand l'application ne la connaît pas ou ne répond plus ;
- dans la réception des messages, une action passe par `demander(action, args)`, et un objet qui se lit par une clé par `lireAuVrai(objet, params)`, tant que `vrai` n'est pas nul.

Un faux Mac d'une forme courante se passe de ce raccord : la fiche décrit sa forme, et la méthode écrit le raccord elle-même. C'est le cas d'un monde **rangé par page**, `{page: {objet: valeur}}`. La fiche ajoute **`pages`**, et le faux Mac n'a qu'à avoir :

- `monde`, rangé ainsi, et `page`, la page qui se montre, s'il la garde à part ;
- `faire(action, args)`, qui rend `{valeur}` ou `{erreur: {code}}` ;
- `recevoir(m)`, qui passe par `faire` pour chaque action, quelle que soit la forme de ses messages (`{action, num, …}` par exemple).

`pages.noms` dit sous quel nom la vraie application sert un objet : `page/objet` (par défaut) ou `objet`. `pages.montree` nomme l'objet de la vraie application qui dit la page, ou son champ (`ecran.vue`). Sans lui, le faux Mac croirait la page de départ encore montrée : une fois l'application arrêtée, le premier clic qui y ramène ne changerait rien. La méthode le signale quand le faux Mac a une `page`. Une action part d'abord à la vraie application, puis le message est rejoué devant le faux Mac, dont `faire` rend ce qu'elle a répondu : la réponse, et la page qu'elle redit, gardent la forme de l'application. Un objet qui se lit par une clé reste celui du relevé. `exemple/par-page/` en est un, sans une ligne de raccord.

Une application qui ne sert un objet que sur certains écrans refuse les autres par le code `ailleurs` : l'objet n'est alors ni montré, ni dit simulé.

Un relevé fait sans `cote_mac.py` n'a souvent pas de `chemins`. Pour mener quand même la vraie application à un lieu, la fiche les donne, dans les noms d'actions de l'application : `"chemins": {"calendrier": [{"action": "ecran.aller", "args": {"vue": "calendrier"}}]}`, ou le nom du fichier qui les porte. À chaque départ, la liaison repart à neuf puis joue le chemin du lieu ; celui du relevé, s'il y en a un, passe avant. Un lieu sans chemin, ni au relevé ni dans la fiche, part de l'état de départ de l'application, et `piloter.py` le dit.

**Sans contrat, les actions qui agissent au-dehors se disent dans la fiche**, `auDehors` : `{action: ce qu'elle fait pour de vrai}`. Elles restent alors simulées, comme celles que `mac` marque au contrat, sauf demande « pour de vrai », et la page le dit. Sans `auDehors` ni `bac`, toutes les actions partent à la vraie application, courriel et micro compris : `fenetre.py` et `piloter.py` l'avertissent, sans bloquer. Avec un contrat, `auDehors` n'a pas cours : c'est `mac` qui marque.

`visiter`, `comparer`, `interface`, `piloter` et `fenetre` marchent alors sur elle. `exemple/contrat/app-son-faux-mac.json` en est la plus courte version ; `app-son-faux-mac-reliee.json` y ajoute `lancer` et une action au-dehors, l'aide ; `exemple/par-page/app.json` est une app au faux Mac rangé par page, aux messages d'une autre forme.

Un ordre qui évite de tout construire avant de rien voir : un objet et une action, d'abord ; le contrat, le côté Mac, le relevé ; puis la règle du faux Mac et l'essai d'interface ; puis les autres objets.

## Limites

**Ce qui reste au Mac, et que ces outils ne vérifient pas :**

- la fenêtre elle-même : la déplacer, la redimensionner à la souris, l'entrée réelle en plein écran ;
- les menus du système, le Dock, les notifications, les raccourcis de la barre des menus ;
- les autorisations que macOS demande (localisation, fichiers, accessibilité) ;
- toute action qui prend l'écran, comme ouvrir le navigateur. Le contrat la marque `mac`, avec la raison, et elle est comptée comme sans essai.

**Ce que l'essai d'interface ne sait pas dire :**

- si l'interface est belle, claire, ou bien écrite ; il dit qu'elle tient ;
- si un clic fait *la bonne chose* : il vérifie qu'il fait quelque chose, et que la demande est au contrat ;
- le clavier, le glisser-déposer, le double-clic, le clic droit : `piloter.py` les joue, sous l'œil d'une session ;
- la liste qu'ouvre un `<select>`, dessinée par le système ;
- une page emboîtée venue d'une autre origine : le navigateur ne laisse pas lire dedans, elle n'est pas essayée ;
- dans une fenêtre que le Swift assemble, la place des pages entre deux tailles relevées, ou après une action qui mène dans un état qu'aucun lieu ne montre : elle est prise au plus proche et dite non vérifiée ; une vue de la fenêtre qui n'est pas une vue web (une barre d'outils native) n'est pas refaite ;
- les différences entre le WebKit de Linux et celui du Mac. La police du système a une remplaçante aux mêmes largeurs, à environ 1 % près (« La police du système ») ; un texte ajusté au pixel peut encore tenir d'un côté et déborder de l'autre.

**Ce que la comparaison ne sait pas dire :**

- si un écart est le bon : c'est à la session d'en juger, puis à la personne ;
- un changement qui demande plusieurs clics de suite, ou un clic dans une autre forme de fenêtre que la première : la comparaison joue un clic à la fois, deux commandes par genre, et une même commande dans deux lieux au plus. Aller plus loin se fait avec `piloter.py` ;
- le côté Mac : une modification du cœur ne se voit ici que par un nouveau relevé.

**Hors de vue de la recherche d'incohérences :**

- un écran seul mal dessiné, ou une incohérence dans un endroit qu'aucun lieu du relevé ne montre ;
- une phrase de l'interface que le cœur fournit : elle passe pour une donnée ;
- deux mots différents pour la même chose (« Supprimer », « Effacer ») ;
- l'espace entre deux blocs, et l'aspect dans une autre forme ou un autre thème que les premiers.

**Hors de vue de la visite :**

- un écran qui n'est pas un lieu du relevé : un onglet, un menu ou une feuille qu'il faut ouvrir par un clic ;
- une phrase que le cœur a écrite dans la langue du relevé : changer la langue ne change que les mots de l'interface.

**Hors de portée des captures :**

- la matière que macOS dessine hors de la page : la transparence d'une barre de côté native sur le bureau, l'ombre de la fenêtre, un menu du système ;
- un champ de date vide (`<input type="date">`) : le navigateur y montre le vrai jour, et l'image change chaque jour ;
- les images que l'application sert elle-même : des carrés gris, sauf les symboles du système et celles que `servis` donne ;
- `autour` ne cherche pas dans une page emboîtée.

**Ce qui peut tromper :**

- le faux Mac n'est vérifié que pour les actions qui ont un essai, et pour les suites d'actions qui mènent à un lieu. Une autre suite peut s'écarter du vrai sans que rien ne le dise ;
- une simulation réagit comme on l'a écrite, pas comme le vrai service ; le jour où le cœur existe, ses vrais refus corrigent les issues ;
- un objet qui se lit avec une clé garde la valeur du relevé, même si une action aurait dû la changer ;
- deux boutons d'un même genre sont essayés, pas tous, et la profondeur des clics est limitée par la fiche.

## Preuves

Mesuré sur l'application de tâches, dans une machine Linux du cloud (4 cœurs), le 31 décembre 2026, sur la version publiée ce jour-là ; la colonne Mac est plus ancienne, du 30 et du 31 décembre, sur un seul Mac (M1, 8 Go), quand l'exemple était plus petit (46 essais, 11 lieux) :

| Essai | Linux, version du 31 décembre | Mac, version précédente |
|---|---|---|
| Le vrai cœur, application cachée | | 46 essais sans faute, 20 actions sur 21 (la dernière ouvre le navigateur) |
| Le faux Mac | 53 essais sur 53, les 12 lieux rejoués à l'identique, en 1 seconde | Les 46 mêmes essais, les 11 lieux rejoués à l'identique |
| L'interface devant le faux Mac | 662 clics sans faute, 12 lieux, 5 formes de fenêtre, en 181 secondes | 585 clics sans faute, en 259 secondes |
| Les casses posées exprès (`--epreuve`) | Les 9 vues | Toutes vues |

Une seule application réelle a été reliée à la page d'essai. Ni une interface en React, ni la page d'essai dans Safari sur un Mac n'ont été essayées.

Les matières du Mac ont été comparées à une vraie `WKWebView` photographiée. L'écart moyen (ΔE2000 : 0, identique) va de 1,0 à 2,3 pour le verre dépoli ; pour Liquid Glass, il est d'environ 2 en clair et 3,8 en sombre, et monte jusqu'à 11 au bord.
