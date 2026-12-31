#!/usr/bin/env python3
"""Düppel over MCP: a project asks for the method and its checks without knowing about this folder. Standard library only.

    claude mcp add --scope user duppel -- python3 <this folder>/mcp_server.py       for every project on a machine
    the `install` tool                                                              for one project, wherever it is opened

Each tool runs the program of this folder that bears its name, and returns its output. The former tool names, in French, are still listed and still answer (former-names.json). A red check is not a server
failure: it shows in the output, with its exit code."""
import base64, hashlib, json, os, re, shutil, signal, subprocess, sys, tempfile, threading, time

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
COPIE = "COPIE.json"
DEPART = """Düppel tests a Mac app whose interface is a web page: the interface on Linux or on a Mac, in front of a fake Mac; the real core on a Mac, as a hidden app.

1. Check that the app suits it: guide("The architecture it requires"), then guide("Apps it doesn't suit"). Say so if it doesn't.
2. Look first at the tests the project already has: Düppel adds to them, and only replaces what it does better.
3. configure(manifest), even if the manifest doesn't exist yet: what is in place, what is left to do, in order. Run it again after each setting. It is the same step for an app already connected that is being updated.
4. install(project): the copy travels with the project, all the way to the cloud.
5. Write one object and one action, end to end, before the others: guide("Using it for another app"). The model is in example/, next to methode/.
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

Never loosen a rule or touch up a recording to make a test pass. If methode/ doesn't suit the app, or if a test is wrong, don't work around it, and tell the person: guide("Suggesting an improvement")."""

# Received by every session as soon as it connects, without calling anything: so the rule lives here, and the details in the skill and the guide.
CONSIGNES = """To test a Mac app without taking over the screen, including from the cloud. Call `guide` first. To connect an app, or update it to a new Düppel: `configure`, which says what it is missing.

Other agents may be working on the same app, here, in the cloud or on another machine. Together by default, with the `together` tool, on a branch of your own: `announce` before changing anything; `pull` the others' work before each small step and, once that step is committed and the app is checked to hold, `push`; `done` at the end. Each step commits and pushes the current branch, and the announced sentence becomes a file and a commit message, public if the repository is: the first time, tell the person. On the main branch, `together` refuses: take another branch, and use `main` only if the person asked to work there. A conflict is settled right away, keeping both intentions. Only work separately (`separate`) if the person asked for it; if it would be safer, suggest it to them. The other tools don't reach the network: the news they give dates from the last call to `together`.

When a person comments on an app whose interface is a web page, BEFORE touching the code: call `plan` (all their notes in one call), then write to them at once, in a message and before any other tool, one line per note: whether it is settled right away in the web or needs a rebuild. Saying it in the final report is too late: they don't prepare for it the same way.
- Instant: do it without waiting.
- Rebuild: don't build without their consent; list them with `pending`; they read them in the bar of the test page and give their go there, whenever they want.
- Both: show the web part first, saying that the rest is simulated.
- Unknown: read the core's code before announcing.
If a rebuild turns up along the way, stop and say so. Don't hide in the web a piece of data or a rule that belongs to the core.

An action that leaves the app (sending, signing in, saving) must not stay dead in the test page: simulate it, failures included, and say so. See `guide` ("Simulating the outside world", "Made-up data")."""

FICHE = {"type": "string", "description": "Absolute path of the app's manifest (app.json)"}
EPREUVE = {"type": "boolean", "description": "Plant a deliberate break for each rule: each one must be caught"}


def outil(nom, dit, champs, requis=(), lit=False):
    return {"name": nom, "description": dit, "inputSchema": {"type": "object", "properties": champs, "required": list(requis)},
            "annotations": {"readOnlyHint": lit, "destructiveHint": False}}


OUTILS = [
    outil("guide", "Where to start to test a Mac app without taking over the screen, including from the cloud. Call it first. With `topic`, one section of the method.",
          {"topic": {"type": "string", "description": "The title of a section, or part of that title"}}, lit=True),
    outil("configure", "Connects an app to Düppel, or brings it up to date after an update: the same step. Reads the manifest as it is and says, setting by setting, what is in place, what is left to do and what is a choice, with the section of the guide. Runs and changes nothing. A fraction of a second.",
          {"manifest": {"type": "string", "description": "Absolute path of the app's manifest (app.json); it may not exist yet"}}, ["manifest"], True),
    outil("install", "Copies Düppel into a project (outils/duppel), puts its skill in place (.claude/skills) and declares it in its .mcp.json: cloud sessions then have it too. Run again, it updates the copy without overwriting a file that was edited.",
          {"project": {"type": "string", "description": "Absolute path of the project's root"}}, ["project"]),
    outil("plan", "Before changing anything: says, note by note, whether it is settled right away in the web interface, needs a rebuild, or both, with the sentence to tell the person. Call it as soon as they comment on the app, before touching the code, and before building. Runs and changes nothing. A fraction of a second.",
          {"manifest": FICHE, "notes": {"type": "array", "description": "One per note from the person", "items": {"type": "object", "required": ["note"], "properties": {
              "note": {"type": "string", "description": "The note, in a few words"},
              "needs": {"type": "array", "items": {"type": "string"}, "description": "The contract names it needs, including those not in it yet: object (tasks), field (tasks.note), action (task.move), argument (task.move.list). Empty if it only touches the look"},
              "files": {"type": "array", "items": {"type": "string"}, "description": "The files you plan to change, from the project's root"}}}},
           "since": {"type": "string", "description": "Also classify the files already changed since this commit (HEAD: not committed yet), to see whether a rebuild slipped in along the way"}}, ["manifest"], True),
    outil("pending", "The changes that are not in the app yet, web or rebuild. The person reads them in the bar of the test page and gives their go there, without the conversation summing them up. List each one as soon as it is announced; without op, read the list and the go's given. A fraction of a second.",
          {"manifest": FICHE, "op": {"type": "string", "enum": ["add", "written", "go", "done", "remove"], "description": "add: what holds the changes, in the person's words. written: their code is now written. go: only if the person has just said so in the conversation, never on your own; without what, all of them. done: in the app, leaves the list; without what, those that had their go. remove: abandoned"},
           "what": {"type": "array", "items": {"type": "string"}, "description": "The changes to add, or the refs (M1, M2…)"},
           "notWritten": {"type": "boolean", "description": "With add: the code isn't written yet"},
           "webOnly": {"type": "boolean", "description": "With add: web only, nothing to rebuild. Without it, the change carries the Mac icon"}}, ["manifest"]),
    outil("together", "Several agents working on the same app, cloud and machines alike, through git branches. Always reaches the remote repository and receives its branches, set apart (refs/duppel/*). Without op: who is working, on what, what is left to pull, what overlaps; nothing else is written. Announce yourself before changing anything; pull then push at each committed small step. A step commits (the announcement alone, or the merge of the others' work) and pushes the current branch, never another one; on the main branch it refuses without `main`. A few seconds.",
          {"manifest": FICHE, "op": {"type": "string", "enum": ["announce", "pull", "push", "rejoin", "done", "drop"], "description": "announce: what states the work in one sentence. pull: merges the others' work here; a conflict stays open, to settle right away keeping both intentions. push: the step is committed and the app holds. rejoin: a separate work (what: its ref) comes back with the others. done: finished (what: its ref). drop: abandoned, nobody will take it any more (what: its ref)"},
           "what": {"type": "array", "items": {"type": "string"}, "maxItems": 1, "description": "The sentence to announce, in the person's words, or a ref (T1a2b)"},
           "separate": {"type": "string", "description": "With announce, and only if the person asked for separate work: the reason. Nobody will pull it"},
           "main": {"type": "boolean", "description": "With an op, and only if the person asked to work on the main branch: it commits there and pushes it"}}, ["manifest"]),
    outil("fake_mac", "Checks that the fake Mac answers like the real one. A few seconds, with or without a Mac.", {"manifest": FICHE, "mutate": EPREUVE}, ["manifest"], True),
    outil("interface", "Tests the real interface with the mouse in WebKit, in front of the fake Mac: everything clickable, in each scene and each window shape. One to several minutes, with or without a Mac. Doesn't take over the screen.",
          {"manifest": FICHE, "scenes": {"type": "array", "items": {"type": "string"}, "description": "Only these scenes; without, all of them"}, "mutate": EPREUVE}, ["manifest"], True),
    outil("compare", "Compares the interface before and after a change: screens, words, commands, effect of clicks. Say first whether a difference is expected. Returns the differences in words and in before | after images: the session judges which were intended. Run it at every change. A few seconds with quick, with or without a Mac.",
          {"manifest": FICHE, "expect": {"type": "string", "enum": ["none", "change"], "description": "none: nothing should change, the tool decides. change: a change is intended, the session judges"},
           "where": {"type": "array", "items": {"type": "string"}, "description": "The scenes where the difference is intended; a difference elsewhere is a fault"},
           "scenes": {"type": "array", "items": {"type": "string"}, "description": "Only look at these scenes; without, all of them"},
           "quick": {"type": "boolean", "description": "Screens only, without the clicks"},
           "before": {"type": "string", "description": "A commit, a branch, or the path of another copy's app.json; without, the last commit"}, "mutate": EPREUVE}, ["manifest"], True),
    outil("tour", "Shows every screen at a glance, on contact sheets: each scene of the recording, in each setting the app declares (size, theme, language, and its own). To review the whole interface, or to look for what is wrong before knowing where. No Mac needed. Returns the first sheets, the path of the others and a page for the person. From a few seconds to a minute; combine multiplies the screens.",
          {"manifest": FICHE, "scenes": {"type": "array", "items": {"type": "string"}, "description": "Only these scenes; without, all of them"},
           "pin": {"type": "object", "additionalProperties": {"type": "string"}, "description": "Start from these values, {setting: value}: {\"language\": \"en-US\", \"size\": \"smallest\"}"},
           "combine": {"type": "boolean", "description": "Every combination; without, one setting changes at a time"},
           "out": {"type": "string", "description": "Absolute path of the folder to write: new, empty, or a tour already made; without, the machine's temporary folder"}}, ["manifest"], True),
    outil("screenshots", "Retakes an app's screenshots for its website or release notes: a captures.json file describes what you want to see (a scene, gestures, a size, a setting), the tool takes the images. Run it at each version. Only writes those that change, and says which. Without opening the app; on a Mac to publish (the fonts). A few seconds. Writing the file: guide(\"Screenshots for each version\").",
          {"manifest": {"type": "string", "description": "Absolute path of captures.json (not app.json: it names it)"},
           "names": {"type": "array", "items": {"type": "string"}, "description": "Only these screenshots; without, all of them"},
           "version": {"type": "string", "description": "A tag, a branch or a commit: the interface as it was then"},
           "out": {"type": "string", "description": "Absolute path of the folder to write; without, the file's own folder"},
           "check": {"type": "boolean", "description": "Write nothing: only say which images are out of date"}}, ["manifest"]),
    outil("inconsistencies", "Brings together what is said or drawn in two ways in the interface: times, dates, durations, signs, capitals; a command of the same name, titles, buttons, alignments that are almost the same. In every scene and each language of the manifest. Returns each case in words and in an image, the ways side by side: the session judges which were intended. For a review, before delivering a new screen. No Mac needed, under a minute.",
          {"manifest": FICHE, "scenes": {"type": "array", "items": {"type": "string"}, "description": "Only these scenes; without, all of them"}, "mutate": EPREUVE}, ["manifest"], True),
    outil("drive", "Takes the controls of the app's interface: pointer, keyboard, in a window of any size or full screen. It stays open from one call to the next. Returns the effect of each gesture and an image; without gestures, also everything that is simulated and the data sets. A second or two once open.",
          {"manifest": FICHE, "gestures": {"type": "array", "items": {"type": "string"}, "description": "In order; without, just look. click <name> or click <x> <y> (also double, right, hover); drag <x> <y> <x2> <y2>, or drag <name> > <name>; type <text>; key <Enter, Escape, Cmd+Z…>; scroll <pixels> [<x> <y>]; full (full screen); window (back from it); titlebar (in full screen, bring down or put away the title bar with the three dots); size <w> <h>; screen <w> <h>; scene <name>; read <object>; outcome <action> > <outcome> (how a simulated action reacts, failures included); fill <set> (the fields, with made-up data); finish (take the simulations to their end); run <action> <args JSON> (without going through the screen); close. The former French words (clic, taper…) still work"},
           "real": {"type": "boolean", "description": "On the Mac where the app is built: it answers itself, hidden, instead of the fake Mac. An action that acts outside the app stays simulated, except: outcome <action> > for real"}}, ["manifest"]),
    outil("window", "For a person to use the interface themselves, in their browser, in a resizable window or full screen. Without folder, on the person's machine: returns the address of the test page, a single one per machine, where each branch has its page, updated live, and where \"Together\" brings together the work in progress. With folder, from the cloud: writes the interface as files, a static copy, to publish afterwards as a private page, the whole folder, index.html as the entry.",
          {"manifest": FICHE, "folder": {"type": "string", "description": "Absolute path of the folder to write: new, empty, or an export already made. Without it, the page opens on this machine"}}, ["manifest"]),
    outil("symbols", "Draws the system symbols (SF Symbols) the interface asks the app for, and keeps them with it: the test page then shows them everywhere, even in the cloud. Needs a Mac. Run it again when a test reports one not drawn yet. A second or two, without taking over the screen.",
          {"manifest": FICHE}, ["manifest"]),
    outil("mac_side", "Checks the contract on the real app, hidden. Needs a Mac and the app already built.",
          {"manifest": FICHE, "mutate": EPREUVE, "record": {"type": "boolean", "description": "Rewrite the recording and the expected effects: they become the reference, to read over before keeping them. Only after an intended change to the core or the contract"}}, ["manifest"]),
]


# The former names stay listed, each one with the new one's arguments: a client only calls what it has seen in the list, and
# projects set up before name them (a fiche in another repository, an agent's habits).
with open(os.path.join(ICI, "former-names.json"), encoding="utf-8") as _d:
    FORMER = json.load(_d)
ANCIENS = [{**o, "name": ancien, "description": f"Former name of `{o['name']}`; same arguments."}
           for ancien, nouveau in FORMER["tools"].items() for o in OUTILS if o["name"] == nouveau]


class Erreur(Exception):
    pass


# The method's section titles before it was written in English (31 December 2026). An agent, a manifest or a note set up
# before then may still ask guide() for the old title: it leads to the new one. To move into the table of former names
# (card anglais-noms).
FORMER_TITLES = {
    'Le problème': 'The problem',
    "L'idée": 'The idea',
    'Tester des règles, pas des parcours': 'Test rules, not click paths',
    "L'architecture que cela impose": 'The architecture it requires',
    'Applications auxquelles elle ne convient pas': "Apps it doesn't suit",
    'Les pièces': 'The parts',
    'Le contrat': 'The contract',
    'Les essais': 'The checks',
    'Le relevé, à une heure figée': 'The recording, at a frozen time',
    'Le faux Mac': 'The fake Mac',
    "Simuler l'extérieur": 'Simulating the outside world',
    'Des données fictives': 'Made-up data',
    "L'essai d'interface": 'The interface test',
    'Savoir avant de modifier': 'Know before you change',
    "La liste d'attente": 'The pending list',
    'Avant et après une modification': 'Before and after a change',
    'Voir tous les écrans': 'See every screen',
    "Les captures d'écran d'une version": 'Screenshots for each version',
    'Trouver les incohérences': 'Finding inconsistencies',
    'Prendre la main': 'Taking the controls',
    'Une adresse, une page par branche': 'One address, one page per branch',
    'Reliée à la vraie application': 'Connected to the real app',
    'Une fenêtre faite de plusieurs vues web': 'A window made of several web views',
    'Une app à plusieurs fenêtres': 'An app with several windows',
    'Une app sans fenêtre principale': 'An app without a main window',
    'Les formes de la fenêtre': 'Window shapes',
    "L'épreuve": 'The mutation run',
    "L'attente d'un effet, jamais un délai": 'Wait for an effect, never a delay',
    "Le côté Mac, sans prendre l'écran": 'The Mac side, without taking over the screen',
    "S'en servir": 'Using it',
    'Travailler à plusieurs': 'Working together',
    'Qui lance quoi, quand une IA développe': 'Who runs what, when an AI builds the app',
    'Depuis un autre projet, par MCP': 'From another project, over MCP',
    'Proposer une amélioration': 'Suggesting an improvement',
    'La reprendre pour une autre application': 'Using it for another app',
    'Configurer, la première fois comme après une mise à jour': 'Setting up, the first time and after an update',
    'Le cœur et son passage': 'The core and its single passage',
    'Un cœur fait avec Tauri': 'A core built with Tauri',
    'Un cœur fait avec Electron': 'A core built with Electron',
    'Une application qui a déjà son lien': 'An app that already has its own link',
    'Les symboles du système': 'System symbols',
    'Les matières du Mac': 'Mac materials',
    'La police du système': 'The system font',
    'Une application qui a déjà son faux Mac': 'An app that already has its own fake Mac',
    'Limites': 'Limits',
    'Preuves': 'Evidence',
}


def guide(sujet=None):
    with open(os.path.join(RACINE, "METHODE.md"), encoding="utf-8") as f:
        texte = f.read()
    # A "#" inside a code block is not a heading.
    titres, code, place = [], False, 0
    for l in texte.splitlines(keepends=True):
        code ^= l.startswith("```")
        if not code and (m := re.match(r"(#{2,3}) (.+)", l)):
            titres.append((len(m[1]), m[2].strip(), place))
        place += len(l)
    if not sujet:
        return version() + "\n\n" + DEPART + "\n\nSections of the method:\n" + "\n".join("  " * (n - 2) + "- " + t for n, t, _ in titres)
    droit = lambda t: t.lower().replace("’", "'")
    sujet = next((n for a, n in FORMER_TITLES.items() if droit(a) == droit(sujet)), sujet)
    trouves = [k for k, (_, t, _) in enumerate(titres) if droit(t) == droit(sujet)] or [k for k, (_, t, _) in enumerate(titres) if droit(sujet) in droit(t)]
    if not trouves:
        raise Erreur("no section by that name. Sections: " + "; ".join(t for _, t, _ in titres))
    n, _, debut = titres[trouves[0]]
    return texte[debut:next((d for m, _, d in titres[trouves[0] + 1:] if m <= n), len(texte))].strip()


# The version served: the commit this server runs from and, if its repository can be reached, how far behind main it is. The
# clone is read, never changed: no fetch, no pull; what is missing from the remote main is received in a temporary folder that
# borrows its objects. It is looked up at startup, on the side: the server answers at once, and guide or installer wait for it
# at most ATTENTE seconds.
ATTENTE = 8
VERSION = {}
VERSION_PRETE = threading.Event()


def _git(*a, dans=RACINE, delai=ATTENTE):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": os.environ.get("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")}
    r = subprocess.run(["git", "-C", dans, *a], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=delai, env=env)
    if r.returncode:
        raise Erreur((r.stderr.strip().splitlines() or [f"git {a[0]}: code {r.returncode}"])[0].removeprefix("fatal: "))
    return r.stdout.strip()


def chercher_version():
    try:
        VERSION["texte"] = _chercher_version() + time.strftime(" (seen at %H:%M)")
    except Exception as x:
        VERSION["texte"] = f"Version served unknown ({type(x).__name__}: {x}): not checked."
    finally:
        VERSION_PRETE.set()


def _chercher_version():
    f_copie = os.path.join(RACINE, COPIE)
    if os.path.exists(f_copie):
        with open(f_copie, encoding="utf-8") as d:
            source = json.load(d).get("source", "?")
        return (f"Düppel served: a project copy ({source}). How far behind main it is isn't checked from here: "
                "run install again from an up-to-date clone of the Düppel repository to update it.")
    try:
        tete = _git("rev-parse", "HEAD")
    except (Erreur, OSError, subprocess.TimeoutExpired):
        return "Düppel served: neither a copy nor a readable git clone. Version not checked."
    court, date = _git("log", "-1", "--format=%h %cs").split()
    servi = f"Düppel served: commit {court} of {date}"
    try:
        if subprocess.run(["git", "-C", RACINE, "diff", "--quiet", "HEAD", "--", "METHODE.md", "methode", "example"],
                          capture_output=True, stdin=subprocess.DEVNULL, timeout=ATTENTE).returncode:
            servi += ", with changed files in the clone"
    except subprocess.TimeoutExpired:
        pass
    try:
        depot = _git("remote", "get-url", "origin")
        ligne = _git("ls-remote", "origin", "refs/heads/main")
    except (Erreur, OSError, subprocess.TimeoutExpired) as x:
        raison = "more than " + str(ATTENTE) + " s" if isinstance(x, subprocess.TimeoutExpired) else str(x)
        return f"{servi}. The repository can't be reached ({raison}): lag behind main not checked."
    if not ligne:
        return f"{servi}. The repository has no main: lag not checked."
    main = ligne.split()[0]
    if main == tete:
        return f"{servi}, up to date with main."
    try:
        retard = _retard(tete, main, depot)
    except (Erreur, OSError, subprocess.TimeoutExpired) as x:
        return f"{servi}. main is at {main[:7]}, another commit; the lag can't be counted ({x}): not checked."
    if retard is None:
        return f"{servi}, ahead of main ({main[:7]}) or beside it: this isn't the delivered version."
    return (f"{servi}, {retard} commit{'s' if retard > 1 else ''} behind main ({main[:7]}). "
            f"To serve the latest: git -C {RACINE} pull, then restart the server.")


def _retard(tete, main, depot):
    """The number of commits of main missing here; None if main doesn't descend from this commit."""
    if subprocess.run(["git", "-C", RACINE, "cat-file", "-e", main + "^{commit}"], capture_output=True, stdin=subprocess.DEVNULL).returncode:
        import tempfile
        objets = _git("rev-parse", "--path-format=absolute", "--git-common-dir")
        prets = tempfile.mkdtemp(prefix="duppel-version-")
        try:
            _git("init", "-q", "--bare", prets, dans=prets)
            with open(os.path.join(prets, "objects", "info", "alternates"), "w") as d:
                d.write(os.path.join(objets, "objects") + "\n")
            _git("fetch", "-q", "--no-tags", depot, "refs/heads/main", dans=prets)
            return _compter(prets, tete, main)
        finally:
            shutil.rmtree(prets, ignore_errors=True)
    return _compter(RACINE, tete, main)


def _compter(dans, tete, main):
    if subprocess.run(["git", "-C", dans, "merge-base", "--is-ancestor", tete, main], capture_output=True, stdin=subprocess.DEVNULL).returncode:
        return None
    return int(_git("rev-list", "--count", f"{tete}..{main}", dans=dans))


def version(neuve=False):
    """The one from startup for guide; a fresh one for installer, which copies what it serves and must know it right now."""
    if neuve:
        VERSION_PRETE.wait(ATTENTE * 3)
        VERSION_PRETE.clear()
        chercher_version()
    VERSION_PRETE.wait(ATTENTE * 3)
    return VERSION.get("texte", f"Version served: check running for more than {ATTENTE * 3} s, not checked.")


def empreinte(f):
    with open(f, "rb") as d:
        return hashlib.sha256(d.read()).hexdigest()


def ecrivable(f):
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


# Its path from outils/duppel, like the other keys of COPIE.json.
SKILL = "../../.claude/skills/web-ou-recompilation/SKILL.md"


def installer(projet):
    projet = os.path.realpath(projet)
    if not os.path.isabs(projet) or not os.path.isdir(projet):
        raise Erreur(f"not a folder: {projet}")
    if os.path.exists(os.path.join(RACINE, COPIE)):
        raise Erreur("this server is itself a copy: install from the Düppel repository")
    if projet == os.path.realpath(RACINE):
        raise Erreur("this is the Düppel repository itself")
    git = lambda *a: subprocess.run(["git", "-C", RACINE, *a], capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL).stdout
    # Only the files tracked by git: no build output, no cache.
    # In the public copy, the method is called METHODE.md and points to the front page: both travel, with the licence, which the
    # MIT licence asks to keep with every copy. In single quotes: publier.py renames the method's name elsewhere, in double quotes.
    fichiers = [f for f in git("ls-files", "-z", "--", 'README.md', 'METHODE.md', 'LICENSE', "methode", "example").split("\0") if f]
    # The skill goes where the project's sessions look for it; the rest, into outils/duppel.
    origine = {**{f: f for f in fichiers}, SKILL: "methode/skill/SKILL.md"}
    vers, f_config = os.path.join(projet, "outils", "duppel"), os.path.join(projet, ".mcp.json")
    config = {}
    if os.path.exists(f_config):
        try:
            with open(f_config, encoding="utf-8") as d:
                config = json.load(d)
            config.setdefault("mcpServers", {}).get("duppel")
        except (ValueError, AttributeError):
            raise Erreur(f"{f_config} can't be read: nothing was copied")
    f_copie = os.path.join(vers, COPIE)
    avant = {}
    if os.path.exists(f_copie):
        with open(f_copie, encoding="utf-8") as d:
            avant = json.load(d)["fichiers"]
    copies, gardes, notes = [], [], {}
    for f in origine:
        ici, la = os.path.join(RACINE, origine[f]), os.path.join(vers, f)
        neuf = empreinte(ici)
        # A file already there that we didn't put there as it is belongs to the project: we leave it, and keep the original hash.
        if os.path.exists(la) and empreinte(la) not in (neuf, avant.get(f)):
            gardes.append(f)
            notes[f] = avant.get(f)
            continue
        notes[f] = neuf
        if not os.path.exists(la) or empreinte(la) != neuf:
            copies.append(f)
    declarer = "duppel" not in config.setdefault("mcpServers", {})
    # Everything that will be written, tried before writing: a sandbox doesn't show in the file permissions.
    if refuses := [os.path.relpath(x, projet) for x in [*(os.path.join(vers, f) for f in copies), f_copie, *([f_config] if declarer else [])] if not ecrivable(x)]:
        raise Erreur(f"this machine prevents writing {', '.join(refuses[:4])}{'…' if len(refuses) > 4 else ''}: nothing was copied."
                     " Run install outside the session's sandbox: through the install MCP tool of the Düppel server")
    for f in copies:
        os.makedirs(os.path.dirname(os.path.join(vers, f)), exist_ok=True)
        shutil.copy2(os.path.join(RACINE, origine[f]), os.path.join(vers, f))
    partis = sorted(set(avant) - set(origine))
    with open(f_copie, "w", encoding="utf-8") as d:
        json.dump({"source": "the Düppel repository, commit " + git("rev-parse", "--short", "HEAD").strip(),
                   "pourquoi": "to travel with the project: a cloud session only has the project",
                   "sens": "down: an edit is suggested to the Düppel repository (METHODE.md, \"Suggesting an improvement\"); \"installer\" updates",
                   "fichiers": notes}, d, ensure_ascii=False, indent=1)
        d.write("\n")
    voulu = {"command": "python3", "args": ["outils/duppel/methode/mcp_server.py"]}
    if declarer:
        config["mcpServers"]["duppel"] = voulu
        with open(f_config, "w", encoding="utf-8") as d:
            json.dump(config, d, ensure_ascii=False, indent=2)
            d.write("\n")
    l = [f"{len(copies)} files copied into {vers}, {len(origine) - len(copies) - len(gardes)} already up to date. .mcp.json declares the server. The \"web-ou-recompilation\" skill is in .claude/skills/."]
    if not subprocess.run(["git", "-C", projet, "check-ignore", "-q", os.path.join(vers, SKILL)], capture_output=True, stdin=subprocess.DEVNULL).returncode:
        l.append("✗ this project has git ignore .claude/skills: the skill won't travel to the cloud without an exception in its .gitignore")
    if gardes:
        l.append("Kept, because edited in the project: " + ", ".join(gardes))
    if partis:
        l.append("No longer in Düppel, left in place: " + ", ".join(partis))
    return "\n".join([*l, version(neuve=True), "To commit with the project. Next: configure(manifest), which says what the app is still missing, the first time as after an update."])


# The Python that runs the tools. A project's .mcp.json says "python3", to work everywhere, cloud included: if Playwright isn't
# there, we take the one of a virtual environment of the project or of Düppel, or DOUBLURE_PYTHON.
PYTHON = []


def python():
    if not PYTHON:
        projet = os.path.dirname(os.path.dirname(RACINE)) if os.path.exists(os.path.join(RACINE, COPIE)) else None
        venvs = [os.path.join(d, v, "bin", "python3") for d in dict.fromkeys(x for x in (os.getcwd(), projet, RACINE) if x) for v in (".venv", "venv")]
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


EN_COURS = {}
# Once the answer is ready, the longest we still wait for the other agents' news, in seconds.
NOUVELLES = 3


def arreter(p):
    """The program and the browsers it opened."""
    try:
        os.killpg(p.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass


def entendre(autres):
    """The news, if it arrives in time: it comes with the answer, and holds it back no more than NOUVELLES seconds."""
    if not autres:
        return ""
    try:
        return autres.communicate(timeout=NOUVELLES)[0].strip()
    except subprocess.TimeoutExpired:
        arreter(autres)
        autres.communicate()
        return ""




def lancer(nom, a, demande, avance):
    fiche = a["manifest"]
    if not os.path.isabs(fiche) or not (os.path.isfile(fiche) or nom == "configure"):
        raise Erreur(f"the manifest must be an absolute path that exists: {fiche}")
    if nom in ("mac_side", "symbols") and sys.platform != "darwin":
        raise Erreur(f"{nom} needs a Mac: hand this step to a session that has one. The other tools work here")
    if nom == "plan" and not (a.get("notes") or a.get("since")):
        raise Erreur("notes, or since, is missing")
    if a.get("mutate") and a.get("record"):
        raise Erreur("mutate and record don't go together")
    if a.get("out") and not os.path.isabs(a["out"]):
        raise Erreur(f"the folder must be an absolute path: {a['out']}")
    if nom == "window" and a.get("folder") and not os.path.isabs(a["folder"]):
        raise Erreur(f"the folder must be an absolute path: {a['folder']}")
    # "--" at the start of a gesture would pass for an option.
    if x := [g for g in [*a.get("gestures", []), *a.get("scenes", []), *a.get("names", []), *a.get("what", [])] if g.startswith("--")]:
        raise Erreur(f"can't start with \"--\": {x[0]}")
    options = [f"--{o}" for o in ("mutate", "record", "quick", "combine", "real", "check") if a.get(o)]
    options += [f"--{o}={a[o]}" for o in ("expect", "before", "since", "version") if a.get(o)] + ([f"--where={','.join(a['where'])}"] if a.get("where") else [])
    options += ([f"--pin={','.join(f'{p}={v}' for p, v in a['pin'].items())}"] if a.get("pin") else []) + ([f"--out={a['out']}"] if a.get("out") else [])
    options += [f"--export={a['folder']}"] if nom == "window" and a.get("folder") else []
    options += [f"--{a['op']}"] if a.get("op") else []
    options += [f"--separate={a['separate']}"] if a.get("separate") else []
    options += ["--not-written"] if a.get("notWritten") else []
    options += ["--web-only"] if a.get("webOnly") else []
    options += ["--main"] if a.get("main") else []
    # The other agents' news is fetched while the tool works, and follows its answer.
    autres = subprocess.Popen([python(), os.path.join(ICI, "together.py"), fiche, "--news"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              text=True, encoding="utf-8", start_new_session=True) if nom not in ("together", "screenshots") and os.path.isfile(fiche) else None
    p = subprocess.Popen([python(), os.path.join(ICI, nom + ".py"), fiche, *a.get("scenes", []), *a.get("names", []), *a.get("gestures", []), *a.get("what", []), *(json.dumps(x, ensure_ascii=False) for x in a.get("notes", [])), *options], stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", start_new_session=True)
    EN_COURS[demande] = p
    try:
        for tour in range(1, 10 ** 6):
            try:
                sortie, erreurs = p.communicate(timeout=10)
                break
            except subprocess.TimeoutExpired:
                avance(tour)
    finally:
        EN_COURS.pop(demande, None)
        dites = entendre(autres)
    # What the WebKit installation says only matters if it fails.
    l = [f"exit code {p.returncode}: " + (("all pass" if nom in ("fake_mac", "interface", "mac_side") else "done") if not p.returncode else "to look at"), sortie.strip()]
    if p.returncode and erreurs.strip():
        l.append("\n".join(re.sub(r"\x1b\[\d+m", "", erreurs).strip().splitlines()[-40:]))
    l.append(dites)
    return "\n\n".join(x for x in l if x)


# How many images an answer shows; the following ones are given by their path.
IMAGES = 4


def images(texte):
    """The images an output names ("image <path>"), to show with it."""
    l, noms = [], list(dict.fromkeys(re.findall(r"^\s*image (/.+\.png)$", texte, re.M)))
    # From a tour, the first sheet of each setting before the following ones.
    noms.sort(key=lambda f: bool(re.search(r"/planche-\d+-(?!1\.)\d+\.png$", f)))
    for f in noms[:IMAGES]:
        with open(f, "rb") as d:
            l.append({"type": "image", "mimeType": "image/png", "data": base64.b64encode(d.read()).decode()})
    return l


VERROU = threading.Lock()


def dire(m):
    with VERROU:
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", **m}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def renommes(nom, a):
    """A call under the former names (French) becomes the same call under the new ones: the tool, its arguments, and the
    values of `op`, `expect` and of each note. A project set up before keeps working."""
    nom = FORMER["tools"].get(nom, nom)
    a = {FORMER["args"].get(k, k): v for k, v in a.items()}
    valeurs = {**FORMER["args.values"], **(FORMER["args.values.together"] if nom == "together" else {})}
    for k in ("op", "expect"):
        if isinstance(a.get(k), str):
            a[k] = valeurs.get(a[k], a[k])
    if isinstance(a.get("notes"), list):
        a["notes"] = [{FORMER["args.notes"].get(k, k): v for k, v in x.items()} if isinstance(x, dict) else x for x in a["notes"]]
    return nom, a


def appeler(id_, params):
    nom, a = renommes(params.get("name"), params.get("arguments") or {})
    jeton = (params.get("_meta") or {}).get("progressToken")
    avance = lambda n: jeton is not None and dire({"method": "notifications/progress", "params": {"progressToken": jeton, "progress": n, "message": f"{nom} : {n * 10} s"}})
    try:
        o = next((o for o in OUTILS if o["name"] == nom), None)
        if not o:
            raise Erreur(f"unknown tool: {nom}")
        if x := [c for c in o["inputSchema"]["required"] if not a.get(c)]:
            raise Erreur("missing: " + ", ".join(x))
        texte, rate = (guide(a.get("topic")) if nom == "guide" else installer(a["project"]) if nom == "install" else lancer(nom, a, id_, avance)), False
    except Erreur as x:
        texte, rate = f"✗ {x}", True
    except Exception as x:
        texte, rate = f"✗ {type(x).__name__}: {x}", True
    dire({"id": id_, "result": {"content": [{"type": "text", "text": texte}, *(images(texte) if nom in ("compare", "drive", "tour", "inconsistencies", "screenshots") and not rate else [])], "isError": rate}})


def main():
    threading.Thread(target=chercher_version, daemon=True).start()
    for ligne in sys.stdin:
        try:
            m = json.loads(ligne)
        except ValueError:
            dire({"id": None, "error": {"code": -32700, "message": "unreadable JSON"}})
            continue
        geste, id_, params = m.get("method"), m.get("id"), m.get("params") or {}
        if geste == "notifications/cancelled":
            if p := EN_COURS.get(params.get("requestId")):
                arreter(p)
        elif id_ is None:
            continue
        elif geste == "initialize":
            dire({"id": id_, "result": {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                                        "serverInfo": {"name": "duppel", "version": "1"},
                                        "instructions": CONSIGNES}})
        elif geste == "tools/list":
            dire({"id": id_, "result": {"tools": OUTILS + ANCIENS}})
        elif geste == "tools/call":
            # On the side, so that a test of several minutes blocks neither a ping nor a cancellation.
            threading.Thread(target=appeler, args=(id_, params), daemon=True).start()
        elif geste == "ping":
            dire({"id": id_, "result": {}})
        else:
            dire({"id": id_, "error": {"code": -32601, "message": f"unknown method: {geste}"}})
    for p in list(EN_COURS.values()):
        arreter(p)


if __name__ == "__main__":
    main()
