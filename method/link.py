"""The link with the real app, hidden: we talk to it as its interface would, without a page, a screen or a mouse.
One line per command on its input; it answers on its output, then says `ok <n>` when command no. n is done."""
import json, os, queue, signal, subprocess, sys, tempfile, threading, urllib.parse


class Refused(Exception):
    """The app said no; the message is its code."""


class NoAnswer(Refused):
    """The app finished the command without answering exactly once."""


def project(folder):
    """The app's repository, the only place in the home folder the locked-in app can read."""
    d = os.path.realpath(folder)
    while not os.path.exists(os.path.join(d, ".git")) and os.path.dirname(d) != d:
        d = os.path.dirname(d)
    return d if os.path.dirname(d) != d else os.path.dirname(os.path.realpath(folder))


class Mac:
    def __init__(self, manifest, fault=None):
        self.manifest, self.fault, self.said, self.n, self.num = manifest, fault, [], 0, 0
        self.done, self.ready = queue.Queue(), threading.Event()
        if not os.path.exists(manifest.launch[0]):
            sys.exit(f"✗ the app isn't built: {manifest.launch[0]} is missing")
        # A throwaway folder: the app under test never comes near the real data.
        self.workdir = tempfile.TemporaryDirectory(prefix="essai-mac-")
        self.errors = tempfile.TemporaryFile("w+")
        command = [x.replace("{travail}", self.workdir.name) for x in manifest.launch]
        if manifest.sandbox:
            command = ["/usr/bin/sandbox-exec", "-D", "PROJET=" + project(manifest.folder), "-f", os.path.join(os.path.dirname(os.path.abspath(__file__)), "sandbox.sb"), *command]
        self.p = subprocess.Popen(command, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors, cwd=manifest.folder, start_new_session=True)
        threading.Thread(target=self._listen, daemon=True).start()
        if not self.ready.wait(60) or self.p.poll() is not None:
            self.errors.seek(0)
            tail = self.errors.read()[-800:]
            self.close()
            sys.exit(f"✗ the app never said it was ready\n{tail}")

    def _listen(self):
        for l in self.p.stdout:
            word, _, rest = l.rstrip("\n").partition(" ")
            if word == "pret":
                self.ready.set()
            elif word == "ok":
                self.done.put(int(rest))
            elif word in ("reponse", "interface", "fenetre", "temoin", "places", "apart"):
                self.said.append((word, json.loads(rest)))
        # An app that stops leaves nobody waiting.
        self.ready.set()
        self.done.put(None)

    def command(self, text):
        """A command, and everything the app said up to its `ok`: we wait for it to finish, never for a delay."""
        self.n += 1
        start = len(self.said)
        self.p.stdin.write(text + "\n")
        self.p.stdin.flush()
        try:
            finished = self.done.get(timeout=30)
        except queue.Empty:
            finished = None
        if finished != self.n:
            raise SystemExit(f"✗ the app didn't finish the command \"{text[:80]}\"")
        return self.said[start:]

    def _ask(self, message):
        self.num += 1
        if self._per_command:
            name = message.get("objet") or message["action"]
            message = {"commande": self.manifest.command(name), "args": self.manifest.to_positions(name, message.get("params") or message.get("args") or {})}
        l = self.command("message " + json.dumps({**message, "num": self.num}, ensure_ascii=False))
        r = [d for m, d in l if m == "reponse" and d.get("num") == self.num]
        if len(r) != 1:
            raise NoAnswer(f"{len(r)} answers instead of one")
        if r[0].get("erreur"):
            raise Refused(r[0]["erreur"]["code"])
        return r[0].get("valeur")

    def read(self, obj, params=None):
        v = self._ask({"geste": "lire", "objet": obj, "params": params or {}})
        if self.fault == "M1" and isinstance(v, dict) and v:
            v.pop(next(iter(v)))
        return v

    def do(self, action, args=None):
        if self.fault != "M2":
            self._ask({"geste": "faire", "action": action, "args": args or {}})

    def fresh(self):
        self.command("neuf")

    def report(self, word):
        """The report of an observation command (`interface`, `fenetre`, `temoin`)."""
        d = next(d for m, d in self.command(word) if m == word)
        for x in [d, *d.get("fenetres", [])] if self._per_command else []:
            if "messages" in x:
                x["messages"] = [self._in_contract(m) for m in x["messages"] if m.get("commande") not in self.manifest.outside_core]
            if self.manifest.electron is not None and x.get("adresse", "").startswith("file:"):
                x["adresse"] = self._page(x["adresse"])
        return d

    @property
    def _per_command(self):
        """Does the core receive one command per object and per action (Tauri, Electron), rather than the method's messages?"""
        return self.manifest.tauri is not None or self.manifest.electron is not None

    def _page(self, url):
        """The address of an Electron page, relative to the interface files, as the manifest writes it: "electron/interface/task.html?id=n1"."""
        u = urllib.parse.urlparse(url)
        return os.path.relpath(urllib.parse.unquote(u.path), os.path.realpath(self.manifest.interface)) + (f"?{u.query}" if u.query else "")

    def _in_contract(self, m):
        """What a page asked of a Tauri or Electron app, in the contract's words. A command the contract doesn't know keeps its name."""
        C = self.manifest.contract
        if o := next((o for o in C["objects"] if self.manifest.command(o) == m["commande"]), None):
            return {"geste": "lire", "objet": o, "params": self.manifest.from_channel(o, m["args"])}
        a = next((a for a in C["actions"] if self.manifest.command(a) == m["commande"]), m["commande"])
        return {"geste": "faire", "action": a, "args": self.manifest.from_channel(a, m["args"]) if a in C["actions"] else m["args"] or {}}

    def places(self, size, full, photo=None):
        """Each web view of the hidden window, set to this size: its address, its place, whether it is visible, from bottom to top."""
        return next(d for m, d in self.command(f"places {size[0]} {size[1]} {int(bool(full))}" + (f" {photo}" if photo else "")) if m == "places")

    def _signal(self, s):
        try:
            os.killpg(self.p.pid, s)
        except (ProcessLookupError, PermissionError):
            pass    # nobody left in the group

    def close(self):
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
        self.errors.close()
        self.workdir.cleanup()
