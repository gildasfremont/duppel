#!/usr/bin/env python3
"""The "Mac" half: the contract checked on the real app, hidden. To run on a Mac; a Tauri or Electron app can also be tested
on Linux (`xvfb-run -a`), without the measurements the machine doesn't give (`nonMesures`).

    python3 methode/mac_side.py <app.json>              check
    python3 methode/mac_side.py <app.json> --record    check, then rewrite the recording and the expected effect of each check
    python3 methode/mac_side.py <app.json> --mutate    one deliberate break per rule: each one must be caught
    python3 methode/mac_side.py <app.json> --photos=<folder>
                                                        check, and photograph the hidden window at each scene and each
                                                        window shape (a window the Swift code composes, composedWindow)

  M1. each object returns what the contract declares: its fields and their types, or its single value and its type;
  M2. each check returns what it announces and changes exactly the announced objects, which the contract allows to change;
  M3. the recording is up to date: the app answers today what it contains, and, for a window the Swift code composes, puts
      each page where the recording says;
  M4. the real interface, in the real hidden window, reaches the core, every nested page included, and tells it nothing
      foreign to the contract; every separate window (extraWindows) too, and the app opened as many as the core says. The interface
      is the first window opened, or the entry page if the manifest says `main` (opened by an action of the contract if
      it only opens on request); `main: false`, an app without a main interface: M4 only judges the separate windows;
  M5. nothing comes on screen: no visible window, no focus taken.

An empty interface on a machine that displays no page (a sandbox) isn't an M4 fault: a control page, with nothing of the app,
tells them apart, and the output says "machine" and which way to go."""
import json, os, sys, time, urllib.parse

from manifest import dans, depliees, ecarts_message, ecarts_objet, options, valeurs
from link import Mac, Refus

REGLES = ("M1", "M2", "M3", "M4", "M5")


def monde(f, mac):
    """Every object read without a key, at this moment."""
    return {o: mac.lire(o) for o, c in f.contrat["objects"].items() if not c.get("params")}


def aller(f, mac, lieu, chemin=None):
    mac.neuf()
    for a in f.essais["scenes"][lieu]:
        args = valeurs(a.get("args", {}), monde(f, mac))
        mac.faire(a["action"], args)
        if chemin is not None:
            chemin.append({"action": a["action"], "args": args})
    return monde(f, mac)


def formes(f, mini):
    """The manifest's sizes, once each: (size, full screen)."""
    l = [(list(mini if x["size"] == "min" else x["size"]), bool(x.get("fullScreen"))) for x in f.formes.values()]
    return [x for i, x in enumerate(l) if x not in l[:i]]


def places(f, mac, lieu, mini, photos=None):
    """Where the Swift code puts each page in this scene, at each window shape: recorded on the real hidden window, in the
    format composed.js expects. A page's name comes from its address, relative to the files of composedWindow; its subject,
    from ?sujet=. z: 0 for a page that covers none, otherwise one more than the highest of those it covers."""
    noms = {os.path.realpath(os.path.join(f.interface, x.split("?")[0])): n for n, x in f.assemblee["pages"].items()}
    l = []
    for taille, plein in formes(f, mini):
        photo = photos and os.path.join(photos, f"{lieu}-{taille[0]}x{taille[1]}{'-plein' if plein else ''}.png".replace(" ", "-"))
        d, pages = mac.places(taille, plein, photo), []
        for v in d["vues"]:
            u = urllib.parse.urlparse(v["url"])
            chemin = os.path.realpath(urllib.parse.unquote(u.path))
            p = {"page": noms.get(chemin, os.path.basename(chemin)), "cadre": v["cadre"], "visible": v["visible"]}
            if s := urllib.parse.parse_qs(u.query).get("sujet"):
                p["sujet"] = s[0]
            x, y, w, h = p["cadre"]
            dessous = [q["z"] for q in pages if min(x + w, q["cadre"][0] + q["cadre"][2]) > max(x, q["cadre"][0])
                       and min(y + h, q["cadre"][1] + q["cadre"][3]) > max(y, q["cadre"][1])]
            p["z"] = max(dessous) + 1 if dessous else 0
            pages.append(p)
        l.append({"scene": lieu, "size": taille, "fullScreen": plein, "pages": pages, **({"photo": d["photo"]} if photos else {})})
    return l


def fige(f, m):
    """What depends on this machine (disk space…) goes into the recording with an example value."""
    return {o: f.essais["ambient"].get(o, v) for o, v in m.items()}


def attendre(voir, bon, au_plus=10):
    """Look until it is right: an expected effect, never a delay assumed to be long enough."""
    fin = time.monotonic() + au_plus
    while not bon(d := voir()) and time.monotonic() < fin:
        time.sleep(0.05)
    return d


def ouvertes(f, monde):
    """How many separate windows the core says are open."""
    return sum(len(dans(monde, o) or []) for o in {x["object"] for x in f.a_part.values() if x.get("object")})


def est_principale(f, x):
    """Does this window show the main interface the manifest names (`main`)?"""
    return (x.get("adresse") or "").split("?")[0] == f.page_principale()


def interface_principale(f, mac):
    """What the main interface shows: the first window opened, or, if the manifest says `main`, the one with its entry
    page, among all of them. None: it isn't open."""
    i = mac.dit("interface")
    if f.page_principale() is None:
        return i
    return next((x for x in [i, *mac.dit("apart")["fenetres"]] if est_principale(f, x)), None)


def a_part_ouvertes(f, fenetres):
    """The windows the app opened besides the main one. If the manifest says `main`, only those showing a page of extraWindows
    count: a hidden working page isn't a separate window."""
    if f.page_principale() is None and f.principale is not False:
        return fenetres
    pages = {x["entry"].split("?")[0] for x in f.a_part.values()}
    return [x for x in fenetres if (x.get("adresse") or "").split("?")[0] in pages]


def deja(f):
    """The previous recording, if there is one. The first one, taken off a Mac, leaves empty the measurements the machine doesn't take."""
    return f.releve_lu() if os.path.exists(f.releve) else {}


# A window's measurements: the bench's word, and the recording's.
MESURES = {"feux": "trafficLights", "taille": "size", "tailleMin": "minSize"}


def mesurer(w, cles, ancien, non):
    """A window's measurements, under the recording's names. Those the machine can't take (`nonMesures`: the traffic lights and
    the minimum size, off a Mac) are taken from the recording, and named in `non`: nothing made up, nothing judged."""
    for k in w.get("nonMesures", []):
        non.add(MESURES[k])
    return {MESURES[k]: (ancien() or {}).get(MESURES[k]) if k in w.get("nonMesures", []) else w[k] for k in cles}


def fenetre_a_part(f, mac, lieu, monde, casse, non=None):
    """This scene's separate window, hidden: its measurements, and what is wrong with it (M4)."""
    if (o := f.a_part[lieu].get("object")) and not dans(monde, o):
        return None, [f"scene {lieu}: {o} names no open window there"]
    page = f.page_de(lieu, monde)
    vue = lambda d: next((x for x in d["fenetres"] if x["adresse"] == page), None)
    w = vue(attendre(lambda: mac.dit("apart"), lambda d: (x := vue(d)) and x["texte"].strip() and x["messages"]))
    if casse == "M4" and w:
        w = {**w, "texte": ""}
    if not w:
        return None, [f"scene {lieu}: the app didn't open a window on {page}"]
    l = [f"scene {lieu}: the separate window stayed empty"] * (not w["texte"].strip())
    l += [f"scene {lieu}: the separate window asked nothing of the core"] * (not w["messages"])
    ancien = lambda: (deja(f).get("extraWindows") or {}).get(lieu)
    return mesurer(w, ("feux", "taille", "tailleMin"), ancien, non if non is not None else set()), l + [x for m in w["messages"] for x in ecarts_message(f.contrat, m)]


def passage(f, casse=None, photos=None):
    """Play everything once. Returns the recording, the effect of each check, and the faults [(rule, text)].
    `photos`: a folder to photograph the hidden window into, at each scene and each window shape (composedWindow only)."""
    C, E, fautes, effets = f.contrat, f.essais, [], []
    faute = lambda r, t: (r, t) in fautes or fautes.append((r, t))
    mac = Mac(f, casse)
    try:
        releve = {"time": E["time"], "start": next(iter(E["scenes"])), "scenes": {}, "paths": {}, "reads": {}, "after": []}
        # A window the Swift code composes: the place of each page, in each scene and each window shape, goes into the recording.
        mini = mac.dit("fenetre")["tailleMin"] if f.assemblee else None
        if f.assemblee:
            releve["placements"] = []
        if f.a_part:
            releve["extraWindows"] = {}
        a_part, non = [], set()

        def compter(ou, m):
            if f.a_part and (n := len(a_part_ouvertes(f, mac.dit("apart")["fenetres"]))) != ouvertes(f, m):
                faute("M4", f"{ou}: the core says {ouvertes(f, m)} separate window(s), the app has {n}")
        for lieu in E["scenes"]:
            try:
                vrai = aller(f, mac, lieu, chemin := [])
            except (Refus, KeyError, IndexError) as x:
                faute("M2", f"scene {lieu}: unreachable ({x})")
                continue
            releve["scenes"][lieu], releve["paths"][lieu] = fige(f, vrai), chemin
            if f.assemblee:
                releve["placements"] += places(f, mac, lieu, mini, photos)
            compter(f"scene {lieu}", vrai)
            if lieu in f.a_part:
                mesures, reproches = fenetre_a_part(f, mac, lieu, vrai, casse, non)
                releve["extraWindows"][lieu] = mesures
                a_part += reproches
            for o, v in vrai.items():
                for x in ecarts_objet(C, o, v):
                    faute("M1", x)
            for l in E["reads"]:
                if l["scene"] == lieu:
                    for p in depliees(l["params"], vrai):
                        try:
                            v = mac.lire(l["object"], p)
                        except Refus as x:
                            faute("M1", f"{l['object']} {p}: error {x}")
                            continue
                        for x in ecarts_objet(C, l["object"], v):
                            faute("M1", x)
                        if {"params": p, "value": v} not in releve["reads"].setdefault(l["object"], []):
                            releve["reads"][l["object"]].append({"params": p, "value": v})
        for e in E["checks"]:
            try:
                avant = aller(f, mac, e["scene"])
            except (Refus, KeyError, IndexError) as x:
                effets.append({"returns": f"scene unreachable ({x})", "changes": []})
                releve["after"].append({})
                continue
            try:
                mac.faire(e["action"], valeurs(e.get("args", {}), avant))
                rend = "done"
            except Refus as x:
                rend = f"error {x}"
            except (KeyError, IndexError) as x:
                rend = f"argument not found ({x})"
            apres, permis = monde(f, mac), C["actions"][e["action"]]
            compter(f"{e['action']} ({e['scene']})", apres)
            change = sorted(o for o in apres if o not in E["ambient"] and apres[o] != avant[o])
            effets.append({"returns": rend, "changes": change})
            releve["after"].append({o: apres[o] for o in change})
            if x := [o for o in change if o not in permis["changes"]]:
                faute("M2", f"{e['action']} ({e['scene']}) changes {', '.join(x)}, which the contract doesn't announce")
            if rend.startswith("error ") and rend[6:] not in permis.get("errors", []):
                faute("M2", f"{e['action']} ({e['scene']}): {rend}, which the contract doesn't announce")
        mac.neuf()
        # A main interface that only opens on request (manifest, main): the contract action that opens it.
        page, ouvrir = f.page_principale(), (f.principale or {}).get("open")
        if ouvrir:
            try:
                mac.faire(ouvrir["action"], valeurs(ouvrir.get("args", {}), monde(f, mac)))
            except (Refus, KeyError, IndexError) as x:
                faute("M4", f"the main interface ({page}) doesn't open: {ouvrir['action']}, {x}")
        w = mac.dit("fenetre")
        # The main window's measurements; opened after the first one, they are those of its own window. Without a main
        # interface, there is nothing to measure.
        vue = page and next((x for x in mac.dit("apart")["fenetres"] if est_principale(f, x)), None)
        releve["window"] = {} if f.principale is False else mesurer(vue or w, ("feux", "tailleMin"), lambda: deja(f).get("window"), non)
        if non:
            print(f"· {', '.join(sorted(non))}: not measured on this machine, taken from the recording; M3 doesn't judge them here, a Mac does")
        if casse == "M5":
            w["visibles"] = 1
        # `vues`: even if gone since, a window that came on screen counts. An older bench doesn't report it.
        if w["visibles"] or w["devant"] or w.get("vues"):
            faute("M5", f"the app came on screen: {w['visibles']} visible window(s), frontmost: {'yes' if w['devant'] else 'no'}"
                  + "".join(f"; seen during the test: {x}" for x in w.get("vues", [])))
        # Did the interface draw itself with what the core answered?
        # An interface made of several pages is only drawn if each nested page talked to the core and shows its answers.
        # Without a main interface (manifest, main: false), M4 only judges the separate windows.
        absente = {"texte": "", "messages": [], "absente": True}
        i = None if f.principale is False else attendre(
            lambda: interface_principale(f, mac) or absente, lambda d: d["texte"].strip() and d["messages"]
            and len(d.get("cadres", [])) >= d.get("emboitees", 0) and all(t.strip() for t in d.get("cadres", [])))
        if casse == "M4" and i:
            i = {"texte": "", "messages": []}
        # A silent interface on a machine that displays no page (a sandbox) doesn't accuse the app. A machine that displays no
        # page proves nothing against a separate window either.
        juge = True
        if (i and not (i["messages"] and i["texte"].strip())) or (i is None and a_part):
            t = attendre(lambda: mac.dit("temoin"), lambda d: d["texte"].strip() == d["attendu"] or d["etat"] != "en chargement")
            if t["texte"].strip() != t["attendu"]:
                faute("machine", "this machine displays no page: the control page, with nothing of the app, stayed empty"
                      + f" ({t['etat']})" + ". M4 isn't judged, the app isn't at fault."
                      " Run the test outside the session's sandbox: through the mac_side MCP tool of the Düppel server")
                juge = False
        i = i if juge else None
        for x in a_part if juge else []:
            faute("M4", x)
        if i and i.get("absente"):
            faute("M4", f"the main interface ({page}) is open in no window"
                  + ("" if ouvrir else ": if it only opens on request, the manifest gives the action that opens it (main, open)"))
            i = None
        # The first window may not be the interface: a hidden working page, in a menu bar app.
        autre = "" if page or f.principale is False else "; if this first window isn't the interface, the manifest says so (main)"
        if i and not i["messages"]:
            faute("M4", "the real interface asked nothing of the core" + autre)
        if i and not i["texte"].strip():
            faute("M4", "the real interface stayed empty" + autre)
        if i and (n := i.get("emboitees", 0) - len(i.get("cadres", []))) > 0:
            faute("M4", f"{n} nested page(s) out of {i['emboitees']} asked nothing of the core")
        if i and (n := sum(not t.strip() for t in i.get("cadres", []))):
            faute("M4", f"{n} nested page(s) stayed empty")
        for m in i["messages"] if i else []:
            for x in ecarts_message(C, m):
                faute("M4", x)
    finally:
        mac.fermer()
    return releve, effets, fautes


def differences(a, b, ou=""):
    """Where two recordings differ, as readable paths."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(a.keys() | b.keys()) for x in differences(a.get(k), b.get(k), f"{ou}.{k}" if ou else k)]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in differences(p, q, f"{ou}.{i}")]
    return [] if a == b else [ou]


def juger(f, releve, effets, ancien):
    fautes = []
    for e, d in zip(f.essais["checks"], effets):
        if d != {"returns": e.get("returns", "done"), "changes": e.get("changes")}:
            fautes.append(("M2", f"{e['action']} ({e['scene']}): {d['returns']}, changes {d['changes']}; expected {e.get('returns', 'done')}, {e.get('changes')}"))
    if x := differences(ancien, releve):
        fautes.append(("M3", f"the recording is out of date ({', '.join(x[:4])}{'…' if len(x) > 4 else ''}): --record if that is intended"))
    return fautes


def ecrire_essais(f):
    """One line per scene, per read and per check: a change can be read in the history."""
    dit = lambda v: json.dumps(v, ensure_ascii=False)
    def bloc(v):
        if isinstance(v, list) and v and isinstance(v[0], dict):
            return "[\n    " + ",\n    ".join(map(dit, v)) + "\n  ]"
        if isinstance(v, dict):
            return "{\n    " + ",\n    ".join(f"{dit(k)}: {dit(x)}" for k, x in v.items()) + "\n  }"
        return dit(v)
    with open(f.f_essais, "w", encoding="utf-8") as d:
        d.write("{\n  " + ",\n  ".join(f"{dit(k)}: {bloc(v)}" for k, v in f.essais.items()) + "\n}\n")


def main():
    f, _, opt = options(__doc__)
    # The real core is judged on its own contract, without the objects and actions that only exist simulated.
    f.contrat_exige("mac_side")
    f.contrat = f.contrat_du_coeur
    if "--mutate" in opt:
        ancien, rates = f.releve_lu(), 0
        for r in REGLES + ("M3 places",) * bool(f.assemblee):
            if r == "M4" and f.principale is False and not f.a_part:
                print("· M4: nothing to judge, the app has neither a main interface (manifest, main: false) nor a separate window")
                continue
            releve, effets, fautes = passage(f, r)
            # M3: the app hasn't changed, it is the recording that is aged; "M3 places": a page is shifted by 10 points in it,
            # like a window that no longer exists.
            vieux = {**ancien, "window": {}} if r == "M3" else ancien
            if r == "M3 places":
                vieux = json.loads(json.dumps(releve))
                vieux["placements"][0]["pages"][0]["cadre"][0] += 10
            if poste := [t for x, t in fautes if x == "machine"]:
                sys.exit(f"✗ mutation run impossible: {poste[0]}")
            vue = r.split()[0] in {x for x, _ in fautes + juger(f, releve, effets, vieux)}
            rates += not vue
            print(f"{'✓' if vue else '✗'} {r}: the deliberate break is {'caught' if vue else 'missed'}")
        sys.exit(1 if rates else 0)
    debut = time.monotonic()
    photos = next((o.split("=", 1)[1] for o in opt if o.startswith("--photos=")), None)
    if photos:
        os.makedirs(photos, exist_ok=True)
    releve, effets, fautes = passage(f, photos=photos and os.path.abspath(photos))
    if photos:
        print(f"Photos of the hidden window: {photos} ({sum(bool(x.get('photo')) for x in releve.get('placements', []))} written)")
        for x in releve.get("placements", []):
            x.pop("photo", None)
    if "--record" in opt and fautes:
        print("Nothing is rewritten: a recording taken on an app at fault would make the fault the reference.")
    elif "--record" in opt:
        for e, d in zip(f.essais["checks"], effets):
            e.pop("returns", None)
            e["changes"] = d["changes"]
            if d["returns"] != "done":
                e["returns"] = d["returns"]
        ecrire_essais(f)
        with open(f.releve, "w", encoding="utf-8") as d:
            json.dump(releve, d, ensure_ascii=False, indent=1, sort_keys=True)
            d.write("\n")
        print("Recording and effects rewritten: read them over before keeping them, they become what is expected.")
    else:
        fautes += juger(f, releve, effets, f.releve_lu())
    for e, d in zip(f.essais["checks"], effets):
        print(f"· {e['action']} ({e['scene']}): {d['returns']}, {'changes ' + ', '.join(d['changes']) if d['changes'] else 'changes nothing'}")
    A, faites = f.contrat["actions"], {e["action"] for e in f.essais["checks"]}
    lus = {o for m in releve["scenes"].values() for o in m} | set(releve["reads"])
    for a in A:
        if a not in faites:
            print(f"  without a check: {a}" + (f" ({A[a]['outside']})" if A[a].get("outside") else ""))
    for r, t in fautes:
        print(f"✗ {r} {t}")
    print(f"{len(lus)} objects read out of {len(f.contrat['objects'])}, {len(faites)} actions tried out of {len(A)}, "
          f"{len(effets)} checks, {len(fautes)} fault(s), {time.monotonic() - debut:.0f} s")
    sys.exit(1 if fautes else 0)


if __name__ == "__main__":
    main()
