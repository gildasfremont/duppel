#!/usr/bin/env python3
"""The same thing, written or drawn in two ways in the interface. No Mac needed, without knowing anything about the app.

    python3 methode/inconsistencies.py <app.json> [scenes…]   every scene of the recording, or those
    python3 methode/inconsistencies.py <app.json> --mutate    one inconsistency planted on purpose per kind: each one must be caught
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

import compare as comparer, interface, browser as navigateur
from manifest import Fiche, options

# Two measurements at most this many pixels apart were probably meant to be equal; beyond that, they differ on purpose.
PRESQUE = 1
# The same for two blocks of the same kind, from one scene to another: a forgotten margin fits within this gap.
DECALAGE = 16
# A measurement is the norm when it is used at least this many times more than its neighbour.
USAGE = 3
# How many inconsistencies get their image, and how many ways an image shows.
IMAGES, FACONS = 12, 4

RELEVER = r"""() => {
  const css = (e) => e.ownerDocument.defaultView.getComputedStyle(e), docs = [document], textes = [], blocs = new Set();
  for (let k = 0; k < docs.length; k++) for (const f of docs[k].querySelectorAll('iframe, frame')) { try { if (f.contentDocument?.body) docs.push(f.contentDocument); } catch (x) { /* another origin */ } }
  const place = (e) => {
    const r = e.getBoundingClientRect(); let x = r.left, y = r.top;
    for (let f = e.ownerDocument.defaultView.frameElement; f; f = f.ownerDocument.defaultView.frameElement) { const b = f.getBoundingClientRect(); x += b.left + f.clientLeft; y += b.top + f.clientTop; }
    return [x, y, r.width, r.height].map((v) => Math.round(v * 2) / 2);
  };
  // Is it really visible? Neither hidden, nor covered, nor outside the window: we look at what is drawn in its place.
  const vu = (e) => {
    const r = e.getBoundingClientRect(), d = e.ownerDocument, w = d.defaultView;
    if (r.width < 2 || r.height < 2 || css(e).visibility !== 'visible') return false;
    const x = Math.min(Math.max(r.left + Math.min(r.width / 2, 40), 0), w.innerWidth - 1), y = r.top + r.height / 2, la = y >= 0 && y < w.innerHeight && d.elementFromPoint(x, y);
    if (!la || !(e.contains(la) || la.contains(e))) return false;
    const f = w.frameElement;
    if (!f) return true;
    const b = f.getBoundingClientRect(), h = f.ownerDocument.elementFromPoint(b.left + x, b.top + y);
    return h === f;
  };
  const net = (t) => t.replace(/\s+/g, ' ').trim();
  const lettre = (e) => { const t = e.ownerDocument.createTreeWalker(e, NodeFilter.SHOW_TEXT); for (let n; (n = t.nextNode());) if (n.data.trim()) return n.parentElement; return e; };
  const Q = 'button, a[href], [role=button], [role=tab], [role=menuitem], [role=switch], [role=radio], [role=link]', H = 'h1, h2, h3, h4, h5, h6, [role=heading]';
  const commandes = [], titres = [], onglets = [];
  for (const d of docs) {
    const t = d.createTreeWalker(d.body, NodeFilter.SHOW_TEXT);
    for (let n; (n = t.nextNode());) {
      let e = n.parentElement;
      if (!n.data.trim() || /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE)$/.test(e.tagName)) continue;
      while (e !== d.body && /^(inline|contents)$/.test(css(e).display)) e = e.parentElement;
      if (blocs.has(e)) continue;
      blocs.add(e);
      if (vu(e)) textes.push({ t: net(e.innerText).slice(0, 400), ou: place(e), libelle: !!e.closest(Q + ', ' + H), titre: !!e.closest(H) });
    }
    for (const e of d.querySelectorAll(Q)) if (vu(e)) {
      const s = css(e), l = css(lettre(e)), etat = ['aria-selected', 'aria-checked', 'aria-pressed', 'aria-current', 'aria-expanded'].map((a) => e.getAttribute(a) || '').join() + (e.disabled || e.getAttribute('aria-disabled') === 'true');
      commandes.push({ nom: net(e.getAttribute('aria-label') || e.innerText || e.title || ''), role: e.getAttribute('role') || e.tagName.toLowerCase(), etat, ou: place(e), ecrit: !!net(e.innerText),
        dessin: { corps: l.fontSize, graisse: l.fontWeight, couleur: l.color, fond: s.backgroundColor, bord: s.borderTopWidth === '0px' ? 'aucun' : s.borderTopWidth + ' ' + s.borderTopColor, rayon: s.borderTopLeftRadius, hauteur: Math.round(e.getBoundingClientRect().height) + 'px' } });
    }
    for (const e of d.querySelectorAll(H)) if (vu(e) && net(e.innerText)) { const l = css(lettre(e)); titres.push({ nom: net(e.innerText).slice(0, 60), ou: place(e), dessin: { corps: l.fontSize, graisse: l.fontWeight, couleur: l.color } }); }
    for (const e of d.querySelectorAll('[role=tablist]')) if (vu(e)) onglets.push({ nom: net(e.innerText).slice(0, 60), ou: place(e) });
  }
  const langues = [...new Set(docs.map((d) => d.documentElement.lang || navigator.language))], mots = {};
  for (const l of langues) for (const [quoi, forme] of [['month', 'long'], ['month', 'short'], ['weekday', 'long'], ['weekday', 'short']]) for (let k = 0; k < 12; k++) for (const jour of [{}, { day: 'numeric' }]) {
    try { const p = new Intl.DateTimeFormat(l, { [quoi]: forme, timeZone: 'UTC', ...(quoi === 'month' ? jour : {}) }).formatToParts(Date.UTC(2024, quoi === 'month' ? k : 0, quoi === 'month' ? 1 : k + 1)).find((x) => x.type === quoi).value.toLowerCase();
      if (!(p in mots)) mots[p] = (quoi === 'month' ? 'mois' : 'jour') + (forme === 'long' ? ' entier' : ' abrégé'); } catch (x) { /* a badly named language */ }
  }
  return { textes, commandes, titres, onglets, mots, annee: new Date().getFullYear(), vue: [innerWidth, innerHeight] };
}"""

HEURES = {"14:45": r"(?<![\d:])(?:[01]?\d|2[0-3]):[0-5]\d(?![\d:])(?!\s?[ap]\.?m\b)", "2:45 PM": r"(?<![\d:])1?\d(?::[0-5]\d)?\s?[ap]\.?m\b", 
          # "1 h 30" is also a duration: a time written this way is recognised by the word before it.
          "14h45": r"\b(?:à|dès|vers)\s(?:[01]?\d|2[0-3])h(?:[0-5]\d)?\b", "14 h 45": r"\b(?:à|dès|vers)\s(?:[01]?\d|2[0-3])\sh(?:\s[0-5]\d)?\b"}
DUREES = {"min": r"\d\s?min\b(?!u)", "mins": r"\d\s?mins\b", "minutes": r"\d\sminutes?\b", "m": r"\b\d+\s?m\b(?!\w)"}
SIGNES = {"points de suspension": {"…": "…", "...": r"(?<!\.)\.\.\.(?!\.)"}, "apostrophes": {"’": r"(?<=\w)’(?=\w)", "'": r"(?<=\w)'(?=\w)"}}


def une(chemin, lieu, adresse, dossier, langue, casse):
    fiche = Fiche(chemin)
    f = interface.Fenetre(interface.navigateur_du_processus(fiche.moteur), fiche, adresse, lieu, interface.taille_dite(fiche, next(iter(fiche.formes)), lieu), None, js=casse, reglage=langue)
    image = comparer.prise(f, dossier)["image"]
    r = {**f.page.evaluate(RELEVER), "image": image}
    f.page.close()
    return r


class Tas:
    """The ways of the same thing: {way: [(scene, example, place)]}."""
    def __init__(self):
        self.l = collections.defaultdict(lambda: collections.defaultdict(list))

    def mettre(self, cle, facon, lieu, exemple, ou):
        if not any(x[0] == lieu and x[1] == exemple for x in self.l[cle][facon]):
            self.l[cle][facon].append((lieu, exemple, ou))

    def doubles(self):
        return {c: dict(sorted(f.items(), key=lambda x: -len(x[1]))) for c, f in self.l.items() if len(f) > 1}


# How a date's words are said in the output. The kinds on the left also make up the refs that manifests write in "voulues": they
# stay as they are.
FACONS_DE_DATE = {"mois entier": "month in full", "mois abrégé": "month abbreviated", "jour entier": "weekday in full", "jour abrégé": "weekday abbreviated"}


def dates(t, mots, annee):
    """The dates of a text: [(what they say, how, the piece)]. The year isn't one of its ways when it isn't the current year."""
    if not mots:
        return
    m = "|".join(re.escape(x) for x in sorted(mots, key=len, reverse=True))
    for x in re.finditer(rf"(?<!\w)(?:(?:{m})(?!\w)|(?<![\d:/.,])\d{{1,4}}(?:er|st|nd|rd|th)?(?![\w:/%]))(?:[ ,.]{{1,2}}(?:(?:{m})(?!\w)|\d{{1,4}}(?:er|st|nd|rd|th)?(?![\w:/%])))*", t, re.I):
        parts, forme = set(), []
        for y in re.findall(r"\w+[^\W\d]*|[,.]", x[0]):
            g = mots.get(y.lower()) or mots.get(y.lower() + ".")
            if g:
                parts.add(g.split()[0]); forme.append(FACONS_DE_DATE[g])
            elif re.fullmatch(r"(19|20)\d\d", y):
                forme.append("year" if int(y) == annee else "other year")
            elif re.match(r"\d", y):
                parts.add("quantième"); forme.append("1" if y.isdigit() else "1er")
            elif y == ",":
                forme.append(",")
        # "24" alone is a number, "May" or "Saturday" alone in a sentence are words.
        if "other year" in forme or not ("mois" in parts and ("quantième" in parts or "year" in forme or x[0] == t)):
            continue
        # "1 er" only means the first of the month: it isn't another way.
        yield " ".join(sorted(parts)), " ".join(forme).replace("1er", "1").replace(" ,", ","), x[0]


def donnees(v):
    """Every text of a recording."""
    if isinstance(v, str):
        yield " ".join(v.split())
    elif isinstance(v, (list, dict)):
        for x in v.values() if isinstance(v, dict) else v:
            yield from donnees(x)


class Donnees:
    def __init__(self, releve):
        self.textes = set(donnees(releve))
        self.tout = "\n".join(self.textes)

    def bloc(self, t):
        """Does this block come from the core? A time or a short word may be there by chance."""
        return len(t) >= 8 and bool(re.search(r"[^\W\d]{3}", t)) and t in self.tout

    def autour(self, t, x):
        """The word this sign falls in."""
        a, b = t.rfind(" ", 0, x.start()) + 1, t.find(" ", x.end())
        return t[a:b if b >= 0 else len(t)] in self.tout


def ecrites(vus, D):
    tas = Tas()
    for lieu, r in vus.items():
        for b in r["textes"]:
            t = b["t"]
            if D.bloc(t):
                continue
            for nom, q in HEURES.items():
                if x := re.search(q, t, re.I):
                    tas.mettre("heures", nom, lieu, extrait(t, x), b["ou"])
            for nom, q in DUREES.items():
                if x := re.search(q, t):
                    tas.mettre("durées", nom, lieu, extrait(t, x), b["ou"])
            for signe, fs in SIGNES.items():
                for nom, q in fs.items():
                    if x := next((x for x in re.finditer(q, t) if not D.autour(t, x)), None):
                        tas.mettre(signe, nom, lieu, extrait(t, x), b["ou"])
            for dit, forme, x in dates(t, r["mots"], r["annee"]):
                # A heading and a sentence don't write a date for the same purpose.
                tas.mettre("dates en titre" if b["titre"] else "dates", (dit, forme), lieu, x, b["ou"])
            if b["libelle"] and len(t) <= 60 and re.search(r"[^\W\d]", t):
                tas.mettre("majuscules : " + t.lower(), t, lieu, t, b["ou"])
    # Dates are compared by what they say: "Oct 23" and "October" don't say the same thing.
    for cle in ("dates", "dates en titre"):
        if cle in tas.l:
            for (dit, forme), ou in tas.l.pop(cle).items():
                tas.l[f"{cle} ({dit})"][forme] += ou
    for cle, facons in tas.doubles().items():
        yield cle, "written", facons


def extrait(t, x):
    a, b = max(0, x.start() - 24), min(len(t), x.end() + 16)
    return ("…" if a else "") + t[a:b].strip() + ("…" if b < len(t) else "")


def px(v):
    return float(v[:-2]) if re.fullmatch(r"[\d.]+px", v) else None


def proches(a, b):
    """Two drawings that differ by a single trait; a size, only by a hair."""
    d = [k for k in a if a[k] != b[k]]
    return len(d) == 1 and (d[0] != "corps" or abs(px(a["corps"]) - px(b["corps"])) <= PRESQUE) and d[0]


def dessinees(vus, D):
    # A control, from one scene to another. In the same scene, two buttons of the same name are often two different roles.
    noms = collections.defaultdict(lambda: collections.defaultdict(list))
    mesures = collections.defaultdict(lambda: collections.defaultdict(list))
    titres, bords = collections.defaultdict(list), collections.defaultdict(lambda: collections.defaultdict(list))
    for lieu, r in vus.items():
        for c in r["commandes"]:
            if c["nom"] and c["nom"] not in D.textes:
                noms[c["nom"], c["role"], c["etat"]][json.dumps(c["dessin"])].append((lieu, c["nom"], c["ou"]))
            if c["ecrit"] and c["dessin"]["fond"] != "rgba(0, 0, 0, 0)":
                for m in ("rayon", "hauteur"):
                    if px(c["dessin"][m]) is not None:
                        mesures[m, c["role"]][px(c["dessin"][m])].append((lieu, c["nom"], c["ou"]))
        for t in r["titres"]:
            titres[json.dumps(t["dessin"])].append((lieu, t["nom"], t["ou"]))
        for genre, l in (("onglets", r["onglets"][:1]), *((f"titres de {d['corps']}, graisse {d['graisse']}", [t]) for t in r["titres"] for d in [t["dessin"]])):
            for x in l:
                bords[genre][x["ou"][0]].append((lieu, x["nom"], x["ou"]))
    for (nom, role, _), d in noms.items():
        par_lieu = collections.Counter(l for f in d.values() for l in {x[0] for x in f})
        if len(d) < 2 or max(par_lieu.values()) > 1:
            continue
        dessins = [json.loads(x) for x in d]
        traits = [k for k in dessins[0] if len({x[k] for x in dessins}) > 1]
        yield f"commande : {nom}", "drawn", {", ".join(f"{k} {json.loads(x)[k]}" for k in traits): ou for x, ou in sorted(d.items(), key=lambda y: -len(y[1]))}
    ordre = sorted(titres, key=lambda t: -len(titres[t]))
    for i, a in enumerate(ordre):
        for b in ordre[i + 1:]:
            if trait := proches(json.loads(a), json.loads(b)):
                A, B = json.loads(a), json.loads(b)
                yield f"titres : {trait} {A[trait]} et {B[trait]}, {', '.join(A[k] for k in A if k != trait)}", "drawn", {f"{trait} {A[trait]}": titres[a], f"{trait} {B[trait]}": titres[b]}
    for (m, role), vs in mesures.items():
        for v, ou in sorted(vs.items()):
            pres = [w for w in vs if 0 < abs(w - v) <= PRESQUE and len(vs[w]) >= USAGE * len(ou)]
            if pres:
                w = max(pres, key=lambda w: len(vs[w]))
                yield f"{m} : {role}, {v:g} px pour {w:g}", "drawn", {f"{m} {w:g} px": vs[w], f"{m} {v:g} px": ou}
    for genre, xs in bords.items():
        # The most frequent alignment, and those that narrowly miss it, in scenes other than its own.
        w = max(xs, key=lambda x: (len(xs[x]), -x))
        pres = [x for x in sorted(xs) if 0 < abs(w - x) <= DECALAGE and not {o[0] for o in xs[x]} & {o[0] for o in xs[w]}]
        if pres:
            yield f"bord gauche : {genre}", "drawn", {f"at {x:g} px": xs[x] for x in [w, *pres]}


def cote_a_cote(titre, facons, vus, dossier, vers):
    """One piece of screen per way, the thing circled."""
    p = interface.navigateur_du_processus().new_page(viewport={"width": 1240, "height": 100})
    page = vers + ".html"
    L, H, corps = 580, 150, ""
    for facon, ou in list(facons.items())[:FACONS]:
        lieu, exemple, (x, y, l, h) = ou[0]
        vl, vh = vus[lieu]["vue"]
        a, b = min(max(0, x - 60), max(0, vl - L)), min(max(0, y + h / 2 - H / 2), max(0, vh - H))
        corps += f"""<figure><div style="position:relative;overflow:hidden;width:{L}px;height:{H}px;background:url('{os.path.join(dossier, vus[lieu]['image'])}') -{a}px -{b}px / {vl}px auto">
<i style="position:absolute;left:{x - a - 4}px;top:{y - b - 4}px;width:{min(l, L) + 4}px;height:{h + 4}px;border:2px solid #e5007d;border-radius:4px"></i></div><figcaption>{html.escape(facon)} <span>{html.escape(lieu)}, {len(ou)} times</span></figcaption></figure>"""
    try:
        with open(page, "w", encoding="utf-8") as d:
            d.write(f"<meta charset=utf-8><style>body{{margin:20px;font:15px system-ui,sans-serif;background:#d9dce1;color:#1f2328}}h1{{font-size:18px;margin:0 0 14px}}main{{display:grid;grid-template-columns:{L}px {L}px;gap:20px}}figure{{margin:0}}figcaption{{padding-top:6px;font-weight:600}}span{{font-weight:400}}</style><h1>{html.escape(titre)}</h1><main>{corps}</main>")
        p.goto("file://" + interface.quote(page))
        p.screenshot(path=vers, full_page=True)
    finally:
        p.close()
        os.remove(page)


def chercher(fils, f, chemin, adresse, dossier, lieux, casse=None):
    """[(ref, kind, ways, language of the views)], and the views per language. The same inconsistency in two languages is reported once."""
    langues = [{p: v} for p, vs in f.declares.items() if vs for v, m in vs.items() if "language" in m] or [{}]
    travaux = {(k, l): fils.submit(une, chemin, l, adresse, dossier, g, "" if not casse else casse[l == lieux[-1]]) for k, g in enumerate(langues) for l in lieux}
    vues = [{l: travaux[k, l].result() for l in lieux} for k in range(len(langues))]
    D, trouves, dites = Donnees(f.releve_lu()), [], set()
    for k, v in enumerate(vues):
        for c, g, fa in ecrites(v, D):
            memes = (c, frozenset(" ".join(sorted(x.split())) for x in fa))
            if memes not in dites:
                dites.add(memes)
                trouves.append((f"{c}, {next(iter(langues[k].values()))}" if k else c, g, fa, k))
    return trouves + [(c, g, fa, 0) for c, g, fa in dessinees(vues[0], D)], vues


# A thing placed everywhere, and differently in the last scene: [everywhere, in the last scene], and the ref where it must be caught.
POSE = "addEventListener('load', () => { const d = document.body.appendChild(document.createElement('div')); d.style.cssText = 'position:fixed;left:40px;top:40px;z-index:2147483647;background:#fff'; d.innerHTML = `«POSE»`; });"
B, T = "<button style='all:revert;font:600 13px sans-serif;color:%s;background:#eee;border:0;border-radius:6px;height:30px'>%s</button>", "<h2 style='all:revert;margin:0 0 0 %s;font:700 31px sans-serif;color:%s'>broken</h2>"
# A month in the page's language, abbreviated then in full.
MOIS = "<p>23 ${new Intl.DateTimeFormat(document.documentElement.lang || navigator.language, { month: '%s' }).format(Date.UTC(2024, 0, 15))}</p>"
EPREUVES = {"heures": ("<p>broken 14:45</p>", "<p>broken 2:45 PM</p>", "heures"), "dates": (MOIS % "short", MOIS % "long", "dates"), "durées": ("<p>broken 3 min</p>", "<p>broken 3 minutes</p>", "durées"),
            "signes": ("<p>broken…</p>", "<p>broken...</p>", "points de suspension"), "majuscules": (B % ("#111", "Broken plain"), B % ("#111", "Broken Plain"), "majuscules : broken plain"),
            "commande": (B % ("#111", "broken"), B % ("#c00", "broken"), "commande : broken"), "titres": (T % ("0", "#111"), T % ("0", "#777"), "titres : couleur"), "bord gauche": (T % ("0", "#111"), T % ("7px", "#111"), "bord gauche : titres de 31px")}


def main():
    f, mots, opt = options(__doc__)
    val = lambda nom, sinon=None: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{nom}=")), sinon)
    if x := [o for o in opt if o != "--mutate" and not re.match(r"--(report|parallel)=.", o)]:
        sys.exit(f"✗ unknown option, or without a value: {', '.join(x)}")
    lieux = list(f.releve_lu()["scenes"])
    if x := [l for l in mots if l not in lieux]:
        sys.exit(f"✗ not a scene of the recording: {', '.join(x)}. Scenes: {', '.join(lieux)}")
    lieux = [l for l in lieux if not mots or l in mots]
    navigateur.assurer()
    navigateur.assurer(f.moteur)
    rapport = os.path.abspath(val("report", os.path.join(tempfile.gettempdir(), "duppel-incoherences-" + hashlib.sha256(f.chemin.encode()).hexdigest()[:12])))
    os.makedirs(rapport, mode=0o700, exist_ok=True)
    for x in os.listdir(rapport):
        if re.fullmatch(r"incoherence-\d+\.png", x):
            os.remove(os.path.join(rapport, x))
    n = int(val("parallel", 2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2))
    debut, s = time.monotonic(), interface.serveur(f)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    adresse = f"http://127.0.0.1:{s.server_address[1]}"
    with tempfile.TemporaryDirectory(prefix="duppel-incoherences-") as dossier, ProcessPoolExecutor(n, multiprocessing.get_context("spawn")) as fils:
        if "--mutate" in opt:
            if len(lieux) < 2:
                sys.exit("✗ the mutation run needs two scenes")
            mal = 0
            for nom, (partout, la, repere) in EPREUVES.items():
                poses = [POSE.replace("«POSE»", x) for x in (partout, la)]
                vu = any(c.startswith(repere) and sum(any("broken" in x[1].lower() or nom == "dates" and x[1].lower().startswith("23 ja") for x in ou) for ou in fa.values()) > 1 for c, _, fa, _ in chercher(fils, f, f.chemin, adresse, dossier, [lieux[0], lieux[-1]], poses)[0])
                mal += not vu
                print(f"{'✓' if vu else '✗'} {nom}: the inconsistency planted on purpose is {'caught' if vu else 'missed'}", flush=True)
            sys.exit(1 if mal else 0)
        trouves, vues = chercher(fils, f, f.chemin, adresse, dossier, lieux)
        tues = [t for t in trouves if t[0] in f.voulues]
        trouves = [t for t in trouves if t[0] not in f.voulues]
        images = [fils.submit(cote_a_cote, c, fa, vues[k], dossier, os.path.join(rapport, f"incoherence-{i}.png")) for i, (c, _, fa, k) in enumerate(trouves[:IMAGES], 1)]
        for x in images:
            x.result()
    for i, (c, genre, facons, _) in enumerate(trouves, 1):
        print(f"I{i} {genre} [{c}]")
        for facon, ou in facons.items():
            la = list(dict.fromkeys(x[0] for x in ou))
            print(f"     {facon}: {len(ou)} times, \"{ou[0][1]}\" ({', '.join(la[:4])}{f' and {len(la) - 4} more' if len(la) > 4 else ''})")
        if i <= IMAGES:
            print(f"     image {os.path.join(rapport, f'incoherence-{i}.png')}")
    if x := [v for v in f.voulues if v not in {t[0] for t in tues}] if not mots else []:
        print(f"  intended in the manifest, and no longer there: {', '.join(x)}")
    print(f"{len(lieux)} scenes, {len(vues)} language(s), {len(trouves)} inconsistenc{'y' if len(trouves) == 1 else 'ies'} to judge, {len(tues)} intended, {time.monotonic() - debut:.0f} s")
    if trouves:
        print("→ to judge one by one: a fault gets fixed; an intended difference is declared in the manifest (voulues), with its reason")
    sys.exit(1 if trouves else 0)


if __name__ == "__main__":
    main()
