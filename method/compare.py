#!/usr/bin/env python3
"""Before and after a change: what the interface shows and what it asks of the Mac, compared screen by screen, then click by
click. No Mac needed, without knowing anything about the app. Whoever makes the change first says whether a difference is expected.

    python3 method/compare.py <app.json> --expect=none                            nothing should change: the tool decides alone
    python3 method/compare.py <app.json> --expect=change                          a change is intended: the tool shows it, the session judges
    python3 method/compare.py <app.json> --expect=change --where=<scene>,<scene>  intended there only: elsewhere, it is a fault
    python3 method/compare.py <app.json> --mutate                                 one difference planted on purpose per kind: each one must be caught
    … <scene> <scene>                                                               these scenes only
    … --quick                                                                       the screens only, without the clicks
    … --before=<commit, branch, or another copy's app.json>                         without, the last commit
    … --report=<folder>                                                             where to write the before | after images
    … --parallel=<n>                                                                how many windows at the same time

Three things are compared: words and controls (appeared, gone, renamed, moved, their state), the look to the pixel, and the
effect of each click (the requests to the Mac, then the screen obtained). A screen that differs is taken a second time: if it
doesn't look like itself from one take to the next, it is called unstable, and doesn't count as a difference.

A version's takes are kept in the machine's temporary folder: as long as the before doesn't change, only the after is replayed.

Exit code: 0 if the expectation is met, 1 otherwise."""
import base64, collections, hashlib, importlib.metadata, io, json, multiprocessing, os, platform, shutil, subprocess, sys, tarfile, tempfile, threading, time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import interface, materials, browser, font
from manifest import Manifest, manifest_renamed, options, read_json, simulations_renamed, temporary

HERE = os.path.dirname(os.path.abspath(__file__))
# How many versions keep their takes on the machine; the oldest goes.
KEPT_VERSIONS = 10
# How many differences get their before | after image; the following ones are told in words.
IMAGES = 8
# In how many scenes the same control (same place, same name) is replayed: the sidebar is the same everywhere.
PER_CONTROL = 2
# The time given, in seconds, to a click from which nothing is expected: a choice already made, a field already being typed in.
IDLE_PATIENCE = 0.3
TAKES = temporary(f"prises-{os.getuid()}")

# The mutation run: what is planted in the after, and the kind of difference that must be caught. Nothing in it knows the interface.
BUTTON = "addEventListener('load', () => { const b = document.createElement('button'); b.textContent = 'broken'; b.style.cssText = 'position:fixed;right:0;bottom:0;z-index:2147483647'; b.onclick = () => FAUX_MAC.recevoir({ geste: 'faire', action: 'ACTION', args: {}, num: 987654 }); document.body.append(b); });"
MUTATIONS = {
    "nothing": ("", "", None),
    "words": ("", "addEventListener('load', () => { const b = document.createElement('p'); b.textContent = 'broken'; b.style.cssText = 'position:fixed;left:50%;top:50%'; document.body.append(b); });", "words"),
    "look": ("", "addEventListener('load', () => { const s = document.createElement('style'); s.textContent = '* { color: #7a1fa2 !important }'; document.head.append(s); });", "look"),
    "request": (BUTTON.replace("ACTION", "broken.one"), BUTTON.replace("ACTION", "broken.two"), "request"),
    "unstable": ("", "addEventListener('load', () => { const b = document.createElement('p'); b.textContent = String(Math.random()); b.style.cssText = 'position:fixed;left:50%;top:50%'; document.body.append(b); });", "unstable"),
}

# The areas that differ between two images, on a 16-pixel grid, neighbouring cells joined. And the image of both side by side.
IMAGE = r"""window.IMAGE = (() => {
  const read = async (b) => createImageBitmap(await (await fetch('data:image/png;base64,' + b)).blob());
  const pixels = (i) => { const c = new OffscreenCanvas(i.width, i.height).getContext('2d'); c.drawImage(i, 0, 0); return c.getImageData(0, 0, i.width, i.height).data; };
  const areas = async (a, b) => {
    const [i, j] = [await read(a), await read(b)], P = 16, L = i.width, H = i.height;
    if (L !== j.width || H !== j.height) return [[0, 0, Math.max(L, j.width), Math.max(H, j.height)]];
    const p = new Uint32Array(pixels(i).buffer), q = new Uint32Array(pixels(j).buffer), l = Math.ceil(L / P), cells = new Set();
    for (let k = 0; k < p.length; k++) if (p[k] !== q[k]) cells.add(((k / L / P) | 0) * l + (((k % L) / P) | 0));
    const r = [];
    for (const c of cells) {
      cells.delete(c);
      const stack = [c]; let x0 = l, y0 = H, x1 = 0, y1 = 0;
      while (stack.length) {
        const d = stack.pop(), x = d % l, y = (d / l) | 0;
        x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
        for (let v = -2; v <= 2; v++) for (let u = -2; u <= 2; u++) { const n = (y + v) * l + x + u; if (x + u >= 0 && x + u < l && cells.delete(n)) stack.push(n); }
      }
      r.push([x0 * P, y0 * P, Math.min((x1 + 1) * P, L), Math.min((y1 + 1) * P, H)]);
    }
    return r;
  };
  const side_by_side = async (a, b, frames) => {
    const i = await read(a), j = await read(b), M = 24, T = 44, c = new OffscreenCanvas(i.width + j.width + 3 * M, Math.max(i.height, j.height) + T + M), d = c.getContext('2d');
    d.fillStyle = '#d9dce1'; d.fillRect(0, 0, c.width, c.height); d.fillStyle = '#1f2328'; d.font = '600 20px system-ui, sans-serif';
    let x = M;
    for (const [name, im] of [['Before', i], ['After', j]]) {
      d.fillText(name, x, 30); d.drawImage(im, x, T);
      d.strokeStyle = '#e5007d'; d.lineWidth = 3;
      for (const [x0, y0, x1, y1] of frames) d.strokeRect(x + x0 - 3, T + y0 - 3, x1 - x0 + 6, y1 - y0 + 6);
      x += im.width + M;
    }
    const t = new Uint8Array(await (await c.convertToBlob()).arrayBuffer());
    let s = ''; for (let k = 0; k < t.length; k += 32768) s += String.fromCharCode(...t.subarray(k, k + 32768));
    return btoa(s);
  };
  return { areas, side_by_side };
})();"""


# --- Takes: in a process, a window, and what it shows.

def take(f, folder, settled=False):
    """The screen, to the pixel and in words. The image is named after its content: two equal names, two equal images."""
    if not settled:
        f.page.evaluate("async () => { await document.fonts.ready; await ESSAI.calme(); }")
    image = materials.photo(f.page, animations="disabled")
    name = hashlib.sha256(image).hexdigest()[:24] + ".png"
    if not os.path.exists(there := os.path.join(folder, name)):
        with open(f"{there}.{os.getpid()}", "wb") as d:
            d.write(image)
        os.replace(d.name, there)
    errors, f.errors[:] = [["error", e[:120], "", 0, 0, 0, 0] for e in f.errors], []
    return {"image": name, "words": f.page.evaluate("ESSAI.inventaire()") + errors}


def open_window(job, shape):
    path, scene, address, folder, planted = job
    manifest = Manifest(path)
    return manifest, interface.Window(interface.process_browser(manifest.engine), manifest, address, scene, interface.shape_size(manifest, shape, scene), None, js=planted)


def at_rest(job):
    """A scene in every window shape: a single opening, then the window changes size as on a Mac."""
    first = next(iter(Manifest(job[0]).shapes))
    manifest, f = open_window(job, first)
    offered = [b for b in f.offered() if b["atteint"]]
    seen = in_shapes(manifest, f, manifest.shapes, job[3])
    f.page.close()
    return {"seen": seen, "offered": offered}


def in_shapes(manifest, f, shapes, folder):
    """One take per window shape, the window resized from one to the next."""
    seen, full = {}, f.full
    for shape in shapes:
        d = interface.shape_size(manifest, shape, f.scene)
        f.page.set_viewport_size({"width": d["size"][0], "height": d["size"][1]})
        if (p := manifest.full_screen) and d.get("fullScreen", False) != full:
            full = not full
            f.page.evaluate("([o, c, v]) => FAUX_MAC.poser(o, c, v)", [p["object"], p["field"], full])
        seen[shape] = take(f, folder)
    return seen


def landmarks(offered):
    """A target's name from one version to the next: its kind, its name, its rank among its likes. Never its classes."""
    n, r = collections.Counter(), {}
    for b in offered:
        tag, _, role = b["genre"].split(" > ")[-1].split("|")[:3]
        c = (role or tag.lower(), b["nom"])
        r[json.dumps([*c, n[c]], ensure_ascii=False)] = b
        n[c] += 1
    return r


def play_clicks(job, batch):
    """A few clicks, each from the fresh scene, in the first window shape: the requests to the Mac, then the screen obtained."""
    manifest, f = open_window(job, next(iter(Manifest(job[0]).shapes)))
    r, intact = {}, True
    for name in batch:
        if not intact:
            f.fresh()
        b = landmarks([x for x in f.offered() if x["atteint"]]).get(name)
        if not b or not (e := f.click(b, IDLE_PATIENCE)):
            r[name], intact = None, False
            continue
        requests = [json.dumps({k: v for k, v in m.items() if k != "num"}, ensure_ascii=False, sort_keys=True) if isinstance(m, dict) else str(m) for m in e["partis"]]
        exits, f.exits[:] = [f"leaves the interface for {s}" for s in f.exits], []
        r[name] = {"requests": requests + exits, **take(f, job[3], settled=True)}
        intact = not e["partis"] and not e["change"] and not e["deplie"] and not exits
    f.page.close()
    return r


_WORKBENCH = []


def workbench():
    if not _WORKBENCH:
        p = interface.process_browser().new_page()
        p.add_script_tag(content=IMAGE)
        _WORKBENCH.append(p)
    return _WORKBENCH[0]


def as_text(f):
    with open(f, "rb") as d:
        return base64.b64encode(d.read()).decode()


def areas(a, b):
    return workbench().evaluate("([a, b]) => IMAGE.areas(a, b)", [as_text(a), as_text(b)])


def side_by_side(a, b, frames, to):
    with open(to, "wb") as d:
        d.write(base64.b64decode(workbench().evaluate("([a, b, c]) => IMAGE.side_by_side(a, b, c)", [as_text(a), as_text(b), frames])))


# --- A version: its files, its server, its takes.

class Version:
    def __init__(self, path, planted=""):
        self.path, self.planted, self.manifest = path, planted, Manifest(path)
        self.recording = self.manifest.read_recording()
        f, h = self.manifest, hashlib.sha256()
        # Everything a screen depends on: the interface, the fake Mac and its answers, the tools here, the browser.
        files = [(os.path.relpath(os.path.join(d, x), f.interface), os.path.join(d, x)) for d, _, l in os.walk(f.interface) for x in l]
        files += [("manifest", path), ("recording", f.recording), *([("rules", f.rules)] if f.rules else [])] + ([("link", f.link_adapter)] if f.link_adapter else [])
        files += [("simulated " + os.path.basename(x), x) for x in f.simulated_files()]
        if f.symbols and os.path.isdir(f.symbols["folder"]):
            files += [("symbol " + x, os.path.join(f.symbols["folder"], x)) for x in os.listdir(f.symbols["folder"])]
        scripts = [f.script(m) for vs in f.declared.values() if vs for m in vs.values() if "script" in m]
        files += [(f"fake Mac {i} {os.path.basename(x)}", x) for i, x in enumerate(f.fake_mac)] + [("script " + os.path.basename(x), x) for x in scripts]
        files += [(x, os.path.join(HERE, x)) for x in ("fake-mac.js", "composed.js", "interface.py", "compare.py", "symbols.py", "materials.py", "materials.js", "font.py", "font.js", "font-mono.woff2")] + [("font", font.file())]
        for name, x in sorted(files):
            with open(x, "rb") as d:
                h.update(name.encode() + b"\0" + hashlib.sha256(d.read()).digest())
        h.update(f"{platform.platform()} {importlib.metadata.version('playwright')} {planted}".encode())
        self.key = h.hexdigest()[:24]
        self.folder = os.path.join(TAKES, self.key)
        os.makedirs(self.folder, mode=0o700, exist_ok=True)
        self.kept_file = os.path.join(self.folder, "prises.json")
        self.takes = read_json(self.kept_file) if os.path.exists(self.kept_file) else {"rest": {}, "clicks": {}}
        os.utime(self.folder)
        s = interface.server(f)
        self.address = f"http://127.0.0.1:{s.server_address[1]}"
        threading.Thread(target=s.serve_forever, daemon=True).start()

    def job(self, scene):
        return (self.path, scene, self.address, self.folder, self.planted)

    def rest(self, pool, scene, fresh=False):
        if fresh or scene not in self.takes["rest"]:
            r = pool.submit(at_rest, self.job(scene)).result()
            if fresh:
                return r
            self.takes["rest"][scene] = r
        return self.takes["rest"][scene]

    def clicks(self, pool, scene, names, fresh=False):
        done = {} if fresh else self.takes["clicks"].setdefault(scene, {})
        left = [n for n in names if n not in done]
        batches = [pool.submit(play_clicks, self.job(scene), left[k:k + interface.PER_BATCH]) for k in range(0, len(left), interface.PER_BATCH)]
        for l in batches:
            done.update(l.result())
        return {n: done[n] for n in names}

    def keep(self):
        with open(self.kept_file + ".neuf", "w", encoding="utf-8") as d:
            json.dump(self.takes, d, ensure_ascii=False)
        os.replace(self.kept_file + ".neuf", self.kept_file)


def tidy(kept):
    l = sorted((os.path.join(TAKES, d) for d in os.listdir(TAKES)), key=os.path.getmtime, reverse=True)
    for d in l[KEPT_VERSIONS:]:
        if d not in kept:
            shutil.rmtree(d, ignore_errors=True)


def earlier(path, before, job):
    """The manifest of the earlier version: another copy, or a commit, from which only what the manifest names is taken out."""
    if before.endswith(".json"):
        return os.path.abspath(before)
    path = os.path.realpath(path)
    git = lambda *a: subprocess.run(["git", "-C", os.path.dirname(path), *a], capture_output=True)
    root = git("rev-parse", "--show-toplevel")
    if root.returncode:
        sys.exit("✗ the manifest isn't in a git repository: give the before with --before=<another copy's app.json>")
    root = os.path.realpath(root.stdout.decode().strip())
    here = os.path.relpath(path, root)
    f = git("show", f"{before}:{here}")
    if f.returncode:
        sys.exit(f"✗ no {here} at \"{before}\": {f.stderr.decode().strip()}")
    d = manifest_renamed(json.loads(f.stdout))
    # An app with a fake Mac of its own doesn't necessarily have a contract, checks or rules.
    names = [d[k] for k in ("interface", "contract", "checks", "recording", "rules", "paths") if isinstance(d.get(k), str)] + d.get("fakeMac", []) + ([d["link"]["adapter"]] if d.get("link", {}).get("adapter") else [])
    names += [ms["script"] for vs in d.get("settings", {}).values() if isinstance(vs, dict) for ms in vs.values() if isinstance(ms, dict) and "script" in ms]
    if d.get("simulations"):
        s = git("show", f"{before}:{os.path.normpath(os.path.join(os.path.dirname(here), d['simulations']))}")
        r = simulations_renamed(json.loads(s.stdout)).get("rules") if not s.returncode else None
        names += [d["simulations"], *([os.path.join(os.path.dirname(d["simulations"]), r)] if r else [])]
    # Their folder may be named without being committed yet.
    if s := (d.get("symbols") or {}).get("folder"):
        names += [s] if not git("cat-file", "-e", f"{before}:{os.path.normpath(os.path.join(os.path.dirname(here), s))}").returncode else []
    wanted = {here, *(os.path.normpath(os.path.join(os.path.dirname(here), n)) for n in names)}
    r = subprocess.run(["git", "-C", root, "archive", "--format=tar", before, "--", *sorted(wanted)], capture_output=True)
    if r.returncode:
        sys.exit(f"✗ \"{before}\" doesn't have everything the manifest names: {r.stderr.decode().strip()}\n"
                 "  If the interface is built and not kept in git, build the before in another copy and give it with --before=<its app.json>")
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t:
        t.extractall(job, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))  # the Mac's Python, 3.9, doesn't have this filter
    return os.path.join(job, here)


# --- Differences, in words. A fact is told once, with every screen where it shows.

def said(m):
    return f"\"{m[1]}\"" + (f" ({m[2]})" if m[2] else "") + ("" if m[0] == "texte" else f" [{m[0]}]")


def word_facts(a, b):
    """[(kind, sentence, boxes)]: what appeared, went, changed name, state or place."""
    by_key = lambda l: {c: [m for m in l if tuple(m[:3]) == c] for c in dict.fromkeys(tuple(m[:3]) for m in l)}
    A, B, gone, came, facts = by_key(a), by_key(b), [], [], []
    for c in {**A, **B}:
        x, y = A.get(c, []), B.get(c, [])
        if len(x) == len(y):
            facts += [("place", f"\"{c[1]}\"", [m[3:], n[3:]]) for m, n in zip(x, y) if any(abs(p - q) > 1 for p, q in zip(m[3:], n[3:]))]
        else:
            # How many stayed in their place? The others went, or came.
            places = [m[3:] for m in y]
            gone += [m for m in x if m[3:] not in places][:max(len(x) - len(y), 0)] if len(x) > len(y) else []
            places = [m[3:] for m in x]
            came += [m for m in y if m[3:] not in places][:max(len(y) - len(x), 0)] if len(y) > len(x) else []
    for m in gone:
        n = next((n for n in came if n[0] == m[0] and (n[1] == m[1] or max(abs(n[3] - m[3]), abs(n[4] - m[4])) <= 2)), None)
        if n:
            came.remove(n)
        facts.append(("words", f"{said(m)} becomes {said(n)}" if n else f"{said(m)} is gone", [m[3:]] + ([n[3:]] if n else [])))
    facts += [("words", f"error: {m[1]}" if m[0] == "error" else f"{said(m)} is new", [m[3:]]) for m in came]
    return facts


def image_facts(a, b, zs, facts):
    """An area of pixels the words don't explain: the look of what is there."""
    touches = lambda z, m: m[0] < z[2] and m[0] + m[2] > z[0] and m[1] < z[3] and m[1] + m[3] > z[1]
    known, l = [m for _, _, bs in facts for m in bs], []
    for z in zs:
        if any(touches(z, m) for m in known):
            continue
        inside = sorted((m for m in b if m[0] != "error" and touches(z, m[3:])), key=lambda m: m[5] * m[6])
        l += [("look", f"\"{m[1]}\"", []) for m in inside] or [("look", "a spot without text or control", [])]
    return l


def compare_versions(before, after, scenes, n, quick=False, stop_early=False):
    """{(kind, sentence): [where…]}, the pairs of takes per spot, the areas, and the counts. Screens first, then clicks;
    `s_arreter`: no clicks if the screens already have a difference, the question is settled."""
    facts, pairs, zs, counts, done = {}, {}, {}, collections.Counter(), {}

    def look(pool, views):
        """[(where, before, after)]: the same pair of images, seen in ten spots, is only compared once."""
        for spot, a, b in views:
            p = (a["image"], b["image"])
            if p[0] != p[1] and p not in done:
                done[p] = pool.submit(areas, os.path.join(before.folder, p[0]), os.path.join(after.folder, p[1]))
        for spot, a, b in views:
            pairs[spot] = (a, b)
            l = word_facts(a["words"], b["words"])
            if t := done.get((a["image"], b["image"])):
                zs[spot] = t.result()
                l += image_facts(a["words"], b["words"], zs[spot], l)
            if "requests" in a and a["requests"] != b["requests"]:
                l.append(("request", f"click on \"{json.loads(spot[2])[1]}\": asked for {'; '.join(a['requests']) or 'nothing'}, asks for {'; '.join(b['requests']) or 'nothing'}", []))
            for kind, sentence, _ in l:
                if spot not in (o := facts.setdefault((kind, sentence), [])):
                    o.append(spot)

    def holds(pool, spot):
        """A screen that doesn't look the same from one take to the next proves nothing."""
        for v, seen_take in zip((before, after), pairs[spot]):
            r = v.clicks(pool, spot[0], [spot[2]], fresh=True)[spot[2]] if spot[2] else v.rest(pool, spot[0], fresh=True)["seen"][spot[1]]
            if r != seen_take:
                return False
        return True

    stable = {}
    with ProcessPoolExecutor(n, multiprocessing.get_context("spawn")) as pool, ThreadPoolExecutor(2 * len(scenes)) as threads:
        def retaken():
            # One retake per fact, on its first spot.
            firsts = [o for o in dict.fromkeys(o[0] for o in facts.values()) if o not in stable]
            stable.update(zip(firsts, threads.map(lambda o: holds(pool, o), firsts)))
            return any(stable[o[0]] for o in facts.values())

        rests = {(v.key, l): threads.submit(v.rest, pool, l) for l in scenes for v in (before, after)}
        X, Y = [{l: rests[v.key, l].result() for l in scenes} for v in (before, after)]
        shapes = [f for f in before.manifest.shapes if f in after.manifest.shapes]
        look(pool, [((l, f, None), X[l]["seen"][f], Y[l]["seen"][f]) for l in scenes for f in shapes])
        counts["screens"] = len(scenes) * len(shapes)
        if quick or stop_early and retaken():
            counts["no clicks"] = 1
        else:
            # The same clicks on both sides, chosen in the before: two per kind in a scene, and the same control in two scenes at
            # most. A new control is already a difference.
            chosen, everywhere = {}, collections.Counter()
            for l in scenes:
                seen, there = collections.Counter(), landmarks(Y[l]["offered"])
                for name, b in landmarks(X[l]["offered"]).items():
                    c = (b["genre"], b["nom"])
                    if name in there and seen[b["genre"]] < interface.PER_KIND and everywhere[c] < PER_CONTROL:
                        seen[b["genre"]] += 1
                        everywhere[c] += 1
                        chosen.setdefault(l, []).append(name)
            played = {(v.key, l): threads.submit(v.clicks, pool, l, names) for l, names in chosen.items() for v in (before, after)}
            P, Q = [{(l, m): played[v.key, l].result()[m] for l, names in chosen.items() for m in names} for v in (before, after)]
            views = [((l, shapes[0], m), P[l, m], Q[l, m]) for l, m in P if P[l, m] and Q[l, m]]
            counts.update({"clicks": len(views), "clicks not played": len(P) - len(views)})
            look(pool, views)
        retaken()
        before.keep()
        after.keep()
    return facts, stable, pairs, zs, counts


def spot_text(spot):
    return f"{spot[0]} ({spot[1]})" + (f" › click \"{json.loads(spot[2])[1]}\"" if spot[2] else "")


def gather(facts, stable):
    """The differences to report: facts seen in exactly the same spots make only one; moves, and looks, make one each.
    [(kind, [sentences], [where])], the most telling first."""
    groups = {}
    for (kind, sentence), spot in facts.items():
        g = kind if stable[spot[0]] else "unstable"
        key = (g, None if g in ("place", "look", "unstable") else frozenset(spot))
        x = groups.setdefault(key, (g, [], []))
        x[1].append(sentence)
        x[2].extend(o for o in spot if o not in x[2])
    return sorted(groups.values(), key=lambda g: (["request", "words", "look", "place", "unstable"].index(g[0]), -len(g[2])))


TITLES = {"look": "Look changed: ", "place": "Moved or resized: ", "unstable": "Unstable, changes from one take to the next without any change: ", "words": "", "request": ""}


def main():
    f, words, opts = options(__doc__)
    value = lambda name, default=None: next((o.split("=", 1)[1] for o in opts if o.startswith(f"--{name}=")), default)
    known = {"--mutate", "--quick"}
    if x := [o for o in opts if o not in known and o.split("=")[0] not in ("--expect", "--where", "--before", "--report", "--parallel") or o in ("--expect", "--where", "--before", "--report")]:
        sys.exit(f"✗ unknown option, or without a value: {', '.join(x)}")
    expected, where = value("expect"), [l for l in (value("where") or "").split(",") if l]
    browser.ensure()
    browser.ensure(f.engine)
    path = os.path.abspath(next(a for a in sys.argv[1:] if not a.startswith("--")))
    n = int(value("parallel", 2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2))
    if "--mutate" in opts:
        sys.exit(mutate(path, f, n))
    if expected not in ("none", "change"):
        sys.exit("✗ state the expectation before looking: --expect=none, or --expect=change")
    if where and expected == "none":
        sys.exit("✗ --where says where a difference is intended: it goes with --expect=change")
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="duppel-avant-") as job:
        before, after = Version(earlier(path, value("before", "HEAD"), job)), Version(path)
        if before.key == after.key:
            print("No difference: the interface, the recording and the rules are the same files.")
            sys.exit(0 if expected == "none" else (print("✗ a difference was expected: the change isn't in what the test looks at (not saved? not built?)"), 1)[1])
        A, B = before.recording["scenes"], after.recording["scenes"]
        if x := [l for l in [*words, *where] if l not in {**A, **B}]:
            sys.exit(f"✗ not a scene of the recording: {', '.join(x)}. Scenes: {', '.join(B)}")
        facts, stable, pairs, zs, counts = compare_versions(before, after, [l for l in A if l in B and (not words or l in words)], n, "--quick" in opts, expected == "none")
        differences = [("words", [f"the scene \"{l}\" is no longer in the recording"], [(l, "", None)]) for l in A if l not in B and (not words or l in words)]
        differences += [("words", [f"the scene \"{l}\" is new in the recording"], [(l, "", None)]) for l in B if l not in A and (not words or l in words)]
        differences += gather(facts, stable)
        report = os.path.abspath(value("report", os.path.join(tempfile.gettempdir(), f"duppel-rapport-{after.key}")))
        os.makedirs(report, exist_ok=True)
        for x in os.listdir(report):
            if x.startswith("ecart-") and x.endswith(".png"):
                os.remove(os.path.join(report, x))
        images = {}
        to_show = [(k, g[2][0]) for k, g in enumerate(differences, 1) if g[2][0] in pairs][:IMAGES]
        if to_show:
            # Two differences seen in the same spot share their image.
            with ProcessPoolExecutor(min(n, len(to_show)), multiprocessing.get_context("spawn")) as pool:
                made = {}
                for k, spot in to_show:
                    if spot not in made:
                        a, b = pairs[spot]
                        there = os.path.join(report, f"ecart-{k}.png")
                        made[spot] = (there, pool.submit(side_by_side, os.path.join(before.folder, a["image"]), os.path.join(after.folder, b["image"]), zs.get(spot, []), there))
                    images[k] = made[spot][0]
                for _, t in made.values():
                    t.result()
        tidy({before.folder, after.folder})
    real, outside = [g for g in differences if g[0] != "unstable"], []
    for k, (kind, sentences, spot) in enumerate(differences, 1):
        out = [o for o in spot if where and o[0] not in where] if kind != "unstable" else []
        outside += out
        more = f" … and {len(sentences) - 8} more" if len(sentences) > 8 else ""
        print(f"É{k} {TITLES[kind]}{(', ' if TITLES[kind] else '; ').join(sentences[:8])}{more}")
        print(f"     in {', '.join(spot_text(o) for o in spot[:4])}" + (f" and {len(spot) - 4} more" if len(spot) > 4 else ""))
        if out:
            print(f"     ✗ outside the scenes where the difference is intended: {', '.join(dict.fromkeys(o[0] for o in out))}")
        if k in images:
            print(f"     image {images[k]}")
    print(f"{counts['screens']} screens and {counts['clicks']} clicks compared{', in ' + ', '.join(words) + ' only' if words else ''}, {len(real)} difference(s), {len(differences) - len(real)} unstable, {time.monotonic() - start:.0f} s"
          + (f"; {counts['clicks not played']} clicks couldn't be played on both sides" if counts["clicks not played"] else "")
          + ("; the clicks weren't played" + (", the screens are enough to answer" if "--quick" not in opts else "") if counts["no clicks"] else ""))
    if expected == "none":
        ok = not differences
        print("✓ no difference, as expected" if ok else "✗ no difference was expected" if real else "✗ nothing proven: what is unstable can't be compared")
    else:
        ok = bool(real) and not outside
        print("✗ a difference was expected, and nothing changes" if not real else "✗ differences outside the intended scenes" if outside else "→ to judge: is it the intended change, and only that? Look at each difference and its image")
    sys.exit(0 if ok else 1)


def mutate(path, f, n):
    scene = next(iter(f.read_recording()["scenes"]))

    def one(case):
        a, b, wanted = case
        before, after = Version(path, a), Version(path, b + " " * 9)
        try:
            return {g[0] for g in gather(*compare_versions(before, after, [scene], 2)[:2])}
        finally:
            for v in (before, after):
                shutil.rmtree(v.folder, ignore_errors=True)
    wrong = 0
    # Each case has its own takes: two cases sharing a folder would erase each other.
    cases = {k: (a + " " * i, b + " " * i, v) for i, (k, (a, b, v)) in enumerate(MUTATIONS.items(), 3)}
    with ThreadPoolExecutor(max(1, n // 2)) as threads:
        for (name, (_, _, wanted)), kinds in zip(cases.items(), threads.map(one, cases.values())):
            ok = wanted in kinds if wanted else not kinds
            wrong += not ok
            print(f"{'✓' if ok else '✗'} {name}: " + (("caught" if ok else f"missed (says: {', '.join(g for g in kinds) or 'no difference'})") if wanted else ("no difference between two takes of the same version" if ok else f"made-up differences: {', '.join(g for g in kinds)}")), flush=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    main()
