#!/usr/bin/env python3
"""Every screen of the interface at a glance: each scene of the recording, in each setting the app declares. No Mac needed.

    python3 methode/tour.py <app.json> [scenes…]       every scene, or those
    … --pin=<setting>=<value>[,<setting>=<value>]         start from these values: --pin=language=en-US,size=smallest
    … --combine                                           every combination; without, a single setting changes at a time
    … --out=<folder>                                      where to write; without, the machine's temporary folder
    … --parallel=<n>                                      how many windows at the same time

The settings are those of the manifest (`settings`, and `shapes` for the size), as many as the app wants, plus those every
browser knows when the interface takes them into account (theme, contrast). Each value gives a view. A screen already shown,
to the pixel, isn't shown twice; a setting that changes nothing is reported.

Writes contact sheets, for a session, and a page (index.html) for a person. The tool shows, it doesn't judge the layout.
Exit code: 1 if a screen raised an error."""
import html, itertools, json, multiprocessing, os, re, shutil, sys, tempfile, threading, time
from concurrent.futures import ProcessPoolExecutor

import compare as comparer, interface, browser as navigateur
from manifest import Fiche, options, setting_renamed

# How many screens a contact sheet holds, three across: beyond that, the words can't be read on it.
PAR_PLANCHE = 12

STYLE = """:root { color-scheme: light dark; } body { margin: 24px; font: 15px system-ui, sans-serif; background: light-dark(#d9dce1, #26282c); color: light-dark(#1f2328, #e8eaed); }
h1 { font-size: 24px; margin: 0 0 16px; } main { display: grid; grid-template-columns: repeat(COLONNES); gap: 20px; align-items: start; }
figure { margin: 0; min-width: 0; } figure img { display: block; max-width: 100%; max-height: 460px; border-radius: 6px; } figcaption { padding: 6px 0 0; font-weight: 600; }"""


def une(chemin, lieu, adresse, dossier, reglage, formes):
    """A scene in a setting: one opening, then each window shape asked for."""
    fiche = Fiche(chemin)
    f = interface.Fenetre(interface.navigateur_du_processus(fiche.moteur), fiche, adresse, lieu, interface.taille_dite(fiche, formes[0], lieu), None, reglage=reglage)
    vus = comparer.dans_les_formes(fiche, f, formes, dossier)
    f.page.close()
    return {forme: (v["image"], [m[1] for m in v["mots"] if m[0] == "erreur"]) for forme, v in vus.items()}


def planche(titre, ecrans, dossier, vers):
    """[(scene, image)] on a single image."""
    p = interface.navigateur_du_processus().new_page(viewport={"width": 2000, "height": 600})
    page = os.path.join(dossier, f".{os.path.basename(vers)}.html")
    try:
        with open(page, "w", encoding="utf-8") as d:
            d.write(f"<meta charset=utf-8><style>{STYLE.replace('COLONNES', '3, 1fr')}</style><h1>{html.escape(titre)}</h1><main>"
                    + "".join(f"<figure><img src='ecrans/{i}'><figcaption>{html.escape(l)}</figcaption></figure>" for l, i in ecrans) + "</main>")
        p.goto("file://" + interface.quote(page))
        # An image not decoded yet leaves a blank cell: we wait until they all are, never for a delay.
        p.wait_for_function("[...document.images].every((i) => i.complete && i.naturalWidth)")
        p.screenshot(path=vers, full_page=True)
    finally:
        p.close()
        os.remove(page)


def page_entiere(nom, vues, dossier):
    """A person's page: one view at a time, and the screen at real size in one click."""
    donnees = json.dumps([{"nom": n, "ecrans": e, "pareils": k} for n, e, k in vues], ensure_ascii=False).replace("<", "\\u003c")
    with open(os.path.join(dossier, "index.html"), "w", encoding="utf-8") as d:
        d.write(f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{html.escape(nom)}, screens</title>
<style>{STYLE.replace('COLONNES', 'auto-fill, minmax(min(100%, 420px), 1fr)')} nav {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 16px; }} button {{ font: inherit; padding: 6px 12px; }} button[aria-pressed=true] {{ font-weight: 700; outline: 2px solid; }}</style></head>
<body><h1>{html.escape(nom)}, screens</h1><nav></nav><p></p><main></main><script>
const vues = {donnees}, nav = document.querySelector("nav"), main = document.querySelector("main");
const montrer = (v) => {{
  [...nav.children].forEach((b, i) => b.setAttribute("aria-pressed", vues[i] === v));
  document.querySelector("p").textContent = v.pareils ? `${{v.pareils}} other screen(s), the same as in an earlier view` : "";
  main.replaceChildren(...v.ecrans.map(([lieu, image]) => {{
    const f = document.createElement("figure"), a = document.createElement("a"), i = new Image(), c = document.createElement("figcaption");
    a.href = i.src = "ecrans/" + image; a.target = "_blank"; i.alt = lieu; c.textContent = lieu; a.append(i); f.append(a, c); return f;
  }}));
}};
nav.append(...vues.map((v) => {{ const b = document.createElement("button"); b.textContent = v.nom; b.onclick = () => montrer(v); return b; }}));
montrer(vues[0]);
</script></body></html>""")


def conseils(f, P):
    """What the interface shows of its settings, and the manifest doesn't say."""
    t = "\n".join(f.textes())
    if "language" not in P and re.search(r"navigator\.languages?\b", t):
        yield "the interface follows the browser's language, and the manifest doesn't say which: settings, language"
    largeurs = [interface.taille_dite(f, x)["size"][0] for x in f.formes]
    seuils = {round(float(n) * (1 if u == "px" else 16)): sens for sens, n, u in re.findall(r"@media[^{]*?\((max|min)-width:\s*([\d.]+)(px|r?em)\)", t)}
    for s, sens in sorted(seuils.items()):
        if s < f.releve_lu()["window"]["minSize"][0]:
            continue  # the window doesn't go down that far
        dessous = [l for l in largeurs if (l <= s if sens == "max" else l < s)]
        if len(dessous) in (0, len(largeurs)):
            yield f"the layout changes at {s} px, and all the manifest's sizes are {'above' if not dessous else 'below'}"


def main():
    f, mots, opt = options(__doc__)
    val = lambda nom, sinon=None: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{nom}=")), sinon)
    if x := [o for o in opt if o != "--combine" and not re.match(r"--(pin|out|parallel)=.", o)]:
        sys.exit(f"✗ unknown option, or without a value: {', '.join(x)}")
    lieux = list(f.releve_lu()["scenes"])
    if x := [l for l in mots if l not in lieux]:
        sys.exit(f"✗ not a scene of the recording: {', '.join(x)}. Scenes: {', '.join(lieux)}")
    lieux = [l for l in lieux if not mots or l in mots]
    P = {"size": list(f.formes), **{p: list(vs) for p, vs in f.parametres().items()}}
    depart = {p: vs[0] for p, vs in P.items()}
    for x in filter(None, (val("pin") or "").split(",")):
        p, v = setting_renamed(*x.partition("=")[::2])
        if v not in P.get(p, []):
            sys.exit(f"✗ \"{x}\": " + (f"{p} is one of {', '.join(P[p])}" if p in P else f"the settings are {', '.join(P)}"))
        depart[p], P[p] = v, [v]
    if "--combine" in opt:
        reglages = [dict(zip(P, c)) for c in itertools.product(*P.values())]
        reglages.sort(key=lambda r: r != depart)
    else:
        reglages = [depart, *({**depart, p: v} for p, vs in P.items() for v in vs if v != depart[p])]
    dit = lambda r: ", ".join(r.values()) if r == depart or "--combine" in opt else next(f"{p}: {v}" for p, v in r.items() if v != depart[p])

    dossier = os.path.abspath(val("out", os.path.join(tempfile.gettempdir(), "duppel-visite-" + interface.hashlib.sha256(f.chemin.encode()).hexdigest()[:12])))
    marque = os.path.join(dossier, ".visite")
    if os.path.isdir(dossier) and os.listdir(dossier) and not os.path.exists(marque):
        sys.exit(f"✗ {dossier} isn't empty, and isn't a tour already made: nothing was written")
    shutil.rmtree(dossier, ignore_errors=True)
    os.makedirs(os.path.join(dossier, "ecrans"), mode=0o700)
    open(marque, "w").close()

    navigateur.assurer()
    navigateur.assurer(f.moteur)
    debut, s = time.monotonic(), interface.serveur(f)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    adresse = f"http://127.0.0.1:{s.server_address[1]}"
    n = int(val("parallel", 2 * (os.cpu_count() or 2) if sys.platform == "linux" else 2))
    # One opening serves every size of the same setting.
    par = {}
    for r in reglages:
        par.setdefault(json.dumps({p: v for p, v in r.items() if p != "size"}), []).append(r["size"])
    erreurs, vues, planches, montres = {}, [], [], set()
    with ProcessPoolExecutor(n, multiprocessing.get_context("spawn")) as fils:
        travaux = {(cle, l): fils.submit(une, f.chemin, l, adresse, os.path.join(dossier, "ecrans"), json.loads(cle), formes) for cle, formes in par.items() for l in lieux}
        vu = lambda r, l: travaux[json.dumps({p: v for p, v in r.items() if p != "size"}), l].result()[r["size"]]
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
                planches.append((k, la, fils.submit(planche, nom + (f" ({i} of {len(tas)})" if len(tas) > 1 else ""), t, dossier, la)))
        for _, _, t in planches:
            t.result()
    page_entiere(os.path.basename(f.interface) if not (m := re.search(r"<title>(.+?)</title>", interface.entree_lue(f).decode("utf-8", "replace"))) else html.unescape(m[1]), [v for v in vues if v[1]], dossier)

    for k, (nom, ecrans, pareils) in enumerate(vues, 1):
        print(f"V{k} {nom}: " + (f"{len(ecrans)} screens" + (f", {pareils} already shown above" if pareils else "") if ecrans else "✗ no further screen: this setting changes nothing"))
        for _, la, _ in (x for x in planches if x[0] == k):
            print(f"     image {la}")
    memes = {}
    for l, i in vues[0][1]:
        memes.setdefault(i, []).append(l)
    for x in (x for x in memes.values() if len(x) > 1):
        print(f"  the same screen under several scenes: {', '.join(x)}")
    for e, ou in erreurs.items():
        print(f"✗ error: {e}\n     in {', '.join(ou[:4])}" + (f" and {len(ou) - 4} more" if len(ou) > 4 else ""))
    for c in conseils(f, P):
        print(f"  to state in the manifest: {c}")
    print(f"{len(lieux)} scenes, {len(reglages)} settings ({'; '.join(f'{p}: ' + ', '.join(vs) for p, vs in P.items())}), {time.monotonic() - debut:.0f} s"
          + ("" if "--combine" in opt or len(P) < 2 else "; one setting at a time, --combine for the combinations"))
    print(f"For a person: {os.path.join(dossier, 'index.html')}")
    sys.exit(1 if erreurs else 0)


if __name__ == "__main__":
    main()
