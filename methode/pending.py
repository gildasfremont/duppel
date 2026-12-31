#!/usr/bin/env python3
"""The changes that are not in the app yet, those that need the Mac (a rebuild) and the others. The session lists them as it
goes; the person reads them in the bar of the test page (window.py) and gives their go there. The list is in pending.json, next
to the manifest, to commit with the work (a project that already has attente.json, its former name, keeps it).

    python3 methode/pending.py <app.json>                                         the list
    … --add [--not-written] [--web-only] "<the change, as told to the person>" …  list it; --not-written: its code doesn't exist yet;
                                                                                  --web-only: web only, nothing to rebuild
    … --written <ref> …                                                           its code is now written
    … --go [<ref> …]                                                              the person said go in the conversation; without a ref, all
    … --wait                                                                      returns when a go is given in the page: run it in the background
    … --done [<ref> …]                                                            in the app: leaves the list; without a ref, those that had their go
    … --remove <ref> …                                                            abandoned: leaves the list without having gone into the app

A go only covers what the person saw: a change listed afterwards waits for its own."""
import contextlib, fcntl, hashlib, json, os, sys, tempfile, time

from manifest import options, renamed

GESTES = ("add", "written", "go", "wait", "done", "remove")


# The list's file, and its former name: a project that has the former one keeps it, and it is written under the new keys.
FICHIER, ANCIEN = "pending.json", "attente.json"
VIDE = {"last": 0, "pending": []}


def nom(dossier):
    """The list's file name in this folder."""
    return ANCIEN if os.path.exists(os.path.join(dossier, ANCIEN)) and not os.path.exists(os.path.join(dossier, FICHIER)) else FICHIER


def chemin(fiche):
    d = os.path.realpath(fiche.dossier)
    return os.path.join(d, nom(d))


def lue(t):
    """A list as written, with its former keys under their new names."""
    t = renamed(t, "pending")
    return {**VIDE, **t, "pending": [renamed(x, "pending.item") for x in t.get("pending", [])]}


def lire(fiche):
    if not os.path.exists(chemin(fiche)):
        return lue({})
    with open(chemin(fiche), encoding="utf-8") as d:
        t = d.read()
    try:
        return lue(json.loads(t))
    except ValueError:
        sys.exit(f"✗ {chemin(fiche)} can't be read" + (": two branches changed it, and git is waiting. Abort this merge (git merge --abort), then redo it with together.py --pull, which brings the two lists together" if "<<<<<<<" in t else ""))


@contextlib.contextmanager
def changer(fiche):
    """The session and the page may write at the same moment: each in turn, and the file is replaced in one go."""
    f = chemin(fiche)
    with open(os.path.join(tempfile.gettempdir(), f"duppel-attente-{os.getuid()}-{hashlib.sha256(f.encode()).hexdigest()[:12]}"), "w") as verrou:
        fcntl.flock(verrou, fcntl.LOCK_EX)
        t = lire(fiche)
        yield t
        with open(f + ".neuf", "w", encoding="utf-8") as d:
            json.dump(t, d, ensure_ascii=False, indent=1)
            d.write("\n")
        os.replace(f + ".neuf", f)


def reunir(base, nous, eux):
    """The list of two branches: (the list, what changed ref). A change is recognised by its sentence; out on one side, it is
    out; written or given its go on one side, it is. Two changes with the same ref: the others' one takes a new ref."""
    base, nous, eux = map(lue, (base, nous, eux))
    par = lambda t: {x["says"]: x for x in t["pending"]}
    B, N, E = par(base), par(nous), par(eux)
    l = [{**E.get(k, {}), **x, "written": x["written"] or E.get(k, x)["written"]} for k, x in N.items() if k in E or k not in B]
    dernier, pris, dits = max(nous["last"], eux["last"]), {x["id"] for x in l}, []
    for x in (dict(x) for k, x in E.items() if k not in N and k not in B):
        if x["id"] in pris:
            dernier += 1
            dits.append(f"\"{x['says']}\" goes from {x['id']} to M{dernier}")
            x["id"] = f"M{dernier}"
        pris.add(x["id"])
        l.append(x)
    return {"last": dernier, "pending": l}, dits


def go(fiche, reperes):
    """Give the go to these refs. A ref gone in the meantime is ignored: there is nothing left to build for it."""
    with changer(fiche) as t:
        for x in t["pending"]:
            if x["id"] in reperes and not x.get("go"):
                x["go"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def page(fiche, direct):
    """What the bar reads. `direct`: its button writes the go right here; otherwise, it gives the sentence to paste into the conversation."""
    return json.dumps({"pending": lire(fiche)["pending"], "instant": direct, "duration": fiche.portee["duration"],
                       "readAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, ensure_ascii=False).encode()


def dite(x):
    return f"  {x['id']}  {x['says']} ({'web only' if x.get('webOnly') else 'Mac'}, {'code written' if x['written'] else 'code to write'}{', GO given' if x.get('go') else ''})"


def main():
    fiche, mots, opt = options(__doc__)
    gestes = [g for g in GESTES if "--" + g in opt]
    if len(gestes) > 1 or (inconnus := opt - {"--" + g for g in GESTES} - {"--not-written", "--web-only"}):
        sys.exit("✗ one geste at a time" if len(gestes) > 1 else f"✗ unknown option: {', '.join(sorted(inconnus))}")
    geste = gestes[0] if gestes else None
    if (geste in ("add", "written", "remove")) != bool(mots) and geste not in ("go", "done"):
        sys.exit(f"✗ --{geste} needs at least one name" if geste and not mots else "✗ words without a geste, or too many: " + ", ".join(mots))
    la = lire(fiche)["pending"]
    if geste in ("written", "go", "done", "remove") and (absents := [m for m in mots if m not in {x["id"] for x in la}]):
        sys.exit(f"✗ not in the list: {', '.join(absents)}")
    if geste == "add":
        with changer(fiche) as t:
            for m in mots:
                if m not in {x["says"] for x in t["pending"]}:
                    t["last"] += 1
                    t["pending"].append({"id": f"M{t['last']}", "says": m, "written": "--not-written" not in opt, "webOnly": "--web-only" in opt})
    elif geste == "written":
        with changer(fiche) as t:
            for x in t["pending"]:
                x["written"] = x["written"] or x["id"] in mots
    elif geste == "go":
        go(fiche, mots or [x["id"] for x in la])
    elif geste in ("done", "remove"):
        partis = set(mots) or {x["id"] for x in la if x.get("go")}
        if not partis:
            sys.exit("✗ nothing had a go: give the refs of what is in the app")
        with changer(fiche) as t:
            t["pending"] = [x for x in t["pending"] if x["id"] not in partis]
    elif geste == "wait":
        while not any(x.get("go") for x in lire(fiche)["pending"]):
            time.sleep(1)
    la = lire(fiche)["pending"]
    print("\n".join([f"Pending ({len(la)}):", *map(dite, la)]) if la else "Nothing pending.")
    if oui := [x["id"] for x in la if x.get("go")]:
        suite = "put into the app, without rebuilding" if all(x.get("webOnly") for x in la if x.get("go")) else "rebuild on the Mac"
        print(f"\nGO from the person for {', '.join(oui)}: {suite}, then --done. The rest waits for its own.")


if __name__ == "__main__":
    main()
