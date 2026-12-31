"""Le lien avec la vraie application, cachée : on lui parle comme le ferait son interface, sans page, sans écran, sans souris.
Une ligne par ordre sur son entrée ; elle répond sur sa sortie, puis dit `ok <n>` quand l'ordre n° n est fait."""
import json, os, queue, signal, subprocess, sys, tempfile, threading, urllib.parse


class Refus(Exception):
    """L'app a répondu non ; le message est son code."""


class SansReponse(Refus):
    """L'app a fini l'ordre sans répondre une fois et une seule."""


def projet(dossier):
    """Le dépôt de l'app, seul endroit du dossier personnel que l'app enfermée peut lire."""
    d = os.path.realpath(dossier)
    while not os.path.exists(os.path.join(d, ".git")) and os.path.dirname(d) != d:
        d = os.path.dirname(d)
    return d if os.path.dirname(d) != d else os.path.dirname(os.path.realpath(dossier))


class Mac:
    def __init__(self, fiche, casse=None):
        self.fiche, self.casse, self.dits, self.n, self.num = fiche, casse, [], 0, 0
        self.faits, self.pret = queue.Queue(), threading.Event()
        if not os.path.exists(fiche.lancer[0]):
            sys.exit(f"✗ l'app n'est pas compilée : {fiche.lancer[0]} manque")
        # Un dossier jetable : l'app d'essai n'approche jamais des vraies données.
        self.travail = tempfile.TemporaryDirectory(prefix="essai-mac-")
        self.erreurs = tempfile.TemporaryFile("w+")
        commande = [x.replace("{travail}", self.travail.name) for x in fiche.lancer]
        if fiche.bac:
            commande = ["/usr/bin/sandbox-exec", "-D", "PROJET=" + projet(fiche.dossier), "-f", os.path.join(os.path.dirname(os.path.abspath(__file__)), "bac.sb"), *commande]
        self.p = subprocess.Popen(commande, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.erreurs, cwd=fiche.dossier, start_new_session=True)
        threading.Thread(target=self._ecouter, daemon=True).start()
        if not self.pret.wait(60) or self.p.poll() is not None:
            self.erreurs.seek(0)
            dit = self.erreurs.read()[-800:]
            self.fermer()
            sys.exit(f"✗ l'app ne s'est pas dite prête\n{dit}")

    def _ecouter(self):
        for l in self.p.stdout:
            mot, _, reste = l.rstrip("\n").partition(" ")
            if mot == "pret":
                self.pret.set()
            elif mot == "ok":
                self.faits.put(int(reste))
            elif mot in ("reponse", "interface", "fenetre", "temoin", "places", "apart"):
                self.dits.append((mot, json.loads(reste)))
        # Une app qui s'arrête ne laisse personne attendre.
        self.pret.set()
        self.faits.put(None)

    def ordre(self, texte):
        """Un ordre, et tout ce que l'app a dit jusqu'à son `ok` : on attend qu'elle ait fini, jamais un délai."""
        self.n += 1
        debut = len(self.dits)
        self.p.stdin.write(texte + "\n")
        self.p.stdin.flush()
        try:
            fait = self.faits.get(timeout=30)
        except queue.Empty:
            fait = None
        if fait != self.n:
            raise SystemExit(f"✗ l'app n'a pas fini l'ordre « {texte[:80]} »")
        return self.dits[debut:]

    def _demander(self, message):
        self.num += 1
        if self._commandes:
            nom = message.get("objet") or message["action"]
            message = {"commande": self.fiche.commande(nom), "args": self.fiche.en_positions(nom, message.get("params") or message.get("args") or {})}
        l = self.ordre("message " + json.dumps({**message, "num": self.num}, ensure_ascii=False))
        r = [d for m, d in l if m == "reponse" and d.get("num") == self.num]
        if len(r) != 1:
            raise SansReponse(f"{len(r)} réponses au lieu d'une")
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
        """Le rapport d'un ordre d'observation (`interface`, `fenetre`, `temoin`)."""
        d = next(d for m, d in self.ordre(mot) if m == mot)
        for x in [d, *d.get("fenetres", [])] if self._commandes else []:
            if "messages" in x:
                x["messages"] = [self._au_contrat(m) for m in x["messages"] if m.get("commande") not in self.fiche.hors_coeur]
            if self.fiche.electron is not None and x.get("adresse", "").startswith("file:"):
                x["adresse"] = self._page(x["adresse"])
        return d

    @property
    def _commandes(self):
        """Le cœur reçoit-il une commande par objet et par action (Tauri, Electron), plutôt que les messages de la méthode ?"""
        return self.fiche.tauri is not None or self.fiche.electron is not None

    def _page(self, url):
        """L'adresse d'une page d'Electron, rapportée aux fichiers de l'interface, comme l'écrit la fiche : « electron/interface/tache.html?id=n1 »."""
        u = urllib.parse.urlparse(url)
        return os.path.relpath(urllib.parse.unquote(u.path), os.path.realpath(self.fiche.interface)) + (f"?{u.query}" if u.query else "")

    def _au_contrat(self, m):
        """Ce qu'une page a demandé à une app Tauri ou Electron, dans les mots du contrat. Une commande qu'il ne connaît pas garde son nom."""
        C = self.fiche.contrat
        if o := next((o for o in C["objets"] if self.fiche.commande(o) == m["commande"]), None):
            return {"geste": "lire", "objet": o, "params": self.fiche.du_canal(o, m["args"])}
        a = next((a for a in C["actions"] if self.fiche.commande(a) == m["commande"]), m["commande"])
        return {"geste": "faire", "action": a, "args": self.fiche.du_canal(a, m["args"]) if a in C["actions"] else m["args"] or {}}

    def places(self, taille, plein, photo=None):
        """Chaque vue web de la fenêtre cachée, mise à cette taille : son adresse, sa place, si elle se voit, de bas en haut."""
        return next(d for m, d in self.ordre(f"places {taille[0]} {taille[1]} {int(bool(plein))}" + (f" {photo}" if photo else "")) if m == "places")

    def _signal(self, s):
        try:
            os.killpg(self.p.pid, s)
        except (ProcessLookupError, PermissionError):
            pass    # plus personne dans le groupe

    def fermer(self):
        # Tout le groupe : `lancer` peut être un intermédiaire, qui partirait en laissant l'app derrière lui.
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
            pass    # un ordre resté dans le tuyau d'une app déjà partie
        self.erreurs.close()
        self.travail.cleanup()
