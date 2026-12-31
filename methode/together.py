#!/usr/bin/env python3
"""Several agents on the same app, in the cloud or on a machine: each knows who does what, pulls the others' work as it goes
and gives its own. Everything goes through git branches; no other system. Together by default; separately on request.

    python3 methode/together.py <app.json>                 who is working, on what, what is left to pull, what overlaps
    … --announce "<the work, in one sentence>"             on arrival: write it, commit it and push it
    … --announce "<the work>" --separate="<reason>"        only if asked for: nobody pulls it, it only pulls the main branch
    … --pull                                               before each small step, then before pushing: merges the others' work here
    … --push                                               after each committed and checked step: the others can pull it
    … --rejoin <ref>                                       a separate work comes back with the others
    … --done <ref>                                         finished: it stays to pull until the main branch has it
    … --drop <ref>                                         abandoned: nobody will pull it any more
    … --main                                               with a step, only if the person asked for it: on the main branch
    … --news                                               what comes with the other tools: nothing is received, nothing is written

The steps write: they commit into the current branch and push it to the remote repository, or merge the others' work into it;
the announcement is a file of work/ and a commit message, public if the repository is. On the main branch, they refuse
without --main. Without a step, nothing is written into the branch: only the remote repository's branches are received,
set apart (refs/duppel/*). --news doesn't reach the network: it reads again what the last call received.

Each agent keeps its branch: a cloud session is often only allowed to push its own. An announcement is a file of the work/
folder, next to the manifest (travaux/, its former name, where a project already has it): one per work, so never two agents on the same one. Only announced branches get pulled.
A conflict leaves the merge open, with what each side meant to do: settle it, `git add`, `git commit`, then run --pull again.
Exit code: 1 if a conflict is waiting, or if nothing could be done."""
import fcntl, getpass, hashlib, json, os, secrets, subprocess, sys, tempfile, time

import pending as attente
from manifest import renamed

# The longest we wait for the remote repository, in seconds; beyond that, we answer with what we knew, and say so.
RESEAU = 20
# How many files a line names.
NOMMES = 4
# The announcements' folder, and its former name: both are read; a project that has only the former one keeps writing there.
TRAVAUX, ANCIEN = "work", "travaux"
# The remote repository's branches are read here, set apart: the person's references don't move.
REFS = "refs/duppel/"
GESTES = ("announce", "pull", "push", "rejoin", "done", "drop", "news")
# Those that commit, merge or push.
ECRIVENT = ("announce", "pull", "push", "rejoin", "done", "drop")


class Rate(Exception):
    pass


def age(t):
    m = max(0, int(time.time() - t)) // 60
    return "just now" if m < 1 else f"{m} min ago" if m < 60 else f"{m // 60} h ago" if m < 2880 else f"{m // 1440} days ago"


def nommes(l):
    l = sorted(l)
    return ", ".join(l[:NOMMES]) + (f" and {len(l) - NOMMES} more" if len(l) > NOMMES else "")


class Depot:
    def __init__(self, fiche, reseau=True, complet=False):
        """`reseau`: receive the remote repository's branches; otherwise, read again those of the last call. `complet`: complete
        a shallow copy, which a merge needs."""
        self.dossier = os.path.dirname(os.path.realpath(fiche))
        self.racine = self.dossier
        r = self.git("rev-parse", "--show-toplevel", mou=True)
        if r is None:
            raise Rate("the app isn't in a git repository: nothing to share")
        self.racine = os.path.realpath(r)
        ici = os.path.relpath(self.dossier, self.racine)
        garde = os.path.isdir(os.path.join(self.dossier, ANCIEN)) and not os.path.isdir(os.path.join(self.dossier, TRAVAUX))
        self.travaux = os.path.normpath(os.path.join(ici, ANCIEN if garde else TRAVAUX))
        self.tous_travaux = [os.path.normpath(os.path.join(ici, n)) for n in (TRAVAUX, ANCIEN)]
        self.f_attente = os.path.normpath(os.path.join(ici, attente.nom(self.dossier)))
        self.f_attentes = {os.path.normpath(os.path.join(ici, n)) for n in (attente.FICHIER, attente.ANCIEN)}
        self.branche = self.git("symbolic-ref", "--short", "-q", "HEAD", mou=True)
        if not self.branche:
            raise Rate("no branch here (detached HEAD): switch to one first")
        distants = (self.git("remote") or "").split()
        if not distants:
            raise Rate("this repository has no remote: the others would see nothing")
        self.distant = self.git("config", f"branch.{self.branche}.remote", mou=True)
        self.distant = self.distant if self.distant in distants else "origin" if "origin" in distants else distants[0]
        self.retard = self.recevoir(complet) if reseau else None
        tete = self.git("symbolic-ref", "--short", "-q", f"refs/remotes/{self.distant}/HEAD", mou=True)
        noms = [*([tete.split("/", 1)[1]] if tete else []), "main", "master"]
        self.principale = next((n for n in noms if self.existe(REFS + n)), None)
        # Without news from the remote repository, main and master are main by their name.
        self.sur_principale = self.branche == self.principale or (self.principale is None and self.branche in ("main", "master"))
        self.lire()

    def git(self, *a, mou=False, delai=None):
        """The output, or None with `mou` if git refuses."""
        try:
            r = subprocess.run(["git", "-c", "core.quotepath=off", "-C", self.racine, *a], capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                               timeout=delai, env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"})
        except subprocess.TimeoutExpired:
            raise Rate(f"the remote repository didn't answer in {delai} s (RESEAU, together.py)")
        if r.returncode and not mou:
            raise Rate(f"git {a[0]}: " + " ".join((r.stderr.strip() or r.stdout.strip() or f"code {r.returncode}").split())[:400])
        return None if r.returncode else r.stdout.strip()

    def existe(self, ref):
        return self.git("rev-parse", "-q", "--verify", ref + "^{commit}", mou=True) is not None

    def contient(self, a, b):
        """`a` already has all of `b`'s work."""
        return self.git("merge-base", "--is-ancestor", b, a, mou=True) is not None

    def recevoir(self, complet):
        """The remote repository's branches. A shallow copy (the cloud makes them) is completed for a merge: without a common
        ancestor, nothing merges."""
        commun = os.path.realpath(os.path.join(self.racine, self.git("rev-parse", "--git-common-dir")))
        # Two agents on the same copy: each in turn, otherwise git refuses the second.
        with open(os.path.join(tempfile.gettempdir(), f"duppel-ensemble-{getpass.getuser()}-{hashlib.sha256(commun.encode()).hexdigest()[:12]}"), "w") as verrou:
            fcntl.flock(verrou, fcntl.LOCK_EX)
            court = ["--unshallow"] if complet and self.git("rev-parse", "--is-shallow-repository") == "true" else []
            try:
                self.git("fetch", "-q", "--no-tags", "--prune", *court, "--no-write-fetch-head", self.distant, f"+refs/heads/*:{REFS}*", delai=RESEAU)
            except Rate as x:
                return str(x)

    def annonce(self, f):
        """This file is an announcement, under either folder name."""
        return any(f.startswith(t + "/") for t in self.tous_travaux)

    def annonces(self, ou):
        """{ref: announcement} as they are in this branch; without a branch, in the folder. Both folder names are read."""
        l, textes = {}, []
        for t in self.tous_travaux:
            if ou is None:
                d = os.path.join(self.racine, t)
                textes += [(x, open(os.path.join(d, x), encoding="utf-8").read()) for x in (os.listdir(d) if os.path.isdir(d) else []) if x.endswith(".json")]
            else:
                noms = (self.git("ls-tree", "--name-only", ou, t + "/", mou=True) or "").splitlines()
                textes += [(os.path.basename(n), self.git("show", f"{ou}:{n}", mou=True) or "") for n in noms if n.endswith(".json")]
        for n, t in textes:
            try:
                a = renamed(json.loads(t), "work")
                l[n[:-5]] = {"says": str(a["says"]), "branch": str(a["branch"]), **{k: a[k] for k in ("separate", "done") if a.get(k)}}
            except (ValueError, KeyError, TypeError):
                continue
        return l

    def livre(self, repere):
        """The main branch received it finished, even if it has tidied it away since, and even through a merge that squashes the commits."""
        if repere in self.chez_principale:
            return bool(self.chez_principale[repere].get("done"))
        return bool(self.principale and self.git("log", "-1", "--format=%H", REFS + self.principale, "--", *(f"{t}/{repere}.json" for t in self.tous_travaux)))

    def lire(self):
        self.chez_principale = self.annonces(REFS + self.principale) if self.principale else {}
        self.miennes = {r: a for r, a in self.annonces(None).items() if a["branch"] == self.branche and not self.livre(r)}
        self.tous = []
        branches = [l.split(" ", 1) for l in (self.git("for-each-ref", "--sort=committerdate", "--format=%(committerdate:unix) %(refname)", REFS) or "").splitlines()]
        for t, ref in branches:
            nom = ref[len(REFS):]
            l = {r: a for r, a in self.annonces(ref).items() if a["branch"] == nom and not self.livre(r)}
            if l:
                self.tous.append({"branche": nom, "ref": ref, "quand": int(t), "travaux": l, "aPart": next((a["separate"] for a in l.values() if a.get("separate")), None),
                                    "pris": self.contient("HEAD", ref), "fichiers": self.touches(ref)})
        self.autres = [b for b in self.tous if b["branche"] != self.branche]
        self.a_part = next((a["separate"] for a in self.miennes.values() if a.get("separate")), None)

    def touches(self, ref, sans=None):
        """The files this branch changed itself, without those it pulled from the others; `sans`: nor what another one already has."""
        depuis = ([f"^{REFS}{self.principale}"] if self.principale else []) + ([f"^{sans}"] if sans else [])
        l = self.git("log", "--first-parent", "--no-merges", "--format=", "--name-only", ref, *depuis, mou=True) or ""
        # Announcements never overlap, and the pending list merges by itself.
        return {x for x in l.splitlines() if x and not self.annonce(x) and x not in self.f_attentes}

    def ici(self):
        """The files changed here: committed on this branch, or not yet."""
        return self.touches("HEAD") | set(self.en_cours()) - self.f_attentes

    def croises(self, b):
        """The files changed here and there, which neither side has pulled yet."""
        return (self.touches("HEAD", b["ref"]) | set(self.en_cours()) - self.f_attentes) & self.touches(b["ref"], "HEAD")

    def en_cours(self):
        l = (self.git("status", "--porcelain", "-z", "--no-renames") or "").split("\0")
        # git() strips the leading space of the first line: the name starts after the first blank.
        return [x.strip().split(" ", 1)[1].strip() for x in l if x.strip() and not any(f"{t}/" in x for t in self.tous_travaux)]

    def a_prendre(self):
        """[(ref, sentence)]: the same branch elsewhere, the main one, then the other works, from oldest to newest."""
        l = [(REFS + self.branche, f"this same branch, pushed from elsewhere ({self.branche})")] if self.existe(REFS + self.branche) else []
        l += [(REFS + self.principale, self.principale)] if self.principale and self.principale != self.branche else []
        if not self.a_part:
            l += [(b["ref"], f"{phrases(b)} ({b['branche']})") for b in self.autres if not b["aPart"]]
        return [(r, d) for r, d in l if not self.contient("HEAD", r)]


def phrases(b):
    return "; ".join(f"\"{a['says']}\"" for a in b["travaux"].values())


def etat(d):
    l = [f"⚠ {d.retard}: what follows dates from last time"] if d.retard else []
    l += [f"Here, branch {d.branche}: " + ("main branch: the steps don't write there without --main. Take a branch of your own, then --announce" if d.sur_principale else "no work announced. --announce, so the others know")] if not d.miennes else [f"Here, branch {d.branche}:"]
    l += [f"  {r}  \"{a['says']}\"" + (", finished" if a.get("done") else "") + (f", SEPARATE: {a['separate']}" if a.get("separate") else "") for r, a in d.miennes.items()]
    if x := d.en_cours():
        l.append(f"  not committed yet: {nommes(x)}")
    if d.principale and not d.contient("HEAD", REFS + d.principale):
        l.append(f"  {d.principale} has moved on: --pull brings it in too")
    if not d.autres:
        return [*l, "No other work announced."]
    l.append("The others:")
    for b in d.autres:
        for r, a in b["travaux"].items():
            l.append(f"  {r}  \"{a['says']}\"" + (", finished, not delivered yet" if a.get("done") else "") + f" · {b['branche']}, {age(b['quand'])}")
        l.append("      " + (f"SEPARATE: {b['aPart']}" if b["aPart"] else "already pulled here" if b["pris"] else "not pulled: here you are working separately" if d.a_part else "TO PULL") + (f"; touches {nommes(x)}" if (x := d.touches(b["ref"], "HEAD")) else ""))
        if x := d.croises(b):
            l.append(f"      ⚠ overlaps with here: {nommes(x)}")
    return l


def nouvelles(d):
    """In a few words, what comes with each tool's answer. Nothing to say: nothing."""
    miens, l = d.ici(), []
    neufs = [b for b in d.autres if not b["aPart"] and not b["pris"]] if not d.a_part else []
    l += [f"- To pull: {phrases(b)} ({b['branche']}, {age(b['quand'])})" + (f", touches {nommes(x)}" if (x := d.touches(b["ref"], "HEAD")) else "") for b in neufs]
    for b in d.autres:
        if x := d.croises(b):
            l.append(f"- Overlaps with {phrases(b)}{', separate' if b['aPart'] else ''}: {nommes(x)}")
    if d.sur_principale and (d.autres or miens):
        l.append(f"- Here, main branch ({d.branche}): together doesn't write there unless asked. To work with the others, take a branch of your own, then announce")
    elif not d.miennes and (d.autres or miens):
        l.append("- Your work isn't announced: the other agents don't see it (announce)")
    if not l:
        return []
    return ["Working together, on this app (together tool):", *l] + (["Commit the step in progress, then pull, before carrying on."] if neufs else []) + ([f"(not refreshed: {d.retard})"] if d.retard else [])


def ecrire(d, repere, a):
    f = f"{d.travaux}/{repere}.json"
    os.makedirs(os.path.join(d.racine, d.travaux), exist_ok=True)
    with open(os.path.join(d.racine, f), "w", encoding="utf-8") as s:
        json.dump(a, s, ensure_ascii=False, indent=1)
        s.write("\n")
    return f


def garder(d, fichiers, dit):
    """These files, and only them: the rest of the folder may belong to someone else."""
    d.git("add", "-A", "--", *fichiers)
    d.git("commit", "-q", "-m", dit, "--", *fichiers)


def envoyer(d):
    d.git("push", "-q", d.distant, f"HEAD:refs/heads/{d.branche}", delai=RESEAU)


def annoncer(d, dit, a_part):
    if a_part is None and d.a_part:
        raise Rate(f"this branch is separate ({d.a_part}): --rejoin first, or announce this one as separate too")
    if a_part is not None and [r for r, a in d.miennes.items() if not a.get("separate")]:
        raise Rate("a work with the others is already announced on this branch: to work separately, take a branch of your own")
    # A work the main branch received finished no longer has an announcement to keep.
    vieux = [f"{d.travaux}/{r}.json" for r, a in d.annonces(None).items() if d.chez_principale.get(r, {}).get("done")]
    for f in vieux:
        os.remove(os.path.join(d.racine, f))
    r = "T" + secrets.token_hex(2)
    garder(d, [*vieux, ecrire(d, r, {"says": dit, "branch": d.branche, **({"separate": a_part} if a_part is not None else {}), "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})], f"Work announced: {dit}")
    return r


def noter(d, repere, change):
    if repere not in d.miennes:
        raise Rate(f"{repere} isn't announced on this branch. Here: {', '.join(d.miennes) or 'nothing'}")
    with open(os.path.join(d.racine, d.travaux, repere + ".json"), encoding="utf-8") as s:
        a = renamed(json.load(s), "work")
    change(a)
    garder(d, [ecrire(d, repere, a)], f"Work {'finished' if a.get('done') else 'back with the others'}: {a['says']}")


def retirer(d, repere):
    if repere not in d.miennes:
        raise Rate(f"{repere} isn't announced on this branch. Here: {', '.join(d.miennes) or 'nothing'}")
    f = f"{d.travaux}/{repere}.json"
    os.remove(os.path.join(d.racine, f))
    garder(d, [f], f"Work abandoned: {d.miennes[repere]['says']}")


def fini(t):
    """This announcement, as written, is finished: under its new key or its former one."""
    try:
        return bool(renamed(json.loads(t), "work").get("done"))
    except (ValueError, AttributeError):
        return False


def en_fusion(d):
    return d.git("rev-parse", "-q", "--verify", "MERGE_HEAD", mou=True) is not None


def reunir_annonces(d):
    """The same announcement, changed on both sides: finished on one side, it is; tidied away on one side, it is."""
    for f in (d.git("diff", "--name-only", "--diff-filter=U") or "").splitlines():
        if d.annonce(f):
            nous, eux = (d.git("show", f":{k}:{f}", mou=True) for k in (2, 3))
            if nous and eux:
                d.git("checkout", "--ours" if fini(nous) else "--theirs", "--", f)
                d.git("add", "--", f)
            else:
                d.git("rm", "-q", "-f", "--", f)


def reunir_attente(d):
    """The pending list merges by its changes, not by its lines: two branches each number their own."""
    f = next((f for f in (d.git("diff", "--name-only", "--diff-filter=U") or "").splitlines() if f in d.f_attentes), None)
    if not f:
        return []
    try:
        base, nous, eux = (json.loads(d.git("show", f":{k}:{f}", mou=True) or "{}") for k in (1, 2, 3))
        t, dits = attente.reunir(base, nous, eux)
    except (ValueError, KeyError, TypeError):
        return []
    with open(os.path.join(d.racine, f), "w", encoding="utf-8") as s:
        json.dump(t, s, ensure_ascii=False, indent=1)
        s.write("\n")
    d.git("add", "--", f)
    return ["  pending list merged" + ("; " + ", ".join(dits) if dits else "")]


def prendre(d):
    if en_fusion(d):
        reste = (d.git("diff", "--name-only", "--diff-filter=U") or "").splitlines()
        raise Rate("a merge is already open here" + (f", with conflicts in {nommes(reste)}" if reste else ", with no conflict left") + ": settle it, git add, git commit, then run again")
    depart = d.git("rev-parse", "--short", "HEAD")
    l, tout = [f"⚠ {d.retard}: the others' latest work isn't seen"] if d.retard else [], d.a_prendre()
    for ref, dit in tout:
        # An earlier merge may have brought it in.
        if d.contient("HEAD", ref):
            l.append(f"✓ {dit}: came with the previous one")
            continue
        avant = d.git("rev-parse", "HEAD")
        d.git("merge", "--no-ff", "--no-edit", "-m", f"Pull {dit}", ref, mou=True)
        if en_fusion(d):
            reunir_annonces(d)
            l += reunir_attente(d)
            reste = (d.git("diff", "--name-only", "--diff-filter=U") or "").splitlines()
            if reste:
                b = next((b for b in d.autres if b["ref"] == ref), None)
                l += [f"✗ {dit}: conflict in {nommes(reste)}. The merge is open",
                      "  here: " + ("; ".join(f"\"{a['says']}\"" for a in d.miennes.values()) or "work not announced")]
                for f in reste[:NOMMES]:
                    l.append(f"  {f}, on the other side: " + (d.git("log", "-3", "--no-merges", "--format=%h \"%s\"", ref, "--not", avant, "--", f, mou=True) or "?").replace("\n", "; "))
                return [*l, "Keep both intentions" + (f"; ask the agent of branch {b['branche']}, still at work, if in doubt" if b and not all(a.get("done") for a in b["travaux"].values()) else "") + ". Then git add, git commit, and run --pull again."], 1
            d.git("commit", "-q", "--no-edit")
        elif not d.contient("HEAD", ref):
            raise Rate(" ".join([*l, f"{dit} can't be pulled: git refuses the merge, probably because of files not committed yet ({nommes(d.en_cours()) or 'none seen'}). Commit them first, with their paths"]))
        l.append(f"✓ {dit}: pulled")
    if tout and not [x for x in (d.git("diff", "--name-only", depart, "HEAD") or "").splitlines() if not d.annonce(x)]:
        return [*l, "Only announcements: the app hasn't changed. --push."], 0
    return [*l, f"Check that the app still holds, then --push. The effect of this pull: compare, with --before={depart}."] if tout else [*l, f"Nothing to pull: here you are working separately, and {d.principale} has nothing new." if d.a_part else "Nothing to pull: all the others' work is already here."], 0


def main():
    mots = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = {a.split("=", 1)[0][2:]: a.split("=", 1)[1] if "=" in a else "" for a in sys.argv[1:] if a.startswith("--")}
    if not mots or "help" in opt:
        sys.exit(__doc__)
    gestes = [g for g in GESTES if g in opt]
    if len(gestes) > 1 or (x := set(opt) - set(GESTES) - {"separate", "main"}):
        sys.exit("✗ one step at a time" if len(gestes) > 1 else f"✗ unknown option: {', '.join('--' + o for o in sorted(x))}")
    geste, reste = gestes[0] if gestes else None, mots[1:]
    if (geste in ("announce", "rejoin", "done", "drop")) != (len(reste) == 1) or (reste and not reste[0].strip()):
        sys.exit(f"✗ --{geste} needs a sentence or a ref, just one" if geste in ("announce", "rejoin", "done", "drop") else "✗ words without a step: " + ", ".join(reste))
    if "separate" in opt and (geste != "announce" or not opt["separate"].strip()):
        sys.exit("✗ --separate=\"<reason>\" goes with --announce, and gives the reason")
    if "main" in opt and geste not in ECRIVENT:
        sys.exit("✗ --main goes with a step that writes: " + ", ".join("--" + g for g in ECRIVENT))
    try:
        d, code = Depot(mots[0], reseau=geste != "news", complet=geste == "pull"), 0
        if geste in ECRIVENT and d.sur_principale and "main" not in opt:
            raise Rate(f"this is the main branch ({d.branche}): nothing was committed or pushed. Take a branch of your own"
                       " (git switch -c <name>), then run again; --main only if the person asked to work there")
        if geste == "news":
            print("\n".join(nouvelles(d)))
            return
        if geste == "pull":
            l, code = prendre(d)
            print("\n".join(l))
            sys.exit(code)
        if geste and en_fusion(d):
            raise Rate("a merge is open here: finish it first")
        if geste == "announce":
            print(f"Announced: {annoncer(d, reste[0].strip(), opt.get('separate'))}")
        elif geste == "rejoin":
            noter(d, reste[0], lambda a: a.pop("separate", None))
        elif geste == "drop":
            retirer(d, reste[0])
        elif geste == "done":
            noter(d, reste[0], lambda a: a.update(done=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())))
        if geste:
            try:
                envoyer(d)
            except Rate as x:
                raise Rate(f"nothing was sent, the others don't see it yet: {x}. If the branch moved on elsewhere: --pull, then --push")
            print(f"Pushed to {d.branche}.")
            d.lire()
            if geste == "drop":
                print("The commits stay on this branch; an agent who had already pulled them still has them: tell them.")
            if geste == "push" and (x := d.en_cours()):
                print(f"Left here, not committed: {nommes(x)}")
            if geste == "done" and (x := [b for b in d.autres if b["pris"] and not all(a.get("done") for a in b["travaux"].values())]):
                print(f"Already pulled here, and not finished: {'; '.join(map(phrases, x))}. Delivering this branch would deliver it too: the last one to finish delivers, or says so.")
        print("\n".join(etat(d)))
    except Rate as x:
        if geste == "news":
            return
        sys.exit(f"✗ {x}")


if __name__ == "__main__":
    main()
