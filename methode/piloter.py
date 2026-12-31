#!/usr/bin/env python3
"""Prendre la main sur l'interface, comme une personne : un pointeur, un clavier, et ses deux états, en fenêtre ou en pleine taille
(la page de fenetre.py). Elle reste ouverte d'un appel à l'autre ; chaque appel joue ses gestes, dit ce qu'ils ont fait et rend une
image. Un fichier de l'interface qui a changé recharge l'app tout seul, et c'est dit.

    python3 methode/piloter.py <app.json> [geste…] [--image=<fichier.png>] [--vrai]
    python3 methode/piloter.py exemple/contrat/app.json "clic Nouvelle tâche" "clic Titre" "taper Arroser les plantes" "touche Entrée"

  clic <nom>, ou clic <x> <y>     aussi : double, droit, survol. « <nom> #2 » : le deuxième de ce nom
  glisser <x> <y> <x2> <y2>       presser, bouger, lâcher ; ou glisser <nom> > <nom>
  taper <texte>                   dans ce qui a le focus
  touche <touche>                 Entrée, Échap, Tab, Cmd+Z, Maj+Tab…
  defiler <pixels> [<x> <y>]      la molette, au milieu de la fenêtre ou en ce point
  plein                           en pleine taille ; fenetre en revient
  volet                           en pleine taille, descendre le volet des trois ronds, ou le ranger
  taille <largeur> <hauteur>      en fenêtre, à cette taille, jamais sous la plus petite permise
  ecran <largeur> <hauteur>       la place que prend la pleine taille
  lieu <nom>                      repartir à neuf dans un lieu du relevé
  lire <objet>                    ce que le faux Mac a dans un objet du contrat
  issue <action> > <issue>        la réaction que prendra une action simulée, jusqu'à nouvel ordre : issue envoi.lancer > pas de réseau
  remplir <jeu>                   remplir les champs qui se voient avec un jeu de fausses données, et prendre les issues qui vont avec
  finir                           mener tout de suite à leur fin les simulations en cours
  faire <action> <args JSON>      demander une action au faux Mac sans passer par l'écran : faire tache.ouvrir {"id": "t1"}
  fermer                          fermer l'interface, reliée ou non à la vraie app

`--vrai`, sur le Mac où l'app est compilée : la vraie app répond, cachée, à la place du faux Mac. Une action qui agit au-dehors ne le
fait qu'avec : issue <action> > pour de vrai.

Sans geste : regarder. Les places se donnent en pixels de l'image. Code de retour : 1 si un geste n'a pas pu se jouer, ou si
l'interface a fait une faute (une erreur, une demande hors du contrat)."""
import getpass, hashlib, json, os, re, socket, subprocess, sys, tempfile, threading, time

import fenetre, interface, matieres, navigateur, relier
from fiche import Fiche, ecarts_message, options

ECRAN = (1512, 945)
# Sans geste pendant ce temps, en minutes, l'interface se ferme seule ; le prochain appel la rouvre et le dit.
VEILLE = 30
# Tous les combien, en secondes, l'interface regarde si les agents qui s'en servent sont encore là ; sans eux, elle se ferme.
PRESENCE = 5
# Les programmes reconnus comme des agents, parmi ceux qui ont lancé la commande. Lancée par un autre, VEILLE seule la ferme.
AGENTS = ("claude", "codex")
# Le plus long, en secondes, qu'un appel attend le navigateur qui s'ouvre ; Playwright en laisse déjà 180 à son lancement.
OUVERTURE = 240
# Le temps laissé à un geste pour agir, en secondes.
PATIENCE = 1
# Combien de commandes la réponse nomme.
NOMMEES = 60
TOUCHES = {"cmd": "Meta", "commande": "Meta", "maj": "Shift", "ctrl": "Control", "option": "Alt", "alt": "Alt", "entrée": "Enter", "entree": "Enter", "échap": "Escape",
           "echap": "Escape", "espace": "Space", "retour": "Backspace", "suppr": "Delete", "haut": "ArrowUp", "bas": "ArrowDown", "gauche": "ArrowLeft", "droite": "ArrowRight"}
DOSSIER = os.path.join(tempfile.gettempdir(), f"duppel-main-{getpass.getuser()}")


class Rate(Exception):
    pass


def dite(e):
    return f"{'pleine taille' if e['pleineTaille'] else 'en fenêtre'}, {e['taille'][0]} × {e['taille'][1]}{', volet descendu' if e['volet'] else ''}"


def nombres(reste, n):
    m = re.findall(r"-?\d+(?:\.\d+)?", reste)
    if len(m) != n or re.sub(r"[-\d.,\s]", "", reste):
        raise Rate(f"{n} nombres attendus, reçu « {reste} »")
    return [float(x) for x in m]


class Main:
    def __init__(self, chemin, vrai=False):
        from playwright.sync_api import sync_playwright
        self.chemin, self.erreurs, self.n = chemin, [], 0
        self.nav = navigateur.ouvrir(sync_playwright().start())
        try:
            f = Fiche(chemin)
        except SystemExit as x:
            raise Rate(str(x))
        self.page = self.nav.new_page(viewport=dict(zip(("width", "height"), ECRAN)), reduced_motion="reduce", bypass_csp=True, **interface.contexte(f.moyens(f.depart())))
        self.page.on("pageerror", lambda e: self.erreurs.append(str(e)[:200]))
        self.page.on("console", lambda m: m.type == "error" and not m.text.startswith("Failed to load resource") and self.erreurs.append(m.text[:200]))
        self.page.on("response", lambda r: r.status >= 400 and self.erreurs.append(f"{r.url.split('/', 3)[-1]} : {r.status}"))
        self.page.on("dialog", lambda d: (self.erreurs.append("une boîte du navigateur s'ouvre : " + d.message), d.dismiss()))
        self.page.add_init_script(interface.DANS_LA_PAGE + interface.SORTIES)
        self.serveur, self.vrai, self.liaison = None, vrai, None
        self.ouvrir()

    def dates(self):
        f = self.fiche
        l = [os.path.join(d, x) for d, _, x_ in os.walk(f.interface) for x in x_]
        return {x: os.stat(x).st_mtime_ns for x in [*l, f.releve, *([f.regles] if f.regles else []), *f.faux_mac, self.chemin, *f.fichiers_simules(), *([f.lien_traduction] if f.lien_traduction else [])] if os.path.exists(x)}

    def ouvrir(self, lieu=None):
        # Fiche sort du programme quand elle est fausse : ici, on le dit et l'interface reste ouverte.
        try:
            self.fiche = Fiche(self.chemin)
            if self.vrai and not self.liaison:
                self.liaison = relier.Liaison(self.fiche)
            s = fenetre.serveur(self.fiche, liaison=self.liaison)
        except SystemExit as x:
            raise Rate(str(x))
        if self.serveur:
            self.serveur.shutdown()
            self.serveur.server_close()
        self.serveur, self.vus = s, self.dates()
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.page.goto(f"http://127.0.0.1:{s.server_address[1]}/essai/fenetre.html" + (f"?lieu={interface.quote(lieu)}" if lieu else ""))
        self.pret()

    def pret(self):
        self.page.wait_for_function("document.documentElement.dataset.pret", timeout=15000)
        # Une session remplit elle-même, par « remplir » : un champ rempli dans son dos fausserait ce qu'elle tape ensuite.
        self.page.evaluate("(p) => { FENETRE.seul(false); return ESSAI.ouverte(p); }", 3000)

    def a_jour(self):
        if self.dates() == self.vus:
            return None
        e, issues = self.etat(), self.page.evaluate("FENETRE.issues()")
        self.ouvrir(e["lieu"])
        for a, i in issues.items():
            if i in self.fiche.simulations["actions"].get(a, {}).get("issues", {}):
                self.page.evaluate("([a, i]) => FENETRE.issue(a, i)", [a, i])
        if not e["pleineTaille"]:
            self.page.evaluate("([l, h]) => FENETRE.taille(l, h)", e["taille"])
        return f"· l'interface a changé sur le disque : rechargée dans « {e['lieu']} », les gestes d'avant sont à refaire"

    def etat(self):
        return self.page.evaluate("FENETRE.etat()")

    def cible(self, reste):
        """Un point, ou une commande par son nom : dans l'app d'abord, puis autour. Amenée par un défilement s'il le faut."""
        if re.fullmatch(r"\s*-?\d+(\.\d+)?[\s,]+-?\d+(\.\d+)?\s*", reste):
            x, y = nombres(reste, 2)
            return x, y, f"({x:.0f}, {y:.0f})"
        m = re.fullmatch(r"(.*?)(?:\s+#(\d+))?", reste.strip())
        voulu, rang = m[1].strip("«» \"")[:60], int(m[2] or 0)
        if not voulu:
            raise Rate("sur quoi ? un nom, ou x y")
        l = self.page.evaluate("ESSAI.offerts()")
        l.sort(key=lambda b: "IFRAME|app|" not in b["genre"])
        bas = voulu.lower().replace("’", "'")
        nom = lambda b: b["nom"].lower().replace("’", "'")
        for test in (lambda b: b["nom"] == voulu, lambda b: nom(b) == bas, lambda b: nom(b).startswith(bas), lambda b: bas in nom(b)):
            if memes := [b for b in l if test(b)]:
                break
        else:
            raise Rate(f"rien ne se clique sous le nom « {voulu} »")
        if not rang and len({b["nom"] for b in memes}) > 1:
            raise Rate(f"« {voulu} » en désigne plusieurs : {', '.join('« ' + b['nom'] + ' »' for b in memes[:6])}")
        if rang > len(memes):
            raise Rate(f"il n'y a que {len(memes)} « {voulu} »")
        b = memes[max(rang, 1) - 1]
        if not b["atteint"]:
            raise Rate(f"« {b['nom']} » ne s'atteint pas : " + ("hors de la fenêtre" if b["hors"] else f"couvert par {b['par']}"))
        ou = self.page.evaluate("(k) => ESSAI.viser(k)", b["k"])
        return ou["x"], ou["y"], f"« {b['nom']} » ({ou['x']:.0f}, {ou['y']:.0f})" + (f", le premier de {len(memes)}" if len(memes) > 1 and not rang else "")

    def jouer(self, geste):
        mot, _, reste = geste.strip().partition(" ")
        mot, souris, ev = mot.lower().replace("é", "e"), self.page.mouse, self.page.evaluate
        if mot in ("clic", "double", "droit", "survol"):
            x, y, quoi = self.cible(reste)
            self.pointeur = (x, y)
            if mot == "survol":
                return quoi, lambda: souris.move(x, y)
            souris.move(x, y)
            return quoi, lambda: souris.click(x, y, button="right" if mot == "droit" else "left", click_count=2 if mot == "double" else 1)
        if mot == "glisser":
            if " > " in reste:
                de, vers = reste.split(" > ", 1)
                (x2, y2, _), (x, y, _) = self.cible(vers), self.cible(de)
            else:
                x, y, x2, y2 = nombres(reste, 4)
            self.pointeur = (x2, y2)

            def glisser():
                souris.move(x, y)
                souris.down()
                souris.move(x2, y2, steps=8)
                souris.up()
            return f"({x:.0f}, {y:.0f}) → ({x2:.0f}, {y2:.0f})", glisser
        if mot == "taper":
            return f"« {reste} »", lambda: self.page.keyboard.type(reste)
        if mot == "touche":
            t = "+".join(TOUCHES.get(p.lower(), p.lower() if len(p) == 1 else p) for p in reste.strip().split("+"))
            return t, lambda: self.page.keyboard.press(t)
        if mot == "defiler":
            v = nombres(reste, 1 if len(reste.split()) == 1 else 3)
            r = self.page.locator("#app").bounding_box()
            x, y = v[1:] if len(v) == 3 else (r["x"] + r["width"] / 2, r["y"] + r["height"] / 2)
            self.pointeur = (x, y)

            def molette():
                souris.move(x, y)
                souris.wheel(0, v[0])
            return f"{v[0]:.0f} en ({x:.0f}, {y:.0f})", molette
        if mot in ("plein", "fenetre"):
            return "", lambda: ev("(oui) => FENETRE.pleineTaille(oui)", mot == "plein")
        if mot == "volet":
            if not self.etat()["pleineTaille"]:
                raise Rate("le volet n'existe qu'en pleine taille : plein d'abord")
            return "", lambda: ev("() => FENETRE.volet(!FENETRE.etat().volet)")
        if mot == "taille":
            l, h = nombres(reste, 2)
            return f"{l:.0f} × {h:.0f}", lambda: ev("([l, h]) => FENETRE.taille(l, h)", [l, h])
        if mot == "ecran":
            l, h = nombres(reste, 2)
            return f"{l:.0f} × {h:.0f}", lambda: self.page.set_viewport_size({"width": int(l), "height": int(h)})
        if mot == "lieu":
            lieux = self.fiche.releve_lu()["lieux"]
            if reste.strip() not in lieux:
                raise Rate(f"pas un lieu du relevé. Lieux : {', '.join(lieux)}")

            def aller():
                ev("(l) => { delete document.documentElement.dataset.pret; FENETRE.aller(l); }", reste.strip())
                self.pret()
            return f"« {reste.strip()} »", aller
        if mot == "lire":
            # Un faux Mac rangé autrement (par page) se lit par son `lire` ; un objet à clé du relevé ne se lit pas ainsi.
            v = ev("""(o) => { const f = FAUX_MAC, r = o in f.monde ? { valeur: f.monde[o] } : !(o in (f.releve?.lectures || {})) && f.lire?.(o, {});
                             return r && "valeur" in r ? JSON.stringify(r.valeur) : null; }""", reste.strip())
            if v is None:
                raise Rate(f"« {reste.strip()} » n'est pas un objet qui se lit sans clé")
            return f"{reste.strip()} = {v}", None
        S = self.fiche.simulations
        if mot == "issue":
            a, _, i = (x.strip() for x in reste.partition(">"))
            if a not in S["actions"]:
                raise Rate(f"« {a} » n'est pas une action simulée. Simulées : {', '.join(S['actions']) or 'aucune'}")
            if i not in S["actions"][a]["issues"]:
                raise Rate(f"{a} n'a pas cette issue. Issues : {', '.join(S['actions'][a]['issues'])}")
            ev("([a, i]) => FENETRE.issue(a, i)", [a, i])
            return f"{a} : « {i} », {S['actions'][a]['issues'][i]}", None
        if mot == "remplir":
            if reste.strip() not in (noms := [r["nom"] for r in S["remplir"]]):
                raise Rate(f"pas un jeu de données. Jeux : {', '.join(noms) or 'aucun'}")
            n = ev("(j) => FENETRE.remplir(j)", reste.strip())
            return f"« {reste.strip()} » : {n} champ(s) rempli(s)" + ("" if n else ", aucun de ses champs ne se voit ; ses issues sont prises"), None
        if mot == "finir":
            n = ev("FAUX_MAC.attente.length")
            return f"{n} étape(s) en attente", lambda: ev("FAUX_MAC.finir()")
        if mot == "faire":
            a, _, args = reste.strip().partition(" ")
            try:
                args = json.loads(args or "{}")
            except ValueError:
                raise Rate(f"les arguments ne sont pas du JSON : {args}")
            if x := ecarts_message(self.fiche.contrat, {"geste": "faire", "action": a, "args": args}):
                raise Rate(" ; ".join(x))

            def demander():
                r = ev("async ([a, x]) => { const r = await FAUX_MAC.demander(a, x); return r.erreur ? r.erreur.code : null; }", [a, args])
                return f" : refus {r}" if r else " : fait"
            return a, demander
        raise Rate(f"geste inconnu : {mot}. Gestes : clic, double, droit, survol, glisser, taper, touche, defiler, plein, fenetre, volet, taille, ecran, lieu, lire, issue, remplir, finir, faire, fermer")

    def simulee(self, x):
        s = self.fiche.simulations["actions"][x["action"]]
        autres = [i for i in s["issues"] if i != x["issue"]]
        return f"SIMULÉ, rien n'est parti : {s['imite']}, issue « {x['issue']} »" + (f" (aussi : {', '.join(autres)})" if autres else "")

    def simulations(self, tout):
        """Tout ce qui se déclenche ici, à qui regarde sans rien faire ; sinon, seulement les choix qui ne sont pas ceux par défaut."""
        S, pris = self.fiche.simulations, self.page.evaluate("FENETRE.issues()")
        if not tout:
            x = [f"{a} : « {i} »" for a, i in pris.items() if i != next(iter(S["actions"][a]["issues"]))]
            return ["Issues choisies, jusqu'à nouvel ordre : " + " ; ".join(x)] if x else []
        l = [f"Simulée : {a}, {s['imite']}" + "".join(f"\n  {'→' if i == pris.get(a, next(iter(s['issues']))) else ' '} {i} : {d}" for i, d in s["issues"].items()) for a, s in S["actions"].items()]
        return l + [f"À remplir : {r['nom']}" + (f", {r['dit']}" if r.get("dit") else "") + f" {json.dumps(r['champs'], ensure_ascii=False)}" for r in S["remplir"]]

    def suite(self, gestes, image):
        l, mal = [], 0
        try:
            if dit := self.a_jour():
                l.append(dit)
        except Rate as x:
            return [f"✗ l'interface a changé et ne se recharge pas : {x}"], 1
        for g in gestes:
            try:
                simules, sans, faites = self.page.evaluate("[FAUX_MAC.simules.length, FAUX_MAC.sansRegle.length, FAUX_MAC.faites.length]")
                self.pointeur = None
                quoi, faire = self.jouer(g)
                avant = self.page.evaluate("() => { const e = FENETRE.etat(); return [ESSAI.empreinte(), FAUX_MAC.recus.length, JSON.stringify(e)]; }")
                neuf = g.strip().lower().startswith("lieu")
                if faire:
                    dit = faire()
                    quoi += dit if isinstance(dit, str) else ""
                    if not neuf:
                        self.page.evaluate("""async ([a, n, e, p]) => { for (const fin = performance.now() + p; performance.now() < fin && ESSAI.empreinte() === a && FAUX_MAC.recus.length === n && JSON.stringify(FENETRE.etat()) === e;)
                          await new Promise((r) => setTimeout(r, 25)); await ESSAI.calme(); if (FAUX_MAC.vrai) { await FAUX_MAC.vrai.file; await FAUX_MAC.suite; await ESSAI.calme(); } }""", [*avant, PATIENCE * 1000])
                        if self.pointeur:
                            # Le survol se recalcule tout de suite, pas quand WebKit y pense (interface.Fenetre.cliquer).
                            self.page.mouse.move(*self.pointeur)
                            self.page.evaluate("ESSAI.calme()")
                apres = self.page.evaluate("() => [ESSAI.empreinte(), FAUX_MAC.recus, JSON.stringify(FENETRE.etat())]")
                partis = [] if neuf else apres[1][avant[1]:]
                dits = [f"demande {m['action']} {json.dumps(m.get('args') or {}, ensure_ascii=False)}" if m.get("geste") == "faire" else f"{m.get('geste')} {m.get('objet')}" for m in partis if isinstance(m, dict) and m.get("geste") != "oublier"]
                fautes = [x for m in partis for x in ecarts_message(self.fiche.contrat, m)]
                if faire and not neuf:
                    e = json.loads(apres[2])
                    if apres[2] != avant[2]:
                        dits.append(dite(e))
                    if apres[0] != avant[0]:
                        dits.append("l'écran change")
                    dits = dits or ["rien ne change"]
                if not neuf:
                    dits += [self.simulee(x) for x in self.page.evaluate("(n) => FAUX_MAC.simules.slice(n)", simules)]
                    dits += [f"sans effet ici, il faut la vraie app : {self.fiche.au_dehors().get(a, a + ', sans règle dans le faux Mac')}"
                             for a in self.page.evaluate("(n) => FAUX_MAC.sansRegle.slice(n)", sans)]
                    dits += [f"FAIT POUR DE VRAI par l'app : {self.fiche.au_dehors()[a]}" for a in self.page.evaluate("(n) => FAUX_MAC.faites.slice(n)", faites)]
                mal += len(fautes)
                l.append(f"✓ {g.strip().split(' ')[0]} {quoi}" + (" → " + " ; ".join(dits) if dits else ""))
                l += [f"  ✗ {x}" for x in fautes]
            except Rate as x:
                # Les gestes suivants supposaient celui-ci.
                reste = len(gestes) - gestes.index(g) - 1
                l.append(f"✗ {g} : {x}" + (f". Les {reste} gestes suivants n'ont pas été joués" if reste else ""))
                mal += 1
                break
        for x in self.page.evaluate("FAUX_MAC.horsReleve.splice(0)"):
            self.erreurs.append(f"{x['objet']} {json.dumps(x['params'], ensure_ascii=False)} : hors du relevé, ajouter une lecture aux essais")
        for x in self.page.evaluate("SORTIES.splice(0)"):
            self.erreurs.append(f"l'interface sort d'elle-même : {x}")
        l += [f"✗ {x}" for x in dict.fromkeys(self.erreurs)]
        mal += len(self.erreurs)
        self.erreurs.clear()
        # Un fondu ou une transition se mène à sa fin : une image prise au milieu dépendrait de la charge du poste.
        matieres.photo(self.page, macos=(sans := []), path=image, animations="disabled")
        l += [f"· {x}" for x in sans]
        e = self.etat()
        l.append(f"Lieu de départ « {e['lieu']} », {dite(e)}")
        if (pl := self.page.evaluate("window.PLACES || null")) and not pl["verifiees"]:
            l.append(f"· place des pages non vérifiée, prise au plus proche relevé ({', '.join(pl['lieux'])}) : {pl['pourquoi']}")
        ici = [b for b in self.page.evaluate("ESSAI.offerts()") if b["la"] and "IFRAME|app|" in b["genre"]]
        l.append("Se clique : " + (" · ".join(f"{b['nom']} ({b['ou'][0]}, {b['ou'][1]})" for b in ici[:NOMMEES]) or "rien") + (f" · et {len(ici) - NOMMEES} autres" if len(ici) > NOMMEES else ""))
        if self.vrai:
            c = self.page.evaluate("FAUX_MAC.vrai ? null : FAUX_MAC.coupure")
            l.append(f"La vraie app ne répond pas ({c}) : tout est simulé ici. « lieu {e['lieu']} » réessaie" if c else "Reliée à la vraie app, cachée : c'est elle qui répond" + (f" ; elle ne connaît pas {', '.join(x)}, simulé" if (x := self.page.evaluate("FAUX_MAC.absents")) else "")
                     + (" ; partie de son état de départ, ni le relevé ni la fiche (chemins) ne disent comment mener la vraie app à ce lieu" if self.page.evaluate("!!FAUX_MAC.sansChemin") else ""))
            if x := self.fiche.sans_garde():
                l.append("⚠ " + x)
        if n := self.page.evaluate("FAUX_MAC.attente.length"):
            l.append(f"Simulation en cours : {n} étape(s) à venir ; « finir » y mène tout de suite")
        l += self.simulations(tout=not gestes)
        l.append(f"image {image}")
        return l, 1 if mal else 0


def adresse(chemin, vrai):
    os.makedirs(DOSSIER, mode=0o700, exist_ok=True)
    return os.path.join(DOSSIER, hashlib.sha256((chemin + (" vrai" if vrai else "")).encode()).hexdigest()[:12])


def agent():
    """L'agent qui a lancé cette commande : son numéro de programme, ou None."""
    try:
        r = subprocess.run(["ps", "-axo", "pid=,ppid=,comm="], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    l = {int(a): (int(b), os.path.basename(c.strip()).lower()) for a, b, c in (x.split(None, 2) for x in r.splitlines() if len(x.split(None, 2)) == 3)}
    p = os.getppid()
    while p in l and p > 1:
        if l[p][1] in AGENTS:
            return p
        p = l[p][0]
    return None


def present(p):
    try:
        os.kill(p, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def veiller(chemin, vrai):
    """L'interface ouverte : un appel à la fois, jusqu'à « fermer », VEILLE, ou le départ des agents qui s'en servaient."""
    a = adresse(chemin, vrai)
    try:
        b = Main(chemin, vrai)
    except Rate as x:
        sys.exit(str(x))
    if os.path.exists(a + ".sock"):
        os.remove(a + ".sock")
    s = socket.socket(socket.AF_UNIX)
    s.bind(a + ".sock")
    s.listen(4)
    s.settimeout(PRESENCE)
    agents, geste = set(), time.time()
    try:
        while True:
            try:
                c, _ = s.accept()
            except socket.timeout:
                partis = agents and not any(map(present, agents))
                if not partis and time.time() - geste < VEILLE * 60:
                    continue
                with open(a + ".veille", "w") as d:
                    d.write(f"{time.strftime('%H:%M')}, " + ("l'agent qui s'en servait étant parti (PRESENCE" if partis else f"après {VEILLE} minutes sans geste (VEILLE") + ", piloter.py)")
                break
            with c, c.makefile("rw", encoding="utf-8") as f:
                m = json.loads(f.readline() or "{}")
                agents |= {m["agent"]} if m.get("agent") else set()
                fin = "fermer" in [g.strip().lower() for g in m.get("gestes", [])]
                if fin:
                    r = ["L'interface est fermée."], 0
                else:
                    try:
                        r = b.suite(m.get("gestes", []), m["image"])
                    except Exception as x:
                        # Un délai dépassé sur un poste chargé laisse le navigateur debout : la page repart au même lieu, sans le fermer.
                        try:
                            if not b.nav.is_connected():
                                raise Rate("le navigateur est parti")
                            try:
                                lieu = b.etat()["lieu"]
                            except Exception:
                                lieu = None
                            b.ouvrir(lieu)
                            r =[f"✗ le pilotage a buté : {type(x).__name__} : {x}", "· l'interface est repartie à neuf, dans le même navigateur : les gestes d'avant sont à refaire"], 1
                        except Exception as y:
                            r, fin = ([f"✗ le pilotage s'est arrêté : {type(x).__name__} : {x}", f"✗ et l'interface ne repart pas : {type(y).__name__} : {y}"], 1), True
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            geste = time.time()
            if fin:
                break
    finally:
        s.close()
        if os.path.exists(a + ".sock"):
            os.remove(a + ".sock")
        if b.liaison:
            b.liaison.fermer()
        b.nav.close()
        os._exit(0)


def fermer(chemin):
    """Les deux interfaces de cette fiche, la simulée et celle reliée à la vraie app : l'oubli d'un « --vrai » n'en laisse aucune."""
    ouvertes = [(s, v) for v in (False, True) if (s := joindre(adresse(chemin, v)))]
    if not ouvertes:
        sys.exit("L'interface n'était pas ouverte.")
    for s, v in ouvertes:
        with s, s.makefile("rw", encoding="utf-8") as c:
            c.write(json.dumps({"gestes": ["fermer"], "image": None}) + "\n")
            c.flush()
            c.readline()
        print("L'interface reliée à la vraie app est fermée." if v else "L'interface est fermée.")


def joindre(a):
    s = socket.socket(socket.AF_UNIX)
    try:
        s.connect(a + ".sock")
        return s
    except OSError:
        s.close()
        return None


def main():
    f, gestes, opt = options(__doc__)
    chemin = os.path.abspath(next(x for x in sys.argv[1:] if not x.startswith("--")))
    if "--veille" in opt:
        return veiller(chemin, "--vrai" in opt)
    if [g.strip().lower() for g in gestes] == ["fermer"]:
        return fermer(chemin)
    f.releve_lu()
    a = adresse(chemin, "--vrai" in opt)
    s = joindre(a)
    if not s:
        import fcntl
        # Deux appels pendant que le navigateur s'ouvre : un seul le lance, l'autre attend la même interface.
        with open(a + ".verrou", "w") as v:
            fcntl.flock(v, fcntl.LOCK_EX)
            if not (s := joindre(a)):
                navigateur.assurer()
                if os.path.exists(a + ".veille"):
                    with open(a + ".veille") as d:
                        print(f"· l'interface s'était fermée seule à {d.read()} : elle repart à neuf")
                    os.remove(a + ".veille")
                with open(a + ".journal", "w") as j:
                    p = subprocess.Popen([sys.executable, os.path.abspath(__file__), chemin, "--veille", *(["--vrai"] if "--vrai" in opt else [])], stdin=subprocess.DEVNULL, stdout=j, stderr=j, start_new_session=True)
                # Sur un poste chargé, le navigateur met parfois plus d'une demi-minute à s'ouvrir : on attend tant qu'il s'ouvre.
                fin = time.time() + OUVERTURE
                while not (s := joindre(a)) and p.poll() is None and time.time() < fin:
                    time.sleep(.05)
                if not s:
                    # Jamais laissé à s'ouvrir seul : l'appel suivant en lancerait un second.
                    p.poll() is None and p.terminate()
                    with open(a + ".journal") as j:
                        sys.exit(f"✗ l'interface ne s'ouvre pas" + ("" if time.time() < fin else f" en {OUVERTURE} s (OUVERTURE, piloter.py)") + f"\n{j.read()[-1500:]}")
    image = next((os.path.abspath(o.split("=", 1)[1]) for o in opt if o.startswith("--image=")), a + ".png")
    with s, s.makefile("rw", encoding="utf-8") as c:
        c.write(json.dumps({"gestes": gestes, "image": image, "agent": agent()}) + "\n")
        c.flush()
        lignes, code = json.loads(c.readline() or '[["✗ le pilotage s\'est arrêté sans répondre"], 1]')
    print("\n".join(lignes))
    sys.exit(code)


if __name__ == "__main__":
    main()
