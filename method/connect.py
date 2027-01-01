"""Connect the test page to the real app: the app itself answers, hidden, on its made-up data.

Nothing to add to the app: it is launched and queried as for mac_side.py (`launch` in the manifest; `neuf`, and `message` with
lire and faire). A web page can't talk to a program; this server, on the same machine, passes the messages along.

The connection never blocks. An object or an action the core doesn't know is simulated; an app that is missing, or that stops,
lets the page carry on in front of the fake Mac, and says so.

The handshake: at each start, every object of the contract is read. Those the app gives are taken as they are, even if they
differ from the contract (judging that is mac_side.py's job); the others (`absents`) are simulated."""
import json, sys, threading

import link


class Connection:
    def __init__(self, manifest):
        # Without a contract, an app with a fake Mac of its own says through its adapter which objects to read (`objets`).
        if x := [k for k, v in (("lancer", manifest.launch), ("contrat", manifest.f_contract or manifest.fake_mac)) if not v]:
            sys.exit(f"✗ connecting the real app needs {' and '.join(x)} in the manifest")
        self.manifest, self.lock, self.mac, self.reason = manifest, threading.Lock(), None, None
        if x := manifest.unguarded():
            print("⚠ " + x, file=sys.stderr, flush=True)
        self.open()

    def open(self):
        try:
            self.mac, self.reason = link.Mac(self.manifest), None
        except (SystemExit, OSError) as x:
            self.cut(x)

    def cut(self, x):
        x = "it stopped" if isinstance(x, OSError) and self.mac else x
        self.reason = " ".join(str(x).removeprefix("✗ ").split())[:300] or "it stopped"
        if self.mac:
            self.mac.close()
        self.mac = None

    def world(self, objects=None):
        """Every object read without a key, and those the app doesn't know: the page keeps its own. An object it knows without
        serving it right now (error "ailleurs") is in neither."""
        m, missing = {}, []
        for o in objects or [o for o, c in self.manifest.contract["objects"].items() if not c.get("params")]:
            try:
                if self.manifest.f_contract and o not in self.manifest.core_contract["objects"]:
                    raise link.Refused("inconnu")
                # Always in the same order: an app may change the order of fields, and the page would redraw for nothing.
                m[o] = json.loads(json.dumps(self.mac.read(o), sort_keys=True))
            except link.Refused as x:
                if str(x) != "ailleurs":
                    missing.append(o)
        return m, missing

    def act(self, action, args):
        """An app that will answer later, or never, has still received the request: its effect will show in its objects."""
        try:
            self.mac.do(action, args)
        except link.NoAnswer:
            pass

    def answer(self, m):
        """{valeur} or {erreur: {code}}, with the world when it may have changed; {coupe: reason} if the app is gone."""
        with self.lock:
            # Starting afresh reopens an app that had stopped, or that was just built.
            if not self.mac and m.get("geste") == "neuf":
                self.open()
            if not self.mac:
                return {"coupe": self.reason}
            try:
                r, gesture = {"valeur": None}, m.get("geste")
                if gesture == "neuf":
                    self.mac.fresh()
                    recording = self.manifest.read_recording()
                    path = recording.get("paths", {}).get(m.get("lieu"))
                    if path is None:
                        path = self.manifest.paths.get(m.get("lieu"))
                    if path is None and m.get("lieu") not in (None, recording["start"]):
                        r["sansChemin"] = True
                    for a in path or []:
                        self.act(a["action"], a.get("args", {}))
                elif gesture == "faire":
                    # Outside the core's contract, we know without asking: each app has its own word for "unknown".
                    if self.manifest.f_contract and m.get("action") not in self.manifest.core_contract["actions"]:
                        raise link.Refused("inconnu")
                    self.act(m.get("action"), m.get("args"))
                elif gesture == "lire":
                    return {"valeur": self.mac.read(m.get("objet"), m.get("params"))}
                elif gesture != "monde":
                    return {"erreur": {"code": "inconnu"}}
            except link.Refused as x:
                r = {"erreur": {"code": str(x)}}
            except (SystemExit, OSError, ValueError) as x:
                self.cut(x)
                return {"coupe": self.reason}
            try:
                world, missing = self.world(m.get("objets"))
                if gesture == "neuf":
                    r["absents"] = missing
                return {**r, "monde": world}
            except (SystemExit, OSError, ValueError) as x:
                self.cut(x)
                return {"coupe": self.reason}

    def close(self):
        with self.lock:
            if self.mac:
                self.mac.close()
            self.mac = None
