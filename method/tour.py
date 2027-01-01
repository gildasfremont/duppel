#!/usr/bin/env python3
"""Every screen of the interface at a glance: each scene of the recording, in each setting the app declares. No Mac needed.

    python3 method/tour.py <app.json> [scenes…]       every scene, or those
    … --pin=<setting>=<value>[,<setting>=<value>]         start from these values: --pin=language=en-US,size=smallest
    … --combine                                           every combination; without, a single setting changes at a time
    … --out=<folder>                                      where to write; without, the machine's temporary folder
    … --parallel=<n>                                      how many windows at the same time

The settings are those of the manifest (`settings`, and `shapes` for the size), as many as the app wants, plus those every
browser knows when the interface takes them into account (theme, contrast). Each value gives a view. A screen already shown,
to the pixel, isn't shown twice; a setting that changes nothing is reported.

Writes contact sheets, for a session, and a page (index.html) for a person. The tool shows, it doesn't judge the layout.
Exit code: 1 if a screen raised an error."""
import html, itertools, json, multiprocessing, os, re, shutil, sys, tempfile, threading, time
from concurrent.futures import ProcessPoolExecutor

import compare, interface, browser
from manifest import Manifest, options, setting_renamed

# How many screens a contact sheet holds, three across: beyond that, the words can't be read on it.
PER_SHEET = 12

STYLE = """:root { color-scheme: light dark; } body { margin: 24px; font: 15px system-ui, sans-serif; background: light-dark(#d9dce1, #26282c); color: light-dark(#1f2328, #e8eaed); }
h1 { font-size: 24px; margin: 0 0 16px; } main { display: grid; grid-template-columns: repeat(COLUMNS); gap: 20px; align-items: start; }
figure { margin: 0; min-width: 0; } figure img { display: block; max-width: 100%; max-height: 460px; border-radius: 6px; } figcaption { padding: 6px 0 0; font-weight: 600; }"""


def shoot(path, scene, address, folder, setting, shapes):
    """A scene in a setting: one opening, then each window shape asked for."""
    manifest = Manifest(path)
    f = interface.Window(interface.process_browser(manifest.engine), manifest, address, scene, interface.shape_size(manifest, shapes[0], scene), None, setting=setting)
    seen = compare.in_shapes(manifest, f, shapes, folder)
    f.page.close()
    return {shape: (v["image"], [m[1] for m in v["words"] if m[0] == "error"]) for shape, v in seen.items()}


def sheet(title, screens, folder, to):
    """[(scene, image)] on a single image."""
    p = interface.process_browser().new_page(viewport={"width": 2000, "height": 600})
    page = os.path.join(folder, f".{os.path.basename(to)}.html")
    try:
        with open(page, "w", encoding="utf-8") as d:
            d.write(f"<meta charset=utf-8><style>{STYLE.replace('COLUMNS', '3, 1fr')}</style><h1>{html.escape(title)}</h1><main>"
                    + "".join(f"<figure><img src='ecrans/{i}'><figcaption>{html.escape(l)}</figcaption></figure>" for l, i in screens) + "</main>")
        p.goto("file://" + interface.quote(page))
        # An image not decoded yet leaves a blank cell: we wait until they all are, never for a delay.
        p.wait_for_function("[...document.images].every((i) => i.complete && i.naturalWidth)")
        p.screenshot(path=to, full_page=True)
    finally:
        p.close()
        os.remove(page)


def whole_page(name, views, folder):
    """A person's page: one view at a time, and the screen at real size in one click."""
    data = json.dumps([{"name": n, "screens": e, "same": k} for n, e, k in views], ensure_ascii=False).replace("<", "\\u003c")
    with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as d:
        d.write(f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{html.escape(name)}, screens</title>
<style>{STYLE.replace('COLUMNS', 'auto-fill, minmax(min(100%, 420px), 1fr)')} nav {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 16px; }} button {{ font: inherit; padding: 6px 12px; }} button[aria-pressed=true] {{ font-weight: 700; outline: 2px solid; }}</style></head>
<body><h1>{html.escape(name)}, screens</h1><nav></nav><p></p><main></main><script>
const views = {data}, nav = document.querySelector("nav"), main = document.querySelector("main");
const show = (v) => {{
  [...nav.children].forEach((b, i) => b.setAttribute("aria-pressed", views[i] === v));
  document.querySelector("p").textContent = v.same ? `${{v.same}} other screen(s), the same as in an earlier view` : "";
  main.replaceChildren(...v.screens.map(([scene, image]) => {{
    const f = document.createElement("figure"), a = document.createElement("a"), i = new Image(), c = document.createElement("figcaption");
    a.href = i.src = "ecrans/" + image; a.target = "_blank"; i.alt = scene; c.textContent = scene; a.append(i); f.append(a, c); return f;
  }}));
}};
nav.append(...views.map((v) => {{ const b = document.createElement("button"); b.textContent = v.name; b.onclick = () => show(v); return b; }}));
show(views[0]);
</script></body></html>""")


def advice(f, P):
    """What the interface shows of its settings, and the manifest doesn't say."""
    t = "\n".join(f.texts())
    if "language" not in P and re.search(r"navigator\.languages?\b", t):
        yield "the interface follows the browser's language, and the manifest doesn't say which: settings, language"
    widths = [interface.shape_size(f, x)["size"][0] for x in f.shapes]
    thresholds = {round(float(n) * (1 if u == "px" else 16)): side for side, n, u in re.findall(r"@media[^{]*?\((max|min)-width:\s*([\d.]+)(px|r?em)\)", t)}
    for s, side in sorted(thresholds.items()):
        if s < f.read_recording()["window"]["minSize"][0]:
            continue  # the window doesn't go down that far
        below = [w for w in widths if (w <= s if side == "max" else w < s)]
        if len(below) in (0, len(widths)):
            yield f"the layout changes at {s} px, and all the manifest's sizes are {'above' if not below else 'below'}"


def main():
    f, words, opt = options(__doc__)
    value = lambda name, default=None: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{name}=")), default)
    if x := [o for o in opt if o != "--combine" and not re.match(r"--(pin|out|parallel)=.", o)]:
        sys.exit(f"✗ unknown option, or without a value: {', '.join(x)}")
    scenes = list(f.read_recording()["scenes"])
    if x := [l for l in words if l not in scenes]:
        sys.exit(f"✗ not a scene of the recording: {', '.join(x)}. Scenes: {', '.join(scenes)}")
    scenes = [l for l in scenes if not words or l in words]
    P = {"size": list(f.shapes), **{p: list(vs) for p, vs in f.settings().items()}}
    start = {p: vs[0] for p, vs in P.items()}
    for x in filter(None, (value("pin") or "").split(",")):
        p, v = setting_renamed(*x.partition("=")[::2])
        if v not in P.get(p, []):
            sys.exit(f"✗ \"{x}\": " + (f"{p} is one of {', '.join(P[p])}" if p in P else f"the settings are {', '.join(P)}"))
        start[p], P[p] = v, [v]
    if "--combine" in opt:
        settings = [dict(zip(P, c)) for c in itertools.product(*P.values())]
        settings.sort(key=lambda r: r != start)
    else:
        settings = [start, *({**start, p: v} for p, vs in P.items() for v in vs if v != start[p])]
    label = lambda r: ", ".join(r.values()) if r == start or "--combine" in opt else next(f"{p}: {v}" for p, v in r.items() if v != start[p])

    folder = os.path.abspath(value("out", os.path.join(tempfile.gettempdir(), "duppel-visite-" + interface.hashlib.sha256(f.path.encode()).hexdigest()[:12])))
    mark = os.path.join(folder, ".visite")
    if os.path.isdir(folder) and os.listdir(folder) and not os.path.exists(mark):
        sys.exit(f"✗ {folder} isn't empty, and isn't a tour already made: nothing was written")
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(os.path.join(folder, "ecrans"), mode=0o700)
    open(mark, "w").close()

    browser.ensure()
    browser.ensure(f.engine)
    started, s = time.monotonic(), interface.server(f)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{s.server_address[1]}"
    n = int(value("parallel", 2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2))
    # One opening serves every size of the same setting.
    by_setting = {}
    for r in settings:
        by_setting.setdefault(json.dumps({p: v for p, v in r.items() if p != "size"}), []).append(r["size"])
    errors, views, sheets, shown = {}, [], [], set()
    with ProcessPoolExecutor(n, multiprocessing.get_context("spawn")) as pool:
        jobs = {(key, l): pool.submit(shoot, f.path, l, address, os.path.join(folder, "ecrans"), json.loads(key), shapes) for key, shapes in by_setting.items() for l in scenes}
        seen = lambda r, l: jobs[json.dumps({p: v for p, v in r.items() if p != "size"}), l].result()[r["size"]]
        for r in settings:
            for l in scenes:
                for e in seen(r, l)[1]:
                    errors.setdefault(e, []).append(f"{l} ({label(r)})")
            screens = [(l, seen(r, l)[0]) for l in scenes]
            new = [x for x in screens if x not in shown]
            shown.update(new)
            views.append((label(r), new, len(screens) - len(new)))
        for k, (name, screens, _) in enumerate(views, 1):
            batches = [screens[i:i + PER_SHEET] for i in range(0, len(screens), PER_SHEET)]
            for i, t in enumerate(batches, 1):
                at = os.path.join(folder, f"planche-{k:02}-{i}.png")
                sheets.append((k, at, pool.submit(sheet, name + (f" ({i} of {len(batches)})" if len(batches) > 1 else ""), t, folder, at)))
        for _, _, t in sheets:
            t.result()
    whole_page(os.path.basename(f.interface) if not (m := re.search(r"<title>(.+?)</title>", interface.entry_read(f).decode("utf-8", "replace"))) else html.unescape(m[1]), [v for v in views if v[1]], folder)

    for k, (name, screens, same) in enumerate(views, 1):
        print(f"V{k} {name}: " + (f"{len(screens)} screens" + (f", {same} already shown above" if same else "") if screens else "✗ no further screen: this setting changes nothing"))
        for _, at, _ in (x for x in sheets if x[0] == k):
            print(f"     image {at}")
    alike = {}
    for l, i in views[0][1]:
        alike.setdefault(i, []).append(l)
    for x in (x for x in alike.values() if len(x) > 1):
        print(f"  the same screen under several scenes: {', '.join(x)}")
    for e, where in errors.items():
        print(f"✗ error: {e}\n     in {', '.join(where[:4])}" + (f" and {len(where) - 4} more" if len(where) > 4 else ""))
    for c in advice(f, P):
        print(f"  to state in the manifest: {c}")
    print(f"{len(scenes)} scenes, {len(settings)} settings ({'; '.join(f'{p}: ' + ', '.join(vs) for p, vs in P.items())}), {time.monotonic() - started:.0f} s"
          + ("" if "--combine" in opt or len(P) < 2 else "; one setting at a time, --combine for the combinations"))
    print(f"For a person: {os.path.join(folder, 'index.html')}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
