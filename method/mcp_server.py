#!/usr/bin/env python3
"""Düppel over MCP: a project asks for the method and its checks without knowing about this folder. Standard library only.

    claude mcp add --scope user duppel -- python3 <this folder>/mcp_server.py       for every project on a machine
    the `install` tool                                                              for one project, wherever it is opened

Each tool runs the program of this folder that bears its name, and returns its output. The former tool names, in French, are still listed and still answer (former-names.json). A red check is not a server
failure: it shows in the output, with its exit code."""
import base64, hashlib, json, os, re, shutil, signal, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
COPY = "COPY.json"
START = """Düppel tests a Mac app whose interface is a web page: the interface on Linux or on a Mac, in front of a fake Mac; the real core on a Mac, as a hidden app.

1. Check that the app suits it: guide("The architecture it requires"), then guide("Apps it doesn't suit"). Say so if it doesn't.
2. Look first at the tests the project already has: Düppel adds to them, and only replaces what it does better.
3. configure(manifest), even if the manifest doesn't exist yet: what is in place, what is left to do, in order. Run it again after each setting. It is the same step for an app already connected that is being updated.
4. install(project): the copy travels with the project, all the way to the cloud.
5. Write one object and one action, end to end, before the others: guide("Using it for another app"). The model is in example/, next to method/.
6. On a Mac: mac_side, with record the first time. Without a Mac: hand this step to a session that has one, then carry on.
7. Everywhere: fake_mac, then interface; then each of them with mutate, to know that the test catches faults.

Whatever leaves the app (sending, signing in, microphone, device, permission) doesn't work in the cloud, and that is expected. Simulate it, success and failures, without waiting to be asked: guide("Simulating the outside world"). Also prepare plausible data and what it takes to fill in sign-ins and forms: guide("Made-up data"). These are suggestions: if the person wants something else, do as they wish.

Once the app is connected, at every change, without waiting to be asked:
- on arrival, on a branch of your own: together with announce, so the other agents know; then pull and push at each small step: guide("Working together"). Each step commits and pushes this branch; on the main branch it refuses unless the person asked;
- before: plan, to tell the person, in one line and before touching the code, whether their note is settled right away in the web or needs a rebuild. Never start a rebuild without their consent: guide("Know before you change");
- to review the whole interface, or to look for what is wrong before knowing where: tour, which shows every screen on contact sheets, in each setting of the manifest; then inconsistencies, which brings together what is said or drawn in two ways;
- during: drive, to take the controls (pointer, keyboard, window or full screen) and see the effect of what you just wrote;
- after: compare, stating the expectation first. Nothing should change (expect "none"): the tool decides. A change is intended (expect "change", and where to say where): look at each difference and its image, and judge whether it is the requested change, and only that. With quick between two edits, without it before delivering;
- before delivering: interface, and show the person the before | after images;
- at each version, if the app has a website or release notes: screenshots, which retakes its screenshots;
- on a Mac where the app is built: drive with real, and the real app answers; nothing to add to it, whatever it can't do is simulated: guide("Connected to the real app");
- for the person to try it themselves: on their machine, window, and give them the address; from the cloud, window with folder, publish it and give them the link.

Never loosen a rule or touch up a recording to make a test pass. If method/ doesn't suit the app, or if a test is wrong, don't work around it, and tell the person: guide("Suggesting an improvement")."""

# Received by every session as soon as it connects, without calling anything: so the rule lives here, and the details in the skill and the guide.
INSTRUCTIONS = """To test a Mac app without taking over the screen, including from the cloud. Call `guide` first. To connect an app, or update it to a new Düppel: `configure`, which says what it is missing.

Other agents may be working on the same app, here, in the cloud or on another machine. Together by default, with the `together` tool, on a branch of your own: `announce` before changing anything; `pull` the others' work before each small step and, once that step is committed and the app is checked to hold, `push`; `done` at the end. Each step commits and pushes the current branch, and the announced sentence becomes a file and a commit message, public if the repository is: the first time, tell the person. On the main branch, `together` refuses: take another branch, and use `main` only if the person asked to work there. A conflict is settled right away, keeping both intentions. Only work separately (`separate`) if the person asked for it; if it would be safer, suggest it to them. The other tools don't reach the network: the news they give dates from the last call to `together`.

When a person comments on an app whose interface is a web page, BEFORE touching the code: call `plan` (all their notes in one call), then write to them at once, in a message and before any other tool, one line per note: whether it is settled right away in the web or needs a rebuild. Saying it in the final report is too late: they don't prepare for it the same way.
- Instant: do it without waiting.
- Rebuild: don't build without their consent; list them with `pending`; they read them in the bar of the test page and give their go there, whenever they want.
- Both: show the web part first, saying that the rest is simulated.
- Unknown: read the core's code before announcing.
If a rebuild turns up along the way, stop and say so. Don't hide in the web a piece of data or a rule that belongs to the core.

An action that leaves the app (sending, signing in, saving) must not stay dead in the test page: simulate it, failures included, and say so. See `guide` ("Simulating the outside world", "Made-up data")."""

MANIFEST = {"type": "string", "description": "Absolute path of the app's manifest (app.json)"}
MUTATE = {"type": "boolean", "description": "Plant a deliberate break for each rule: each one must be caught"}


def tool(name, says, fields, required=(), read_only=False):
    return {"name": name, "description": says, "inputSchema": {"type": "object", "properties": fields, "required": list(required)},
            "annotations": {"readOnlyHint": read_only, "destructiveHint": False}}


TOOLS = [
    tool("guide", "Where to start to test a Mac app without taking over the screen, including from the cloud. Call it first. With `topic`, one section of the method.",
         {"topic": {"type": "string", "description": "The title of a section, or part of that title"}}, read_only=True),
    tool("configure", "Connects an app to Düppel, or brings it up to date after an update: the same step. Reads the manifest as it is and says, setting by setting, what is in place, what is left to do and what is a choice, with the section of the guide. Runs and changes nothing. A fraction of a second.",
         {"manifest": {"type": "string", "description": "Absolute path of the app's manifest (app.json); it may not exist yet"}}, ["manifest"], True),
    tool("install", "Copies Düppel into a project (tools/duppel, or where an earlier copy already is), puts its skill in place (.claude/skills) and declares it in its .mcp.json: cloud sessions then have it too. Run again, it updates the copy without overwriting a file that was edited.",
         {"project": {"type": "string", "description": "Absolute path of the project's root"}}, ["project"]),
    tool("plan", "Before changing anything: says, note by note, whether it is settled right away in the web interface, needs a rebuild, or both, with the sentence to tell the person. Call it as soon as they comment on the app, before touching the code, and before building. Runs and changes nothing. A fraction of a second.",
         {"manifest": MANIFEST, "notes": {"type": "array", "description": "One per note from the person", "items": {"type": "object", "required": ["note"], "properties": {
             "note": {"type": "string", "description": "The note, in a few words"},
             "needs": {"type": "array", "items": {"type": "string"}, "description": "The contract names it needs, including those not in it yet: object (tasks), field (tasks.note), action (task.move), argument (task.move.list). Empty if it only touches the look"},
             "files": {"type": "array", "items": {"type": "string"}, "description": "The files you plan to change, from the project's root"}}}},
          "since": {"type": "string", "description": "Also classify the files already changed since this commit (HEAD: not committed yet), to see whether a rebuild slipped in along the way"}}, ["manifest"], True),
    tool("pending", "The changes that are not in the app yet, web or rebuild. The person reads them in the bar of the test page and gives their go there, without the conversation summing them up. List each one as soon as it is announced; without op, read the list and the go's given. A fraction of a second.",
         {"manifest": MANIFEST, "op": {"type": "string", "enum": ["add", "written", "go", "done", "remove"], "description": "add: what holds the changes, in the person's words. written: their code is now written. go: only if the person has just said so in the conversation, never on your own; without what, all of them. done: in the app, leaves the list; without what, those that had their go. remove: abandoned"},
          "what": {"type": "array", "items": {"type": "string"}, "description": "The changes to add, or the refs (M1, M2…)"},
          "notWritten": {"type": "boolean", "description": "With add: the code isn't written yet"},
          "webOnly": {"type": "boolean", "description": "With add: web only, nothing to rebuild. Without it, the change carries the Mac icon"}}, ["manifest"]),
    tool("together", "Several agents working on the same app, cloud and machines alike, through git branches. Always reaches the remote repository and receives its branches, set apart (refs/duppel/*). Without op: who is working, on what, what is left to pull, what overlaps; nothing else is written. Announce yourself before changing anything; pull then push at each committed small step. A step commits (the announcement alone, or the merge of the others' work) and pushes the current branch, never another one; on the main branch it refuses without `main`. A few seconds.",
         {"manifest": MANIFEST, "op": {"type": "string", "enum": ["announce", "pull", "push", "rejoin", "done", "drop"], "description": "announce: what states the work in one sentence. pull: merges the others' work here; a conflict stays open, to settle right away keeping both intentions. push: the step is committed and the app holds. rejoin: a separate work (what: its ref) comes back with the others. done: finished (what: its ref). drop: abandoned, nobody will take it any more (what: its ref)"},
          "what": {"type": "array", "items": {"type": "string"}, "maxItems": 1, "description": "The sentence to announce, in the person's words, or a ref (T1a2b)"},
          "separate": {"type": "string", "description": "With announce, and only if the person asked for separate work: the reason. Nobody will pull it"},
          "main": {"type": "boolean", "description": "With an op, and only if the person asked to work on the main branch: it commits there and pushes it"}}, ["manifest"]),
    tool("fake_mac", "Checks that the fake Mac answers like the real one. A few seconds, with or without a Mac.", {"manifest": MANIFEST, "mutate": MUTATE}, ["manifest"], True),
    tool("interface", "Tests the real interface with the mouse in WebKit, in front of the fake Mac: everything clickable, in each scene and each window shape. One to several minutes, with or without a Mac. Doesn't take over the screen.",
         {"manifest": MANIFEST, "scenes": {"type": "array", "items": {"type": "string"}, "description": "Only these scenes; without, all of them"}, "mutate": MUTATE}, ["manifest"], True),
    tool("compare", "Compares the interface before and after a change: screens, words, commands, effect of clicks. Say first whether a difference is expected. Returns the differences in words and in before | after images: the session judges which were intended. Run it at every change. A few seconds with quick, with or without a Mac.",
         {"manifest": MANIFEST, "expect": {"type": "string", "enum": ["none", "change"], "description": "none: nothing should change, the tool decides. change: a change is intended, the session judges"},
          "where": {"type": "array", "items": {"type": "string"}, "description": "The scenes where the difference is intended; a difference elsewhere is a fault"},
          "scenes": {"type": "array", "items": {"type": "string"}, "description": "Only look at these scenes; without, all of them"},
          "quick": {"type": "boolean", "description": "Screens only, without the clicks"},
          "before": {"type": "string", "description": "A commit, a branch, or the path of another copy's app.json; without, the last commit"}, "mutate": MUTATE}, ["manifest"], True),
    tool("tour", "Shows every screen at a glance, on contact sheets: each scene of the recording, in each setting the app declares (size, theme, language, and its own). To review the whole interface, or to look for what is wrong before knowing where. No Mac needed. Returns the first sheets, the path of the others and a page for the person. From a few seconds to a minute; combine multiplies the screens.",
         {"manifest": MANIFEST, "scenes": {"type": "array", "items": {"type": "string"}, "description": "Only these scenes; without, all of them"},
          "pin": {"type": "object", "additionalProperties": {"type": "string"}, "description": "Start from these values, {setting: value}: {\"language\": \"en-US\", \"size\": \"smallest\"}"},
          "combine": {"type": "boolean", "description": "Every combination; without, one setting changes at a time"},
          "out": {"type": "string", "description": "Absolute path of the folder to write: new, empty, or a tour already made; without, the machine's temporary folder"}}, ["manifest"], True),
    tool("screenshots", "Retakes an app's screenshots for its website or release notes: a captures.json file describes what you want to see (a scene, gestures, a size, a setting), the tool takes the images. Run it at each version. Only writes those that change, and says which. Without opening the app; on a Mac to publish (the fonts). A few seconds. Writing the file: guide(\"Screenshots for each version\").",
         {"manifest": {"type": "string", "description": "Absolute path of captures.json (not app.json: it names it)"},
          "names": {"type": "array", "items": {"type": "string"}, "description": "Only these screenshots; without, all of them"},
          "version": {"type": "string", "description": "A tag, a branch or a commit: the interface as it was then"},
          "out": {"type": "string", "description": "Absolute path of the folder to write; without, the file's own folder"},
          "check": {"type": "boolean", "description": "Write nothing: only say which images are out of date"}}, ["manifest"]),
    tool("inconsistencies", "Brings together what is said or drawn in two ways in the interface: times, dates, durations, signs, capitals; a command of the same name, titles, buttons, alignments that are almost the same. In every scene and each language of the manifest. Returns each case in words and in an image, the ways side by side: the session judges which were intended. For a review, before delivering a new screen. No Mac needed, under a minute.",
         {"manifest": MANIFEST, "scenes": {"type": "array", "items": {"type": "string"}, "description": "Only these scenes; without, all of them"}, "mutate": MUTATE}, ["manifest"], True),
    tool("drive", "Takes the controls of the app's interface: pointer, keyboard, in a window of any size or full screen. It stays open from one call to the next. Returns the effect of each gesture and an image; without gestures, also everything that is simulated and the data sets. A second or two once open.",
         {"manifest": MANIFEST, "gestures": {"type": "array", "items": {"type": "string"}, "description": "In order; without, just look. click <name> or click <x> <y> (also double, right, hover); drag <x> <y> <x2> <y2>, or drag <name> > <name>; type <text>; key <Enter, Escape, Cmd+Z…>; scroll <pixels> [<x> <y>]; full (full screen); window (back from it); titlebar (in full screen, bring down or put away the title bar with the three dots); size <w> <h>; screen <w> <h>; scene <name>; read <object>; outcome <action> > <outcome> (how a simulated action reacts, failures included); fill <set> (the fields, with made-up data); finish (take the simulations to their end); run <action> <args JSON> (without going through the screen); close. The former French words (clic, taper…) still work"},
          "real": {"type": "boolean", "description": "On the Mac where the app is built: it answers itself, hidden, instead of the fake Mac. An action that acts outside the app stays simulated, except: outcome <action> > for real"}}, ["manifest"]),
    tool("window", "For a person to use the interface themselves, in their browser, in a resizable window or full screen. Without folder, on the person's machine: returns the address of the test page, a single one per machine, where each branch has its page, updated live, and where \"Together\" brings together the work in progress. With folder, from the cloud: writes the interface as files, a static copy, to publish afterwards as a private page, the whole folder, index.html as the entry.",
         {"manifest": MANIFEST, "folder": {"type": "string", "description": "Absolute path of the folder to write: new, empty, or an export already made. Without it, the page opens on this machine"}}, ["manifest"]),
    tool("symbols", "Draws the system symbols (SF Symbols) the interface asks the app for, and keeps them with it: the test page then shows them everywhere, even in the cloud. Needs a Mac. Run it again when a test reports one not drawn yet. A second or two, without taking over the screen.",
         {"manifest": MANIFEST}, ["manifest"]),
    tool("mac_side", "Checks the contract on the real app, hidden. Needs a Mac and the app already built.",
         {"manifest": MANIFEST, "mutate": MUTATE, "record": {"type": "boolean", "description": "Rewrite the recording and the expected effects: they become the reference, to read over before keeping them. Only after an intended change to the core or the contract"}}, ["manifest"]),
]


# The former names stay listed, each one with the new one's arguments: a client only calls what it has seen in the list, and
# projects set up before name them (a fiche in another repository, an agent's habits).
with open(os.path.join(HERE, "former-names.json"), encoding="utf-8") as _d:
    FORMER = json.load(_d)
FORMER_TOOLS = [{**o, "name": former, "description": f"Former name of `{o['name']}`; same arguments."}
                for former, new in FORMER["tools"].items() for o in TOOLS if o["name"] == new]


class Failure(Exception):
    pass


def guide(topic=None):
    with open(os.path.join(ROOT, "METHOD.md"), encoding="utf-8") as f:
        text = f.read()
    # A "#" inside a code block is not a heading.
    headings, code, place = [], False, 0
    for l in text.splitlines(keepends=True):
        code ^= l.startswith("```")
        if not code and (m := re.match(r"(#{2,3}) (.+)", l)):
            headings.append((len(m[1]), m[2].strip(), place))
        place += len(l)
    if not topic:
        return version() + "\n\n" + START + "\n\nSections of the method:\n" + "\n".join("  " * (n - 2) + "- " + t for n, t, _ in headings)
    # A section title from before the method was written in English (31 December 2026) leads to the new one: an agent, a
    # manifest or a note set up before may still ask for it (former-names.json, "titles").
    plain = lambda t: t.lower().replace("’", "'")
    topic = next((n for a, n in FORMER["titles"].items() if plain(a) == plain(topic)), topic)
    found = [k for k, (_, t, _) in enumerate(headings) if plain(t) == plain(topic)] or [k for k, (_, t, _) in enumerate(headings) if plain(topic) in plain(t)]
    if not found:
        raise Failure("no section by that name. Sections: " + "; ".join(t for _, t, _ in headings))
    n, _, start = headings[found[0]]
    return text[start:next((d for m, _, d in headings[found[0] + 1:] if m <= n), len(text))].strip()


# The version served: the commit this server runs from and, if its repository can be reached, how far behind main it is. The
# clone is read, never changed: no fetch, no pull; what is missing from the remote main is received in a temporary folder that
# borrows its objects. It is looked up at startup, on the side: the server answers at once, and guide or install wait for it
# at most VERSION_WAIT seconds.
VERSION_WAIT = 8
VERSION = {}
VERSION_READY = threading.Event()


def _git(*a, cwd=ROOT, timeout=VERSION_WAIT):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": os.environ.get("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")}
    r = subprocess.run(["git", "-C", cwd, *a], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=timeout, env=env)
    if r.returncode:
        raise Failure((r.stderr.strip().splitlines() or [f"git {a[0]}: code {r.returncode}"])[0].removeprefix("fatal: "))
    return r.stdout.strip()


def look_up_version():
    try:
        VERSION["text"] = _look_up_version() + time.strftime(" (seen at %H:%M)")
    except Exception as x:
        VERSION["text"] = f"Version served unknown ({type(x).__name__}: {x}): not checked."
    finally:
        VERSION_READY.set()


def _look_up_version():
    if copy_path := copy_file(ROOT):
        source = read_copy(copy_path).get("source", "?")
        return (f"Düppel served: a project copy ({source}). How far behind main it is isn't checked from here: "
                "run install again from an up-to-date clone of the Düppel repository to update it.")
    try:
        head = _git("rev-parse", "HEAD")
    except (Failure, OSError, subprocess.TimeoutExpired):
        return "Düppel served: neither a copy nor a readable git clone. Version not checked."
    short, date = _git("log", "-1", "--format=%h %cs").split()
    served = f"Düppel served: commit {short} of {date}"
    try:
        if subprocess.run(["git", "-C", ROOT, "diff", "--quiet", "HEAD", "--", "METHOD.md", "method", "methode", "example"],
                          capture_output=True, stdin=subprocess.DEVNULL, timeout=VERSION_WAIT).returncode:
            served += ", with changed files in the clone"
    except subprocess.TimeoutExpired:
        pass
    try:
        remote = _git("remote", "get-url", "origin")
        line = _git("ls-remote", "origin", "refs/heads/main")
    except (Failure, OSError, subprocess.TimeoutExpired) as x:
        reason = "more than " + str(VERSION_WAIT) + " s" if isinstance(x, subprocess.TimeoutExpired) else str(x)
        return f"{served}. The repository can't be reached ({reason}): lag behind main not checked."
    if not line:
        return f"{served}. The repository has no main: lag not checked."
    main = line.split()[0]
    if main == head:
        return f"{served}, up to date with main."
    try:
        lag = _lag(head, main, remote)
    except (Failure, OSError, subprocess.TimeoutExpired) as x:
        return f"{served}. main is at {main[:7]}, another commit; the lag can't be counted ({x}): not checked."
    if lag is None:
        return f"{served}, ahead of main ({main[:7]}) or beside it: this isn't the delivered version."
    return (f"{served}, {lag} commit{'s' if lag > 1 else ''} behind main ({main[:7]}). "
            f"To serve the latest: git -C {ROOT} pull, then restart the server.")


def _lag(head, main, remote):
    """The number of commits of main missing here; None if main doesn't descend from this commit."""
    if subprocess.run(["git", "-C", ROOT, "cat-file", "-e", main + "^{commit}"], capture_output=True, stdin=subprocess.DEVNULL).returncode:
        import tempfile
        objects = _git("rev-parse", "--path-format=absolute", "--git-common-dir")
        borrowed = tempfile.mkdtemp(prefix="duppel-version-")
        try:
            _git("init", "-q", "--bare", borrowed, cwd=borrowed)
            with open(os.path.join(borrowed, "objects", "info", "alternates"), "w") as d:
                d.write(os.path.join(objects, "objects") + "\n")
            _git("fetch", "-q", "--no-tags", remote, "refs/heads/main", cwd=borrowed)
            return _count(borrowed, head, main)
        finally:
            shutil.rmtree(borrowed, ignore_errors=True)
    return _count(ROOT, head, main)


def _count(cwd, head, main):
    if subprocess.run(["git", "-C", cwd, "merge-base", "--is-ancestor", head, main], capture_output=True, stdin=subprocess.DEVNULL).returncode:
        return None
    return int(_git("rev-list", "--count", f"{head}..{main}", cwd=cwd))


def version(fresh=False):
    """The one from startup for guide; a fresh one for install, which copies what it serves and must know it right now."""
    if fresh:
        VERSION_READY.wait(VERSION_WAIT * 3)
        VERSION_READY.clear()
        look_up_version()
    VERSION_READY.wait(VERSION_WAIT * 3)
    return VERSION.get("text", f"Version served: check running for more than {VERSION_WAIT * 3} s, not checked.")


def hash_of(f):
    with open(f, "rb") as d:
        return hashlib.sha256(d.read()).hexdigest()


def writable(f):
    """Can this file be written? Tried for real, without changing anything: opened for appending if it is there, otherwise
    created then removed, or, if its folder doesn't exist yet, a test file in the nearest folder that exists."""
    # A relative path without a folder would climb up to "" forever.
    f = os.path.abspath(f)
    try:
        if os.path.exists(f):
            open(f, "a").close()
        elif os.path.isdir(d := os.path.dirname(f)):
            os.close(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL))
            os.remove(f)
        else:
            while not os.path.isdir(d):
                d = os.path.dirname(d)
            tempfile.TemporaryFile(dir=d).close()
        return True
    except OSError:
        return False


# Where the copy goes in a project, and where it went before (A13): a copy already there is updated where it is.
COPY_HERE = os.path.join("tools", "duppel")
COPIES_BEFORE = [os.path.join("outils", "duppel"), os.path.join("outils", "duppel")]
# Its path from the copy, like the other keys of COPY.json. The skill had a French name before.
SKILL = "../../.claude/skills/web-or-rebuild/SKILL.md"


def copy_file(racine):
    """The file that says a folder is a copy, under its current name or its former one; None if it isn't one."""
    return next((f for f in (os.path.join(racine, n) for n in (COPY, *(a for a, n in FORMER["files"].items() if n == COPY))) if os.path.exists(f)), None)


def read_copy(f):
    with open(f, encoding="utf-8") as d:
        return {FORMER["copy"].get(k, k): v for k, v in json.load(d).items()}


def condense(gone):
    """More than three files of one folder are said by their count, rather than file by file."""
    folders = {}
    for f in gone:
        folders.setdefault(os.path.dirname(f), []).append(f)
    return [f"{len(l)} files in {d}/" if len(l) > 3 else ", ".join(l) for d, l in sorted(folders.items())]


def install(project):
    project = os.path.realpath(project)
    if not os.path.isabs(project) or not os.path.isdir(project):
        raise Failure(f"not a folder: {project}")
    if copy_file(ROOT):
        raise Failure("this server is itself a copy: install from the Düppel repository")
    if project == os.path.realpath(ROOT):
        raise Failure("this is the Düppel repository itself")
    git = lambda *a: subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL).stdout
    # Only the files tracked by git: no build output, no cache. methode/ holds the former paths, which run the new programs,
    # and the bridges until they move: a project set up before may still name them.
    # In the public copy, the method is called METHOD.md and points to the front page: both travel, with the licence, which the
    # MIT licence asks to keep with every copy. In single quotes: publier.py renames the method's name elsewhere, in double quotes.
    files = [f for f in git("ls-files", "-z", "--", 'README.md', 'METHOD.md', 'LICENSE', "method", "methode", "example").split("\0") if f]
    # The skill goes where the project's sessions look for it; the rest, into the copy.
    origin = {**{f: f for f in files}, SKILL: "method/skill/SKILL.md"}
    where = next((c for c in COPIES_BEFORE if copy_file(os.path.join(project, c))), COPY_HERE)
    dest, f_config = os.path.join(project, where), os.path.join(project, ".mcp.json")
    config = {}
    if os.path.exists(f_config):
        try:
            with open(f_config, encoding="utf-8") as d:
                config = json.load(d)
            config.setdefault("mcpServers", {}).get("duppel")
        except (ValueError, AttributeError):
            raise Failure(f"{f_config} can't be read: nothing was copied")
    copy_path, before_path = os.path.join(dest, COPY), copy_file(dest)
    before = read_copy(before_path).get("files", {}) if before_path else {}
    copies, kept, notes = [], [], {}
    for f in origin:
        src, dst = os.path.join(ROOT, origin[f]), os.path.join(dest, f)
        new_hash = hash_of(src)
        # A file already there that we didn't put there as it is belongs to the project: we leave it, and keep the original hash.
        if os.path.exists(dst) and hash_of(dst) not in (new_hash, before.get(f)):
            kept.append(f)
            notes[f] = before.get(f)
            continue
        notes[f] = new_hash
        if not os.path.exists(dst) or hash_of(dst) != new_hash:
            copies.append(f)
    wanted = {"command": "python3", "args": [f"{where}/method/mcp_server.py".replace(os.sep, "/")]}
    # What install wrote before, under the former names: replaced. Anything else was set by the project: left as it is.
    written = [{"command": "python3", "args": [f"{where}/methode/{n}".replace(os.sep, "/")]} for n in ("serveur_mcp.py", "mcp_server.py")]
    present = config.setdefault("mcpServers", {}).get("duppel")
    declare = present is None or (present in written and present != wanted)
    # Everything that will be written, tried before writing: a sandbox doesn't show in the file permissions.
    if refused := [os.path.relpath(x, project) for x in [*(os.path.join(dest, f) for f in copies), copy_path, *([f_config] if declare else [])] if not writable(x)]:
        raise Failure(f"this machine prevents writing {', '.join(refused[:4])}{'…' if len(refused) > 4 else ''}: nothing was copied."
                     " Run install outside the session's sandbox: through the install MCP tool of the Düppel server")
    for f in copies:
        os.makedirs(os.path.dirname(os.path.join(dest, f)), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, origin[f]), os.path.join(dest, f))
    gone = sorted(set(before) - set(origin))
    with open(copy_path, "w", encoding="utf-8") as d:
        json.dump({"source": "the Düppel repository, commit " + git("rev-parse", "--short", "HEAD").strip(),
                   "why": "to travel with the project: a cloud session only has the project",
                   "direction": "down: an edit is suggested to the Düppel repository (METHOD.md, \"Suggesting an improvement\"); \"install\" updates",
                   "files": notes}, d, ensure_ascii=False, indent=1)
        d.write("\n")
    # The former file says the same thing under its former keys, now in COPY.json: it moves there, nothing is lost.
    if before_path and before_path != copy_path:
        os.remove(before_path)
    if declare:
        config["mcpServers"]["duppel"] = wanted
        with open(f_config, "w", encoding="utf-8") as d:
            json.dump(config, d, ensure_ascii=False, indent=2)
            d.write("\n")
    server_says = (".mcp.json declares the server" if present is None else ".mcp.json now points to method/mcp_server.py" if declare
               else ".mcp.json already declares the server" if present == wanted else ".mcp.json declares the server in its own way, left as it is")
    l = [f"{len(copies)} files copied into {dest}, {len(origin) - len(copies) - len(kept)} already up to date. {server_says}. The \"web-or-rebuild\" skill is in .claude/skills/."]
    if not subprocess.run(["git", "-C", project, "check-ignore", "-q", os.path.join(dest, SKILL)], capture_output=True, stdin=subprocess.DEVNULL).returncode:
        l.append("✗ this project has git ignore .claude/skills: the skill won't travel to the cloud without an exception in its .gitignore")
    if kept:
        l.append("Kept, because edited in the project: " + ", ".join(kept))
    if gone:
        l.append("No longer in Düppel, left in place: " + ", ".join(condense(gone)))
    return "\n".join([*l, version(fresh=True), "To commit with the project. Next: configure(manifest), which says what the app is still missing, the first time as after an update."])


# The Python that runs the tools. A project's .mcp.json says "python3", to work everywhere, cloud included: if Playwright isn't
# there, we take the one of a virtual environment of the project or of Düppel, or DOUBLURE_PYTHON.
PYTHON = []


def python():
    if not PYTHON:
        project = os.path.dirname(os.path.dirname(ROOT)) if copy_file(ROOT) else None
        venvs = [os.path.join(d, v, "bin", "python3") for d in dict.fromkeys(x for x in (os.getcwd(), project, ROOT) if x) for v in (".venv", "venv")]
        for x in [sys.executable, os.environ.get("DOUBLURE_PYTHON"), *venvs]:
            try:
                if x and os.access(x, os.X_OK) and not subprocess.run([x, "-c", "import playwright"], capture_output=True, stdin=subprocess.DEVNULL, timeout=20).returncode:
                    PYTHON.append(x)
                    break
            except (OSError, subprocess.TimeoutExpired):
                continue
        # None has Playwright: the server's own, and the tool will say what is missing.
        PYTHON.append(sys.executable)
    return PYTHON[0]


RUNNING = {}
# Once the answer is ready, the longest we still wait for the other agents' news, in seconds.
NEWS_WAIT = 3


def stop(p):
    """The program and the browsers it opened."""
    try:
        os.killpg(p.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass


def hear(others):
    """The news, if it arrives in time: it comes with the answer, and holds it back no more than NEWS_WAIT seconds."""
    if not others:
        return ""
    try:
        return others.communicate(timeout=NEWS_WAIT)[0].strip()
    except subprocess.TimeoutExpired:
        stop(others)
        others.communicate()
        return ""




def run(name, a, request, progress):
    manifest = a["manifest"]
    if not os.path.isabs(manifest) or not (os.path.isfile(manifest) or name == "configure"):
        raise Failure(f"the manifest must be an absolute path that exists: {manifest}")
    if name in ("mac_side", "symbols") and sys.platform != "darwin":
        raise Failure(f"{name} needs a Mac: hand this step to a session that has one. The other tools work here")
    if name == "plan" and not (a.get("notes") or a.get("since")):
        raise Failure("notes, or since, is missing")
    if a.get("mutate") and a.get("record"):
        raise Failure("mutate and record don't go together")
    if a.get("out") and not os.path.isabs(a["out"]):
        raise Failure(f"the folder must be an absolute path: {a['out']}")
    if name == "window" and a.get("folder") and not os.path.isabs(a["folder"]):
        raise Failure(f"the folder must be an absolute path: {a['folder']}")
    # "--" at the start of a gesture would pass for an option.
    if x := [g for g in [*a.get("gestures", []), *a.get("scenes", []), *a.get("names", []), *a.get("what", [])] if g.startswith("--")]:
        raise Failure(f"can't start with \"--\": {x[0]}")
    options = [f"--{o}" for o in ("mutate", "record", "quick", "combine", "real", "check") if a.get(o)]
    options += [f"--{o}={a[o]}" for o in ("expect", "before", "since", "version") if a.get(o)] + ([f"--where={','.join(a['where'])}"] if a.get("where") else [])
    options += ([f"--pin={','.join(f'{p}={v}' for p, v in a['pin'].items())}"] if a.get("pin") else []) + ([f"--out={a['out']}"] if a.get("out") else [])
    options += [f"--export={a['folder']}"] if name == "window" and a.get("folder") else []
    options += [f"--{a['op']}"] if a.get("op") else []
    options += [f"--separate={a['separate']}"] if a.get("separate") else []
    options += ["--not-written"] if a.get("notWritten") else []
    options += ["--web-only"] if a.get("webOnly") else []
    options += ["--main"] if a.get("main") else []
    # The other agents' news is fetched while the tool works, and follows its answer.
    others = subprocess.Popen([python(), os.path.join(HERE, "together.py"), manifest, "--news"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              text=True, encoding="utf-8", start_new_session=True) if name not in ("together", "screenshots") and os.path.isfile(manifest) else None
    p = subprocess.Popen([python(), os.path.join(HERE, name + ".py"), manifest, *a.get("scenes", []), *a.get("names", []), *a.get("gestures", []), *a.get("what", []), *(json.dumps(x, ensure_ascii=False) for x in a.get("notes", [])), *options], stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", start_new_session=True)
    RUNNING[request] = p
    try:
        for turn in range(1, 10 ** 6):
            try:
                output, errors = p.communicate(timeout=10)
                break
            except subprocess.TimeoutExpired:
                progress(turn)
    finally:
        RUNNING.pop(request, None)
        news = hear(others)
    # What the WebKit installation says only matters if it fails.
    l = [f"exit code {p.returncode}: " + (("all pass" if name in ("fake_mac", "interface", "mac_side") else "done") if not p.returncode else "to look at"), output.strip()]
    if p.returncode and errors.strip():
        l.append("\n".join(re.sub(r"\x1b\[\d+m", "", errors).strip().splitlines()[-40:]))
    l.append(news)
    return "\n\n".join(x for x in l if x)


# How many images an answer shows; the following ones are given by their path.
IMAGES = 4


def images(text):
    """The images an output names ("image <path>"), to show with it."""
    l, names = [], list(dict.fromkeys(re.findall(r"^\s*image (/.+\.png)$", text, re.M)))
    # From a tour, the first sheet of each setting before the following ones.
    names.sort(key=lambda f: bool(re.search(r"/planche-\d+-(?!1\.)\d+\.png$", f)))
    for f in names[:IMAGES]:
        with open(f, "rb") as d:
            l.append({"type": "image", "mimeType": "image/png", "data": base64.b64encode(d.read()).decode()})
    return l


LOCK = threading.Lock()


def send(m):
    with LOCK:
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", **m}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def renamed(name, a):
    """A call under the former names (French) becomes the same call under the new ones: the tool, its arguments, and the
    values of `op`, `expect` and of each note. A project set up before keeps working."""
    name = FORMER["tools"].get(name, name)
    a = {FORMER["args"].get(k, k): v for k, v in a.items()}
    values = {**FORMER["args.values"], **(FORMER["args.values.together"] if name == "together" else {})}
    for k in ("op", "expect"):
        if isinstance(a.get(k), str):
            a[k] = values.get(a[k], a[k])
    if isinstance(a.get("notes"), list):
        a["notes"] = [{FORMER["args.notes"].get(k, k): v for k, v in x.items()} if isinstance(x, dict) else x for x in a["notes"]]
    return name, a


def call(id_, params):
    name, a = renamed(params.get("name"), params.get("arguments") or {})
    token = (params.get("_meta") or {}).get("progressToken")
    progress = lambda n: token is not None and send({"method": "notifications/progress", "params": {"progressToken": token, "progress": n, "message": f"{name} : {n * 10} s"}})
    try:
        o = next((o for o in TOOLS if o["name"] == name), None)
        if not o:
            raise Failure(f"unknown tool: {name}")
        if x := [c for c in o["inputSchema"]["required"] if not a.get(c)]:
            raise Failure("missing: " + ", ".join(x))
        text, failed = (guide(a.get("topic")) if name == "guide" else install(a["project"]) if name == "install" else run(name, a, id_, progress)), False
    except Failure as x:
        text, failed = f"✗ {x}", True
    except Exception as x:
        text, failed = f"✗ {type(x).__name__}: {x}", True
    send({"id": id_, "result": {"content": [{"type": "text", "text": text}, *(images(text) if name in ("compare", "drive", "tour", "inconsistencies", "screenshots") and not failed else [])], "isError": failed}})


def main():
    threading.Thread(target=look_up_version, daemon=True).start()
    for line in sys.stdin:
        try:
            m = json.loads(line)
        except ValueError:
            send({"id": None, "error": {"code": -32700, "message": "unreadable JSON"}})
            continue
        verb, id_, params = m.get("method"), m.get("id"), m.get("params") or {}
        if verb == "notifications/cancelled":
            if p := RUNNING.get(params.get("requestId")):
                stop(p)
        elif id_ is None:
            continue
        elif verb == "initialize":
            send({"id": id_, "result": {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                                        "serverInfo": {"name": "duppel", "version": "1"},
                                        "instructions": INSTRUCTIONS}})
        elif verb == "tools/list":
            send({"id": id_, "result": {"tools": TOOLS + FORMER_TOOLS}})
        elif verb == "tools/call":
            # On the side, so that a test of several minutes blocks neither a ping nor a cancellation.
            threading.Thread(target=call, args=(id_, params), daemon=True).start()
        elif verb == "ping":
            send({"id": id_, "result": {}})
        else:
            send({"id": id_, "error": {"code": -32601, "message": f"unknown method: {verb}"}})
    for p in list(RUNNING.values()):
        stop(p)


if __name__ == "__main__":
    main()
