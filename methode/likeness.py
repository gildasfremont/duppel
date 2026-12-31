#!/usr/bin/env python3
"""The window Düppel rebuilds, set next to a photo of the real window: same scenes, same sizes. No Mac needed.

    python3 methode/likeness.py <app.json> <photos> [scenes…]  the photos from mac_side.py --photos=<photos>
    … --out=<folder>                                             where to write; without, the machine's temporary folder

For an app whose Swift code composes the pages (`composedWindow`). Each placement of the recording (a scene, a size, full screen
or not) that has its photo opens in the rebuilt window. Two differences are measured, page by page:
  place  : the frame where Düppel put the page, against the place the recording gives, in points (the largest of the four
           edges); a page too many, too few, or visible on one side only is reported too;
  render : the share of the page's points that differ between the photo and the rebuilt window (a channel off by more than TEINTE).
The render is shown, not judged: the photo is taken by the real app, the rebuilt window by the test browser.

Writes contact sheets (the photo on the left, the rebuilt window on the right, the differences below), and a page (index.html)
for a person. Exit code: 1 if a placement differs, if a page is blank on its photo, or if there is no photo."""
import base64, html, json, os, shutil, sys, tempfile, threading, time

import interface, materials as matieres, browser as navigateur
from manifest import options

# Two points differ when one of their three channels is off by more than this (out of 255): anti-aliasing alone stays below.
TEINTE = 24
# How many pairs a contact sheet holds, one per row.
PAR_PLANCHE = 6

LIRE = """() => [...document.querySelectorAll("body > iframe")].map((f) => {
  const r = f.getBoundingClientRect();
  return { cle: f.name, cadre: [r.x, r.y, r.width, r.height].map(Math.round), z: +f.style.zIndex || 0, visible: getComputedStyle(f).visibility !== "hidden" };
})"""

# Both images brought to the window's size, then counted page by page, within the recorded frame.
RENDU = """async ([a, b, l, h, cadres, teinte]) => {
  const lire = async (u) => { const i = new Image(); i.src = u; await i.decode(); const c = new OffscreenCanvas(l, h), x = c.getContext("2d");
    x.drawImage(i, 0, 0, l, h); return x.getImageData(0, 0, l, h).data; };
  const [p, q] = [await lire(a), await lire(b)];
  return cadres.map(([x0, y0, w, hh]) => {
    let n = 0, d = 0, unie = true;
    for (let y = Math.max(0, y0); y < Math.min(h, y0 + hh); y++) for (let x = Math.max(0, x0); x < Math.min(l, x0 + w); x++) {
      const k = (y * l + x) * 4, o = (Math.max(0, y0) * l + Math.max(0, x0)) * 4; n++;
      if (Math.abs(p[k] - q[k]) > teinte || Math.abs(p[k + 1] - q[k + 1]) > teinte || Math.abs(p[k + 2] - q[k + 2]) > teinte) d++;
      if (p[k] !== p[o] || p[k + 1] !== p[o + 1] || p[k + 2] !== p[o + 2]) unie = false;
    }
    // A page of a single colour on the photo wasn't drawn: its render difference would say nothing.
    return [n ? d / n : 0, unie];
  });
}"""

STYLE = """:root { color-scheme: light dark; } body { margin: 24px; font: 15px system-ui, sans-serif; background: light-dark(#d9dce1, #26282c); color: light-dark(#1f2328, #e8eaed); }
h1 { font-size: 24px; margin: 0 0 16px; } section { margin: 0 0 28px; } .deux { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; align-items: start; }
img { display: block; max-width: 100%; border-radius: 6px; } h2 { font-size: 17px; margin: 0 0 8px; } p { margin: 6px 0 0; } .faux { color: #c62828; font-weight: 600; }"""


def nom_de_photo(p):
    return f"{p['scene']}-{p['size'][0]}x{p['size'][1]}{'-plein' if p['fullScreen'] else ''}.png".replace(" ", "-")


def cle(p):
    return p["page"] + (f"|{p['sujet']}" if p.get("sujet") is not None else "")


def ecarts(voulues, posees):
    """The placement differences, page by page: [(key, text, wrong)]."""
    v, d = {cle(p): p for p in voulues}, {p["cle"]: p for p in posees}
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


def une(fiche, nav, adresse, p, photos, ecrans):
    f = interface.Fenetre(nav, fiche, adresse, p["scene"], {"size": p["size"], "fullScreen": p["fullScreen"]}, None)
    try:
        posees, sure = f.page.evaluate(LIRE), f.page.evaluate("window.PLACES?.verifiees")
        refaite = matieres.photo(f.page, macos=(sans := []), animations="disabled", caret="hide")
    finally:
        f.page.close()
    nom = nom_de_photo(p)
    with open(os.path.join(ecrans, "refaite-" + nom), "wb") as d:
        d.write(refaite)
    shutil.copyfile(os.path.join(photos, nom), os.path.join(ecrans, "photo-" + nom))
    vues = [x for x in p["pages"] if x["visible"]]
    url = lambda b: "data:image/png;base64," + base64.b64encode(b).decode()
    with open(os.path.join(photos, nom), "rb") as d:
        photo = d.read()
    t = nav.new_page()
    try:
        rendu = t.evaluate(RENDU, [url(photo), url(refaite), *p["size"], [x["cadre"] for x in vues], TEINTE])
    finally:
        t.close()
    return {"nom": nom, "sure": sure, "sans": sans, "place": list(ecarts(p["pages"], posees)), "rendu": [(cle(x), r) for x, (r, _) in zip(vues, rendu)],
            "vides": [cle(x) for x, (_, unie) in zip(vues, rendu) if unie]}


def titre(p):
    return f"{p['scene']}, {p['size'][0]}×{p['size'][1]}" + (" full screen" if p["fullScreen"] else "")


def lignes(r):
    yield ("places: " + ", ".join(f"{k} {t}" for k, t, _ in r["place"]), any(x[2] for x in r["place"]))
    yield ("render: " + ", ".join(f"{k} {v:.1%}" for k, v in r["rendu"]), False)
    yield from ((x, False) for x in r["sans"])
    if not r["sure"]:
        yield ("the rebuilt window says its placements aren't checked", True)
    if r["vides"]:
        yield ("blank on the photo, a single colour: " + ", ".join(r["vides"]), True)


def page(titre_page, paires, vers, prefixe=""):
    with open(vers, "w", encoding="utf-8") as d:
        d.write(f"<!doctype html><meta charset=utf-8><title>{html.escape(titre_page)}</title><style>{STYLE}</style><h1>{html.escape(titre_page)}</h1>"
                + "".join(f"<section><h2>{html.escape(titre(p))}</h2><div class=deux><img src='{prefixe}ecrans/photo-{r['nom']}' alt='real window'>"
                          f"<img src='{prefixe}ecrans/refaite-{r['nom']}' alt='rebuilt window'></div>"
                          + "".join(f"<p{' class=faux' if faux else ''}>{html.escape(t)}</p>" for t, faux in lignes(r)) + "</section>" for p, r in paires))


def planche(nav, titre_page, paires, dossier, vers):
    la = os.path.join(dossier, f".{os.path.basename(vers)}.html")
    page(titre_page, paires, la)
    p = nav.new_page(viewport={"width": 1800, "height": 600})
    try:
        p.goto("file://" + interface.quote(la))
        p.wait_for_function("[...document.images].every((i) => i.complete && i.naturalWidth)")
        p.screenshot(path=vers, full_page=True)
    finally:
        p.close()
        os.remove(la)


def main():
    f, mots, opt = options(__doc__)
    vers = next((o.split("=", 1)[1] for o in opt if o.startswith("--out=")), None)
    if x := [o for o in opt if not o.startswith("--out=")]:
        sys.exit(f"✗ unknown option: {', '.join(x)}")
    if not f.assemblee:
        sys.exit("✗ the manifest has no fenetreFaite: its window is a single page, there is nothing to rebuild")
    if not mots or not os.path.isdir(mots[0]):
        sys.exit("✗ the photos folder is needed: python3 methode/mac_side.py <app.json> --photos=<folder>, on the Mac")
    photos, lieux = os.path.abspath(mots[0]), mots[1:]
    toutes = [p for p in f.releve_lu().get("placements", []) if not lieux or p["scene"] in lieux]
    places = [p for p in toutes if os.path.exists(os.path.join(photos, nom_de_photo(p)))]
    if not places:
        sys.exit(f"✗ no photo of {photos} matches a placement of the recording ({len(toutes)} placements)")

    dossier = os.path.abspath(vers or os.path.join(tempfile.gettempdir(), "duppel-confronter-" + interface.hashlib.sha256(f.chemin.encode()).hexdigest()[:12]))
    marque = os.path.join(dossier, ".confronter")
    if os.path.isdir(dossier) and os.listdir(dossier) and not os.path.exists(marque):
        sys.exit(f"✗ {dossier} isn't empty, and isn't a comparison already made: nothing was written")
    shutil.rmtree(dossier, ignore_errors=True)
    os.makedirs(os.path.join(dossier, "ecrans"), mode=0o700)
    open(marque, "w").close()

    navigateur.assurer()
    debut, s = time.monotonic(), interface.serveur(f)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    nav = interface.navigateur_du_processus()
    paires = [(p, une(f, nav, f"http://127.0.0.1:{s.server_address[1]}", p, photos, os.path.join(dossier, "ecrans"))) for p in places]
    nom = f.assemblee["title"] or os.path.basename(f.chemin)
    planches = []
    for i in range(0, len(paires), PAR_PLANCHE):
        la = os.path.join(dossier, f"planche-{i // PAR_PLANCHE + 1:02}.png")
        planche(nav, f"{nom}: real window, rebuilt window ({i // PAR_PLANCHE + 1} of {-(-len(paires) // PAR_PLANCHE)})", paires[i:i + PAR_PLANCHE], dossier, la)
        planches.append(la)
    page(f"{nom}: real window, rebuilt window", paires, os.path.join(dossier, "index.html"))

    fausses = [(p, r) for p, r in paires if any(x[2] for x in r["place"])]
    for p, r in fausses:
        print(f"✗ {titre(p)}: " + ", ".join(f"{k} {t}" for k, t, faux in r["place"] if faux))
    pire = {}
    for _, r in paires:
        for k, v in r["rendu"]:
            pire[k] = max(pire.get(k, 0), v)
    print(f"{len(paires)} placements compared out of {len(toutes)} recorded, {len(fausses)} with a placement that differs, {time.monotonic() - debut:.0f} s")
    print("  render, the largest share of points that differ: " + ", ".join(f"{k} {v:.1%}" for k, v in sorted(pire.items())))
    if n := sum(not r["sure"] for _, r in paires):
        print(f"  {n} placement(s) the rebuilt window says aren't checked")
    for p, r in paires:
        if r["vides"]:
            print(f"✗ {titre(p)}: blank photo for {', '.join(r['vides'])}, the real page wasn't drawn there")
    for la in planches:
        print(f"     image {la}")
    print(f"For a person: {os.path.join(dossier, 'index.html')}")
    sys.exit(1 if fausses or any(r["vides"] for _, r in paires) else 0)


if __name__ == "__main__":
    main()
