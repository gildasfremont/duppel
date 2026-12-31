#!/usr/bin/env python3
"""Before changing anything: is this note settled in the web interface, right away, or does the app need a rebuild?
Nothing is run or changed: the manifest, the contract and the recording are enough. No Mac or browser, a fraction of a second.

    python3 methode/plan.py <app.json> "<the note> => <need or file>, …" …
    python3 methode/plan.py <app.json> --since=<commit>    the files already changed since this commit (HEAD: not committed yet)

A need is a contract name, or the one that would have to be added: an object (`tasks`), a field (`tasks.note`), an action
(`task.move`), an argument (`task.move.list`). A file is recognised by its "/"; its path starts at the project's root.

  instant         web only: visible right away in the test page; in the app, as the manifest says (`scope.inApp`)
  rebuild         core only
  both            the screen right away, in front of the fake Mac; the data or the effect, for real, after a rebuild
  no effect       checks, documentation: nothing changes in the app
  unknown         neither the manifest nor the recording can tell: look at the code before announcing it"""
import difflib, json, os, subprocess, sys

import pending as attente
from manifest import lu, options, recording_renamed, renamed

ICI = os.path.dirname(os.path.abspath(__file__))
WEB, COEUR, RIEN, INCONNU = "web", "core", "nothing", "unknown"
# Unless the manifest says otherwise, these files go into a compiled program.
COMPILES = {".swift", ".m", ".mm", ".h", ".c", ".cc", ".cpp", ".rs", ".go", ".metal", ".xib", ".storyboard", ".plist", ".entitlements", ".xcconfig", ".pbxproj"}
COMPILES_NOMS = {"Package.resolved", "Cargo.toml", "Cargo.lock"}


def git(dossier, *a):
    # A read: git doesn't refresh its index on the way.
    r = subprocess.run(["git", "-C", dossier, *a], capture_output=True, text=True, stdin=subprocess.DEVNULL, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    return r.stdout if not r.returncode else None


def dans(f, dossiers):
    return any(f == d or f.startswith(d.rstrip(os.sep) + os.sep) for d in dossiers)


def du_fichier(fiche, f):
    """Where a file falls, and why. The core first: an interface folder that is too wide must not hide it."""
    p, ext = fiche.portee, os.path.splitext(f)[1]
    if dans(f, p["core"]):
        return COEUR, "the core, according to the manifest"
    if f == fiche.f_contrat:
        return COEUR, "the contract: changing it commits the core"
    if f in (fiche.chemin, fiche.f_essais, fiche.releve, fiche.regles, fiche.lien_traduction, fiche.f_simulations, fiche.regles_simulees, *fiche.faux_mac, attente.chemin(fiche)) or dans(f, p["noEffect"]):
        return RIEN, "only used by the checks, or the manifest says it has no effect"
    if ext in COMPILES or os.path.basename(f) in COMPILES_NOMS:
        return COEUR, "a compiled file, judging by its name"
    if dans(f, [fiche.interface, *p["interface"]]):
        return WEB, "the interface"
    if ext == ".md" or dans(f, [ICI]):
        return RIEN, "documentation, or a testing tool"
    return INCONNU, "the manifest puts it nowhere (`scope`)"


def montres(fiche):
    """What the real core has already shown, according to the recording: the objects and their fields, the actions and their arguments."""
    objets, actions = {}, {}
    # A recording that goes with an app's own fake Mac has its own shape: it isn't read here.
    if not os.path.exists(fiche.releve) or not fiche.f_contrat:
        return None
    r = recording_renamed(lu(fiche.releve))
    vus = [x for m in [*r["scenes"].values(), *r["after"]] for x in m.items()] + [(o, x["value"]) for o, l in r["reads"].items() for x in l]
    for o, v in vus:
        champs = objets.setdefault(o, set())
        for x in v if isinstance(v, list) else [v]:
            champs |= set(x) if isinstance(x, dict) else set()
    # A check added since the recording hasn't been played on the real core yet.
    joues = fiche.essais["checks"] if len(fiche.essais["checks"]) == len(r["after"]) else []
    for e in [*joues, *(a for c in r["paths"].values() for a in c)]:
        actions.setdefault(e["action"], set()).update(e.get("args", {}))
    return objets, actions


def du_besoin(fiche, nom, vu):
    C = fiche.contrat
    if any(nom == n or nom.startswith(n + ".") for g in C for n in C[g] if n not in fiche.contrat_du_coeur[g]):
        return COEUR, "simulated only: the real core doesn't know it yet"
    for genre, cle, mot in (("objects", "fields", "the field"), ("actions", "args", "the argument")):
        tete = max((n for n in C[genre] if nom == n or nom.startswith(n + ".")), key=len, default=None)
        if tete is None:
            continue
        reste, _, dedans = nom[len(tete) + 1:].partition(".")
        c = C[genre][tete]
        if reste and reste not in {**c.get(cle, {}), **(c.get("params", {}))}:
            return COEUR, f"{mot} \"{reste}\" isn't in the contract"
        if dedans:
            return INCONNU, f"the contract doesn't describe the inside of \"{tete}.{reste}\""
        if c.get("outside"):
            return WEB, f"already in the contract, but never tried on the real core ({c['outside']})"
        if vu is None:
            return INCONNU, "in the contract, but there is no recording yet: nothing says the core does it"
        montre = vu[genre == "actions"]
        if tete not in montre or (reste and reste not in montre[tete] and reste not in c.get("params", {})):
            return INCONNU, "in the contract, but the recording doesn't show it: the core may not do it yet"
        return WEB, "the core already does it"
    noms = [*C["objects"], *C["actions"], *(f"{o}.{k}" for o, c in C["objects"].items() for k in c.get("fields", {}))]
    proches = difflib.get_close_matches(nom, noms, 3)
    return COEUR, "not in the contract" + (f" (close names: {', '.join(proches)})" if proches else "")


def verdict(genres):
    if COEUR in genres:
        return "both" if WEB in genres else "rebuild"
    if INCONNU in genres or not genres:
        return "unknown"
    return "instant" if WEB in genres else "no effect"


def annonce(fiche, v):
    p = fiche.portee
    d = p["duration"]
    recompile = f"rebuild ({d['seconds']} s: {d['measured']})" if d else "rebuild (duration never measured)"
    dans_l_app = {"reload": "in the app, by reloading its page, without rebuilding", "relaunch": "in the app, by relaunching it, without rebuilding",
                  "rebuild": f"in the app, only after a {recompile}, because it bundles its interface",
                  None: "in the open app, unknown: the manifest doesn't say how it reads its interface"}[p["inApp"]]
    return {"instant": f"Web only: visible right away in the test page; {dans_l_app}.",
            "rebuild": f"It needs a {recompile}. Nothing gets built without your consent.",
            "both": f"Both. The screen right away in the test page, with the core's part simulated; for real, a {recompile}, not without your consent.",
            "no effect": "Nothing changes in the app: neither web nor rebuild.",
            "unknown": "Not sure yet that it is web only: I'm checking the code before touching it."}[v]


def lue(mot):
    """\"the note => a, b\", or the same thing in JSON when it comes from the server."""
    if mot.startswith("{"):
        r = renamed(json.loads(mot), "args.notes", "note")
        return r["note"], r.get("needs", []), r.get("files", [])
    dit, _, suite = mot.partition("=>")
    l = [x.strip() for x in suite.split(",") if x.strip()]
    return dit.strip(), [x for x in l if "/" not in x], [x for x in l if "/" in x]


def main():
    fiche, mots, opt = options(__doc__)
    racine = os.path.realpath((git(fiche.dossier, "rev-parse", "--show-toplevel") or fiche.dossier).strip())
    # The manifest and the root may be named by two paths: everything is compared once resolved.
    for k in ("interface", "releve", "regles", "f_essais", "f_contrat", "chemin", "lien_traduction", "f_simulations", "regles_simulees"):
        if getattr(fiche, k):
            setattr(fiche, k, os.path.realpath(getattr(fiche, k)))
    fiche.faux_mac = [os.path.realpath(x) for x in fiche.faux_mac]
    for k in ("core", "interface", "noEffect"):
        fiche.portee[k] = [os.path.realpath(x) for x in fiche.portee[k]]
    # Checked here only: the earlier version that comparer extracts doesn't have the core, and does without it.
    if absents := [x for k in ("core", "interface", "noEffect") for x in fiche.portee[k] if not os.path.exists(x)]:
        sys.exit("\n".join(f"✗ manifest, scope: {x} doesn't exist" for x in absents))
    remarques = [lue(m) for m in mots]
    if depuis := next((o.split("=", 1)[1] for o in opt if o.startswith("--since=")), None):
        changes, neufs = git(racine, "diff", "--name-only", "--no-renames", "-z", depuis, "--"), git(racine, "ls-files", "--others", "--exclude-standard", "-z")
        if changes is None or neufs is None:
            sys.exit(f"✗ \"{depuis}\" isn't a commit of {racine}")
        l = [f for f in (changes + neufs).split("\0") if f]
        if l:
            remarques.append((f"Already changed since {depuis}", [], l))
        else:
            print(f"No file changed since {depuis}.")
    elif not remarques:
        sys.exit(__doc__)
    vu, verdicts = montres(fiche), []
    for dit, besoins, fichiers in remarques:
        faits = [(b, *du_besoin(fiche, b, vu)) for b in besoins]
        # A name missing from the contract is to be shown as much as to be done: it always has a web part.
        genres = {g for _, g, _ in faits} | ({WEB} if any(g == COEUR for _, g, _ in faits) else set())
        faits += [(f, *du_fichier(fiche, os.path.realpath(os.path.join(racine, f)))) for f in fichiers]
        genres |= {g for _, g, _ in faits}
        v = verdict(genres)
        verdicts.append(v)
        print(f"{dit}: {v.upper()}")
        for nom, g, raison in faits:
            print(f"  · {nom}: {g}, {raison}")
        if not faits:
            print("  · no need or file given: name those the note asks for")
        if v in ("rebuild", "both") and INCONNU in genres:
            print("  · a part remains unknown: check it before announcing it")
        print()
    if not verdicts:
        return
    print("The contract gives the names, not the allowed values or the effect: a new value, a changed rule or calculation belong to the core, even under a name already there. Correct the verdict if so.")
    # Last and ready to use: it is the last thing the session reads before changing anything.
    print("\nMESSAGE TO SEND NOW to the person, as text, before any other tool call (they don't see this output, and in the final report it is too late):\n")
    for (dit, _, _), v in zip(remarques, verdicts):
        print(f"- {dit}: {annonce(fiche, v)}")
    if sum(v in ("rebuild", "both") for v in verdicts) > 1:
        print("\nA single rebuild will do for all of them, whenever you want.")
    if any(v in ("rebuild", "both") for v in verdicts):
        print("\nThen, for you: list each change that needs a rebuild with the pending tool. The person reads them in the bar of the test page and gives their go there; don't list them again in the conversation.")


if __name__ == "__main__":
    main()
