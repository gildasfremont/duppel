#!/usr/bin/env python3
"""La fenêtre refaite par Düppel, posée à côté d'une photo de la vraie fenêtre : mêmes lieux, mêmes tailles. Sans Mac.

    python3 methode/confronter.py <app.json> <photos> [lieux…]   les photos de cote_mac.py --photos=<photos>
    … --vers=<dossier>                                         où écrire ; sans, le dossier temporaire du poste

Pour une application dont le Swift assemble les pages (`fenetreFaite`). Chaque place du relevé (un lieu, une taille, en plein
écran ou non) qui a sa photo s'ouvre dans la fenêtre refaite. Deux écarts se mesurent, page par page :
  place  : le cadre où Düppel a posé la page, contre la place que dit le relevé, en points (le plus grand des quatre bords) ;
           une page en trop, en moins, ou visible d'un côté seulement se dit aussi ;
  rendu  : la part des points de la page qui diffèrent entre la photo et la fenêtre refaite (une teinte à plus de TEINTE).
Le rendu se montre, il ne se juge pas : la photo est faite par la vraie app, la fenêtre refaite par le navigateur d'essai.

Écrit des planches (la photo à gauche, la fenêtre refaite à droite, les écarts dessous), et une page (index.html) pour une
personne. Code de retour : 1 si une place diffère, si une page est vide sur sa photo, ou s'il n'y a aucune photo."""
import base64, html, json, os, shutil, sys, tempfile, threading, time

import interface, matieres, navigateur
from fiche import options

# Deux points diffèrent quand une de leurs trois teintes s'écarte de plus que ceci (sur 255) : l'anticrénelage seul reste dessous.
TEINTE = 24
# Combien de paires porte une planche, une par ligne.
PAR_PLANCHE = 6

LIRE = """() => [...document.querySelectorAll("body > iframe")].map((f) => {
  const r = f.getBoundingClientRect();
  return { cle: f.name, cadre: [r.x, r.y, r.width, r.height].map(Math.round), z: +f.style.zIndex || 0, visible: getComputedStyle(f).visibility !== "hidden" };
})"""

# Les deux images ramenées à la taille de la fenêtre, puis comptées page par page, dans le cadre du relevé.
RENDU = """async ([a, b, l, h, cadres, teinte]) => {
  const lire = async (u) => { const i = new Image(); i.src = u; await i.decode(); const c = new OffscreenCanvas(l, h), x = c.getContext("2d");
    x.drawImage(i, 0, 0, l, h); return x.getImageData(0, 0, l, h).data; };
  const [p, q] = [await lire(a), await lire(b)];
  return cadres.map(([x0, y0, w, hh]) => {
    let n = 0, d = 0, unie = true;
    for (let y = Math.max(0, y0); y < Math.min(h, y0 + hh); y++) for (let x = Math.max(0, x0); x < Math.min(l, x0 + w); x++) {
      const k = (y * l + x) * 4, o = (Math.max(0, y0) * l + Math.max(0, x0)) * 4; n++;
      if (Math.abs(p[k] - q[k]) > teinte || Math.abs(p[k + 1] - q[k + 1]) > teinte || Math.abs(p[k + 2] - q[k + 2]) > teinte) d++;
      if (p[k] !== p[o] || p[k + 1] !== p[o + 1] || p[k + 2] !== p[o + 2]) unie = false;
    }
    // Une page d'une seule teinte sur la photo n'a pas été dessinée : son écart de rendu ne dirait rien.
    return [n ? d / n : 0, unie];
  });
}"""

STYLE = """:root { color-scheme: light dark; } body { margin: 24px; font: 15px system-ui, sans-serif; background: light-dark(#d9dce1, #26282c); color: light-dark(#1f2328, #e8eaed); }
h1 { font-size: 24px; margin: 0 0 16px; } section { margin: 0 0 28px; } .deux { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; align-items: start; }
img { display: block; max-width: 100%; border-radius: 6px; } h2 { font-size: 17px; margin: 0 0 8px; } p { margin: 6px 0 0; } .faux { color: #c62828; font-weight: 600; }"""


def nom_de_photo(p):
    return f"{p['lieu']}-{p['taille'][0]}x{p['taille'][1]}{'-plein' if p['pleinEcran'] else ''}.png".replace(" ", "-")


def cle(p):
    return p["page"] + (f"|{p['sujet']}" if p.get("sujet") is not None else "")


def ecarts(voulues, posees):
    """Les écarts de place, page par page : [(clé, texte, faux)]."""
    v, d = {cle(p): p for p in voulues}, {p["cle"]: p for p in posees}
    for k in sorted(v.keys() | d.keys()):
        if k not in d:
            yield k, "absente de la fenêtre refaite", True
        elif k not in v:
            yield k, "posée, et le relevé ne la nomme pas", True
        elif v[k]["visible"] != d[k]["visible"]:
            yield k, f"{'visible' if v[k]['visible'] else 'cachée'} dans le relevé, {'visible' if d[k]['visible'] else 'cachée'} ici", True
        elif v[k]["visible"]:
            e = max(abs(a - b) for a, b in zip(v[k]["cadre"], d[k]["cadre"]))
            yield k, f"place à {e} pt", e > 0


def une(fiche, nav, adresse, p, photos, ecrans):
    f = interface.Fenetre(nav, fiche, adresse, p["lieu"], {"taille": p["taille"], "pleinEcran": p["pleinEcran"]}, None)
    try:
        posees, sure = f.page.evaluate(LIRE), f.page.evaluate("window.PLACES?.verifiees")
        refaite = matieres.photo(f.page, macos=(sans := []), animations="disabled", caret="hide")
    finally:
        f.page.close()
    nom = nom_de_photo(p)
    with open(os.path.join(ecrans, "refaite-" + nom), "wb") as d:
        d.write(refaite)
    shutil.copyfile(os.path.join(photos, nom), os.path.join(ecrans, "photo-" + nom))
    vues = [x for x in p["pages"] if x["visible"]]
    url = lambda b: "data:image/png;base64," + base64.b64encode(b).decode()
    with open(os.path.join(photos, nom), "rb") as d:
        photo = d.read()
    t = nav.new_page()
    try:
        rendu = t.evaluate(RENDU, [url(photo), url(refaite), *p["taille"], [x["cadre"] for x in vues], TEINTE])
    finally:
        t.close()
    return {"nom": nom, "sure": sure, "sans": sans, "place": list(ecarts(p["pages"], posees)), "rendu": [(cle(x), r) for x, (r, _) in zip(vues, rendu)],
            "vides": [cle(x) for x, (_, unie) in zip(vues, rendu) if unie]}


def titre(p):
    return f"{p['lieu']}, {p['taille'][0]}×{p['taille'][1]}" + (" en plein écran" if p["pleinEcran"] else "")


def lignes(r):
    yield ("places : " + ", ".join(f"{k} {t}" for k, t, _ in r["place"]), any(x[2] for x in r["place"]))
    yield ("rendu : " + ", ".join(f"{k} {v:.1%}" for k, v in r["rendu"]), False)
    yield from ((x, False) for x in r["sans"])
    if not r["sure"]:
        yield ("la fenêtre refaite dit ses places non vérifiées", True)
    if r["vides"]:
        yield ("vide sur la photo, d'une seule teinte : " + ", ".join(r["vides"]), True)


def page(titre_page, paires, vers, prefixe=""):
    with open(vers, "w", encoding="utf-8") as d:
        d.write(f"<!doctype html><meta charset=utf-8><title>{html.escape(titre_page)}</title><style>{STYLE}</style><h1>{html.escape(titre_page)}</h1>"
                + "".join(f"<section><h2>{html.escape(titre(p))}</h2><div class=deux><img src='{prefixe}ecrans/photo-{r['nom']}' alt='vraie fenêtre'>"
                          f"<img src='{prefixe}ecrans/refaite-{r['nom']}' alt='fenêtre refaite'></div>"
                          + "".join(f"<p{' class=faux' if faux else ''}>{html.escape(t)}</p>" for t, faux in lignes(r)) + "</section>" for p, r in paires))


def planche(nav, titre_page, paires, dossier, vers):
    la = os.path.join(dossier, f".{os.path.basename(vers)}.html")
    page(titre_page, paires, la)
    p = nav.new_page(viewport={"width": 1800, "height": 600})
    try:
        p.goto("file://" + interface.quote(la))
        p.wait_for_function("[...document.images].every((i) => i.complete && i.naturalWidth)")
        p.screenshot(path=vers, full_page=True)
    finally:
        p.close()
        os.remove(la)


def main():
    f, mots, opt = options(__doc__)
    vers = next((o.split("=", 1)[1] for o in opt if o.startswith("--vers=")), None)
    if x := [o for o in opt if not o.startswith("--vers=")]:
        sys.exit(f"✗ option inconnue : {', '.join(x)}")
    if not f.assemblee:
        sys.exit("✗ la fiche n'a pas de fenetreFaite : sa fenêtre est une seule page, il n'y a rien à refaire")
    if not mots or not os.path.isdir(mots[0]):
        sys.exit("✗ il faut le dossier des photos : python3 methode/cote_mac.py <app.json> --photos=<dossier>, sur le Mac")
    photos, lieux = os.path.abspath(mots[0]), mots[1:]
    toutes = [p for p in f.releve_lu().get("places", []) if not lieux or p["lieu"] in lieux]
    places = [p for p in toutes if os.path.exists(os.path.join(photos, nom_de_photo(p)))]
    if not places:
        sys.exit(f"✗ aucune photo de {photos} ne répond à une place du relevé ({len(toutes)} places)")

    dossier = os.path.abspath(vers or os.path.join(tempfile.gettempdir(), "duppel-confronter-" + interface.hashlib.sha256(f.chemin.encode()).hexdigest()[:12]))
    marque = os.path.join(dossier, ".confronter")
    if os.path.isdir(dossier) and os.listdir(dossier) and not os.path.exists(marque):
        sys.exit(f"✗ {dossier} n'est pas vide, et n'est pas une confrontation déjà faite : rien n'a été écrit")
    shutil.rmtree(dossier, ignore_errors=True)
    os.makedirs(os.path.join(dossier, "ecrans"), mode=0o700)
    open(marque, "w").close()

    navigateur.assurer()
    debut, s = time.monotonic(), interface.serveur(f)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    nav = interface.navigateur_du_processus()
    paires = [(p, une(f, nav, f"http://127.0.0.1:{s.server_address[1]}", p, photos, os.path.join(dossier, "ecrans"))) for p in places]
    nom = f.assemblee["titre"] or os.path.basename(f.chemin)
    planches = []
    for i in range(0, len(paires), PAR_PLANCHE):
        la = os.path.join(dossier, f"planche-{i // PAR_PLANCHE + 1:02}.png")
        planche(nav, f"{nom} : vraie fenêtre, fenêtre refaite ({i // PAR_PLANCHE + 1} sur {-(-len(paires) // PAR_PLANCHE)})", paires[i:i + PAR_PLANCHE], dossier, la)
        planches.append(la)
    page(f"{nom} : vraie fenêtre, fenêtre refaite", paires, os.path.join(dossier, "index.html"))

    fausses = [(p, r) for p, r in paires if any(x[2] for x in r["place"])]
    for p, r in fausses:
        print(f"✗ {titre(p)} : " + ", ".join(f"{k} {t}" for k, t, faux in r["place"] if faux))
    pire = {}
    for _, r in paires:
        for k, v in r["rendu"]:
            pire[k] = max(pire.get(k, 0), v)
    print(f"{len(paires)} places confrontées sur {len(toutes)} relevées, {len(fausses)} avec une place qui diffère, {time.monotonic() - debut:.0f} s")
    print("  rendu, la plus grande part de points qui diffèrent : " + ", ".join(f"{k} {v:.1%}" for k, v in sorted(pire.items())))
    if n := sum(not r["sure"] for _, r in paires):
        print(f"  {n} place(s) dites non vérifiées par la fenêtre refaite")
    for p, r in paires:
        if r["vides"]:
            print(f"✗ {titre(p)} : photo vide pour {', '.join(r['vides'])}, la vraie page n'y était pas dessinée")
    for la in planches:
        print(f"     image {la}")
    print(f"Pour une personne : {os.path.join(dossier, 'index.html')}")
    sys.exit(1 if fausses or any(r["vides"] for _, r in paires) else 0)


if __name__ == "__main__":
    main()
