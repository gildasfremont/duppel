#!/usr/bin/env python3
"""The window Düppel rebuilds, set next to a photo of the real window: same scenes, same sizes. No Mac needed.

    python3 method/likeness.py <app.json> <photos> [scenes…]  the photos from mac_side.py --photos=<photos>
    … --out=<folder>                                             where to write; without, the machine's temporary folder

For an app whose Swift code composes the pages (`composedWindow`). Each placement of the recording (a scene, a size, full screen
or not) that has its photo opens in the rebuilt window. Two differences are measured, page by page:
  place  : the frame where Düppel put the page, against the place the recording gives, in points (the largest of the four
           edges); a page too many, too few, or visible on one side only is reported too;
  render : the share of the page's points that differ between the photo and the rebuilt window (a channel off by more than TINT).
The render is shown, not judged: the photo is taken by the real app, the rebuilt window by the test browser.

Writes contact sheets (the photo on the left, the rebuilt window on the right, the differences below), and a page (index.html)
for a person. Exit code: 1 if a placement differs, if a page is blank on its photo, or if there is no photo."""
import base64, html, json, os, shutil, sys, tempfile, threading, time

import interface, materials, browser
from manifest import options

# Two points differ when one of their three channels is off by more than this (out of 255): anti-aliasing alone stays below.
TINT = 24
# How many pairs a contact sheet holds, one per row.
PER_SHEET = 6

READ = """() => [...document.querySelectorAll("body > iframe")].map((f) => {
  const r = f.getBoundingClientRect();
  return { key: f.name, cadre: [r.x, r.y, r.width, r.height].map(Math.round), z: +f.style.zIndex || 0, visible: getComputedStyle(f).visibility !== "hidden" };
})"""

# Both images brought to the window's size, then counted page by page, within the recorded frame.
RENDER = """async ([a, b, l, h, frames, tint]) => {
  const read = async (u) => { const i = new Image(); i.src = u; await i.decode(); const c = new OffscreenCanvas(l, h), x = c.getContext("2d");
    x.drawImage(i, 0, 0, l, h); return x.getImageData(0, 0, l, h).data; };
  const [p, q] = [await read(a), await read(b)];
  return frames.map(([x0, y0, w, hh]) => {
    let n = 0, d = 0, plain = true;
    for (let y = Math.max(0, y0); y < Math.min(h, y0 + hh); y++) for (let x = Math.max(0, x0); x < Math.min(l, x0 + w); x++) {
      const k = (y * l + x) * 4, o = (Math.max(0, y0) * l + Math.max(0, x0)) * 4; n++;
      if (Math.abs(p[k] - q[k]) > tint || Math.abs(p[k + 1] - q[k + 1]) > tint || Math.abs(p[k + 2] - q[k + 2]) > tint) d++;
      if (p[k] !== p[o] || p[k + 1] !== p[o + 1] || p[k + 2] !== p[o + 2]) plain = false;
    }
    // A page of a single colour on the photo wasn't drawn: its render difference would say nothing.
    return [n ? d / n : 0, plain];
  });
}"""

STYLE = """:root { color-scheme: light dark; } body { margin: 24px; font: 15px system-ui, sans-serif; background: light-dark(#d9dce1, #26282c); color: light-dark(#1f2328, #e8eaed); }
h1 { font-size: 24px; margin: 0 0 16px; } section { margin: 0 0 28px; } .deux { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; align-items: start; }
img { display: block; max-width: 100%; border-radius: 6px; } h2 { font-size: 17px; margin: 0 0 8px; } p { margin: 6px 0 0; } .faux { color: #c62828; font-weight: 600; }"""


def photo_name(p):
    return f"{p['scene']}-{p['size'][0]}x{p['size'][1]}{'-plein' if p['fullScreen'] else ''}.png".replace(" ", "-")


def key(p):
    return p["page"] + (f"|{p['sujet']}" if p.get("sujet") is not None else "")


def differences(wanted, placed):
    """The placement differences, page by page: [(key, text, wrong)]."""
    v, d = {key(p): p for p in wanted}, {p["key"]: p for p in placed}
    for k in sorted(v.keys() | d.keys()):
        if k not in d:
            yield k, "missing from the rebuilt window", True
        elif k not in v:
            yield k, "placed, and the recording doesn't name it", True
        elif v[k]["visible"] != d[k]["visible"]:
            yield k, f"{'visible' if v[k]['visible'] else 'hidden'} in the recording, {'visible' if d[k]['visible'] else 'hidden'} here", True
        elif v[k]["visible"]:
            e = max(abs(a - b) for a, b in zip(v[k]["cadre"], d[k]["cadre"]))
            yield k, f"place off by {e} pt", e > 0


def shoot(manifest, nav, address, p, photos, screens):
    f = interface.Window(nav, manifest, address, p["scene"], {"size": p["size"], "fullScreen": p["fullScreen"]}, None)
    try:
        placed, sure = f.page.evaluate(READ), f.page.evaluate("window.PLACEMENTS?.verified")
        rebuilt = materials.photo(f.page, macos=(without := []), animations="disabled", caret="hide")
    finally:
        f.page.close()
    name = photo_name(p)
    with open(os.path.join(screens, "refaite-" + name), "wb") as d:
        d.write(rebuilt)
    shutil.copyfile(os.path.join(photos, name), os.path.join(screens, "photo-" + name))
    shown = [x for x in p["pages"] if x["visible"]]
    url = lambda b: "data:image/png;base64," + base64.b64encode(b).decode()
    with open(os.path.join(photos, name), "rb") as d:
        photo = d.read()
    t = nav.new_page()
    try:
        render = t.evaluate(RENDER, [url(photo), url(rebuilt), *p["size"], [x["cadre"] for x in shown], TINT])
    finally:
        t.close()
    return {"name": name, "sure": sure, "without": without, "place": list(differences(p["pages"], placed)), "render": [(key(x), r) for x, (r, _) in zip(shown, render)],
            "blank": [key(x) for x, (_, plain) in zip(shown, render) if plain]}


def title(p):
    return f"{p['scene']}, {p['size'][0]}×{p['size'][1]}" + (" full screen" if p["fullScreen"] else "")


def lines(r):
    yield ("places: " + ", ".join(f"{k} {t}" for k, t, _ in r["place"]), any(x[2] for x in r["place"]))
    yield ("render: " + ", ".join(f"{k} {v:.1%}" for k, v in r["render"]), False)
    yield from ((x, False) for x in r["without"])
    if not r["sure"]:
        yield ("the rebuilt window says its placements aren't checked", True)
    if r["blank"]:
        yield ("blank on the photo, a single colour: " + ", ".join(r["blank"]), True)


def page(page_title, pairs, to, prefix=""):
    with open(to, "w", encoding="utf-8") as d:
        d.write(f"<!doctype html><meta charset=utf-8><title>{html.escape(page_title)}</title><style>{STYLE}</style><h1>{html.escape(page_title)}</h1>"
                + "".join(f"<section><h2>{html.escape(title(p))}</h2><div class=deux><img src='{prefix}ecrans/photo-{r['name']}' alt='real window'>"
                          f"<img src='{prefix}ecrans/refaite-{r['name']}' alt='rebuilt window'></div>"
                          + "".join(f"<p{' class=faux' if wrong else ''}>{html.escape(t)}</p>" for t, wrong in lines(r)) + "</section>" for p, r in pairs))


def sheet(nav, page_title, pairs, folder, to):
    at = os.path.join(folder, f".{os.path.basename(to)}.html")
    page(page_title, pairs, at)
    p = nav.new_page(viewport={"width": 1800, "height": 600})
    try:
        p.goto("file://" + interface.quote(at))
        p.wait_for_function("[...document.images].every((i) => i.complete && i.naturalWidth)")
        p.screenshot(path=to, full_page=True)
    finally:
        p.close()
        os.remove(at)


def main():
    f, words, opt = options(__doc__)
    to = next((o.split("=", 1)[1] for o in opt if o.startswith("--out=")), None)
    if x := [o for o in opt if not o.startswith("--out=")]:
        sys.exit(f"✗ unknown option: {', '.join(x)}")
    if not f.composed:
        sys.exit("✗ the manifest has no fenetreFaite: its window is a single page, there is nothing to rebuild")
    if not words or not os.path.isdir(words[0]):
        sys.exit("✗ the photos folder is needed: python3 method/mac_side.py <app.json> --photos=<folder>, on the Mac")
    photos, scenes = os.path.abspath(words[0]), words[1:]
    recorded = [p for p in f.read_recording().get("placements", []) if not scenes or p["scene"] in scenes]
    places = [p for p in recorded if os.path.exists(os.path.join(photos, photo_name(p)))]
    if not places:
        sys.exit(f"✗ no photo of {photos} matches a placement of the recording ({len(recorded)} placements)")

    folder = os.path.abspath(to or os.path.join(tempfile.gettempdir(), "duppel-confronter-" + interface.hashlib.sha256(f.path.encode()).hexdigest()[:12]))
    mark = os.path.join(folder, ".confronter")
    if os.path.isdir(folder) and os.listdir(folder) and not os.path.exists(mark):
        sys.exit(f"✗ {folder} isn't empty, and isn't a comparison already made: nothing was written")
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(os.path.join(folder, "ecrans"), mode=0o700)
    open(mark, "w").close()

    browser.ensure()
    started, s = time.monotonic(), interface.server(f)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    nav = interface.process_browser()
    pairs = [(p, shoot(f, nav, f"http://127.0.0.1:{s.server_address[1]}", p, photos, os.path.join(folder, "ecrans"))) for p in places]
    name = f.composed["title"] or os.path.basename(f.path)
    sheets = []
    for i in range(0, len(pairs), PER_SHEET):
        at = os.path.join(folder, f"planche-{i // PER_SHEET + 1:02}.png")
        sheet(nav, f"{name}: real window, rebuilt window ({i // PER_SHEET + 1} of {-(-len(pairs) // PER_SHEET)})", pairs[i:i + PER_SHEET], folder, at)
        sheets.append(at)
    page(f"{name}: real window, rebuilt window", pairs, os.path.join(folder, "index.html"))

    off = [(p, r) for p, r in pairs if any(x[2] for x in r["place"])]
    for p, r in off:
        print(f"✗ {title(p)}: " + ", ".join(f"{k} {t}" for k, t, wrong in r["place"] if wrong))
    worst = {}
    for _, r in pairs:
        for k, v in r["render"]:
            worst[k] = max(worst.get(k, 0), v)
    print(f"{len(pairs)} placements compared out of {len(recorded)} recorded, {len(off)} with a placement that differs, {time.monotonic() - started:.0f} s")
    print("  render, the largest share of points that differ: " + ", ".join(f"{k} {v:.1%}" for k, v in sorted(worst.items())))
    if n := sum(not r["sure"] for _, r in pairs):
        print(f"  {n} placement(s) the rebuilt window says aren't checked")
    for p, r in pairs:
        if r["blank"]:
            print(f"✗ {title(p)}: blank photo for {', '.join(r['blank'])}, the real page wasn't drawn there")
    for at in sheets:
        print(f"     image {at}")
    print(f"For a person: {os.path.join(folder, 'index.html')}")
    sys.exit(1 if off or any(r["blank"] for _, r in pairs) else 0)


if __name__ == "__main__":
    main()
