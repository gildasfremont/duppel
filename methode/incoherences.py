#!/usr/bin/env python3
"""Une même chose, écrite ou dessinée de deux façons dans l'interface. Sans Mac, sans rien connaître de l'application.

    python3 methode/incoherences.py <app.json> [lieux…]     tous les lieux du relevé, ou ceux-là
    python3 methode/incoherences.py <app.json> --epreuve    une incohérence posée exprès par genre : chacune doit se voir
    … --rapport=<dossier>                                   où écrire les images ; sans, le dossier temporaire du poste
    … --a-la-fois=<n>                                       combien de fenêtres en même temps

  écrit, dans chaque langue de la fiche : les heures (2:45 PM, 14:45, 14 h 45), les dates (Oct 23, October 23 ; l'année en cours
      dite ici et tue là), les durées (3 min, 3 minutes), les signes (… et ..., ’ et '), les majuscules d'un même libellé ;
  dessiné, dans la première forme de la fiche : une commande de même nom et de même état qui change d'aspect d'un lieu à l'autre,
      des titres semblables à un trait près (la couleur, la graisse, un corps voisin), un rayon ou une hauteur de bouton presque
      égal à celui de tous les autres, des titres ou des onglets presque alignés d'un lieu à l'autre.

Un texte que le cœur a donné (un nom, un titre, une note : il est au relevé) appartient aux données, et ne se juge pas.
L'outil rapproche, la session juge : une différence peut être voulue. Elle se déclare alors dans la fiche, avec sa raison, et ne
revient plus : "voulues": {"<repère>": "<raison>"}. Le repère est entre crochets.
Code de retour : 0 si rien n'est à juger, 1 sinon."""
import collections, hashlib, html, json, multiprocessing, os, re, sys, tempfile, threading, time
from concurrent.futures import ProcessPoolExecutor

import comparer, interface, navigateur
from fiche import Fiche, options

# Deux mesures séparées d'autant de pixels au plus se voulaient sans doute égales ; au-delà, elles diffèrent exprès.
PRESQUE = 1
# De même pour deux blocs du même genre, d'un lieu à l'autre : une marge oubliée se tient dans cet écart.
DECALAGE = 16
# Une mesure est l'usage quand elle sert au moins tant de fois plus que sa voisine.
USAGE = 3
# Combien d'incohérences ont leur image, et combien de façons une image montre.
IMAGES, FACONS = 12, 4

RELEVER = r"""() => {
  const css = (e) => e.ownerDocument.defaultView.getComputedStyle(e), docs = [document], textes = [], blocs = new Set();
  for (let k = 0; k < docs.length; k++) for (const f of docs[k].querySelectorAll('iframe, frame')) { try { if (f.contentDocument?.body) docs.push(f.contentDocument); } catch (x) { /* une autre origine */ } }
  const place = (e) => {
    const r = e.getBoundingClientRect(); let x = r.left, y = r.top;
    for (let f = e.ownerDocument.defaultView.frameElement; f; f = f.ownerDocument.defaultView.frameElement) { const b = f.getBoundingClientRect(); x += b.left + f.clientLeft; y += b.top + f.clientTop; }
    return [x, y, r.width, r.height].map((v) => Math.round(v * 2) / 2);
  };
  // Se voit-il vraiment ? Ni effacé, ni couvert, ni hors de la fenêtre : on regarde ce qui est dessiné à sa place.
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
      if (!(p in mots)) mots[p] = (quoi === 'month' ? 'mois' : 'jour') + (forme === 'long' ? ' entier' : ' abrégé'); } catch (x) { /* une langue mal dite */ }
  }
  return { textes, commandes, titres, onglets, mots, annee: new Date().getFullYear(), vue: [innerWidth, innerHeight] };
}"""

HEURES = {"14:45": r"(?<![\d:])(?:[01]?\d|2[0-3]):[0-5]\d(?![\d:])(?!\s?[ap]\.?m\b)", "2:45 PM": r"(?<![\d:])1?\d(?::[0-5]\d)?\s?[ap]\.?m\b", 
          # « 1 h 30 » est aussi une durée : une heure ainsi écrite se reconnaît au mot qui la précède.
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
    """Les façons d'une même chose : {façon: [(lieu, exemple, place)]}."""
    def __init__(self):
        self.l = collections.defaultdict(lambda: collections.defaultdict(list))

    def mettre(self, cle, facon, lieu, exemple, ou):
        if not any(x[0] == lieu and x[1] == exemple for x in self.l[cle][facon]):
            self.l[cle][facon].append((lieu, exemple, ou))

    def doubles(self):
        return {c: dict(sorted(f.items(), key=lambda x: -len(x[1]))) for c, f in self.l.items() if len(f) > 1}


def dates(t, mots, annee):
    """Les dates d'un texte : [(ce qu'elles disent, comment, le morceau)]. L'année n'en est pas une façon quand ce n'est pas l'année en cours."""
    if not mots:
        return
    m = "|".join(re.escape(x) for x in sorted(mots, key=len, reverse=True))
    for x in re.finditer(rf"(?<!\w)(?:(?:{m})(?!\w)|(?<![\d:/.,])\d{{1,4}}(?:er|st|nd|rd|th)?(?![\w:/%]))(?:[ ,.]{{1,2}}(?:(?:{m})(?!\w)|\d{{1,4}}(?:er|st|nd|rd|th)?(?![\w:/%])))*", t, re.I):
        parts, forme = set(), []
        for y in re.findall(r"\w+[^\W\d]*|[,.]", x[0]):
            g = mots.get(y.lower()) or mots.get(y.lower() + ".")
            if g:
                parts.add(g.split()[0]); forme.append(g)
            elif re.fullmatch(r"(19|20)\d\d", y):
                forme.append("année" if int(y) == annee else "autre année")
            elif re.match(r"\d", y):
                parts.add("quantième"); forme.append("1" if y.isdigit() else "1er")
            elif y == ",":
                forme.append(",")
        # « 24 » seul est un nombre, « mai » ou « samedi » seuls dans une phrase sont des mots.
        if "autre année" in forme or not ("mois" in parts and ("quantième" in parts or "année" in forme or x[0] == t)):
            continue
        # « 1 er » ne vaut que le premier du mois : ce n'est pas une autre façon.
        yield " ".join(sorted(parts)), " ".join(forme).replace("1er", "1").replace(" ,", ","), x[0]


def donnees(v):
    """Tous les textes d'un relevé."""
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
        """Ce bloc vient-il du cœur ? Une heure ou un mot court peut y être par hasard."""
        return len(t) >= 8 and bool(re.search(r"[^\W\d]{3}", t)) and t in self.tout

    def autour(self, t, x):
        """Le mot où tombe ce signe."""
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
                # Un titre et une phrase n'écrivent pas une date pour le même usage.
                tas.mettre("dates en titre" if b["titre"] else "dates", (dit, forme), lieu, x, b["ou"])
            if b["libelle"] and len(t) <= 60 and re.search(r"[^\W\d]", t):
                tas.mettre("majuscules : " + t.lower(), t, lieu, t, b["ou"])
    # Les dates se comparent à ce qu'elles disent : « 23 oct. » et « octobre » ne disent pas la même chose.
    for cle in ("dates", "dates en titre"):
        if cle in tas.l:
            for (dit, forme), ou in tas.l.pop(cle).items():
                tas.l[f"{cle} ({dit})"][forme] += ou
    for cle, facons in tas.doubles().items():
        yield cle, "écrit", facons


def extrait(t, x):
    a, b = max(0, x.start() - 24), min(len(t), x.end() + 16)
    return ("…" if a else "") + t[a:b].strip() + ("…" if b < len(t) else "")


def px(v):
    return float(v[:-2]) if re.fullmatch(r"[\d.]+px", v) else None


def proches(a, b):
    """Deux dessins qui ne diffèrent que d'un trait ; un corps, seulement d'un cheveu."""
    d = [k for k in a if a[k] != b[k]]
    return len(d) == 1 and (d[0] != "corps" or abs(px(a["corps"]) - px(b["corps"])) <= PRESQUE) and d[0]


def dessinees(vus, D):
    # Une commande, d'un lieu à l'autre. Dans un même lieu, deux boutons de même nom sont souvent deux rôles différents.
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
        yield f"commande : {nom}", "dessiné", {", ".join(f"{k} {json.loads(x)[k]}" for k in traits): ou for x, ou in sorted(d.items(), key=lambda y: -len(y[1]))}
    ordre = sorted(titres, key=lambda t: -len(titres[t]))
    for i, a in enumerate(ordre):
        for b in ordre[i + 1:]:
            if trait := proches(json.loads(a), json.loads(b)):
                A, B = json.loads(a), json.loads(b)
                yield f"titres : {trait} {A[trait]} et {B[trait]}, {', '.join(A[k] for k in A if k != trait)}", "dessiné", {f"{trait} {A[trait]}": titres[a], f"{trait} {B[trait]}": titres[b]}
    for (m, role), vs in mesures.items():
        for v, ou in sorted(vs.items()):
            pres = [w for w in vs if 0 < abs(w - v) <= PRESQUE and len(vs[w]) >= USAGE * len(ou)]
            if pres:
                w = max(pres, key=lambda w: len(vs[w]))
                yield f"{m} : {role}, {v:g} px pour {w:g}", "dessiné", {f"{m} {w:g} px": vs[w], f"{m} {v:g} px": ou}
    for genre, xs in bords.items():
        # L'alignement le plus fréquent, et ceux qui le manquent de peu, dans d'autres lieux que les siens.
        w = max(xs, key=lambda x: (len(xs[x]), -x))
        pres = [x for x in sorted(xs) if 0 < abs(w - x) <= DECALAGE and not {o[0] for o in xs[x]} & {o[0] for o in xs[w]}]
        if pres:
            yield f"bord gauche : {genre}", "dessiné", {f"à {x:g} px": xs[x] for x in [w, *pres]}


def cote_a_cote(titre, facons, vus, dossier, vers):
    """Un morceau d'écran par façon, la chose cerclée."""
    p = interface.navigateur_du_processus().new_page(viewport={"width": 1240, "height": 100})
    page = vers + ".html"
    L, H, corps = 580, 150, ""
    for facon, ou in list(facons.items())[:FACONS]:
        lieu, exemple, (x, y, l, h) = ou[0]
        vl, vh = vus[lieu]["vue"]
        a, b = min(max(0, x - 60), max(0, vl - L)), min(max(0, y + h / 2 - H / 2), max(0, vh - H))
        corps += f"""<figure><div style="position:relative;overflow:hidden;width:{L}px;height:{H}px;background:url('{os.path.join(dossier, vus[lieu]['image'])}') -{a}px -{b}px / {vl}px auto">
<i style="position:absolute;left:{x - a - 4}px;top:{y - b - 4}px;width:{min(l, L) + 4}px;height:{h + 4}px;border:2px solid #e5007d;border-radius:4px"></i></div><figcaption>{html.escape(facon)} <span>{html.escape(lieu)}, {len(ou)} fois</span></figcaption></figure>"""
    try:
        with open(page, "w", encoding="utf-8") as d:
            d.write(f"<meta charset=utf-8><style>body{{margin:20px;font:15px system-ui,sans-serif;background:#d9dce1;color:#1f2328}}h1{{font-size:18px;margin:0 0 14px}}main{{display:grid;grid-template-columns:{L}px {L}px;gap:20px}}figure{{margin:0}}figcaption{{padding-top:6px;font-weight:600}}span{{font-weight:400}}</style><h1>{html.escape(titre)}</h1><main>{corps}</main>")
        p.goto("file://" + interface.quote(page))
        p.screenshot(path=vers, full_page=True)
    finally:
        p.close()
        os.remove(page)


def chercher(fils, f, chemin, adresse, dossier, lieux, casse=None):
    """[(repère, genre, façons, langue des vues)], et les vues par langue. Une même incohérence dans deux langues se dit une fois."""
    langues = [{p: v} for p, vs in f.declares.items() if vs for v, m in vs.items() if "langue" in m] or [{}]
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


# Une chose posée partout, et autrement dans le dernier lieu : [partout, dans le dernier lieu], et le repère où elle doit se voir.
POSE = "addEventListener('load', () => { const d = document.body.appendChild(document.createElement('div')); d.style.cssText = 'position:fixed;left:40px;top:40px;z-index:2147483647;background:#fff'; d.innerHTML = `«POSE»`; });"
B, T = "<button style='all:revert;font:600 13px sans-serif;color:%s;background:#eee;border:0;border-radius:6px;height:30px'>%s</button>", "<h2 style='all:revert;margin:0 0 0 %s;font:700 31px sans-serif;color:%s'>casse</h2>"
# Un mois dans la langue de la page, abrégé puis entier.
MOIS = "<p>23 ${new Intl.DateTimeFormat(document.documentElement.lang || navigator.language, { month: '%s' }).format(Date.UTC(2024, 0, 15))}</p>"
EPREUVES = {"heures": ("<p>casse 14:45</p>", "<p>casse 2:45 PM</p>", "heures"), "dates": (MOIS % "short", MOIS % "long", "dates"), "durées": ("<p>casse 3 min</p>", "<p>casse 3 minutes</p>", "durées"),
            "signes": ("<p>casse…</p>", "<p>casse...</p>", "points de suspension"), "majuscules": (B % ("#111", "Casse nette"), B % ("#111", "Casse Nette"), "majuscules : casse nette"),
            "commande": (B % ("#111", "casse"), B % ("#c00", "casse"), "commande : casse"), "titres": (T % ("0", "#111"), T % ("0", "#777"), "titres : couleur"), "bord gauche": (T % ("0", "#111"), T % ("7px", "#111"), "bord gauche : titres de 31px")}


def main():
    f, mots, opt = options(__doc__)
    val = lambda nom, sinon=None: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{nom}=")), sinon)
    if x := [o for o in opt if o != "--epreuve" and not re.match(r"--(rapport|a-la-fois)=.", o)]:
        sys.exit(f"✗ option inconnue ou sans valeur : {', '.join(x)}")
    lieux = list(f.releve_lu()["lieux"])
    if x := [l for l in mots if l not in lieux]:
        sys.exit(f"✗ pas un lieu du relevé : {', '.join(x)}. Lieux : {', '.join(lieux)}")
    lieux = [l for l in lieux if not mots or l in mots]
    navigateur.assurer()
    navigateur.assurer(f.moteur)
    rapport = os.path.abspath(val("rapport", os.path.join(tempfile.gettempdir(), "duppel-incoherences-" + hashlib.sha256(f.chemin.encode()).hexdigest()[:12])))
    os.makedirs(rapport, mode=0o700, exist_ok=True)
    for x in os.listdir(rapport):
        if re.fullmatch(r"incoherence-\d+\.png", x):
            os.remove(os.path.join(rapport, x))
    n = int(val("a-la-fois", 2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2))
    debut, s = time.monotonic(), interface.serveur(f)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    adresse = f"http://127.0.0.1:{s.server_address[1]}"
    with tempfile.TemporaryDirectory(prefix="duppel-incoherences-") as dossier, ProcessPoolExecutor(n, multiprocessing.get_context("spawn")) as fils:
        if "--epreuve" in opt:
            if len(lieux) < 2:
                sys.exit("✗ l'épreuve demande deux lieux")
            mal = 0
            for nom, (partout, la, repere) in EPREUVES.items():
                poses = [POSE.replace("«POSE»", x) for x in (partout, la)]
                vu = any(c.startswith(repere) and sum(any("casse" in x[1].lower() or nom == "dates" and x[1].lower().startswith("23 ja") for x in ou) for ou in fa.values()) > 1 for c, _, fa, _ in chercher(fils, f, f.chemin, adresse, dossier, [lieux[0], lieux[-1]], poses)[0])
                mal += not vu
                print(f"{'✓' if vu else '✗'} {nom} : l'incohérence posée exprès est {'vue' if vu else 'passée sans être vue'}", flush=True)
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
            print(f"     {facon} : {len(ou)} fois, « {ou[0][1]} » ({', '.join(la[:4])}{f' et {len(la) - 4} autres' if len(la) > 4 else ''})")
        if i <= IMAGES:
            print(f"     image {os.path.join(rapport, f'incoherence-{i}.png')}")
    if x := [v for v in f.voulues if v not in {t[0] for t in tues}] if not mots else []:
        print(f"  voulues dans la fiche, et plus là : {', '.join(x)}")
    print(f"{len(lieux)} lieux, {len(vues)} langue(s), {len(trouves)} incohérence(s) à juger, {len(tues)} voulue(s), {time.monotonic() - debut:.0f} s")
    if trouves:
        print("→ à juger une par une : une faute se corrige ; une différence voulue se déclare dans la fiche (voulues), avec sa raison")
    sys.exit(1 if trouves else 0)


if __name__ == "__main__":
    main()
