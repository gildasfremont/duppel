#!/usr/bin/env python3
"""The "Mac" half: the contract checked on the real app, hidden. To run on a Mac; a Tauri or Electron app can also be tested
on Linux (`xvfb-run -a`), without the measurements the machine doesn't give (`nonMesures`).

    python3 method/mac_side.py <app.json>              check
    python3 method/mac_side.py <app.json> --record    check, then rewrite the recording and the expected effect of each check
    python3 method/mac_side.py <app.json> --mutate    one deliberate break per rule: each one must be caught
    python3 method/mac_side.py <app.json> --photos=<folder>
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

from manifest import expand, lookup, message_differences, object_differences, options, resolve
from link import Mac, Refused

RULES = ("M1", "M2", "M3", "M4", "M5")


def world(f, mac):
    """Every object read without a key, at this moment."""
    return {o: mac.read(o) for o, c in f.contract["objects"].items() if not c.get("params")}


def go_to(f, mac, scene, path=None):
    mac.fresh()
    for a in f.checks["scenes"][scene]:
        args = resolve(a.get("args", {}), world(f, mac))
        mac.do(a["action"], args)
        if path is not None:
            path.append({"action": a["action"], "args": args})
    return world(f, mac)


def shapes(f, minimum):
    """The manifest's sizes, once each: (size, full screen)."""
    l = [(list(minimum if x["size"] == "min" else x["size"]), bool(x.get("fullScreen"))) for x in f.shapes.values()]
    return [x for i, x in enumerate(l) if x not in l[:i]]


def placements(f, mac, scene, minimum, photos=None):
    """Where the Swift code puts each page in this scene, at each window shape: recorded on the real hidden window, in the
    format composed.js expects. A page's name comes from its address, relative to the files of composedWindow; its subject,
    from ?sujet=. z: 0 for a page that covers none, otherwise one more than the highest of those it covers."""
    names = {os.path.realpath(os.path.join(f.interface, x.split("?")[0])): n for n, x in f.composed["pages"].items()}
    l = []
    for size, full in shapes(f, minimum):
        photo = photos and os.path.join(photos, f"{scene}-{size[0]}x{size[1]}{'-plein' if full else ''}.png".replace(" ", "-"))
        d, pages = mac.places(size, full, photo), []
        for v in d["vues"]:
            u = urllib.parse.urlparse(v["url"])
            path = os.path.realpath(urllib.parse.unquote(u.path))
            p = {"page": names.get(path, os.path.basename(path)), "cadre": v["cadre"], "visible": v["visible"]}
            if s := urllib.parse.parse_qs(u.query).get("sujet"):
                p["sujet"] = s[0]
            x, y, w, h = p["cadre"]
            below = [q["z"] for q in pages if min(x + w, q["cadre"][0] + q["cadre"][2]) > max(x, q["cadre"][0])
                    and min(y + h, q["cadre"][1] + q["cadre"][3]) > max(y, q["cadre"][1])]
            p["z"] = max(below) + 1 if below else 0
            pages.append(p)
        l.append({"scene": scene, "size": size, "fullScreen": full, "pages": pages, **({"photo": d["photo"]} if photos else {})})
    return l


def freeze(f, m):
    """What depends on this machine (disk space…) goes into the recording with an example value."""
    return {o: f.checks["ambient"].get(o, v) for o, v in m.items()}


def wait_for(look, good, at_most=10):
    """Look until it is right: an expected effect, never a delay assumed to be long enough."""
    end = time.monotonic() + at_most
    while not good(d := look()) and time.monotonic() < end:
        time.sleep(0.05)
    return d


def open_count(f, world):
    """How many separate windows the core says are open."""
    return sum(len(lookup(world, o) or []) for o in {x["object"] for x in f.extra_windows.values() if x.get("object")})


def is_main(f, x):
    """Does this window show the main interface the manifest names (`main`)?"""
    return (x.get("adresse") or "").split("?")[0] == f.main_page()


def main_interface(f, mac):
    """What the main interface shows: the first window opened, or, if the manifest says `main`, the one with its entry
    page, among all of them. None: it isn't open."""
    i = mac.report("interface")
    if f.main_page() is None:
        return i
    return next((x for x in [i, *mac.report("apart")["fenetres"]] if is_main(f, x)), None)


def extra_open(f, windows):
    """The windows the app opened besides the main one. If the manifest says `main`, only those showing a page of extraWindows
    count: a hidden working page isn't a separate window."""
    if f.main_page() is None and f.main is not False:
        return windows
    pages = {x["entry"].split("?")[0] for x in f.extra_windows.values()}
    return [x for x in windows if (x.get("adresse") or "").split("?")[0] in pages]


def previous(f):
    """The previous recording, if there is one. The first one, taken off a Mac, leaves empty the measurements the machine doesn't take."""
    return f.read_recording() if os.path.exists(f.recording) else {}


# A window's measurements: the bench's word, and the recording's.
MEASURES = {"feux": "trafficLights", "taille": "size", "tailleMin": "minSize"}


def measure(w, keys, old, unmeasured):
    """A window's measurements, under the recording's names. Those the machine can't take (`nonMesures`: the traffic lights and
    the minimum size, off a Mac) are taken from the recording, and named in `non`: nothing made up, nothing judged."""
    for k in w.get("nonMesures", []):
        unmeasured.add(MEASURES[k])
    return {MEASURES[k]: (old() or {}).get(MEASURES[k]) if k in w.get("nonMesures", []) else w[k] for k in keys}


def extra_window(f, mac, scene, world, breaking, unmeasured=None):
    """This scene's separate window, hidden: its measurements, and what is wrong with it (M4)."""
    if (o := f.extra_windows[scene].get("object")) and not lookup(world, o):
        return None, [f"scene {scene}: {o} names no open window there"]
    page = f.page_of(scene, world)
    view = lambda d: next((x for x in d["fenetres"] if x["adresse"] == page), None)
    w = view(wait_for(lambda: mac.report("apart"), lambda d: (x := view(d)) and x["texte"].strip() and x["messages"]))
    if breaking == "M4" and w:
        w = {**w, "texte": ""}
    if not w:
        return None, [f"scene {scene}: the app didn't open a window on {page}"]
    l = [f"scene {scene}: the separate window stayed empty"] * (not w["texte"].strip())
    l += [f"scene {scene}: the separate window asked nothing of the core"] * (not w["messages"])
    old = lambda: (previous(f).get("extraWindows") or {}).get(scene)
    return measure(w, ("feux", "taille", "tailleMin"), old, unmeasured if unmeasured is not None else set()), l + [x for m in w["messages"] for x in message_differences(f.contract, m)]


def run(f, breaking=None, photos=None):
    """Play everything once. Returns the recording, the effect of each check, and the faults [(rule, text)].
    `photos`: a folder to photograph the hidden window into, at each scene and each window shape (composedWindow only)."""
    C, E, faults, effects = f.contract, f.checks, [], []
    fault = lambda r, t: (r, t) in faults or faults.append((r, t))
    mac = Mac(f, breaking)
    try:
        recording = {"time": E["time"], "start": next(iter(E["scenes"])), "scenes": {}, "paths": {}, "reads": {}, "after": []}
        # A window the Swift code composes: the place of each page, in each scene and each window shape, goes into the recording.
        minimum = mac.report("fenetre")["tailleMin"] if f.composed else None
        if f.composed:
            recording["placements"] = []
        if f.extra_windows:
            recording["extraWindows"] = {}
        extra, unmeasured = [], set()

        def count(where, m):
            if f.extra_windows and (n := len(extra_open(f, mac.report("apart")["fenetres"]))) != open_count(f, m):
                fault("M4", f"{where}: the core says {open_count(f, m)} separate window(s), the app has {n}")
        for scene in E["scenes"]:
            try:
                real = go_to(f, mac, scene, path := [])
            except (Refused, KeyError, IndexError) as x:
                fault("M2", f"scene {scene}: unreachable ({x})")
                continue
            recording["scenes"][scene], recording["paths"][scene] = freeze(f, real), path
            if f.composed:
                recording["placements"] += placements(f, mac, scene, minimum, photos)
            count(f"scene {scene}", real)
            if scene in f.extra_windows:
                measures, complaints = extra_window(f, mac, scene, real, breaking, unmeasured)
                recording["extraWindows"][scene] = measures
                extra += complaints
            for o, v in real.items():
                for x in object_differences(C, o, v):
                    fault("M1", x)
            for l in E["reads"]:
                if l["scene"] == scene:
                    for p in expand(l["params"], real):
                        try:
                            v = mac.read(l["object"], p)
                        except Refused as x:
                            fault("M1", f"{l['object']} {p}: error {x}")
                            continue
                        for x in object_differences(C, l["object"], v):
                            fault("M1", x)
                        if {"params": p, "value": v} not in recording["reads"].setdefault(l["object"], []):
                            recording["reads"][l["object"]].append({"params": p, "value": v})
        for e in E["checks"]:
            try:
                before = go_to(f, mac, e["scene"])
            except (Refused, KeyError, IndexError) as x:
                effects.append({"returns": f"scene unreachable ({x})", "changes": []})
                recording["after"].append({})
                continue
            try:
                mac.do(e["action"], resolve(e.get("args", {}), before))
                returns = "done"
            except Refused as x:
                returns = f"error {x}"
            except (KeyError, IndexError) as x:
                returns = f"argument not found ({x})"
            after, allowed = world(f, mac), C["actions"][e["action"]]
            count(f"{e['action']} ({e['scene']})", after)
            changed = sorted(o for o in after if o not in E["ambient"] and after[o] != before[o])
            effects.append({"returns": returns, "changes": changed})
            recording["after"].append({o: after[o] for o in changed})
            if x := [o for o in changed if o not in allowed["changes"]]:
                fault("M2", f"{e['action']} ({e['scene']}) changes {', '.join(x)}, which the contract doesn't announce")
            if returns.startswith("error ") and returns[6:] not in allowed.get("errors", []):
                fault("M2", f"{e['action']} ({e['scene']}): {returns}, which the contract doesn't announce")
        mac.fresh()
        # A main interface that only opens on request (manifest, main): the contract action that opens it.
        page, opener = f.main_page(), (f.main or {}).get("open")
        if opener:
            try:
                mac.do(opener["action"], resolve(opener.get("args", {}), world(f, mac)))
            except (Refused, KeyError, IndexError) as x:
                fault("M4", f"the main interface ({page}) doesn't open: {opener['action']}, {x}")
        w = mac.report("fenetre")
        # The main window's measurements; opened after the first one, they are those of its own window. Without a main
        # interface, there is nothing to measure.
        view = page and next((x for x in mac.report("apart")["fenetres"] if is_main(f, x)), None)
        recording["window"] = {} if f.main is False else measure(view or w, ("feux", "tailleMin"), lambda: previous(f).get("window"), unmeasured)
        if unmeasured:
            print(f"· {', '.join(sorted(unmeasured))}: not measured on this machine, taken from the recording; M3 doesn't judge them here, a Mac does")
        if breaking == "M5":
            w["visibles"] = 1
        # `vues`: even if gone since, a window that came on screen counts. An older bench doesn't report it.
        if w["visibles"] or w["devant"] or w.get("vues"):
            fault("M5", f"the app came on screen: {w['visibles']} visible window(s), frontmost: {'yes' if w['devant'] else 'no'}"
                  + "".join(f"; seen during the test: {x}" for x in w.get("vues", [])))
        # Did the interface draw itself with what the core answered?
        # An interface made of several pages is only drawn if each nested page talked to the core and shows its answers.
        # Without a main interface (manifest, main: false), M4 only judges the separate windows.
        missing = {"texte": "", "messages": [], "absente": True}
        i = None if f.main is False else wait_for(
            lambda: main_interface(f, mac) or missing, lambda d: d["texte"].strip() and d["messages"]
            and len(d.get("cadres", [])) >= d.get("emboitees", 0) and all(t.strip() for t in d.get("cadres", [])))
        if breaking == "M4" and i:
            i = {"texte": "", "messages": []}
        # A silent interface on a machine that displays no page (a sandbox) doesn't accuse the app. A machine that displays no
        # page proves nothing against a separate window either.
        judged = True
        if (i and not (i["messages"] and i["texte"].strip())) or (i is None and extra):
            t = wait_for(lambda: mac.report("temoin"), lambda d: d["texte"].strip() == d["attendu"] or d["etat"] != "en chargement")
            if t["texte"].strip() != t["attendu"]:
                fault("machine", "this machine displays no page: the control page, with nothing of the app, stayed empty"
                      + f" ({t['etat']})" + ". M4 isn't judged, the app isn't at fault."
                      " Run the test outside the session's sandbox: through the mac_side MCP tool of the Düppel server")
                judged = False
        i = i if judged else None
        for x in extra if judged else []:
            fault("M4", x)
        if i and i.get("absente"):
            fault("M4", f"the main interface ({page}) is open in no window"
                  + ("" if opener else ": if it only opens on request, the manifest gives the action that opens it (main, open)"))
            i = None
        # The first window may not be the interface: a hidden working page, in a menu bar app.
        hint = "" if page or f.main is False else "; if this first window isn't the interface, the manifest says so (main)"
        if i and not i["messages"]:
            fault("M4", "the real interface asked nothing of the core" + hint)
        if i and not i["texte"].strip():
            fault("M4", "the real interface stayed empty" + hint)
        if i and (n := i.get("emboitees", 0) - len(i.get("cadres", []))) > 0:
            fault("M4", f"{n} nested page(s) out of {i['emboitees']} asked nothing of the core")
        if i and (n := sum(not t.strip() for t in i.get("cadres", []))):
            fault("M4", f"{n} nested page(s) stayed empty")
        for m in i["messages"] if i else []:
            for x in message_differences(C, m):
                fault("M4", x)
    finally:
        mac.close()
    return recording, effects, faults


def differences(a, b, where=""):
    """Where two recordings differ, as readable paths."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(a.keys() | b.keys()) for x in differences(a.get(k), b.get(k), f"{where}.{k}" if where else k)]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in differences(p, q, f"{where}.{i}")]
    return [] if a == b else [where]


def judge(f, recording, effects, old):
    faults = []
    for e, d in zip(f.checks["checks"], effects):
        if d != {"returns": e.get("returns", "done"), "changes": e.get("changes")}:
            faults.append(("M2", f"{e['action']} ({e['scene']}): {d['returns']}, changes {d['changes']}; expected {e.get('returns', 'done')}, {e.get('changes')}"))
    if x := differences(old, recording):
        faults.append(("M3", f"the recording is out of date ({', '.join(x[:4])}{'…' if len(x) > 4 else ''}): --record if that is intended"))
    return faults


def write_checks(f):
    """One line per scene, per read and per check: a change can be read in the history."""
    say = lambda v: json.dumps(v, ensure_ascii=False)
    def block(v):
        if isinstance(v, list) and v and isinstance(v[0], dict):
            return "[\n    " + ",\n    ".join(map(say, v)) + "\n  ]"
        if isinstance(v, dict):
            return "{\n    " + ",\n    ".join(f"{say(k)}: {say(x)}" for k, x in v.items()) + "\n  }"
        return say(v)
    with open(f.f_checks, "w", encoding="utf-8") as d:
        d.write("{\n  " + ",\n  ".join(f"{say(k)}: {block(v)}" for k, v in f.checks.items()) + "\n}\n")


def main():
    f, _, opt = options(__doc__)
    # The real core is judged on its own contract, without the objects and actions that only exist simulated.
    f.require_contract("mac_side")
    f.contract = f.core_contract
    if "--mutate" in opt:
        old, missed = f.read_recording(), 0
        for r in RULES + ("M3 places",) * bool(f.composed):
            if r == "M4" and f.main is False and not f.extra_windows:
                print("· M4: nothing to judge, the app has neither a main interface (manifest, main: false) nor a separate window")
                continue
            recording, effects, faults = run(f, r)
            # M3: the app hasn't changed, it is the recording that is aged; "M3 places": a page is shifted by 10 points in it,
            # like a window that no longer exists.
            aged = {**old, "window": {}} if r == "M3" else old
            if r == "M3 places":
                aged = json.loads(json.dumps(recording))
                aged["placements"][0]["pages"][0]["cadre"][0] += 10
            if machine := [t for x, t in faults if x == "machine"]:
                sys.exit(f"✗ mutation run impossible: {machine[0]}")
            view = r.split()[0] in {x for x, _ in faults + judge(f, recording, effects, aged)}
            missed += not view
            print(f"{'✓' if view else '✗'} {r}: the deliberate break is {'caught' if view else 'missed'}")
        sys.exit(1 if missed else 0)
    start = time.monotonic()
    photos = next((o.split("=", 1)[1] for o in opt if o.startswith("--photos=")), None)
    if photos:
        os.makedirs(photos, exist_ok=True)
    recording, effects, faults = run(f, photos=photos and os.path.abspath(photos))
    if photos:
        print(f"Photos of the hidden window: {photos} ({sum(bool(x.get('photo')) for x in recording.get('placements', []))} written)")
        for x in recording.get("placements", []):
            x.pop("photo", None)
    if "--record" in opt and faults:
        print("Nothing is rewritten: a recording taken on an app at fault would make the fault the reference.")
    elif "--record" in opt:
        for e, d in zip(f.checks["checks"], effects):
            e.pop("returns", None)
            e["changes"] = d["changes"]
            if d["returns"] != "done":
                e["returns"] = d["returns"]
        write_checks(f)
        with open(f.recording, "w", encoding="utf-8") as d:
            json.dump(recording, d, ensure_ascii=False, indent=1, sort_keys=True)
            d.write("\n")
        print("Recording and effects rewritten: read them over before keeping them, they become what is expected.")
    else:
        faults += judge(f, recording, effects, f.read_recording())
    for e, d in zip(f.checks["checks"], effects):
        print(f"· {e['action']} ({e['scene']}): {d['returns']}, {'changes ' + ', '.join(d['changes']) if d['changes'] else 'changes nothing'}")
    A, tried = f.contract["actions"], {e["action"] for e in f.checks["checks"]}
    read_objects = {o for m in recording["scenes"].values() for o in m} | set(recording["reads"])
    for a in A:
        if a not in tried:
            print(f"  without a check: {a}" + (f" ({A[a]['outside']})" if A[a].get("outside") else ""))
    for r, t in faults:
        print(f"✗ {r} {t}")
    print(f"{len(read_objects)} objects read out of {len(f.contract['objects'])}, {len(tried)} actions tried out of {len(A)}, "
          f"{len(effects)} checks, {len(faults)} fault(s), {time.monotonic() - start:.0f} s")
    sys.exit(1 if faults else 0)


if __name__ == "__main__":
    main()
