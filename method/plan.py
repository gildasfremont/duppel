#!/usr/bin/env python3
"""Before changing anything: is this note settled in the web interface, right away, or does the app need a rebuild?
Nothing is run or changed: the manifest, the contract and the recording are enough. No Mac or browser, a fraction of a second.

    python3 method/plan.py <app.json> "<the note> => <need or file>, …" …
    python3 method/plan.py <app.json> --since=<commit>    the files already changed since this commit (HEAD: not committed yet)

A need is a contract name, or the one that would have to be added: an object (`tasks`), a field (`tasks.note`), an action
(`task.move`), an argument (`task.move.list`). A file is recognised by its "/"; its path starts at the project's root.

  instant         web only: visible right away in the test page; in the app, as the manifest says (`scope.inApp`)
  rebuild         core only
  both            the screen right away, in front of the fake Mac; the data or the effect, for real, after a rebuild
  no effect       checks, documentation: nothing changes in the app
  unknown         neither the manifest nor the recording can tell: look at the code before announcing it"""
import difflib, json, os, subprocess, sys

import pending
from manifest import options, read_json, recording_renamed, renamed

HERE = os.path.dirname(os.path.abspath(__file__))
WEB, CORE, NOTHING, UNKNOWN = "web", "core", "nothing", "unknown"
# Unless the manifest says otherwise, these files go into a compiled program.
COMPILED = {".swift", ".m", ".mm", ".h", ".c", ".cc", ".cpp", ".rs", ".go", ".metal", ".xib", ".storyboard", ".plist", ".entitlements", ".xcconfig", ".pbxproj"}
COMPILED_NAMES = {"Package.resolved", "Cargo.toml", "Cargo.lock"}


def git(folder, *a):
    # A read: git doesn't refresh its index on the way.
    r = subprocess.run(["git", "-C", folder, *a], capture_output=True, text=True, stdin=subprocess.DEVNULL, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    return r.stdout if not r.returncode else None


def within(f, folders):
    return any(f == d or f.startswith(d.rstrip(os.sep) + os.sep) for d in folders)


def of_file(manifest, f):
    """Where a file falls, and why. The core first: an interface folder that is too wide must not hide it."""
    p, ext = manifest.scope, os.path.splitext(f)[1]
    if within(f, p["core"]):
        return CORE, "the core, according to the manifest"
    if f == manifest.f_contract:
        return CORE, "the contract: changing it commits the core"
    if f in (manifest.path, manifest.f_checks, manifest.recording, manifest.rules, manifest.link_adapter, manifest.f_simulations, manifest.simulated_rules, *manifest.fake_mac, pending.path(manifest)) or within(f, p["noEffect"]):
        return NOTHING, "only used by the checks, or the manifest says it has no effect"
    if ext in COMPILED or os.path.basename(f) in COMPILED_NAMES:
        return CORE, "a compiled file, judging by its name"
    if within(f, [manifest.interface, *p["interface"]]):
        return WEB, "the interface"
    if ext == ".md" or within(f, [HERE]):
        return NOTHING, "documentation, or a testing tool"
    return UNKNOWN, "the manifest puts it nowhere (`scope`)"


def shown(manifest):
    """What the real core has already shown, according to the recording: the objects and their fields, the actions and their arguments."""
    objects, actions = {}, {}
    # A recording that goes with an app's own fake Mac has its own shape: it isn't read here.
    if not os.path.exists(manifest.recording) or not manifest.f_contract:
        return None
    r = recording_renamed(read_json(manifest.recording))
    seen = [x for m in [*r["scenes"].values(), *r["after"]] for x in m.items()] + [(o, x["value"]) for o, l in r["reads"].items() for x in l]
    for o, v in seen:
        fields = objects.setdefault(o, set())
        for x in v if isinstance(v, list) else [v]:
            fields |= set(x) if isinstance(x, dict) else set()
    # A check added since the recording hasn't been played on the real core yet.
    played = manifest.checks["checks"] if len(manifest.checks["checks"]) == len(r["after"]) else []
    for e in [*played, *(a for c in r["paths"].values() for a in c)]:
        actions.setdefault(e["action"], set()).update(e.get("args", {}))
    return objects, actions


def of_need(manifest, name, recorded):
    C = manifest.contract
    if any(name == n or name.startswith(n + ".") for g in C for n in C[g] if n not in manifest.core_contract[g]):
        return CORE, "simulated only: the real core doesn't know it yet"
    for kind, key, word in (("objects", "fields", "the field"), ("actions", "args", "the argument")):
        head = max((n for n in C[kind] if name == n or name.startswith(n + ".")), key=len, default=None)
        if head is None:
            continue
        rest, _, inside = name[len(head) + 1:].partition(".")
        c = C[kind][head]
        if rest and rest not in {**c.get(key, {}), **(c.get("params", {}))}:
            return CORE, f"{word} \"{rest}\" isn't in the contract"
        if inside:
            return UNKNOWN, f"the contract doesn't describe the inside of \"{head}.{rest}\""
        if c.get("outside"):
            return WEB, f"already in the contract, but never tried on the real core ({c['outside']})"
        if recorded is None:
            return UNKNOWN, "in the contract, but there is no recording yet: nothing says the core does it"
        shows = recorded[kind == "actions"]
        if head not in shows or (rest and rest not in shows[head] and rest not in c.get("params", {})):
            return UNKNOWN, "in the contract, but the recording doesn't show it: the core may not do it yet"
        return WEB, "the core already does it"
    names = [*C["objects"], *C["actions"], *(f"{o}.{k}" for o, c in C["objects"].items() for k in c.get("fields", {}))]
    close = difflib.get_close_matches(name, names, 3)
    return CORE, "not in the contract" + (f" (close names: {', '.join(close)})" if close else "")


def verdict(kinds):
    if CORE in kinds:
        return "both" if WEB in kinds else "rebuild"
    if UNKNOWN in kinds or not kinds:
        return "unknown"
    return "instant" if WEB in kinds else "no effect"


def announce(manifest, v):
    p = manifest.scope
    d = p["duration"]
    rebuild = f"rebuild ({d['seconds']} s: {d['measured']})" if d else "rebuild (duration never measured)"
    in_app = {"reload": "in the app, by reloading its page, without rebuilding", "relaunch": "in the app, by relaunching it, without rebuilding",
                  "rebuild": f"in the app, only after a {rebuild}, because it bundles its interface",
                  None: "in the open app, unknown: the manifest doesn't say how it reads its interface"}[p["inApp"]]
    return {"instant": f"Web only: visible right away in the test page; {in_app}.",
            "rebuild": f"It needs a {rebuild}. Nothing gets built without your consent.",
            "both": f"Both. The screen right away in the test page, with the core's part simulated; for real, a {rebuild}, not without your consent.",
            "no effect": "Nothing changes in the app: neither web nor rebuild.",
            "unknown": "Not sure yet that it is web only: I'm checking the code before touching it."}[v]


def parse_note(word):
    """\"the note => a, b\", or the same thing in JSON when it comes from the server."""
    if word.startswith("{"):
        r = renamed(json.loads(word), "args.notes", "note")
        return r["note"], r.get("needs", []), r.get("files", [])
    said, _, after = word.partition("=>")
    l = [x.strip() for x in after.split(",") if x.strip()]
    return said.strip(), [x for x in l if "/" not in x], [x for x in l if "/" in x]


def main():
    manifest, words, opt = options(__doc__)
    root = os.path.realpath((git(manifest.folder, "rev-parse", "--show-toplevel") or manifest.folder).strip())
    # The manifest and the root may be named by two paths: everything is compared once resolved.
    for k in ("interface", "recording", "rules", "f_checks", "f_contract", "path", "link_adapter", "f_simulations", "simulated_rules"):
        if getattr(manifest, k):
            setattr(manifest, k, os.path.realpath(getattr(manifest, k)))
    manifest.fake_mac = [os.path.realpath(x) for x in manifest.fake_mac]
    for k in ("core", "interface", "noEffect"):
        manifest.scope[k] = [os.path.realpath(x) for x in manifest.scope[k]]
    # Checked here only: the earlier version that comparer extracts doesn't have the core, and does without it.
    if missing := [x for k in ("core", "interface", "noEffect") for x in manifest.scope[k] if not os.path.exists(x)]:
        sys.exit("\n".join(f"✗ manifest, scope: {x} doesn't exist" for x in missing))
    notes = [parse_note(m) for m in words]
    if since := next((o.split("=", 1)[1] for o in opt if o.startswith("--since=")), None):
        changes, new = git(root, "diff", "--name-only", "--no-renames", "-z", since, "--"), git(root, "ls-files", "--others", "--exclude-standard", "-z")
        if changes is None or new is None:
            sys.exit(f"✗ \"{since}\" isn't a commit of {root}")
        l = [f for f in (changes + new).split("\0") if f]
        if l:
            notes.append((f"Already changed since {since}", [], l))
        else:
            print(f"No file changed since {since}.")
    elif not notes:
        sys.exit(__doc__)
    recorded, verdicts = shown(manifest), []
    for said, needs, files in notes:
        found = [(b, *of_need(manifest, b, recorded)) for b in needs]
        # A name missing from the contract is to be shown as much as to be done: it always has a web part.
        kinds = {g for _, g, _ in found} | ({WEB} if any(g == CORE for _, g, _ in found) else set())
        found += [(f, *of_file(manifest, os.path.realpath(os.path.join(root, f)))) for f in files]
        kinds |= {g for _, g, _ in found}
        v = verdict(kinds)
        verdicts.append(v)
        print(f"{said}: {v.upper()}")
        for name, g, reason in found:
            print(f"  · {name}: {g}, {reason}")
        if not found:
            print("  · no need or file given: name those the note asks for")
        if v in ("rebuild", "both") and UNKNOWN in kinds:
            print("  · a part remains unknown: check it before announcing it")
        print()
    if not verdicts:
        return
    print("The contract gives the names, not the allowed values or the effect: a new value, a changed rule or calculation belong to the core, even under a name already there. Correct the verdict if so.")
    # Last and ready to use: it is the last thing the session reads before changing anything.
    print("\nMESSAGE TO SEND NOW to the person, as text, before any other tool call (they don't see this output, and in the final report it is too late):\n")
    for (said, _, _), v in zip(notes, verdicts):
        print(f"- {said}: {announce(manifest, v)}")
    if sum(v in ("rebuild", "both") for v in verdicts) > 1:
        print("\nA single rebuild will do for all of them, whenever you want.")
    if any(v in ("rebuild", "both") for v in verdicts):
        print("\nThen, for you: list each change that needs a rebuild with the pending tool. The person reads them in the bar of the test page and gives their go there; don't list them again in the conversation.")


if __name__ == "__main__":
    main()
