#!/usr/bin/env python3
"""The changes that are not in the app yet, those that need the Mac (a rebuild) and the others. The session lists them as it
goes; the person reads them in the bar of the test page (window.py) and gives their go there. The list is in pending.json, next
to the manifest, to commit with the work (a project that already has attente.json, its former name, keeps it).

    python3 method/pending.py <app.json>                                         the list
    … --add [--not-written] [--web-only] "<the change, as told to the person>" …  list it; --not-written: its code doesn't exist yet;
                                                                                  --web-only: web only, nothing to rebuild
    … --written <ref> …                                                           its code is now written
    … --go [<ref> …]                                                              the person said go in the conversation; without a ref, all
    … --wait                                                                      returns when a go is given in the page: run it in the background
    … --done [<ref> …]                                                            in the app: leaves the list; without a ref, those that had their go
    … --remove <ref> …                                                            abandoned: leaves the list without having gone into the app

A go only covers what the person saw: a change listed afterwards waits for its own."""
import contextlib, fcntl, hashlib, json, os, sys, time

from manifest import options, renamed, temporary

OPS = ("add", "written", "go", "wait", "done", "remove")


# The list's file, and its former name: a project that has the former one keeps it, and it is written under the new keys.
FILE, FORMER = "pending.json", "attente.json"
EMPTY = {"last": 0, "pending": []}


def file_name(folder):
    """The list's file name in this folder."""
    return FORMER if os.path.exists(os.path.join(folder, FORMER)) and not os.path.exists(os.path.join(folder, FILE)) else FILE


def path(manifest):
    d = os.path.realpath(manifest.folder)
    return os.path.join(d, file_name(d))


def normalised(t):
    """A list as written, with its former keys under their new names."""
    t = renamed(t, "pending")
    return {**EMPTY, **t, "pending": [renamed(x, "pending.item") for x in t.get("pending", [])]}


def read(manifest):
    if not os.path.exists(path(manifest)):
        return normalised({})
    with open(path(manifest), encoding="utf-8") as d:
        t = d.read()
    try:
        return normalised(json.loads(t))
    except ValueError:
        sys.exit(f"✗ {path(manifest)} can't be read" + (": two branches changed it, and git is waiting. Abort this merge (git merge --abort), then redo it with together.py --pull, which brings the two lists together" if "<<<<<<<" in t else ""))


@contextlib.contextmanager
def changing(manifest):
    """The session and the page may write at the same moment: each in turn, and the file is replaced in one go."""
    f = path(manifest)
    with open(temporary(f"attente-{os.getuid()}-{hashlib.sha256(f.encode()).hexdigest()[:12]}"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        t = read(manifest)
        yield t
        with open(f + ".neuf", "w", encoding="utf-8") as d:
            json.dump(t, d, ensure_ascii=False, indent=1)
            d.write("\n")
        os.replace(f + ".neuf", f)


def merge(base, ours, theirs):
    """The list of two branches: (the list, what changed ref). A change is recognised by its sentence; out on one side, it is
    out; written or given its go on one side, it is. Two changes with the same ref: the others' one takes a new ref."""
    base, ours, theirs = map(normalised, (base, ours, theirs))
    by_says = lambda t: {x["says"]: x for x in t["pending"]}
    B, N, E = by_says(base), by_says(ours), by_says(theirs)
    l = [{**E.get(k, {}), **x, "written": x["written"] or E.get(k, x)["written"]} for k, x in N.items() if k in E or k not in B]
    last_ref, taken, renumbered = max(ours["last"], theirs["last"]), {x["id"] for x in l}, []
    for x in (dict(x) for k, x in E.items() if k not in N and k not in B):
        if x["id"] in taken:
            last_ref += 1
            renumbered.append(f"\"{x['says']}\" goes from {x['id']} to M{last_ref}")
            x["id"] = f"M{last_ref}"
        taken.add(x["id"])
        l.append(x)
    return {"last": last_ref, "pending": l}, renumbered


def go(manifest, refs):
    """Give the go to these refs. A ref gone in the meantime is ignored: there is nothing left to build for it."""
    with changing(manifest) as t:
        for x in t["pending"]:
            if x["id"] in refs and not x.get("go"):
                x["go"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def page(manifest, instant):
    """What the bar reads. `instant`: its button writes the go right here; otherwise, it gives the sentence to paste into the conversation."""
    return json.dumps({"pending": read(manifest)["pending"], "instant": instant, "duration": manifest.scope["duration"],
                       "readAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, ensure_ascii=False).encode()


def told(x):
    return f"  {x['id']}  {x['says']} ({'web only' if x.get('webOnly') else 'Mac'}, {'code written' if x['written'] else 'code to write'}{', GO given' if x.get('go') else ''})"


def main():
    manifest, words, opt = options(__doc__)
    ops = [g for g in OPS if "--" + g in opt]
    if len(ops) > 1 or (unknown := opt - {"--" + g for g in OPS} - {"--not-written", "--web-only"}):
        sys.exit("✗ one action at a time" if len(ops) > 1 else f"✗ unknown option: {', '.join(sorted(unknown))}")
    op = ops[0] if ops else None
    if (op in ("add", "written", "remove")) != bool(words) and op not in ("go", "done"):
        sys.exit(f"✗ --{op} needs at least one name" if op and not words else "✗ words without an action, or too many: " + ", ".join(words))
    items = read(manifest)["pending"]
    if op in ("written", "go", "done", "remove") and (absents := [m for m in words if m not in {x["id"] for x in items}]):
        sys.exit(f"✗ not in the list: {', '.join(absents)}")
    if op == "add":
        with changing(manifest) as t:
            for m in words:
                if m not in {x["says"] for x in t["pending"]}:
                    t["last"] += 1
                    t["pending"].append({"id": f"M{t['last']}", "says": m, "written": "--not-written" not in opt, "webOnly": "--web-only" in opt})
    elif op == "written":
        with changing(manifest) as t:
            for x in t["pending"]:
                x["written"] = x["written"] or x["id"] in words
    elif op == "go":
        go(manifest, words or [x["id"] for x in items])
    elif op in ("done", "remove"):
        leaving = set(words) or {x["id"] for x in items if x.get("go")}
        if not leaving:
            sys.exit("✗ nothing had a go: give the refs of what is in the app")
        with changing(manifest) as t:
            t["pending"] = [x for x in t["pending"] if x["id"] not in leaving]
    elif op == "wait":
        while not any(x.get("go") for x in read(manifest)["pending"]):
            time.sleep(1)
    items = read(manifest)["pending"]
    print("\n".join([f"Pending ({len(items)}):", *map(told, items)]) if items else "Nothing pending.")
    if given := [x["id"] for x in items if x.get("go")]:
        next_step = "put into the app, without rebuilding" if all(x.get("webOnly") for x in items if x.get("go")) else "rebuild on the Mac"
        print(f"\nGO from the person for {', '.join(given)}: {next_step}, then --done. The rest waits for its own.")


if __name__ == "__main__":
    main()
