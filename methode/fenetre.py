#!/usr/bin/env python3
"""L'interface de l'application, seule, dans un navigateur, pour qu'une personne s'en serve. Deux états : en fenêtre, redimensionnée
par ses bords dans la page, jusqu'à la plus petite taille permise ; et en pleine taille. Rien n'imite un Mac.

    python3 methode/fenetre.py <app.json>                        l'ouvrir : une seule adresse par poste, toutes les branches (atelier.py)
    python3 methode/fenetre.py --arreter                         fermer ce serveur
    python3 methode/fenetre.py <app.json> --exporter=<dossier>   l'écrire en fichiers, à publier tels quels : un lien suffit alors
    python3 methode/fenetre.py <app.json> --vrai                 reliée à la vraie app, cachée, sur le Mac où elle est compilée
    … --port=<n>                                                 cette page seule, sur ce port, tant que la commande tourne

Un fichier de l'interface qui change se voit tout de suite, là où l'on était ; `?lieu=<nom>` l'ouvre dans un lieu du relevé. C'est la vraie
interface, devant le faux Mac, sur les données du relevé.

Sa barre montre les modifications qui attendent une recompilation (attente.py), avec un bouton pour donner le go."""
import hashlib, html, json, os, re, shutil, sys

import attente, interface, relier
from fiche import options

ICI = os.path.dirname(os.path.abspath(__file__))


def empreintes(fiche):
    """Ce qui a changé sur le disque : les styles seuls se remplacent sans recharger ; un relevé changé fait repartir du départ."""
    h = {"styles": hashlib.sha256(), "reste": hashlib.sha256(), "releve": hashlib.sha256()}
    l = [os.path.join(d, x) for d, _, y in os.walk(fiche.interface) for x in y]
    l += [fiche.chemin, *([fiche.regles] if fiche.regles else []), *fiche.faux_mac, *fiche.fichiers_simules(), *([fiche.lien_traduction] if fiche.lien_traduction else [])]
    for f in [*sorted(l), fiche.releve]:
        try:
            s = os.stat(f)
        except OSError:
            continue
        h["releve" if f == fiche.releve else "styles" if f.endswith(".css") else "reste"].update(f"{f} {s.st_mtime_ns} {s.st_size}\n".encode())
    return {k: v.hexdigest()[:16] for k, v in h.items()}


def mesures(fiche, page, vif=False):
    """Ce que la page doit savoir de l'app : son nom, ses lieux, et ce qui a été mesuré sur sa vraie fenêtre."""
    r = fiche.releve_lu()
    titre = re.search(r"<title>(.*?)</title>", interface.entree_lue(fiche).decode("utf-8", "replace"), re.S)
    lieux = [r["depart"], *(l for l in r["lieux"] if l != r["depart"])]
    return {"nom": html.unescape(titre[1]).strip() if titre and titre[1].strip() else "Application", "page": page, "lieux": lieux,
            "feux": r["fenetre"]["feux"], "tailleMin": r["fenetre"]["tailleMin"], "pleinEcran": fiche.plein_ecran,
            "simulations": fiche.simulations, "relie": fiche.relie, "mac": fiche.au_dehors(),
            "aPart": a_part(fiche, page), "vif": vif, "taille": interface.taille_dite(fiche, next(iter(fiche.formes)))["taille"]}


def a_part(fiche, page):
    """Les fenêtres que l'app ouvre en plus de la principale : l'objet qui dit lesquelles sont ouvertes, leur page, leurs tailles."""
    ou = page.rpartition("/")[0] + "/"
    l = [{"objet": x["objet"], "page": ou + x["entree"], "fermer": x.get("fermer"), **{k: fiche.fenetre_de(lieu)[k] for k in ("taille", "tailleMin", "feux")}}
         for lieu, x in fiche.a_part.items() if x.get("objet")]
    return [x for i, x in enumerate(l) if (x["objet"], x["page"]) not in [(y["objet"], y["page"]) for y in l[:i]]]


def fichiers(fiche, page, vif=False):
    with open(os.path.join(ICI, "fenetre.html"), "rb") as d:
        return {"fenetre.html": d.read(), "fenetre.json": json.dumps(mesures(fiche, page, vif), ensure_ascii=False).encode()}


def serveur(fiche, port=0, personne=False, liaison=None, version=None):
    """`personne` : la page est ouverte par une personne, son go s'enregistre. Une session qui pilote ne peut pas se le donner.
    `liaison` : la vraie application, à la place du faux Mac. `version` : les empreintes, relues par la page, qui se tient alors à jour."""
    if liaison:
        fiche.relier()
    return interface.serveur(fiche, port, {**{"/essai/" + n: c for n, c in fichiers(fiche, "/", bool(version)).items()}, **({"/essai/version.json": lambda: json.dumps(version()).encode()} if version else {}), "/essai/attente.json": lambda: attente.page(fiche, personne)},
                             {**({"/essai/go": lambda x: attente.go(fiche, x["reperes"])} if personne else {}), **({"/vrai": liaison.repondre} if liaison else {})}, vif=bool(version))


def exporter(fiche, vers):
    vers = os.path.abspath(vers)
    if os.path.exists(vers) and os.listdir(vers) and not os.path.exists(os.path.join(vers, "fenetre.json")):
        sys.exit(f"✗ {vers} n'est pas vide, et n'est pas un export déjà fait : rien n'a été écrit")
    if os.path.commonpath([vers, os.path.realpath(fiche.interface)]) == os.path.realpath(fiche.interface):
        sys.exit("✗ le dossier d'export ne peut pas être dans l'interface")

    def ecrire(nom, contenu):
        os.makedirs(os.path.dirname(os.path.join(vers, nom)), exist_ok=True)
        with open(os.path.join(vers, nom), "wb") as d:
            d.write(contenu)
    f = fichiers(fiche, "app/" + fiche.entree)
    ecrire("index.html", f["fenetre.html"])
    ecrire("fenetre.json", f["fenetre.json"])
    ecrire("attente.json", attente.page(fiche, False))
    for n, c in interface.pieces(fiche, sort=True).items():
        ecrire("essai/" + n, c)
    shutil.copytree(fiche.interface, os.path.join(vers, "app"), dirs_exist_ok=True)
    if fiche.assemblee:
        # La page hôte que Düppel fabrique, à côté des pages de l'app : elle n'est pas dans son interface.
        ecrire("app/" + fiche.entree, interface.page_faite(fiche, "../essai/"))
    for d, _, l in os.walk(os.path.join(vers, "app")):
        for x in (os.path.join(d, x) for x in l if x.endswith((".css", ".js", ".mjs"))):
            with open(x, "rb") as g:
                corps = g.read()
            if (neuf := interface.traduite(fiche, corps, x)) != corps:
                ecrire(os.path.relpath(x, vers), neuf)
    absolus = []
    for d, _, l in os.walk(os.path.join(vers, "app")):
        for x in (x for x in l if x.endswith((".html", ".htm")) and not (fiche.assemblee and d == os.path.join(vers, "app") and x == fiche.entree)):
            nom = os.path.relpath(os.path.join(d, x), vers).replace(os.sep, "/")
            with open(os.path.join(vers, nom), "rb") as g:
                corps = g.read()
            absolus += re.findall(rb"""(?:src|href)=["'](/[^/"'][^"']*)""", corps)
            ecrire(nom, interface.coiffee(interface.traduite(fiche, corps, nom), nom == "app/" + fiche.entree, "../" * nom.count("/") + "essai/"))
    print(f"L'interface est écrite dans {vers} : sa page est index.html, tout le dossier va avec elle.")
    if absolus:
        print(f"✗ l'interface nomme des fichiers depuis la racine ({absolus[0].decode()}) : ils ne se trouveront pas hors du serveur de fenetre.py")
    if s := fiche.symboles:
        # Tels que la page les demande, sans extension : le navigateur reconnaît l'image à son contenu.
        for x in sorted(os.listdir(s["dossier"])) if os.path.isdir(s["dossier"]) else []:
            with open(os.path.join(s["dossier"], x), "rb") as g:
                corps = g.read()
            for nom in (x, x.removesuffix(".png")):
                ecrire("app" + s["chemin"] + nom, corps)
    if fiche.servis:
        print(f"  Les images que l'app fabrique ({', '.join(fiche.servis)}){', sauf ses symboles,' if fiche.symboles else ''} manqueront dans cet export ; le serveur de fenetre.py les remplace par un carré gris.")
    return 1 if absolus else 0


def main():
    import atelier
    if sys.argv[1:] == ["--arreter"]:
        sys.exit(atelier.arreter())
    f, _, opt = options(__doc__)
    val = lambda nom, sinon: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{nom}=")), sinon)
    if vers := val("exporter", None):
        sys.exit(exporter(f, vers))
    if "--vrai" not in opt and val("port", None) is None:
        f.releve_lu()
        sys.exit(atelier.ouvrir(f.chemin))
    liaison = relier.Liaison(f) if "--vrai" in opt else None
    try:
        s = serveur(f, int(val("port", 0)), personne=True, liaison=liaison, version=lambda: empreintes(f))
    except OSError as x:
        sys.exit(f"✗ le port {val('port', 0)} ne se prend pas ({x.strerror}) : sans --port, Düppel en trouve un")
    if liaison:
        print("Reliée à la vraie app, cachée, sur ses données fictives." if liaison.mac else f"La vraie app ne répond pas ({liaison.raison}) : la page est simulée. La recharger réessaie.")
    print(f"L'interface : http://127.0.0.1:{s.server_address[1]}/essai/fenetre.html", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if liaison:
            liaison.fermer()


if __name__ == "__main__":
    main()
