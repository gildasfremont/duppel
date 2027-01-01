#!/usr/bin/env python3
"""Connect an app to Düppel, or bring it up to date: the same step, the same list.

    python3 method/configure.py <app.json>

Nothing remembers what was done before, or since which version: the tool reads the manifest and the files it names, as they
are, and says what is in place, what is left to do, what is a choice. The manifest may not exist yet. It runs and changes
nothing.

A change to Düppel that asks something of the apps is added here, as one more setting: that is how they all learn it, the
newcomer as well as the one being updated. Never an instruction made for a single one."""
import json, os, subprocess, sys

import manifest

DONE, TO_DO, CHOICE = "✓", "→", "·"
HERE = os.path.dirname(os.path.abspath(__file__))


class Tracked(dict):
    """The manifest, remembering the settings manifest.py asks it for: those are the ones this version knows. A list written here
    would forget the next one."""
    def __init__(self, d):
        super().__init__(d)
        self.known = set()

    def get(self, k, *default):
        self.known.add(k)
        return super().get(k, *default)

    def __getitem__(self, k):
        self.known.add(k)
        return super().__getitem__(k)


class App:
    """The raw manifest, even incomplete, and the means to query its files."""
    def __init__(self, path):
        self.path, self.folder = os.path.abspath(path), os.path.dirname(os.path.abspath(path))
        self.exists = os.path.isfile(self.path)
        self.fault, d = None, {}
        if self.exists:
            try:
                with open(self.path, encoding="utf-8") as f:
                    d = json.load(f)
                if not isinstance(d, dict):
                    self.fault, d = "a JSON object was expected", {}
            except ValueError as x:
                self.fault = f"unreadable JSON, {x}"
        self.d = manifest.manifest_renamed(d) if d else d
        self.own = bool(self.d.get("fakeMac"))

    def file(self, name):
        return os.path.normpath(os.path.join(self.folder, name))

    def missing(self, *keys):
        """Among these keys, those that aren't in the manifest, or whose file isn't there."""
        l = []
        for c in keys:
            v = self.d.get(c)
            if not v:
                l.append(c)
            else:
                l += [f"{c} ({x})" for x in (v if isinstance(v, list) else [v]) if isinstance(x, str) and not os.path.exists(self.file(x))]
        return l

    def read_json(self, key):
        try:
            with open(self.file(self.d[key]), encoding="utf-8") as f:
                d = json.load(f)
            return {"recording": manifest.recording_renamed, "contract": manifest.contract_renamed, "simulations": manifest.simulations_renamed}.get(key, lambda x: x)(d)
        except (KeyError, OSError, ValueError, TypeError):
            return {}

    def adapter_text(self):
        t = ""
        for x in self.d.get("fakeMac", []):
            if os.path.isfile(self.file(x)):
                with open(self.file(x), encoding="utf-8", errors="replace") as f:
                    t += f.read()
        return t


# A setting: its title, the section of the guide that explains it, and its reading of the app. It returns (state, sentence), or
# None if it doesn't concern the app. The order is the one to do them in.
def check_manifest(a):
    if not a.exists:
        return TO_DO, f"it doesn't exist yet: write it in {a.path}, starting with interface, entry, recording and shapes"
    if a.fault:
        return TO_DO, a.fault
    if m := [k for k in ("interface", "entry", "recording", "shapes") if not a.d.get(k)]:
        return TO_DO, "missing: " + ", ".join(m)
    tracked, read, rename = Tracked(a.d), manifest.read_json, manifest.manifest_renamed
    # The manifest is already under its new names (App): read as it is, so that what manifest.py asks of it is known.
    manifest.read_json = lambda f: tracked if os.path.abspath(f) == a.path else read(f)
    manifest.manifest_renamed = lambda d, *x: d if d is tracked else rename(d, *x)
    try:
        manifest.Manifest(a.path)
    except SystemExit as x:
        return TO_DO, str(x)
    except (KeyError, OSError, ValueError, TypeError, AttributeError) as x:
        return TO_DO, f"it can't be read: {type(x).__name__}, {x}"
    finally:
        manifest.read_json, manifest.manifest_renamed = read, rename
    if x := sorted(set(a.d) - tracked.known):
        return TO_DO, f"this version of Düppel doesn't know {', '.join(x)}: a typo, or a setting that is gone"
    return DONE, "it can be read, and its parts hold together"


def check_interface(a):
    if m := a.missing("interface"):
        return TO_DO, "missing: " + ", ".join(m)
    e = os.path.join(a.file(a.d["interface"]), a.d.get("entry", ""))
    return (DONE, "its start page is there") if a.d.get("entry") and os.path.isfile(e) else (TO_DO, f"its start page isn't there: {e}")


def check_fake_mac(a):
    if a.own:
        m = a.missing("fakeMac")
        return (TO_DO, "missing: " + ", ".join(m)) if m else (DONE, "the app keeps its own")
    if m := a.missing("contract", "checks", "rules"):
        return TO_DO, f"missing: {', '.join(m)}; or fakeMac, if the app already has its own"
    return DONE, "contract, checks and rules are there"


def check_recording(a):
    if a.missing("recording"):
        return TO_DO, "no recording yet: " + ("make it with the app's own means, on a Mac" if a.own else "mac_side with record, on a Mac")
    return DONE, "it is there; whether it is up to date is checked by mac_side" if not a.own else "it is there"


def check_real_app(a):
    if a.d.get("launch"):
        return DONE, "launch is in the manifest; whether the app is built can't be seen from here"
    return (CHOICE if a.own else TO_DO), "add launch: the real app, hidden, then answers the test page (drive with real). If its bench speaks another language, launch names a small program that translates"


def check_outside(a):
    if not a.d.get("launch"):
        return None
    if a.d.get("sandbox"):
        return DONE, "sandbox: the hidden app is locked in, away from the person's data and from the network"
    if not (a.d.get("contract") or a.d.get("outside")):
        return TO_DO, "nothing holds the hidden app back: add sandbox (lock it in), or outside (say which actions act for real)"
    return CHOICE, "the actions that act outside the app are stated. Add sandbox if the app can read real data (contacts, calendar, files)"


def check_adapter(a):
    if not (a.own and a.d.get("launch")):
        return None
    if a.d.get("pages"):
        return DONE, "the manifest describes the fake Mac's shape (pages), the method writes the adapter"
    t = a.adapter_text()
    m = [k for k in ("objets", "accorder", "simuler", "demander", "lireAuVrai") if k not in t]
    if not m:
        return DONE, "the app's fake Mac can hand over to the real app"
    if a.d.get("contract") and "FauxMac" in t:
        return CHOICE, f"doesn't mention {', '.join(m)}: to add only if its names aren't the contract's"
    return TO_DO, f"the adapter doesn't mention {', '.join(m)}. If the fake Mac's world is organised by page, pages in the manifest is enough"


def check_paths(a):
    if not a.d.get("launch") or a.d.get("paths") or a.read_json("recording").get("paths"):
        return None
    return CHOICE, "neither the recording nor the manifest says how to take the real app to a scene: it always starts from its start. Add paths"


def check_symbols(a):
    s = a.d.get("symbols")
    if s:
        d = a.file(s["folder"]) if isinstance(s, dict) and s.get("folder") else ""
        return (DONE, "they are drawn and kept with the app") if os.path.isdir(d) and os.listdir(d) else \
            (TO_DO, "the manifest declares them, none is drawn yet: run symbols on a Mac, then commit the folder")
    # A core that draws system symbols, and a page that receives images from the app: they go through there.
    for x in ((a.d.get("scope") or {}).get("core") or []) if a.d.get("served") else []:
        x = a.file(x)
        for f in [x] if os.path.isfile(x) else (os.path.join(d, n) for d, _, l in os.walk(x) for n in l):
            if f.endswith(".swift"):
                with open(f, encoding="utf-8", errors="replace") as t:
                    if "systemSymbolName" in t.read():
                        return TO_DO, f"{os.path.relpath(f, a.folder)} draws system symbols. If the interface asks the app for them, the test page only shows a grey square: add symbols"
    return None


def check_materials(a):
    def mentions(where, endings, word):
        for x in where:
            for f in [x] if os.path.isfile(x) else (os.path.join(d, n) for d, _, l in os.walk(x) for n in l):
                if f.endswith(endings):
                    with open(f, encoding="utf-8", errors="replace") as t:
                        if word in t.read():
                            return os.path.relpath(f, a.folder)
    asking = mentions([a.file(a.d["interface"])] if isinstance(a.d.get("interface"), str) else [], (".css", ".js", ".mjs", ".html", ".htm"), "-apple-visual-effect")
    if not asking:
        return None
    if a.d.get("materials") == "macos":
        return DONE, "those the interface asks macOS for are shown"
    enabling = mentions([a.file(x) for x in (a.d.get("scope") or {}).get("core") or []], (".swift", ".m", ".mm"), "seSystemAppearance")
    return (TO_DO, f"{asking} asks macOS for materials, and {enabling} turns on the setting that draws them: the test page doesn't show them. Add materials") if enabling else \
        (CHOICE, f"{asking} asks macOS for materials, but nothing in the sources scope names turns on the setting that draws them: the app doesn't show them, nor does the test. If it is turned on elsewhere, add materials")


def check_scope(a):
    p = a.d.get("scope") or {}
    if m := [k for k in ("core", "inApp") if not p.get(k)]:
        return TO_DO, f"scope doesn't give {' or '.join(m)}: plan can't announce whether a change needs a rebuild"
    return DONE, "plan knows what a change involves"


def check_simulations(a):
    actions = {**{k: 1 for k, c in (a.read_json("contract").get("actions") or {}).items() if isinstance(c, dict) and c.get("outside")}, **(a.d.get("outside") or {})}
    m = sorted(set(actions) - set(a.read_json("simulations").get("actions") or {}))
    if m:
        return CHOICE, f"without a simulation, these actions show nothing in the test page: {', '.join(m)}"
    return (DONE, "the actions that act outside the app have their outcomes") if actions else None


def check_copies(a):
    """A file of method/ copied elsewhere in the project no longer follows Düppel. It is recognised by its name and its lines."""
    root = subprocess.run(["git", "-C", a.folder, "rev-parse", "--show-toplevel"], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip() if os.path.isdir(a.folder) else ""
    ours = os.path.realpath(os.path.dirname(HERE))
    if not root or os.path.realpath(root) == ours:
        return None
    lines_of = lambda f: {l.strip() for l in open(f, encoding="utf-8", errors="replace") if len(l.strip()) > 20}
    mine, copies, behind = {f: os.path.join(HERE, f) for f in os.listdir(HERE) if os.path.isfile(os.path.join(HERE, f))}, 0, []
    for f in subprocess.run(["git", "-C", root, "ls-files", "-z"], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.split("\0"):
        there = os.path.join(root, f)
        # Those that `install` put in place are renewed by it.
        if os.path.basename(f) not in mine or f.startswith(("tools/duppel/", "outils/duppel/", "outils/duppel/")) or os.path.realpath(there).startswith(ours + os.sep) or not os.path.isfile(there):
            continue
        here_lines, there_lines = lines_of(mine[os.path.basename(f)]), lines_of(there)
        if here_lines and there_lines and len(here_lines & there_lines) >= min(len(here_lines), len(there_lines)) / 4:
            copies += 1
            if n := len(here_lines - there_lines):
                behind.append(f"{f} ({n} lines of the current version aren't in it)")
    if behind:
        return TO_DO, (f"copy of a Düppel file, out of date or edited: {', '.join(behind)}. Use Düppel's own instead;"
                         " otherwise take it whole again, with what it expects from the others (window.html reads the fenetre.json that mesures writes, in window.py)")
    return (DONE, "the files copied from Düppel are up to date") if copies else None


SETTINGS = [("Manifest", "Using it for another app", check_manifest),
            ("Interface", "The interface test", check_interface),
            ("Fake Mac", "An app that already has its own fake Mac", check_fake_mac),
            ("Recording", "The recording, at a frozen time", check_recording),
            ("Real app", "Connected to the real app", check_real_app),
            ("Actions outside the app", "Connected to the real app", check_outside),
            ("Adapter", "An app that already has its own fake Mac", check_adapter),
            ("Paths", "An app that already has its own fake Mac", check_paths),
            ("Symbols", "System symbols", check_symbols),
            ("Materials", "Mac materials", check_materials),
            ("Scope", "Know before you change", check_scope),
            ("Simulations", "Simulating the outside world", check_simulations),
            ("Copies", "Setting up, the first time and after an update", check_copies)]


def main():
    if len(sys.argv) != 2 or sys.argv[1].startswith("--"):
        sys.exit(__doc__)
    a, left = App(sys.argv[1]), 0
    for title, section, read in SETTINGS:
        if r := read(a):
            state, said = r
            left += state == TO_DO
            print(f"{state} {title}: {said}" + ("" if state == DONE else f". guide(\"{section}\")"))
    print(f"\n{left} to do (→), in this order; · is a choice. After each setting, run configure again." if left else
          "\nNothing to do; · is a choice.")
    print("What the app really does is proven next: interface and fake_mac everywhere" + (", drive with real on a Mac where it is built." if a.d.get("launch") else "."))


if __name__ == "__main__":
    main()
