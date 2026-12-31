"""A single address per machine for every test page: each branch has its own, and you move from one to the other. `window.py`
opens it; a second work, or a second app, joins it instead of opening another one.

- A branch open in a folder of this machine is shown as it is on disk, even before a commit.
- A branch announced from elsewhere (the cloud, another machine; together.py) is shown at its last push.
- "Together" combines the main branch and the work in progress, without touching any branch or any folder. A work that conflicts
  with another is left out, and that is said. A separate work only goes in if it is chosen.

Each page has its own small server, on a port the system gives: an app names its files from the root."""
import getpass, hashlib, json, os, re, shutil, subprocess, sys, tempfile, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote

import pending as attente, compare as comparer, together as ensemble, window as fenetre
from manifest import Fiche

ICI = os.path.dirname(os.path.abspath(__file__))
# The address wanted; if another program holds it, the system gives another one.
PORT = 8791
# How often the remote repository is read again, in seconds, as long as someone is looking.
RELEVER = 10
# With nobody looking, in minutes, the server stops; window.py reopens it.
VEILLE = 30
OU = os.path.join(tempfile.gettempdir(), f"duppel-atelier-{getpass.getuser()}")
AUTEUR = {f"GIT_{q}_{k}": v for q in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "Düppel"), ("EMAIL", "duppel@localhost"))}


def git(ou, *a, plus=None, entree=None):
    r = subprocess.run(["git", "-c", "core.quotepath=off", "-C", ou, *a], capture_output=True, text=True, encoding="utf-8", errors="replace", input=entree or "", env={**os.environ, **(plus or {})})
    return r.returncode, r.stdout.strip()


class Page:
    """A version of the interface, and its server. The address holds when the version changes."""
    def __init__(self, chemin, sur_disque):
        self.sur_disque, self.serveur, self.vue, self.dossier = sur_disque, None, None, None
        self.verrou = threading.Lock()
        self.prendre(chemin)

    def prendre(self, chemin):
        f = Fiche(chemin)
        neuf = fenetre.serveur(f, personne=self.sur_disque, version=self.version)
        self.fiche, self.vue, self.repondre = f, fenetre.empreintes(f), neuf.RequestHandlerClass
        if self.serveur:
            return neuf.server_close()

        # The browser keeps its connections: the current version is taken at each request, not at each connection.
        class Passe(self.repondre):
            do_GET, do_POST = (lambda x: self.repondre.do_GET(x)), (lambda x: self.repondre.do_POST(x))
        neuf.RequestHandlerClass, self.serveur = Passe, neuf
        threading.Thread(target=neuf.serve_forever, daemon=True).start()

    def version(self):
        with self.verrou:
            v = fenetre.empreintes(self.fiche)
            if v != self.vue:
                try:
                    self.prendre(self.fiche.chemin)
                except (SystemExit, OSError, ValueError, KeyError):
                    # A half-written file: the page keeps what it shows, and we read again at the next look.
                    return self.vue
            return self.vue

    @property
    def port(self):
        return self.serveur.server_address[1]


class App:
    """An app, and all its branches, whatever folder it was opened from."""
    def __init__(self, chemin):
        self.fiches, self.pages, self.verrou, self.lu, self.vue = {chemin}, {}, threading.RLock(), 0, None
        self.en_releve, self.reunies = threading.Lock(), {}
        self.nom = fenetre.mesures(Fiche(chemin), "/")["nom"]

    def dossiers(self):
        """[(branch, manifest)]: every working copy on this machine."""
        l = {}
        for chemin in list(self.fiches):
            if not os.path.exists(chemin):
                continue
            d = os.path.dirname(chemin)
            code, racine = git(d, "rev-parse", "--show-toplevel")
            if code:
                l[chemin] = "this folder"
                continue
            rel, bloc = os.path.relpath(chemin, os.path.realpath(racine)), {}
            for x in git(d, "worktree", "list", "--porcelain")[1].splitlines() + [""]:
                if x:
                    k, _, v = x.partition(" ")
                    bloc[k] = v
                    continue
                if "worktree" in bloc:
                    f = os.path.join(os.path.realpath(bloc["worktree"]), rel)
                    if os.path.exists(f):
                        l[f] = bloc["branch"].removeprefix("refs/heads/") if "branch" in bloc else "commit " + bloc.get("HEAD", "")[:8]
                bloc = {}
        noms = list(l.values())
        return [(b if noms.count(b) == 1 else f"{b} ({os.path.relpath(f, os.path.dirname(os.path.commonpath(list(l))))})", b, f) for f, b in l.items()]

    def relever(self):
        """The state of every branch. One reading at a time; whoever arrives meanwhile reads the previous one."""
        if time.time() - self.lu < RELEVER or not self.en_releve.acquire(blocking=self.vue is None):
            return self.vue
        try:
            self.vue, self.lu = self._relever(), time.time()
            return self.vue
        finally:
            self.en_releve.release()

    def _relever(self):
        d, raison = None, None
        for f in sorted(self.fiches):
            try:
                # "Together" merges the works there: a shallow copy is completed, as for together.py --pull.
                d = ensemble.Depot(f, complet=True)
                break
            except ensemble.Rate as x:
                raison = str(x)
        l = []
        connus = {b["branche"]: b for b in d.tous} if d else {}
        for cle, branche, f in self.dossiers():
            b = connus.get(branche)
            # An announcement not pushed yet, or made without a remote, is read in the folder.
            dits = [a["says"] for a in b["travaux"].values()] if b else []
            l.append({"cle": cle, "branche": branche, "dits": dits, "aPart": b["aPart"] if b else None, "fini": bool(b) and all(a.get("done") for a in b["travaux"].values()),
                      "ici": True, "fichiers": sorted(b["fichiers"]) if b else [], "ref": git(os.path.dirname(f), "rev-parse", "-q", "--verify", "HEAD")[1], "chemin": f, "annonce": bool(b)})
        la = {x["branche"] for x in l}
        l += [{"cle": n, "branche": n, "dits": [a["says"] for a in b["travaux"].values()], "aPart": b["aPart"], "fini": all(a.get("done") for a in b["travaux"].values()), "ici": False,
               "quand": b["quand"], "fichiers": sorted(b["fichiers"]), "ref": git(d.racine, "rev-parse", b["ref"])[1], "annonce": True} for n, b in connus.items() if n not in la]
        l.sort(key=lambda x: (not x["ici"], x["branche"]))
        self.depot = d
        return {"branches": l, "retard": (d.retard if d else raison), "principale": d.principale if d else None}

    def trouver(self, cle):
        return next((x for x in (self.relever() or {"branches": []})["branches"] if x["cle"] == cle), None)

    def reunir(self, avec):
        """The combination: {commit, dedans, dehors, croises}. It is made in git's objects, never in a folder."""
        v, d = self.relever(), self.depot
        if not d or not d.principale:
            return None
        l = [b for b in v["branches"] if b["ref"] and b["branche"] != d.principale and (b["cle"] in avec if avec is not None else b["annonce"] and not b["aPart"])]
        tete = git(d.racine, "rev-parse", ensemble.REFS + d.principale)[1]
        cle = (tete, *((b["cle"], b["ref"]) for b in l))
        if cle in self.reunies:
            return self.reunies[cle]
        r = {"dedans": [], "dehors": [], "croises": []}
        for b in l:
            conflit, neuf = self.fusionner(d, tete, b["ref"])
            if conflit:
                # With whom: the first branch already in that conflicts with it on its own; failing that, the first that touches the same files.
                voisins = [x for x in l if x["cle"] in r["dedans"] and d.touches(x["ref"], b["ref"]) & set(conflit)]
                avec_qui = next((x["cle"] for x in voisins if self.fusionner(d, x["ref"], b["ref"])[0]), voisins[0]["cle"] if voisins else d.principale)
                r["dehors"].append({"cle": b["cle"], "avec": avec_qui, "fichiers": conflit})
                continue
            tete = neuf
            for x in l:
                if x["cle"] in r["dedans"] and (communs := sorted(d.touches(x["ref"], b["ref"]) & d.touches(b["ref"], x["ref"]))):
                    r["croises"].append({"cles": [x["cle"], b["cle"]], "fichiers": communs})
            r["dedans"].append(b["cle"])
        r["commit"] = tete
        self.reunies = {cle: r, **dict(list(self.reunies.items())[:7])}
        return r

    def fusionner(self, d, a, b):
        """(conflicting files, commit). Announcements and the pending list merge by their meaning, as in together.py."""
        if d.contient(a, b):
            return None, a
        code, s = git(d.racine, "merge-tree", "--write-tree", "--name-only", "--no-messages", a, b)
        if code not in (0, 1) or not s:
            return ["git can't combine them: it needs version 2.38 or later"], None
        arbre, *noms = s.splitlines()
        if code:
            reste = [n for n in dict.fromkeys(noms) if n and n not in d.f_attentes and not d.annonce(n)]
            if reste:
                return reste, None
            base = git(d.racine, "merge-base", a, b)[1]
            with tempfile.TemporaryDirectory() as t:
                index = {"GIT_INDEX_FILE": os.path.join(t, "index")}
                git(d.racine, "read-tree", arbre, plus=index)
                for n in dict.fromkeys(filter(None, noms)):
                    x, y, z = (git(d.racine, "show", f"{r}:{n}") for r in (base, a, b))
                    if n in d.f_attentes:
                        vide = "{}"
                        try:
                            corps = json.dumps(attente.reunir(*(json.loads(q[1] if not q[0] else vide) for q in (x, y, z)))[0], ensure_ascii=False, indent=1) + "\n"
                        except (ValueError, KeyError, TypeError):
                            return [n], None
                    elif y[0] or z[0]:
                        git(d.racine, "update-index", "--force-remove", n, plus=index)
                        continue
                    else:
                        corps = (y if ensemble.fini(y[1]) else z)[1] + "\n"
                    objet = git(d.racine, "hash-object", "-w", "--stdin", entree=corps)[1]
                    git(d.racine, "update-index", "--add", "--cacheinfo", f"100644,{objet},{n}", plus=index)
                arbre = git(d.racine, "write-tree", plus=index)[1]
        return None, git(d.racine, "commit-tree", arbre, "-p", a, "-p", b, "-m", "Combined by Düppel, to have a look", plus=AUTEUR)[1]

    def page(self, cle, commit=None):
        """The port of this page, opened or kept up to date. `commit`: a git version; without, a folder of this machine."""
        with self.verrou:
            p = self.pages.get(cle)
            if commit is None:
                b = self.trouver(cle)
                if not b:
                    raise ensemble.Rate("this branch is no longer there")
                if b["ici"]:
                    if not p or not p.sur_disque or p.fiche.chemin != b["chemin"]:
                        p = self.pages[cle] = Page(b["chemin"], True)
                    return p.port
                commit = b["ref"]
            if p and getattr(p, "commit", None) == commit:
                return p.port
            travail = tempfile.mkdtemp(prefix="duppel-page-")
            chemin = next(f for f in sorted(self.fiches) if os.path.exists(f))
            neuf = comparer.d_avant(chemin, commit, travail)
            for f in sorted(self.depot.f_attentes):
                code, liste = git(os.path.dirname(chemin), "show", f"{commit}:{f}")
                if not code:
                    # Under its name in that version: the copy reads it as the project would.
                    with open(os.path.join(os.path.dirname(neuf), os.path.basename(f)), "w", encoding="utf-8") as s:
                        s.write(liste)
            vieux = p.dossier if p and not p.sur_disque else None
            if vieux:
                with p.verrou:
                    p.prendre(neuf)
            else:
                p = self.pages[cle] = Page(neuf, False)
            p.commit, p.dossier = commit, travail
            if vieux:
                shutil.rmtree(vieux, ignore_errors=True)
            return p.port


class Atelier:
    def __init__(self):
        self.apps, self.regard, self.verrou = {}, time.time(), threading.Lock()

    def inscrire(self, chemin):
        """The same app, in another folder or another clone, is the same: its repository and the place of its manifest."""
        chemin = os.path.realpath(chemin)
        d = os.path.dirname(chemin)
        code, racine = git(d, "rev-parse", "--show-toplevel")
        qui = chemin
        if not code:
            url = git(d, "remote", "get-url", "origin")[1] or os.path.realpath(os.path.join(d, git(d, "rev-parse", "--git-common-dir")[1]))
            qui = re.sub(r"(\.git)?/*$", "", url) + " " + os.path.relpath(chemin, os.path.realpath(racine))
        cle = hashlib.sha256(qui.encode()).hexdigest()[:6]
        with self.verrou:
            if cle in self.apps:
                self.apps[cle].fiches.add(chemin)
                self.apps[cle].lu = 0
            else:
                self.apps[cle] = App(chemin)
        a = self.apps[cle]
        a.relever()
        return {"app": cle, "page": next((c for c, _, f in a.dossiers() if f == chemin), "")}

    def etat(self):
        l = []
        for cle, a in list(self.apps.items()):
            v = a.relever()
            l.append({"cle": cle, "nom": a.nom, "retard": v["retard"], "principale": v["principale"],
                      "branches": [{k: x for k, x in b.items() if k not in ("ref", "chemin")} for b in v["branches"]]})
        return {"apps": l}

    def ouvrir(self, m):
        a = self.apps.get(m.get("app"))
        if not a:
            return {"erreur": "this app is no longer open"}
        try:
            if m.get("page"):
                return {"port": a.page(m["page"])}
            r = a.reunir(m.get("avec"))
            if not r:
                return {"erreur": "nothing to combine: " + ((a.vue or {}).get("retard") or "no main branch")}
            choix = "\0" + ",".join(sorted(m["avec"]) if m.get("avec") is not None else ["*"])
            return {"port": a.page(choix, r["commit"]), **{k: r[k] for k in ("dedans", "dehors", "croises")}}
        except (SystemExit, ensemble.Rate, OSError, ValueError, KeyError) as x:
            return {"erreur": " ".join(str(x).removeprefix("✗ ").split())[:400]}


def servir():
    """The server, until VEILLE without anyone looking."""
    t = Atelier()

    class Sert(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def rendre(self, corps, genre="application/json"):
            corps = corps if isinstance(corps, bytes) else json.dumps(corps, ensure_ascii=False).encode()
            self.send_response(200)
            for k, v in (("Content-Type", genre + "; charset=utf-8"), ("Content-Length", str(len(corps))), ("Cache-Control", "no-store")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(corps)

        def sur(self):
            """Another site, open in the same browser, has nothing to read or ask for here."""
            if self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost"):
                return True
            self.close_connection = True
            self.send_error(403)

        def do_GET(self):
            chemin = self.path.split("?")[0]
            if not self.sur():
                return
            if chemin == "/":
                with open(os.path.join(ICI, "workshop.html"), "rb") as d:
                    return self.rendre(d.read(), "text/html")
            if chemin == "/etat.json":
                t.regard = time.time()
                return self.rendre(t.etat())
            if chemin == "/duppel.json":
                return self.rendre({"duppel": "atelier", "pid": os.getpid()})
            self.send_error(404)

        def do_POST(self):
            corps = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if not self.sur():
                return
            # Another site can't set this header unless it is allowed to.
            if self.headers.get("X-Duppel") != "1":
                self.close_connection = True
                return self.send_error(403)
            try:
                m = json.loads(corps)
                if self.path == "/ouvrir":
                    return self.rendre(t.ouvrir(m))
                if self.path == "/inscrire":
                    t.regard = time.time()
                    return self.rendre(t.inscrire(m["fiche"]))
                if self.path == "/arreter":
                    self.rendre({})
                    return threading.Thread(target=s.shutdown).start()
            except (SystemExit, Exception) as x:
                return self.rendre({"erreur": f"{type(x).__name__}: {x}"})
            self.send_error(404)

        def log_message(self, *a):
            pass

    class Serveur(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, demande, adresse):
            if not isinstance(sys.exc_info()[1], ConnectionError):
                super().handle_error(demande, adresse)

    try:
        s = Serveur(("127.0.0.1", PORT), Sert)
    except OSError:
        s = Serveur(("127.0.0.1", 0), Sert)
    with open(OU + ".neuf", "w") as d:
        json.dump({"port": s.server_address[1]}, d)
    os.replace(OU + ".neuf", OU)

    def veiller():
        while time.time() - t.regard < VEILLE * 60:
            time.sleep(5)
        s.shutdown()
    threading.Thread(target=veiller, daemon=True).start()
    try:
        s.serve_forever()
    finally:
        for a in t.apps.values():
            for p in a.pages.values():
                if p.dossier:
                    shutil.rmtree(p.dossier, ignore_errors=True)
        os._exit(0)


def demander(port, chemin, m=None, delai=60):
    # Never through a proxy: it is this machine.
    q = urllib.request.Request(f"http://127.0.0.1:{port}{chemin}", None if m is None else json.dumps(m).encode(), {"X-Duppel": "1", "Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=delai) as r:
        return json.loads(r.read())


def deja():
    """The port of the server already open on this machine, if it answers and it really is that server."""
    try:
        with open(OU) as d:
            port = json.load(d)["port"]
        return port if demander(port, "/duppel.json", delai=5).get("duppel") == "atelier" else None
    except (OSError, ValueError, KeyError, AttributeError):
        return None


def ouvrir(chemin):
    import fcntl
    # Two agents opening it at the same moment: only one starts it.
    with open(OU + ".verrou", "w") as v:
        fcntl.flock(v, fcntl.LOCK_EX)
        port = deja()
        if not port:
            with open(OU + ".journal", "w") as j:
                p = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--serve"], stdin=subprocess.DEVNULL, stdout=j, stderr=j, start_new_session=True)
            for _ in range(200):
                if (port := deja()) or p.poll() is not None:
                    break
                time.sleep(.05)
            if not port:
                with open(OU + ".journal") as j:
                    return f"✗ the test page doesn't open\n{j.read()[-1500:]}"
    r = demander(port, "/inscrire", {"fiche": chemin})
    if r.get("erreur"):
        return f"✗ {r['erreur']}"
    print(f"The interface: http://127.0.0.1:{port}/#{r['app']}/{quote(r['page'], safe='')}\n"
          f"The same address shows every branch. It stays open as long as someone looks at it, and closes by itself after {VEILLE} minutes with nobody (VEILLE, workshop.py); window.py --stop closes it at once.")
    return 0


def arreter():
    port = deja()
    if not port:
        return "The test page wasn't open."
    demander(port, "/arreter", {})
    print("Closed.")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] != ["--serve"]:
        sys.exit(__doc__)
    servir()
