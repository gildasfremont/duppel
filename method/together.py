#!/usr/bin/env python3
"""Several agents on the same app, in the cloud or on a machine: each knows who does what, pulls the others' work as it goes
and gives its own. Everything goes through git branches; no other system. Together by default; separately on request.

    python3 method/together.py <app.json>                 who is working, on what, what is left to pull, what overlaps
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
import fcntl, getpass, hashlib, json, os, secrets, subprocess, sys, time

import pending
from manifest import renamed, temporary

# The longest we wait for the remote repository, in seconds; beyond that, we answer with what we knew, and say so.
NETWORK = 20
# How many files a line names.
NAMED = 4
# The announcements' folder, and its former name: both are read; a project that has only the former one keeps writing there.
WORK, FORMER = "work", "travaux"
# The remote repository's branches are read here, set apart: the person's references don't move. Those received under the
# former name are moved here (tidy_refs).
REFS, REFS_BEFORE = "refs/duppel/", "refs/duppel/"
STEPS = ("announce", "pull", "push", "rejoin", "done", "drop", "news")
# Those that commit, merge or push.
WRITING = ("announce", "pull", "push", "rejoin", "done", "drop")


class Failed(Exception):
    pass


def age(t):
    m = max(0, int(time.time() - t)) // 60
    return "just now" if m < 1 else f"{m} min ago" if m < 60 else f"{m // 60} h ago" if m < 2880 else f"{m // 1440} days ago"


def named(l):
    l = sorted(l)
    return ", ".join(l[:NAMED]) + (f" and {len(l) - NAMED} more" if len(l) > NAMED else "")


class Repo:
    def __init__(self, manifest, network=True, complete=False):
        """`reseau`: receive the remote repository's branches; otherwise, read again those of the last call. `complet`: complete
        a shallow copy, which a merge needs."""
        self.folder = os.path.dirname(os.path.realpath(manifest))
        self.root = self.folder
        r = self.git("rev-parse", "--show-toplevel", soft=True)
        if r is None:
            raise Failed("the app isn't in a git repository: nothing to share")
        self.root = os.path.realpath(r)
        here = os.path.relpath(self.folder, self.root)
        keep_former = os.path.isdir(os.path.join(self.folder, FORMER)) and not os.path.isdir(os.path.join(self.folder, WORK))
        self.work_dir = os.path.normpath(os.path.join(here, FORMER if keep_former else WORK))
        self.all_work = [os.path.normpath(os.path.join(here, n)) for n in (WORK, FORMER)]
        self.pending_file = os.path.normpath(os.path.join(here, pending.file_name(self.folder)))
        self.pending_files = {os.path.normpath(os.path.join(here, n)) for n in (pending.FILE, pending.FORMER)}
        self.branch = self.git("symbolic-ref", "--short", "-q", "HEAD", soft=True)
        if not self.branch:
            raise Failed("no branch here (detached HEAD): switch to one first")
        remotes = (self.git("remote") or "").split()
        if not remotes:
            raise Failed("this repository has no remote: the others would see nothing")
        self.remote = self.git("config", f"branch.{self.branch}.remote", soft=True)
        self.remote = self.remote if self.remote in remotes else "origin" if "origin" in remotes else remotes[0]
        self.tidy_refs()
        self.lag = self.receive(complete) if network else None
        head = self.git("symbolic-ref", "--short", "-q", f"refs/remotes/{self.remote}/HEAD", soft=True)
        names = [*([head.split("/", 1)[1]] if head else []), "main", "master"]
        self.main_branch = next((n for n in names if self.exists(REFS + n)), None)
        # Without news from the remote repository, main and master are main by their name.
        self.on_main_branch = self.branch == self.main_branch or (self.main_branch is None and self.branch in ("main", "master"))
        self.read()

    def git(self, *a, soft=False, timeout=None):
        """The output, or None with `mou` if git refuses."""
        try:
            r = subprocess.run(["git", "-c", "core.quotepath=off", "-C", self.root, *a], capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                               timeout=timeout, env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"})
        except subprocess.TimeoutExpired:
            raise Failed(f"the remote repository didn't answer in {timeout} s (NETWORK, together.py)")
        if r.returncode and not soft:
            raise Failed(f"git {a[0]}: " + " ".join((r.stderr.strip() or r.stdout.strip() or f"code {r.returncode}").split())[:400])
        return None if r.returncode else r.stdout.strip()

    def tidy_refs(self):
        """The branches received before 1 January 2027, under refs/duppel/, move to refs/duppel/ where it doesn't have them yet:
        without the network, the last news stays known."""
        if REFS_BEFORE == REFS:  # a copy where both names were made one
            return
        before = (self.git("for-each-ref", "--format=%(objectname) %(refname)", REFS_BEFORE, soft=True) or "").splitlines()
        orders = [f"create {REFS}{r[len(REFS_BEFORE):]} {h}\n" for h, r in (l.split(" ", 1) for l in before) if not self.exists(REFS + r[len(REFS_BEFORE):])]
        orders += [f"delete {r} {h}\n" for h, r in (l.split(" ", 1) for l in before)]
        if orders:
            subprocess.run(["git", "-C", self.root, "update-ref", "--stdin"], input="".join(orders), text=True, capture_output=True)

    def exists(self, ref):
        return self.git("rev-parse", "-q", "--verify", ref + "^{commit}", soft=True) is not None

    def contains(self, a, b):
        """`a` already has all of `b`'s work."""
        return self.git("merge-base", "--is-ancestor", b, a, soft=True) is not None

    def receive(self, complete):
        """The remote repository's branches. A shallow copy (the cloud makes them) is completed for a merge: without a common
        ancestor, nothing merges."""
        common = os.path.realpath(os.path.join(self.root, self.git("rev-parse", "--git-common-dir")))
        # Two agents on the same copy: each in turn, otherwise git refuses the second.
        with open(temporary(f"ensemble-{getpass.getuser()}-{hashlib.sha256(common.encode()).hexdigest()[:12]}"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            unshallow = ["--unshallow"] if complete and self.git("rev-parse", "--is-shallow-repository") == "true" else []
            try:
                self.git("fetch", "-q", "--no-tags", "--prune", *unshallow, "--no-write-fetch-head", self.remote, f"+refs/heads/*:{REFS}*", timeout=NETWORK)
            except Failed as x:
                return str(x)

    def is_announcement(self, f):
        """This file is an announcement, under either folder name."""
        return any(f.startswith(t + "/") for t in self.all_work)

    def announcements(self, where):
        """{ref: announcement} as they are in this branch; without a branch, in the folder. Both folder names are read."""
        l, texts = {}, []
        for t in self.all_work:
            if where is None:
                d = os.path.join(self.root, t)
                texts += [(x, open(os.path.join(d, x), encoding="utf-8").read()) for x in (os.listdir(d) if os.path.isdir(d) else []) if x.endswith(".json")]
            else:
                names = (self.git("ls-tree", "--name-only", where, t + "/", soft=True) or "").splitlines()
                texts += [(os.path.basename(n), self.git("show", f"{where}:{n}", soft=True) or "") for n in names if n.endswith(".json")]
        for n, t in texts:
            try:
                a = renamed(json.loads(t), "work")
                l[n[:-5]] = {"says": str(a["says"]), "branch": str(a["branch"]), **{k: a[k] for k in ("separate", "done") if a.get(k)}}
            except (ValueError, KeyError, TypeError):
                continue
        return l

    def delivered(self, ref):
        """The main branch received it finished, even if it has tidied it away since, and even through a merge that squashes the commits."""
        if ref in self.main_announced:
            return bool(self.main_announced[ref].get("done"))
        return bool(self.main_branch and self.git("log", "-1", "--format=%H", REFS + self.main_branch, "--", *(f"{t}/{ref}.json" for t in self.all_work)))

    def read(self):
        self.main_announced = self.announcements(REFS + self.main_branch) if self.main_branch else {}
        self.mine = {r: a for r, a in self.announcements(None).items() if a["branch"] == self.branch and not self.delivered(r)}
        self.all = []
        branches = [l.split(" ", 1) for l in (self.git("for-each-ref", "--sort=committerdate", "--format=%(committerdate:unix) %(refname)", REFS) or "").splitlines()]
        for t, ref in branches:
            name = ref[len(REFS):]
            l = {r: a for r, a in self.announcements(ref).items() if a["branch"] == name and not self.delivered(r)}
            if l:
                self.all.append({"branch": name, "ref": ref, "when": int(t), "works": l, "separate": next((a["separate"] for a in l.values() if a.get("separate")), None),
                                    "pulled": self.contains("HEAD", ref), "files": self.touches(ref)})
        self.others = [b for b in self.all if b["branch"] != self.branch]
        self.separate = next((a["separate"] for a in self.mine.values() if a.get("separate")), None)

    def touches(self, ref, without=None):
        """The files this branch changed itself, without those it pulled from the others; `sans`: nor what another one already has."""
        since = ([f"^{REFS}{self.main_branch}"] if self.main_branch else []) + ([f"^{without}"] if without else [])
        l = self.git("log", "--first-parent", "--no-merges", "--format=", "--name-only", ref, *since, soft=True) or ""
        # Announcements never overlap, and the pending list merges by itself.
        return {x for x in l.splitlines() if x and not self.is_announcement(x) and x not in self.pending_files}

    def here(self):
        """The files changed here: committed on this branch, or not yet."""
        return self.touches("HEAD") | set(self.in_progress()) - self.pending_files

    def overlapping(self, b):
        """The files changed here and there, which neither side has pulled yet."""
        return (self.touches("HEAD", b["ref"]) | set(self.in_progress()) - self.pending_files) & self.touches(b["ref"], "HEAD")

    def in_progress(self):
        l = (self.git("status", "--porcelain", "-z", "--no-renames") or "").split("\0")
        # git() strips the leading space of the first line: the name starts after the first blank.
        return [x.strip().split(" ", 1)[1].strip() for x in l if x.strip() and not any(f"{t}/" in x for t in self.all_work)]

    def to_pull(self):
        """[(ref, sentence)]: the same branch elsewhere, the main one, then the other works, from oldest to newest."""
        l = [(REFS + self.branch, f"this same branch, pushed from elsewhere ({self.branch})")] if self.exists(REFS + self.branch) else []
        l += [(REFS + self.main_branch, self.main_branch)] if self.main_branch and self.main_branch != self.branch else []
        if not self.separate:
            l += [(b["ref"], f"{sentences(b)} ({b['branch']})") for b in self.others if not b["separate"]]
        return [(r, d) for r, d in l if not self.contains("HEAD", r)]


def sentences(b):
    return "; ".join(f"\"{a['says']}\"" for a in b["works"].values())


def status(d):
    l = [f"⚠ {d.lag}: what follows dates from last time"] if d.lag else []
    l += [f"Here, branch {d.branch}: " + ("main branch: the steps don't write there without --main. Take a branch of your own, then --announce" if d.on_main_branch else "no work announced. --announce, so the others know")] if not d.mine else [f"Here, branch {d.branch}:"]
    l += [f"  {r}  \"{a['says']}\"" + (", finished" if a.get("done") else "") + (f", SEPARATE: {a['separate']}" if a.get("separate") else "") for r, a in d.mine.items()]
    if x := d.in_progress():
        l.append(f"  not committed yet: {named(x)}")
    if d.main_branch and not d.contains("HEAD", REFS + d.main_branch):
        l.append(f"  {d.main_branch} has moved on: --pull brings it in too")
    if not d.others:
        return [*l, "No other work announced."]
    l.append("The others:")
    for b in d.others:
        for r, a in b["works"].items():
            l.append(f"  {r}  \"{a['says']}\"" + (", finished, not delivered yet" if a.get("done") else "") + f" · {b['branch']}, {age(b['when'])}")
        l.append("      " + (f"SEPARATE: {b['separate']}" if b["separate"] else "already pulled here" if b["pulled"] else "not pulled: here you are working separately" if d.separate else "TO PULL") + (f"; touches {named(x)}" if (x := d.touches(b["ref"], "HEAD")) else ""))
        if x := d.overlapping(b):
            l.append(f"      ⚠ overlaps with here: {named(x)}")
    return l


def news(d):
    """In a few words, what comes with each tool's answer. Nothing to say: nothing."""
    here_files, l = d.here(), []
    fresh = [b for b in d.others if not b["separate"] and not b["pulled"]] if not d.separate else []
    l += [f"- To pull: {sentences(b)} ({b['branch']}, {age(b['when'])})" + (f", touches {named(x)}" if (x := d.touches(b["ref"], "HEAD")) else "") for b in fresh]
    for b in d.others:
        if x := d.overlapping(b):
            l.append(f"- Overlaps with {sentences(b)}{', separate' if b['separate'] else ''}: {named(x)}")
    if d.on_main_branch and (d.others or here_files):
        l.append(f"- Here, main branch ({d.branch}): together doesn't write there unless asked. To work with the others, take a branch of your own, then announce")
    elif not d.mine and (d.others or here_files):
        l.append("- Your work isn't announced: the other agents don't see it (announce)")
    if not l:
        return []
    return ["Working together, on this app (together tool):", *l] + (["Commit the step in progress, then pull, before carrying on."] if fresh else []) + ([f"(not refreshed: {d.lag})"] if d.lag else [])


def write(d, ref, a):
    f = f"{d.work_dir}/{ref}.json"
    os.makedirs(os.path.join(d.root, d.work_dir), exist_ok=True)
    with open(os.path.join(d.root, f), "w", encoding="utf-8") as s:
        json.dump(a, s, ensure_ascii=False, indent=1)
        s.write("\n")
    return f


def commit_files(d, files, says):
    """These files, and only them: the rest of the folder may belong to someone else."""
    d.git("add", "-A", "--", *files)
    d.git("commit", "-q", "-m", says, "--", *files)


def push(d):
    d.git("push", "-q", d.remote, f"HEAD:refs/heads/{d.branch}", timeout=NETWORK)


def announce(d, says, separate):
    if separate is None and d.separate:
        raise Failed(f"this branch is separate ({d.separate}): --rejoin first, or announce this one as separate too")
    if separate is not None and [r for r, a in d.mine.items() if not a.get("separate")]:
        raise Failed("a work with the others is already announced on this branch: to work separately, take a branch of your own")
    # A work the main branch received finished no longer has an announcement to keep.
    old = [f"{d.work_dir}/{r}.json" for r, a in d.announcements(None).items() if d.main_announced.get(r, {}).get("done")]
    for f in old:
        os.remove(os.path.join(d.root, f))
    r = "T" + secrets.token_hex(2)
    commit_files(d, [*old, write(d, r, {"says": says, "branch": d.branch, **({"separate": separate} if separate is not None else {}), "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})], f"Work announced: {says}")
    return r


def mark(d, ref, change):
    if ref not in d.mine:
        raise Failed(f"{ref} isn't announced on this branch. Here: {', '.join(d.mine) or 'nothing'}")
    with open(os.path.join(d.root, d.work_dir, ref + ".json"), encoding="utf-8") as s:
        a = renamed(json.load(s), "work")
    change(a)
    commit_files(d, [write(d, ref, a)], f"Work {'finished' if a.get('done') else 'back with the others'}: {a['says']}")


def drop(d, ref):
    if ref not in d.mine:
        raise Failed(f"{ref} isn't announced on this branch. Here: {', '.join(d.mine) or 'nothing'}")
    f = f"{d.work_dir}/{ref}.json"
    os.remove(os.path.join(d.root, f))
    commit_files(d, [f], f"Work abandoned: {d.mine[ref]['says']}")


def finished(t):
    """This announcement, as written, is finished: under its new key or its former one."""
    try:
        return bool(renamed(json.loads(t), "work").get("done"))
    except (ValueError, AttributeError):
        return False


def merging(d):
    return d.git("rev-parse", "-q", "--verify", "MERGE_HEAD", soft=True) is not None


def merge_announcements(d):
    """The same announcement, changed on both sides: finished on one side, it is; tidied away on one side, it is."""
    for f in (d.git("diff", "--name-only", "--diff-filter=U") or "").splitlines():
        if d.is_announcement(f):
            ours, theirs = (d.git("show", f":{k}:{f}", soft=True) for k in (2, 3))
            if ours and theirs:
                d.git("checkout", "--ours" if finished(ours) else "--theirs", "--", f)
                d.git("add", "--", f)
            else:
                d.git("rm", "-q", "-f", "--", f)


def merge_pending(d):
    """The pending list merges by its changes, not by its lines: two branches each number their own."""
    f = next((f for f in (d.git("diff", "--name-only", "--diff-filter=U") or "").splitlines() if f in d.pending_files), None)
    if not f:
        return []
    try:
        base, ours, theirs = (json.loads(d.git("show", f":{k}:{f}", soft=True) or "{}") for k in (1, 2, 3))
        t, notes = pending.merge(base, ours, theirs)
    except (ValueError, KeyError, TypeError):
        return []
    with open(os.path.join(d.root, f), "w", encoding="utf-8") as s:
        json.dump(t, s, ensure_ascii=False, indent=1)
        s.write("\n")
    d.git("add", "--", f)
    return ["  pending list merged" + ("; " + ", ".join(notes) if notes else "")]


def pull(d):
    if merging(d):
        left = (d.git("diff", "--name-only", "--diff-filter=U") or "").splitlines()
        raise Failed("a merge is already open here" + (f", with conflicts in {named(left)}" if left else ", with no conflict left") + ": settle it, git add, git commit, then run again")
    start = d.git("rev-parse", "--short", "HEAD")
    l, all_refs = [f"⚠ {d.lag}: the others' latest work isn't seen"] if d.lag else [], d.to_pull()
    for ref, says in all_refs:
        # An earlier merge may have brought it in.
        if d.contains("HEAD", ref):
            l.append(f"✓ {says}: came with the previous one")
            continue
        before = d.git("rev-parse", "HEAD")
        d.git("merge", "--no-ff", "--no-edit", "-m", f"Pull {says}", ref, soft=True)
        if merging(d):
            merge_announcements(d)
            l += merge_pending(d)
            left = (d.git("diff", "--name-only", "--diff-filter=U") or "").splitlines()
            if left:
                b = next((b for b in d.others if b["ref"] == ref), None)
                l += [f"✗ {says}: conflict in {named(left)}. The merge is open",
                      "  here: " + ("; ".join(f"\"{a['says']}\"" for a in d.mine.values()) or "work not announced")]
                for f in left[:NAMED]:
                    l.append(f"  {f}, on the other side: " + (d.git("log", "-3", "--no-merges", "--format=%h \"%s\"", ref, "--not", before, "--", f, soft=True) or "?").replace("\n", "; "))
                return [*l, "Keep both intentions" + (f"; ask the agent of branch {b['branch']}, still at work, if in doubt" if b and not all(a.get("done") for a in b["works"].values()) else "") + ". Then git add, git commit, and run --pull again."], 1
            d.git("commit", "-q", "--no-edit")
        elif not d.contains("HEAD", ref):
            raise Failed(" ".join([*l, f"{says} can't be pulled: git refuses the merge, probably because of files not committed yet ({named(d.in_progress()) or 'none seen'}). Commit them first, with their paths"]))
        l.append(f"✓ {says}: pulled")
    if all_refs and not [x for x in (d.git("diff", "--name-only", start, "HEAD") or "").splitlines() if not d.is_announcement(x)]:
        return [*l, "Only announcements: the app hasn't changed. --push."], 0
    return [*l, f"Check that the app still holds, then --push. The effect of this pull: compare, with --before={start}."] if all_refs else [*l, f"Nothing to pull: here you are working separately, and {d.main_branch} has nothing new." if d.separate else "Nothing to pull: all the others' work is already here."], 0


def main():
    words = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = {a.split("=", 1)[0][2:]: a.split("=", 1)[1] if "=" in a else "" for a in sys.argv[1:] if a.startswith("--")}
    if not words or "help" in opt:
        sys.exit(__doc__)
    steps = [g for g in STEPS if g in opt]
    if len(steps) > 1 or (x := set(opt) - set(STEPS) - {"separate", "main"}):
        sys.exit("✗ one step at a time" if len(steps) > 1 else f"✗ unknown option: {', '.join('--' + o for o in sorted(x))}")
    step, left = steps[0] if steps else None, words[1:]
    if (step in ("announce", "rejoin", "done", "drop")) != (len(left) == 1) or (left and not left[0].strip()):
        sys.exit(f"✗ --{step} needs a sentence or a ref, just one" if step in ("announce", "rejoin", "done", "drop") else "✗ words without a step: " + ", ".join(left))
    if "separate" in opt and (step != "announce" or not opt["separate"].strip()):
        sys.exit("✗ --separate=\"<reason>\" goes with --announce, and gives the reason")
    if "main" in opt and step not in WRITING:
        sys.exit("✗ --main goes with a step that writes: " + ", ".join("--" + g for g in WRITING))
    try:
        d, code = Repo(words[0], network=step != "news", complete=step == "pull"), 0
        if step in WRITING and d.on_main_branch and "main" not in opt:
            raise Failed(f"this is the main branch ({d.branch}): nothing was committed or pushed. Take a branch of your own"
                       " (git switch -c <name>), then run again; --main only if the person asked to work there")
        if step == "news":
            print("\n".join(news(d)))
            return
        if step == "pull":
            l, code = pull(d)
            print("\n".join(l))
            sys.exit(code)
        if step and merging(d):
            raise Failed("a merge is open here: finish it first")
        if step == "announce":
            print(f"Announced: {announce(d, left[0].strip(), opt.get('separate'))}")
        elif step == "rejoin":
            mark(d, left[0], lambda a: a.pop("separate", None))
        elif step == "drop":
            drop(d, left[0])
        elif step == "done":
            mark(d, left[0], lambda a: a.update(done=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())))
        if step:
            try:
                push(d)
            except Failed as x:
                raise Failed(f"nothing was sent, the others don't see it yet: {x}. If the branch moved on elsewhere: --pull, then --push")
            print(f"Pushed to {d.branch}.")
            d.read()
            if step == "drop":
                print("The commits stay on this branch; an agent who had already pulled them still has them: tell them.")
            if step == "push" and (x := d.in_progress()):
                print(f"Left here, not committed: {named(x)}")
            if step == "done" and (x := [b for b in d.others if b["pulled"] and not all(a.get("done") for a in b["works"].values())]):
                print(f"Already pulled here, and not finished: {'; '.join(map(sentences, x))}. Delivering this branch would deliver it too: the last one to finish delivers, or says so.")
        print("\n".join(status(d)))
    except Failed as x:
        if step == "news":
            return
        sys.exit(f"✗ {x}")


if __name__ == "__main__":
    main()
