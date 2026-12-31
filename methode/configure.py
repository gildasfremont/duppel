#!/usr/bin/env python3
"""Connect an app to Düppel, or bring it up to date: the same step, the same list.

    python3 methode/configure.py <app.json>

Nothing remembers what was done before, or since which version: the tool reads the manifest and the files it names, as they
are, and says what is in place, what is left to do, what is a choice. The manifest may not exist yet. It runs and changes
nothing.

A change to Düppel that asks something of the apps is added here, as one more setting: that is how they all learn it, the
newcomer as well as the one being updated. Never an instruction made for a single one."""
import json, os, subprocess, sys

import manifest as fiche

FAIT, A_FAIRE, AU_CHOIX = "✓", "→", "·"
ICI = os.path.dirname(os.path.abspath(__file__))


class Lue(dict):
    """The manifest, remembering the settings manifest.py asks it for: those are the ones this version knows. A list written here
    would forget the next one."""
    def __init__(self, d):
        super().__init__(d)
        self.connus = set()

    def get(self, k, *defaut):
        self.connus.add(k)
        return super().get(k, *defaut)

    def __getitem__(self, k):
        self.connus.add(k)
        return super().__getitem__(k)


class App:
    """The raw manifest, even incomplete, and the means to query its files."""
    def __init__(self, chemin):
        self.chemin, self.dossier = os.path.abspath(chemin), os.path.dirname(os.path.abspath(chemin))
        self.la = os.path.isfile(self.chemin)
        self.faute, d = None, {}
        if self.la:
            try:
                with open(self.chemin, encoding="utf-8") as f:
                    d = json.load(f)
                if not isinstance(d, dict):
                    self.faute, d = "a JSON object was expected", {}
            except ValueError as x:
                self.faute = f"unreadable JSON, {x}"
        self.d = fiche.manifest_renamed(d) if d else d
        self.sien = bool(self.d.get("fakeMac"))

    def fichier(self, nom):
        return os.path.normpath(os.path.join(self.dossier, nom))

    def manque(self, *cles):
        """Among these keys, those that aren't in the manifest, or whose file isn't there."""
        l = []
        for c in cles:
            v = self.d.get(c)
            if not v:
                l.append(c)
            else:
                l += [f"{c} ({x})" for x in (v if isinstance(v, list) else [v]) if isinstance(x, str) and not os.path.exists(self.fichier(x))]
        return l

    def lu(self, cle):
        try:
            with open(self.fichier(self.d[cle]), encoding="utf-8") as f:
                d = json.load(f)
            return {"recording": fiche.recording_renamed, "contract": fiche.contract_renamed, "simulations": fiche.simulations_renamed}.get(cle, lambda x: x)(d)
        except (KeyError, OSError, ValueError, TypeError):
            return {}

    def raccord(self):
        t = ""
        for x in self.d.get("fakeMac", []):
            if os.path.isfile(self.fichier(x)):
                with open(self.fichier(x), encoding="utf-8", errors="replace") as f:
                    t += f.read()
        return t


# A setting: its title, the section of the guide that explains it, and its reading of the app. It returns (state, sentence), or
# None if it doesn't concern the app. The order is the one to do them in.
def la_fiche(a):
    if not a.la:
        return A_FAIRE, f"it doesn't exist yet: write it in {a.chemin}, starting with interface, entry, recording and shapes"
    if a.faute:
        return A_FAIRE, a.faute
    if m := [k for k in ("interface", "entry", "recording", "shapes") if not a.d.get(k)]:
        return A_FAIRE, "missing: " + ", ".join(m)
    lue, lire, renommer = Lue(a.d), fiche.lu, fiche.manifest_renamed
    # The manifest is already under its new names (App): read as it is, so that what manifest.py asks of it is known.
    fiche.lu = lambda f: lue if os.path.abspath(f) == a.chemin else lire(f)
    fiche.manifest_renamed = lambda d, *x: d if d is lue else renommer(d, *x)
    try:
        fiche.Fiche(a.chemin)
    except SystemExit as x:
        return A_FAIRE, str(x)
    except (KeyError, OSError, ValueError, TypeError, AttributeError) as x:
        return A_FAIRE, f"it can't be read: {type(x).__name__}, {x}"
    finally:
        fiche.lu, fiche.manifest_renamed = lire, renommer
    if x := sorted(set(a.d) - lue.connus):
        return A_FAIRE, f"this version of Düppel doesn't know {', '.join(x)}: a typo, or a setting that is gone"
    return FAIT, "it can be read, and its parts hold together"


def l_interface(a):
    if m := a.manque("interface"):
        return A_FAIRE, "missing: " + ", ".join(m)
    e = os.path.join(a.fichier(a.d["interface"]), a.d.get("entry", ""))
    return (FAIT, "its start page is there") if a.d.get("entry") and os.path.isfile(e) else (A_FAIRE, f"its start page isn't there: {e}")


def le_faux_mac(a):
    if a.sien:
        m = a.manque("fakeMac")
        return (A_FAIRE, "missing: " + ", ".join(m)) if m else (FAIT, "the app keeps its own")
    if m := a.manque("contract", "checks", "rules"):
        return A_FAIRE, f"missing: {', '.join(m)}; or fakeMac, if the app already has its own"
    return FAIT, "contract, checks and rules are there"


def le_releve(a):
    if a.manque("recording"):
        return A_FAIRE, "no recording yet: " + ("make it with the app's own means, on a Mac" if a.sien else "mac_side with record, on a Mac")
    return FAIT, "it is there; whether it is up to date is checked by mac_side" if not a.sien else "it is there"


def la_vraie_app(a):
    if a.d.get("launch"):
        return FAIT, "launch is in the manifest; whether the app is built can't be seen from here"
    return (AU_CHOIX if a.sien else A_FAIRE), "add launch: the real app, hidden, then answers the test page (drive with real). If its bench speaks another language, launch names a small program that translates"


def le_dehors(a):
    if not a.d.get("launch"):
        return None
    if a.d.get("sandbox"):
        return FAIT, "sandbox: the hidden app is locked in, away from the person's data and from the network"
    if not (a.d.get("contract") or a.d.get("outside")):
        return A_FAIRE, "nothing holds the hidden app back: add sandbox (lock it in), or outside (say which actions act for real)"
    return AU_CHOIX, "the actions that act outside the app are stated. Add sandbox if the app can read real data (contacts, calendar, files)"


def le_raccord(a):
    if not (a.sien and a.d.get("launch")):
        return None
    if a.d.get("pages"):
        return FAIT, "the manifest describes the fake Mac's shape (pages), the method writes the adapter"
    t = a.raccord()
    m = [k for k in ("objets", "accorder", "simuler", "demander", "lireAuVrai") if k not in t]
    if not m:
        return FAIT, "the app's fake Mac can hand over to the real app"
    if a.d.get("contract") and "FauxMac" in t:
        return AU_CHOIX, f"doesn't mention {', '.join(m)}: to add only if its names aren't the contract's"
    return A_FAIRE, f"the adapter doesn't mention {', '.join(m)}. If the fake Mac's world is organised by page, pages in the manifest is enough"


def les_chemins(a):
    if not a.d.get("launch") or a.d.get("paths") or a.lu("recording").get("paths"):
        return None
    return AU_CHOIX, "neither the recording nor the manifest says how to take the real app to a scene: it always starts from its start. Add paths"


def les_symboles(a):
    s = a.d.get("symbols")
    if s:
        d = a.fichier(s["folder"]) if isinstance(s, dict) and s.get("folder") else ""
        return (FAIT, "they are drawn and kept with the app") if os.path.isdir(d) and os.listdir(d) else \
            (A_FAIRE, "the manifest declares them, none is drawn yet: run symbols on a Mac, then commit the folder")
    # A core that draws system symbols, and a page that receives images from the app: they go through there.
    for x in ((a.d.get("scope") or {}).get("core") or []) if a.d.get("served") else []:
        x = a.fichier(x)
        for f in [x] if os.path.isfile(x) else (os.path.join(d, n) for d, _, l in os.walk(x) for n in l):
            if f.endswith(".swift"):
                with open(f, encoding="utf-8", errors="replace") as t:
                    if "systemSymbolName" in t.read():
                        return A_FAIRE, f"{os.path.relpath(f, a.dossier)} draws system symbols. If the interface asks the app for them, the test page only shows a grey square: add symbols"
    return None


def les_matieres(a):
    def nomme(ou, fins, mot):
        for x in ou:
            for f in [x] if os.path.isfile(x) else (os.path.join(d, n) for d, _, l in os.walk(x) for n in l):
                if f.endswith(fins):
                    with open(f, encoding="utf-8", errors="replace") as t:
                        if mot in t.read():
                            return os.path.relpath(f, a.dossier)
    demande = nomme([a.fichier(a.d["interface"])] if isinstance(a.d.get("interface"), str) else [], (".css", ".js", ".mjs", ".html", ".htm"), "-apple-visual-effect")
    if not demande:
        return None
    if a.d.get("materials") == "macos":
        return FAIT, "those the interface asks macOS for are shown"
    active = nomme([a.fichier(x) for x in (a.d.get("scope") or {}).get("core") or []], (".swift", ".m", ".mm"), "seSystemAppearance")
    return (A_FAIRE, f"{demande} asks macOS for materials, and {active} turns on the setting that draws them: the test page doesn't show them. Add materials") if active else \
        (AU_CHOIX, f"{demande} asks macOS for materials, but nothing in the sources scope names turns on the setting that draws them: the app doesn't show them, nor does the test. If it is turned on elsewhere, add materials")


def la_portee(a):
    p = a.d.get("scope") or {}
    if m := [k for k in ("core", "inApp") if not p.get(k)]:
        return A_FAIRE, f"scope doesn't give {' or '.join(m)}: plan can't announce whether a change needs a rebuild"
    return FAIT, "plan knows what a change involves"


def les_simulations(a):
    actions = {**{k: 1 for k, c in (a.lu("contract").get("actions") or {}).items() if isinstance(c, dict) and c.get("outside")}, **(a.d.get("outside") or {})}
    m = sorted(set(actions) - set(a.lu("simulations").get("actions") or {}))
    if m:
        return AU_CHOIX, f"without a simulation, these actions show nothing in the test page: {', '.join(m)}"
    return (FAIT, "the actions that act outside the app have their outcomes") if actions else None


def les_copies(a):
    """A file of methode/ copied elsewhere in the project no longer follows Düppel. It is recognised by its name and its lines."""
    racine = subprocess.run(["git", "-C", a.dossier, "rev-parse", "--show-toplevel"], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip() if os.path.isdir(a.dossier) else ""
    duppel = os.path.realpath(os.path.dirname(ICI))
    if not racine or os.path.realpath(racine) == duppel:
        return None
    lignes = lambda f: {l.strip() for l in open(f, encoding="utf-8", errors="replace") if len(l.strip()) > 20}
    miens, copies, retard = {f: os.path.join(ICI, f) for f in os.listdir(ICI) if os.path.isfile(os.path.join(ICI, f))}, 0, []
    for f in subprocess.run(["git", "-C", racine, "ls-files", "-z"], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.split("\0"):
        la = os.path.join(racine, f)
        # Those that `installer` put in place are renewed by it.
        if os.path.basename(f) not in miens or f.startswith("outils/duppel/") or os.path.realpath(la).startswith(duppel + os.sep) or not os.path.isfile(la):
            continue
        d_ici, de_la = lignes(miens[os.path.basename(f)]), lignes(la)
        if d_ici and de_la and len(d_ici & de_la) >= min(len(d_ici), len(de_la)) / 4:
            copies += 1
            if n := len(d_ici - de_la):
                retard.append(f"{f} ({n} lines of the current version aren't in it)")
    if retard:
        return A_FAIRE, (f"copy of a Düppel file, out of date or edited: {', '.join(retard)}. Use Düppel's own instead;"
                         " otherwise take it whole again, with what it expects from the others (window.html reads the fenetre.json that mesures writes, in window.py)")
    return (FAIT, "the files copied from Düppel are up to date") if copies else None


REGLAGES = [("Manifest", "Using it for another app", la_fiche),
            ("Interface", "The interface test", l_interface),
            ("Fake Mac", "An app that already has its own fake Mac", le_faux_mac),
            ("Recording", "The recording, at a frozen time", le_releve),
            ("Real app", "Connected to the real app", la_vraie_app),
            ("Actions outside the app", "Connected to the real app", le_dehors),
            ("Adapter", "An app that already has its own fake Mac", le_raccord),
            ("Paths", "An app that already has its own fake Mac", les_chemins),
            ("Symbols", "System symbols", les_symboles),
            ("Materials", "Mac materials", les_matieres),
            ("Scope", "Know before you change", la_portee),
            ("Simulations", "Simulating the outside world", les_simulations),
            ("Copies", "Setting up, the first time and after an update", les_copies)]


def main():
    if len(sys.argv) != 2 or sys.argv[1].startswith("--"):
        sys.exit(__doc__)
    a, reste = App(sys.argv[1]), 0
    for titre, section, lire in REGLAGES:
        if r := lire(a):
            etat, dit = r
            reste += etat == A_FAIRE
            print(f"{etat} {titre}: {dit}" + ("" if etat == FAIT else f". guide(\"{section}\")"))
    print(f"\n{reste} to do (→), in this order; · is a choice. After each setting, run configure again." if reste else
          "\nNothing to do; · is a choice.")
    print("What the app really does is proven next: interface and fake_mac everywhere" + (", drive with real on a Mac where it is built." if a.d.get("launch") else "."))


if __name__ == "__main__":
    main()
