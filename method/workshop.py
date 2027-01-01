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

import pending, compare, together, window
from manifest import Manifest, temporary

HERE = os.path.dirname(os.path.abspath(__file__))
# The address wanted; if another program holds it, the system gives another one.
PORT = 8791
# How often the remote repository is read again, in seconds, as long as someone is looking.
REFRESH = 10
# With nobody looking, in minutes, the server stops; window.py reopens it.
IDLE = 30
PLACE = temporary(f"atelier-{getpass.getuser()}")
AUTHOR = {f"GIT_{q}_{k}": v for q in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "Düppel"), ("EMAIL", "duppel@localhost"))}


def git(where, *a, extra=None, feed=None):
    r = subprocess.run(["git", "-c", "core.quotepath=off", "-C", where, *a], capture_output=True, text=True, encoding="utf-8", errors="replace", input=feed or "", env={**os.environ, **(extra or {})})
    return r.returncode, r.stdout.strip()


class Page:
    """A version of the interface, and its server. The address holds when the version changes."""
    def __init__(self, path, on_disk):
        self.on_disk, self.server, self.view, self.folder = on_disk, None, None, None
        self.lock = threading.Lock()
        self.load(path)

    def load(self, path):
        f = Manifest(path)
        fresh = window.server(f, person=self.on_disk, version=self.version)
        self.manifest, self.view, self.handler = f, window.hashes(f), fresh.RequestHandlerClass
        if self.server:
            return fresh.server_close()

        # The browser keeps its connections: the current version is taken at each request, not at each connection.
        class PerRequest(self.handler):
            do_GET, do_POST = (lambda x: self.handler.do_GET(x)), (lambda x: self.handler.do_POST(x))
        fresh.RequestHandlerClass, self.server = PerRequest, fresh
        threading.Thread(target=fresh.serve_forever, daemon=True).start()

    def version(self):
        with self.lock:
            v = window.hashes(self.manifest)
            if v != self.view:
                try:
                    self.load(self.manifest.path)
                except (SystemExit, OSError, ValueError, KeyError):
                    # A half-written file: the page keeps what it shows, and we read again at the next look.
                    return self.view
            return self.view

    @property
    def port(self):
        return self.server.server_address[1]


class App:
    """An app, and all its branches, whatever folder it was opened from."""
    def __init__(self, path):
        self.manifests, self.pages, self.lock, self.read_at, self.view = {path}, {}, threading.RLock(), 0, None
        self.reading, self.combined = threading.Lock(), {}
        self.name = window.measures(Manifest(path), "/")["nom"]

    def folders(self):
        """[(branch, manifest)]: every working copy on this machine."""
        l = {}
        for path in list(self.manifests):
            if not os.path.exists(path):
                continue
            d = os.path.dirname(path)
            code, root = git(d, "rev-parse", "--show-toplevel")
            if code:
                l[path] = "this folder"
                continue
            rel, block = os.path.relpath(path, os.path.realpath(root)), {}
            for x in git(d, "worktree", "list", "--porcelain")[1].splitlines() + [""]:
                if x:
                    k, _, v = x.partition(" ")
                    block[k] = v
                    continue
                if "worktree" in block:
                    f = os.path.join(os.path.realpath(block["worktree"]), rel)
                    if os.path.exists(f):
                        l[f] = block["branch"].removeprefix("refs/heads/") if "branch" in block else "commit " + block.get("HEAD", "")[:8]
                block = {}
        names = list(l.values())
        return [(b if names.count(b) == 1 else f"{b} ({os.path.relpath(f, os.path.dirname(os.path.commonpath(list(l))))})", b, f) for f, b in l.items()]

    def survey(self):
        """The state of every branch. One reading at a time; whoever arrives meanwhile reads the previous one."""
        if time.time() - self.read_at < REFRESH or not self.reading.acquire(blocking=self.view is None):
            return self.view
        try:
            self.view, self.read_at = self._survey(), time.time()
            return self.view
        finally:
            self.reading.release()

    def _survey(self):
        d, reason = None, None
        for f in sorted(self.manifests):
            try:
                # "Together" merges the works there: a shallow copy is completed, as for together.py --pull.
                d = together.Repo(f, complete=True)
                break
            except together.Failed as x:
                reason = str(x)
        l = []
        known = {b["branch"]: b for b in d.all} if d else {}
        for slug, branch, f in self.folders():
            b = known.get(branch)
            # An announcement not pushed yet, or made without a remote, is read in the folder.
            said = [a["says"] for a in b["works"].values()] if b else []
            l.append({"key": slug, "branch": branch, "said": said, "separate": b["separate"] if b else None, "done": bool(b) and all(a.get("done") for a in b["works"].values()),
                      "here": True, "files": sorted(b["files"]) if b else [], "ref": git(os.path.dirname(f), "rev-parse", "-q", "--verify", "HEAD")[1], "path": f, "announced": bool(b)})
        listed = {x["branch"] for x in l}
        l += [{"key": n, "branch": n, "said": [a["says"] for a in b["works"].values()], "separate": b["separate"], "done": all(a.get("done") for a in b["works"].values()), "here": False,
               "when": b["when"], "files": sorted(b["files"]), "ref": git(d.root, "rev-parse", b["ref"])[1], "announced": True} for n, b in known.items() if n not in listed]
        l.sort(key=lambda x: (not x["here"], x["branch"]))
        self.repo = d
        return {"branches": l, "lag": (d.lag if d else reason), "main": d.main_branch if d else None}

    def find(self, slug):
        return next((x for x in (self.survey() or {"branches": []})["branches"] if x["key"] == slug), None)

    def combine(self, chosen):
        """The combination: {commit, combined, leftOut, crossed}. It is made in git's objects, never in a folder."""
        v, d = self.survey(), self.repo
        if not d or not d.main_branch:
            return None
        l = [b for b in v["branches"] if b["ref"] and b["branch"] != d.main_branch and (b["key"] in chosen if chosen is not None else b["announced"] and not b["separate"])]
        head = git(d.root, "rev-parse", together.REFS + d.main_branch)[1]
        slug = (head, *((b["key"], b["ref"]) for b in l))
        if slug in self.combined:
            return self.combined[slug]
        r = {"combined": [], "leftOut": [], "crossed": []}
        for b in l:
            conflict, fresh = self.merge(d, head, b["ref"])
            if conflict:
                # With whom: the first branch already in that conflicts with it on its own; failing that, the first that touches the same files.
                neighbours = [x for x in l if x["key"] in r["combined"] and d.touches(x["ref"], b["ref"]) & set(conflict)]
                with_whom = next((x["key"] for x in neighbours if self.merge(d, x["ref"], b["ref"])[0]), neighbours[0]["key"] if neighbours else d.main_branch)
                r["leftOut"].append({"key": b["key"], "with": with_whom, "files": conflict})
                continue
            head = fresh
            for x in l:
                if x["key"] in r["combined"] and (shared := sorted(d.touches(x["ref"], b["ref"]) & d.touches(b["ref"], x["ref"]))):
                    r["crossed"].append({"keys": [x["key"], b["key"]], "files": shared})
            r["combined"].append(b["key"])
        r["commit"] = head
        self.combined = {slug: r, **dict(list(self.combined.items())[:7])}
        return r

    def merge(self, d, a, b):
        """(conflicting files, commit). Announcements and the pending list merge by their meaning, as in together.py."""
        if d.contains(a, b):
            return None, a
        code, s = git(d.root, "merge-tree", "--write-tree", "--name-only", "--no-messages", a, b)
        if code not in (0, 1) or not s:
            return ["git can't combine them: it needs version 2.38 or later"], None
        tree, *names = s.splitlines()
        if code:
            left = [n for n in dict.fromkeys(names) if n and n not in d.pending_files and not d.is_announcement(n)]
            if left:
                return left, None
            base = git(d.root, "merge-base", a, b)[1]
            with tempfile.TemporaryDirectory() as t:
                index = {"GIT_INDEX_FILE": os.path.join(t, "index")}
                git(d.root, "read-tree", tree, extra=index)
                for n in dict.fromkeys(filter(None, names)):
                    x, y, z = (git(d.root, "show", f"{r}:{n}") for r in (base, a, b))
                    if n in d.pending_files:
                        empty = "{}"
                        try:
                            body = json.dumps(pending.merge(*(json.loads(q[1] if not q[0] else empty) for q in (x, y, z)))[0], ensure_ascii=False, indent=1) + "\n"
                        except (ValueError, KeyError, TypeError):
                            return [n], None
                    elif y[0] or z[0]:
                        git(d.root, "update-index", "--force-remove", n, extra=index)
                        continue
                    else:
                        body = (y if together.finished(y[1]) else z)[1] + "\n"
                    obj = git(d.root, "hash-object", "-w", "--stdin", feed=body)[1]
                    git(d.root, "update-index", "--add", "--cacheinfo", f"100644,{obj},{n}", extra=index)
                tree = git(d.root, "write-tree", extra=index)[1]
        return None, git(d.root, "commit-tree", tree, "-p", a, "-p", b, "-m", "Combined by Düppel, to have a look", extra=AUTHOR)[1]

    def page(self, slug, commit=None):
        """The port of this page, opened or kept up to date. `commit`: a git version; without, a folder of this machine."""
        with self.lock:
            p = self.pages.get(slug)
            if commit is None:
                b = self.find(slug)
                if not b:
                    raise together.Failed("this branch is no longer there")
                if b["here"]:
                    if not p or not p.on_disk or p.manifest.path != b["path"]:
                        p = self.pages[slug] = Page(b["path"], True)
                    return p.port
                commit = b["ref"]
            if p and getattr(p, "commit", None) == commit:
                return p.port
            work = tempfile.mkdtemp(prefix="duppel-page-")
            path = next(f for f in sorted(self.manifests) if os.path.exists(f))
            fresh = compare.earlier(path, commit, work)
            for f in sorted(self.repo.pending_files):
                code, text = git(os.path.dirname(path), "show", f"{commit}:{f}")
                if not code:
                    # Under its name in that version: the copy reads it as the project would.
                    with open(os.path.join(os.path.dirname(fresh), os.path.basename(f)), "w", encoding="utf-8") as s:
                        s.write(text)
            old = p.folder if p and not p.on_disk else None
            if old:
                with p.lock:
                    p.load(fresh)
            else:
                p = self.pages[slug] = Page(fresh, False)
            p.commit, p.folder = commit, work
            if old:
                shutil.rmtree(old, ignore_errors=True)
            return p.port


class Workshop:
    def __init__(self):
        self.apps, self.looked_at, self.lock = {}, time.time(), threading.Lock()

    def register(self, path):
        """The same app, in another folder or another clone, is the same: its repository and the place of its manifest."""
        path = os.path.realpath(path)
        d = os.path.dirname(path)
        code, root = git(d, "rev-parse", "--show-toplevel")
        who = path
        if not code:
            url = git(d, "remote", "get-url", "origin")[1] or os.path.realpath(os.path.join(d, git(d, "rev-parse", "--git-common-dir")[1]))
            who = re.sub(r"(\.git)?/*$", "", url) + " " + os.path.relpath(path, os.path.realpath(root))
        slug = hashlib.sha256(who.encode()).hexdigest()[:6]
        with self.lock:
            if slug in self.apps:
                self.apps[slug].manifests.add(path)
                self.apps[slug].read_at = 0
            else:
                self.apps[slug] = App(path)
        a = self.apps[slug]
        a.survey()
        return {"app": slug, "page": next((c for c, _, f in a.folders() if f == path), "")}

    def state(self):
        l = []
        for slug, a in list(self.apps.items()):
            v = a.survey()
            l.append({"key": slug, "name": a.name, "lag": v["lag"], "main": v["main"],
                      "branches": [{k: x for k, x in b.items() if k not in ("ref", "path")} for b in v["branches"]]})
        return {"apps": l}

    def open_page(self, m):
        a = self.apps.get(m.get("app"))
        if not a:
            return {"error": "this app is no longer open"}
        try:
            if m.get("page"):
                return {"port": a.page(m["page"])}
            r = a.combine(m.get("with"))
            if not r:
                return {"error": "nothing to combine: " + ((a.view or {}).get("lag") or "no main branch")}
            choice = "\0" + ",".join(sorted(m["with"]) if m.get("with") is not None else ["*"])
            return {"port": a.page(choice, r["commit"]), **{k: r[k] for k in ("combined", "leftOut", "crossed")}}
        except (SystemExit, together.Failed, OSError, ValueError, KeyError) as x:
            return {"error": " ".join(str(x).removeprefix("✗ ").split())[:400]}


def serve():
    """The server, until IDLE without anyone looking."""
    t = Workshop()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def send(self, body, kind="application/json"):
            body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(200)
            for k, v in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def same_host(self):
            """Another site, open in the same browser, has nothing to read or ask for here."""
            if self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost"):
                return True
            self.close_connection = True
            self.send_error(403)

        def do_GET(self):
            path = self.path.split("?")[0]
            if not self.same_host():
                return
            if path == "/":
                with open(os.path.join(HERE, "workshop.html"), "rb") as d:
                    return self.send(d.read(), "text/html")
            if path == "/state.json":
                t.looked_at = time.time()
                return self.send(t.state())
            if path == "/duppel.json":
                return self.send({"duppel": "workshop", "pid": os.getpid()})
            self.send_error(404)

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if not self.same_host():
                return
            # Another site can't set this header unless it is allowed to.
            if self.headers.get("X-Duppel") != "1":
                self.close_connection = True
                return self.send_error(403)
            try:
                m = json.loads(body)
                if self.path == "/open":
                    return self.send(t.open_page(m))
                if self.path == "/register":
                    t.looked_at = time.time()
                    return self.send(t.register(m["manifest"]))
                if self.path == "/stop":
                    self.send({})
                    return threading.Thread(target=s.shutdown).start()
            except (SystemExit, Exception) as x:
                return self.send({"error": f"{type(x).__name__}: {x}"})
            self.send_error(404)

        def log_message(self, *a):
            pass

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request, address):
            if not isinstance(sys.exc_info()[1], ConnectionError):
                super().handle_error(request, address)

    try:
        s = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        s = Server(("127.0.0.1", 0), Handler)
    with open(PLACE + ".neuf", "w") as d:
        json.dump({"port": s.server_address[1]}, d)
    os.replace(PLACE + ".neuf", PLACE)

    def watch():
        while time.time() - t.looked_at < IDLE * 60:
            time.sleep(5)
        s.shutdown()
    threading.Thread(target=watch, daemon=True).start()
    try:
        s.serve_forever()
    finally:
        for a in t.apps.values():
            for p in a.pages.values():
                if p.folder:
                    shutil.rmtree(p.folder, ignore_errors=True)
        os._exit(0)


def ask(port, path, m=None, timeout=60):
    # Never through a proxy: it is this machine.
    q = urllib.request.Request(f"http://127.0.0.1:{port}{path}", None if m is None else json.dumps(m).encode(), {"X-Duppel": "1", "Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=timeout) as r:
        return json.loads(r.read())


# What a server opened by earlier code says it is, and its address to stop it: it speaks none of the new addresses. A new server
# opens beside it and takes its place in PLACE; the old one closes by itself (IDLE), or window.py --stop closes it while PLACE names it.
BEFORE = {"atelier": "/arreter"}


def running(before=False):
    """The port of the server already open on this machine, if it answers and it really is that server. `before`: (port, its
    address to stop it), a server of before included."""
    try:
        with open(PLACE) as d:
            port = json.load(d)["port"]
        kind = ask(port, "/duppel.json", timeout=5).get("duppel")
        if before:
            return (port, "/stop") if kind == "workshop" else (port, BEFORE[kind]) if kind in BEFORE else None
        return port if kind == "workshop" else None
    except (OSError, ValueError, KeyError, AttributeError):
        return None


def open_page(path):
    import fcntl
    # Two agents opening it at the same moment: only one starts it.
    with open(PLACE + ".verrou", "w") as v:
        fcntl.flock(v, fcntl.LOCK_EX)
        port = running()
        if not port:
            with open(PLACE + ".journal", "w") as j:
                p = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--serve"], stdin=subprocess.DEVNULL, stdout=j, stderr=j, start_new_session=True)
            for _ in range(200):
                if (port := running()) or p.poll() is not None:
                    break
                time.sleep(.05)
            if not port:
                with open(PLACE + ".journal") as j:
                    return f"✗ the test page doesn't open\n{j.read()[-1500:]}"
    r = ask(port, "/register", {"manifest": path})
    if r.get("error"):
        return f"✗ {r['error']}"
    print(f"The interface: http://127.0.0.1:{port}/#{r['app']}/{quote(r['page'], safe='')}\n"
          f"The same address shows every branch. It stays open as long as someone looks at it, and closes by itself after {IDLE} minutes with nobody (IDLE, workshop.py); window.py --stop closes it at once.")
    return 0


def stop():
    found = running(before=True)
    if not found:
        return "The test page wasn't open."
    ask(*found, {})
    print("Closed.")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] != ["--serve"]:
        sys.exit(__doc__)
    serve()
