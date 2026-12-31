#!/usr/bin/env python3
"""Before and after a change: what the interface shows and what it asks of the Mac, compared screen by screen, then click by
click. No Mac needed, without knowing anything about the app. Whoever makes the change first says whether a difference is expected.

    python3 methode/compare.py <app.json> --expect=none                            nothing should change: the tool decides alone
    python3 methode/compare.py <app.json> --expect=change                          a change is intended: the tool shows it, the session judges
    python3 methode/compare.py <app.json> --expect=change --where=<scene>,<scene>  intended there only: elsewhere, it is a fault
    python3 methode/compare.py <app.json> --mutate                                 one difference planted on purpose per kind: each one must be caught
    … <scene> <scene>                                                               these scenes only
    … --quick                                                                       the screens only, without the clicks
    … --before=<commit, branch, or another copy's app.json>                         without, the last commit
    … --report=<folder>                                                             where to write the before | after images
    … --parallel=<n>                                                                how many windows at the same time

Three things are compared: words and controls (appeared, gone, renamed, moved, their state), the look to the pixel, and the
effect of each click (the requests to the Mac, then the screen obtained). A screen that differs is taken a second time: if it
doesn't look like itself from one take to the next, it is called unstable, and doesn't count as a difference.

A version's takes are kept in the machine's temporary folder: as long as the before doesn't change, only the after is replayed.

Exit code: 0 if the expectation is met, 1 otherwise."""
import base64, collections, hashlib, importlib.metadata, io, json, multiprocessing, os, platform, shutil, subprocess, sys, tarfile, tempfile, threading, time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import interface, materials as matieres, browser as navigateur, font as police
from manifest import Fiche, lu, manifest_renamed, options, simulations_renamed

ICI = os.path.dirname(os.path.abspath(__file__))
# How many versions keep their takes on the machine; the oldest goes.
VERSIONS_GARDEES = 10
# How many differences get their before | after image; the following ones are told in words.
IMAGES = 8
# In how many scenes the same control (same place, same name) is replayed: the sidebar is the same everywhere.
PAR_COMMANDE = 2
# The time given, in seconds, to a click from which nothing is expected: a choice already made, a field already being typed in.
PATIENCE_LIBRE = 0.3
PRISES = os.path.join(tempfile.gettempdir(), f"duppel-prises-{os.getuid()}")

# The mutation run: what is planted in the after, and the kind of difference that must be caught. Nothing in it knows the interface.
BOUTON = "addEventListener('load', () => { const b = document.createElement('button'); b.textContent = 'broken'; b.style.cssText = 'position:fixed;right:0;bottom:0;z-index:2147483647'; b.onclick = () => FAUX_MAC.recevoir({ geste: 'faire', action: 'ACTION', args: {}, num: 987654 }); document.body.append(b); });"
EPREUVES = {
    "nothing": ("", "", None),
    "words": ("", "addEventListener('load', () => { const b = document.createElement('p'); b.textContent = 'broken'; b.style.cssText = 'position:fixed;left:50%;top:50%'; document.body.append(b); });", "mots"),
    "look": ("", "addEventListener('load', () => { const s = document.createElement('style'); s.textContent = '* { color: #7a1fa2 !important }'; document.head.append(s); });", "aspect"),
    "request": (BOUTON.replace("ACTION", "broken.one"), BOUTON.replace("ACTION", "broken.two"), "demande"),
    "unstable": ("", "addEventListener('load', () => { const b = document.createElement('p'); b.textContent = String(Math.random()); b.style.cssText = 'position:fixed;left:50%;top:50%'; document.body.append(b); });", "instable"),
}

# The areas that differ between two images, on a 16-pixel grid, neighbouring cells joined. And the image of both side by side.
IMAGE = r"""window.IMAGE = (() => {
  const lire = async (b) => createImageBitmap(await (await fetch('data:image/png;base64,' + b)).blob());
  const pixels = (i) => { const c = new OffscreenCanvas(i.width, i.height).getContext('2d'); c.drawImage(i, 0, 0); return c.getImageData(0, 0, i.width, i.height).data; };
  const zones = async (a, b) => {
    const [i, j] = [await lire(a), await lire(b)], P = 16, L = i.width, H = i.height;
    if (L !== j.width || H !== j.height) return [[0, 0, Math.max(L, j.width), Math.max(H, j.height)]];
    const p = new Uint32Array(pixels(i).buffer), q = new Uint32Array(pixels(j).buffer), l = Math.ceil(L / P), cases = new Set();
    for (let k = 0; k < p.length; k++) if (p[k] !== q[k]) cases.add(((k / L / P) | 0) * l + (((k % L) / P) | 0));
    const r = [];
    for (const c of cases) {
      cases.delete(c);
      const pile = [c]; let x0 = l, y0 = H, x1 = 0, y1 = 0;
      while (pile.length) {
        const d = pile.pop(), x = d % l, y = (d / l) | 0;
        x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
        for (let v = -2; v <= 2; v++) for (let u = -2; u <= 2; u++) { const n = (y + v) * l + x + u; if (x + u >= 0 && x + u < l && cases.delete(n)) pile.push(n); }
      }
      r.push([x0 * P, y0 * P, Math.min((x1 + 1) * P, L), Math.min((y1 + 1) * P, H)]);
    }
    return r;
  };
  const cote_a_cote = async (a, b, cadres) => {
    const i = await lire(a), j = await lire(b), M = 24, T = 44, c = new OffscreenCanvas(i.width + j.width + 3 * M, Math.max(i.height, j.height) + T + M), d = c.getContext('2d');
    d.fillStyle = '#d9dce1'; d.fillRect(0, 0, c.width, c.height); d.fillStyle = '#1f2328'; d.font = '600 20px system-ui, sans-serif';
    let x = M;
    for (const [nom, im] of [['Before', i], ['After', j]]) {
      d.fillText(nom, x, 30); d.drawImage(im, x, T);
      d.strokeStyle = '#e5007d'; d.lineWidth = 3;
      for (const [x0, y0, x1, y1] of cadres) d.strokeRect(x + x0 - 3, T + y0 - 3, x1 - x0 + 6, y1 - y0 + 6);
      x += im.width + M;
    }
    const t = new Uint8Array(await (await c.convertToBlob()).arrayBuffer());
    let s = ''; for (let k = 0; k < t.length; k += 32768) s += String.fromCharCode(...t.subarray(k, k + 32768));
    return btoa(s);
  };
  return { zones, cote_a_cote };
})();"""


# --- Takes: in a process, a window, and what it shows.

def prise(f, dossier, au_calme=False):
    """The screen, to the pixel and in words. The image is named after its content: two equal names, two equal images."""
    if not au_calme:
        f.page.evaluate("async () => { await document.fonts.ready; await ESSAI.calme(); }")
    image = matieres.photo(f.page, animations="disabled")
    nom = hashlib.sha256(image).hexdigest()[:24] + ".png"
    if not os.path.exists(la := os.path.join(dossier, nom)):
        with open(f"{la}.{os.getpid()}", "wb") as d:
            d.write(image)
        os.replace(d.name, la)
    erreurs, f.erreurs[:] = [["erreur", e[:120], "", 0, 0, 0, 0] for e in f.erreurs], []
    return {"image": nom, "mots": f.page.evaluate("ESSAI.inventaire()") + erreurs}


def ouvrir(travail, forme):
    chemin, lieu, adresse, dossier, casse = travail
    fiche = Fiche(chemin)
    return fiche, interface.Fenetre(interface.navigateur_du_processus(fiche.moteur), fiche, adresse, lieu, interface.taille_dite(fiche, forme, lieu), None, js=casse)


def au_repos(travail):
    """A scene in every window shape: a single opening, then the window changes size as on a Mac."""
    premiere = next(iter(Fiche(travail[0]).formes))
    fiche, f = ouvrir(travail, premiere)
    offerts = [b for b in f.offerts() if b["atteint"]]
    vus = dans_les_formes(fiche, f, fiche.formes, travail[3])
    f.page.close()
    return {"vus": vus, "offerts": offerts}


def dans_les_formes(fiche, f, formes, dossier):
    """One take per window shape, the window resized from one to the next."""
    vus, plein = {}, f.plein
    for forme in formes:
        d = interface.taille_dite(fiche, forme, f.lieu)
        f.page.set_viewport_size({"width": d["size"][0], "height": d["size"][1]})
        if (p := fiche.plein_ecran) and d.get("fullScreen", False) != plein:
            plein = not plein
            f.page.evaluate("([o, c, v]) => FAUX_MAC.poser(o, c, v)", [p["object"], p["field"], plein])
        vus[forme] = prise(f, dossier)
    return vus


def reperes(offerts):
    """A target's name from one version to the next: its kind, its name, its rank among its likes. Never its classes."""
    n, r = collections.Counter(), {}
    for b in offerts:
        balise, _, role = b["genre"].split(" > ")[-1].split("|")[:3]
        c = (role or balise.lower(), b["nom"])
        r[json.dumps([*c, n[c]], ensure_ascii=False)] = b
        n[c] += 1
    return r


def aux_clics(travail, lot):
    """A few clicks, each from the fresh scene, in the first window shape: the requests to the Mac, then the screen obtained."""
    fiche, f = ouvrir(travail, next(iter(Fiche(travail[0]).formes)))
    r, intacte = {}, True
    for nom in lot:
        if not intacte:
            f.neuve()
        b = reperes([x for x in f.offerts() if x["atteint"]]).get(nom)
        if not b or not (e := f.cliquer(b, PATIENCE_LIBRE)):
            r[nom], intacte = None, False
            continue
        demandes = [json.dumps({k: v for k, v in m.items() if k != "num"}, ensure_ascii=False, sort_keys=True) if isinstance(m, dict) else str(m) for m in e["partis"]]
        sorties, f.sorties[:] = [f"leaves the interface for {s}" for s in f.sorties], []
        r[nom] = {"demandes": demandes + sorties, **prise(f, travail[3], au_calme=True)}
        intacte = not e["partis"] and not e["change"] and not e["deplie"] and not sorties
    f.page.close()
    return r


_ATELIER = []


def atelier():
    if not _ATELIER:
        p = interface.navigateur_du_processus().new_page()
        p.add_script_tag(content=IMAGE)
        _ATELIER.append(p)
    return _ATELIER[0]


def en_texte(f):
    with open(f, "rb") as d:
        return base64.b64encode(d.read()).decode()


def zones(a, b):
    return atelier().evaluate("([a, b]) => IMAGE.zones(a, b)", [en_texte(a), en_texte(b)])


def cote_a_cote(a, b, cadres, vers):
    with open(vers, "wb") as d:
        d.write(base64.b64decode(atelier().evaluate("([a, b, c]) => IMAGE.cote_a_cote(a, b, c)", [en_texte(a), en_texte(b), cadres])))


# --- A version: its files, its server, its takes.

class Version:
    def __init__(self, chemin, casse=""):
        self.chemin, self.casse, self.fiche = chemin, casse, Fiche(chemin)
        self.releve = self.fiche.releve_lu()
        f, h = self.fiche, hashlib.sha256()
        # Everything a screen depends on: the interface, the fake Mac and its answers, the tools here, the browser.
        fichiers = [(os.path.relpath(os.path.join(d, x), f.interface), os.path.join(d, x)) for d, _, l in os.walk(f.interface) for x in l]
        fichiers += [("fiche", chemin), ("releve", f.releve), *([("regles", f.regles)] if f.regles else [])] + ([("lien", f.lien_traduction)] if f.lien_traduction else [])
        fichiers += [("simulations " + os.path.basename(x), x) for x in f.fichiers_simules()]
        if f.symboles and os.path.isdir(f.symboles["folder"]):
            fichiers += [("symbole " + x, os.path.join(f.symboles["folder"], x)) for x in os.listdir(f.symboles["folder"])]
        scripts = [f.script(m) for vs in f.declares.values() if vs for m in vs.values() if "script" in m]
        fichiers += [(f"faux Mac {i} {os.path.basename(x)}", x) for i, x in enumerate(f.faux_mac)] + [("script " + os.path.basename(x), x) for x in scripts]
        fichiers += [(x, os.path.join(ICI, x)) for x in ("fake-mac.js", "composed.js", "interface.py", "compare.py", "symbols.py", "materials.py", "materials.js", "font.py", "font.js", "font-mono.woff2")] + [("police", police.fichier())]
        for nom, x in sorted(fichiers):
            with open(x, "rb") as d:
                h.update(nom.encode() + b"\0" + hashlib.sha256(d.read()).digest())
        h.update(f"{platform.platform()} {importlib.metadata.version('playwright')} {casse}".encode())
        self.cle = h.hexdigest()[:24]
        self.dossier = os.path.join(PRISES, self.cle)
        os.makedirs(self.dossier, mode=0o700, exist_ok=True)
        self.gardees = os.path.join(self.dossier, "prises.json")
        self.prises = lu(self.gardees) if os.path.exists(self.gardees) else {"repos": {}, "clics": {}}
        os.utime(self.dossier)
        s = interface.serveur(f)
        self.adresse = f"http://127.0.0.1:{s.server_address[1]}"
        threading.Thread(target=s.serve_forever, daemon=True).start()

    def travail(self, lieu):
        return (self.chemin, lieu, self.adresse, self.dossier, self.casse)

    def repos(self, fils, lieu, neuf=False):
        if neuf or lieu not in self.prises["repos"]:
            r = fils.submit(au_repos, self.travail(lieu)).result()
            if neuf:
                return r
            self.prises["repos"][lieu] = r
        return self.prises["repos"][lieu]

    def clics(self, fils, lieu, noms, neuf=False):
        deja = {} if neuf else self.prises["clics"].setdefault(lieu, {})
        reste = [n for n in noms if n not in deja]
        lots = [fils.submit(aux_clics, self.travail(lieu), reste[k:k + interface.PAR_LOT]) for k in range(0, len(reste), interface.PAR_LOT)]
        for l in lots:
            deja.update(l.result())
        return {n: deja[n] for n in noms}

    def garder(self):
        with open(self.gardees + ".neuf", "w", encoding="utf-8") as d:
            json.dump(self.prises, d, ensure_ascii=False)
        os.replace(self.gardees + ".neuf", self.gardees)


def menage(gardees):
    l = sorted((os.path.join(PRISES, d) for d in os.listdir(PRISES)), key=os.path.getmtime, reverse=True)
    for d in l[VERSIONS_GARDEES:]:
        if d not in gardees:
            shutil.rmtree(d, ignore_errors=True)


def d_avant(chemin, avant, travail):
    """The manifest of the earlier version: another copy, or a commit, from which only what the manifest names is taken out."""
    if avant.endswith(".json"):
        return os.path.abspath(avant)
    chemin = os.path.realpath(chemin)
    git = lambda *a: subprocess.run(["git", "-C", os.path.dirname(chemin), *a], capture_output=True)
    racine = git("rev-parse", "--show-toplevel")
    if racine.returncode:
        sys.exit("✗ the manifest isn't in a git repository: give the before with --before=<another copy's app.json>")
    racine = os.path.realpath(racine.stdout.decode().strip())
    ici = os.path.relpath(chemin, racine)
    f = git("show", f"{avant}:{ici}")
    if f.returncode:
        sys.exit(f"✗ no {ici} at \"{avant}\": {f.stderr.decode().strip()}")
    d = manifest_renamed(json.loads(f.stdout))
    # An app with a fake Mac of its own doesn't necessarily have a contract, checks or rules.
    noms = [d[k] for k in ("interface", "contract", "checks", "recording", "rules", "paths") if isinstance(d.get(k), str)] + d.get("fakeMac", []) + ([d["link"]["adapter"]] if d.get("link", {}).get("adapter") else [])
    noms += [ms["script"] for vs in d.get("settings", {}).values() if isinstance(vs, dict) for ms in vs.values() if isinstance(ms, dict) and "script" in ms]
    if d.get("simulations"):
        s = git("show", f"{avant}:{os.path.normpath(os.path.join(os.path.dirname(ici), d['simulations']))}")
        r = simulations_renamed(json.loads(s.stdout)).get("rules") if not s.returncode else None
        noms += [d["simulations"], *([os.path.join(os.path.dirname(d["simulations"]), r)] if r else [])]
    # Their folder may be named without being committed yet.
    if s := (d.get("symbols") or {}).get("folder"):
        noms += [s] if not git("cat-file", "-e", f"{avant}:{os.path.normpath(os.path.join(os.path.dirname(ici), s))}").returncode else []
    voulus = {ici, *(os.path.normpath(os.path.join(os.path.dirname(ici), n)) for n in noms)}
    r = subprocess.run(["git", "-C", racine, "archive", "--format=tar", avant, "--", *sorted(voulus)], capture_output=True)
    if r.returncode:
        sys.exit(f"✗ \"{avant}\" doesn't have everything the manifest names: {r.stderr.decode().strip()}\n"
                 "  If the interface is built and not kept in git, build the before in another copy and give it with --before=<its app.json>")
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t:
        t.extractall(travail, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))  # the Mac's Python, 3.9, doesn't have this filter
    return os.path.join(travail, ici)


# --- Differences, in words. A fact is told once, with every screen where it shows.

def dit(m):
    return f"\"{m[1]}\"" + (f" ({m[2]})" if m[2] else "") + ("" if m[0] == "texte" else f" [{m[0]}]")


def faits_des_mots(a, b):
    """[(kind, sentence, boxes)]: what appeared, went, changed name, state or place."""
    par = lambda l: {c: [m for m in l if tuple(m[:3]) == c] for c in dict.fromkeys(tuple(m[:3]) for m in l)}
    A, B, partis, venus, faits = par(a), par(b), [], [], []
    for c in {**A, **B}:
        x, y = A.get(c, []), B.get(c, [])
        if len(x) == len(y):
            faits += [("place", f"\"{c[1]}\"", [m[3:], n[3:]]) for m, n in zip(x, y) if any(abs(p - q) > 1 for p, q in zip(m[3:], n[3:]))]
        else:
            # How many stayed in their place? The others went, or came.
            places = [m[3:] for m in y]
            partis += [m for m in x if m[3:] not in places][:max(len(x) - len(y), 0)] if len(x) > len(y) else []
            places = [m[3:] for m in x]
            venus += [m for m in y if m[3:] not in places][:max(len(y) - len(x), 0)] if len(y) > len(x) else []
    for m in partis:
        n = next((n for n in venus if n[0] == m[0] and (n[1] == m[1] or max(abs(n[3] - m[3]), abs(n[4] - m[4])) <= 2)), None)
        if n:
            venus.remove(n)
        faits.append(("mots", f"{dit(m)} becomes {dit(n)}" if n else f"{dit(m)} is gone", [m[3:]] + ([n[3:]] if n else [])))
    faits += [("mots", f"error: {m[1]}" if m[0] == "erreur" else f"{dit(m)} is new", [m[3:]]) for m in venus]
    return faits


def faits_des_images(a, b, zs, faits):
    """An area of pixels the words don't explain: the look of what is there."""
    touche = lambda z, m: m[0] < z[2] and m[0] + m[2] > z[0] and m[1] < z[3] and m[1] + m[3] > z[1]
    connues, l = [m for _, _, bs in faits for m in bs], []
    for z in zs:
        if any(touche(z, m) for m in connues):
            continue
        dedans = sorted((m for m in b if m[0] != "erreur" and touche(z, m[3:])), key=lambda m: m[5] * m[6])
        l += [("aspect", f"\"{m[1]}\"", []) for m in dedans] or [("aspect", "a spot without text or control", [])]
    return l


def comparer(avant, apres, lieux, n, vite=False, s_arreter=False):
    """{(kind, sentence): [where…]}, the pairs of takes per spot, the areas, and the counts. Screens first, then clicks;
    `s_arreter`: no clicks if the screens already have a difference, the question is settled."""
    faits, paires, zs, comptes, deja = {}, {}, {}, collections.Counter(), {}

    def voir(fils, vues):
        """[(where, before, after)]: the same pair of images, seen in ten spots, is only compared once."""
        for ou, a, b in vues:
            p = (a["image"], b["image"])
            if p[0] != p[1] and p not in deja:
                deja[p] = fils.submit(zones, os.path.join(avant.dossier, p[0]), os.path.join(apres.dossier, p[1]))
        for ou, a, b in vues:
            paires[ou] = (a, b)
            l = faits_des_mots(a["mots"], b["mots"])
            if t := deja.get((a["image"], b["image"])):
                zs[ou] = t.result()
                l += faits_des_images(a["mots"], b["mots"], zs[ou], l)
            if "demandes" in a and a["demandes"] != b["demandes"]:
                l.append(("demande", f"click on \"{json.loads(ou[2])[1]}\": asked for {'; '.join(a['demandes']) or 'nothing'}, asks for {'; '.join(b['demandes']) or 'nothing'}", []))
            for genre, phrase, _ in l:
                if ou not in (o := faits.setdefault((genre, phrase), [])):
                    o.append(ou)

    def tient(fils, ou):
        """A screen that doesn't look the same from one take to the next proves nothing."""
        for v, vu in zip((avant, apres), paires[ou]):
            r = v.clics(fils, ou[0], [ou[2]], neuf=True)[ou[2]] if ou[2] else v.repos(fils, ou[0], neuf=True)["vus"][ou[1]]
            if r != vu:
                return False
        return True

    stables = {}
    with ProcessPoolExecutor(n, multiprocessing.get_context("spawn")) as fils, ThreadPoolExecutor(2 * len(lieux)) as menes:
        def eprouves():
            # One retake per fact, on its first spot.
            premiers = [o for o in dict.fromkeys(o[0] for o in faits.values()) if o not in stables]
            stables.update(zip(premiers, menes.map(lambda o: tient(fils, o), premiers)))
            return any(stables[o[0]] for o in faits.values())

        prises = {(v.cle, l): menes.submit(v.repos, fils, l) for l in lieux for v in (avant, apres)}
        X, Y = [{l: prises[v.cle, l].result() for l in lieux} for v in (avant, apres)]
        formes = [f for f in avant.fiche.formes if f in apres.fiche.formes]
        voir(fils, [((l, f, None), X[l]["vus"][f], Y[l]["vus"][f]) for l in lieux for f in formes])
        comptes["screens"] = len(lieux) * len(formes)
        if vite or s_arreter and eprouves():
            comptes["no clicks"] = 1
        else:
            # The same clicks on both sides, chosen in the before: two per kind in a scene, and the same control in two scenes at
            # most. A new control is already a difference.
            choix, partout = {}, collections.Counter()
            for l in lieux:
                vus, la = collections.Counter(), reperes(Y[l]["offerts"])
                for nom, b in reperes(X[l]["offerts"]).items():
                    c = (b["genre"], b["nom"])
                    if nom in la and vus[b["genre"]] < interface.PAR_GENRE and partout[c] < PAR_COMMANDE:
                        vus[b["genre"]] += 1
                        partout[c] += 1
                        choix.setdefault(l, []).append(nom)
            joues = {(v.cle, l): menes.submit(v.clics, fils, l, noms) for l, noms in choix.items() for v in (avant, apres)}
            P, Q = [{(l, m): joues[v.cle, l].result()[m] for l, noms in choix.items() for m in noms} for v in (avant, apres)]
            vues = [((l, formes[0], m), P[l, m], Q[l, m]) for l, m in P if P[l, m] and Q[l, m]]
            comptes.update({"clicks": len(vues), "clicks not played": len(P) - len(vues)})
            voir(fils, vues)
        eprouves()
        avant.garder()
        apres.garder()
    return faits, stables, paires, zs, comptes


def endroit(ou):
    return f"{ou[0]} ({ou[1]})" + (f" › click \"{json.loads(ou[2])[1]}\"" if ou[2] else "")


def reunis(faits, stables):
    """The differences to report: facts seen in exactly the same spots make only one; moves, and looks, make one each.
    [(kind, [sentences], [where])], the most telling first."""
    groupes = {}
    for (genre, phrase), ou in faits.items():
        g = genre if stables[ou[0]] else "instable"
        cle = (g, None if g in ("place", "aspect", "instable") else frozenset(ou))
        x = groupes.setdefault(cle, (g, [], []))
        x[1].append(phrase)
        x[2].extend(o for o in ou if o not in x[2])
    return sorted(groupes.values(), key=lambda g: (["demande", "mots", "aspect", "place", "instable"].index(g[0]), -len(g[2])))


# The kinds of difference, as an output names them.
GENRES = {"mots": "words", "aspect": "look", "place": "place", "demande": "request", "instable": "unstable"}
TITRES = {"aspect": "Look changed: ", "place": "Moved or resized: ", "instable": "Unstable, changes from one take to the next without any change: ", "mots": "", "demande": ""}


def main():
    f, mots, opt = options(__doc__)
    val = lambda nom, sinon=None: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{nom}=")), sinon)
    connues = {"--mutate", "--quick"}
    if x := [o for o in opt if o not in connues and o.split("=")[0] not in ("--expect", "--where", "--before", "--report", "--parallel") or o in ("--expect", "--where", "--before", "--report")]:
        sys.exit(f"✗ unknown option, or without a value: {', '.join(x)}")
    attendu, dans = val("expect"), [l for l in (val("where") or "").split(",") if l]
    navigateur.assurer()
    navigateur.assurer(f.moteur)
    chemin = os.path.abspath(next(a for a in sys.argv[1:] if not a.startswith("--")))
    n = int(val("parallel", 2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2))
    if "--mutate" in opt:
        sys.exit(eprouver(chemin, f, n))
    if attendu not in ("none", "change"):
        sys.exit("✗ state the expectation before looking: --expect=none, or --expect=change")
    if dans and attendu == "none":
        sys.exit("✗ --where says where a difference is intended: it goes with --expect=change")
    debut = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="duppel-avant-") as travail:
        avant, apres = Version(d_avant(chemin, val("before", "HEAD"), travail)), Version(chemin)
        if avant.cle == apres.cle:
            print("No difference: the interface, the recording and the rules are the same files.")
            sys.exit(0 if attendu == "none" else (print("✗ a difference was expected: the change isn't in what the test looks at (not saved? not built?)"), 1)[1])
        A, B = avant.releve["scenes"], apres.releve["scenes"]
        if x := [l for l in [*mots, *dans] if l not in {**A, **B}]:
            sys.exit(f"✗ not a scene of the recording: {', '.join(x)}. Scenes: {', '.join(B)}")
        faits, stables, paires, zs, comptes = comparer(avant, apres, [l for l in A if l in B and (not mots or l in mots)], n, "--quick" in opt, attendu == "none")
        ecarts = [("mots", [f"the scene \"{l}\" is no longer in the recording"], [(l, "", None)]) for l in A if l not in B and (not mots or l in mots)]
        ecarts += [("mots", [f"the scene \"{l}\" is new in the recording"], [(l, "", None)]) for l in B if l not in A and (not mots or l in mots)]
        ecarts += reunis(faits, stables)
        rapport = os.path.abspath(val("report", os.path.join(tempfile.gettempdir(), f"duppel-rapport-{apres.cle}")))
        os.makedirs(rapport, exist_ok=True)
        for x in os.listdir(rapport):
            if x.startswith("ecart-") and x.endswith(".png"):
                os.remove(os.path.join(rapport, x))
        images = {}
        a_montrer = [(k, g[2][0]) for k, g in enumerate(ecarts, 1) if g[2][0] in paires][:IMAGES]
        if a_montrer:
            # Two differences seen in the same spot share their image.
            with ProcessPoolExecutor(min(n, len(a_montrer)), multiprocessing.get_context("spawn")) as fils:
                faites = {}
                for k, ou in a_montrer:
                    if ou not in faites:
                        a, b = paires[ou]
                        la = os.path.join(rapport, f"ecart-{k}.png")
                        faites[ou] = (la, fils.submit(cote_a_cote, os.path.join(avant.dossier, a["image"]), os.path.join(apres.dossier, b["image"]), zs.get(ou, []), la))
                    images[k] = faites[ou][0]
                for _, t in faites.values():
                    t.result()
        menage({avant.dossier, apres.dossier})
    vrais, hors = [g for g in ecarts if g[0] != "instable"], []
    for k, (genre, phrases, ou) in enumerate(ecarts, 1):
        dehors = [o for o in ou if dans and o[0] not in dans] if genre != "instable" else []
        hors += dehors
        suite = f" … and {len(phrases) - 8} more" if len(phrases) > 8 else ""
        print(f"É{k} {TITRES[genre]}{(', ' if TITRES[genre] else '; ').join(phrases[:8])}{suite}")
        print(f"     in {', '.join(endroit(o) for o in ou[:4])}" + (f" and {len(ou) - 4} more" if len(ou) > 4 else ""))
        if dehors:
            print(f"     ✗ outside the scenes where the difference is intended: {', '.join(dict.fromkeys(o[0] for o in dehors))}")
        if k in images:
            print(f"     image {images[k]}")
    print(f"{comptes['screens']} screens and {comptes['clicks']} clicks compared{', in ' + ', '.join(mots) + ' only' if mots else ''}, {len(vrais)} difference(s), {len(ecarts) - len(vrais)} unstable, {time.monotonic() - debut:.0f} s"
          + (f"; {comptes['clicks not played']} clicks couldn't be played on both sides" if comptes["clicks not played"] else "")
          + ("; the clicks weren't played" + (", the screens are enough to answer" if "--quick" not in opt else "") if comptes["no clicks"] else ""))
    if attendu == "none":
        bon = not ecarts
        print("✓ no difference, as expected" if bon else "✗ no difference was expected" if vrais else "✗ nothing proven: what is unstable can't be compared")
    else:
        bon = bool(vrais) and not hors
        print("✗ a difference was expected, and nothing changes" if not vrais else "✗ differences outside the intended scenes" if hors else "→ to judge: is it the intended change, and only that? Look at each difference and its image")
    sys.exit(0 if bon else 1)


def eprouver(chemin, f, n):
    lieu = next(iter(f.releve_lu()["scenes"]))

    def une(cas):
        a, b, voulu = cas
        avant, apres = Version(chemin, a), Version(chemin, b + " " * 9)
        try:
            return {g[0] for g in reunis(*comparer(avant, apres, [lieu], 2)[:2])}
        finally:
            for v in (avant, apres):
                shutil.rmtree(v.dossier, ignore_errors=True)
    mal = 0
    # Each case has its own takes: two cases sharing a folder would erase each other.
    cas = {k: (a + " " * i, b + " " * i, v) for i, (k, (a, b, v)) in enumerate(EPREUVES.items(), 3)}
    with ThreadPoolExecutor(max(1, n // 2)) as menes:
        for (nom, (_, _, voulu)), genres in zip(cas.items(), menes.map(une, cas.values())):
            bon = voulu in genres if voulu else not genres
            mal += not bon
            print(f"{'✓' if bon else '✗'} {nom}: " + (("caught" if bon else f"missed (says: {', '.join(GENRES[g] for g in genres) or 'no difference'})") if voulu else ("no difference between two takes of the same version" if bon else f"made-up differences: {', '.join(GENRES[g] for g in genres)}")), flush=True)
    return 1 if mal else 0


if __name__ == "__main__":
    main()
