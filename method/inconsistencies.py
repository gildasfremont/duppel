#!/usr/bin/env python3
"""The same thing, written or drawn in two ways in the interface. No Mac needed, without knowing anything about the app.

    python3 method/inconsistencies.py <app.json> [scenes…]   every scene of the recording, or those
    python3 method/inconsistencies.py <app.json> --mutate    one inconsistency planted on purpose per kind: each one must be caught
    … --report=<folder>                                    where to write the images; without, the machine's temporary folder
    … --parallel=<n>                                       how many windows at the same time

  written, in each language of the manifest: times (2:45 PM, 14:45, 14 h 45), dates (Oct 23, October 23; the current year
      given here and left out there), durations (3 min, 3 minutes), signs (… and ..., ’ and '), the capitals of the same label;
  drawn, in the manifest's first window shape: a control of the same name and state whose look changes from one scene to
      another, headings alike but for one trait (colour, weight, a neighbouring size), a button radius or height almost equal to
      that of all the others, headings or tabs almost aligned from one scene to another.

A text the core gave (a name, a title, a note: it is in the recording) belongs to the data, and isn't judged.
The tool brings things together, the session judges: a difference may be intended. It is then declared in the manifest, with
its reason, and doesn't come back: "voulues": {"<ref>": "<reason>"}. The ref is in square brackets.
Exit code: 0 if there is nothing to judge, 1 otherwise."""
import collections, hashlib, html, json, multiprocessing, os, re, sys, tempfile, threading, time
from concurrent.futures import ProcessPoolExecutor

import compare, interface, browser
from manifest import Manifest, options

# Two measurements at most this many pixels apart were probably meant to be equal; beyond that, they differ on purpose.
NEAR = 1
# The same for two blocks of the same kind, from one scene to another: a forgotten margin fits within this gap.
SHIFT = 16
# A measurement is the norm when it is used at least this many times more than its neighbour.
USAGE = 3
# How many inconsistencies get their image, and how many ways an image shows.
IMAGES, WAYS = 12, 4

# The keys of a look (corps, graisse, couleur, fond, bord, rayon, hauteur) make up the refs that manifests write in "voulues":
# they stay as they are.
READ = r"""() => {
  const css = (e) => e.ownerDocument.defaultView.getComputedStyle(e), docs = [document], texts = [], blocks = new Set();
  for (let k = 0; k < docs.length; k++) for (const f of docs[k].querySelectorAll('iframe, frame')) { try { if (f.contentDocument?.body) docs.push(f.contentDocument); } catch (x) { /* another origin */ } }
  const place = (e) => {
    const r = e.getBoundingClientRect(); let x = r.left, y = r.top;
    for (let f = e.ownerDocument.defaultView.frameElement; f; f = f.ownerDocument.defaultView.frameElement) { const b = f.getBoundingClientRect(); x += b.left + f.clientLeft; y += b.top + f.clientTop; }
    return [x, y, r.width, r.height].map((v) => Math.round(v * 2) / 2);
  };
  // Is it really visible? Neither hidden, nor covered, nor outside the window: we look at what is drawn in its place.
  const seen = (e) => {
    const r = e.getBoundingClientRect(), d = e.ownerDocument, w = d.defaultView;
    if (r.width < 2 || r.height < 2 || css(e).visibility !== 'visible') return false;
    const x = Math.min(Math.max(r.left + Math.min(r.width / 2, 40), 0), w.innerWidth - 1), y = r.top + r.height / 2, there = y >= 0 && y < w.innerHeight && d.elementFromPoint(x, y);
    if (!there || !(e.contains(there) || there.contains(e))) return false;
    const f = w.frameElement;
    if (!f) return true;
    const b = f.getBoundingClientRect(), h = f.ownerDocument.elementFromPoint(b.left + x, b.top + y);
    return h === f;
  };
  const clean = (t) => t.replace(/\s+/g, ' ').trim();
  const letter = (e) => { const t = e.ownerDocument.createTreeWalker(e, NodeFilter.SHOW_TEXT); for (let n; (n = t.nextNode());) if (n.data.trim()) return n.parentElement; return e; };
  const Q = 'button, a[href], [role=button], [role=tab], [role=menuitem], [role=switch], [role=radio], [role=link]', H = 'h1, h2, h3, h4, h5, h6, [role=heading]';
  const controls = [], headings = [], tabs = [];
  for (const d of docs) {
    const t = d.createTreeWalker(d.body, NodeFilter.SHOW_TEXT);
    for (let n; (n = t.nextNode());) {
      let e = n.parentElement;
      if (!n.data.trim() || /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE)$/.test(e.tagName)) continue;
      while (e !== d.body && /^(inline|contents)$/.test(css(e).display)) e = e.parentElement;
      if (blocks.has(e)) continue;
      blocks.add(e);
      if (seen(e)) texts.push({ t: clean(e.innerText).slice(0, 400), at: place(e), label: !!e.closest(Q + ', ' + H), heading: !!e.closest(H) });
    }
    for (const e of d.querySelectorAll(Q)) if (seen(e)) {
      const s = css(e), l = css(letter(e)), state = ['aria-selected', 'aria-checked', 'aria-pressed', 'aria-current', 'aria-expanded'].map((a) => e.getAttribute(a) || '').join() + (e.disabled || e.getAttribute('aria-disabled') === 'true');
      controls.push({ name: clean(e.getAttribute('aria-label') || e.innerText || e.title || ''), role: e.getAttribute('role') || e.tagName.toLowerCase(), state, at: place(e), written: !!clean(e.innerText),
        look: { corps: l.fontSize, graisse: l.fontWeight, couleur: l.color, fond: s.backgroundColor, bord: s.borderTopWidth === '0px' ? 'aucun' : s.borderTopWidth + ' ' + s.borderTopColor, rayon: s.borderTopLeftRadius, hauteur: Math.round(e.getBoundingClientRect().height) + 'px' } });
    }
    for (const e of d.querySelectorAll(H)) if (seen(e) && clean(e.innerText)) { const l = css(letter(e)); headings.push({ name: clean(e.innerText).slice(0, 60), at: place(e), look: { corps: l.fontSize, graisse: l.fontWeight, couleur: l.color } }); }
    for (const e of d.querySelectorAll('[role=tablist]')) if (seen(e)) tabs.push({ name: clean(e.innerText).slice(0, 60), at: place(e) });
  }
  const languages = [...new Set(docs.map((d) => d.documentElement.lang || navigator.language))], words = {};
  for (const l of languages) for (const [what, form] of [['month', 'long'], ['month', 'short'], ['weekday', 'long'], ['weekday', 'short']]) for (let k = 0; k < 12; k++) for (const day of [{}, { day: 'numeric' }]) {
    try { const p = new Intl.DateTimeFormat(l, { [what]: form, timeZone: 'UTC', ...(what === 'month' ? day : {}) }).formatToParts(Date.UTC(2024, what === 'month' ? k : 0, what === 'month' ? 1 : k + 1)).find((x) => x.type === what).value.toLowerCase();
      if (!(p in words)) words[p] = (what === 'month' ? 'mois' : 'jour') + (form === 'long' ? ' entier' : ' abrégé'); } catch (x) { /* a badly named language */ }
  }
  return { texts, controls, headings, tabs, words, year: new Date().getFullYear(), view: [innerWidth, innerHeight] };
}"""

TIMES = {"14:45": r"(?<![\d:])(?:[01]?\d|2[0-3]):[0-5]\d(?![\d:])(?!\s?[ap]\.?m\b)", "2:45 PM": r"(?<![\d:])1?\d(?::[0-5]\d)?\s?[ap]\.?m\b", 
          # "1 h 30" is also a duration: a time written this way is recognised by the word before it.
          "14h45": r"\b(?:à|dès|vers)\s(?:[01]?\d|2[0-3])h(?:[0-5]\d)?\b", "14 h 45": r"\b(?:à|dès|vers)\s(?:[01]?\d|2[0-3])\sh(?:\s[0-5]\d)?\b"}
DURATIONS = {"min": r"\d\s?min\b(?!u)", "mins": r"\d\s?mins\b", "minutes": r"\d\sminutes?\b", "m": r"\b\d+\s?m\b(?!\w)"}
SIGNS = {"points de suspension": {"…": "…", "...": r"(?<!\.)\.\.\.(?!\.)"}, "apostrophes": {"’": r"(?<=\w)’(?=\w)", "'": r"(?<=\w)'(?=\w)"}}


def one(path, scene, address, folder, language, breaking):
    manifest = Manifest(path)
    f = interface.Window(interface.process_browser(manifest.engine), manifest, address, scene, interface.shape_size(manifest, next(iter(manifest.shapes)), scene), None, js=breaking, setting=language)
    image = compare.take(f, folder)["image"]
    r = {**f.page.evaluate(READ), "image": image}
    f.page.close()
    return r


class Heap:
    """The ways of the same thing: {way: [(scene, example, place)]}."""
    def __init__(self):
        self.l = collections.defaultdict(lambda: collections.defaultdict(list))

    def put(self, key, way, scene, example, at):
        if not any(x[0] == scene and x[1] == example for x in self.l[key][way]):
            self.l[key][way].append((scene, example, at))

    def twice(self):
        return {c: dict(sorted(f.items(), key=lambda x: -len(x[1]))) for c, f in self.l.items() if len(f) > 1}


# How a date's words are said in the output. The kinds on the left also make up the refs that manifests write in "voulues": they
# stay as they are.
DATE_WAYS = {"mois entier": "month in full", "mois abrégé": "month abbreviated", "jour entier": "weekday in full", "jour abrégé": "weekday abbreviated"}


def dates(t, words, year):
    """The dates of a text: [(what they say, how, the piece)]. The year isn't one of its ways when it isn't the current year."""
    if not words:
        return
    m = "|".join(re.escape(x) for x in sorted(words, key=len, reverse=True))
    for x in re.finditer(rf"(?<!\w)(?:(?:{m})(?!\w)|(?<![\d:/.,])\d{{1,4}}(?:er|st|nd|rd|th)?(?![\w:/%]))(?:[ ,.]{{1,2}}(?:(?:{m})(?!\w)|\d{{1,4}}(?:er|st|nd|rd|th)?(?![\w:/%])))*", t, re.I):
        parts, form = set(), []
        for y in re.findall(r"\w+[^\W\d]*|[,.]", x[0]):
            g = words.get(y.lower()) or words.get(y.lower() + ".")
            if g:
                parts.add(g.split()[0]); form.append(DATE_WAYS[g])
            elif re.fullmatch(r"(19|20)\d\d", y):
                form.append("year" if int(y) == year else "other year")
            elif re.match(r"\d", y):
                parts.add("quantième"); form.append("1" if y.isdigit() else "1er")
            elif y == ",":
                form.append(",")
        # "24" alone is a number, "May" or "Saturday" alone in a sentence are words.
        if "other year" in form or not ("mois" in parts and ("quantième" in parts or "year" in form or x[0] == t)):
            continue
        # "1 er" only means the first of the month: it isn't another way.
        yield " ".join(sorted(parts)), " ".join(form).replace("1er", "1").replace(" ,", ","), x[0]


def data(v):
    """Every text of a recording."""
    if isinstance(v, str):
        yield " ".join(v.split())
    elif isinstance(v, (list, dict)):
        for x in v.values() if isinstance(v, dict) else v:
            yield from data(x)


class Data:
    def __init__(self, recording):
        self.texts = set(data(recording))
        self.whole = "\n".join(self.texts)

    def block(self, t):
        """Does this block come from the core? A time or a short word may be there by chance."""
        return len(t) >= 8 and bool(re.search(r"[^\W\d]{3}", t)) and t in self.whole

    def around(self, t, x):
        """The word this sign falls in."""
        a, b = t.rfind(" ", 0, x.start()) + 1, t.find(" ", x.end())
        return t[a:b if b >= 0 else len(t)] in self.whole


def written(views, D):
    heap = Heap()
    for scene, r in views.items():
        for b in r["texts"]:
            t = b["t"]
            if D.block(t):
                continue
            for name, q in TIMES.items():
                if x := re.search(q, t, re.I):
                    heap.put("heures", name, scene, excerpt(t, x), b["at"])
            for name, q in DURATIONS.items():
                if x := re.search(q, t):
                    heap.put("durées", name, scene, excerpt(t, x), b["at"])
            for sign, fs in SIGNS.items():
                for name, q in fs.items():
                    if x := next((x for x in re.finditer(q, t) if not D.around(t, x)), None):
                        heap.put(sign, name, scene, excerpt(t, x), b["at"])
            for said, form, x in dates(t, r["words"], r["year"]):
                # A heading and a sentence don't write a date for the same purpose.
                heap.put("dates en titre" if b["heading"] else "dates", (said, form), scene, x, b["at"])
            if b["label"] and len(t) <= 60 and re.search(r"[^\W\d]", t):
                heap.put("majuscules : " + t.lower(), t, scene, t, b["at"])
    # Dates are compared by what they say: "Oct 23" and "October" don't say the same thing.
    for key in ("dates", "dates en titre"):
        if key in heap.l:
            for (said, form), at in heap.l.pop(key).items():
                heap.l[f"{key} ({said})"][form] += at
    for key, ways in heap.twice().items():
        yield key, "written", ways


def excerpt(t, x):
    a, b = max(0, x.start() - 24), min(len(t), x.end() + 16)
    return ("…" if a else "") + t[a:b].strip() + ("…" if b < len(t) else "")


def px(v):
    return float(v[:-2]) if re.fullmatch(r"[\d.]+px", v) else None


def near(a, b):
    """Two drawings that differ by a single trait; a size, only by a hair."""
    d = [k for k in a if a[k] != b[k]]
    return len(d) == 1 and (d[0] != "corps" or abs(px(a["corps"]) - px(b["corps"])) <= NEAR) and d[0]


def drawn(views, D):
    # A control, from one scene to another. In the same scene, two buttons of the same name are often two different roles.
    names = collections.defaultdict(lambda: collections.defaultdict(list))
    measures = collections.defaultdict(lambda: collections.defaultdict(list))
    headings, edges = collections.defaultdict(list), collections.defaultdict(lambda: collections.defaultdict(list))
    for scene, r in views.items():
        for c in r["controls"]:
            if c["name"] and c["name"] not in D.texts:
                names[c["name"], c["role"], c["state"]][json.dumps(c["look"])].append((scene, c["name"], c["at"]))
            if c["written"] and c["look"]["fond"] != "rgba(0, 0, 0, 0)":
                for m in ("rayon", "hauteur"):
                    if px(c["look"][m]) is not None:
                        measures[m, c["role"]][px(c["look"][m])].append((scene, c["name"], c["at"]))
        for t in r["headings"]:
            headings[json.dumps(t["look"])].append((scene, t["name"], t["at"]))
        for kind, l in (("onglets", r["tabs"][:1]), *((f"titres de {d['corps']}, graisse {d['graisse']}", [t]) for t in r["headings"] for d in [t["look"]])):
            for x in l:
                edges[kind][x["at"][0]].append((scene, x["name"], x["at"]))
    for (name, role, _), d in names.items():
        per_scene = collections.Counter(l for f in d.values() for l in {x[0] for x in f})
        if len(d) < 2 or max(per_scene.values()) > 1:
            continue
        looks = [json.loads(x) for x in d]
        traits = [k for k in looks[0] if len({x[k] for x in looks}) > 1]
        yield f"commande : {name}", "drawn", {", ".join(f"{k} {json.loads(x)[k]}" for k in traits): at for x, at in sorted(d.items(), key=lambda y: -len(y[1]))}
    order = sorted(headings, key=lambda t: -len(headings[t]))
    for i, a in enumerate(order):
        for b in order[i + 1:]:
            if trait := near(json.loads(a), json.loads(b)):
                A, B = json.loads(a), json.loads(b)
                yield f"titres : {trait} {A[trait]} et {B[trait]}, {', '.join(A[k] for k in A if k != trait)}", "drawn", {f"{trait} {A[trait]}": headings[a], f"{trait} {B[trait]}": headings[b]}
    for (m, role), vs in measures.items():
        for v, at in sorted(vs.items()):
            close = [w for w in vs if 0 < abs(w - v) <= NEAR and len(vs[w]) >= USAGE * len(at)]
            if close:
                w = max(close, key=lambda w: len(vs[w]))
                yield f"{m} : {role}, {v:g} px pour {w:g}", "drawn", {f"{m} {w:g} px": vs[w], f"{m} {v:g} px": at}
    for kind, xs in edges.items():
        # The most frequent alignment, and those that narrowly miss it, in scenes other than its own.
        w = max(xs, key=lambda x: (len(xs[x]), -x))
        close = [x for x in sorted(xs) if 0 < abs(w - x) <= SHIFT and not {o[0] for o in xs[x]} & {o[0] for o in xs[w]}]
        if close:
            yield f"bord gauche : {kind}", "drawn", {f"at {x:g} px": xs[x] for x in [w, *close]}


def side_by_side(title, ways, views, folder, to):
    """One piece of screen per way, the thing circled."""
    p = interface.process_browser().new_page(viewport={"width": 1240, "height": 100})
    page = to + ".html"
    L, H, body = 580, 150, ""
    for way, at in list(ways.items())[:WAYS]:
        scene, example, (x, y, l, h) = at[0]
        vl, vh = views[scene]["view"]
        a, b = min(max(0, x - 60), max(0, vl - L)), min(max(0, y + h / 2 - H / 2), max(0, vh - H))
        body += f"""<figure><div style="position:relative;overflow:hidden;width:{L}px;height:{H}px;background:url('{os.path.join(folder, views[scene]['image'])}') -{a}px -{b}px / {vl}px auto">
<i style="position:absolute;left:{x - a - 4}px;top:{y - b - 4}px;width:{min(l, L) + 4}px;height:{h + 4}px;border:2px solid #e5007d;border-radius:4px"></i></div><figcaption>{html.escape(way)} <span>{html.escape(scene)}, {len(at)} times</span></figcaption></figure>"""
    try:
        with open(page, "w", encoding="utf-8") as d:
            d.write(f"<meta charset=utf-8><style>body{{margin:20px;font:15px system-ui,sans-serif;background:#d9dce1;color:#1f2328}}h1{{font-size:18px;margin:0 0 14px}}main{{display:grid;grid-template-columns:{L}px {L}px;gap:20px}}figure{{margin:0}}figcaption{{padding-top:6px;font-weight:600}}span{{font-weight:400}}</style><h1>{html.escape(title)}</h1><main>{body}</main>")
        p.goto("file://" + interface.quote(page))
        p.screenshot(path=to, full_page=True)
    finally:
        p.close()
        os.remove(page)


def search(workers, f, path, address, folder, scenes, breaking=None):
    """[(ref, kind, ways, language of the views)], and the views per language. The same inconsistency in two languages is reported once."""
    languages = [{p: v} for p, vs in f.declared.items() if vs for v, m in vs.items() if "language" in m] or [{}]
    jobs = {(k, l): workers.submit(one, path, l, address, folder, g, "" if not breaking else breaking[l == scenes[-1]]) for k, g in enumerate(languages) for l in scenes}
    views = [{l: jobs[k, l].result() for l in scenes} for k in range(len(languages))]
    D, found, told = Data(f.read_recording()), [], set()
    for k, v in enumerate(views):
        for c, g, fa in written(v, D):
            same = (c, frozenset(" ".join(sorted(x.split())) for x in fa))
            if same not in told:
                told.add(same)
                found.append((f"{c}, {next(iter(languages[k].values()))}" if k else c, g, fa, k))
    return found + [(c, g, fa, 0) for c, g, fa in drawn(views[0], D)], views


# A thing placed everywhere, and differently in the last scene: [everywhere, in the last scene], and the ref where it must be caught.
PLANT = "addEventListener('load', () => { const d = document.body.appendChild(document.createElement('div')); d.style.cssText = 'position:fixed;left:40px;top:40px;z-index:2147483647;background:#fff'; d.innerHTML = `«PLANT»`; });"
B, T = "<button style='all:revert;font:600 13px sans-serif;color:%s;background:#eee;border:0;border-radius:6px;height:30px'>%s</button>", "<h2 style='all:revert;margin:0 0 0 %s;font:700 31px sans-serif;color:%s'>broken</h2>"
# A month in the page's language, abbreviated then in full.
MONTH = "<p>23 ${new Intl.DateTimeFormat(document.documentElement.lang || navigator.language, { month: '%s' }).format(Date.UTC(2024, 0, 15))}</p>"
TRIALS = {"heures": ("<p>broken 14:45</p>", "<p>broken 2:45 PM</p>", "heures"), "dates": (MONTH % "short", MONTH % "long", "dates"), "durées": ("<p>broken 3 min</p>", "<p>broken 3 minutes</p>", "durées"),
            "signes": ("<p>broken…</p>", "<p>broken...</p>", "points de suspension"), "majuscules": (B % ("#111", "Broken plain"), B % ("#111", "Broken Plain"), "majuscules : broken plain"),
            "commande": (B % ("#111", "broken"), B % ("#c00", "broken"), "commande : broken"), "titres": (T % ("0", "#111"), T % ("0", "#777"), "titres : couleur"), "bord gauche": (T % ("0", "#111"), T % ("7px", "#111"), "bord gauche : titres de 31px")}


def main():
    f, words, opt = options(__doc__)
    val = lambda name, default=None: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{name}=")), default)
    if x := [o for o in opt if o != "--mutate" and not re.match(r"--(report|parallel)=.", o)]:
        sys.exit(f"✗ unknown option, or without a value: {', '.join(x)}")
    scenes = list(f.read_recording()["scenes"])
    if x := [l for l in words if l not in scenes]:
        sys.exit(f"✗ not a scene of the recording: {', '.join(x)}. Scenes: {', '.join(scenes)}")
    scenes = [l for l in scenes if not words or l in words]
    browser.ensure()
    browser.ensure(f.engine)
    report = os.path.abspath(val("report", os.path.join(tempfile.gettempdir(), "duppel-incoherences-" + hashlib.sha256(f.path.encode()).hexdigest()[:12])))
    os.makedirs(report, mode=0o700, exist_ok=True)
    for x in os.listdir(report):
        if re.fullmatch(r"incoherence-\d+\.png", x):
            os.remove(os.path.join(report, x))
    n = int(val("parallel", 2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2))
    start, s = time.monotonic(), interface.server(f)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{s.server_address[1]}"
    with tempfile.TemporaryDirectory(prefix="duppel-incoherences-") as folder, ProcessPoolExecutor(n, multiprocessing.get_context("spawn")) as workers:
        if "--mutate" in opt:
            if len(scenes) < 2:
                sys.exit("✗ the mutation run needs two scenes")
            missed = 0
            for name, (everywhere, there, ref) in TRIALS.items():
                planted = [PLANT.replace("«PLANT»", x) for x in (everywhere, there)]
                caught = any(c.startswith(ref) and sum(any("broken" in x[1].lower() or name == "dates" and x[1].lower().startswith("23 ja") for x in at) for at in fa.values()) > 1 for c, _, fa, _ in search(workers, f, f.path, address, folder, [scenes[0], scenes[-1]], planted)[0])
                missed += not caught
                print(f"{'✓' if caught else '✗'} {name}: the inconsistency planted on purpose is {'caught' if caught else 'missed'}", flush=True)
            sys.exit(1 if missed else 0)
        found, views = search(workers, f, f.path, address, folder, scenes)
        intended = [t for t in found if t[0] in f.intended]
        found = [t for t in found if t[0] not in f.intended]
        images = [workers.submit(side_by_side, c, fa, views[k], folder, os.path.join(report, f"incoherence-{i}.png")) for i, (c, _, fa, k) in enumerate(found[:IMAGES], 1)]
        for x in images:
            x.result()
    for i, (c, kind, ways, _) in enumerate(found, 1):
        print(f"I{i} {kind} [{c}]")
        for way, at in ways.items():
            where = list(dict.fromkeys(x[0] for x in at))
            print(f"     {way}: {len(at)} times, \"{at[0][1]}\" ({', '.join(where[:4])}{f' and {len(where) - 4} more' if len(where) > 4 else ''})")
        if i <= IMAGES:
            print(f"     image {os.path.join(report, f'incoherence-{i}.png')}")
    if x := [v for v in f.intended if v not in {t[0] for t in intended}] if not words else []:
        print(f"  intended in the manifest, and no longer there: {', '.join(x)}")
    print(f"{len(scenes)} scenes, {len(views)} language(s), {len(found)} inconsistenc{'y' if len(found) == 1 else 'ies'} to judge, {len(intended)} intended, {time.monotonic() - start:.0f} s")
    if found:
        print("→ to judge one by one: a fault gets fixed; an intended difference is declared in the manifest (voulues), with its reason")
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main()
