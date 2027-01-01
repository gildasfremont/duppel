"""An interface's translucent materials (frosted glass, Liquid Glass), shown as macOS's WebKit shows them in the app: the
measured recipe when the app asks macOS for the material, its own CSS when it writes it itself (materials.js).

The manifest says whether the app turned on Apple's private setting: "matieres": "macos". Without it, macOS ignores
`-apple-visual-effect`, and so does the test page.

`translate` runs over every file served. `photo` replaces the browser's screenshot: hidden, WebKit draws no `backdrop-filter`. So
it photographs what is behind each material, filters it, and gives it back as its background. With `macos`, on a Mac, macOS
draws the material on that background (materials-mac.m); elsewhere, or if it can't, the recipe does."""
import atexit, base64, json, math, re, selectors, subprocess, sys

import browser

TRANSLATED = (".css", ".js", ".mjs", ".html", ".htm")
MAX_BLUR = 3    # beyond three times the radius, a blur takes nothing more

# At the edge of a material, WebKit mirrors the image: measured against a real WKWebView.
# Several materials are filtered in the same page, each at its place (X, Y), then a single photo: a photo costs, however small
# (0.14 s of computing for 48 pixels square, measured on a cloud machine).
FILTER = """async ([batch, code]) => {
  document.body.style.cssText = 'margin:0;overflow:hidden';
  // Each in its own window, of its own size: WebKit's blur depends on what can be seen around it. The windows are kept from one batch to the next.
  const frames = [...document.body.querySelectorAll('iframe')];
  while (frames.length < batch.length) {
    const f = document.createElement('iframe');
    await new Promise((r) => { f.onload = r; f.srcdoc = '<!doctype html><body style="margin:0;overflow:hidden">'; document.body.append(f); });
    frames.push(f);
  }
  frames.slice(batch.length).forEach((f) => { f.style.display = 'none'; f.contentDocument.body.replaceChildren(); });
  const one = async ([u, filter, scale, glass, dx, dy, blend, X, Y, q], f) => {
  const [move, mix] = code, im = new Image(); im.src = u; await im.decode();
  const W = im.naturalWidth, H = im.naturalHeight;
  f.style.cssText = `position:absolute;left:${X}px;top:${Y}px;width:${W}px;height:${H}px;border:0`;
  const document_ = f.contentDocument, plain = document_.createElement('canvas'); plain.width = W; plain.height = H;
  const c = plain.getContext('2d', { willReadFrequently: true }); c.drawImage(im, 0, 0);
  if (glass) {
    const displacement = eval(move), s = c.getImageData(0, 0, W, H), o = c.createImageData(W, H), k = scale * glass.k;
    const S = s.data, O = o.data, cx = (x) => Math.min(Math.max(x, 0), W - 1) * 4, cy = (y) => Math.min(Math.max(y, 0), H - 1) * W * 4;
    // The same glass, at the same place in its image, moves the same points: computed once per shape.
    const key = JSON.stringify([W, H, k, dx, dy, glass]);
    let shift = window.testShifts?.get(key);
    if (!shift) {
      if (!window.testShifts || testShifts.size > 64) window.testShifts = new Map();
      shift = new Float64Array(2 * W * H);
      for (let y = 0, j = 0; y < H; y++) for (let x = 0; x < W; x++, j += 2) [shift[j], shift[j + 1]] = displacement((x + .5 + dx) / k, (y + .5 + dy) / k, glass.w, glass.h, glass.r, glass.devie);
      testShifts.set(key, shift);
    }
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const i = (y * W + x) * 4, mx = shift[i / 2], my = shift[i / 2 + 1];
      // Not moved, the mix below gives back the point itself, to the bit: copied.
      if (!mx && !my) { O[i] = S[i]; O[i + 1] = S[i + 1]; O[i + 2] = S[i + 2]; O[i + 3] = S[i + 3]; continue; }
      const X = x + mx * k, Y = y + my * k, x0 = Math.floor(X), y0 = Math.floor(Y), fx = X - x0, fy = Y - y0;
      const a = cy(y0) + cx(x0), b = cy(y0) + cx(x0 + 1), c_ = cy(y0 + 1) + cx(x0), d = cy(y0 + 1) + cx(x0 + 1);
      for (let n = 0; n < 4; n++) O[i + n] = (S[a + n] * (1 - fx) + S[b + n] * fx) * (1 - fy) + (S[c_ + n] * (1 - fx) + S[d + n] * fx) * fy;
    }
    c.putImageData(o, 0, 0);
  }
  // Reduced q times, a large blur costs q² times less; its image is enlarged back when the photo is cut (CUT).
  const M = q * Math.ceil(Math.max(0, ...(blend ? blend.slice(0, 2) : []), ...[...filter.matchAll(/([\\d.]+)px/g)].map((m) => +m[1])) * %d / q), t = document_.createElement('canvas'), g = t.getContext('2d');
  if (q > 1) f.style.width = `${Math.ceil(W / q)}px`, f.style.height = `${Math.ceil(H / q)}px`;
  t.width = Math.ceil((W + 2 * M) / q); t.height = Math.ceil((H + 2 * M) / q); g.imageSmoothingQuality = 'high';
  for (let i = -Math.ceil(M / W); i <= Math.ceil(M / W); i++) for (let j = -Math.ceil(M / H); j <= Math.ceil(M / H); j++) {
    g.setTransform((i %% 2 ? -1 : 1) / q, 0, 0, (j %% 2 ? -1 : 1) / q, (M + (i + (i %% 2 ? 1 : 0)) * W) / q, (M + (j + (j %% 2 ? 1 : 0)) * H) / q);
    g.drawImage(plain, 0, 0);
  }
  t.style.cssText = `position:absolute;left:${-M / q}px;top:${-M / q}px;filter:${blend ? 'url(#blend)' : filter.replace(/blur\\(([\\d.]+)px\\)/g, (_, b) => `blur(${b / q}px)`)}`;
  document_.body.replaceChildren(t);
  if (blend) document_.body.insertAdjacentHTML('beforeend', `<svg width="0" height="0" style="position:absolute"><filter id="blend" color-interpolation-filters="sRGB" x="0" y="0" width="1" height="1"><feOffset in="SourceGraphic" result="d"/>${eval(mix)(q > 1 ? [blend[0] / q, blend[1] / q, ...blend.slice(2)] : blend)}</filter></svg>`);
  };
  for (const [n, x] of batch.entries()) await one(x, frames[n]);
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
}""" % MAX_BLUR

# The photo of them all, cut into one image per material.
CUT = """async ([u, places]) => {
  const im = new Image(); im.src = u; await im.decode();
  return places.map(([x, y, w, h, q]) => { const t = document.createElement('canvas'), g = t.getContext('2d'); t.width = w; t.height = h;
    if (q > 1) { g.imageSmoothingQuality = 'high'; g.drawImage(im, x, y, w / q, h / q, 0, 0, w, h); } else g.drawImage(im, -x, -y);
    return t.toDataURL('image/png'); });
}"""

# The views placed above a frame are not behind its materials.
ABOVE = """(c, hide) => { for (const x of c.ownerDocument.querySelectorAll('iframe')) if (c.compareDocumentPosition(x) & 4) {
  if (hide) { x.dataset.testSeen = x.style.visibility; x.style.visibility = 'hidden'; } else { x.style.visibility = x.dataset.testSeen; delete x.dataset.testSeen; } } }"""

_FILTERS = {}
WAIT = 30    # the longest a material drawn by macOS is waited for, in seconds; beyond that, the recipe
AROUND = 120  # what Liquid Glass sees around itself, in points: beyond that, nothing changes any more
_MAC = {}


class NoMac(Exception):
    """macOS couldn't draw a material, and why."""


def _on_mac(page, r, X, Y, x, y, w, h, screen, scale):
    """The material drawn by macOS, at this place of the page, on what is behind it and, for a glass, around it."""
    m = AROUND if (r["nom"] or "").startswith("glass") else 0
    a, b = max(x - m, 0), max(y - m, 0)
    l, t = min(x + w + m, screen["width"]) - a, min(y + h + m, screen["height"]) - b
    behind = _behind(page, a, b, l, t)
    try:
        if "p" not in _MAC:
            _MAC["p"] = p = subprocess.Popen([browser.build_here("materials-mac.m", "", "-framework", "WebKit")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            atexit.register(p.kill)
        p, k = _MAC["p"], r["k"]
        effect = ["-apple-visual-effect", "-apple-system-" + r["nom"]] if r["nom"] else ["-webkit-backdrop-filter", _enlarged(r["css"], k)]
        p.stdin.write(json.dumps({"fond": base64.b64encode(behind).decode(), "w": l, "h": t, "x": X - a, "y": Y - b, "garde": [x - a, y - b, w, h], "W": r["w"], "H": r["h"], "rayon": _enlarged(r["rayon"], k),
                                  "effet": [effect], "sombre": r["sombre"], "echelle": scale}).encode() + b"\n")
        p.stdin.flush()
        with selectors.DefaultSelector() as s:
            s.register(p.stdout, selectors.EVENT_READ)
            said = json.loads(p.stdout.readline() or '{"rate": "the program stopped"}') if s.select(WAIT) else {"rate": f"no answer in {WAIT} s"}
    except (OSError, subprocess.SubprocessError) as x:
        said = {"rate": f"{type(x).__name__}: {x}"}
    if "image" not in said:
        # The next one starts from a new program: the screen may have woken up in the meantime.
        if p := _MAC.pop("p", None):
            p.kill()
            p.wait()
            try:
                p.stdin.close()
            except OSError:
                pass
        raise NoMac(said["rate"])
    return base64.b64decode(said["image"])


def _enlarged(css, k):
    return re.sub(r"([\d.]+)px", lambda m: f"{float(m[1]) * k:g}px", css)


def faults(m):
    return [] if m in (None, "macos") else ["manifest, materials: \"macos\", if the app turned on Apple's private setting (_setUseSystemAppearance); otherwise, leave it out"]


def translate(body, name, macos):
    """A file of the interface, with the two spellings an ordinary browser doesn't know, put in its own."""
    if not name.endswith(TRANSLATED):
        return body
    if macos:
        body = re.sub(rb"(?<![\w-])-apple-visual-effect", b"--apple-visual-effect", body)
    # One and the same setting for WebKit; Chrome ignores the old spelling.
    return re.sub(rb"(?<![\w-])-webkit-backdrop-filter", b"backdrop-filter", body)


traduire, fautes = translate, faults    # former names


def _behind(page, x, y, w, h):
    return page.screenshot(clip={"x": x, "y": y, "width": w, "height": h}, animations="disabled", caret="hide")


REDUCED = 11   # a material filters a copy reduced as much as it can while its largest blur keeps at least this radius, in pixels


def _reduction(r, scale):
    """How many times smaller the copy of this material is filtered. A glass moves its points before, at full size."""
    if r["mele"]:
        blurs = [x * scale for x in r["mele"][:2]]
    else:
        blurs = [float(b) * scale for b in re.findall(r"blur\(([\d.]+)px\)", r["filtre"])]
    return max(1, int(max(blurs) // REDUCED)) if blurs else 1


WIDTH = 2048  # the page where materials are filtered lays their images out in rows of this width, in pixels


def _filtered(page, batch, scale, code):
    """The filtered images of a batch of materials [(what is behind, r, dx, dy)], as data URLs: all in one page, one photo."""
    b = page.context.browser
    if b not in _FILTERS or _FILTERS[b].is_closed():
        _FILTERS[b] = b.new_page()
    p = _FILTERS[b]
    x = y = tall = wide = 0
    places, todo = [], []
    for image, r, dx, dy in batch:
        w, h = (int.from_bytes(image[i:i + 4], "big") for i in (16, 20))
        q = _reduction(r, scale)
        l, t = -(-w // q), -(-h // q)
        if x and x + l > WIDTH:
            x, y, tall = 0, y + tall, 0
        places.append([x, y, w, h, q])
        v = r["verre"] and {**r["verre"], "k": r["w"] / r["verre"]["w"]}
        todo.append(["data:image/png;base64," + base64.b64encode(image).decode(), _enlarged(r["filtre"], scale), scale, v, dx * scale, dy * scale,
                     r["mele"] and [r["mele"][0] * scale, r["mele"][1] * scale, *r["mele"][2:]], x, y, q])
        x, tall, wide = x + l, max(tall, t), max(wide, x + l)
    p.set_viewport_size({"width": wide, "height": y + tall})
    p.evaluate(FILTER, [todo, code])
    whole = p.screenshot(clip={"x": 0, "y": 0, "width": wide, "height": y + tall})
    return p.evaluate(CUT, ["data:image/png;base64," + base64.b64encode(whole).decode(), places])


# What MATIERES.poser does first: hide nothing any more. KEEP sets aside what is hidden, then hides it again.
RELEASE = "document.querySelectorAll('[data-essai-cache]').forEach((x) => x.removeAttribute('data-essai-cache'))"
KEEP = """(keep) => { if (keep) document.querySelectorAll('[data-essai-cache]').forEach((x) => x.setAttribute('data-essai-garde', ''));
  else document.querySelectorAll('[data-essai-garde]').forEach((x) => { x.removeAttribute('data-essai-garde'); x.setAttribute('data-essai-cache', ''); }); }"""


def _touches(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def _finish_batch(c, page, batch, scale, code):
    """Filters the batch's materials, all together, and gives each its image, in order."""
    if not batch:
        return
    done = _filtered(page, [(seen, r, x - X, y - Y) for _, seen, r, X, Y, x, y, *_ in batch], scale, code)
    # All placed at once, in order.
    c.evaluate("(l) => MATIERES.poserTous(l)",
               [[i, image, x - X, y - Y, w, h, False] for (i, _, _, X, Y, x, y, w, h, _), image in zip(batch, done)])
    batch.clear()


def photo(page, macos=None, **k):
    """page.screenshot, materials included. `macos`: a list; macOS draws them if it is there, and if it can't, the whole image
    follows the recipes, and the list receives why. An image to compare with another does without: the recipe depends neither on
    the machine nor on its screen."""
    if macos is not None and sys.platform == "darwin":
        try:
            return _photo(page, True, **k)
        except NoMac as x:
            macos.append(f"materials from the recipes, macOS couldn't draw them: {x}")
    return _photo(page, False, **k)


def _photo(page, macos, **k):
    frames = []
    for c in page.frames:
        ox = oy = 0
        if c.parent_frame:
            b = c.frame_element().bounding_box()
            if not b:
                continue
            ox, oy = b["x"], b["y"]
        if n := c.evaluate("window.MATIERES ? MATIERES.liste() : 0"):
            frames.append((c, n, ox, oy))
    if not frames:
        return page.screenshot(**k)
    hidden = []
    screen, scale = page.viewport_size, page.evaluate("devicePixelRatio")
    try:
        for c, n, ox, oy in frames:
            code = c.evaluate("[MATIERES.deplacement, MATIERES.melange].map((f) => '(' + f + ')')")
            frame = c.frame_element() if c.parent_frame else None
            if frame:
                frame.evaluate(ABOVE, True)
                hidden.append(frame)
            batch = []    # materials photographed, not yet filtered: none is under another
            for i in range(n):
                r = c.evaluate("(i) => MATIERES.isoler(i)", i)
                X, Y = r["x"] + ox, r["y"] + oy
                x, y = max(math.floor(X), 0), max(math.floor(Y), 0)
                w, h = min(math.ceil(X + r["w"]), screen["width"]) - x, min(math.ceil(Y + r["h"]), screen["height"]) - y
                if w <= 0 or h <= 0:
                    continue
                if macos:
                    image = "data:image/png;base64," + base64.b64encode(_on_mac(page, r, X, Y, x, y, w, h, screen, scale)).decode()
                    c.evaluate("([i, ...l]) => MATIERES.poser(i, ...l)", [i, image, x - X, y - Y, w, h, macos])
                    continue
                # What is behind this one must show, already filtered, the earlier ones it touches: the batch is finished first.
                if any(_touches((x, y, w, h), z) for *_, z in batch):
                    c.evaluate(KEEP, True)
                    _finish_batch(c, page, batch, scale, code)
                    c.evaluate(KEEP, False)
                seen = _behind(page, x, y, w, h)
                c.evaluate(RELEASE)
                # A pseudo-element's place can't be read: it may touch all the following ones.
                batch.append((i, seen, r, X, Y, x, y, w, h, (0, 0, math.inf, math.inf) if r.get("pseudo", True) else (x, y, w, h)))
            _finish_batch(c, page, batch, scale, code)
            if frame:
                hidden.pop().evaluate(ABOVE, False)
        return page.screenshot(**k)
    finally:
        for c in hidden:
            c.evaluate(ABOVE, False)
        for c, *_ in frames:
            c.evaluate("MATIERES.finir()")


# --- The check: `python3 method/materials.py`, without an app. Run again, the analysis no longer changes the page, before as after
# a photo, the images are the same, and a glass only has a host if it spills over its element. `--js <file>` tries another
# version of materials.js.
BACKGROUND = "position:absolute;width:300px;height:200px;background:repeating-linear-gradient(45deg,#e33 0 12px,#fff 12px 24px,#36c 24px 40px)"
CASES = {    # [the element placed on stripes, the number of hosts wanted]
    "glass without shadow": ['<div style="position:absolute;inset:40px;border-radius:20px;-apple-visual-effect:-apple-system-glass-material">glass</div>', 0],
    "glass with shadow": ['<div style="position:absolute;inset:40px;border-radius:20px;box-shadow:0 10px 30px #0006;-apple-visual-effect:-apple-system-glass-material">shadow</div>', 1],
    "clear glass": ['<div style="position:absolute;inset:40px;border-radius:14px;-apple-visual-effect:-apple-system-glass-material-clear">clear</div>', 0],
    "frosted glass": ['<div style="position:absolute;inset:40px;-apple-visual-effect:-apple-system-blur-material">frosted</div>', 0],
    "the app's own blur": ['<div style="position:absolute;inset:40px;backdrop-filter:blur(10px)">blur</div>', 0],
}
SHOTS = 4


def check(js):
    import sys
    from playwright.sync_api import sync_playwright
    import browser
    browser.ensure()
    faults = []
    with sync_playwright() as p:
        b = browser.launch(p)
        for name, (body, hosts) in CASES.items():
            g = b.new_page(viewport={"width": 300, "height": 200})
            g.on("pageerror", lambda x, name=name: faults.append(f"{name}: error in the page, {x}"))
            html = f'<!doctype html><meta charset=utf-8><script>{js}</script><style>*{{margin:0;font:12px sans-serif}}</style><div style="{BACKGROUND}">{body}</div>'
            g.set_content(translate(html.encode(), "cas.html", True).decode())
            state = "(() => document.documentElement.outerHTML)()"
            settle = "new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(r))))"
            g.evaluate(settle)
            states, images = [], []
            for _ in range(SHOTS):
                images.append(photo(g))
                g.evaluate(settle)
                states.append(g.evaluate(state))
            n = g.locator("[data-essai-hote]").count()
            steady, same = len(set(states)) == 1, len(set(images)) == 1
            print(f"{'✓' if steady and same and n == hosts else '✗'} {name}: page {'stable' if steady else 'changing'}, images {'identical' if same else 'differing'} over {SHOTS} photos, {n} host(s), {hosts} wanted")
            if not steady:
                faults.append(f"{name}: the page changes from one photo to the next")
            if not same:
                faults.append(f"{name}: the images differ from one photo to the next")
            if n != hosts:
                faults.append(f"{name}: {n} host(s) instead of {hosts}")
            g.close()
        b.close()
    for f in faults:
        print("✗", f, file=sys.stderr)
    return not faults


if __name__ == "__main__":
    import os, sys
    here = os.path.dirname(os.path.abspath(__file__))
    l = sys.argv[1:]
    path = l[l.index("--js") + 1] if "--js" in l else os.path.join(here, "materials.js")
    sys.exit(0 if check(open(path, encoding="utf-8").read()) else 1)
