#!/usr/bin/env python3
"""Les captures d'écran d'une application (son site, ses notes de version), décrites une fois et refaites à chaque version. Sans Mac,
sans ouvrir l'application.

    python3 methode/photographier.py <captures.json> [noms…]     toutes les captures, ou celles-là
    … --version=<étiquette, branche ou commit>                   l'interface telle qu'elle était à cette version
    … --vers=<dossier>                                           où écrire ; sans, le `vers` du fichier, ou <vers>/<version>
    … --verifier                                                 n'écrire rien, dire seulement ce qui n'est plus à jour
    … --a-la-fois=<n>                                            combien de fenêtres en même temps

Le fichier dit ce qu'on veut voir, avec les mots de la fiche et les gestes de piloter.py :

    {"fiche": "app.json", "vers": "../captures",
     "commun": {"taille": "fenêtre", "echelle": 2, "fenetre": {"rayon": 12}},
     "captures": {
       "accueil":  {"dit": "Les tâches de la semaine", "lieu": "liste"},
       "deplacer": {"lieu": "liste", "gestes": ["clic Plus d'actions", "survol Déplacer vers"], "reglage": {"thème": "sombre"}},
       "modifier": {"lieu": "modification", "autour": "[role=dialog]", "marge": 0}}}

  lieu       un lieu du relevé ; sans, celui du départ           gestes   clic, double, droit, survol, glisser, taper, touche, defiler, faire, issue, finir
  taille     un nom de `formes`, ou [largeur, hauteur]           reglage  {paramètre: valeur}, ceux de la fiche
  echelle    pixels de l'image par point : 2 pour un écran Retina
  fenetre    les coins arrondis au rayon donné, transparents autour, et les trois boutons à la place mesurée ; sans, l'intérieur seul
  autour     ne garder que cet élément (sélecteur CSS), avec `marge` points autour ; sans marge, découpé à ses coins
  servis     {"/photo/": "dossier"} : de vraies images à la place des carrés gris de ce que l'application sert elle-même
  format     png, ou webp sans perte (demande cwebp : sous Linux, il s'installe seul)

`commun` vaut pour toutes ; chaque capture peut le changer. Une image identique n'est pas réécrite : la date et git ne bougent que
pour ce qui a changé. Une capture qui rate ne remplace pas l'ancienne. L'horloge de l'interface reste sur l'heure du relevé :
une image ne dépend pas du temps que la page a mis à s'ouvrir.

Code de retour : 1 si une capture a raté, ou, avec --verifier, si une image n'est plus à jour."""
import base64, multiprocessing, os, re, shutil, subprocess, sys, tempfile, threading, time
from concurrent.futures import ProcessPoolExecutor

import comparer, interface, matieres, navigateur, piloter, police
from fiche import Fiche, lu

CHAMPS = {"dit", "lieu", "gestes", "taille", "reglage", "echelle", "fenetre", "autour", "marge", "servis", "format"}
GESTES = ("clic", "double", "droit", "survol", "glisser", "taper", "touche", "defiler", "faire", "issue", "finir")

# L'intérieur découpé aux coins de la fenêtre, et les trois boutons, à la place mesurée sur le vrai Mac.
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
    """Les gestes de piloter.py, sur l'interface seule."""
    def __init__(self, fenetre):
        self.page, self.fiche = fenetre.page, fenetre.f

    def jouer(self, geste):
        mot, _, reste = geste.strip().partition(" ")
        mot = mot.lower().replace("é", "e")
        if mot not in GESTES:
            raise piloter.Rate(f"geste inconnu ici : {mot}. Gestes : {', '.join(GESTES)}")
        if mot == "issue":
            a, _, i = (x.strip() for x in reste.partition(">"))
            if i not in (l := self.fiche.simulations["actions"].get(a, {}).get("issues", {})):
                raise piloter.Rate(f"« {a} » : issues {', '.join(l)}" if l else f"« {a} » n'est pas une action simulée")
            self.page.evaluate("([a, i]) => { FAUX_MAC.choisir(a, i); }", [a, i])
            return "", None
        if mot == "defiler":
            v = piloter.nombres(reste, 1 if len(reste.split()) == 1 else 3)
            t = self.page.viewport_size
            x, y = v[1:] if len(v) == 3 else (t["width"] / 2, t["height"] / 2)
            return "", lambda: (self.page.mouse.move(x, y), self.page.mouse.wheel(0, v[0]))
        return super().jouer(geste)


def une(chemin, adresse, c):
    """Une capture : (image, avertissements). Une description qui ne tient plus lève Rate, et dit pourquoi."""
    fiche = Fiche(chemin)
    forme = {"taille": c["taille"]} if isinstance(c["taille"], list) else interface.taille_dite(fiche, c["taille"], c["lieu"])
    e, dits = c.get("echelle", 1), []
    # Chaque capture a son contexte : c'est lui qui porte l'échelle.
    nav = interface.navigateur_du_processus()

    class A_l_echelle:
        new_page = staticmethod(lambda **k: nav.new_page(device_scale_factor=e, **k))
    # L'horloge arrêtée sur l'heure du relevé : une image ne dépend pas du temps que la page a mis à s'ouvrir.
    f = interface.Fenetre(A_l_echelle, fiche, adresse, c["lieu"], forme, None, js="window.HORLOGE_ARRETEE = true;", reglage=c.get("reglage"))
    try:
        mains, p = Mains(f), f.page
        for g in c.get("gestes", []):
            avant = p.evaluate("[ESSAI.empreinte(), FAUX_MAC.recus.length]")
            try:
                _, faire = mains.jouer(g)
                r = faire() if faire else None
            except piloter.Rate as x:
                raise piloter.Rate(f"« {g} » : {x}")
            if isinstance(r, str) and "refus" in r:
                raise piloter.Rate(f"« {g} »{r}")
            if faire:
                p.evaluate("""async ([a, n, d]) => { for (const fin = performance.now() + d; performance.now() < fin && ESSAI.empreinte() === a && FAUX_MAC.recus.length === n;)
                  await new Promise((r) => setTimeout(r, 25)); await ESSAI.calme(); }""", [*avant, piloter.PATIENCE * 1000])
                if g.split()[0] in ("clic", "double", "droit", "defiler") and p.evaluate("[ESSAI.empreinte(), FAUX_MAC.recus.length]") == avant \
                        and not p.evaluate("/^(INPUT|TEXTAREA)$/.test(document.activeElement?.tagName)"):
                    dits.append(f"« {g} » n'a pas changé l'écran")
        # La souris ne reste sur l'image que si on l'a voulu.
        if c.get("gestes") and not c["gestes"][-1].startswith("survol"):
            p.mouse.move(-1, -1)
        # Une image chargée mais pas encore décodée se photographierait vide.
        p.evaluate("""async () => { await document.fonts.ready; await Promise.all([...document.images].map((i) => i.decode().catch(() => {}))); await ESSAI.calme(); }""")
        if x := p.evaluate("FAUX_MAC.horsReleve.map((x) => x.objet)"):
            raise piloter.Rate(f"l'interface demande {', '.join(dict.fromkeys(x))}, que le relevé n'a pas : ajouter une lecture aux essais")
        if f.erreurs:
            raise piloter.Rate("erreur dans l'interface : " + f.erreurs[0][:200])
        coupe = {}
        if c.get("autour"):
            l = [(b, x) for x in p.locator(c["autour"]).all() if x.is_visible() and (b := x.bounding_box())]
            if len(l) != 1:
                raise piloter.Rate(f"autour : {len(l)} éléments visibles répondent à « {c['autour']} », il en faut un")
            m, t, (b, element) = c.get("marge", 0), p.viewport_size, l[0]
            arrondi = 0 if m else element.evaluate("(e) => parseFloat(getComputedStyle(e).borderTopLeftRadius) || 0")
            x, y = max(b["x"] - m, 0), max(b["y"] - m, 0)
            coupe = {"clip": {"x": x, "y": y, "width": min(b["x"] + b["width"] + m, t["width"]) - x, "height": min(b["y"] + b["height"] + m, t["height"]) - y}}
        image = matieres.photo(p, macos=dits, animations="disabled", **coupe)
        # Un élément gardé seul se découpe à ses propres coins ; la fenêtre, au rayon que dit le fichier.
        rayon, feux = (arrondi, None) if coupe else ((c.get("fenetre") or {}).get("rayon"), None if forme.get("pleinEcran") else fiche.fenetre_de(c["lieu"])["feux"])
        if rayon or not coupe and c.get("fenetre"):
            image = base64.b64decode(comparer.atelier().evaluate(HABILLER, [base64.b64encode(image).decode(), e, rayon, feux]))
        return image, dits
    finally:
        p.close()


def essayer(*travail):
    """Dans un processus : une exception de Playwright ne voyage pas toujours, sa phrase si."""
    try:
        return (*une(*travail), None)
    except Exception as x:
        return None, [], str(x) if isinstance(x, piloter.Rate) else f"{type(x).__name__} : {str(x).splitlines()[0]}"


def en_webp(png):
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "a.png"), os.path.join(d, "b.webp")
        with open(a, "wb") as x:
            x.write(png)
        subprocess.run(["cwebp", "-quiet", "-lossless", "-exact", a, "-o", b], check=True)
        with open(b, "rb") as x:
            return x.read()


def fautes(captures, f):
    """Ce que le fichier demande et que la fiche ou le relevé n'ont pas. Dit d'un coup, avant d'ouvrir quoi que ce soit."""
    lieux, P = f.releve_lu()["lieux"], f.parametres()
    for n, c in captures.items():
        if re.search(r"[^\w.\-/ ]", n) or ".." in n or n.startswith("/"):
            yield f"{n} : un nom de fichier, sans extension"
        yield from (f"{n} : « {k} » n'est pas un champ ({', '.join(sorted(CHAMPS))})" for k in c if k not in CHAMPS)
        if c["lieu"] not in lieux:
            yield f"{n} : « {c['lieu']} » n'est pas un lieu du relevé ({', '.join(lieux)})"
        t = c["taille"]
        if not (isinstance(t, list) and len(t) == 2 and all(isinstance(x, int) and x > 0 for x in t) or isinstance(t, str) and t in f.formes):
            yield f"{n} : taille vaut [largeur, hauteur], ou {', '.join(f.formes)}"
        for p, v in c.get("reglage", {}).items():
            if v not in P.get(p, {}):
                yield f"{n} : {p} « {v} » n'est pas un réglage" + (f" ({', '.join(P[p])})" if p in P else f" ; paramètres : {', '.join(P)}")
        if c.get("fenetre") and not isinstance(c["fenetre"], dict) or c.get("fenetre") and "rayon" not in c["fenetre"]:
            yield f"{n} : fenetre demande son rayon, {{\"rayon\": 12}}, en points"
        if c.get("format", "png") not in ("png", "webp"):
            yield f"{n} : format vaut png ou webp"


def servis(fiche, dossiers):
    """Les vraies images de ce que l'app sert elle-même : {adresse: contenu}."""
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
    if x := [o for o in opt if o != "--verifier" and not re.match(r"--(version|vers|a-la-fois)=.", o)]:
        sys.exit(f"✗ option inconnue ou sans valeur : {', '.join(x)}")
    val = lambda nom: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{nom}=")), None)
    debut, source = time.monotonic(), os.path.abspath(mots[0])
    d, ici = lu(source), lambda x: os.path.normpath(os.path.join(os.path.dirname(source), x))
    if x := [k for k in ("fiche", "captures") if not d.get(k)]:
        sys.exit(f"✗ {mots[0]} : il manque {', '.join(x)}")
    if x := [n for n in mots[1:] if n not in d["captures"]]:
        sys.exit(f"✗ pas une capture : {', '.join(x)}. Captures : {', '.join(d['captures'])}")
    version = val("version")
    vers = os.path.abspath(val("vers")) if val("vers") else ici(d["vers"]) if d.get("vers") else sys.exit("✗ où écrire ? `vers` dans le fichier, ou --vers=<dossier>")
    if version and not val("vers"):
        vers = os.path.join(vers, version.replace("/", "-"))

    with tempfile.TemporaryDirectory(prefix="duppel-captures-") as travail:
        # Les descriptions sont toujours celles d'aujourd'hui ; seule l'interface remonte à la version demandée.
        chemin = comparer.d_avant(ici(d["fiche"]), version, travail) if version else ici(d["fiche"])
        f = Fiche(chemin)
        depart = {"lieu": f.releve_lu()["depart"], "taille": next(iter(f.formes))}
        captures = {n: {**depart, **d.get("commun", {}), **c} for n, c in d["captures"].items() if not mots[1:] or n in mots[1:]}
        if x := list(fautes(captures, f)):
            sys.exit("\n".join("✗ " + l for l in x))
        if any(c.get("format") == "webp" for c in captures.values()):
            navigateur.assurer_paquet("cwebp", "webp", "format webp", "brew install webp")
        navigateur.assurer()
        # Un serveur par jeu de vraies images : le même suffit presque toujours.
        serveurs = {}

        def adresse(c):
            cle = tuple(sorted(c.get("servis", {}).items()))
            if cle not in serveurs:
                if x := [la for _, la in cle if not os.path.isdir(ici(la))]:
                    sys.exit(f"✗ servis : {ici(x[0])} manque")
                serveurs[cle] = s = interface.serveur(f, en_plus=servis(f, {k: ici(la) for k, la in cle}))
                threading.Thread(target=s.serve_forever, daemon=True).start()
            return f"http://127.0.0.1:{serveurs[cle].server_address[1]}"
        n = min(len(captures), int(val("a-la-fois") or (2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2)))
        compte = {"neuve": 0, "changée": 0, "identique": 0, "ratée": 0}
        with ProcessPoolExecutor(n, multiprocessing.get_context("spawn")) as fils:
            travaux = {nom: fils.submit(essayer, chemin, adresse(c), c) for nom, c in captures.items()}
            for nom, t in travaux.items():
                c, (image, dits, rate) = captures[nom], t.result()
                la = os.path.join(vers, f"{nom}.{c.get('format', 'png')}")
                if rate:
                    etat = "ratée"
                else:
                    image = en_webp(image) if c.get("format") == "webp" else image
                    ancienne = open(la, "rb").read() if os.path.exists(la) else None
                    etat = "neuve" if ancienne is None else "identique" if ancienne == image else "changée"
                    if etat != "identique" and "--verifier" not in opt:
                        os.makedirs(os.path.dirname(la), exist_ok=True)
                        with open(la + ".neuf", "wb") as x:
                            x.write(image)
                        os.replace(la + ".neuf", la)
                compte[etat] += 1
                print(f"{'✗' if rate else '✓'} {nom} : {etat}" + (f", {c['dit']}" if c.get("dit") else "") + (f"\n     {rate}" + (" ; l'ancienne image reste" if os.path.exists(la) else "") if rate else ""))
                for x in dits:
                    print(f"     à regarder : {x}")
                if etat in ("neuve", "changée") and "--verifier" not in opt:
                    print(f"     image {la}")
        for s in serveurs.values():
            s.shutdown()
        if f.sans_symbole:
            print(f"  symboles du système à dessiner sur un Mac (symboles.py) : {', '.join(sorted(f.sans_symbole))}")
        if x := [c for c in f.servis if not any(c.rstrip("/") == k.rstrip("/") for y in captures.values() for k in y.get("servis", {}))]:
            print(f"  en carrés gris si un écran en montre, faute de vraies images (servis) : {', '.join(x)}")
    if sys.platform != "darwin":
        quoi = "la police d'Apple, aux largeurs du Mac, mais lissée par ce poste" if os.path.exists(police.APPLE) else "la remplaçante, pas les lettres de macOS"
        print(f"  prises hors d'un Mac, avec {quoi}. Pour publier, les refaire sur un Mac")
    dit = ", ".join(f"{v} {k}{'s' if v > 1 else ''}" for k, v in compte.items() if v)
    print(f"{dit}{f', version {version}' if version else ''}, {time.monotonic() - debut:.1f} s → {vers}" + (" (rien n'a été écrit)" if "--verifier" in opt else ""))
    sys.exit(1 if compte["ratée"] or "--verifier" in opt and compte["neuve"] + compte["changée"] else 0)


if __name__ == "__main__":
    main()
