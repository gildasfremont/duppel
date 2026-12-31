#!/usr/bin/env python3
"""An app's screenshots (its website, its release notes), described once and retaken at each version. No Mac needed, without
opening the app.

    python3 methode/screenshots.py <captures.json> [names…]  every screenshot, or those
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

import compare as comparer, interface, materials as matieres, browser as navigateur, drive as piloter, font as police
from manifest import Fiche, geste_renamed, lu, screenshots_renamed

CHAMPS = {"caption", "scene", "gestures", "size", "settings", "scale", "window", "around", "margin", "served", "format"}
GESTES = ("click", "double", "right", "hover", "drag", "type", "key", "scroll", "run", "outcome", "finish")

# The inside cut at the window's corners, and the traffic lights, at the place measured on the real Mac.
HABILLER = """async ([b, e, rayon, feux]) => {
  const i = await createImageBitmap(await (await fetch('data:image/png;base64,' + b)).blob()), c = new OffscreenCanvas(i.width, i.height), d = c.getContext('2d');
  d.beginPath(); d.roundRect(0, 0, i.width, i.height, rayon * e); d.clip(); d.drawImage(i, 0, 0);
  if (feux) {
    const [x0, y0, x1, y1] = feux.map((v) => v * e), r = 7 * e;
    ['#ff5f57', '#febc2e', '#28c840'].forEach((t, k) => { d.fillStyle = t; d.beginPath(); d.arc(x0 + r + k * (x1 - x0 - 2 * r) / 2, (y0 + y1) / 2, r, 0, 7); d.fill(); });
  }
  const t = new Uint8Array(await (await c.convertToBlob()).arrayBuffer());
  let s = ''; for (let k = 0; k < t.length; k += 32768) s += String.fromCharCode(...t.subarray(k, k + 32768));
  return btoa(s);
}"""


class Mains(piloter.Main):
    """drive.py's gestures, on the interface alone."""
    def __init__(self, fenetre):
        self.page, self.fiche = fenetre.page, fenetre.f

    def jouer(self, geste):
        mot, _, reste = geste.strip().partition(" ")
        mot = geste_renamed(mot)
        if mot not in GESTES:
            raise piloter.Rate(f"unknown gesture here: {mot}. Gestures: {', '.join(GESTES)}")
        if mot == "outcome":
            a, _, i = (x.strip() for x in reste.partition(">"))
            if i not in (l := self.fiche.simulations["actions"].get(a, {}).get("issues", {})):
                raise piloter.Rate(f"\"{a}\": outcomes {', '.join(l)}" if l else f"\"{a}\" isn't a simulated action")
            self.page.evaluate("([a, i]) => { FAUX_MAC.choisir(a, i); }", [a, i])
            return "", None
        if mot == "scroll":
            v = piloter.nombres(reste, 1 if len(reste.split()) == 1 else 3)
            t = self.page.viewport_size
            x, y = v[1:] if len(v) == 3 else (t["width"] / 2, t["height"] / 2)
            return "", lambda: (self.page.mouse.move(x, y), self.page.mouse.wheel(0, v[0]))
        return super().jouer(geste)


def une(chemin, adresse, c):
    """One screenshot: (image, warnings). A description that no longer holds raises Rate, and says why."""
    fiche = Fiche(chemin)
    forme = {"size": c["size"]} if isinstance(c["size"], list) else interface.taille_dite(fiche, c["size"], c["scene"])
    e, dits = c.get("scale", 1), []
    # Each screenshot has its context: it carries the scale.
    nav = interface.navigateur_du_processus()

    class A_l_echelle:
        new_page = staticmethod(lambda **k: nav.new_page(device_scale_factor=e, **k))
    # The clock stopped at the recording's time: an image doesn't depend on how long the page took to open.
    f = interface.Fenetre(A_l_echelle, fiche, adresse, c["scene"], forme, None, js="window.HORLOGE_ARRETEE = true;", reglage=c.get("settings"))
    try:
        mains, p = Mains(f), f.page
        for g in c.get("gestures", []):
            avant = p.evaluate("[ESSAI.empreinte(), FAUX_MAC.recus.length]")
            try:
                _, faire = mains.jouer(g)
                r = faire() if faire else None
            except piloter.Rate as x:
                raise piloter.Rate(f"\"{g}\": {x}")
            if isinstance(r, str) and ": error " in r:
                raise piloter.Rate(f"\"{g}\"{r}")
            if faire:
                p.evaluate("""async ([a, n, d]) => { for (const fin = performance.now() + d; performance.now() < fin && ESSAI.empreinte() === a && FAUX_MAC.recus.length === n;)
                  await new Promise((r) => setTimeout(r, 25)); await ESSAI.calme(); }""", [*avant, piloter.PATIENCE * 1000])
                if geste_renamed(g.split()[0]) in ("click", "double", "right", "scroll") and p.evaluate("[ESSAI.empreinte(), FAUX_MAC.recus.length]") == avant \
                        and not p.evaluate("/^(INPUT|TEXTAREA)$/.test(document.activeElement?.tagName)"):
                    dits.append(f"\"{g}\" didn't change the screen")
        # The mouse only stays on the image if that was wanted.
        if c.get("gestures") and geste_renamed(c["gestures"][-1].partition(" ")[0]) != "hover":
            p.mouse.move(-1, -1)
        # An image loaded but not decoded yet would be photographed blank.
        p.evaluate("""async () => { await document.fonts.ready; await Promise.all([...document.images].map((i) => i.decode().catch(() => {}))); await ESSAI.calme(); }""")
        if x := p.evaluate("FAUX_MAC.horsReleve.map((x) => x.objet)"):
            raise piloter.Rate(f"the interface asks for {', '.join(dict.fromkeys(x))}, which the recording doesn't have: add a read to the checks")
        if f.erreurs:
            raise piloter.Rate("error in the interface: " + f.erreurs[0][:200])
        coupe = {}
        if c.get("around"):
            l = [(b, x) for x in p.locator(c["around"]).all() if x.is_visible() and (b := x.bounding_box())]
            if len(l) != 1:
                raise piloter.Rate(f"around: {len(l)} visible elements match \"{c['around']}\", one is needed")
            m, t, (b, element) = c.get("margin", 0), p.viewport_size, l[0]
            arrondi = 0 if m else element.evaluate("(e) => parseFloat(getComputedStyle(e).borderTopLeftRadius) || 0")
            x, y = max(b["x"] - m, 0), max(b["y"] - m, 0)
            coupe = {"clip": {"x": x, "y": y, "width": min(b["x"] + b["width"] + m, t["width"]) - x, "height": min(b["y"] + b["height"] + m, t["height"]) - y}}
        image = matieres.photo(p, macos=dits, animations="disabled", **coupe)
        # An element kept alone is cut at its own corners; the window, at the radius the file gives.
        rayon, feux = (arrondi, None) if coupe else ((c.get("window") or {}).get("radius"), None if forme.get("fullScreen") else fiche.fenetre_de(c["scene"])["trafficLights"])
        if rayon or not coupe and c.get("window"):
            image = base64.b64decode(comparer.atelier().evaluate(HABILLER, [base64.b64encode(image).decode(), e, rayon, feux]))
        return image, dits
    finally:
        p.close()


def essayer(*travail):
    """In a process: a Playwright exception doesn't always travel, its sentence does."""
    try:
        return (*une(*travail), None)
    except Exception as x:
        return None, [], str(x) if isinstance(x, piloter.Rate) else f"{type(x).__name__}: {str(x).splitlines()[0]}"


def en_webp(png):
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "a.png"), os.path.join(d, "b.webp")
        with open(a, "wb") as x:
            x.write(png)
        subprocess.run(["cwebp", "-quiet", "-lossless", "-exact", a, "-o", b], check=True)
        with open(b, "rb") as x:
            return x.read()


def fautes(captures, f):
    """What the file asks for and the manifest or the recording don't have. Said all at once, before opening anything."""
    lieux, P = f.releve_lu()["scenes"], f.parametres()
    for n, c in captures.items():
        if re.search(r"[^\w.\-/ ]", n) or ".." in n or n.startswith("/"):
            yield f"{n}: a file name, without extension"
        yield from (f"{n}: \"{k}\" isn't a field ({', '.join(sorted(CHAMPS))})" for k in c if k not in CHAMPS)
        if c["scene"] not in lieux:
            yield f"{n}: \"{c['scene']}\" isn't a scene of the recording ({', '.join(lieux)})"
        t = c["size"]
        if not (isinstance(t, list) and len(t) == 2 and all(isinstance(x, int) and x > 0 for x in t) or isinstance(t, str) and t in f.formes):
            yield f"{n}: size is [width, height], or {', '.join(f.formes)}"
        for p, v in c.get("settings", {}).items():
            if v not in P.get(p, {}):
                yield f"{n}: {p} \"{v}\" isn't a setting" + (f" ({', '.join(P[p])})" if p in P else f"; settings: {', '.join(P)}")
        if c.get("window") and not isinstance(c["window"], dict) or c.get("window") and "radius" not in c["window"]:
            yield f"{n}: window needs its radius, {{\"radius\": 12}}, in points"
        if c.get("format", "png") not in ("png", "webp"):
            yield f"{n}: format is png or webp"


def servis(fiche, dossiers):
    """The real images of what the app serves itself: {address: content}."""
    r = {}
    for debut, la in dossiers.items():
        for d, _, l in os.walk(la):
            for x in l:
                with open(os.path.join(d, x), "rb") as y:
                    r[interface.quote(debut.rstrip("/") + "/" + os.path.relpath(os.path.join(d, x), la))] = y.read()
    return r


def main():
    mots, opt = [a for a in sys.argv[1:] if not a.startswith("--")], [a for a in sys.argv[1:] if a.startswith("--")]
    if not mots or "--help" in opt:
        sys.exit(__doc__)
    if x := [o for o in opt if o != "--check" and not re.match(r"--(version|out|parallel)=.", o)]:
        sys.exit(f"✗ unknown option, or without a value: {', '.join(x)}")
    val = lambda nom: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{nom}=")), None)
    debut, source = time.monotonic(), os.path.abspath(mots[0])
    d, ici = screenshots_renamed(lu(source)), lambda x: os.path.normpath(os.path.join(os.path.dirname(source), x))
    if x := [k for k in ("manifest", "screenshots") if not d.get(k)]:
        sys.exit(f"✗ {mots[0]}: missing {', '.join(x)}")
    if x := [n for n in mots[1:] if n not in d["screenshots"]]:
        sys.exit(f"✗ not a screenshot: {', '.join(x)}. Screenshots: {', '.join(d['screenshots'])}")
    version = val("version")
    vers = os.path.abspath(val("out")) if val("out") else ici(d["out"]) if d.get("out") else sys.exit("✗ where to write? `out` in the file, or --out=<folder>")
    if version and not val("out"):
        vers = os.path.join(vers, version.replace("/", "-"))

    with tempfile.TemporaryDirectory(prefix="duppel-captures-") as travail:
        # The descriptions are always today's; only the interface goes back to the version asked for.
        chemin = comparer.d_avant(ici(d["manifest"]), version, travail) if version else ici(d["manifest"])
        f = Fiche(chemin)
        depart = {"scene": f.releve_lu()["start"], "size": next(iter(f.formes))}
        captures = {n: {**depart, **d.get("common", {}), **c} for n, c in d["screenshots"].items() if not mots[1:] or n in mots[1:]}
        if x := list(fautes(captures, f)):
            sys.exit("\n".join("✗ " + l for l in x))
        if any(c.get("format") == "webp" for c in captures.values()):
            navigateur.assurer_paquet("cwebp", "webp", "format webp", "brew install webp")
        navigateur.assurer()
        # One server per set of real images: the same one almost always does.
        serveurs = {}

        def adresse(c):
            cle = tuple(sorted(c.get("served", {}).items()))
            if cle not in serveurs:
                if x := [la for _, la in cle if not os.path.isdir(ici(la))]:
                    sys.exit(f"✗ served: {ici(x[0])} is missing")
                serveurs[cle] = s = interface.serveur(f, en_plus=servis(f, {k: ici(la) for k, la in cle}))
                threading.Thread(target=s.serve_forever, daemon=True).start()
            return f"http://127.0.0.1:{serveurs[cle].server_address[1]}"
        n = min(len(captures), int(val("parallel") or (2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2)))
        compte = {"new": 0, "changed": 0, "identical": 0, "failed": 0}
        with ProcessPoolExecutor(n, multiprocessing.get_context("spawn")) as fils:
            travaux = {nom: fils.submit(essayer, chemin, adresse(c), c) for nom, c in captures.items()}
            for nom, t in travaux.items():
                c, (image, dits, rate) = captures[nom], t.result()
                la = os.path.join(vers, f"{nom}.{c.get('format', 'png')}")
                if rate:
                    etat = "failed"
                else:
                    image = en_webp(image) if c.get("format") == "webp" else image
                    ancienne = open(la, "rb").read() if os.path.exists(la) else None
                    etat = "new" if ancienne is None else "identical" if ancienne == image else "changed"
                    if etat != "identical" and "--check" not in opt:
                        os.makedirs(os.path.dirname(la), exist_ok=True)
                        with open(la + ".neuf", "wb") as x:
                            x.write(image)
                        os.replace(la + ".neuf", la)
                compte[etat] += 1
                print(f"{'✗' if rate else '✓'} {nom}: {etat}" + (f", {c['caption']}" if c.get("caption") else "") + (f"\n     {rate}" + ("; the old image stays" if os.path.exists(la) else "") if rate else ""))
                for x in dits:
                    print(f"     to look at: {x}")
                if etat in ("new", "changed") and "--check" not in opt:
                    print(f"     image {la}")
        for s in serveurs.values():
            s.shutdown()
        if f.sans_symbole:
            print(f"  system symbols to draw on a Mac (symbols.py): {', '.join(sorted(f.sans_symbole))}")
        if x := [c for c in f.servis if not any(c.rstrip("/") == k.rstrip("/") for y in captures.values() for k in y.get("served", {}))]:
            print(f"  as grey squares if a screen shows them, for lack of real images (served): {', '.join(x)}")
    if sys.platform != "darwin":
        quoi = "Apple's font, with the Mac's widths, but smoothed by this machine" if os.path.exists(police.APPLE) else "the substitute, not macOS's letters"
        print(f"  taken off a Mac, with {quoi}. To publish, retake them on a Mac")
    dit = ", ".join(f"{v} {k}" for k, v in compte.items() if v)
    print(f"{dit}{f', version {version}' if version else ''}, {time.monotonic() - debut:.1f} s → {vers}" + (" (nothing was written)" if "--check" in opt else ""))
    sys.exit(1 if compte["failed"] or "--check" in opt and compte["new"] + compte["changed"] else 0)


if __name__ == "__main__":
    main()
