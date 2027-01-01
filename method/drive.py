#!/usr/bin/env python3
"""Take the controls of the interface, like a person: a pointer, a keyboard, and its two states, in a window or full screen (the
page of window.py). It stays open from one call to the next; each call plays its gestures, says what they did and returns an
image. A file of the interface that changed reloads the app by itself, and says so.

    python3 method/drive.py <app.json> [gesture…] [--image=<file.png>] [--real]
    python3 method/drive.py example/contract/app.json "click New Task" "click Title" "type Water the plants" "key Enter"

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
import getpass, hashlib, json, os, re, socket, subprocess, sys, threading, time

import window, interface, materials as materials, browser, connect as connect
from manifest import FORMER, Manifest, gesture_renamed, message_differences, options, temporary

SCREEN = (1512, 945)
# With no gesture for this long, in minutes, the interface closes by itself; the next call reopens it and says so.
IDLE = 30
# How often, in seconds, the interface checks whether the agents using it are still there; without them, it closes.
PRESENCE = 5
# The programs recognised as agents, among those that started the command. Started by another one, only IDLE closes it.
AGENTS = ("claude", "codex")
# The longest, in seconds, a call waits for the browser to open; Playwright already allows 180 for its launch.
OPENING = 240
# The time a gesture is given to act, in seconds.
PATIENCE = 1
# How many controls the answer names.
NAMED = 60
KEYS = {"cmd": "Meta", "commande": "Meta", "maj": "Shift", "ctrl": "Control", "option": "Alt", "alt": "Alt", "entrée": "Enter", "entree": "Enter", "échap": "Escape",
           "echap": "Escape", "espace": "Space", "retour": "Backspace", "suppr": "Delete", "haut": "ArrowUp", "bas": "ArrowDown", "gauche": "ArrowLeft", "droite": "ArrowRight",
           "command": "Meta", "shift": "Shift", "control": "Control", "enter": "Enter", "escape": "Escape", "esc": "Escape", "space": "Space",
           "backspace": "Backspace", "delete": "Delete", "tab": "Tab", "up": "ArrowUp", "down": "ArrowDown", "left": "ArrowLeft", "right": "ArrowRight"}
FOLDER = temporary(f"main-{getpass.getuser()}")


class Missed(Exception):
    pass


def described(e):
    return f"{'full screen' if e['pleineTaille'] else 'in a window'}, {e['taille'][0]} × {e['taille'][1]}{', title bar down' if e['volet'] else ''}"


def numbers(rest, n):
    m = re.findall(r"-?\d+(?:\.\d+)?", rest)
    if len(m) != n or re.sub(r"[-\d.,\s]", "", rest):
        raise Missed(f"{n} numbers expected, got \"{rest}\"")
    return [float(x) for x in m]


class Main:
    def __init__(self, path, real=False):
        from playwright.sync_api import sync_playwright
        self.path, self.errors, self.n = path, [], 0
        self.browser = browser.launch(sync_playwright().start())
        try:
            f = Manifest(path)
        except SystemExit as x:
            raise Missed(str(x))
        self.page = self.browser.new_page(viewport=dict(zip(("width", "height"), SCREEN)), reduced_motion="reduce", bypass_csp=True, **interface.context(f.means(f.start())))
        self.page.on("pageerror", lambda e: self.errors.append(str(e)[:200]))
        self.page.on("console", lambda m: m.type == "error" and not m.text.startswith("Failed to load resource") and self.errors.append(m.text[:200]))
        self.page.on("response", lambda r: r.status >= 400 and self.errors.append(f"{r.url.split('/', 3)[-1]}: {r.status}"))
        self.page.on("dialog", lambda d: (self.errors.append("a browser dialog opens: " + d.message), d.dismiss()))
        self.page.add_init_script(interface.IN_PAGE + interface.EXITS)
        self.server, self.real, self.connection = None, real, None
        self.open()

    def dates(self):
        f = self.manifest
        l = [os.path.join(d, x) for d, _, x_ in os.walk(f.interface) for x in x_]
        return {x: os.stat(x).st_mtime_ns for x in [*l, f.recording, *([f.rules] if f.rules else []), *f.fake_mac, self.path, *f.simulated_files(), *([f.link_adapter] if f.link_adapter else [])] if os.path.exists(x)}

    def open(self, scene=None):
        # Manifest exits the program when the manifest is wrong: here, we say so and the interface stays open.
        try:
            self.manifest = Manifest(self.path)
            if self.real and not self.connection:
                self.connection = connect.Connection(self.manifest)
            s = window.server(self.manifest, connection=self.connection)
        except SystemExit as x:
            raise Missed(str(x))
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        self.server, self.seen = s, self.dates()
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.page.goto(f"http://127.0.0.1:{s.server_address[1]}/essai/window.html" + (f"?lieu={interface.quote(scene)}" if scene else ""))
        self.ready()

    def ready(self):
        self.page.wait_for_function("document.documentElement.dataset.pret", timeout=15000)
        # A session fills in by itself, with "fill": a field filled behind its back would spoil what it types next.
        self.page.evaluate("(p) => { FENETRE.seul(false); return ESSAI.ouverte(p); }", 3000)

    def refresh(self):
        if self.dates() == self.seen:
            return None
        e, outcomes = self.state(), self.page.evaluate("FENETRE.issues()")
        self.open(e["lieu"])
        for a, i in outcomes.items():
            if i in self.manifest.simulations["actions"].get(a, {}).get("outcomes", {}):
                self.page.evaluate("([a, i]) => FENETRE.issue(a, i)", [a, i])
        if not e["pleineTaille"]:
            self.page.evaluate("([l, h]) => FENETRE.taille(l, h)", e["taille"])
        return f"· the interface changed on disk: reloaded in \"{e['lieu']}\", the earlier gestures need doing again"

    def state(self):
        return self.page.evaluate("FENETRE.etat()")

    def target(self, rest):
        """A point, or a control by its name: in the app first, then around it. Brought into view by scrolling if needed."""
        if re.fullmatch(r"\s*-?\d+(\.\d+)?[\s,]+-?\d+(\.\d+)?\s*", rest):
            x, y = numbers(rest, 2)
            return x, y, f"({x:.0f}, {y:.0f})"
        m = re.fullmatch(r"(.*?)(?:\s+#(\d+))?", rest.strip())
        wanted, rank = m[1].strip("«» \"")[:60], int(m[2] or 0)
        if not wanted:
            raise Missed("on what? a name, or x y")
        l = self.page.evaluate("ESSAI.offerts()")
        l.sort(key=lambda b: "IFRAME|app|" not in b["genre"])
        low = wanted.lower().replace("’", "'")
        name = lambda b: b["nom"].lower().replace("’", "'")
        for test in (lambda b: b["nom"] == wanted, lambda b: name(b) == low, lambda b: name(b).startswith(low), lambda b: low in name(b)):
            if same := [b for b in l if test(b)]:
                break
        else:
            raise Missed(f"nothing clickable goes by the name \"{wanted}\"")
        if not rank and len({b["nom"] for b in same}) > 1:
            raise Missed(f"\"{wanted}\" matches several: " + ", ".join('"' + b["nom"] + '"' for b in same[:6]))
        if rank > len(same):
            raise Missed(f"there are only {len(same)} \"{wanted}\"")
        b = same[max(rank, 1) - 1]
        if not b["atteint"]:
            raise Missed(f"\"{b['nom']}\" can't be reached: " + ("outside the window" if b["hors"] else f"covered by {b['par']}"))
        at = self.page.evaluate("(k) => ESSAI.viser(k)", b["k"])
        return at["x"], at["y"], f"\"{b['nom']}\" ({at['x']:.0f}, {at['y']:.0f})" + (f", the first of {len(same)}" if len(same) > 1 and not rank else "")

    def play(self, gesture):
        word, _, rest = gesture.strip().partition(" ")
        word, mouse, ev = gesture_renamed(word), self.page.mouse, self.page.evaluate
        if word in ("click", "double", "right", "hover"):
            x, y, what = self.target(rest)
            self.pointer = (x, y)
            if word == "hover":
                return what, lambda: mouse.move(x, y)
            mouse.move(x, y)
            return what, lambda: mouse.click(x, y, button="right" if word == "right" else "left", click_count=2 if word == "double" else 1)
        if word == "drag":
            if " > " in rest:
                origin, dest = rest.split(" > ", 1)
                (x2, y2, _), (x, y, _) = self.target(dest), self.target(origin)
            else:
                x, y, x2, y2 = numbers(rest, 4)
            self.pointer = (x2, y2)

            def drag():
                mouse.move(x, y)
                mouse.down()
                mouse.move(x2, y2, steps=8)
                mouse.up()
            return f"({x:.0f}, {y:.0f}) → ({x2:.0f}, {y2:.0f})", drag
        if word == "type":
            return f"\"{rest}\"", lambda: self.page.keyboard.type(rest)
        if word == "key":
            t = "+".join(KEYS.get(p.lower(), p.lower() if len(p) == 1 else p) for p in rest.strip().split("+"))
            return t, lambda: self.page.keyboard.press(t)
        if word == "scroll":
            v = numbers(rest, 1 if len(rest.split()) == 1 else 3)
            r = self.page.locator("#app").bounding_box()
            x, y = v[1:] if len(v) == 3 else (r["x"] + r["width"] / 2, r["y"] + r["height"] / 2)
            self.pointer = (x, y)

            def wheel():
                mouse.move(x, y)
                mouse.wheel(0, v[0])
            return f"{v[0]:.0f} at ({x:.0f}, {y:.0f})", wheel
        if word in ("full", "window"):
            return "", lambda: ev("(oui) => FENETRE.pleineTaille(oui)", word == "full")
        if word == "titlebar":
            if not self.state()["pleineTaille"]:
                raise Missed("the title bar only exists in full screen: full first")
            return "", lambda: ev("() => FENETRE.volet(!FENETRE.etat().volet)")
        if word == "size":
            l, h = numbers(rest, 2)
            return f"{l:.0f} × {h:.0f}", lambda: ev("([l, h]) => FENETRE.taille(l, h)", [l, h])
        if word == "screen":
            l, h = numbers(rest, 2)
            return f"{l:.0f} × {h:.0f}", lambda: self.page.set_viewport_size({"width": int(l), "height": int(h)})
        if word == "scene":
            scenes = self.manifest.read_recording()["scenes"]
            if rest.strip() not in scenes:
                raise Missed(f"not a scene of the recording. Scenes: {', '.join(scenes)}")

            def go():
                ev("(l) => { delete document.documentElement.dataset.pret; FENETRE.aller(l); }", rest.strip())
                self.ready()
            return f"\"{rest.strip()}\"", go
        if word == "read":
            # A fake Mac organised differently (by page) is read through its `lire`; a keyed object of the recording isn't read this way.
            v = ev("""(o) => { const f = FAUX_MAC, r = o in f.monde ? { valeur: f.monde[o] } : !(o in (f.recording?.reads || f.releve?.lectures || {})) && f.lire?.(o, {});
                             return r && "valeur" in r ? JSON.stringify(r.valeur) : null; }""", rest.strip())
            if v is None:
                raise Missed(f"\"{rest.strip()}\" isn't an object read without a key")
            return f"{rest.strip()} = {v}", None
        S = self.manifest.simulations
        if word == "outcome":
            a, _, i = (x.strip() for x in rest.partition(">"))
            i = FORMER["simulations.outcomes"].get(i, i)
            if a not in S["actions"]:
                raise Missed(f"\"{a}\" isn't a simulated action. Simulated: {', '.join(S['actions']) or 'none'}")
            if i not in S["actions"][a]["outcomes"]:
                raise Missed(f"{a} doesn't have this outcome. Outcomes: {', '.join(S['actions'][a]['outcomes'])}")
            ev("([a, i]) => FENETRE.issue(a, i)", [a, i])
            return f"{a}: \"{i}\", {S['actions'][a]['outcomes'][i]}", None
        if word == "fill":
            if rest.strip() not in (names := [r["name"] for r in S["fill"]]):
                raise Missed(f"not a data set. Sets: {', '.join(names) or 'none'}")
            n = ev("(j) => FENETRE.remplir(j)", rest.strip())
            return f"\"{rest.strip()}\": {n} field(s) filled" + ("" if n else ", none of its fields is visible; its outcomes are taken"), None
        if word == "finish":
            n = ev("FAUX_MAC.attente.length")
            return f"{n} step(s) pending", lambda: ev("FAUX_MAC.finir()")
        if word == "run":
            a, _, args = rest.strip().partition(" ")
            try:
                args = json.loads(args or "{}")
            except ValueError:
                raise Missed(f"the arguments aren't JSON: {args}")
            if x := message_differences(self.manifest.contract, {"geste": "faire", "action": a, "args": args}):
                raise Missed("; ".join(x))

            def ask():
                r = ev("async ([a, x]) => { const r = await FAUX_MAC.demander(a, x); return r.erreur ? r.erreur.code : null; }", [a, args])
                return f": error {r}" if r else ": done"
            return a, ask
        raise Missed(f"unknown gesture: {word}. Gestures: click, double, right, hover, drag, type, key, scroll, full, window, titlebar, size, screen, scene, read, outcome, fill, finish, run, close")

    def simulated(self, x):
        s = self.manifest.simulations["actions"][x["action"]]
        others = [i for i in s["outcomes"] if i != x["issue"]]
        return f"SIMULATED, nothing was sent: {s['imitates']}, outcome \"{x['issue']}\"" + (f" (also: {', '.join(others)})" if others else "")

    def simulations(self, everything):
        """Everything that can be triggered here, for whoever looks without doing anything; otherwise, only the choices that aren't the default ones."""
        S, chosen = self.manifest.simulations, self.page.evaluate("FENETRE.issues()")
        if not everything:
            x = [f"{a}: \"{i}\"" for a, i in chosen.items() if i != next(iter(S["actions"][a]["outcomes"]))]
            return ["Outcomes chosen, until told otherwise: " + "; ".join(x)] if x else []
        l = [f"Simulated: {a}, {s['imitates']}" + "".join(f"\n  {'→' if i == chosen.get(a, next(iter(s['outcomes']))) else ' '} {i}: {d}" for i, d in s["outcomes"].items()) for a, s in S["actions"].items()]
        return l + [f"To fill in: {r['name']}" + (f", {r['says']}" if r.get("says") else "") + f" {json.dumps(r['fields'], ensure_ascii=False)}" for r in S["fill"]]

    def run(self, gestures, image):
        l, wrong = [], 0
        try:
            if said := self.refresh():
                l.append(said)
        except Missed as x:
            return [f"✗ the interface changed and doesn't reload: {x}"], 1
        for g in gestures:
            try:
                n_simulated, n_unruled, n_done = self.page.evaluate("[FAUX_MAC.simules.length, FAUX_MAC.sansRegle.length, FAUX_MAC.faites.length]")
                self.pointer = None
                what, act = self.play(g)
                before = self.page.evaluate("() => { const e = FENETRE.etat(); return [ESSAI.empreinte(), FAUX_MAC.recus.length, JSON.stringify(e)]; }")
                fresh = gesture_renamed(g.strip().partition(" ")[0]) == "scene"
                if act:
                    said = act()
                    what += said if isinstance(said, str) else ""
                    if not fresh:
                        self.page.evaluate("""async ([a, n, e, p]) => { for (const fin = performance.now() + p; performance.now() < fin && ESSAI.empreinte() === a && FAUX_MAC.recus.length === n && JSON.stringify(FENETRE.etat()) === e;)
                          await new Promise((r) => setTimeout(r, 25)); await ESSAI.calme(); if (FAUX_MAC.vrai) { await FAUX_MAC.vrai.file; await FAUX_MAC.suite; await ESSAI.calme(); } }""", [*before, PATIENCE * 1000])
                        if self.pointer:
                            # The hover is recomputed right away, not whenever WebKit gets round to it (interface.Window.click).
                            self.page.mouse.move(*self.pointer)
                            self.page.evaluate("ESSAI.calme()")
                after = self.page.evaluate("() => [ESSAI.empreinte(), FAUX_MAC.recus, JSON.stringify(FENETRE.etat())]")
                sent = [] if fresh else after[1][before[1]:]
                told = [f"asks for {m['action']} {json.dumps(m.get('args') or {}, ensure_ascii=False)}" if m.get("geste") == "faire" else f"{m.get('geste')} {m.get('objet')}" for m in sent if isinstance(m, dict) and m.get("geste") != "oublier"]
                faults = [x for m in sent for x in message_differences(self.manifest.contract, m)]
                if act and not fresh:
                    e = json.loads(after[2])
                    if after[2] != before[2]:
                        told.append(described(e))
                    if after[0] != before[0]:
                        told.append("the screen changes")
                    told = told or ["nothing changes"]
                if not fresh:
                    told += [self.simulated(x) for x in self.page.evaluate("(n) => FAUX_MAC.simules.slice(n)", n_simulated)]
                    told += [f"no effect here, the real app is needed: {self.manifest.outside().get(a, a + ', without a rule in the fake Mac')}"
                             for a in self.page.evaluate("(n) => FAUX_MAC.sansRegle.slice(n)", n_unruled)]
                    told += [f"DONE FOR REAL by the app: {self.manifest.outside()[a]}" for a in self.page.evaluate("(n) => FAUX_MAC.faites.slice(n)", n_done)]
                wrong += len(faults)
                l.append(f"✓ {g.strip().split(' ')[0]} {what}" + (" → " + "; ".join(told) if told else ""))
                l += [f"  ✗ {x}" for x in faults]
            except Missed as x:
                # The following gestures assumed this one.
                rest = len(gestures) - gestures.index(g) - 1
                l.append(f"✗ {g}: {x}" + (f". The {rest} following gestures weren't played" if rest else ""))
                wrong += 1
                break
        for x in self.page.evaluate("FAUX_MAC.horsReleve.splice(0)"):
            self.errors.append(f"{x['objet']} {json.dumps(x['params'], ensure_ascii=False)}: outside the recording, add a read to the checks")
        for x in self.page.evaluate("SORTIES.splice(0)"):
            self.errors.append(f"the interface leaves itself: {x}")
        l += [f"✗ {x}" for x in dict.fromkeys(self.errors)]
        wrong += len(self.errors)
        self.errors.clear()
        # A fade or a transition is taken to its end: an image taken halfway would depend on the machine's load.
        materials.photo(self.page, macos=(notes := []), path=image, animations="disabled")
        l += [f"· {x}" for x in notes]
        e = self.state()
        l.append(f"Starting scene \"{e['lieu']}\", {described(e)}")
        if (pl := self.page.evaluate("window.PLACEMENTS || null")) and not pl["verified"]:
            l.append(f"· page placement not checked, taken from the nearest recorded one ({', '.join(pl['scenes'])}): {pl['why']}")
        here = [b for b in self.page.evaluate("ESSAI.offerts()") if b["la"] and "IFRAME|app|" in b["genre"]]
        l.append("Clickable: " + (" · ".join(f"{b['nom']} ({b['ou'][0]}, {b['ou'][1]})" for b in here[:NAMED]) or "nothing") + (f" · and {len(here) - NAMED} more" if len(here) > NAMED else ""))
        if self.real:
            c = self.page.evaluate("FAUX_MAC.vrai ? null : FAUX_MAC.coupure")
            l.append(f"The real app doesn't answer ({c}): everything is simulated here. \"scene {e['lieu']}\" tries again" if c else "Connected to the real app, hidden: it is the one answering" + (f"; it doesn't know {', '.join(x)}, simulated" if (x := self.page.evaluate("FAUX_MAC.absents")) else "")
                     + ("; started from its initial state, neither the recording nor the manifest (paths) says how to take the real app to this scene" if self.page.evaluate("!!FAUX_MAC.sansChemin") else ""))
            if x := self.manifest.unguarded():
                l.append("⚠ " + x)
        if n := self.page.evaluate("FAUX_MAC.attente.length"):
            l.append(f"Simulation running: {n} step(s) to come; \"finish\" gets there right away")
        l += self.simulations(everything=not gestures)
        l.append(f"image {image}")
        return l, 1 if wrong else 0


def address(path, real):
    os.makedirs(FOLDER, mode=0o700, exist_ok=True)
    return os.path.join(FOLDER, hashlib.sha256((path + (" vrai" if real else "")).encode()).hexdigest()[:12])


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


def watch(path, real):
    """The open interface: one call at a time, until \"close\", IDLE, or the departure of the agents using it."""
    a = address(path, real)
    try:
        b = Main(path, real)
    except Missed as x:
        sys.exit(str(x))
    if os.path.exists(a + ".sock"):
        os.remove(a + ".sock")
    s = socket.socket(socket.AF_UNIX)
    s.bind(a + ".sock")
    s.listen(4)
    s.settimeout(PRESENCE)
    agents, last = set(), time.time()
    try:
        while True:
            try:
                c, _ = s.accept()
            except socket.timeout:
                gone = agents and not any(map(present, agents))
                if not gone and time.time() - last < IDLE * 60:
                    continue
                with open(a + ".veille", "w") as d:
                    d.write(f"{time.strftime('%H:%M')}, " + ("the agent using it having left (PRESENCE" if gone else f"after {IDLE} minutes without a gesture (IDLE") + ", drive.py)")
                break
            with c, c.makefile("rw", encoding="utf-8") as f:
                m = json.loads(f.readline() or "{}")
                agents |= {m["agent"]} if m.get("agent") else set()
                closing = "close" in [gesture_renamed(g) for g in m.get("gestes", [])]
                if closing:
                    r = ["The interface is closed."], 0
                else:
                    try:
                        r = b.run(m.get("gestes", []), m["image"])
                    except Exception as x:
                        # A timeout on a loaded machine leaves the browser standing: the page starts again at the same scene, without closing it.
                        try:
                            if not b.browser.is_connected():
                                raise Missed("the browser is gone")
                            try:
                                scene = b.state()["lieu"]
                            except Exception:
                                scene = None
                            b.open(scene)
                            r = [f"✗ driving hit a snag: {type(x).__name__}: {x}", "· the interface started afresh, in the same browser: the earlier gestures need doing again"], 1
                        except Exception as y:
                            r, closing = ([f"✗ driving stopped: {type(x).__name__}: {x}", f"✗ and the interface doesn't start again: {type(y).__name__}: {y}"], 1), True
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            last = time.time()
            if closing:
                break
    finally:
        s.close()
        if os.path.exists(a + ".sock"):
            os.remove(a + ".sock")
        if b.connection:
            b.connection.close()
        b.browser.close()
        os._exit(0)


def close_all(path):
    """Both interfaces of this manifest, the simulated one and the one connected to the real app: a forgotten \"--real\" leaves neither open."""
    open_ones = [(s, v) for v in (False, True) if (s := join(address(path, v)))]
    if not open_ones:
        sys.exit("The interface wasn't open.")
    for s, v in open_ones:
        with s, s.makefile("rw", encoding="utf-8") as c:
            c.write(json.dumps({"gestes": ["close"], "image": None}) + "\n")
            c.flush()
            c.readline()
        print("The interface connected to the real app is closed." if v else "The interface is closed.")


def join(a):
    s = socket.socket(socket.AF_UNIX)
    try:
        s.connect(a + ".sock")
        return s
    except OSError:
        s.close()
        return None


def main():
    f, gestures, opts = options(__doc__)
    path = os.path.abspath(next(x for x in sys.argv[1:] if not x.startswith("--")))
    if "--idle" in opts:
        return watch(path, "--real" in opts)
    if [gesture_renamed(g) for g in gestures] == ["close"]:
        return close_all(path)
    f.read_recording()
    a = address(path, "--real" in opts)
    s = join(a)
    if not s:
        import fcntl
        # Two calls while the browser is opening: only one starts it, the other waits for the same interface.
        with open(a + ".verrou", "w") as v:
            fcntl.flock(v, fcntl.LOCK_EX)
            if not (s := join(a)):
                browser.ensure()
                if os.path.exists(a + ".veille"):
                    with open(a + ".veille") as d:
                        print(f"· the interface had closed by itself at {d.read()}: it starts afresh")
                    os.remove(a + ".veille")
                with open(a + ".journal", "w") as j:
                    p = subprocess.Popen([sys.executable, os.path.abspath(__file__), path, "--idle", *(["--real"] if "--real" in opts else [])], stdin=subprocess.DEVNULL, stdout=j, stderr=j, start_new_session=True)
                # On a loaded machine, the browser sometimes takes more than half a minute to open: we wait as long as it is opening.
                deadline = time.time() + OPENING
                while not (s := join(a)) and p.poll() is None and time.time() < deadline:
                    time.sleep(.05)
                if not s:
                    # Never left to open on its own: the next call would start a second one.
                    p.poll() is None and p.terminate()
                    with open(a + ".journal") as j:
                        sys.exit(f"✗ the interface doesn't open" + ("" if time.time() < deadline else f" in {OPENING} s (OPENING, drive.py)") + f"\n{j.read()[-1500:]}")
    image = next((os.path.abspath(o.split("=", 1)[1]) for o in opts if o.startswith("--image=")), a + ".png")
    with s, s.makefile("rw", encoding="utf-8") as c:
        c.write(json.dumps({"gestes": gestures, "image": image, "agent": agent()}) + "\n")
        c.flush()
        lines, code = json.loads(c.readline() or '[["✗ driving stopped without answering"], 1]')
    print("\n".join(lines))
    sys.exit(code)


if __name__ == "__main__":
    main()
