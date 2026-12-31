"""An app's manifest (`app.json`) and its contract: what each app provides to the tools of this folder. The tools know
nothing else about it."""
import json, os, re, sys

from urllib.parse import quote

import materials as matieres, symbols as symboles

# The settings every browser knows, and the word that says, in an interface's files, that it takes them into account. The app
# declares its own in its manifest (`settings`), as many as it wants; one of these doesn't need to be, unless to change it.
CONNUS = {"theme": (r"prefers-color-scheme", {"light": {"theme": "light"}, "dark": {"theme": "dark"}}),
          "contrast": (r"prefers-contrast", {"normal": {}, "increased": {"contrast": "more"}})}
# The ways to set a value: language, theme and contrast are the browser's; url, storage and set take an object ({key: value},
# and {"object.field": value} for set); script, a file run before the page.
MOYENS = ("language", "theme", "contrast", "url", "storage", "set", "script")
TYPES = {"string": str, "number": (int, float), "boolean": bool, "list": list, "object": dict}


def lu(f):
    with open(f, encoding="utf-8") as d:
        return json.load(d)


# The former names, French, that projects set up before still use: {kind: {former: new}}.
FORMER = lu(os.path.join(os.path.dirname(os.path.abspath(__file__)), "former-names.json"))
# What `renamed` found written both ways in one object: the manifest says it among its faults, rather than choosing silently.
TWICE = []


def renamed(d, kind, where=""):
    """`d` with its keys of this kind under their new names. An app's own names (its objects, fields, actions) are never
    passed here: each kind is one level of one file."""
    if not isinstance(d, dict):
        return d
    t, r = FORMER[kind], {}
    for k, v in d.items():
        n = t.get(k, k)
        if n in r:
            TWICE.append(f"{where or kind}: \"{n}\" is written twice, under its former name too; keep one")
        r[n] = v
    return r


def argv_renamed(argv):
    """A command line with its former options under their new names (`--epreuve` is `--mutate`), for every command that imports
    this file: one place for all of them. `--retirer` depends on the command: `--drop` for together, `--remove` for pending."""
    commande = os.path.splitext(os.path.basename(argv[0] if argv else ""))[0]
    sorte = {"ensemble": "together", "together": "together", "attente": "pending", "pending": "pending"}.get(commande)
    t = {**FORMER["options"], **FORMER.get(f"options.{sorte}", {})}
    r = []
    for a in argv[1:]:
        if a.startswith("--"):
            k, egal, v = a.partition("=")
            k = t.get(k, k)
            a = k + egal + (FORMER["options.values"].get(v, v) if k == "--expect" else v)
        r.append(a)
    return argv[:1] + r


sys.argv[:] = argv_renamed(sys.argv)


def geste_renamed(mot):
    """A gesture's first word under its new name: "clic" is "click", "défiler" is "scroll"."""
    mot = mot.strip().lower().replace("é", "e")
    return FORMER["gestures"].get(mot, mot)


def type_renamed(t):
    """A contract type under its new name: "texte?" is "string?", "texte|nombre" is "string|number"."""
    if not isinstance(t, str):
        return t
    q = "?" if t.endswith("?") else ""
    return "|".join(FORMER["types"].get(x, x) for x in t.rstrip("?").split("|")) + q


def contract_renamed(c, where="contract"):
    """A contract, or the part of one that the simulations add, under the new names."""
    c = renamed(c, "contract", where)
    types = lambda d: {k: type_renamed(t) for k, t in d.items()} if isinstance(d, dict) else d
    objets = {}
    for o, x in (c.get("objects") or {}).items():
        x = renamed(x, "contract.object", f"{where}, {o}")
        for k in ("fields", "params"):
            if k in x:
                x[k] = types(x[k])
        if "value" in x:
            x["value"] = type_renamed(x["value"])
        objets[o] = x
    actions = {}
    for a, x in (c.get("actions") or {}).items():
        x = renamed(x, "contract.action", f"{where}, {a}")
        for k in ("args", "params"):
            if k in x:
                x[k] = types(x[k])
        actions[a] = x
    return {**c, "objects": objets, "actions": actions}


def setting_renamed(p, v=None):
    """A setting and its value under their new names, for those Düppel knows: "thème" is "theme", "sombre" is "dark". The
    settings an app declares itself, and their values, are its own and keep theirs."""
    n = FORMER["settings"].get(p, p)
    if n in CONNUS:
        v = FORMER["settings.values"].get(v, v)
    return n, v


def settings_renamed(r):
    """{setting: value} under the new names (a pinned setting, a screenshot's `settings`)."""
    return dict(setting_renamed(p, v) for p, v in (r or {}).items())


def manifest_renamed(d, where="manifest"):
    """The manifest (`app.json`) under the new names, at every level Düppel reads; the app's own names are left as they are."""
    d = renamed(d, "manifest", where)
    sous = lambda k, sorte: renamed(d[k], sorte, f"{where}, {k}") if isinstance(d.get(k), dict) else d.get(k)
    for k, sorte in (("composedWindow", "manifest.composedWindow"), ("pages", "manifest.pages"), ("window", "manifest.window"),
                     ("fullScreen", "manifest.fullScreen"), ("main", "manifest.main"), ("link", "manifest.link"),
                     ("symbols", "manifest.symbols"), ("scope", "manifest.scope")):
        if k in d:
            d[k] = sous(k, sorte)
    if isinstance(d.get("pages"), dict) and "names" in d["pages"]:
        d["pages"]["names"] = FORMER["manifest.pages.names"].get(d["pages"]["names"], d["pages"]["names"])
    if isinstance(d.get("shapes"), dict):
        d["shapes"] = {n: renamed(x, "manifest.shape", f"{where}, shapes, {n}") for n, x in d["shapes"].items()}
    if isinstance(d.get("extraWindows"), dict):
        d["extraWindows"] = {n: renamed(x, "manifest.extraWindow", f"{where}, extraWindows, {n}") for n, x in d["extraWindows"].items()}
    if isinstance(d.get("electron"), dict):
        d["electron"] = {n: renamed(x, "manifest.electron", f"{where}, electron, {n}") for n, x in d["electron"].items()}
    if isinstance(d.get("scope"), dict):
        S = d["scope"]
        if "inApp" in S:
            S["inApp"] = FORMER["manifest.scope.inApp"].get(S["inApp"], S["inApp"])
        if isinstance(S.get("duration"), dict):
            S["duration"] = renamed(S["duration"], "manifest.scope.duration", f"{where}, scope, duration")
    if isinstance(d.get("settings"), dict):
        r = {}
        for p, vs in d["settings"].items():
            n, _ = setting_renamed(p)
            if n in r:
                TWICE.append(f"{where}, settings: \"{n}\" is written twice, under its former name too; keep one")
            if isinstance(vs, dict):
                vs = {setting_renamed(p, v)[1]: renamed(ms, "settings.means", f"{where}, settings, {n}, {v}") for v, ms in vs.items()}
            r[n] = vs
        d["settings"] = r
    return d


def recording_renamed(r, where="recording"):
    """A recording (`releve.json`) under the new names. A recording is never touched by hand: an old one is read this way until
    the next `mac_side --record` writes it anew."""
    r = renamed(r, "recording", where)
    if isinstance(r.get("reads"), dict):
        r["reads"] = {o: [renamed(x, "recording.read", f"{where}, reads, {o}") for x in l] if isinstance(l, list) else l for o, l in r["reads"].items()}
    if isinstance(r.get("window"), dict):
        r["window"] = renamed(r["window"], "recording.window", f"{where}, window")
    if isinstance(r.get("extraWindows"), dict):
        r["extraWindows"] = {n: renamed(x, "recording.window", f"{where}, extraWindows, {n}") for n, x in r["extraWindows"].items()}
    if isinstance(r.get("placements"), list):
        r["placements"] = [renamed(x, "recording.placement", f"{where}, placements") for x in r["placements"]]
    return r


def screenshots_renamed(d, where="screenshots"):
    """A screenshots file (`captures.json`) under the new names; the screenshots' names are the app's."""
    d = renamed(d, "screenshots", where)
    def une(c, ou):
        c = renamed(c, "screenshots.screenshot", ou)
        if isinstance(c.get("window"), dict):
            c["window"] = renamed(c["window"], "screenshots.window", ou)
        if isinstance(c.get("settings"), dict):
            c["settings"] = settings_renamed(c["settings"])
        return c
    if isinstance(d.get("common"), dict):
        d["common"] = une(d["common"], f"{where}, common")
    if isinstance(d.get("screenshots"), dict):
        d["screenshots"] = {n: une(c, f"{where}, {n}") if isinstance(c, dict) else c for n, c in d["screenshots"].items()}
    return d


def simulations_renamed(s, where="simulations"):
    """The simulations file under the new names; the outcomes' names are the app's, except the two Düppel gives."""
    s = renamed(s, "simulations", where)
    o = lambda x: {FORMER["simulations.outcomes"].get(k, k): v for k, v in x.items()} if isinstance(x, dict) else x
    if isinstance(s.get("actions"), dict):
        s["actions"] = {a: renamed(x, "simulations.action", f"{where}, {a}") for a, x in s["actions"].items()}
        for x in s["actions"].values():
            if isinstance(x, dict) and "outcomes" in x:
                x["outcomes"] = o(x["outcomes"])
    if isinstance(s.get("fill"), list):
        s["fill"] = [renamed(x, "simulations.fill", f"{where}, fill") for x in s["fill"]]
        for x in s["fill"]:
            if isinstance(x, dict) and isinstance(x.get("outcomes"), dict):
                x["outcomes"] = {a: FORMER["simulations.outcomes"].get(i, i) for a, i in x["outcomes"].items()}
    return s


def returns_renamed(r):
    """What a check returns, under the new words: "done", or "error <code>"."""
    if not isinstance(r, str):
        return r
    for a, n in FORMER["checks.returns"].items():
        if r == a.strip() or (a.endswith(" ") and r.startswith(a)):
            return n + r[len(a):]
    return r


def checks_renamed(e, where="checks"):
    """The checks file under the new names; its scenes are the app's, their names don't change."""
    e = renamed(e, "checks", where)
    if isinstance(e.get("checks"), list):
        e["checks"] = [renamed(x, "checks.check", f"{where}, {x.get('action')}") for x in e["checks"]]
        for x in e["checks"]:
            if "returns" in x:
                x["returns"] = returns_renamed(x["returns"])
    if isinstance(e.get("reads"), list):
        e["reads"] = [renamed(x, "checks.read", where) for x in e["reads"]]
    return e

# The extra outcome an action that acts outside the app gets when the real app is connected; fake-mac.js names it too.
POUR_DE_VRAI = "for real"
# The name of the host page Düppel makes for a window the Swift code composes from several pages (`composedWindow`).
PAGE_FAITE = "duppel-fenetre.html"


class Fiche:
    def __init__(self, chemin):
        self.chemin = os.path.abspath(chemin)
        self.dossier = os.path.dirname(self.chemin)
        d = manifest_renamed(lu(chemin))
        def ici(f):
            # A file of this folder named by its former name (`../methode/faux-mac.js`) is found under its new one.
            c = os.path.normpath(os.path.join(self.dossier, f))
            n = os.path.join(os.path.dirname(c), FORMER["files"].get(os.path.basename(c), os.path.basename(c)))
            return n if not os.path.exists(c) and os.path.exists(n) else c
        # The app is launched from the manifest's folder: its arguments start from there too.
        self.lancer = [ici(d["launch"][0]), *d["launch"][1:]] if d.get("launch") else None
        # `sandbox`: the hidden app is locked in (sandbox.sb), without the person's data, network, or another app to open.
        self.bac = bool(d.get("sandbox"))
        # A window the Swift code composes from several pages, without a page that contains the others: `composedWindow` names them,
        # {pages: {name: file of the interface}, dependsOn: [objects their place depends on, "object?" for its mere presence],
        # title, background}, and Düppel makes the host page (composed.js) from the place of each, which the recording gives. It
        # stands in for the entry.
        ff = d.get("composedWindow")
        self.assemblee = {"title": "", "background": "#ececec", "dependsOn": [], **ff} if isinstance(ff, dict) else None
        self.f_fenetre_faite = ff
        self.interface = ici(d["interface"])
        self.entree = PAGE_FAITE if self.assemblee and not d.get("entry") else d.get("entry")
        self.entree_donnee = bool(d.get("entry"))
        if not self.entree:
            sys.exit("✗ manifest: entry is missing (or composedWindow, for a window the Swift code composes from several pages)")
        # An app that already has its fake Mac keeps it: its files, in order, the last one connecting it to the method (METHODE.md, "An
        # app that already has its own fake Mac"). Its rules, contract and checks may then keep their own form.
        self.faux_mac = [ici(x) for x in d.get("fakeMac", [])]
        # A fake Mac of its own of a common shape, organised by page: the method connects it without an adapter (fake-mac.js, `PAGES`).
        self.pages = d.get("pages")
        if x := [k for k in ("launch", "rules", "checks", "contract") if not d.get(k) and not self.faux_mac]:
            sys.exit(f"✗ manifest: missing {', '.join(x)}")
        self.regles, self.f_essais, self.f_contrat = (ici(d[k]) if d.get(k) else None for k in ("rules", "checks", "contract"))
        # Without a contract, the actions that act outside the app (sending, a microphone) are stated here, {action: what it does for
        # real}: in front of the real app, they stay simulated unless asked. With a contract, `outside` marks them.
        self.f_au_dehors = d.get("outside", {})
        self.releve, self.fenetre = ici(d["recording"]), d.get("window")
        # How to take the real app to each scene, when the recording doesn't say (an app with a fake Mac of its own): {scene:
        # [{action, args}]}, or the file that holds it. Its actions are those the real app understands; the recording, if it has
        # some, comes first.
        c = d.get("paths", {})
        self.f_chemins = ici(c) if isinstance(c, str) else None
        self.chemins = (lu(self.f_chemins) if os.path.isfile(self.f_chemins) else {}) if self.f_chemins else c
        self.contrat = contract_renamed(lu(self.f_contrat)) if self.f_contrat else {"objects": {}, "actions": {}}
        self.essais = checks_renamed(lu(self.f_essais)) if self.f_essais else {"scenes": {}, "ambient": {}, "checks": []}
        # An app without keyed objects or system settings writes neither `reads` nor `ambient`.
        self.essais.setdefault("reads", []); self.essais.setdefault("ambient", {})
        # {setting: {value: {means: …}}}; the first value is the starting one. A language may also be given by its code alone.
        self.declares = {k: ({l: {"language": l} for l in v} if k == "language" and isinstance(v, list) else v) for k, v in d.get("settings", {}).items()}
        # The differences the person wants, which inconsistencies.py no longer reports: {ref: reason}.
        self.voulues = d.get("intended", {})
        self.plein_ecran, self.formes, self.calques = d.get("fullScreen"), d["shapes"], d.get("layers", [])
        # A window besides the main one: the scene of the recording where it is open, and its page (METHODE.md, "An app with several
        # windows"). {scene: {entry: "page.html?id=$id", object, close: {action, args}, from, size, minSize, trafficLights}}: `object`,
        # the contract list that says which are open; "$id", the id field of the one shown; `from`, a scene of the recording
        # whose state this one takes over, when nothing but the window sets them apart.
        self.a_part = d.get("extraWindows", {})
        # The main interface, when it isn't the first window opened (a menu bar app, whose first one is a hidden working page): {}
        # for the entry page, wherever it is among the windows; {open: {action, args}} for a page that only opens on request,
        # through a contract action; false for an app without a main interface, for which M4 only judges the separate windows.
        # Absent: the first window opened.
        self.principale = d.get("main")
        # An app that shows braces on purpose ({who} in a template example): R4 no longer takes them for a forgotten variable.
        self.accolades_voulues = d.get("intendedBraces", False)
        # The interface's link to the core: its name in `messageHandlers`, and, if its messages don't have the method's shape, the
        # file that translates them (`window.LIEN`, see fake-mac.js).
        lien = d.get("link", {})
        self.lien_nom = lien.get("name", "mac")
        self.lien_traduction = ici(lien["adapter"]) if lien.get("adapter") else None
        # An app built with Tauri: its core receives commands, one per object and per action (`commande`). `tauri` is true, or
        # {contract name: command} for those that don't follow the rule.
        self.tauri = {} if d.get("tauri") is True else d.get("tauri")
        # An app built with Electron: one channel per object and per action, under its contract name (`ipcMain.handle`).
        # `electron` is true, or {contract name: channel} for those that have another one; {name: {channel, args: [names]}} for a
        # channel that takes its arguments one by one, in this order, rather than as a single object.
        self.electron = {} if d.get("electron") is True else d.get("electron")
        # Its preload, which the interface test runs as it is in Chromium (link-electron.js): preload.js next to the manifest, or
        # `preload`. Apps without Electron are tested in WebKit, the engine of their web views.
        # The channels a library sets between the page and the app (a log, `__ELECTRON_LOG__`), and not the core: neither the core
        # test nor the interface test judges them; in the interface, the page sends them without anything answering.
        self.hors_coeur = set(d.get("outsideCore", []))
        self.preload = (ici(d["preload"]) if d.get("preload") else os.path.join(self.dossier, "preload.js")) if self.electron is not None else None
        self.moteur = "chromium" if self.electron is not None else "webkit"
        # The paths the app serves to its interface itself (images it makes): the test answers them with a neutral image. A file
        # missing outside these paths is still a fault.
        self.servis = d.get("served", [])
        # Among them, the system symbols, shown as macOS draws them (symbols.py). `sans_symbole`: those the test asked for and
        # nobody has drawn yet.
        self.fautes_symboles, self.sans_symbole = symboles.fautes(d.get("symbols")), set()
        self.symboles = {**d["symbols"], "folder": ici(d["symbols"]["folder"])} if d.get("symbols") and not self.fautes_symboles else None
        # "macos": the app turned on Apple's private setting, and macOS draws the materials it names (materials.py).
        self.matieres, self.fautes_matieres = d.get("materials"), matieres.fautes(d.get("materials"))
        # What needs the outside world, or what the core doesn't do yet: its outcomes, its made-up data ("Simulating the outside
        # world" in METHODE.md). `contrat_du_coeur`: the contract without what only the simulations know.
        self.relie = False
        self.f_simulations = ici(d["simulations"]) if d.get("simulations") else None
        s = simulations_renamed(lu(self.f_simulations)) if self.f_simulations else {}
        self.simulations = {"start": s.get("start", {}), "actions": s.get("actions", {}), "fill": s.get("fill", [])}
        self.regles_simulees = os.path.normpath(os.path.join(os.path.dirname(self.f_simulations), s["rules"])) if s.get("rules") else None
        self.contrat_du_coeur = self.contrat
        ajout = contract_renamed(s.get("contract", {}), "simulations, contract")
        self.contrat = {k: {**self.contrat[k], **ajout[k]} for k in ("objects", "actions")}
        # What a change involves (plan.py): the paths compiled into the app, the interface's sources if it is built elsewhere,
        # the files with no effect on the app; how the open app picks up a change to its interface; the duration of a rebuild,
        # only if it was measured.
        self.portee = {"inApp": None, "duration": None, **d.get("scope", {})}
        for k in ("core", "interface", "noEffect"):
            self.portee[k] = [ici(x) for x in self.portee.get(k, [])]
        if x := self.incoherences():
            sys.exit("\n".join("✗ " + l for l in x))

    def incoherences(self):
        """Do the contract and the checks hold together, before running anything?"""
        l, C, E = list(dict.fromkeys(TWICE)), self.contrat, self.essais
        for p, vs in self.declares.items():
            if vs is False and p in CONNUS:
                continue
            if p == "size":
                l.append("manifest, settings: sizes are declared in shapes")
            elif not isinstance(vs, dict) or not vs or not all(isinstance(m, dict) for m in vs.values()):
                l.append(f"manifest, settings: \"{p}\" needs {{value: {{means: …}}}} (language accepts a list of codes)")
            else:
                l += [f"manifest, settings, {p}, {v}: \"{m}\" isn't a means ({', '.join(MOYENS)})" for v, ms in vs.items() for m in ms if m not in MOYENS]
                l += [f"manifest, settings, {p}, {v}: {ms['script']} is missing" for v, ms in vs.items() if "script" in ms and not os.path.isfile(self.script(ms))]
        l += self.fautes_symboles + self.fautes_matieres
        l += [f"manifest: the fake Mac is missing, {f}" for f in self.faux_mac if not os.path.isfile(f)]
        if self.f_chemins and not os.path.isfile(self.f_chemins):
            l.append(f"manifest, paths: {self.f_chemins} is missing")
        elif not isinstance(self.chemins, dict) or not all(isinstance(c, list) and all(isinstance(a, dict) and "action" in a for a in c) for c in self.chemins.values()):
            l.append("manifest, paths: {scene: [{action, args}]}, or the file that holds it")
        if not isinstance(self.voulues, dict) or not all(isinstance(r, str) and r.strip() for r in self.voulues.values()):
            l.append("manifest, intended: {ref: reason}, and each intended difference gives its reason")
        if not isinstance(self.f_au_dehors, dict) or not all(isinstance(p, str) and p.strip() for p in self.f_au_dehors.values()):
            l.append("manifest, outside: {action: what it does for real}, one sentence per action")
        elif self.f_au_dehors and self.f_contrat:
            l.append("manifest, outside: with a contract, an action that acts outside the app is marked by outside in the contract")
        l += self.fautes_assemblee() + self.fautes_a_part() + self.fautes_principale()
        P = self.pages
        if P is not None and (not self.faux_mac or not isinstance(P, dict) or P.get("names", "page/object") not in ("page/object", "object")
                              or not isinstance(P.get("shown", ""), str)):
            l.append("manifest, pages: with fakeMac, {names: \"page/object\" or \"object\", shown: \"object\" or \"object.field\"}")
        if self.faux_mac and not self.f_contrat:
            return l + ["manifest: layers need a contract"] * bool(self.calques)
        if next(iter(E["scenes"].values()), None):
            l.append("checks: the first scene is the app's start, so it has no action")
        l += [f"manifest: \"{c}\" in served must start with / and name a folder, not the root" for c in self.servis
              if not c.startswith("/") or not c.strip("/")]
        P = self.portee
        if P["inApp"] not in (None, "reload", "relaunch", "rebuild"):
            l.append("manifest, scope: inApp is reload, relaunch or rebuild; leave it out if you don't know")
        if P["duration"] is not None and not (isinstance(P["duration"], dict) and P["duration"].get("seconds") and P["duration"].get("measured")):
            l.append("manifest, scope: duration needs seconds and measured (on which machine, when); no measurement, no duration")
        if self.lien_traduction and not os.path.isfile(self.lien_traduction):
            l.append(f"manifest: the link adapter is missing, {self.lien_traduction}")
        feux = (self.fenetre or {}).get("trafficLights")
        if feux is not None and not (isinstance(feux, list) and len(feux) == 4 and all(isinstance(x, (int, float)) for x in feux)):
            l.append("manifest: window.trafficLights is the traffic lights' rectangle, four numbers [left, top, right, bottom], as in the recording")
        if self.preload and not os.path.isfile(self.preload):
            l.append(f"manifest: the Electron preload is missing, {self.preload} (`preload` in the manifest if it is elsewhere)")
        if self.preload and self.lien_traduction:
            l.append("manifest: an Electron app has its link taken from its preload; link.adapter is no use there")
        l += [f"manifest: the layer \"{o}\" must be a contract object, empty when it is closed" for o in self.calques if not C["objects"].get(o, {}).get("nullable")]
        S = self.simulations
        l += [f"simulations: the object \"{o}\" of start isn't in the contract" for o in S["start"] if o not in C["objects"]]
        for a, s in S["actions"].items():
            if a not in C["actions"]:
                l.append(f"simulations: \"{a}\" isn't in the contract")
            if not s.get("imitates") or not s.get("outcomes"):
                l.append(f"simulations, {a}: imitates (what the action would do for real) and outcomes ({{name: sentence}}, the first is the default) are needed")
        for r in S["fill"]:
            if not r.get("name") or not r.get("fields"):
                l.append("simulations, fill: each set needs name and fields")
            l += [f"simulations, fill \"{r.get('name')}\": {a} has no outcome \"{i}\"" for a, i in r.get("outcomes", {}).items()
                  if i not in S["actions"].get(a, {}).get("outcomes", {})]
        for o, c in C["objects"].items():
            if ("fields" in c) == ("value" in c):
                l.append(f"contract, {o}: an object has its fields or is only a value (value), one of the two")
            l += [f"contract, {o}{'.' + k if k else ''}: {x}" for k, t in ([(None, c["value"])] if "value" in c else list(c.get("fields", {}).items()))
                  if (x := faute_de_type(t))]
        for a, c in C["actions"].items():
            l += [f"contract, {a}: changes \"{o}\", which isn't an object" for o in c["changes"] if o not in C["objects"]]
        suites = [*E["scenes"].values(), E["checks"]]
        for e in [x for s in suites for x in s]:
            if e["action"] not in C["actions"]:
                l.append(f"checks: \"{e['action']}\" isn't in the contract")
            elif x := [a for a in e.get("args", {}) if a not in C["actions"][e["action"]].get("args", {})]:
                l.append(f"checks, {e['action']}: argument outside the contract, {', '.join(x)}")
        l += [f"checks: the scene \"{e['scene']}\" doesn't exist" for e in E["checks"] if e["scene"] not in E["scenes"]]
        return l

    def fautes_assemblee(self):
        ff, A = self.f_fenetre_faite, self.assemblee
        if ff is None:
            return []
        if not A or not isinstance(A.get("pages"), dict) or not A["pages"] or not isinstance(A["dependsOn"], list):
            return ["manifest, composedWindow: {pages: {name: file}, dependsOn: [objects the pages' place depends on]}"]
        l = ["manifest: entry or composedWindow, not both; with composedWindow, the host page is made"] * self.entree_donnee
        l += [f"manifest, composedWindow, {n}: {x} is missing from the interface" for n, x in A["pages"].items()
              if not os.path.isfile(os.path.join(self.interface, str(x).split("?")[0]))]
        l += [f"manifest, composedWindow, dependsOn: \"{o}\" isn't a contract object" for o in A["dependsOn"]
              if self.f_contrat and str(o).removesuffix("?") not in self.contrat["objects"]]
        return l

    def fautes_a_part(self):
        if not isinstance(self.a_part, dict) or not all(isinstance(x, dict) and isinstance(x.get("entry"), str) for x in self.a_part.values()):
            return ["manifest, extraWindows: {scene: {entry: page, object, close, from, size, minSize, trafficLights}}"]
        l = []
        for lieu, x in self.a_part.items():
            ou = f"manifest, extraWindows, {lieu}: "
            if not os.path.isfile(os.path.join(self.interface, x["entry"].split("?")[0])):
                l.append(ou + f"{x['entry'].split('?')[0]} is missing from the interface")
            if inconnus := set(x) - {"entry", "object", "close", "from", "size", "minSize", "trafficLights"}:
                l.append(ou + f"\"{', '.join(sorted(inconnus))}\" isn't known")
            if "$" in x["entry"] + json.dumps(x.get("close", {})) and not x.get("object"):
                l.append(ou + "\"$\" takes a field of the window from a contract list, which object must name")
            if self.f_contrat:
                if x.get("object") and not self.contrat["objects"].get(str(x["object"]).rpartition("/")[2], {}).get("list"):
                    l.append(ou + f"object, \"{x['object']}\" isn't a contract list")
                if x.get("close") and x["close"].get("action") not in self.contrat["actions"]:
                    l.append(ou + f"close, \"{x['close'].get('action')}\" isn't in the contract")
            if self.f_essais and not x.get("from") and lieu not in self.essais["scenes"]:
                l.append(ou + "this scene doesn't exist in the checks")
        return l

    def fautes_principale(self):
        P, forme = self.principale, "manifest, main: {} (the entry page, wherever it is), {open: {action, args}}, or false"
        if P is None or P is False:
            return []
        if not isinstance(P, dict) or set(P) - {"open"}:
            return [forme]
        o = P.get("open")
        if o is None:
            return []
        if not isinstance(o, dict) or not isinstance(o.get("action"), str) or not isinstance(o.get("args", {}), dict):
            return [forme]
        if self.f_contrat and o["action"] not in self.contrat["actions"]:
            return [f"manifest, main, open: \"{o['action']}\" isn't in the contract"]
        return []

    def page_principale(self):
        """The main interface's page, without what follows \"?\"; None: the first window opened, whichever it is."""
        return None if self.principale is None or self.principale is False else self.entree.split("?")[0]

    def fenetre_de(self, lieu):
        """The window a scene shows: {trafficLights, minSize}, and {size} for a separate window, as it opens."""
        r = self.releve_lu()
        x = self.a_part.get(lieu)
        if not x:
            return r["window"]
        f = {**r["window"], **r.get("extraWindows", {}).get(lieu, {}), **{k: x[k] for k in ("size", "minSize", "trafficLights") if k in x}}
        if "size" not in f:
            sys.exit(f"✗ \"{lieu}\" opens in its own window, and neither the recording nor the manifest gives its size: mac_side.py --record, or size and minSize in extraWindows")
        return f

    def canaux(self):
        """{channel: {"objet": name} or {"action": name}}: what an Electron page asks for, in the contract's words."""
        C, p = self.contrat, lambda n: {"args": self.positions(n)} if self.positions(n) is not None else {}
        return {**{self.commande(a): {"action": a, **p(a)} for a in C["actions"]}, **{self.commande(o): {"objet": o, **p(o)} for o in C["objects"]}}

    def positions(self, nom):
        """The argument names of an Electron channel that takes them one by one, in their order; None if it takes them as one object."""
        x = (self.electron or {}).get(nom)
        return x.get("args") if isinstance(x, dict) else None

    def en_positions(self, nom, args):
        """The contract's arguments, as the channel takes them: an object, or a list in the manifest's order."""
        p = self.positions(nom)
        return args if p is None else [(args or {}).get(k) for k in p]

    def du_canal(self, nom, args):
        """What a page passed to the channel, given back the contract's names: the reverse of `en_positions`. A single argument is written alone."""
        p = self.positions(nom)
        if p is None:
            return args or {}
        l = args if len(p) > 1 and isinstance(args, list) else [args]
        return {k: v for k, v in zip(p, l) if v is not None}

    def commande(self, nom):
        """The Tauri command of an object or an action: "task.openDetached" is task_open_detached. For Electron, the channel keeps
        the contract's name."""
        if self.electron is not None:
            x = self.electron.get(nom)
            return (x.get("channel") or nom) if isinstance(x, dict) else (x or nom)
        return self.tauri.get(nom) or re.sub("[A-Z]", lambda c: "_" + c[0].lower(), nom.replace(".", "_"))

    def page_de(self, lieu, monde=None):
        """The page a scene shows: the entry one, or that of its separate window, with what gives its subject.
        `monde`: the app's objects in this scene; without it, those of the recording."""
        x = self.a_part.get(lieu)
        if not x:
            return ""
        page, _, q = x["entry"].partition("?")
        if x.get("object") and not (ouvertes := dans(monde or self.releve_lu()["scenes"][lieu], x["object"])):
            sys.exit(f"✗ \"{lieu}\": {x['object']} names no open window there")
        l = [c.partition("=") for c in q.split("&") if c]
        return page + "".join("&?"[i == 0] + f"{k}={quote(str(valeurs(v, ouvertes[0]) if v.startswith('$') else v), safe='%')}" for i, (k, _, v) in enumerate(l))

    def fautes_places(self, r):
        """Does the recording give the place of a composed window's pages? A page it places that the manifest doesn't name, or a
        window shape of the manifest it never recorded, is a fault: another window than the real one would be tested."""
        if not self.assemblee:
            return []
        P = r.get("placements")
        if not isinstance(P, list) or not P:
            return ["the recording doesn't give the place of the window's pages: run mac_side.py with --record, on a Mac"]
        l = sorted({f"recording, placements: the page \"{p.get('page')}\" isn't in composedWindow" for x in P for p in x.get("pages", [])
                    if p.get("page") not in self.assemblee["pages"]})
        l += sorted({f"recording, placements: the scene \"{x.get('scene')}\" isn't in the recording" for x in P if x.get("scene") not in r["scenes"]})
        for nom, forme in self.formes.items():
            t, plein = r["window"]["minSize"] if forme["size"] == "min" else forme["size"], bool(forme.get("fullScreen"))
            if not any(list(x.get("size", [])) == list(t) and bool(x.get("fullScreen")) == plein for x in P):
                l.append(f"recording, placements: the window shape \"{nom}\" ({t[0]}×{t[1]}{', full screen' if plein else ''}) wasn't recorded")
        return l

    def au_dehors(self, coeur=False):
        """The actions that act outside the app, {action: what it does for real}: `outside` in the contract, or in the manifest without one.
        `coeur`: only those the real app knows, without those that only exist simulated."""
        C = self.contrat_du_coeur if coeur else self.contrat
        return {**{a: c["outside"] for a, c in C["actions"].items() if c.get("outside")}, **self.f_au_dehors}

    def relier(self):
        """In front of the real app: an action that acts outside the app only does so if chosen."""
        self.relie = True
        for a, mac in self.au_dehors(coeur=True).items():
            s = self.simulations["actions"].setdefault(a, {"imitates": f"\"{a}\"", "outcomes": {"no effect": "Nothing happens."}})
            s["outcomes"][POUR_DE_VRAI] = f"The real app does it: {mac}."

    def sans_garde(self):
        """Connected without a contract, `sandbox` or `outside`, nothing holds back an action that acts outside the app: to say, without blocking."""
        if not (self.f_contrat or self.bac or self.f_au_dehors):
            return ("no contract, sandbox or outside in the manifest: nothing says which actions act outside the app, they all go to"
                    " the real app (an email gets sent, the microphone opens)")

    def script(self, moyens):
        return os.path.normpath(os.path.join(self.dossier, moyens["script"]))

    def depart(self):
        """The declared settings, each at its first value: what every test sees."""
        return {p: next(iter(vs)) for p, vs in self.declares.items() if vs}

    def textes(self):
        """The interface files where a browser setting can be read."""
        for d, _, l in os.walk(self.interface):
            for x in (x for x in l if x.endswith((".css", ".js", ".mjs", ".html", ".htm"))):
                with open(os.path.join(d, x), encoding="utf-8", errors="replace") as f:
                    yield f.read()

    def parametres(self):
        """Every setting: those the app declares, and the known ones its interface takes into account."""
        t = "\n".join(self.textes())
        r = {p: vs for p, vs in self.declares.items() if vs}
        return {**r, **{p: vs for p, (mot, vs) in CONNUS.items() if p not in self.declares and re.search(mot, t)}}

    def moyens(self, reglage):
        """Everything to set for this setting, {setting: value}, grouped by means."""
        r = {"url": {}, "storage": {}, "set": {}, "scripts": []}
        for p, v in settings_renamed(reglage).items():
            for m, x in (self.declares.get(p) or CONNUS[p][1])[v].items():
                if m == "script":
                    r["scripts"].append(self.script({"script": x}))
                elif isinstance(x, dict):
                    r[m].update(x)
                else:
                    r[m] = x
        return r

    def regles_lues(self):
        """The fake Mac's rules, the simulations' ones after them, and their declaration."""
        l = [b"window.SIMULATIONS = " + json.dumps(self.simulations, ensure_ascii=False).encode() + b";"]
        for f in (self.regles, self.regles_simulees):
            if f:
                with open(f, "rb") as d:
                    l.append(d.read())
                # A rules file sets `window.RULES`, or `window.REGLES`, its former name: both are the same table.
                l.append(b"window.RULES ??= window.REGLES; window.REGLES ??= window.RULES;")
        return b"\n".join(l)

    def fichiers_simules(self):
        return [f for f in (self.f_simulations, self.regles_simulees) if f]

    def releve_lu(self):
        if not os.path.exists(self.releve):
            sys.exit("✗ no recording yet: run mac_side.py with --record, on a Mac")
        r = recording_renamed(lu(self.releve))
        r.setdefault("start", next(iter(r["scenes"])))
        for lieu, x in self.a_part.items():
            if (d := x.get("from")) and d not in r["scenes"]:
                sys.exit(f"✗ manifest, extraWindows, {lieu}: from, \"{d}\" isn't in the recording")
            if d:
                r["scenes"][lieu] = r["scenes"][d]
                if d in r.get("paths", {}):
                    r["paths"][lieu] = r["paths"][d]
        # The manifest comes before the recording, measurement by measurement: a recording taken off a Mac has neither traffic lights nor minimum size.
        if self.fenetre:
            r["window"] = {**r.get("window", {}), **self.fenetre}
        if "window" not in r:
            sys.exit("✗ neither the recording nor the manifest gives the window: window, with trafficLights and minSize")
        if x := [k for k in ("trafficLights", "minSize") if r["window"].get(k) is None]:
            sys.exit(f"✗ the recording doesn't give {' or '.join(x)}: taken off a Mac, it doesn't measure them; mac_side.py --record on a Mac, or window in the manifest")
        if x := self.fautes_places(r):
            sys.exit("\n".join("✗ " + t for t in x))
        return r

    def contrat_exige(self, quoi):
        """For a tool that judges the contract: an app with a fake Mac of its own judges it through its own checks."""
        if not (self.f_contrat and self.f_essais and self.regles and self.lancer):
            sys.exit(f"✗ {quoi}: this app has its own fake Mac and its own checks, its manifest doesn't give launch, contract, checks and rules")


def du_type(t, v):
    """Is the value of this type? Several types are separated by "|" ("string|number|boolean"): a setting, for instance, doesn't
    have just one. A boolean is never a number."""
    return any(isinstance(v, TYPES[x]) and not (isinstance(v, bool) and x != "boolean") for x in type_renamed(t).rstrip("?").split("|"))


def faute_de_type(t):
    """What is wrong with a type written in the contract, or None."""
    x = [n for n in type_renamed(t).rstrip("?").split("|") if n not in TYPES] if isinstance(t, str) else [t]
    return f"\"{t}\" isn't a type ({', '.join(TYPES)}, separated by | if there are several, ? at the end if it may be missing)" if x else None


def ecarts_de_type(champs, valeur, ou):
    """The differences between a JSON object and the declared fields. \"?\" at the end of a type: the value may be missing or null."""
    if not isinstance(valeur, dict):
        return [f"{ou}: an object was expected"]
    l = [f"{ou}.{k}: outside the contract" for k in valeur if k not in champs]
    for k, t in champs.items():
        v = valeur.get(k)
        if v is None:
            if not t.endswith("?"):
                l.append(f"{ou}.{k}: missing")
        elif not du_type(t, v):
            l.append(f"{ou}.{k}: \"{t}\" expected, got {json.dumps(v, ensure_ascii=False)[:40]}")
    return l


def ecarts_de_valeur(t, v, ou):
    """An object that is only a value (a string, a number, a boolean): `value` in the contract, instead of `fields`."""
    return [] if du_type(t, v) else [f"{ou}: \"{t}\" expected, got {json.dumps(v, ensure_ascii=False)[:40]}"]


def ecarts_objet(contrat, nom, valeur):
    c = contrat["objects"].get(nom)
    if c is None:
        return [f"\"{nom}\" isn't a contract object"]
    if valeur is None:
        return [] if c.get("nullable") or c.get("value", "").endswith("?") else [f"{nom}: empty, though the contract doesn't allow it"]
    juge = (lambda v: ecarts_de_valeur(c["value"], v, nom)) if "value" in c else (lambda v: ecarts_de_type(c["fields"], v, nom))
    if c.get("list"):
        if not isinstance(valeur, list):
            return [f"{nom}: a list was expected"]
        return sorted({x for v in valeur for x in juge(v)})
    return juge(valeur)


def ecarts_message(contrat, m):
    """What an interface message has that goes against the contract."""
    if not isinstance(m, dict):
        return [f"unknown message: {json.dumps(m, ensure_ascii=False)[:80]}"]
    if m.get("geste") == "oublier":
        return []
    if not contrat["objects"] and not contrat["actions"]:
        return []  # An app with a fake Mac of its own, whose contract has another shape: nothing to compare with, and the test says so.
    if m.get("geste") == "faire":
        nom, genre, donnes, cle = m.get("action"), "actions", m.get("args") or {}, "args"
    elif m.get("geste") in ("lire", "suivre"):
        nom, genre, donnes, cle = m.get("objet"), "objects", m.get("params") or {}, "params"
    else:
        return [f"unknown message: {json.dumps(m, ensure_ascii=False)[:80]}"]
    c = contrat[genre].get(nom)
    if c is None:
        return [f"\"{nom}\" isn't in the contract"]
    return ecarts_de_type(c.get(cle, {}), donnes, nom)


def dans(monde, objet):
    """An object's value in a world. "page/object": an object stored under a page; it is looked up under this whole name, then by
    this path, then by its last piece, if the world is flat (the one mac_side.py reads, with the contract's names)."""
    if objet in monde:
        return monde[objet]
    v = monde
    for c in objet.split("/"):
        v = v.get(c) if isinstance(v, dict) else None
    return v if v is not None or "/" not in objet else monde.get(objet.rpartition("/")[2])


def valeurs(v, monde):
    """\"$tasks.0.id\": a value taken from what the app has just answered, never copied by hand into a check."""
    if isinstance(v, dict):
        return {k: valeurs(x, monde) for k, x in v.items()}
    if isinstance(v, list):
        return [valeurs(x, monde) for x in v]
    if not (isinstance(v, str) and v.startswith("$")):
        return v
    for c in v[1:].split("."):
        if not isinstance(monde, (list, dict)):
            raise KeyError(v)
        monde = monde[int(c)] if isinstance(monde, list) else monde[c]
    return monde


def depliees(params, monde):
    """\"$tasks.*.list\" in a read: one read per item of the list."""
    for k, v in params.items():
        if isinstance(v, str) and (m := re.match(r"^\$(.+?)\.\*(.*)$", v)):
            n = len(valeurs("$" + m[1], monde))
            return [x for i in range(n) for x in depliees({**params, k: f"${m[1]}.{i}{m[2]}"}, monde)]
    return [valeurs(params, monde)]


def options(aide):
    """The manifest, the words given and the options; the help if the manifest is missing."""
    mots = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not mots or "--help" in sys.argv:
        sys.exit(aide)
    return Fiche(mots[0]), mots[1:], {a for a in sys.argv[1:] if a.startswith("--")}
