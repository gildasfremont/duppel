"""Connect the test page to the real app: the app itself answers, hidden, on its made-up data.

Nothing to add to the app: it is launched and queried as for mac_side.py (`launch` in the manifest; `neuf`, and `message` with
lire and faire). A web page can't talk to a program; this server, on the same machine, passes the messages along.

The connection never blocks. An object or an action the core doesn't know is simulated; an app that is missing, or that stops,
lets the page carry on in front of the fake Mac, and says so.

The handshake: at each start, every object of the contract is read. Those the app gives are taken as they are, even if they
differ from the contract (judging that is mac_side.py's job); the others (`absents`) are simulated."""
import json, sys, threading

import link as lien


class Liaison:
    def __init__(self, fiche):
        # Without a contract, an app with a fake Mac of its own says through its adapter which objects to read (`objets`).
        if x := [k for k, v in (("lancer", fiche.lancer), ("contrat", fiche.f_contrat or fiche.faux_mac)) if not v]:
            sys.exit(f"✗ connecting the real app needs {' and '.join(x)} in the manifest")
        self.fiche, self.verrou, self.mac, self.raison = fiche, threading.Lock(), None, None
        if x := fiche.sans_garde():
            print("⚠ " + x, file=sys.stderr, flush=True)
        self.ouvrir()

    def ouvrir(self):
        try:
            self.mac, self.raison = lien.Mac(self.fiche), None
        except (SystemExit, OSError) as x:
            self.couper(x)

    def couper(self, x):
        x = "it stopped" if isinstance(x, OSError) and self.mac else x
        self.raison = " ".join(str(x).removeprefix("✗ ").split())[:300] or "it stopped"
        if self.mac:
            self.mac.fermer()
        self.mac = None

    def monde(self, objets=None):
        """Every object read without a key, and those the app doesn't know: the page keeps its own. An object it knows without
        serving it right now (error "ailleurs") is in neither."""
        m, absents = {}, []
        for o in objets or [o for o, c in self.fiche.contrat["objects"].items() if not c.get("params")]:
            try:
                if self.fiche.f_contrat and o not in self.fiche.contrat_du_coeur["objects"]:
                    raise lien.Refus("inconnu")
                # Always in the same order: an app may change the order of fields, and the page would redraw for nothing.
                m[o] = json.loads(json.dumps(self.mac.lire(o), sort_keys=True))
            except lien.Refus as x:
                if str(x) != "ailleurs":
                    absents.append(o)
        return m, absents

    def agir(self, action, args):
        """An app that will answer later, or never, has still received the request: its effect will show in its objects."""
        try:
            self.mac.faire(action, args)
        except lien.SansReponse:
            pass

    def repondre(self, m):
        """{valeur} or {erreur: {code}}, with the world when it may have changed; {coupe: reason} if the app is gone."""
        with self.verrou:
            # Starting afresh reopens an app that had stopped, or that was just built.
            if not self.mac and m.get("geste") == "neuf":
                self.ouvrir()
            if not self.mac:
                return {"coupe": self.raison}
            try:
                r, geste = {"valeur": None}, m.get("geste")
                if geste == "neuf":
                    self.mac.neuf()
                    releve = self.fiche.releve_lu()
                    chemin = releve.get("paths", {}).get(m.get("lieu"))
                    if chemin is None:
                        chemin = self.fiche.chemins.get(m.get("lieu"))
                    if chemin is None and m.get("lieu") not in (None, releve["start"]):
                        r["sansChemin"] = True
                    for a in chemin or []:
                        self.agir(a["action"], a.get("args", {}))
                elif geste == "faire":
                    # Outside the core's contract, we know without asking: each app has its own word for "unknown".
                    if self.fiche.f_contrat and m.get("action") not in self.fiche.contrat_du_coeur["actions"]:
                        raise lien.Refus("inconnu")
                    self.agir(m.get("action"), m.get("args"))
                elif geste == "lire":
                    return {"valeur": self.mac.lire(m.get("objet"), m.get("params"))}
                elif geste != "monde":
                    return {"erreur": {"code": "inconnu"}}
            except lien.Refus as x:
                r = {"erreur": {"code": str(x)}}
            except (SystemExit, OSError, ValueError) as x:
                self.couper(x)
                return {"coupe": self.raison}
            try:
                monde, absents = self.monde(m.get("objets"))
                if geste == "neuf":
                    r["absents"] = absents
                return {**r, "monde": monde}
            except (SystemExit, OSError, ValueError) as x:
                self.couper(x)
                return {"coupe": self.raison}

    def fermer(self):
        with self.verrou:
            if self.mac:
                self.mac.fermer()
            self.mac = None
