#!/usr/bin/env python3
"""An app's screenshots (its website, its release notes), described once and retaken at each version. No Mac needed, without
opening the app.

    python3 method/screenshots.py <captures.json> [names…]  every screenshot, or those
    … --version=<tag, branch or commit>                        the interface as it was at that version
    … --out=<folder>                                           where to write; without, the file's `out`, or <out>/<version>
    … --check                                                  write nothing, only say what is out of date
    … --parallel=<n>                                           how many windows at the same time

The file says what you want to see, with the manifest's words and drive.py's gestures:

    {"manifest": "app.json", "out": "../captures",
     "common": {"size": "window", "scale": 2, "window": {"radius": 12}},
     "screenshots": {
       "home":   {"caption": "The tasks of a list", "scene": "list"},
       "move":   {"scene": "list", "gestures": ["click Other actions", "hover Move to"], "settings": {"theme": "dark"}},
       "edit":   {"scene": "editing", "around": "[role=dialog]", "margin": 0}}}

  scene      a scene of the recording; without, the start      gestures click, double, right, hover, drag, type, key, scroll, run, outcome, finish
  size       a name from `shapes`, or [width, height]           settings {setting: value}, those of the manifest
  scale      image pixels per point: 2 for a Retina screen
  window     the corners rounded to the given radius, transparent around, and the traffic lights at the measured place; without, the inside alone
  around     only keep this element (CSS selector), with `margin` points around it; without a margin, cut at its corners
  served     {"/photo/": "folder"}: real images instead of the grey squares for what the app serves itself
  format     png, or lossless webp (needs cwebp: on Linux, it installs itself)

A file written with the former names (`fiche`, `captures`, `lieu`, `gestes`…) is read the same way.
`common` applies to all of them; each screenshot can change it. An identical image isn't rewritten: the date and git only move
for what changed. A screenshot that fails doesn't replace the old one. The interface's clock stays at the recording's time: an
image doesn't depend on how long the page took to open.

Exit code: 1 if a screenshot failed, or, with --check, if an image is out of date."""
import base64, multiprocessing, os, re, shutil, subprocess, sys, tempfile, threading, time
from concurrent.futures import ProcessPoolExecutor

import compare, interface, materials, browser, drive, font
from manifest import Manifest, gesture_renamed, read_json, screenshots_renamed

FIELDS = {"caption", "scene", "gestures", "size", "settings", "scale", "window", "around", "margin", "served", "format"}
GESTURES = ("click", "double", "right", "hover", "drag", "type", "key", "scroll", "run", "outcome", "finish")

# The inside cut at the window's corners, and the traffic lights, at the place measured on the real Mac.
DRESS = """async ([b, e, radius, lights]) => {
  const i = await createImageBitmap(await (await fetch('data:image/png;base64,' + b)).blob()), c = new OffscreenCanvas(i.width, i.height), d = c.getContext('2d');
  d.beginPath(); d.roundRect(0, 0, i.width, i.height, radius * e); d.clip(); d.drawImage(i, 0, 0);
  if (lights) {
    const [x0, y0, x1, y1] = lights.map((v) => v * e), r = 7 * e;
    ['#ff5f57', '#febc2e', '#28c840'].forEach((t, k) => { d.fillStyle = t; d.beginPath(); d.arc(x0 + r + k * (x1 - x0 - 2 * r) / 2, (y0 + y1) / 2, r, 0, 7); d.fill(); });
  }
  const t = new Uint8Array(await (await c.convertToBlob()).arrayBuffer());
  let s = ''; for (let k = 0; k < t.length; k += 32768) s += String.fromCharCode(...t.subarray(k, k + 32768));
  return btoa(s);
}"""


class Hands(drive.Main):
    """drive.py's gestures, on the interface alone."""
    def __init__(self, window):
        self.page, self.manifest = window.page, window.f

    def play(self, gesture):
        word, _, rest = gesture.strip().partition(" ")
        word = gesture_renamed(word)
        if word not in GESTURES:
            raise drive.Missed(f"unknown gesture here: {word}. Gestures: {', '.join(GESTURES)}")
        if word == "outcome":
            a, _, i = (x.strip() for x in rest.partition(">"))
            if i not in (l := self.manifest.simulations["actions"].get(a, {}).get("outcomes", {})):
                raise drive.Missed(f"\"{a}\": outcomes {', '.join(l)}" if l else f"\"{a}\" isn't a simulated action")
            self.page.evaluate("([a, i]) => { FAUX_MAC.choisir(a, i); }", [a, i])
            return "", None
        if word == "scroll":
            v = drive.numbers(rest, 1 if len(rest.split()) == 1 else 3)
            t = self.page.viewport_size
            x, y = v[1:] if len(v) == 3 else (t["width"] / 2, t["height"] / 2)
            return "", lambda: (self.page.mouse.move(x, y), self.page.mouse.wheel(0, v[0]))
        return super().play(gesture)


def take(path, address, c):
    """One screenshot: (image, warnings). A description that no longer holds raises Missed, and says why."""
    manifest = Manifest(path)
    shape = {"size": c["size"]} if isinstance(c["size"], list) else interface.shape_size(manifest, c["size"], c["scene"])
    e, notes = c.get("scale", 1), []
    # Each screenshot has its context: it carries the scale.
    nav = interface.process_browser()

    class Scaled:
        new_page = staticmethod(lambda **k: nav.new_page(device_scale_factor=e, **k))
    # The clock stopped at the recording's time: an image doesn't depend on how long the page took to open.
    f = interface.Window(Scaled, manifest, address, c["scene"], shape, None, js="window.HORLOGE_ARRETEE = true;", setting=c.get("settings"))
    try:
        hands, p = Hands(f), f.page
        for g in c.get("gestures", []):
            before = p.evaluate("[ESSAI.empreinte(), FAUX_MAC.recus.length]")
            try:
                _, act = hands.play(g)
                r = act() if act else None
            except drive.Missed as x:
                raise drive.Missed(f"\"{g}\": {x}")
            if isinstance(r, str) and ": error " in r:
                raise drive.Missed(f"\"{g}\"{r}")
            if act:
                p.evaluate("""async ([a, n, d]) => { for (const fin = performance.now() + d; performance.now() < fin && ESSAI.empreinte() === a && FAUX_MAC.recus.length === n;)
                  await new Promise((r) => setTimeout(r, 25)); await ESSAI.calme(); }""", [*before, drive.PATIENCE * 1000])
                if gesture_renamed(g.split()[0]) in ("click", "double", "right", "scroll") and p.evaluate("[ESSAI.empreinte(), FAUX_MAC.recus.length]") == before \
                        and not p.evaluate("/^(INPUT|TEXTAREA)$/.test(document.activeElement?.tagName)"):
                    notes.append(f"\"{g}\" didn't change the screen")
        # The mouse only stays on the image if that was wanted.
        if c.get("gestures") and gesture_renamed(c["gestures"][-1].partition(" ")[0]) != "hover":
            p.mouse.move(-1, -1)
        # An image loaded but not decoded yet would be photographed blank.
        p.evaluate("""async () => { await document.fonts.ready; await Promise.all([...document.images].map((i) => i.decode().catch(() => {}))); await ESSAI.calme(); }""")
        if x := p.evaluate("FAUX_MAC.horsReleve.map((x) => x.objet)"):
            raise drive.Missed(f"the interface asks for {', '.join(dict.fromkeys(x))}, which the recording doesn't have: add a read to the checks")
        if f.errors:
            raise drive.Missed("error in the interface: " + f.errors[0][:200])
        clip = {}
        if c.get("around"):
            l = [(b, x) for x in p.locator(c["around"]).all() if x.is_visible() and (b := x.bounding_box())]
            if len(l) != 1:
                raise drive.Missed(f"around: {len(l)} visible elements match \"{c['around']}\", one is needed")
            m, t, (b, element) = c.get("margin", 0), p.viewport_size, l[0]
            rounding = 0 if m else element.evaluate("(e) => parseFloat(getComputedStyle(e).borderTopLeftRadius) || 0")
            x, y = max(b["x"] - m, 0), max(b["y"] - m, 0)
            clip = {"clip": {"x": x, "y": y, "width": min(b["x"] + b["width"] + m, t["width"]) - x, "height": min(b["y"] + b["height"] + m, t["height"]) - y}}
        image = materials.photo(p, macos=notes, animations="disabled", **clip)
        # An element kept alone is cut at its own corners; the window, at the radius the file gives.
        radius, lights = (rounding, None) if clip else ((c.get("window") or {}).get("radius"), None if shape.get("fullScreen") else manifest.window_of(c["scene"])["trafficLights"])
        if radius or not clip and c.get("window"):
            image = base64.b64decode(compare.workbench().evaluate(DRESS, [base64.b64encode(image).decode(), e, radius, lights]))
        return image, notes
    finally:
        p.close()


def attempt(*job):
    """In a process: a Playwright exception doesn't always travel, its sentence does."""
    try:
        return (*take(*job), None)
    except Exception as x:
        return None, [], str(x) if isinstance(x, drive.Missed) else f"{type(x).__name__}: {str(x).splitlines()[0]}"


def to_webp(png):
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "a.png"), os.path.join(d, "b.webp")
        with open(a, "wb") as x:
            x.write(png)
        subprocess.run(["cwebp", "-quiet", "-lossless", "-exact", a, "-o", b], check=True)
        with open(b, "rb") as x:
            return x.read()


def faults(shots, f):
    """What the file asks for and the manifest or the recording don't have. Said all at once, before opening anything."""
    scenes, P = f.read_recording()["scenes"], f.settings()
    for n, c in shots.items():
        if re.search(r"[^\w.\-/ ]", n) or ".." in n or n.startswith("/"):
            yield f"{n}: a file name, without extension"
        yield from (f"{n}: \"{k}\" isn't a field ({', '.join(sorted(FIELDS))})" for k in c if k not in FIELDS)
        if c["scene"] not in scenes:
            yield f"{n}: \"{c['scene']}\" isn't a scene of the recording ({', '.join(scenes)})"
        t = c["size"]
        if not (isinstance(t, list) and len(t) == 2 and all(isinstance(x, int) and x > 0 for x in t) or isinstance(t, str) and t in f.shapes):
            yield f"{n}: size is [width, height], or {', '.join(f.shapes)}"
        for p, v in c.get("settings", {}).items():
            if v not in P.get(p, {}):
                yield f"{n}: {p} \"{v}\" isn't a setting" + (f" ({', '.join(P[p])})" if p in P else f"; settings: {', '.join(P)}")
        if c.get("window") and not isinstance(c["window"], dict) or c.get("window") and "radius" not in c["window"]:
            yield f"{n}: window needs its radius, {{\"radius\": 12}}, in points"
        if c.get("format", "png") not in ("png", "webp"):
            yield f"{n}: format is png or webp"


def served(manifest, folders):
    """The real images of what the app serves itself: {address: content}."""
    r = {}
    for start, where in folders.items():
        for d, _, l in os.walk(where):
            for x in l:
                with open(os.path.join(d, x), "rb") as y:
                    r[interface.quote(start.rstrip("/") + "/" + os.path.relpath(os.path.join(d, x), where))] = y.read()
    return r


def main():
    words, opt = [a for a in sys.argv[1:] if not a.startswith("--")], [a for a in sys.argv[1:] if a.startswith("--")]
    if not words or "--help" in opt:
        sys.exit(__doc__)
    if x := [o for o in opt if o != "--check" and not re.match(r"--(version|out|parallel)=.", o)]:
        sys.exit(f"✗ unknown option, or without a value: {', '.join(x)}")
    val = lambda name: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{name}=")), None)
    start, source = time.monotonic(), os.path.abspath(words[0])
    d, here = screenshots_renamed(read_json(source)), lambda x: os.path.normpath(os.path.join(os.path.dirname(source), x))
    if x := [k for k in ("manifest", "screenshots") if not d.get(k)]:
        sys.exit(f"✗ {words[0]}: missing {', '.join(x)}")
    if x := [n for n in words[1:] if n not in d["screenshots"]]:
        sys.exit(f"✗ not a screenshot: {', '.join(x)}. Screenshots: {', '.join(d['screenshots'])}")
    version = val("version")
    dest = os.path.abspath(val("out")) if val("out") else here(d["out"]) if d.get("out") else sys.exit("✗ where to write? `out` in the file, or --out=<folder>")
    if version and not val("out"):
        dest = os.path.join(dest, version.replace("/", "-"))

    with tempfile.TemporaryDirectory(prefix="duppel-captures-") as job:
        # The descriptions are always today's; only the interface goes back to the version asked for.
        path = compare.earlier(here(d["manifest"]), version, job) if version else here(d["manifest"])
        f = Manifest(path)
        default = {"scene": f.read_recording()["start"], "size": next(iter(f.shapes))}
        shots = {n: {**default, **d.get("common", {}), **c} for n, c in d["screenshots"].items() if not words[1:] or n in words[1:]}
        if x := list(faults(shots, f)):
            sys.exit("\n".join("✗ " + l for l in x))
        if any(c.get("format") == "webp" for c in shots.values()):
            browser.ensure_package("cwebp", "webp", "format webp", "brew install webp")
        browser.ensure()
        # One server per set of real images: the same one almost always does.
        servers = {}

        def address(c):
            key = tuple(sorted(c.get("served", {}).items()))
            if key not in servers:
                if x := [where for _, where in key if not os.path.isdir(here(where))]:
                    sys.exit(f"✗ served: {here(x[0])} is missing")
                servers[key] = s = interface.server(f, extra=served(f, {k: here(where) for k, where in key}))
                threading.Thread(target=s.serve_forever, daemon=True).start()
            return f"http://127.0.0.1:{servers[key].server_address[1]}"
        n = min(len(shots), int(val("parallel") or (2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2)))
        count = {"new": 0, "changed": 0, "identical": 0, "failed": 0}
        with ProcessPoolExecutor(n, multiprocessing.get_context("spawn")) as pool:
            jobs = {name: pool.submit(attempt, path, address(c), c) for name, c in shots.items()}
            for name, t in jobs.items():
                c, (image, notes, failure) = shots[name], t.result()
                where = os.path.join(dest, f"{name}.{c.get('format', 'png')}")
                if failure:
                    state = "failed"
                else:
                    image = to_webp(image) if c.get("format") == "webp" else image
                    old = open(where, "rb").read() if os.path.exists(where) else None
                    state = "new" if old is None else "identical" if old == image else "changed"
                    if state != "identical" and "--check" not in opt:
                        os.makedirs(os.path.dirname(where), exist_ok=True)
                        with open(where + ".neuf", "wb") as x:
                            x.write(image)
                        os.replace(where + ".neuf", where)
                count[state] += 1
                print(f"{'✗' if failure else '✓'} {name}: {state}" + (f", {c['caption']}" if c.get("caption") else "") + (f"\n     {failure}" + ("; the old image stays" if os.path.exists(where) else "") if failure else ""))
                for x in notes:
                    print(f"     to look at: {x}")
                if state in ("new", "changed") and "--check" not in opt:
                    print(f"     image {where}")
        for s in servers.values():
            s.shutdown()
        if f.undrawn_symbols:
            print(f"  system symbols to draw on a Mac (symbols.py): {', '.join(sorted(f.undrawn_symbols))}")
        if x := [c for c in f.served if not any(c.rstrip("/") == k.rstrip("/") for y in shots.values() for k in y.get("served", {}))]:
            print(f"  as grey squares if a screen shows them, for lack of real images (served): {', '.join(x)}")
    if sys.platform != "darwin":
        what = "Apple's font, with the Mac's widths, but smoothed by this machine" if os.path.exists(font.APPLE) else "the substitute, not macOS's letters"
        print(f"  taken off a Mac, with {what}. To publish, retake them on a Mac")
    said = ", ".join(f"{v} {k}" for k, v in count.items() if v)
    print(f"{said}{f', version {version}' if version else ''}, {time.monotonic() - start:.1f} s → {dest}" + (" (nothing was written)" if "--check" in opt else ""))
    sys.exit(1 if count["failed"] or "--check" in opt and count["new"] + count["changed"] else 0)


if __name__ == "__main__":
    main()
