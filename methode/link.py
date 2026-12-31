"""The link with the real app, hidden: we talk to it as its interface would, without a page, a screen or a mouse.
One line per command on its input; it answers on its output, then says `ok <n>` when command no. n is done."""
import json, os, queue, signal, subprocess, sys, tempfile, threading, urllib.parse


class Refus(Exception):
    """The app said no; the message is its code."""


class SansReponse(Refus):
    """The app finished the command without answering exactly once."""


def projet(dossier):
    """The app's repository, the only place in the home folder the locked-in app can read."""
    d = os.path.realpath(dossier)
    while not os.path.exists(os.path.join(d, ".git")) and os.path.dirname(d) != d:
        d = os.path.dirname(d)
    return d if os.path.dirname(d) != d else os.path.dirname(os.path.realpath(dossier))


class Mac:
    def __init__(self, fiche, casse=None):
        self.fiche, self.casse, self.dits, self.n, self.num = fiche, casse, [], 0, 0
        self.faits, self.pret = queue.Queue(), threading.Event()
        if not os.path.exists(fiche.lancer[0]):
            sys.exit(f"✗ the app isn't built: {fiche.lancer[0]} is missing")
        # A throwaway folder: the app under test never comes near the real data.
        self.travail = tempfile.TemporaryDirectory(prefix="essai-mac-")
        self.erreurs = tempfile.TemporaryFile("w+")
        commande = [x.replace("{travail}", self.travail.name) for x in fiche.lancer]
        if fiche.bac:
            commande = ["/usr/bin/sandbox-exec", "-D", "PROJET=" + projet(fiche.dossier), "-f", os.path.join(os.path.dirname(os.path.abspath(__file__)), "sandbox.sb"), *commande]
        self.p = subprocess.Popen(commande, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.erreurs, cwd=fiche.dossier, start_new_session=True)
        threading.Thread(target=self._ecouter, daemon=True).start()
        if not self.pret.wait(60) or self.p.poll() is not None:
            self.erreurs.seek(0)
            dit = self.erreurs.read()[-800:]
            self.fermer()
            sys.exit(f"✗ the app never said it was ready\n{dit}")

    def _ecouter(self):
        for l in self.p.stdout:
            mot, _, reste = l.rstrip("\n").partition(" ")
            if mot == "pret":
                self.pret.set()
            elif mot == "ok":
                self.faits.put(int(reste))
            elif mot in ("reponse", "interface", "fenetre", "temoin", "places", "apart"):
                self.dits.append((mot, json.loads(reste)))
        # An app that stops leaves nobody waiting.
        self.pret.set()
        self.faits.put(None)

    def ordre(self, texte):
        """A command, and everything the app said up to its `ok`: we wait for it to finish, never for a delay."""
        self.n += 1
        debut = len(self.dits)
        self.p.stdin.write(texte + "\n")
        self.p.stdin.flush()
        try:
            fait = self.faits.get(timeout=30)
        except queue.Empty:
            fait = None
        if fait != self.n:
            raise SystemExit(f"✗ the app didn't finish the command \"{texte[:80]}\"")
        return self.dits[debut:]

    def _demander(self, message):
        self.num += 1
        if self._commandes:
            nom = message.get("objet") or message["action"]
            message = {"commande": self.fiche.commande(nom), "args": self.fiche.en_positions(nom, message.get("params") or message.get("args") or {})}
        l = self.ordre("message " + json.dumps({**message, "num": self.num}, ensure_ascii=False))
        r = [d for m, d in l if m == "reponse" and d.get("num") == self.num]
        if len(r) != 1:
            raise SansReponse(f"{len(r)} answers instead of one")
        if r[0].get("erreur"):
            raise Refus(r[0]["erreur"]["code"])
        return r[0].get("valeur")

    def lire(self, objet, params=None):
        v = self._demander({"geste": "lire", "objet": objet, "params": params or {}})
        if self.casse == "M1" and isinstance(v, dict) and v:
            v.pop(next(iter(v)))
        return v

    def faire(self, action, args=None):
        if self.casse != "M2":
            self._demander({"geste": "faire", "action": action, "args": args or {}})

    def neuf(self):
        self.ordre("neuf")

    def dit(self, mot):
        """The report of an observation command (`interface`, `fenetre`, `temoin`)."""
        d = next(d for m, d in self.ordre(mot) if m == mot)
        for x in [d, *d.get("fenetres", [])] if self._commandes else []:
            if "messages" in x:
                x["messages"] = [self._au_contrat(m) for m in x["messages"] if m.get("commande") not in self.fiche.hors_coeur]
            if self.fiche.electron is not None and x.get("adresse", "").startswith("file:"):
                x["adresse"] = self._page(x["adresse"])
        return d

    @property
    def _commandes(self):
        """Does the core receive one command per object and per action (Tauri, Electron), rather than the method's messages?"""
        return self.fiche.tauri is not None or self.fiche.electron is not None

    def _page(self, url):
        """The address of an Electron page, relative to the interface files, as the manifest writes it: "electron/interface/tache.html?id=n1"."""
        u = urllib.parse.urlparse(url)
        return os.path.relpath(urllib.parse.unquote(u.path), os.path.realpath(self.fiche.interface)) + (f"?{u.query}" if u.query else "")

    def _au_contrat(self, m):
        """What a page asked of a Tauri or Electron app, in the contract's words. A command the contract doesn't know keeps its name."""
        C = self.fiche.contrat
        if o := next((o for o in C["objects"] if self.fiche.commande(o) == m["commande"]), None):
            return {"geste": "lire", "objet": o, "params": self.fiche.du_canal(o, m["args"])}
        a = next((a for a in C["actions"] if self.fiche.commande(a) == m["commande"]), m["commande"])
        return {"geste": "faire", "action": a, "args": self.fiche.du_canal(a, m["args"]) if a in C["actions"] else m["args"] or {}}

    def places(self, taille, plein, photo=None):
        """Each web view of the hidden window, set to this size: its address, its place, whether it is visible, from bottom to top."""
        return next(d for m, d in self.ordre(f"places {taille[0]} {taille[1]} {int(bool(plein))}" + (f" {photo}" if photo else "")) if m == "places")

    def _signal(self, s):
        try:
            os.killpg(self.p.pid, s)
        except (ProcessLookupError, PermissionError):
            pass    # nobody left in the group

    def fermer(self):
        # The whole group: `launch` may be a go-between, which would exit and leave the app behind.
        self._signal(signal.SIGTERM)
        try:
            self.p.wait(10)
        except subprocess.TimeoutExpired:
            pass
        self._signal(signal.SIGKILL)
        self.p.wait()
        try:
            self.p.stdin.close()
        except OSError:
            pass    # a command left in the pipe of an app already gone
        self.erreurs.close()
        self.travail.cleanup()
