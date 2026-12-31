"""Les matières translucides d'une interface (verre dépoli, Liquid Glass), montrées comme le WebKit de macOS les montre dans l'app :
la recette mesurée quand l'app demande la matière à macOS, son propre CSS quand elle l'écrit elle-même (matieres.js).

La fiche dit si l'app a activé le réglage privé d'Apple : "matieres": "macos". Sans lui, macOS ignore `-apple-visual-effect`, et la
page d'essai aussi.

`traduire` passe sur chaque fichier servi. `photo` remplace la capture du navigateur : caché, WebKit ne dessine aucun
`backdrop-filter`. Elle photographie donc ce qui est derrière chaque matière, le filtre, et le lui rend comme fond. Avec `macos`, sur un
Mac, c'est macOS qui dessine la matière sur ce fond (matieres-mac.m) ; ailleurs, ou s'il ne le peut pas, la recette."""
import atexit, base64, json, math, re, selectors, subprocess, sys

import navigateur

TRADUITS = (".css", ".js", ".mjs", ".html", ".htm")
MAX_FLOU = 3    # au-delà de trois fois le rayon, un flou ne prend plus rien

# Au bord d'une matière, WebKit renvoie l'image en miroir : mesuré contre une vraie WKWebView.
FILTRER = """async ([u, filtre, echelle, verre, dx, dy, code, mele]) => {
  const [deplace, melange] = code, im = new Image(); im.src = u; await im.decode();
  const W = im.naturalWidth, H = im.naturalHeight, nu = document.createElement('canvas'); nu.width = W; nu.height = H;
  const c = nu.getContext('2d', { willReadFrequently: true }); c.drawImage(im, 0, 0);
  if (verre) {
    const deplacement = eval(deplace), s = c.getImageData(0, 0, W, H), o = c.createImageData(W, H), k = echelle * verre.k;
    const a = (x, y, n) => s.data[(Math.min(Math.max(y, 0), H - 1) * W + Math.min(Math.max(x, 0), W - 1)) * 4 + n];
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const [mx, my] = deplacement((x + .5 + dx) / k, (y + .5 + dy) / k, verre.w, verre.h, verre.r, verre.devie);
      const X = x + mx * k, Y = y + my * k, x0 = Math.floor(X), y0 = Math.floor(Y), fx = X - x0, fy = Y - y0;
      for (let n = 0; n < 4; n++) o.data[(y * W + x) * 4 + n] = (a(x0, y0, n) * (1 - fx) + a(x0 + 1, y0, n) * fx) * (1 - fy) + (a(x0, y0 + 1, n) * (1 - fx) + a(x0 + 1, y0 + 1, n) * fx) * fy;
    }
    c.putImageData(o, 0, 0);
  }
  const M = Math.ceil(Math.max(0, ...(mele ? mele.slice(0, 2) : []), ...[...filtre.matchAll(/([\\d.]+)px/g)].map((m) => +m[1])) * %d), t = document.createElement('canvas'), g = t.getContext('2d');
  t.width = W + 2 * M; t.height = H + 2 * M;
  for (let i = -Math.ceil(M / W); i <= Math.ceil(M / W); i++) for (let j = -Math.ceil(M / H); j <= Math.ceil(M / H); j++) {
    g.setTransform(i %% 2 ? -1 : 1, 0, 0, j %% 2 ? -1 : 1, M + (i + (i %% 2 ? 1 : 0)) * W, M + (j + (j %% 2 ? 1 : 0)) * H);
    g.drawImage(nu, 0, 0);
  }
  t.style.cssText = `position:absolute;left:${-M}px;top:${-M}px;filter:${mele ? 'url(#mele)' : filtre}`;
  document.body.style.cssText = 'margin:0;overflow:hidden';
  document.body.replaceChildren(t);
  if (mele) document.body.insertAdjacentHTML('beforeend', `<svg width="0" height="0" style="position:absolute"><filter id="mele" color-interpolation-filters="sRGB" x="0" y="0" width="1" height="1"><feOffset in="SourceGraphic" result="d"/>${eval(melange)(mele)}</filter></svg>`);
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
}""" % MAX_FLOU

# Les vues posées au-dessus d'un cadre ne sont pas derrière ses matières.
AU_DESSUS = """(c, cacher) => { for (const x of c.ownerDocument.querySelectorAll('iframe')) if (c.compareDocumentPosition(x) & 4) {
  if (cacher) { x.dataset.essaiVu = x.style.visibility; x.style.visibility = 'hidden'; } else { x.style.visibility = x.dataset.essaiVu; delete x.dataset.essaiVu; } } }"""

_FILTRES = {}
ATTENTE = 30    # le plus long qu'une matière dessinée par macOS se fait attendre, en secondes ; au-delà, la recette
ALENTOUR = 120  # ce que Liquid Glass voit autour de lui, en points : au-delà, plus rien ne change
_MAC = {}


class SansMac(Exception):
    """macOS n'a pas pu dessiner une matière, et pourquoi."""


def _au_mac(page, r, X, Y, x, y, w, h, ecran, echelle):
    """La matière dessinée par macOS, à cette place de la page, sur ce qu'il y a derrière elle et, pour un verre, autour d'elle."""
    m = ALENTOUR if (r["nom"] or "").startswith("glass") else 0
    a, b = max(x - m, 0), max(y - m, 0)
    l, t = min(x + w + m, ecran["width"]) - a, min(y + h + m, ecran["height"]) - b
    fond = _derriere(page, a, b, l, t)
    try:
        if "p" not in _MAC:
            _MAC["p"] = p = subprocess.Popen([navigateur.compile_ici("matieres-mac.m", "", "-framework", "WebKit")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            atexit.register(p.kill)
        p, k = _MAC["p"], r["k"]
        effet = ["-apple-visual-effect", "-apple-system-" + r["nom"]] if r["nom"] else ["-webkit-backdrop-filter", _agrandi(r["css"], k)]
        p.stdin.write(json.dumps({"fond": base64.b64encode(fond).decode(), "w": l, "h": t, "x": X - a, "y": Y - b, "garde": [x - a, y - b, w, h], "W": r["w"], "H": r["h"], "rayon": _agrandi(r["rayon"], k),
                                  "effet": [effet], "sombre": r["sombre"], "echelle": echelle}).encode() + b"\n")
        p.stdin.flush()
        with selectors.DefaultSelector() as s:
            s.register(p.stdout, selectors.EVENT_READ)
            dit = json.loads(p.stdout.readline() or '{"rate": "le programme s\'est arrêté"}') if s.select(ATTENTE) else {"rate": f"pas de réponse en {ATTENTE} s"}
    except (OSError, subprocess.SubprocessError) as x:
        dit = {"rate": f"{type(x).__name__} : {x}"}
    if "image" not in dit:
        # Le suivant repart d'un programme neuf : l'écran a pu se rallumer entre-temps.
        if p := _MAC.pop("p", None):
            p.kill()
            p.wait()
            try:
                p.stdin.close()
            except OSError:
                pass
        raise SansMac(dit["rate"])
    return base64.b64decode(dit["image"])


def _agrandi(css, k):
    return re.sub(r"([\d.]+)px", lambda m: f"{float(m[1]) * k:g}px", css)


def fautes(m):
    return [] if m in (None, "macos") else ["fiche, matieres : « macos », si l'app a activé le réglage privé d'Apple (_setUseSystemAppearance) ; sinon, ne rien dire"]


def traduire(corps, nom, macos):
    """Un fichier de l'interface, avec les deux écritures qu'un navigateur ordinaire ne connaît pas, dites dans les siennes."""
    if not nom.endswith(TRADUITS):
        return corps
    if macos:
        corps = re.sub(rb"(?<![\w-])-apple-visual-effect", b"--apple-visual-effect", corps)
    # Un seul et même réglage pour WebKit ; Chrome ignore l'ancienne écriture.
    return re.sub(rb"(?<![\w-])-webkit-backdrop-filter", b"backdrop-filter", corps)


def _derriere(page, x, y, w, h):
    return page.screenshot(clip={"x": x, "y": y, "width": w, "height": h}, animations="disabled", caret="hide")


def _filtree(page, image, r, dx, dy, echelle, code):
    nav = page.context.browser
    if nav not in _FILTRES or _FILTRES[nav].is_closed():
        _FILTRES[nav] = nav.new_page()
    p = _FILTRES[nav]
    w, h = (int.from_bytes(image[i:i + 4], "big") for i in (16, 20))
    p.set_viewport_size({"width": w, "height": h})
    f = _agrandi(r["filtre"], echelle)
    v = r["verre"] and {**r["verre"], "k": r["w"] / r["verre"]["w"]}
    p.evaluate(FILTRER, ["data:image/png;base64," + base64.b64encode(image).decode(), f, echelle, v, dx * echelle, dy * echelle, code, r["mele"] and [r["mele"][0] * echelle, r["mele"][1] * echelle, *r["mele"][2:]]])
    return p.screenshot(clip={"x": 0, "y": 0, "width": w, "height": h})


def photo(page, macos=None, **k):
    """page.screenshot, matières comprises. `macos` : une liste ; macOS les dessine s'il est là, et s'il ne le peut pas l'image entière suit
    les recettes, et la liste reçoit pourquoi. Une image à comparer à une autre s'en passe : la recette ne dépend ni du poste, ni de
    son écran."""
    if macos is not None and sys.platform == "darwin":
        try:
            return _photo(page, True, **k)
        except SansMac as x:
            macos.append(f"matières d'après les recettes, macOS n'a pas pu les dessiner : {x}")
    return _photo(page, False, **k)


def _photo(page, macos, **k):
    cadres = []
    for c in page.frames:
        ox = oy = 0
        if c.parent_frame:
            b = c.frame_element().bounding_box()
            if not b:
                continue
            ox, oy = b["x"], b["y"]
        if n := c.evaluate("window.MATIERES ? MATIERES.liste() : 0"):
            cadres.append((c, n, ox, oy))
    if not cadres:
        return page.screenshot(**k)
    caches = []
    ecran, echelle = page.viewport_size, page.evaluate("devicePixelRatio")
    try:
        for c, n, ox, oy in cadres:
            code = c.evaluate("[MATIERES.deplacement, MATIERES.melange].map((f) => '(' + f + ')')")
            cadre = c.frame_element() if c.parent_frame else None
            if cadre:
                cadre.evaluate(AU_DESSUS, True)
                caches.append(cadre)
            for i in range(n):
                r = c.evaluate("(i) => MATIERES.isoler(i)", i)
                X, Y = r["x"] + ox, r["y"] + oy
                x, y = max(math.floor(X), 0), max(math.floor(Y), 0)
                w, h = min(math.ceil(X + r["w"]), ecran["width"]) - x, min(math.ceil(Y + r["h"]), ecran["height"]) - y
                if w <= 0 or h <= 0:
                    continue
                faite = _au_mac(page, r, X, Y, x, y, w, h, ecran, echelle) if macos else _filtree(page, _derriere(page, x, y, w, h), r, x - X, y - Y, echelle, code)
                c.evaluate("([i, ...l]) => MATIERES.poser(i, ...l)", [i, "data:image/png;base64," + base64.b64encode(faite).decode(), x - X, y - Y, w, h, macos])
            if cadre:
                caches.pop().evaluate(AU_DESSUS, False)
        return page.screenshot(**k)
    finally:
        for c in caches:
            c.evaluate(AU_DESSUS, False)
        for c, *_ in cadres:
            c.evaluate("MATIERES.finir()")


# --- L'essai : `python3 methode/matieres.py`, sans app. Rejouée, l'analyse ne change plus la page, avant comme après une photo, et
# les images sont les mêmes, et un verre n'a d'hôte que s'il déborde de son élément. `--js <fichier>` essaie une autre version de matieres.js.
FOND = "position:absolute;width:300px;height:200px;background:repeating-linear-gradient(45deg,#e33 0 12px,#fff 12px 24px,#36c 24px 40px)"
CAS = {    # [l'élément posé sur des bandes, le nombre d'hôtes voulu]
    "verre sans ombre": ['<div style="position:absolute;inset:40px;border-radius:20px;-apple-visual-effect:-apple-system-glass-material">verre</div>', 0],
    "verre avec ombre": ['<div style="position:absolute;inset:40px;border-radius:20px;box-shadow:0 10px 30px #0006;-apple-visual-effect:-apple-system-glass-material">ombre</div>', 1],
    "verre clair": ['<div style="position:absolute;inset:40px;border-radius:14px;-apple-visual-effect:-apple-system-glass-material-clear">clair</div>', 0],
    "verre dépoli": ['<div style="position:absolute;inset:40px;-apple-visual-effect:-apple-system-blur-material">dépoli</div>', 0],
    "flou de l'app": ['<div style="position:absolute;inset:40px;backdrop-filter:blur(10px)">flou</div>', 0],
}
PRISES = 4


def essai(js):
    import sys
    from playwright.sync_api import sync_playwright
    import navigateur
    navigateur.assurer()
    fautes = []
    with sync_playwright() as p:
        b = navigateur.ouvrir(p)
        for nom, (corps, hotes) in CAS.items():
            g = b.new_page(viewport={"width": 300, "height": 200})
            g.on("pageerror", lambda x, nom=nom: fautes.append(f"{nom} : erreur dans la page, {x}"))
            html = f'<!doctype html><meta charset=utf-8><script>{js}</script><style>*{{margin:0;font:12px sans-serif}}</style><div style="{FOND}">{corps}</div>'
            g.set_content(traduire(html.encode(), "cas.html", True).decode())
            etat = "(() => document.documentElement.outerHTML)()"
            attendre = "new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(r))))"
            g.evaluate(attendre)
            vus, images = [], []
            for _ in range(PRISES):
                images.append(photo(g))
                g.evaluate(attendre)
                vus.append(g.evaluate(etat))
            n = g.locator("[data-essai-hote]").count()
            tenu, pareilles = len(set(vus)) == 1, len(set(images)) == 1
            print(f"{'✓' if tenu and pareilles and n == hotes else '✗'} {nom} : page {'stable' if tenu else 'qui change'}, images {'pareilles' if pareilles else 'qui diffèrent'} sur {PRISES} photos, {n} hôte(s), {hotes} voulu(s)")
            if not tenu:
                fautes.append(f"{nom} : la page change d'une photo à l'autre")
            if not pareilles:
                fautes.append(f"{nom} : les images diffèrent d'une photo à l'autre")
            if n != hotes:
                fautes.append(f"{nom} : {n} hôte(s) au lieu de {hotes}")
            g.close()
        b.close()
    for f in fautes:
        print("✗", f, file=sys.stderr)
    return not fautes


if __name__ == "__main__":
    import os, sys
    ici = os.path.dirname(os.path.abspath(__file__))
    l = sys.argv[1:]
    chemin = l[l.index("--js") + 1] if "--js" in l else os.path.join(ici, "matieres.js")
    sys.exit(0 if essai(open(chemin, encoding="utf-8").read()) else 1)
