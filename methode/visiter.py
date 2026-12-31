#!/usr/bin/env python3
"""Tous les écrans de l'interface d'un coup d'œil : chaque lieu du relevé, dans chaque réglage que l'application déclare. Sans Mac.

    python3 methode/visiter.py <app.json> [lieux…]          tous les lieux, ou ceux-là
    … --fixer=<paramètre>=<valeur>[,<paramètre>=<valeur>]   partir de ces valeurs : --fixer=langue=en-US,taille="la plus petite"
    … --croiser                                             toutes les combinaisons ; sans, un seul paramètre change à la fois
    … --vers=<dossier>                                      où écrire ; sans, le dossier temporaire du poste
    … --a-la-fois=<n>                                       combien de fenêtres en même temps

Les paramètres sont ceux de la fiche (`parametres`, et `formes` pour la taille), autant que l'application en veut, plus ceux que
tout navigateur connaît quand l'interface en tient compte (le thème, le contraste). Chaque valeur donne une vue. Un écran déjà
montré, au pixel près, ne l'est pas deux fois ; un réglage qui ne change rien se dit.

Écrit des planches, pour une session, et une page (index.html) pour une personne. L'outil montre, il ne juge pas la mise en page.
Code de retour : 1 si un écran a fait une erreur."""
import html, itertools, json, multiprocessing, os, re, shutil, sys, tempfile, threading, time
from concurrent.futures import ProcessPoolExecutor

import comparer, interface, navigateur
from fiche import Fiche, options

# Combien d'écrans porte une planche, trois de front : au-delà, les mots ne s'y lisent plus.
PAR_PLANCHE = 12

STYLE = """:root { color-scheme: light dark; } body { margin: 24px; font: 15px system-ui, sans-serif; background: light-dark(#d9dce1, #26282c); color: light-dark(#1f2328, #e8eaed); }
h1 { font-size: 24px; margin: 0 0 16px; } main { display: grid; grid-template-columns: repeat(COLONNES); gap: 20px; align-items: start; }
figure { margin: 0; min-width: 0; } figure img { display: block; max-width: 100%; max-height: 460px; border-radius: 6px; } figcaption { padding: 6px 0 0; font-weight: 600; }"""


def une(chemin, lieu, adresse, dossier, reglage, formes):
    """Un lieu dans un réglage : une ouverture, puis chaque forme demandée."""
    fiche = Fiche(chemin)
    f = interface.Fenetre(interface.navigateur_du_processus(fiche.moteur), fiche, adresse, lieu, interface.taille_dite(fiche, formes[0], lieu), None, reglage=reglage)
    vus = comparer.dans_les_formes(fiche, f, formes, dossier)
    f.page.close()
    return {forme: (v["image"], [m[1] for m in v["mots"] if m[0] == "erreur"]) for forme, v in vus.items()}


def planche(titre, ecrans, dossier, vers):
    """[(lieu, image)] sur une seule image."""
    p = interface.navigateur_du_processus().new_page(viewport={"width": 2000, "height": 600})
    page = os.path.join(dossier, f".{os.path.basename(vers)}.html")
    try:
        with open(page, "w", encoding="utf-8") as d:
            d.write(f"<meta charset=utf-8><style>{STYLE.replace('COLONNES', '3, 1fr')}</style><h1>{html.escape(titre)}</h1><main>"
                    + "".join(f"<figure><img src='ecrans/{i}'><figcaption>{html.escape(l)}</figcaption></figure>" for l, i in ecrans) + "</main>")
        p.goto("file://" + interface.quote(page))
        # Une image pas encore décodée laisse une case blanche : on attend qu'elles le soient toutes, jamais un délai.
        p.wait_for_function("[...document.images].every((i) => i.complete && i.naturalWidth)")
        p.screenshot(path=vers, full_page=True)
    finally:
        p.close()
        os.remove(page)


def page_entiere(nom, vues, dossier):
    """La page d'une personne : une vue à la fois, et l'écran en vraie taille d'un clic."""
    donnees = json.dumps([{"nom": n, "ecrans": e, "pareils": k} for n, e, k in vues], ensure_ascii=False).replace("<", "\\u003c")
    with open(os.path.join(dossier, "index.html"), "w", encoding="utf-8") as d:
        d.write(f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{html.escape(nom)}, écrans</title>
<style>{STYLE.replace('COLONNES', 'auto-fill, minmax(min(100%, 420px), 1fr)')} nav {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 16px; }} button {{ font: inherit; padding: 6px 12px; }} button[aria-pressed=true] {{ font-weight: 700; outline: 2px solid; }}</style></head>
<body><h1>{html.escape(nom)}, écrans</h1><nav></nav><p></p><main></main><script>
const vues = {donnees}, nav = document.querySelector("nav"), main = document.querySelector("main");
const montrer = (v) => {{
  [...nav.children].forEach((b, i) => b.setAttribute("aria-pressed", vues[i] === v));
  document.querySelector("p").textContent = v.pareils ? `${{v.pareils}} autre(s) écran(s), les mêmes que dans une vue précédente` : "";
  main.replaceChildren(...v.ecrans.map(([lieu, image]) => {{
    const f = document.createElement("figure"), a = document.createElement("a"), i = new Image(), c = document.createElement("figcaption");
    a.href = i.src = "ecrans/" + image; a.target = "_blank"; i.alt = lieu; c.textContent = lieu; a.append(i); f.append(a, c); return f;
  }}));
}};
nav.append(...vues.map((v) => {{ const b = document.createElement("button"); b.textContent = v.nom; b.onclick = () => montrer(v); return b; }}));
montrer(vues[0]);
</script></body></html>""")


def conseils(f, P):
    """Ce que l'interface laisse voir de ses réglages, et que la fiche ne dit pas."""
    t = "\n".join(f.textes())
    if "langue" not in P and re.search(r"navigator\.languages?\b", t):
        yield "l'interface suit la langue du navigateur, et la fiche ne dit pas lesquelles : parametres, langue"
    largeurs = [interface.taille_dite(f, x)["taille"][0] for x in f.formes]
    seuils = {round(float(n) * (1 if u == "px" else 16)): sens for sens, n, u in re.findall(r"@media[^{]*?\((max|min)-width:\s*([\d.]+)(px|r?em)\)", t)}
    for s, sens in sorted(seuils.items()):
        if s < f.releve_lu()["fenetre"]["tailleMin"][0]:
            continue  # la fenêtre ne descend pas jusque-là
        dessous = [l for l in largeurs if (l <= s if sens == "max" else l < s)]
        if len(dessous) in (0, len(largeurs)):
            yield f"la mise en page change à {s} px, et toutes les tailles de la fiche sont {'au-dessus' if not dessous else 'en dessous'}"


def main():
    f, mots, opt = options(__doc__)
    val = lambda nom, sinon=None: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{nom}=")), sinon)
    if x := [o for o in opt if o != "--croiser" and not re.match(r"--(fixer|vers|a-la-fois)=.", o)]:
        sys.exit(f"✗ option inconnue ou sans valeur : {', '.join(x)}")
    lieux = list(f.releve_lu()["lieux"])
    if x := [l for l in mots if l not in lieux]:
        sys.exit(f"✗ pas un lieu du relevé : {', '.join(x)}. Lieux : {', '.join(lieux)}")
    lieux = [l for l in lieux if not mots or l in mots]
    P = {"taille": list(f.formes), **{p: list(vs) for p, vs in f.parametres().items()}}
    depart = {p: vs[0] for p, vs in P.items()}
    for x in filter(None, (val("fixer") or "").split(",")):
        p, _, v = x.partition("=")
        if v not in P.get(p, []):
            sys.exit(f"✗ « {x} » : " + (f"{p} vaut {', '.join(P[p])}" if p in P else f"les paramètres sont {', '.join(P)}"))
        depart[p], P[p] = v, [v]
    if "--croiser" in opt:
        reglages = [dict(zip(P, c)) for c in itertools.product(*P.values())]
        reglages.sort(key=lambda r: r != depart)
    else:
        reglages = [depart, *({**depart, p: v} for p, vs in P.items() for v in vs if v != depart[p])]
    dit = lambda r: ", ".join(r.values()) if r == depart or "--croiser" in opt else next(f"{p} : {v}" for p, v in r.items() if v != depart[p])

    dossier = os.path.abspath(val("vers", os.path.join(tempfile.gettempdir(), "duppel-visite-" + interface.hashlib.sha256(f.chemin.encode()).hexdigest()[:12])))
    marque = os.path.join(dossier, ".visite")
    if os.path.isdir(dossier) and os.listdir(dossier) and not os.path.exists(marque):
        sys.exit(f"✗ {dossier} n'est pas vide, et n'est pas une visite déjà faite : rien n'a été écrit")
    shutil.rmtree(dossier, ignore_errors=True)
    os.makedirs(os.path.join(dossier, "ecrans"), mode=0o700)
    open(marque, "w").close()

    navigateur.assurer()
    navigateur.assurer(f.moteur)
    debut, s = time.monotonic(), interface.serveur(f)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    adresse = f"http://127.0.0.1:{s.server_address[1]}"
    n = int(val("a-la-fois", 2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2))
    # Une ouverture sert à toutes les tailles d'un même réglage.
    par = {}
    for r in reglages:
        par.setdefault(json.dumps({p: v for p, v in r.items() if p != "taille"}), []).append(r["taille"])
    erreurs, vues, planches, montres = {}, [], [], set()
    with ProcessPoolExecutor(n, multiprocessing.get_context("spawn")) as fils:
        travaux = {(cle, l): fils.submit(une, f.chemin, l, adresse, os.path.join(dossier, "ecrans"), json.loads(cle), formes) for cle, formes in par.items() for l in lieux}
        vu = lambda r, l: travaux[json.dumps({p: v for p, v in r.items() if p != "taille"}), l].result()[r["taille"]]
        for r in reglages:
            for l in lieux:
                for e in vu(r, l)[1]:
                    erreurs.setdefault(e, []).append(f"{l} ({dit(r)})")
            ecrans = [(l, vu(r, l)[0]) for l in lieux]
            autres = [x for x in ecrans if x not in montres]
            montres.update(autres)
            vues.append((dit(r), autres, len(ecrans) - len(autres)))
        for k, (nom, ecrans, _) in enumerate(vues, 1):
            tas = [ecrans[i:i + PAR_PLANCHE] for i in range(0, len(ecrans), PAR_PLANCHE)]
            for i, t in enumerate(tas, 1):
                la = os.path.join(dossier, f"planche-{k:02}-{i}.png")
                planches.append((k, la, fils.submit(planche, nom + (f" ({i} sur {len(tas)})" if len(tas) > 1 else ""), t, dossier, la)))
        for _, _, t in planches:
            t.result()
    page_entiere(os.path.basename(f.interface) if not (m := re.search(r"<title>(.+?)</title>", interface.entree_lue(f).decode("utf-8", "replace"))) else html.unescape(m[1]), [v for v in vues if v[1]], dossier)

    for k, (nom, ecrans, pareils) in enumerate(vues, 1):
        print(f"V{k} {nom} : " + (f"{len(ecrans)} écrans" + (f", {pareils} déjà montrés plus haut" if pareils else "") if ecrans else "✗ aucun écran de plus : ce réglage ne change rien"))
        for _, la, _ in (x for x in planches if x[0] == k):
            print(f"     image {la}")
    memes = {}
    for l, i in vues[0][1]:
        memes.setdefault(i, []).append(l)
    for x in (x for x in memes.values() if len(x) > 1):
        print(f"  le même écran sous plusieurs lieux : {', '.join(x)}")
    for e, ou in erreurs.items():
        print(f"✗ erreur : {e}\n     dans {', '.join(ou[:4])}" + (f" et {len(ou) - 4} autres" if len(ou) > 4 else ""))
    for c in conseils(f, P):
        print(f"  à dire dans la fiche : {c}")
    print(f"{len(lieux)} lieux, {len(reglages)} réglages ({' ; '.join(f'{p} : ' + ', '.join(vs) for p, vs in P.items())}), {time.monotonic() - debut:.0f} s"
          + ("" if "--croiser" in opt or len(P) < 2 else " ; un paramètre à la fois, --croiser pour les combinaisons"))
    print(f"Pour une personne : {os.path.join(dossier, 'index.html')}")
    sys.exit(1 if erreurs else 0)


if __name__ == "__main__":
    main()
