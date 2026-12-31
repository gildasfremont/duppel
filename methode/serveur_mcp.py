#!/usr/bin/env python3
"""Düppel en MCP : un projet demande la méthode et ses essais, sans connaître ce dossier. Rien que la bibliothèque standard.

    claude mcp add --scope user duppel -- python3 <ce dossier>/serveur_mcp.py      pour tous les projets d'un poste
    l'outil `installer`                                                              pour un projet, où qu'il s'ouvre

Chaque outil lance le programme de ce dossier qui porte son nom, et rend sa sortie. Un essai rouge n'est pas une panne du
serveur : il se lit dans la sortie, avec son code de retour."""
import base64, hashlib, json, os, re, shutil, signal, subprocess, sys, tempfile, threading, time

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
COPIE = "COPIE.json"
DEPART = """Düppel essaie une application Mac dont l'interface est une page web : l'interface sous Linux ou sur un Mac, devant un faux Mac ; le vrai cœur sur un Mac, application cachée.

1. Vérifier que l'application s'y prête : guide("L'architecture que cela impose"), puis guide("Applications auxquelles elle ne convient pas"). Le dire si elle ne s'y prête pas.
2. Regarder d'abord les essais que le projet a déjà : Düppel s'y ajoute, et ne remplace que ce qu'elle fait mieux.
3. configurer(fiche), même si la fiche n'existe pas encore : ce qui est en place, ce qui reste à faire, dans l'ordre. Le relancer après chaque réglage. C'est le même geste pour une application déjà branchée qui se met à jour.
4. installer(projet) : la copie voyage avec le projet, donc jusque dans le cloud.
5. Écrire un objet et une action, de bout en bout, avant les autres : guide("La reprendre pour une autre application"). Le modèle est dans exemple/, à côté de methode/.
6. Sur un Mac : cote_mac, avec relever la première fois. Sans Mac : confier cette étape à une session qui en a un, puis reprendre.
7. Partout : faux_mac, puis interface ; puis chacun avec epreuve, pour savoir que l'essai voit les fautes.

Ce qui sort de l'application (envoi, connexion, micro, appareil, autorisation) ne marche pas dans le cloud, et c'est normal. Le simuler, réussite et échecs, sans attendre qu'on le demande : guide("Simuler l'extérieur"). Préparer aussi des données plausibles et de quoi remplir les connexions et les formulaires : guide("Des données fictives"). Ce sont des conseils : si la personne veut autre chose, faire comme elle veut.

Une fois l'application branchée, à chaque modification, sans attendre qu'on le demande :
- en arrivant, sur une branche à soi : ensemble avec annoncer, pour que les autres agents sachent ; puis prendre et envoyer à chaque petit pas : guide("Travailler à plusieurs"). Chaque geste commite et pousse cette branche ; sur la branche principale, il refuse sans demande de la personne ;
- avant : prevoir, pour dire à la personne, en une ligne et avant de toucher au code, si sa remarque se règle tout de suite dans le web ou demande une recompilation. Ne jamais lancer une recompilation sans son accord : guide("Savoir avant de modifier") ;
- pour revoir toute l'interface, ou chercher ce qui cloche avant de savoir où : visiter, qui montre tous les écrans en planches, dans chaque réglage de la fiche ; puis incoherences, qui rapproche ce qui se dit ou se dessine de deux façons ;
- pendant : piloter, pour prendre la main (pointeur, clavier, fenêtre ou pleine taille) et voir l'effet de ce qu'on vient d'écrire ;
- après : comparer, en disant d'abord l'attente. Rien ne doit changer (attendu « aucun ») : l'outil tranche. Un changement est voulu (attendu « ecart », et dans pour dire où) : regarder chaque écart et son image, et juger si c'est le changement demandé, et lui seul. Avec vite entre deux retouches, sans avant de livrer ;
- avant de livrer : interface, et montrer à la personne les images avant | après ;
- à chaque version, si l'application a un site ou des notes : photographier, qui refait ses captures d'écran ;
- sur un Mac où l'application est compilée : piloter avec vrai, et la vraie application répond ; rien à lui ajouter, tout ce qu'elle ne sait pas faire est simulé : guide("Reliée à la vraie application") ;
- pour que la personne essaie elle-même : sur son poste, fenetre, et lui donner l'adresse ; depuis le cloud, fenetre avec dossier, le publier et lui donner le lien.

Ne jamais assouplir une règle ni retoucher un relevé pour faire passer un essai. Si methode/ ne convient pas à l'application, ou si un essai se trompe, ne rien contourner, et le dire à la personne : guide("Proposer une amélioration")."""

# Reçu par chaque session dès la connexion, sans rien appeler : la règle tient donc ici, et le détail dans le skill et le guide.
CONSIGNES = """Pour essayer une application Mac sans prendre l'écran, y compris depuis le cloud. Appeler `guide` d'abord. Pour brancher une application, ou la mettre à jour de Düppel : `configurer`, qui dit ce qui lui manque.

D'autres agents travaillent peut-être sur la même application, ici, dans le cloud ou sur un autre poste. Ensemble par défaut, avec l'outil `ensemble`, sur une branche à soi : `annoncer` avant de modifier ; `prendre` le travail des autres avant chaque petit pas et une fois ce pas commité, vérifier que l'application tient, `envoyer` ; `fini` à la fin. Chaque geste commite et pousse la branche courante, et la phrase annoncée devient un fichier et un message de commit, publics si le dépôt l'est : la première fois, le dire à la personne. Sur la branche principale, `ensemble` refuse : en prendre une autre, et `principale` seulement si la personne a demandé d'y travailler. Un conflit se règle tout de suite, en gardant les deux intentions. Ne travailler à part (`aPart`) que si la personne l'a demandé ; si ce serait plus sûr, le lui proposer. Les autres outils ne joignent pas le réseau : les nouvelles qu'ils donnent datent du dernier appel à `ensemble`.

Quand une personne commente une application dont l'interface est une page web, AVANT de toucher au code : appeler `prevoir` (toutes ses remarques en un appel), puis lui écrire aussitôt, dans un message et avant tout autre outil, une ligne par remarque : si elle se règle tout de suite dans le web ou demande une recompilation. Le dire au compte rendu final est trop tard : elle ne s'y prépare pas de la même façon.
- Immédiat : le faire sans attendre.
- Recompilation : ne pas compiler sans son accord ; les inscrire avec `attente` ; elle les lit dans la barre de la page d'essai et y donne son go, quand elle veut.
- Les deux : montrer d'abord la part web, en disant que le reste est simulé.
- Inconnu : lire le code du cœur avant d'annoncer.
Si une recompilation se découvre en cours de route, s'arrêter et le dire. Ne pas cacher dans le web une donnée ou une règle qui revient au cœur.

Une action qui sort de l'application (envoi, connexion, enregistrement) ne doit pas rester morte dans la page d'essai : la simuler, échecs compris, et le dire. Voir `guide` (« Simuler l'extérieur », « Des données fictives »)."""

FICHE = {"type": "string", "description": "Chemin absolu de la fiche de l'application (app.json)"}
EPREUVE = {"type": "boolean", "description": "Poser une casse exprès par règle : chacune doit se voir"}


def outil(nom, dit, champs, requis=(), lit=False):
    return {"name": nom, "description": dit, "inputSchema": {"type": "object", "properties": champs, "required": list(requis)},
            "annotations": {"readOnlyHint": lit, "destructiveHint": False}}


OUTILS = [
    outil("guide", "Par où commencer pour essayer une application Mac sans prendre l'écran, y compris depuis le cloud. À appeler en premier. Avec `sujet`, une section de la méthode.",
          {"sujet": {"type": "string", "description": "Le titre d'une section, ou un morceau de ce titre"}}, lit=True),
    outil("configurer", "Branche une application sur Düppel, ou la remet à niveau après une mise à jour : le même geste. Lit la fiche telle qu'elle est et dit, réglage par réglage, ce qui est en place, ce qui reste à faire et ce qui se choisit, avec la section du guide. Ne lance et ne modifie rien. Une fraction de seconde.",
          {"fiche": {"type": "string", "description": "Chemin absolu de la fiche de l'application (app.json) ; elle peut ne pas exister encore"}}, ["fiche"], True),
    outil("installer", "Copie Düppel dans un projet (outils/duppel), pose son skill (.claude/skills) et la déclare dans son .mcp.json : les sessions du cloud l'ont alors aussi. Relancé, il met la copie à jour sans écraser un fichier retouché.",
          {"projet": {"type": "string", "description": "Chemin absolu de la racine du projet"}}, ["projet"]),
    outil("prevoir", "Avant de modifier : dit, remarque par remarque, si elle se règle tout de suite dans l'interface web, demande une recompilation, ou les deux, avec la phrase à dire à la personne. À appeler dès qu'elle commente l'application, avant de toucher au code, et avant de compiler. Ne lance et ne modifie rien. Une fraction de seconde.",
          {"fiche": FICHE, "remarques": {"type": "array", "description": "Une par remarque de la personne", "items": {"type": "object", "required": ["remarque"], "properties": {
              "remarque": {"type": "string", "description": "La remarque, en quelques mots"},
              "besoins": {"type": "array", "items": {"type": "string"}, "description": "Les noms du contrat qu'elle demande, y compris ceux qui n'y sont pas encore : objet (taches), champ (taches.note), action (tache.deplacer), argument (tache.deplacer.liste). Vide si elle ne touche qu'à l'aspect"},
              "fichiers": {"type": "array", "items": {"type": "string"}, "description": "Les fichiers qu'on prévoit de changer, depuis la racine du projet"}}}},
           "depuis": {"type": "string", "description": "Classer aussi les fichiers déjà modifiés depuis ce commit (HEAD : pas encore commités), pour voir si une recompilation s'est glissée en cours de route"}}, ["fiche"], True),
    outil("attente", "Les modifications qui ne sont pas encore dans l'application, web ou recompilation. La personne les lit dans la barre de la page d'essai et y donne son go, sans que la conversation les résume. Inscrire chacune dès qu'elle est annoncée ; sans geste, lire la liste et les go donnés. Une fraction de seconde.",
          {"fiche": FICHE, "geste": {"type": "string", "enum": ["ajouter", "ecrit", "go", "fait", "retirer"], "description": "ajouter : quoi porte les modifications, dites en mots de la personne. ecrit : leur code l'est maintenant. go : seulement si la personne vient de le dire dans la conversation, jamais de soi-même ; sans quoi, tout. fait : dans l'app, sort de la liste ; sans quoi, ce qui a eu son go. retirer : abandonné"},
           "quoi": {"type": "array", "items": {"type": "string"}, "description": "Les modifications à ajouter, ou les repères (M1, M2…)"},
           "aEcrire": {"type": "boolean", "description": "Avec ajouter : le code n'est pas encore écrit"},
           "sansMac": {"type": "boolean", "description": "Avec ajouter : que du web, rien à recompiler. Sans lui, la modification porte l'icône du Mac"}}, ["fiche"]),
    outil("ensemble", "Travailler à plusieurs agents sur la même application, cloud et postes confondus, par les branches de git. Joint toujours le dépôt distant et en reçoit les branches, à part (refs/duppel/*). Sans geste : qui travaille, sur quoi, ce qu'il reste à prendre, ce qui se croise ; rien d'autre ne s'écrit. S'annoncer avant de modifier ; prendre puis envoyer à chaque petit pas commité. Un geste commite (l'annonce seule, ou la fusion du travail des autres) et pousse la branche courante, jamais une autre ; sur la branche principale, il refuse sans `principale`. Quelques secondes.",
          {"fiche": FICHE, "geste": {"type": "string", "enum": ["annoncer", "prendre", "envoyer", "rejoindre", "fini", "retirer"], "description": "annoncer : quoi dit le travail en une phrase. prendre : fusionne ici le travail des autres ; un conflit reste ouvert, à régler tout de suite en gardant les deux intentions. envoyer : le pas est commité et l'application tient. rejoindre : un travail à part (quoi : son repère) revient avec les autres. fini : terminé (quoi : son repère). retirer : abandonné, personne ne le prendra plus (quoi : son repère)"},
           "quoi": {"type": "array", "items": {"type": "string"}, "maxItems": 1, "description": "La phrase à annoncer, dans les mots de la personne, ou un repère (T1a2b)"},
           "aPart": {"type": "string", "description": "Avec annoncer, et seulement si la personne a demandé un travail séparé : la raison. Personne ne le prendra"},
           "principale": {"type": "boolean", "description": "Avec un geste, et seulement si la personne a demandé de travailler sur la branche principale : il y commite et l'envoie"}}, ["fiche"]),
    outil("faux_mac", "Vérifie que le faux Mac répond comme le vrai. Quelques secondes, avec ou sans Mac.", {"fiche": FICHE, "epreuve": EPREUVE}, ["fiche"], True),
    outil("interface", "Essaie la vraie interface à la souris dans WebKit, devant le faux Mac : tout ce qui se clique, dans chaque lieu et chaque forme de fenêtre. Une à plusieurs minutes, avec ou sans Mac. Ne prend pas l'écran.",
          {"fiche": FICHE, "lieux": {"type": "array", "items": {"type": "string"}, "description": "Ces lieux seulement ; sans, tous"}, "epreuve": EPREUVE}, ["fiche"], True),
    outil("comparer", "Compare l'interface avant et après une modification : écrans, mots, commandes, effet des clics. Dire d'abord si un écart est attendu. Rend les écarts en mots et en images avant | après : à la session de juger ceux qui étaient voulus. À lancer à chaque modification. Quelques secondes avec vite, avec ou sans Mac.",
          {"fiche": FICHE, "attendu": {"type": "string", "enum": ["aucun", "ecart"], "description": "aucun : rien ne doit changer, l'outil tranche. ecart : un changement est voulu, la session juge"},
           "dans": {"type": "array", "items": {"type": "string"}, "description": "Les lieux où l'écart est voulu ; un écart ailleurs est une faute"},
           "lieux": {"type": "array", "items": {"type": "string"}, "description": "Ne regarder que ces lieux ; sans, tous"},
           "vite": {"type": "boolean", "description": "Les écrans seulement, sans les clics"},
           "avant": {"type": "string", "description": "Un commit, une branche, ou le chemin de l'app.json d'une autre copie ; sans, le dernier commit"}, "epreuve": EPREUVE}, ["fiche"], True),
    outil("visiter", "Montre tous les écrans d'un coup d'œil, en planches : chaque lieu du relevé, dans chaque réglage que l'application déclare (taille, thème, langue, et les siens). Pour revoir toute l'interface, ou chercher ce qui cloche avant de savoir où. Sans Mac. Rend les premières planches, le chemin des autres et une page pour la personne. De quelques secondes à une minute ; croiser multiplie les écrans.",
          {"fiche": FICHE, "lieux": {"type": "array", "items": {"type": "string"}, "description": "Ces lieux seulement ; sans, tous"},
           "fixer": {"type": "object", "additionalProperties": {"type": "string"}, "description": "Partir de ces valeurs, {paramètre: valeur} : {\"langue\": \"anglais\", \"taille\": \"la plus petite\"}"},
           "croiser": {"type": "boolean", "description": "Toutes les combinaisons ; sans, un seul paramètre change à la fois"},
           "vers": {"type": "string", "description": "Chemin absolu du dossier à écrire : neuf, vide, ou une visite déjà faite ; sans, le dossier temporaire du poste"}}, ["fiche"], True),
    outil("photographier", "Refait les captures d'écran d'une application pour son site ou ses notes de version : un fichier captures.json décrit ce qu'on veut voir (un lieu, des gestes, une taille, un réglage), l'outil prend les images. À lancer à chaque version. N'écrit que celles qui changent, et dit lesquelles. Sans ouvrir l'application ; sur un Mac pour publier (les polices). Quelques secondes. Écrire le fichier : guide(\"Les captures d'écran d'une version\").",
          {"fiche": {"type": "string", "description": "Chemin absolu de captures.json (pas de app.json : il la nomme)"},
           "noms": {"type": "array", "items": {"type": "string"}, "description": "Ces captures seulement ; sans, toutes"},
           "version": {"type": "string", "description": "Une étiquette, une branche ou un commit : l'interface telle qu'elle était alors"},
           "vers": {"type": "string", "description": "Chemin absolu du dossier à écrire ; sans, celui du fichier"},
           "verifier": {"type": "boolean", "description": "N'écrire rien : dire seulement quelles images ne sont plus à jour"}}, ["fiche"]),
    outil("incoherences", "Rapproche ce qui se dit ou se dessine de deux façons dans l'interface : heures, dates, durées, signes, majuscules ; une commande de même nom, des titres, des boutons, des alignements presque pareils. Dans tous les lieux et chaque langue de la fiche. Rend chaque cas en mots et en image, les façons côte à côte : à la session de juger lesquelles étaient voulues. Pour une revue, avant de livrer un écran neuf. Sans Mac, moins d'une minute.",
          {"fiche": FICHE, "lieux": {"type": "array", "items": {"type": "string"}, "description": "Ces lieux seulement ; sans, tous"}, "epreuve": EPREUVE}, ["fiche"], True),
    outil("piloter", "Prend la main sur l'interface de l'application : pointeur, clavier, en fenêtre à n'importe quelle taille ou en pleine taille. Elle reste ouverte d'un appel à l'autre. Rend l'effet de chaque geste et une image ; sans geste, aussi tout ce qui est simulé et les jeux de données. Une seconde ou deux une fois ouverte.",
          {"fiche": FICHE, "gestes": {"type": "array", "items": {"type": "string"}, "description": "Dans l'ordre ; sans, regarder. clic <nom> ou clic <x> <y> (aussi double, droit, survol) ; glisser <x> <y> <x2> <y2>, ou glisser <nom> > <nom> ; taper <texte> ; touche <Entrée, Échap, Cmd+Z…> ; defiler <pixels> [<x> <y>] ; plein (la pleine taille) ; fenetre (en revenir) ; volet (en pleine taille, descendre ou ranger le volet des trois ronds) ; taille <l> <h> ; ecran <l> <h> ; lieu <nom> ; lire <objet> ; issue <action> > <issue> (la réaction d'une action simulée, échecs compris) ; remplir <jeu> (les champs, avec de fausses données) ; finir (mener les simulations à leur fin) ; faire <action> <args JSON> (sans passer par l'écran) ; fermer"},
           "vrai": {"type": "boolean", "description": "Sur le Mac où l'application est compilée : elle répond elle-même, cachée, à la place du faux Mac. Une action qui agit au-dehors reste simulée, sauf : issue <action> > pour de vrai"}}, ["fiche"]),
    outil("fenetre", "Pour qu'une personne se serve elle-même de l'interface, dans son navigateur, en fenêtre redimensionnable ou en pleine taille. Sans dossier, sur le poste de la personne : rend l'adresse de la page d'essai, une seule par poste, où chaque branche a sa page, mise à jour en direct, et où « Ensemble » assemble les travaux en cours. Avec dossier, depuis le cloud : écrit l'interface en fichiers, une copie figée, à publier ensuite en page privée, tout le dossier, index.html en entrée.",
          {"fiche": FICHE, "dossier": {"type": "string", "description": "Chemin absolu du dossier à écrire : neuf, vide, ou un export déjà fait. Sans lui, la page s'ouvre sur ce poste"}}, ["fiche"]),
    outil("symboles", "Dessine les symboles du système (SF Symbols) que l'interface demande à l'application, et les garde avec elle : la page d'essai les montre alors partout, même dans le cloud. Demande un Mac. À relancer quand un essai en signale un pas encore dessiné. Une seconde ou deux, sans prendre l'écran.",
          {"fiche": FICHE}, ["fiche"]),
    outil("cote_mac", "Vérifie le contrat sur la vraie application, cachée. Demande un Mac et l'application déjà compilée.",
          {"fiche": FICHE, "epreuve": EPREUVE, "relever": {"type": "boolean", "description": "Réécrire le relevé et les effets attendus : ils deviennent la référence, à relire avant de les garder. Seulement après un changement voulu du cœur ou du contrat"}}, ["fiche"]),
]


class Erreur(Exception):
    pass


def guide(sujet=None):
    with open(os.path.join(RACINE, "METHODE.md"), encoding="utf-8") as f:
        texte = f.read()
    # Un « # » dans un bloc de code n'est pas un titre.
    titres, code, place = [], False, 0
    for l in texte.splitlines(keepends=True):
        code ^= l.startswith("```")
        if not code and (m := re.match(r"(#{2,3}) (.+)", l)):
            titres.append((len(m[1]), m[2].strip(), place))
        place += len(l)
    if not sujet:
        return version() + "\n\n" + DEPART + "\n\nSections de la méthode :\n" + "\n".join("  " * (n - 2) + "- " + t for n, t, _ in titres)
    droit = lambda t: t.lower().replace("’", "'")
    trouves = [k for k, (_, t, _) in enumerate(titres) if droit(t) == droit(sujet)] or [k for k, (_, t, _) in enumerate(titres) if droit(sujet) in droit(t)]
    if not trouves:
        raise Erreur("aucune section de ce nom. Sections : " + " ; ".join(t for _, t, _ in titres))
    n, _, debut = titres[trouves[0]]
    return texte[debut:next((d for m, _, d in titres[trouves[0] + 1:] if m <= n), len(texte))].strip()


# La version servie : le commit d'où part ce serveur et, si son dépôt se joint, son retard sur main. Le clone est lu, jamais
# modifié : ni fetch, ni pull ; ce qui manque du main distant se reçoit dans un dossier temporaire qui emprunte ses objets.
# Elle se cherche au démarrage, à part : le serveur répond aussitôt, et guide ou installer l'attendent au plus ATTENTE secondes.
ATTENTE = 8
VERSION = {}
VERSION_PRETE = threading.Event()


def _git(*a, dans=RACINE, delai=ATTENTE):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": os.environ.get("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")}
    r = subprocess.run(["git", "-C", dans, *a], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=delai, env=env)
    if r.returncode:
        raise Erreur((r.stderr.strip().splitlines() or [f"git {a[0]} : code {r.returncode}"])[0].removeprefix("fatal: "))
    return r.stdout.strip()


def chercher_version():
    try:
        VERSION["texte"] = _chercher_version() + time.strftime(" (vu à %H:%M)")
    except Exception as x:
        VERSION["texte"] = f"Version servie inconnue ({type(x).__name__} : {x}) : non vérifiée."
    finally:
        VERSION_PRETE.set()


def _chercher_version():
    f_copie = os.path.join(RACINE, COPIE)
    if os.path.exists(f_copie):
        with open(f_copie, encoding="utf-8") as d:
            source = json.load(d).get("source", "?")
        return (f"Düppel servie : une copie de projet ({source}). Son retard sur main n'est pas vérifié d'ici : "
                "relancer installer depuis un clone à jour du dépôt de Düppel pour la mettre à jour.")
    try:
        tete = _git("rev-parse", "HEAD")
    except (Erreur, OSError, subprocess.TimeoutExpired):
        return "Düppel servie : ni une copie ni un clone git lisible. Version non vérifiée."
    court, date = _git("log", "-1", "--format=%h %cs").split()
    servi = f"Düppel servie : commit {court} du {date}"
    try:
        if subprocess.run(["git", "-C", RACINE, "diff", "--quiet", "HEAD", "--", "METHODE.md", "methode", "exemple"],
                          capture_output=True, stdin=subprocess.DEVNULL, timeout=ATTENTE).returncode:
            servi += ", avec des fichiers modifiés dans le clone"
    except subprocess.TimeoutExpired:
        pass
    try:
        depot = _git("remote", "get-url", "origin")
        ligne = _git("ls-remote", "origin", "refs/heads/main")
    except (Erreur, OSError, subprocess.TimeoutExpired) as x:
        raison = "plus de " + str(ATTENTE) + " s" if isinstance(x, subprocess.TimeoutExpired) else str(x)
        return f"{servi}. Le dépôt ne se joint pas ({raison}) : retard sur main non vérifié."
    if not ligne:
        return f"{servi}. Le dépôt n'a pas de main : retard non vérifié."
    main = ligne.split()[0]
    if main == tete:
        return f"{servi}, à jour avec main."
    try:
        retard = _retard(tete, main, depot)
    except (Erreur, OSError, subprocess.TimeoutExpired) as x:
        return f"{servi}. main est à {main[:7]}, autre commit ; le retard ne se compte pas ({x}) : non vérifié."
    if retard is None:
        return f"{servi}, en avance sur main ({main[:7]}) ou à côté : ce n'est pas la version livrée."
    return (f"{servi}, en retard de {retard} commit{'s' if retard > 1 else ''} sur main ({main[:7]}). "
            f"Pour servir la dernière : git -C {RACINE} pull, puis relancer le serveur.")


def _retard(tete, main, depot):
    """Le nombre de commits de main absents d'ici ; None si main ne descend pas de ce commit."""
    if subprocess.run(["git", "-C", RACINE, "cat-file", "-e", main + "^{commit}"], capture_output=True, stdin=subprocess.DEVNULL).returncode:
        import tempfile
        objets = _git("rev-parse", "--path-format=absolute", "--git-common-dir")
        prets = tempfile.mkdtemp(prefix="duppel-version-")
        try:
            _git("init", "-q", "--bare", prets, dans=prets)
            with open(os.path.join(prets, "objects", "info", "alternates"), "w") as d:
                d.write(os.path.join(objets, "objects") + "\n")
            _git("fetch", "-q", "--no-tags", depot, "refs/heads/main", dans=prets)
            return _compter(prets, tete, main)
        finally:
            shutil.rmtree(prets, ignore_errors=True)
    return _compter(RACINE, tete, main)


def _compter(dans, tete, main):
    if subprocess.run(["git", "-C", dans, "merge-base", "--is-ancestor", tete, main], capture_output=True, stdin=subprocess.DEVNULL).returncode:
        return None
    return int(_git("rev-list", "--count", f"{tete}..{main}", dans=dans))


def version(neuve=False):
    """Celle du démarrage pour guide ; neuve pour installer, qui copie ce qu'il sert et doit le savoir à l'instant."""
    if neuve:
        VERSION_PRETE.wait(ATTENTE * 3)
        VERSION_PRETE.clear()
        chercher_version()
    VERSION_PRETE.wait(ATTENTE * 3)
    return VERSION.get("texte", f"Version servie : vérification en cours depuis plus de {ATTENTE * 3} s, non vérifiée.")


def empreinte(f):
    with open(f, "rb") as d:
        return hashlib.sha256(d.read()).hexdigest()


def ecrivable(f):
    """Ce fichier peut-il s'écrire ? Essayé pour de vrai, sans rien y changer : ouvert en ajout s'il est là, sinon créé puis
    retiré, ou, si son dossier n'existe pas encore, un fichier d'essai dans le plus proche dossier qui existe."""
    # Un chemin relatif sans dossier remonterait sans fin vers « ».
    f = os.path.abspath(f)
    try:
        if os.path.exists(f):
            open(f, "a").close()
        elif os.path.isdir(d := os.path.dirname(f)):
            os.close(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL))
            os.remove(f)
        else:
            while not os.path.isdir(d):
                d = os.path.dirname(d)
            tempfile.TemporaryFile(dir=d).close()
        return True
    except OSError:
        return False


# Son chemin depuis outils/duppel, comme les autres clés de COPIE.json.
SKILL = "../../.claude/skills/web-ou-recompilation/SKILL.md"


def installer(projet):
    projet = os.path.realpath(projet)
    if not os.path.isabs(projet) or not os.path.isdir(projet):
        raise Erreur(f"pas un dossier : {projet}")
    if os.path.exists(os.path.join(RACINE, COPIE)):
        raise Erreur("ce serveur est lui-même une copie : installer depuis le dépôt de Düppel")
    if projet == os.path.realpath(RACINE):
        raise Erreur("c'est le dépôt de Düppel lui-même")
    git = lambda *a: subprocess.run(["git", "-C", RACINE, *a], capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL).stdout
    # Seulement les fichiers suivis par git : ni compilation, ni cache.
    # Dans la copie publique, la méthode s'appelle METHODE.md et renvoie à l'accueil : les deux voyagent, avec la licence, que la
    # licence MIT demande de garder avec chaque copie. Entre apostrophes : publier.py renomme ailleurs le nom de la méthode, entre guillemets.
    fichiers = [f for f in git("ls-files", "-z", "--", 'README.md', 'METHODE.md', 'LICENSE', "methode", "exemple").split("\0") if f]
    # Le skill se range où les sessions du projet le cherchent ; le reste, dans outils/duppel.
    origine = {**{f: f for f in fichiers}, SKILL: "methode/skill/SKILL.md"}
    vers, f_config = os.path.join(projet, "outils", "duppel"), os.path.join(projet, ".mcp.json")
    config = {}
    if os.path.exists(f_config):
        try:
            with open(f_config, encoding="utf-8") as d:
                config = json.load(d)
            config.setdefault("mcpServers", {}).get("duppel")
        except (ValueError, AttributeError):
            raise Erreur(f"{f_config} ne se lit pas : rien n'a été copié")
    f_copie = os.path.join(vers, COPIE)
    avant = {}
    if os.path.exists(f_copie):
        with open(f_copie, encoding="utf-8") as d:
            avant = json.load(d)["fichiers"]
    copies, gardes, notes = [], [], {}
    for f in origine:
        ici, la = os.path.join(RACINE, origine[f]), os.path.join(vers, f)
        neuf = empreinte(ici)
        # Un fichier déjà là que l'on n'a pas posé tel quel appartient au projet : on le laisse, et on garde l'empreinte d'origine.
        if os.path.exists(la) and empreinte(la) not in (neuf, avant.get(f)):
            gardes.append(f)
            notes[f] = avant.get(f)
            continue
        notes[f] = neuf
        if not os.path.exists(la) or empreinte(la) != neuf:
            copies.append(f)
    declarer = "duppel" not in config.setdefault("mcpServers", {})
    # Tout ce qui s'écrira, essayé avant d'écrire : un bac à sable ne se voit pas dans les droits des fichiers.
    if refuses := [os.path.relpath(x, projet) for x in [*(os.path.join(vers, f) for f in copies), f_copie, *([f_config] if declarer else [])] if not ecrivable(x)]:
        raise Erreur(f"ce poste empêche d'écrire {', '.join(refuses[:4])}{'…' if len(refuses) > 4 else ''} : rien n'a été copié."
                     " Lancer installer hors du bac à sable de la session : par l'outil MCP installer du serveur de Düppel")
    for f in copies:
        os.makedirs(os.path.dirname(os.path.join(vers, f)), exist_ok=True)
        shutil.copy2(os.path.join(RACINE, origine[f]), os.path.join(vers, f))
    partis = sorted(set(avant) - set(origine))
    with open(f_copie, "w", encoding="utf-8") as d:
        json.dump({"source": "le dépôt de Düppel, commit " + git("rev-parse", "--short", "HEAD").strip(),
                   "pourquoi": "voyager avec le projet : une session du cloud n'a que lui",
                   "sens": "descend : une retouche se propose au dépôt de Düppel (METHODE.md, « Proposer une amélioration ») ; « installer » met à jour",
                   "fichiers": notes}, d, ensure_ascii=False, indent=1)
        d.write("\n")
    voulu = {"command": "python3", "args": ["outils/duppel/methode/serveur_mcp.py"]}
    if declarer:
        config["mcpServers"]["duppel"] = voulu
        with open(f_config, "w", encoding="utf-8") as d:
            json.dump(config, d, ensure_ascii=False, indent=2)
            d.write("\n")
    l = [f"{len(copies)} fichiers copiés dans {vers}, {len(origine) - len(copies) - len(gardes)} déjà à jour. .mcp.json déclare le serveur. Le skill « web-ou-recompilation » est dans .claude/skills/."]
    if not subprocess.run(["git", "-C", projet, "check-ignore", "-q", os.path.join(vers, SKILL)], capture_output=True, stdin=subprocess.DEVNULL).returncode:
        l.append("✗ ce projet fait ignorer .claude/skills par git : le skill ne voyagera pas jusqu'au cloud sans une exception dans son .gitignore")
    if gardes:
        l.append("Gardés, car retouchés dans le projet : " + ", ".join(gardes))
    if partis:
        l.append("Plus dans Düppel, laissés en place : " + ", ".join(partis))
    return "\n".join([*l, version(neuve=True), "À commiter avec le projet. Suite : configurer(fiche), qui dit ce qui manque encore à l'application, la première fois comme après une mise à jour."])


# Le Python qui lance les outils. Le .mcp.json d'un projet dit « python3 », pour marcher partout, cloud compris : si Playwright
# n'y est pas, on prend celui d'un environnement virtuel du projet ou de Düppel, ou DOUBLURE_PYTHON.
PYTHON = []


def python():
    if not PYTHON:
        projet = os.path.dirname(os.path.dirname(RACINE)) if os.path.exists(os.path.join(RACINE, COPIE)) else None
        venvs = [os.path.join(d, v, "bin", "python3") for d in dict.fromkeys(x for x in (os.getcwd(), projet, RACINE) if x) for v in (".venv", "venv")]
        for x in [sys.executable, os.environ.get("DOUBLURE_PYTHON"), *venvs]:
            try:
                if x and os.access(x, os.X_OK) and not subprocess.run([x, "-c", "import playwright"], capture_output=True, stdin=subprocess.DEVNULL, timeout=20).returncode:
                    PYTHON.append(x)
                    break
            except (OSError, subprocess.TimeoutExpired):
                continue
        # Aucun n'a Playwright : celui du serveur, et l'outil dira ce qui manque.
        PYTHON.append(sys.executable)
    return PYTHON[0]


EN_COURS = {}
# Une fois la réponse prête, le plus long qu'on attend encore les nouvelles des autres agents, en secondes.
NOUVELLES = 3


def arreter(p):
    """Le programme et les navigateurs qu'il a ouverts."""
    try:
        os.killpg(p.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass


def entendre(autres):
    """Les nouvelles, si elles arrivent à temps : elles accompagnent la réponse, et ne la retiennent pas plus que NOUVELLES secondes."""
    if not autres:
        return ""
    try:
        return autres.communicate(timeout=NOUVELLES)[0].strip()
    except subprocess.TimeoutExpired:
        arreter(autres)
        autres.communicate()
        return ""


def lancer(nom, a, demande, avance):
    fiche = a["fiche"]
    if not os.path.isabs(fiche) or not (os.path.isfile(fiche) or nom == "configurer"):
        raise Erreur(f"la fiche doit être un chemin absolu qui existe : {fiche}")
    if nom in ("cote_mac", "symboles") and sys.platform != "darwin":
        raise Erreur(f"{nom} demande un Mac : confier cette étape à une session qui en a un. les autres outils marchent ici")
    if nom == "prevoir" and not (a.get("remarques") or a.get("depuis")):
        raise Erreur("il manque remarques, ou depuis")
    if a.get("epreuve") and a.get("relever"):
        raise Erreur("epreuve et relever ne vont pas ensemble")
    if a.get("vers") and not os.path.isabs(a["vers"]):
        raise Erreur(f"le dossier doit être un chemin absolu : {a['vers']}")
    if nom == "fenetre" and a.get("dossier") and not os.path.isabs(a["dossier"]):
        raise Erreur(f"le dossier doit être un chemin absolu : {a['dossier']}")
    # « -- » en tête d'un geste passerait pour une option.
    if x := [g for g in [*a.get("gestes", []), *a.get("lieux", []), *a.get("noms", []), *a.get("quoi", [])] if g.startswith("--")]:
        raise Erreur(f"ne peut pas commencer par « -- » : {x[0]}")
    options = [f"--{o}" for o in ("epreuve", "relever", "vite", "croiser", "vrai", "verifier") if a.get(o)]
    options += [f"--{o}={a[o]}" for o in ("attendu", "avant", "depuis", "version") if a.get(o)] + ([f"--dans={','.join(a['dans'])}"] if a.get("dans") else [])
    options += ([f"--fixer={','.join(f'{p}={v}' for p, v in a['fixer'].items())}"] if a.get("fixer") else []) + ([f"--vers={a['vers']}"] if a.get("vers") else [])
    options += [f"--exporter={a['dossier']}"] if nom == "fenetre" and a.get("dossier") else []
    options += [f"--{a['geste']}"] if a.get("geste") else []
    options += [f"--a-part={a['aPart']}"] if a.get("aPart") else []
    options += ["--a-ecrire"] if a.get("aEcrire") else []
    options += ["--sans-mac"] if a.get("sansMac") else []
    options += ["--principale"] if a.get("principale") else []
    # Les nouvelles des autres agents se cherchent pendant que l'outil travaille, et suivent sa réponse.
    autres = subprocess.Popen([python(), os.path.join(ICI, "ensemble.py"), fiche, "--nouvelles"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              text=True, encoding="utf-8", start_new_session=True) if nom not in ("ensemble", "photographier") and os.path.isfile(fiche) else None
    p = subprocess.Popen([python(), os.path.join(ICI, nom + ".py"), fiche, *a.get("lieux", []), *a.get("noms", []), *a.get("gestes", []), *a.get("quoi", []), *(json.dumps(x, ensure_ascii=False) for x in a.get("remarques", [])), *options], stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", start_new_session=True)
    EN_COURS[demande] = p
    try:
        for tour in range(1, 10 ** 6):
            try:
                sortie, erreurs = p.communicate(timeout=10)
                break
            except subprocess.TimeoutExpired:
                avance(tour)
    finally:
        EN_COURS.pop(demande, None)
        dites = entendre(autres)
    # Ce que dit l'installation de WebKit n'intéresse que si elle échoue.
    l = [f"code de retour {p.returncode} : " + (("tout passe" if nom in ("faux_mac", "interface", "cote_mac") else "fait") if not p.returncode else "à regarder"), sortie.strip()]
    if p.returncode and erreurs.strip():
        l.append("\n".join(re.sub(r"\x1b\[\d+m", "", erreurs).strip().splitlines()[-40:]))
    l.append(dites)
    return "\n\n".join(x for x in l if x)


# Combien d'images une réponse montre ; les suivantes restent dites par leur chemin.
IMAGES = 4


def images(texte):
    """Les images qu'une sortie nomme (« image <chemin> »), à montrer avec elle."""
    l, noms = [], list(dict.fromkeys(re.findall(r"^\s*image (/.+\.png)$", texte, re.M)))
    # D'une visite, la première planche de chaque réglage avant les suites.
    noms.sort(key=lambda f: bool(re.search(r"/planche-\d+-(?!1\.)\d+\.png$", f)))
    for f in noms[:IMAGES]:
        with open(f, "rb") as d:
            l.append({"type": "image", "mimeType": "image/png", "data": base64.b64encode(d.read()).decode()})
    return l


VERROU = threading.Lock()


def dire(m):
    with VERROU:
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", **m}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def appeler(id_, params):
    nom, a = params.get("name"), params.get("arguments") or {}
    jeton = (params.get("_meta") or {}).get("progressToken")
    avance = lambda n: jeton is not None and dire({"method": "notifications/progress", "params": {"progressToken": jeton, "progress": n, "message": f"{nom} : {n * 10} s"}})
    try:
        o = next((o for o in OUTILS if o["name"] == nom), None)
        if not o:
            raise Erreur(f"outil inconnu : {nom}")
        if x := [c for c in o["inputSchema"]["required"] if not a.get(c)]:
            raise Erreur("il manque " + ", ".join(x))
        texte, rate = (guide(a.get("sujet")) if nom == "guide" else installer(a["projet"]) if nom == "installer" else lancer(nom, a, id_, avance)), False
    except Erreur as x:
        texte, rate = f"✗ {x}", True
    except Exception as x:
        texte, rate = f"✗ {type(x).__name__} : {x}", True
    dire({"id": id_, "result": {"content": [{"type": "text", "text": texte}, *(images(texte) if nom in ("comparer", "piloter", "visiter", "incoherences", "photographier") and not rate else [])], "isError": rate}})


def main():
    threading.Thread(target=chercher_version, daemon=True).start()
    for ligne in sys.stdin:
        try:
            m = json.loads(ligne)
        except ValueError:
            dire({"id": None, "error": {"code": -32700, "message": "JSON illisible"}})
            continue
        geste, id_, params = m.get("method"), m.get("id"), m.get("params") or {}
        if geste == "notifications/cancelled":
            if p := EN_COURS.get(params.get("requestId")):
                arreter(p)
        elif id_ is None:
            continue
        elif geste == "initialize":
            dire({"id": id_, "result": {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                                        "serverInfo": {"name": "duppel", "version": "1"},
                                        "instructions": CONSIGNES}})
        elif geste == "tools/list":
            dire({"id": id_, "result": {"tools": OUTILS}})
        elif geste == "tools/call":
            # À part, pour qu'un essai de plusieurs minutes n'empêche ni un ping ni une annulation.
            threading.Thread(target=appeler, args=(id_, params), daemon=True).start()
        elif geste == "ping":
            dire({"id": id_, "result": {}})
        else:
            dire({"id": id_, "error": {"code": -32601, "message": f"geste inconnu : {geste}"}})
    for p in list(EN_COURS.values()):
        arreter(p)


if __name__ == "__main__":
    main()
