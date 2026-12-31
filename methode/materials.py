"""An interface's translucent materials (frosted glass, Liquid Glass), shown as macOS's WebKit shows them in the app: the
measured recipe when the app asks macOS for the material, its own CSS when it writes it itself (materials.js).

The manifest says whether the app turned on Apple's private setting: "matieres": "macos". Without it, macOS ignores
`-apple-visual-effect`, and so does the test page.

`traduire` runs over every file served. `photo` replaces the browser's screenshot: hidden, WebKit draws no `backdrop-filter`. So
it photographs what is behind each material, filters it, and gives it back as its background. With `macos`, on a Mac, macOS
draws the material on that background (materials-mac.m); elsewhere, or if it can't, the recipe does."""
import atexit, base64, json, math, re, selectors, subprocess, sys

import browser as navigateur

TRADUITS = (".css", ".js", ".mjs", ".html", ".htm")
MAX_FLOU = 3    # beyond three times the radius, a blur takes nothing more

# At the edge of a material, WebKit mirrors the image: measured against a real WKWebView.
# Several materials are filtered in the same page, each at its place (X, Y), then a single photo: a photo costs, however small
# (0.14 s of computing for 48 pixels square, measured on a cloud machine).
FILTRER = """async ([lot, code]) => {
  document.body.style.cssText = 'margin:0;overflow:hidden';
  // Each in its own window, of its own size: WebKit's blur depends on what can be seen around it. The windows are kept from one batch to the next.
  const fenetres = [...document.body.querySelectorAll('iframe')];
  while (fenetres.length < lot.length) {
    const f = document.createElement('iframe');
    await new Promise((r) => { f.onload = r; f.srcdoc = '<!doctype html><body style="margin:0;overflow:hidden">'; document.body.append(f); });
    fenetres.push(f);
  }
  fenetres.slice(lot.length).forEach((f) => { f.style.display = 'none'; f.contentDocument.body.replaceChildren(); });
  const un = async ([u, filtre, echelle, verre, dx, dy, mele, X, Y, q], f) => {
  const [deplace, melange] = code, im = new Image(); im.src = u; await im.decode();
  const W = im.naturalWidth, H = im.naturalHeight;
  f.style.cssText = `position:absolute;left:${X}px;top:${Y}px;width:${W}px;height:${H}px;border:0`;
  const document_ = f.contentDocument, nu = document_.createElement('canvas'); nu.width = W; nu.height = H;
  const c = nu.getContext('2d', { willReadFrequently: true }); c.drawImage(im, 0, 0);
  if (verre) {
    const deplacement = eval(deplace), s = c.getImageData(0, 0, W, H), o = c.createImageData(W, H), k = echelle * verre.k;
    const S = s.data, O = o.data, cx = (x) => Math.min(Math.max(x, 0), W - 1) * 4, cy = (y) => Math.min(Math.max(y, 0), H - 1) * W * 4;
    // The same glass, at the same place in its image, moves the same points: computed once per shape.
    const cle = JSON.stringify([W, H, k, dx, dy, verre]);
    let carte = window.essaiCartes?.get(cle);
    if (!carte) {
      if (!window.essaiCartes || essaiCartes.size > 64) window.essaiCartes = new Map();
      carte = new Float64Array(2 * W * H);
      for (let y = 0, j = 0; y < H; y++) for (let x = 0; x < W; x++, j += 2) [carte[j], carte[j + 1]] = deplacement((x + .5 + dx) / k, (y + .5 + dy) / k, verre.w, verre.h, verre.r, verre.devie);
      essaiCartes.set(cle, carte);
    }
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const i = (y * W + x) * 4, mx = carte[i / 2], my = carte[i / 2 + 1];
      // Not moved, the mix below gives back the point itself, to the bit: copied.
      if (!mx && !my) { O[i] = S[i]; O[i + 1] = S[i + 1]; O[i + 2] = S[i + 2]; O[i + 3] = S[i + 3]; continue; }
      const X = x + mx * k, Y = y + my * k, x0 = Math.floor(X), y0 = Math.floor(Y), fx = X - x0, fy = Y - y0;
      const a = cy(y0) + cx(x0), b = cy(y0) + cx(x0 + 1), c_ = cy(y0 + 1) + cx(x0), d = cy(y0 + 1) + cx(x0 + 1);
      for (let n = 0; n < 4; n++) O[i + n] = (S[a + n] * (1 - fx) + S[b + n] * fx) * (1 - fy) + (S[c_ + n] * (1 - fx) + S[d + n] * fx) * fy;
    }
    c.putImageData(o, 0, 0);
  }
  // Reduced q times, a large blur costs q² times less; its image is enlarged back when the photo is cut (DECOUPER).
  const M = q * Math.ceil(Math.max(0, ...(mele ? mele.slice(0, 2) : []), ...[...filtre.matchAll(/([\\d.]+)px/g)].map((m) => +m[1])) * %d / q), t = document_.createElement('canvas'), g = t.getContext('2d');
  if (q > 1) f.style.width = `${Math.ceil(W / q)}px`, f.style.height = `${Math.ceil(H / q)}px`;
  t.width = Math.ceil((W + 2 * M) / q); t.height = Math.ceil((H + 2 * M) / q); g.imageSmoothingQuality = 'high';
  for (let i = -Math.ceil(M / W); i <= Math.ceil(M / W); i++) for (let j = -Math.ceil(M / H); j <= Math.ceil(M / H); j++) {
    g.setTransform((i %% 2 ? -1 : 1) / q, 0, 0, (j %% 2 ? -1 : 1) / q, (M + (i + (i %% 2 ? 1 : 0)) * W) / q, (M + (j + (j %% 2 ? 1 : 0)) * H) / q);
    g.drawImage(nu, 0, 0);
  }
  t.style.cssText = `position:absolute;left:${-M / q}px;top:${-M / q}px;filter:${mele ? 'url(#mele)' : filtre.replace(/blur\\(([\\d.]+)px\\)/g, (_, b) => `blur(${b / q}px)`)}`;
  document_.body.replaceChildren(t);
  if (mele) document_.body.insertAdjacentHTML('beforeend', `<svg width="0" height="0" style="position:absolute"><filter id="mele" color-interpolation-filters="sRGB" x="0" y="0" width="1" height="1"><feOffset in="SourceGraphic" result="d"/>${eval(melange)(q > 1 ? [mele[0] / q, mele[1] / q, ...mele.slice(2)] : mele)}</filter></svg>`);
  };
  for (const [n, x] of lot.entries()) await un(x, fenetres[n]);
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
}""" % MAX_FLOU

# The photo of them all, cut into one image per material.
DECOUPER = """async ([u, places]) => {
  const im = new Image(); im.src = u; await im.decode();
  return places.map(([x, y, w, h, q]) => { const t = document.createElement('canvas'), g = t.getContext('2d'); t.width = w; t.height = h;
    if (q > 1) { g.imageSmoothingQuality = 'high'; g.drawImage(im, x, y, w / q, h / q, 0, 0, w, h); } else g.drawImage(im, -x, -y);
    return t.toDataURL('image/png'); });
}"""

# The views placed above a frame are not behind its materials.
AU_DESSUS = """(c, cacher) => { for (const x of c.ownerDocument.querySelectorAll('iframe')) if (c.compareDocumentPosition(x) & 4) {
  if (cacher) { x.dataset.essaiVu = x.style.visibility; x.style.visibility = 'hidden'; } else { x.style.visibility = x.dataset.essaiVu; delete x.dataset.essaiVu; } } }"""

_FILTRES = {}
ATTENTE = 30    # the longest a material drawn by macOS is waited for, in seconds; beyond that, the recipe
ALENTOUR = 120  # what Liquid Glass sees around itself, in points: beyond that, nothing changes any more
_MAC = {}


class SansMac(Exception):
    """macOS couldn't draw a material, and why."""


def _au_mac(page, r, X, Y, x, y, w, h, ecran, echelle):
    """The material drawn by macOS, at this place of the page, on what is behind it and, for a glass, around it."""
    m = ALENTOUR if (r["nom"] or "").startswith("glass") else 0
    a, b = max(x - m, 0), max(y - m, 0)
    l, t = min(x + w + m, ecran["width"]) - a, min(y + h + m, ecran["height"]) - b
    fond = _derriere(page, a, b, l, t)
    try:
        if "p" not in _MAC:
            _MAC["p"] = p = subprocess.Popen([navigateur.compile_ici("materials-mac.m", "", "-framework", "WebKit")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            atexit.register(p.kill)
        p, k = _MAC["p"], r["k"]
        effet = ["-apple-visual-effect", "-apple-system-" + r["nom"]] if r["nom"] else ["-webkit-backdrop-filter", _agrandi(r["css"], k)]
        p.stdin.write(json.dumps({"fond": base64.b64encode(fond).decode(), "w": l, "h": t, "x": X - a, "y": Y - b, "garde": [x - a, y - b, w, h], "W": r["w"], "H": r["h"], "rayon": _agrandi(r["rayon"], k),
                                  "effet": [effet], "sombre": r["sombre"], "echelle": echelle}).encode() + b"\n")
        p.stdin.flush()
        with selectors.DefaultSelector() as s:
            s.register(p.stdout, selectors.EVENT_READ)
            dit = json.loads(p.stdout.readline() or '{"rate": "the program stopped"}') if s.select(ATTENTE) else {"rate": f"no answer in {ATTENTE} s"}
    except (OSError, subprocess.SubprocessError) as x:
        dit = {"rate": f"{type(x).__name__}: {x}"}
    if "image" not in dit:
        # The next one starts from a new program: the screen may have woken up in the meantime.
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
    return [] if m in (None, "macos") else ["manifest, materials: \"macos\", if the app turned on Apple's private setting (_setUseSystemAppearance); otherwise, leave it out"]


def traduire(corps, nom, macos):
    """A file of the interface, with the two spellings an ordinary browser doesn't know, put in its own."""
    if not nom.endswith(TRADUITS):
        return corps
    if macos:
        corps = re.sub(rb"(?<![\w-])-apple-visual-effect", b"--apple-visual-effect", corps)
    # One and the same setting for WebKit; Chrome ignores the old spelling.
    return re.sub(rb"(?<![\w-])-webkit-backdrop-filter", b"backdrop-filter", corps)


def _derriere(page, x, y, w, h):
    return page.screenshot(clip={"x": x, "y": y, "width": w, "height": h}, animations="disabled", caret="hide")


REDUIT = 11   # a material filters a copy reduced as much as it can while its largest blur keeps at least this radius, in pixels


def _reduit(r, echelle):
    """How many times smaller the copy of this material is filtered. A glass moves its points before, at full size."""
    if r["mele"]:
        flous = [x * echelle for x in r["mele"][:2]]
    else:
        flous = [float(b) * echelle for b in re.findall(r"blur\(([\d.]+)px\)", r["filtre"])]
    return max(1, int(max(flous) // REDUIT)) if flous else 1


LARGEUR = 2048  # the page where materials are filtered lays their images out in rows of this width, in pixels


def _filtrees(page, lot, echelle, code):
    """The filtered images of a batch of materials [(what is behind, r, dx, dy)], as data URLs: all in one page, one photo."""
    nav = page.context.browser
    if nav not in _FILTRES or _FILTRES[nav].is_closed():
        _FILTRES[nav] = nav.new_page()
    p = _FILTRES[nav]
    x = y = haut = large = 0
    places, faire = [], []
    for image, r, dx, dy in lot:
        w, h = (int.from_bytes(image[i:i + 4], "big") for i in (16, 20))
        q = _reduit(r, echelle)
        l, t = -(-w // q), -(-h // q)
        if x and x + l > LARGEUR:
            x, y, haut = 0, y + haut, 0
        places.append([x, y, w, h, q])
        v = r["verre"] and {**r["verre"], "k": r["w"] / r["verre"]["w"]}
        faire.append(["data:image/png;base64," + base64.b64encode(image).decode(), _agrandi(r["filtre"], echelle), echelle, v, dx * echelle, dy * echelle,
                      r["mele"] and [r["mele"][0] * echelle, r["mele"][1] * echelle, *r["mele"][2:]], x, y, q])
        x, haut, large = x + l, max(haut, t), max(large, x + l)
    p.set_viewport_size({"width": large, "height": y + haut})
    p.evaluate(FILTRER, [faire, code])
    tout = p.screenshot(clip={"x": 0, "y": 0, "width": large, "height": y + haut})
    return p.evaluate(DECOUPER, ["data:image/png;base64," + base64.b64encode(tout).decode(), places])


# What MATIERES.poser does first: hide nothing any more. GARDER sets aside what is hidden, then hides it again.
LIBERER = "document.querySelectorAll('[data-essai-cache]').forEach((x) => x.removeAttribute('data-essai-cache'))"
GARDER = """(garder) => { if (garder) document.querySelectorAll('[data-essai-cache]').forEach((x) => x.setAttribute('data-essai-garde', ''));
  else document.querySelectorAll('[data-essai-garde]').forEach((x) => { x.removeAttribute('data-essai-garde'); x.setAttribute('data-essai-cache', ''); }); }"""


def _touche(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def _finir_lot(c, page, lot, echelle, code):
    """Filters the batch's materials, all together, and gives each its image, in order."""
    if not lot:
        return
    faites = _filtrees(page, [(vu, r, x - X, y - Y) for _, vu, r, X, Y, x, y, *_ in lot], echelle, code)
    # All placed at once, in order: each waits for its image, as one by one.
    c.evaluate("async (l) => { for (const [i, ...a] of l) await MATIERES.poser(i, ...a); }",
               [[i, faite, x - X, y - Y, w, h, False] for (i, _, _, X, Y, x, y, w, h, _), faite in zip(lot, faites)])
    lot.clear()


def photo(page, macos=None, **k):
    """page.screenshot, materials included. `macos`: a list; macOS draws them if it is there, and if it can't, the whole image
    follows the recipes, and the list receives why. An image to compare with another does without: the recipe depends neither on
    the machine nor on its screen."""
    if macos is not None and sys.platform == "darwin":
        try:
            return _photo(page, True, **k)
        except SansMac as x:
            macos.append(f"materials from the recipes, macOS couldn't draw them: {x}")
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
            lot = []    # materials photographed, not yet filtered: none is under another
            for i in range(n):
                r = c.evaluate("(i) => MATIERES.isoler(i)", i)
                X, Y = r["x"] + ox, r["y"] + oy
                x, y = max(math.floor(X), 0), max(math.floor(Y), 0)
                w, h = min(math.ceil(X + r["w"]), ecran["width"]) - x, min(math.ceil(Y + r["h"]), ecran["height"]) - y
                if w <= 0 or h <= 0:
                    continue
                if macos:
                    faite = "data:image/png;base64," + base64.b64encode(_au_mac(page, r, X, Y, x, y, w, h, ecran, echelle)).decode()
                    c.evaluate("([i, ...l]) => MATIERES.poser(i, ...l)", [i, faite, x - X, y - Y, w, h, macos])
                    continue
                # What is behind this one must show, already filtered, the earlier ones it touches: the batch is finished first.
                if any(_touche((x, y, w, h), z) for *_, z in lot):
                    c.evaluate(GARDER, True)
                    _finir_lot(c, page, lot, echelle, code)
                    c.evaluate(GARDER, False)
                vu = _derriere(page, x, y, w, h)
                c.evaluate(LIBERER)
                # A pseudo-element's place can't be read: it may touch all the following ones.
                lot.append((i, vu, r, X, Y, x, y, w, h, (0, 0, math.inf, math.inf) if r.get("pseudo", True) else (x, y, w, h)))
            _finir_lot(c, page, lot, echelle, code)
            if cadre:
                caches.pop().evaluate(AU_DESSUS, False)
        return page.screenshot(**k)
    finally:
        for c in caches:
            c.evaluate(AU_DESSUS, False)
        for c, *_ in cadres:
            c.evaluate("MATIERES.finir()")


# --- The check: `python3 methode/materials.py`, without an app. Run again, the analysis no longer changes the page, before as after
# a photo, the images are the same, and a glass only has a host if it spills over its element. `--js <file>` tries another
# version of materials.js.
FOND = "position:absolute;width:300px;height:200px;background:repeating-linear-gradient(45deg,#e33 0 12px,#fff 12px 24px,#36c 24px 40px)"
CAS = {    # [the element placed on stripes, the number of hosts wanted]
    "glass without shadow": ['<div style="position:absolute;inset:40px;border-radius:20px;-apple-visual-effect:-apple-system-glass-material">glass</div>', 0],
    "glass with shadow": ['<div style="position:absolute;inset:40px;border-radius:20px;box-shadow:0 10px 30px #0006;-apple-visual-effect:-apple-system-glass-material">shadow</div>', 1],
    "clear glass": ['<div style="position:absolute;inset:40px;border-radius:14px;-apple-visual-effect:-apple-system-glass-material-clear">clear</div>', 0],
    "frosted glass": ['<div style="position:absolute;inset:40px;-apple-visual-effect:-apple-system-blur-material">frosted</div>', 0],
    "the app's own blur": ['<div style="position:absolute;inset:40px;backdrop-filter:blur(10px)">blur</div>', 0],
}
PRISES = 4


def essai(js):
    import sys
    from playwright.sync_api import sync_playwright
    import browser as navigateur
    navigateur.assurer()
    fautes = []
    with sync_playwright() as p:
        b = navigateur.ouvrir(p)
        for nom, (corps, hotes) in CAS.items():
            g = b.new_page(viewport={"width": 300, "height": 200})
            g.on("pageerror", lambda x, nom=nom: fautes.append(f"{nom}: error in the page, {x}"))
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
            print(f"{'✓' if tenu and pareilles and n == hotes else '✗'} {nom}: page {'stable' if tenu else 'changing'}, images {'identical' if pareilles else 'differing'} over {PRISES} photos, {n} host(s), {hotes} wanted")
            if not tenu:
                fautes.append(f"{nom}: the page changes from one photo to the next")
            if not pareilles:
                fautes.append(f"{nom}: the images differ from one photo to the next")
            if n != hotes:
                fautes.append(f"{nom}: {n} host(s) instead of {hotes}")
            g.close()
        b.close()
    for f in fautes:
        print("✗", f, file=sys.stderr)
    return not fautes


if __name__ == "__main__":
    import os, sys
    ici = os.path.dirname(os.path.abspath(__file__))
    l = sys.argv[1:]
    chemin = l[l.index("--js") + 1] if "--js" in l else os.path.join(ici, "materials.js")
    sys.exit(0 if essai(open(chemin, encoding="utf-8").read()) else 1)
