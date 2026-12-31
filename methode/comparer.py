#!/usr/bin/env python3
"""Avant et après une modification : ce que l'interface montre et ce qu'elle demande au Mac, comparés écran par écran, puis clic
par clic. Sans Mac, sans rien connaître de l'application. Celui qui modifie dit d'abord s'il attend un écart.

    python3 methode/comparer.py <app.json> --attendu=aucun            rien ne doit changer : l'outil tranche seul
    python3 methode/comparer.py <app.json> --attendu=ecart            un changement est voulu : l'outil le montre, la session juge
    python3 methode/comparer.py <app.json> --attendu=ecart --dans=<lieu>,<lieu>    voulu là seulement : ailleurs, c'est une faute
    python3 methode/comparer.py <app.json> --epreuve                  un écart posé exprès par genre : chacun doit se voir
    … <lieu> <lieu>                                                   ces lieux seulement
    … --vite                                                          les écrans seulement, sans les clics
    … --avant=<commit, branche, ou app.json d'une autre copie>        sans, le dernier commit
    … --rapport=<dossier>                                             où écrire les images avant | après
    … --a-la-fois=<n>                                                 combien de fenêtres en même temps

Trois choses se comparent : les mots et les commandes (apparus, partis, renommés, déplacés, leur état), l'aspect au pixel, et
l'effet de chaque clic (les demandes au Mac, puis l'écran obtenu). Un écran qui diffère est repris une seconde fois : s'il ne se
ressemble pas à lui-même d'une prise à l'autre, il est dit instable, et ne compte pas pour un écart.

Les prises d'une version se gardent dans le dossier temporaire du poste : tant que l'avant ne change pas, seul l'après se rejoue.

Code de retour : 0 si l'attente est tenue, 1 sinon."""
import base64, collections, hashlib, importlib.metadata, io, json, multiprocessing, os, platform, shutil, subprocess, sys, tarfile, tempfile, threading, time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import interface, matieres, navigateur, police
from fiche import Fiche, lu, options

ICI = os.path.dirname(os.path.abspath(__file__))
# Combien de versions gardent leurs prises sur le poste ; la plus ancienne part.
VERSIONS_GARDEES = 10
# Combien d'écarts ont leur image avant | après ; les suivants se disent en mots.
IMAGES = 8
# Dans combien de lieux se rejoue une même commande (même place, même nom) : la barre de côté est la même partout.
PAR_COMMANDE = 2
# Le temps laissé, en secondes, à un clic dont on n'attend rien : un choix déjà fait, un champ où l'on écrit déjà.
PATIENCE_LIBRE = 0.3
PRISES = os.path.join(tempfile.gettempdir(), f"duppel-prises-{os.getuid()}")

# L'épreuve : ce qui se pose dans l'après, et le genre d'écart qui doit se voir. Rien n'y connaît l'interface.
BOUTON = "addEventListener('load', () => { const b = document.createElement('button'); b.textContent = 'casse'; b.style.cssText = 'position:fixed;right:0;bottom:0;z-index:2147483647'; b.onclick = () => FAUX_MAC.recevoir({ geste: 'faire', action: 'ACTION', args: {}, num: 987654 }); document.body.append(b); });"
EPREUVES = {
    "rien": ("", "", None),
    "mots": ("", "addEventListener('load', () => { const b = document.createElement('p'); b.textContent = 'casse'; b.style.cssText = 'position:fixed;left:50%;top:50%'; document.body.append(b); });", "mots"),
    "aspect": ("", "addEventListener('load', () => { const s = document.createElement('style'); s.textContent = '* { color: #7a1fa2 !important }'; document.head.append(s); });", "aspect"),
    "demande": (BOUTON.replace("ACTION", "casse.une"), BOUTON.replace("ACTION", "casse.deux"), "demande"),
    "instable": ("", "addEventListener('load', () => { const b = document.createElement('p'); b.textContent = String(Math.random()); b.style.cssText = 'position:fixed;left:50%;top:50%'; document.body.append(b); });", "instable"),
}

# Les zones qui diffèrent entre deux images, sur une grille de 16 pixels, les cases voisines réunies. Et l'image des deux côte à côte.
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
    for (const [nom, im] of [['Avant', i], ['Après', j]]) {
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


# --- Les prises : dans un processus, une fenêtre, et ce qu'elle montre.

def prise(f, dossier, au_calme=False):
    """L'écran, au pixel et en mots. L'image porte le nom de son contenu : deux noms égaux, deux images égales."""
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
    """Un lieu dans toutes les formes de la fenêtre : une seule ouverture, puis la fenêtre change de taille comme sur un Mac."""
    premiere = next(iter(Fiche(travail[0]).formes))
    fiche, f = ouvrir(travail, premiere)
    offerts = [b for b in f.offerts() if b["atteint"]]
    vus = dans_les_formes(fiche, f, fiche.formes, travail[3])
    f.page.close()
    return {"vus": vus, "offerts": offerts}


def dans_les_formes(fiche, f, formes, dossier):
    """Une prise par forme, la fenêtre redimensionnée de l'une à l'autre."""
    vus, plein = {}, f.plein
    for forme in formes:
        d = interface.taille_dite(fiche, forme, f.lieu)
        f.page.set_viewport_size({"width": d["taille"][0], "height": d["taille"][1]})
        if (p := fiche.plein_ecran) and d.get("pleinEcran", False) != plein:
            plein = not plein
            f.page.evaluate("([o, c, v]) => FAUX_MAC.poser(o, c, v)", [p["objet"], p["champ"], plein])
        vus[forme] = prise(f, dossier)
    return vus


def reperes(offerts):
    """Le nom d'une cible d'une version à l'autre : sa nature, son nom, son rang parmi ses pareilles. Jamais ses classes."""
    n, r = collections.Counter(), {}
    for b in offerts:
        balise, _, role = b["genre"].split(" > ")[-1].split("|")[:3]
        c = (role or balise.lower(), b["nom"])
        r[json.dumps([*c, n[c]], ensure_ascii=False)] = b
        n[c] += 1
    return r


def aux_clics(travail, lot):
    """Quelques clics, chacun depuis le lieu neuf, dans la première forme : les demandes au Mac, puis l'écran obtenu."""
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
        sorties, f.sorties[:] = [f"sort de l'interface vers {s}" for s in f.sorties], []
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


# --- Une version : ses fichiers, son serveur, ses prises.

class Version:
    def __init__(self, chemin, casse=""):
        self.chemin, self.casse, self.fiche = chemin, casse, Fiche(chemin)
        self.releve = self.fiche.releve_lu()
        f, h = self.fiche, hashlib.sha256()
        # Tout ce dont dépend un écran : l'interface, le faux Mac et ses réponses, les outils d'ici, le navigateur.
        fichiers = [(os.path.relpath(os.path.join(d, x), f.interface), os.path.join(d, x)) for d, _, l in os.walk(f.interface) for x in l]
        fichiers += [("fiche", chemin), ("releve", f.releve), *([("regles", f.regles)] if f.regles else [])] + ([("lien", f.lien_traduction)] if f.lien_traduction else [])
        fichiers += [("simulations " + os.path.basename(x), x) for x in f.fichiers_simules()]
        if f.symboles and os.path.isdir(f.symboles["dossier"]):
            fichiers += [("symbole " + x, os.path.join(f.symboles["dossier"], x)) for x in os.listdir(f.symboles["dossier"])]
        scripts = [f.script(m) for vs in f.declares.values() if vs for m in vs.values() if "script" in m]
        fichiers += [(f"faux Mac {i} {os.path.basename(x)}", x) for i, x in enumerate(f.faux_mac)] + [("script " + os.path.basename(x), x) for x in scripts]
        fichiers += [(x, os.path.join(ICI, x)) for x in ("faux-mac.js", "assemblee.js", "interface.py", "comparer.py", "symboles.py", "matieres.py", "matieres.js", "police.py", "police.js", "police-chasse-fixe.woff2")] + [("police", police.fichier())]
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
    """La fiche de la version d'avant : une autre copie, ou un commit, dont on ne sort que ce que la fiche nomme."""
    if avant.endswith(".json"):
        return os.path.abspath(avant)
    chemin = os.path.realpath(chemin)
    git = lambda *a: subprocess.run(["git", "-C", os.path.dirname(chemin), *a], capture_output=True)
    racine = git("rev-parse", "--show-toplevel")
    if racine.returncode:
        sys.exit("✗ la fiche n'est pas dans un dépôt git : donner l'avant par --avant=<app.json d'une autre copie>")
    racine = os.path.realpath(racine.stdout.decode().strip())
    ici = os.path.relpath(chemin, racine)
    f = git("show", f"{avant}:{ici}")
    if f.returncode:
        sys.exit(f"✗ pas de {ici} à « {avant} » : {f.stderr.decode().strip()}")
    d = json.loads(f.stdout)
    # Une app au faux Mac à elle n'a pas forcément de contrat, d'essais ni de règles.
    noms = [d[k] for k in ("interface", "contrat", "essais", "releve", "regles", "chemins") if isinstance(d.get(k), str)] + d.get("fauxMac", []) + ([d["lien"]["traduction"]] if d.get("lien", {}).get("traduction") else [])
    noms += [ms["script"] for vs in d.get("parametres", {}).values() if isinstance(vs, dict) for ms in vs.values() if isinstance(ms, dict) and "script" in ms]
    if d.get("simulations"):
        s = git("show", f"{avant}:{os.path.normpath(os.path.join(os.path.dirname(ici), d['simulations']))}")
        r = json.loads(s.stdout).get("regles") if not s.returncode else None
        noms += [d["simulations"], *([os.path.join(os.path.dirname(d["simulations"]), r)] if r else [])]
    # Leur dossier peut être nommé sans être encore commité.
    if s := (d.get("symboles") or {}).get("dossier"):
        noms += [s] if not git("cat-file", "-e", f"{avant}:{os.path.normpath(os.path.join(os.path.dirname(ici), s))}").returncode else []
    voulus = {ici, *(os.path.normpath(os.path.join(os.path.dirname(ici), n)) for n in noms)}
    r = subprocess.run(["git", "-C", racine, "archive", "--format=tar", avant, "--", *sorted(voulus)], capture_output=True)
    if r.returncode:
        sys.exit(f"✗ « {avant} » n'a pas tout ce que la fiche nomme : {r.stderr.decode().strip()}\n"
                 "  Si l'interface se construit et n'est pas gardée dans git, construire l'avant dans une autre copie et la donner par --avant=<son app.json>")
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t:
        t.extractall(travail, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))  # le Python du Mac, 3.9, n'a pas ce filtre
    return os.path.join(travail, ici)


# --- Les écarts, en mots. Un fait se dit une fois, avec tous les écrans où il se voit.

def dit(m):
    return f"« {m[1]} »" + (f" ({m[2]})" if m[2] else "") + ("" if m[0] == "texte" else f" [{m[0]}]")


def faits_des_mots(a, b):
    """[(genre, phrase, boîtes)] : ce qui est apparu, parti, a changé de nom, d'état ou de place."""
    par = lambda l: {c: [m for m in l if tuple(m[:3]) == c] for c in dict.fromkeys(tuple(m[:3]) for m in l)}
    A, B, partis, venus, faits = par(a), par(b), [], [], []
    for c in {**A, **B}:
        x, y = A.get(c, []), B.get(c, [])
        if len(x) == len(y):
            faits += [("place", f"« {c[1]} »", [m[3:], n[3:]]) for m, n in zip(x, y) if any(abs(p - q) > 1 for p, q in zip(m[3:], n[3:]))]
        else:
            # Combien sont restés à leur place ? Les autres sont partis, ou venus.
            places = [m[3:] for m in y]
            partis += [m for m in x if m[3:] not in places][:max(len(x) - len(y), 0)] if len(x) > len(y) else []
            places = [m[3:] for m in x]
            venus += [m for m in y if m[3:] not in places][:max(len(y) - len(x), 0)] if len(y) > len(x) else []
    for m in partis:
        n = next((n for n in venus if n[0] == m[0] and (n[1] == m[1] or max(abs(n[3] - m[3]), abs(n[4] - m[4])) <= 2)), None)
        if n:
            venus.remove(n)
        faits.append(("mots", f"{dit(m)} devient {dit(n)}" if n else f"{dit(m)} n'est plus là", [m[3:]] + ([n[3:]] if n else [])))
    faits += [("mots", f"erreur : {m[1]}" if m[0] == "erreur" else f"{dit(m)} est nouveau", [m[3:]]) for m in venus]
    return faits


def faits_des_images(a, b, zs, faits):
    """Une zone de pixels que les mots n'expliquent pas : l'aspect de ce qui s'y trouve."""
    touche = lambda z, m: m[0] < z[2] and m[0] + m[2] > z[0] and m[1] < z[3] and m[1] + m[3] > z[1]
    connues, l = [m for _, _, bs in faits for m in bs], []
    for z in zs:
        if any(touche(z, m) for m in connues):
            continue
        dedans = sorted((m for m in b if m[0] != "erreur" and touche(z, m[3:])), key=lambda m: m[5] * m[6])
        l += [("aspect", f"« {m[1]} »", []) for m in dedans] or [("aspect", "un endroit sans texte ni commande", [])]
    return l


def comparer(avant, apres, lieux, n, vite=False, s_arreter=False):
    """{(genre, phrase): [où…]}, les paires de prises par endroit, les zones, et les comptes. Les écrans d'abord, puis les clics ;
    `s_arreter` : pas de clics si les écrans ont déjà un écart, la question est tranchée."""
    faits, paires, zs, comptes, deja = {}, {}, {}, collections.Counter(), {}

    def voir(fils, vues):
        """[(où, avant, après)] : une même paire d'images, vue à dix endroits, ne se compare qu'une fois."""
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
                l.append(("demande", f"clic sur « {json.loads(ou[2])[1]} » : demandait {' ; '.join(a['demandes']) or 'rien'}, demande {' ; '.join(b['demandes']) or 'rien'}", []))
            for genre, phrase, _ in l:
                if ou not in (o := faits.setdefault((genre, phrase), [])):
                    o.append(ou)

    def tient(fils, ou):
        """Un écran qui ne se ressemble pas d'une prise à l'autre ne prouve rien."""
        for v, vu in zip((avant, apres), paires[ou]):
            r = v.clics(fils, ou[0], [ou[2]], neuf=True)[ou[2]] if ou[2] else v.repos(fils, ou[0], neuf=True)["vus"][ou[1]]
            if r != vu:
                return False
        return True

    stables = {}
    with ProcessPoolExecutor(n, multiprocessing.get_context("spawn")) as fils, ThreadPoolExecutor(2 * len(lieux)) as menes:
        def eprouves():
            # Une reprise par fait, sur son premier endroit.
            premiers = [o for o in dict.fromkeys(o[0] for o in faits.values()) if o not in stables]
            stables.update(zip(premiers, menes.map(lambda o: tient(fils, o), premiers)))
            return any(stables[o[0]] for o in faits.values())

        prises = {(v.cle, l): menes.submit(v.repos, fils, l) for l in lieux for v in (avant, apres)}
        X, Y = [{l: prises[v.cle, l].result() for l in lieux} for v in (avant, apres)]
        formes = [f for f in avant.fiche.formes if f in apres.fiche.formes]
        voir(fils, [((l, f, None), X[l]["vus"][f], Y[l]["vus"][f]) for l in lieux for f in formes])
        comptes["écrans"] = len(lieux) * len(formes)
        if vite or s_arreter and eprouves():
            comptes["sans clics"] = 1
        else:
            # Les mêmes clics des deux côtés, choisis dans l'avant : deux par genre dans un lieu, et une même commande dans deux
            # lieux au plus. Une commande nouvelle est déjà un écart.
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
            comptes.update({"clics": len(vues), "clics non joués": len(P) - len(vues)})
            voir(fils, vues)
        eprouves()
        avant.garder()
        apres.garder()
    return faits, stables, paires, zs, comptes


def endroit(ou):
    return f"{ou[0]} ({ou[1]})" + (f" › clic « {json.loads(ou[2])[1]} »" if ou[2] else "")


def reunis(faits, stables):
    """Les écarts à dire : les faits vus exactement aux mêmes endroits n'en font qu'un ; les déplacements, et les aspects, en font
    un chacun. [(genre, [phrases], [où])], les plus parlants d'abord."""
    groupes = {}
    for (genre, phrase), ou in faits.items():
        g = genre if stables[ou[0]] else "instable"
        cle = (g, None if g in ("place", "aspect", "instable") else frozenset(ou))
        x = groupes.setdefault(cle, (g, [], []))
        x[1].append(phrase)
        x[2].extend(o for o in ou if o not in x[2])
    return sorted(groupes.values(), key=lambda g: (["demande", "mots", "aspect", "place", "instable"].index(g[0]), -len(g[2])))


TITRES = {"aspect": "Aspect changé : ", "place": "Déplacé ou redimensionné : ", "instable": "Instable, change d'une prise à l'autre sans modification : ", "mots": "", "demande": ""}


def main():
    f, mots, opt = options(__doc__)
    val = lambda nom, sinon=None: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{nom}=")), sinon)
    connues = {"--epreuve", "--vite"}
    if x := [o for o in opt if o not in connues and o.split("=")[0] not in ("--attendu", "--dans", "--avant", "--rapport", "--a-la-fois") or o in ("--attendu", "--dans", "--avant", "--rapport")]:
        sys.exit(f"✗ option inconnue ou sans valeur : {', '.join(x)}")
    attendu, dans = val("attendu"), [l for l in (val("dans") or "").split(",") if l]
    navigateur.assurer()
    navigateur.assurer(f.moteur)
    chemin = os.path.abspath(next(a for a in sys.argv[1:] if not a.startswith("--")))
    n = int(val("a-la-fois", 2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2))
    if "--epreuve" in opt:
        sys.exit(eprouver(chemin, f, n))
    if attendu not in ("aucun", "ecart"):
        sys.exit("✗ dire l'attente avant de regarder : --attendu=aucun, ou --attendu=ecart")
    if dans and attendu == "aucun":
        sys.exit("✗ --dans dit où un écart est voulu : il va avec --attendu=ecart")
    debut = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="duppel-avant-") as travail:
        avant, apres = Version(d_avant(chemin, val("avant", "HEAD"), travail)), Version(chemin)
        if avant.cle == apres.cle:
            print("Aucun écart : l'interface, le relevé et les règles sont les mêmes fichiers.")
            sys.exit(0 if attendu == "aucun" else (print("✗ un écart était attendu : la modification n'est pas dans ce que l'essai regarde (pas enregistrée ? pas construite ?)"), 1)[1])
        A, B = avant.releve["lieux"], apres.releve["lieux"]
        if x := [l for l in [*mots, *dans] if l not in {**A, **B}]:
            sys.exit(f"✗ pas un lieu du relevé : {', '.join(x)}. Lieux : {', '.join(B)}")
        faits, stables, paires, zs, comptes = comparer(avant, apres, [l for l in A if l in B and (not mots or l in mots)], n, "--vite" in opt, attendu == "aucun")
        ecarts = [("mots", [f"le lieu « {l} » n'est plus au relevé"], [(l, "", None)]) for l in A if l not in B and (not mots or l in mots)]
        ecarts += [("mots", [f"le lieu « {l} » est nouveau au relevé"], [(l, "", None)]) for l in B if l not in A and (not mots or l in mots)]
        ecarts += reunis(faits, stables)
        rapport = os.path.abspath(val("rapport", os.path.join(tempfile.gettempdir(), f"duppel-rapport-{apres.cle}")))
        os.makedirs(rapport, exist_ok=True)
        for x in os.listdir(rapport):
            if x.startswith("ecart-") and x.endswith(".png"):
                os.remove(os.path.join(rapport, x))
        images = {}
        a_montrer = [(k, g[2][0]) for k, g in enumerate(ecarts, 1) if g[2][0] in paires][:IMAGES]
        if a_montrer:
            # Deux écarts vus au même endroit partagent leur image.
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
        suite = f" … et {len(phrases) - 8} autres" if len(phrases) > 8 else ""
        print(f"É{k} {TITRES[genre]}{(', ' if TITRES[genre] else ' ; ').join(phrases[:8])}{suite}")
        print(f"     dans {', '.join(endroit(o) for o in ou[:4])}" + (f" et {len(ou) - 4} autres" if len(ou) > 4 else ""))
        if dehors:
            print(f"     ✗ hors des lieux où l'écart est voulu : {', '.join(dict.fromkeys(o[0] for o in dehors))}")
        if k in images:
            print(f"     image {images[k]}")
    print(f"{comptes['écrans']} écrans et {comptes['clics']} clics comparés{', dans ' + ', '.join(mots) + ' seulement' if mots else ''}, {len(vrais)} écart(s), {len(ecarts) - len(vrais)} instable(s), {time.monotonic() - debut:.0f} s"
          + (f" ; {comptes['clics non joués']} clics n'ont pas pu se jouer des deux côtés" if comptes["clics non joués"] else "")
          + (" ; les clics n'ont pas été joués" + (", les écrans suffisent à répondre" if "--vite" not in opt else "") if comptes["sans clics"] else ""))
    if attendu == "aucun":
        bon = not ecarts
        print("✓ aucun écart, comme attendu" if bon else "✗ aucun écart n'était attendu" if vrais else "✗ rien de prouvé : ce qui est instable ne se compare pas")
    else:
        bon = bool(vrais) and not hors
        print("✗ un écart était attendu, et rien ne change" if not vrais else "✗ des écarts hors des lieux voulus" if hors else "→ à juger : est-ce le changement voulu, et lui seul ? Regarder chaque écart et son image")
    sys.exit(0 if bon else 1)


def eprouver(chemin, f, n):
    lieu = next(iter(f.releve_lu()["lieux"]))

    def une(cas):
        a, b, voulu = cas
        avant, apres = Version(chemin, a), Version(chemin, b + " " * 9)
        try:
            return {g[0] for g in reunis(*comparer(avant, apres, [lieu], 2)[:2])}
        finally:
            for v in (avant, apres):
                shutil.rmtree(v.dossier, ignore_errors=True)
    mal = 0
    # Chaque cas a ses propres prises : deux cas qui se partageraient un dossier s'effaceraient l'un l'autre.
    cas = {k: (a + " " * i, b + " " * i, v) for i, (k, (a, b, v)) in enumerate(EPREUVES.items(), 3)}
    with ThreadPoolExecutor(max(1, n // 2)) as menes:
        for (nom, (_, _, voulu)), genres in zip(cas.items(), menes.map(une, cas.values())):
            bon = voulu in genres if voulu else not genres
            mal += not bon
            print(f"{'✓' if bon else '✗'} {nom} : " + (("vu" if bon else f"pas vu (dit : {', '.join(genres) or 'aucun écart'})") if voulu else ("aucun écart entre deux prises de la même version" if bon else f"écarts inventés : {', '.join(genres)}")), flush=True)
    return 1 if mal else 0


if __name__ == "__main__":
    main()
