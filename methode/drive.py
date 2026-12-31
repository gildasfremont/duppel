#!/usr/bin/env python3
"""Take the controls of the interface, like a person: a pointer, a keyboard, and its two states, in a window or full screen (the
page of window.py). It stays open from one call to the next; each call plays its gestures, says what they did and returns an
image. A file of the interface that changed reloads the app by itself, and says so.

    python3 methode/drive.py <app.json> [gesture…] [--image=<file.png>] [--real]
    python3 methode/drive.py example/contract/app.json "click New Task" "click Title" "type Water the plants" "key Enter"

  click <name>, or click <x> <y>  also: double, right, hover. "<name> #2": the second one of that name
  drag <x> <y> <x2> <y2>          press, move, release; or drag <name> > <name>
  type <text>                     into whatever has the focus
  key <key>                       Enter, Escape, Tab, Cmd+Z, Shift+Tab…
  scroll <pixels> [<x> <y>]       the scroll wheel, in the middle of the window or at that point
  full                            full screen; window comes back from it
  titlebar                        in full screen, bring down the title bar with the three dots, or put it away
  size <width> <height>           in a window, at that size, never below the minimum size allowed
  screen <width> <height>         the space full screen takes
  scene <name>                    start afresh in a scene of the recording
  read <object>                   what the fake Mac has in an object of the contract
  outcome <action> > <outcome>    how a simulated action will react, until told otherwise: outcome account.signIn > no network
  fill <set>                      fill the visible fields with a set of made-up data, and take the outcomes that go with it
  finish                          take the running simulations to their end right away
  run <action> <args JSON>        ask the fake Mac for an action without going through the screen: run task.open {"id": "t1"}
  close                           close the interface, connected to the real app or not

The gestures had French names until 31 December 2026 (clic, taper, touche Entrée…): they still work.

`--real`, on the Mac where the app is built: the real app answers, hidden, instead of the fake Mac. An action that acts outside
the app only does so with: outcome <action> > for real.

Without gestures: look. Places are given in image pixels. Exit code: 1 if a gesture couldn't be played, or if the interface made
a fault (an error, a request outside the contract)."""
import getpass, hashlib, json, os, re, socket, subprocess, sys, tempfile, threading, time

import window as fenetre, interface, materials as matieres, browser as navigateur, connect as relier
from manifest import FORMER, Fiche, ecarts_message, geste_renamed, options

ECRAN = (1512, 945)
# With no gesture for this long, in minutes, the interface closes by itself; the next call reopens it and says so.
VEILLE = 30
# How often, in seconds, the interface checks whether the agents using it are still there; without them, it closes.
PRESENCE = 5
# The programs recognised as agents, among those that started the command. Started by another one, only VEILLE closes it.
AGENTS = ("claude", "codex")
# The longest, in seconds, a call waits for the browser to open; Playwright already allows 180 for its launch.
OUVERTURE = 240
# The time a gesture is given to act, in seconds.
PATIENCE = 1
# How many controls the answer names.
NOMMEES = 60
TOUCHES = {"cmd": "Meta", "commande": "Meta", "maj": "Shift", "ctrl": "Control", "option": "Alt", "alt": "Alt", "entrée": "Enter", "entree": "Enter", "échap": "Escape",
           "echap": "Escape", "espace": "Space", "retour": "Backspace", "suppr": "Delete", "haut": "ArrowUp", "bas": "ArrowDown", "gauche": "ArrowLeft", "droite": "ArrowRight",
           "command": "Meta", "shift": "Shift", "control": "Control", "enter": "Enter", "escape": "Escape", "esc": "Escape", "space": "Space",
           "backspace": "Backspace", "delete": "Delete", "tab": "Tab", "up": "ArrowUp", "down": "ArrowDown", "left": "ArrowLeft", "right": "ArrowRight"}
DOSSIER = os.path.join(tempfile.gettempdir(), f"duppel-main-{getpass.getuser()}")


class Rate(Exception):
    pass


def dite(e):
    return f"{'full screen' if e['pleineTaille'] else 'in a window'}, {e['taille'][0]} × {e['taille'][1]}{', title bar down' if e['volet'] else ''}"


def nombres(reste, n):
    m = re.findall(r"-?\d+(?:\.\d+)?", reste)
    if len(m) != n or re.sub(r"[-\d.,\s]", "", reste):
        raise Rate(f"{n} numbers expected, got \"{reste}\"")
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
        self.page.on("response", lambda r: r.status >= 400 and self.erreurs.append(f"{r.url.split('/', 3)[-1]}: {r.status}"))
        self.page.on("dialog", lambda d: (self.erreurs.append("a browser dialog opens: " + d.message), d.dismiss()))
        self.page.add_init_script(interface.DANS_LA_PAGE + interface.SORTIES)
        self.serveur, self.vrai, self.liaison = None, vrai, None
        self.ouvrir()

    def dates(self):
        f = self.fiche
        l = [os.path.join(d, x) for d, _, x_ in os.walk(f.interface) for x in x_]
        return {x: os.stat(x).st_mtime_ns for x in [*l, f.releve, *([f.regles] if f.regles else []), *f.faux_mac, self.chemin, *f.fichiers_simules(), *([f.lien_traduction] if f.lien_traduction else [])] if os.path.exists(x)}

    def ouvrir(self, lieu=None):
        # Fiche exits the program when the manifest is wrong: here, we say so and the interface stays open.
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
        self.page.goto(f"http://127.0.0.1:{s.server_address[1]}/essai/window.html" + (f"?lieu={interface.quote(lieu)}" if lieu else ""))
        self.pret()

    def pret(self):
        self.page.wait_for_function("document.documentElement.dataset.pret", timeout=15000)
        # A session fills in by itself, with "fill": a field filled behind its back would spoil what it types next.
        self.page.evaluate("(p) => { FENETRE.seul(false); return ESSAI.ouverte(p); }", 3000)

    def a_jour(self):
        if self.dates() == self.vus:
            return None
        e, issues = self.etat(), self.page.evaluate("FENETRE.issues()")
        self.ouvrir(e["lieu"])
        for a, i in issues.items():
            if i in self.fiche.simulations["actions"].get(a, {}).get("outcomes", {}):
                self.page.evaluate("([a, i]) => FENETRE.issue(a, i)", [a, i])
        if not e["pleineTaille"]:
            self.page.evaluate("([l, h]) => FENETRE.taille(l, h)", e["taille"])
        return f"· the interface changed on disk: reloaded in \"{e['lieu']}\", the earlier gestures need doing again"

    def etat(self):
        return self.page.evaluate("FENETRE.etat()")

    def cible(self, reste):
        """A point, or a control by its name: in the app first, then around it. Brought into view by scrolling if needed."""
        if re.fullmatch(r"\s*-?\d+(\.\d+)?[\s,]+-?\d+(\.\d+)?\s*", reste):
            x, y = nombres(reste, 2)
            return x, y, f"({x:.0f}, {y:.0f})"
        m = re.fullmatch(r"(.*?)(?:\s+#(\d+))?", reste.strip())
        voulu, rang = m[1].strip("«» \"")[:60], int(m[2] or 0)
        if not voulu:
            raise Rate("on what? a name, or x y")
        l = self.page.evaluate("ESSAI.offerts()")
        l.sort(key=lambda b: "IFRAME|app|" not in b["genre"])
        bas = voulu.lower().replace("’", "'")
        nom = lambda b: b["nom"].lower().replace("’", "'")
        for test in (lambda b: b["nom"] == voulu, lambda b: nom(b) == bas, lambda b: nom(b).startswith(bas), lambda b: bas in nom(b)):
            if memes := [b for b in l if test(b)]:
                break
        else:
            raise Rate(f"nothing clickable goes by the name \"{voulu}\"")
        if not rang and len({b["nom"] for b in memes}) > 1:
            raise Rate(f"\"{voulu}\" matches several: " + ", ".join('"' + b["nom"] + '"' for b in memes[:6]))
        if rang > len(memes):
            raise Rate(f"there are only {len(memes)} \"{voulu}\"")
        b = memes[max(rang, 1) - 1]
        if not b["atteint"]:
            raise Rate(f"\"{b['nom']}\" can't be reached: " + ("outside the window" if b["hors"] else f"covered by {b['par']}"))
        ou = self.page.evaluate("(k) => ESSAI.viser(k)", b["k"])
        return ou["x"], ou["y"], f"\"{b['nom']}\" ({ou['x']:.0f}, {ou['y']:.0f})" + (f", the first of {len(memes)}" if len(memes) > 1 and not rang else "")

    def jouer(self, geste):
        mot, _, reste = geste.strip().partition(" ")
        mot, souris, ev = geste_renamed(mot), self.page.mouse, self.page.evaluate
        if mot in ("click", "double", "right", "hover"):
            x, y, quoi = self.cible(reste)
            self.pointeur = (x, y)
            if mot == "hover":
                return quoi, lambda: souris.move(x, y)
            souris.move(x, y)
            return quoi, lambda: souris.click(x, y, button="right" if mot == "right" else "left", click_count=2 if mot == "double" else 1)
        if mot == "drag":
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
        if mot == "type":
            return f"\"{reste}\"", lambda: self.page.keyboard.type(reste)
        if mot == "key":
            t = "+".join(TOUCHES.get(p.lower(), p.lower() if len(p) == 1 else p) for p in reste.strip().split("+"))
            return t, lambda: self.page.keyboard.press(t)
        if mot == "scroll":
            v = nombres(reste, 1 if len(reste.split()) == 1 else 3)
            r = self.page.locator("#app").bounding_box()
            x, y = v[1:] if len(v) == 3 else (r["x"] + r["width"] / 2, r["y"] + r["height"] / 2)
            self.pointeur = (x, y)

            def molette():
                souris.move(x, y)
                souris.wheel(0, v[0])
            return f"{v[0]:.0f} at ({x:.0f}, {y:.0f})", molette
        if mot in ("full", "window"):
            return "", lambda: ev("(oui) => FENETRE.pleineTaille(oui)", mot == "full")
        if mot == "titlebar":
            if not self.etat()["pleineTaille"]:
                raise Rate("the title bar only exists in full screen: full first")
            return "", lambda: ev("() => FENETRE.volet(!FENETRE.etat().volet)")
        if mot == "size":
            l, h = nombres(reste, 2)
            return f"{l:.0f} × {h:.0f}", lambda: ev("([l, h]) => FENETRE.taille(l, h)", [l, h])
        if mot == "screen":
            l, h = nombres(reste, 2)
            return f"{l:.0f} × {h:.0f}", lambda: self.page.set_viewport_size({"width": int(l), "height": int(h)})
        if mot == "scene":
            lieux = self.fiche.releve_lu()["scenes"]
            if reste.strip() not in lieux:
                raise Rate(f"not a scene of the recording. Scenes: {', '.join(lieux)}")

            def aller():
                ev("(l) => { delete document.documentElement.dataset.pret; FENETRE.aller(l); }", reste.strip())
                self.pret()
            return f"\"{reste.strip()}\"", aller
        if mot == "read":
            # A fake Mac organised differently (by page) is read through its `lire`; a keyed object of the recording isn't read this way.
            v = ev("""(o) => { const f = FAUX_MAC, r = o in f.monde ? { valeur: f.monde[o] } : !(o in (f.recording?.reads || f.releve?.lectures || {})) && f.lire?.(o, {});
                             return r && "valeur" in r ? JSON.stringify(r.valeur) : null; }""", reste.strip())
            if v is None:
                raise Rate(f"\"{reste.strip()}\" isn't an object read without a key")
            return f"{reste.strip()} = {v}", None
        S = self.fiche.simulations
        if mot == "outcome":
            a, _, i = (x.strip() for x in reste.partition(">"))
            i = FORMER["simulations.outcomes"].get(i, i)
            if a not in S["actions"]:
                raise Rate(f"\"{a}\" isn't a simulated action. Simulated: {', '.join(S['actions']) or 'none'}")
            if i not in S["actions"][a]["outcomes"]:
                raise Rate(f"{a} doesn't have this outcome. Outcomes: {', '.join(S['actions'][a]['outcomes'])}")
            ev("([a, i]) => FENETRE.issue(a, i)", [a, i])
            return f"{a}: \"{i}\", {S['actions'][a]['outcomes'][i]}", None
        if mot == "fill":
            if reste.strip() not in (noms := [r["name"] for r in S["fill"]]):
                raise Rate(f"not a data set. Sets: {', '.join(noms) or 'none'}")
            n = ev("(j) => FENETRE.remplir(j)", reste.strip())
            return f"\"{reste.strip()}\": {n} field(s) filled" + ("" if n else ", none of its fields is visible; its outcomes are taken"), None
        if mot == "finish":
            n = ev("FAUX_MAC.attente.length")
            return f"{n} step(s) pending", lambda: ev("FAUX_MAC.finir()")
        if mot == "run":
            a, _, args = reste.strip().partition(" ")
            try:
                args = json.loads(args or "{}")
            except ValueError:
                raise Rate(f"the arguments aren't JSON: {args}")
            if x := ecarts_message(self.fiche.contrat, {"geste": "faire", "action": a, "args": args}):
                raise Rate("; ".join(x))

            def demander():
                r = ev("async ([a, x]) => { const r = await FAUX_MAC.demander(a, x); return r.erreur ? r.erreur.code : null; }", [a, args])
                return f": error {r}" if r else ": done"
            return a, demander
        raise Rate(f"unknown gesture: {mot}. Gestures: click, double, right, hover, drag, type, key, scroll, full, window, titlebar, size, screen, scene, read, outcome, fill, finish, run, close")

    def simulee(self, x):
        s = self.fiche.simulations["actions"][x["action"]]
        autres = [i for i in s["outcomes"] if i != x["issue"]]
        return f"SIMULATED, nothing was sent: {s['imitates']}, outcome \"{x['issue']}\"" + (f" (also: {', '.join(autres)})" if autres else "")

    def simulations(self, tout):
        """Everything that can be triggered here, for whoever looks without doing anything; otherwise, only the choices that aren't the default ones."""
        S, pris = self.fiche.simulations, self.page.evaluate("FENETRE.issues()")
        if not tout:
            x = [f"{a}: \"{i}\"" for a, i in pris.items() if i != next(iter(S["actions"][a]["outcomes"]))]
            return ["Outcomes chosen, until told otherwise: " + "; ".join(x)] if x else []
        l = [f"Simulated: {a}, {s['imitates']}" + "".join(f"\n  {'→' if i == pris.get(a, next(iter(s['outcomes']))) else ' '} {i}: {d}" for i, d in s["outcomes"].items()) for a, s in S["actions"].items()]
        return l + [f"To fill in: {r['nom']}" + (f", {r['dit']}" if r.get("dit") else "") + f" {json.dumps(r['champs'], ensure_ascii=False)}" for r in S["remplir"]]

    def suite(self, gestes, image):
        l, mal = [], 0
        try:
            if dit := self.a_jour():
                l.append(dit)
        except Rate as x:
            return [f"✗ the interface changed and doesn't reload: {x}"], 1
        for g in gestes:
            try:
                simules, sans, faites = self.page.evaluate("[FAUX_MAC.simules.length, FAUX_MAC.sansRegle.length, FAUX_MAC.faites.length]")
                self.pointeur = None
                quoi, faire = self.jouer(g)
                avant = self.page.evaluate("() => { const e = FENETRE.etat(); return [ESSAI.empreinte(), FAUX_MAC.recus.length, JSON.stringify(e)]; }")
                neuf = geste_renamed(g.strip().partition(" ")[0]) == "scene"
                if faire:
                    dit = faire()
                    quoi += dit if isinstance(dit, str) else ""
                    if not neuf:
                        self.page.evaluate("""async ([a, n, e, p]) => { for (const fin = performance.now() + p; performance.now() < fin && ESSAI.empreinte() === a && FAUX_MAC.recus.length === n && JSON.stringify(FENETRE.etat()) === e;)
                          await new Promise((r) => setTimeout(r, 25)); await ESSAI.calme(); if (FAUX_MAC.vrai) { await FAUX_MAC.vrai.file; await FAUX_MAC.suite; await ESSAI.calme(); } }""", [*avant, PATIENCE * 1000])
                        if self.pointeur:
                            # The hover is recomputed right away, not whenever WebKit gets round to it (interface.Fenetre.cliquer).
                            self.page.mouse.move(*self.pointeur)
                            self.page.evaluate("ESSAI.calme()")
                apres = self.page.evaluate("() => [ESSAI.empreinte(), FAUX_MAC.recus, JSON.stringify(FENETRE.etat())]")
                partis = [] if neuf else apres[1][avant[1]:]
                dits = [f"asks for {m['action']} {json.dumps(m.get('args') or {}, ensure_ascii=False)}" if m.get("geste") == "faire" else f"{m.get('geste')} {m.get('objet')}" for m in partis if isinstance(m, dict) and m.get("geste") != "oublier"]
                fautes = [x for m in partis for x in ecarts_message(self.fiche.contrat, m)]
                if faire and not neuf:
                    e = json.loads(apres[2])
                    if apres[2] != avant[2]:
                        dits.append(dite(e))
                    if apres[0] != avant[0]:
                        dits.append("the screen changes")
                    dits = dits or ["nothing changes"]
                if not neuf:
                    dits += [self.simulee(x) for x in self.page.evaluate("(n) => FAUX_MAC.simules.slice(n)", simules)]
                    dits += [f"no effect here, the real app is needed: {self.fiche.au_dehors().get(a, a + ', without a rule in the fake Mac')}"
                             for a in self.page.evaluate("(n) => FAUX_MAC.sansRegle.slice(n)", sans)]
                    dits += [f"DONE FOR REAL by the app: {self.fiche.au_dehors()[a]}" for a in self.page.evaluate("(n) => FAUX_MAC.faites.slice(n)", faites)]
                mal += len(fautes)
                l.append(f"✓ {g.strip().split(' ')[0]} {quoi}" + (" → " + "; ".join(dits) if dits else ""))
                l += [f"  ✗ {x}" for x in fautes]
            except Rate as x:
                # The following gestures assumed this one.
                reste = len(gestes) - gestes.index(g) - 1
                l.append(f"✗ {g}: {x}" + (f". The {reste} following gestures weren't played" if reste else ""))
                mal += 1
                break
        for x in self.page.evaluate("FAUX_MAC.horsReleve.splice(0)"):
            self.erreurs.append(f"{x['objet']} {json.dumps(x['params'], ensure_ascii=False)}: outside the recording, add a read to the checks")
        for x in self.page.evaluate("SORTIES.splice(0)"):
            self.erreurs.append(f"the interface leaves itself: {x}")
        l += [f"✗ {x}" for x in dict.fromkeys(self.erreurs)]
        mal += len(self.erreurs)
        self.erreurs.clear()
        # A fade or a transition is taken to its end: an image taken halfway would depend on the machine's load.
        matieres.photo(self.page, macos=(sans := []), path=image, animations="disabled")
        l += [f"· {x}" for x in sans]
        e = self.etat()
        l.append(f"Starting scene \"{e['lieu']}\", {dite(e)}")
        if (pl := self.page.evaluate("window.PLACES || null")) and not pl["verifiees"]:
            l.append(f"· page placement not checked, taken from the nearest recorded one ({', '.join(pl['lieux'])}): {pl['pourquoi']}")
        ici = [b for b in self.page.evaluate("ESSAI.offerts()") if b["la"] and "IFRAME|app|" in b["genre"]]
        l.append("Clickable: " + (" · ".join(f"{b['nom']} ({b['ou'][0]}, {b['ou'][1]})" for b in ici[:NOMMEES]) or "nothing") + (f" · and {len(ici) - NOMMEES} more" if len(ici) > NOMMEES else ""))
        if self.vrai:
            c = self.page.evaluate("FAUX_MAC.vrai ? null : FAUX_MAC.coupure")
            l.append(f"The real app doesn't answer ({c}): everything is simulated here. \"scene {e['lieu']}\" tries again" if c else "Connected to the real app, hidden: it is the one answering" + (f"; it doesn't know {', '.join(x)}, simulated" if (x := self.page.evaluate("FAUX_MAC.absents")) else "")
                     + ("; started from its initial state, neither the recording nor the manifest (chemins) says how to take the real app to this scene" if self.page.evaluate("!!FAUX_MAC.sansChemin") else ""))
            if x := self.fiche.sans_garde():
                l.append("⚠ " + x)
        if n := self.page.evaluate("FAUX_MAC.attente.length"):
            l.append(f"Simulation running: {n} step(s) to come; \"finir\" gets there right away")
        l += self.simulations(tout=not gestes)
        l.append(f"image {image}")
        return l, 1 if mal else 0


def adresse(chemin, vrai):
    os.makedirs(DOSSIER, mode=0o700, exist_ok=True)
    return os.path.join(DOSSIER, hashlib.sha256((chemin + (" vrai" if vrai else "")).encode()).hexdigest()[:12])


def agent():
    """The agent that started this command: its process id, or None."""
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
    """The open interface: one call at a time, until \"close\", VEILLE, or the departure of the agents using it."""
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
                    d.write(f"{time.strftime('%H:%M')}, " + ("the agent using it having left (PRESENCE" if partis else f"after {VEILLE} minutes without a gesture (VEILLE") + ", drive.py)")
                break
            with c, c.makefile("rw", encoding="utf-8") as f:
                m = json.loads(f.readline() or "{}")
                agents |= {m["agent"]} if m.get("agent") else set()
                fin = "close" in [geste_renamed(g) for g in m.get("gestes", [])]
                if fin:
                    r = ["The interface is closed."], 0
                else:
                    try:
                        r = b.suite(m.get("gestes", []), m["image"])
                    except Exception as x:
                        # A timeout on a loaded machine leaves the browser standing: the page starts again at the same scene, without closing it.
                        try:
                            if not b.nav.is_connected():
                                raise Rate("the browser is gone")
                            try:
                                lieu = b.etat()["lieu"]
                            except Exception:
                                lieu = None
                            b.ouvrir(lieu)
                            r = [f"✗ driving hit a snag: {type(x).__name__}: {x}", "· the interface started afresh, in the same browser: the earlier gestures need doing again"], 1
                        except Exception as y:
                            r, fin = ([f"✗ driving stopped: {type(x).__name__}: {x}", f"✗ and the interface doesn't start again: {type(y).__name__}: {y}"], 1), True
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
    """Both interfaces of this manifest, the simulated one and the one connected to the real app: a forgotten \"--real\" leaves neither open."""
    ouvertes = [(s, v) for v in (False, True) if (s := joindre(adresse(chemin, v)))]
    if not ouvertes:
        sys.exit("The interface wasn't open.")
    for s, v in ouvertes:
        with s, s.makefile("rw", encoding="utf-8") as c:
            c.write(json.dumps({"gestes": ["close"], "image": None}) + "\n")
            c.flush()
            c.readline()
        print("The interface connected to the real app is closed." if v else "The interface is closed.")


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
    if "--idle" in opt:
        return veiller(chemin, "--real" in opt)
    if [geste_renamed(g) for g in gestes] == ["close"]:
        return fermer(chemin)
    f.releve_lu()
    a = adresse(chemin, "--real" in opt)
    s = joindre(a)
    if not s:
        import fcntl
        # Two calls while the browser is opening: only one starts it, the other waits for the same interface.
        with open(a + ".verrou", "w") as v:
            fcntl.flock(v, fcntl.LOCK_EX)
            if not (s := joindre(a)):
                navigateur.assurer()
                if os.path.exists(a + ".veille"):
                    with open(a + ".veille") as d:
                        print(f"· the interface had closed by itself at {d.read()}: it starts afresh")
                    os.remove(a + ".veille")
                with open(a + ".journal", "w") as j:
                    p = subprocess.Popen([sys.executable, os.path.abspath(__file__), chemin, "--idle", *(["--real"] if "--real" in opt else [])], stdin=subprocess.DEVNULL, stdout=j, stderr=j, start_new_session=True)
                # On a loaded machine, the browser sometimes takes more than half a minute to open: we wait as long as it is opening.
                fin = time.time() + OUVERTURE
                while not (s := joindre(a)) and p.poll() is None and time.time() < fin:
                    time.sleep(.05)
                if not s:
                    # Never left to open on its own: the next call would start a second one.
                    p.poll() is None and p.terminate()
                    with open(a + ".journal") as j:
                        sys.exit(f"✗ the interface doesn't open" + ("" if time.time() < fin else f" in {OUVERTURE} s (OUVERTURE, drive.py)") + f"\n{j.read()[-1500:]}")
    image = next((os.path.abspath(o.split("=", 1)[1]) for o in opt if o.startswith("--image=")), a + ".png")
    with s, s.makefile("rw", encoding="utf-8") as c:
        c.write(json.dumps({"gestes": gestes, "image": image, "agent": agent()}) + "\n")
        c.flush()
        lignes, code = json.loads(c.readline() or '[["✗ driving stopped without answering"], 1]')
    print("\n".join(lignes))
    sys.exit(code)


if __name__ == "__main__":
    main()
