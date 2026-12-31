#!/usr/bin/env python3
"""The app's interface, alone, in a browser, for a person to use. Two states: in a window, resized by its edges within the page,
down to the minimum size allowed; and full screen. Nothing imitates a Mac.

    python3 methode/window.py <app.json>                     open it: a single address per machine, every branch (workshop.py)
    python3 methode/window.py --stop                         stop this server
    python3 methode/window.py <app.json> --export=<folder>   write it as files, to publish as they are: a link is then enough
    python3 methode/window.py <app.json> --real              connected to the real app, hidden, on the Mac where it is built
    … --port=<n>                                              this page alone, on this port, as long as the command runs

A file of the interface that changes shows at once, where you were; `?lieu=<name>` opens it in a scene of the recording. It is
the real interface, in front of the fake Mac, on the recorded data.

Its bar shows the changes waiting for a rebuild (pending.py), with a button to give the go."""
import hashlib, html, json, os, re, shutil, sys

import pending as attente, interface, connect as relier
from manifest import options

ICI = os.path.dirname(os.path.abspath(__file__))


def empreintes(fiche):
    """What changed on disk: styles alone are replaced without reloading; a changed recording starts again from the start."""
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
    """What the page must know about the app: its name, its scenes, and what was measured on its real window."""
    r = fiche.releve_lu()
    titre = re.search(r"<title>(.*?)</title>", interface.entree_lue(fiche).decode("utf-8", "replace"), re.S)
    lieux = [r["start"], *(l for l in r["scenes"] if l != r["start"])]
    return {"nom": html.unescape(titre[1]).strip() if titre and titre[1].strip() else "Application", "page": page, "lieux": lieux,
            "feux": r["window"]["trafficLights"], "tailleMin": r["window"]["minSize"], "pleinEcran": fiche.plein_ecran,
            "simulations": fiche.simulations, "relie": fiche.relie, "mac": fiche.au_dehors(),
            "aPart": a_part(fiche, page), "vif": vif, "taille": interface.taille_dite(fiche, next(iter(fiche.formes)))["size"]}


def a_part(fiche, page):
    """The windows the app opens besides the main one: the object that says which are open, their page, their sizes."""
    ou = page.rpartition("/")[0] + "/"
    l = [{"objet": x["object"], "page": ou + x["entry"], "fermer": x.get("close"), **{k: fiche.fenetre_de(lieu)[n] for k, n in (("taille", "size"), ("tailleMin", "minSize"), ("feux", "trafficLights"))}}
         for lieu, x in fiche.a_part.items() if x.get("object")]
    return [x for i, x in enumerate(l) if (x["objet"], x["page"]) not in [(y["objet"], y["page"]) for y in l[:i]]]


def fichiers(fiche, page, vif=False):
    with open(os.path.join(ICI, "window.html"), "rb") as d:
        page_html = d.read()
    # fenetre.html, the page's former address, still answers: a tab opened before keeps working.
    return {"window.html": page_html, "fenetre.html": page_html, "fenetre.json": json.dumps(mesures(fiche, page, vif), ensure_ascii=False).encode()}


def serveur(fiche, port=0, personne=False, liaison=None, version=None):
    """`personne`: the page is opened by a person, their go is recorded. A session that drives can't give it to itself.
    `liaison`: the real app, instead of the fake Mac. `version`: the hashes, read again by the page, which then keeps up to date."""
    if liaison:
        fiche.relier()
    return interface.serveur(fiche, port, {**{"/essai/" + n: c for n, c in fichiers(fiche, "/", bool(version)).items()}, **({"/essai/version.json": lambda: json.dumps(version()).encode()} if version else {}), "/essai/pending.json": lambda: attente.page(fiche, personne),
                                                   # Its former address: a tab opened before keeps reading it.
                                                   "/essai/attente.json": lambda: attente.page(fiche, personne)},
                             {**({"/essai/go": lambda x: attente.go(fiche, x["reperes"])} if personne else {}), **({"/vrai": liaison.repondre} if liaison else {})}, vif=bool(version))


def exporter(fiche, vers):
    vers = os.path.abspath(vers)
    if os.path.exists(vers) and os.listdir(vers) and not os.path.exists(os.path.join(vers, "fenetre.json")):
        sys.exit(f"✗ {vers} isn't empty, and isn't an export already made: nothing was written")
    if os.path.commonpath([vers, os.path.realpath(fiche.interface)]) == os.path.realpath(fiche.interface):
        sys.exit("✗ the export folder can't be inside the interface")

    def ecrire(nom, contenu):
        os.makedirs(os.path.dirname(os.path.join(vers, nom)), exist_ok=True)
        with open(os.path.join(vers, nom), "wb") as d:
            d.write(contenu)
    f = fichiers(fiche, "app/" + fiche.entree)
    ecrire("index.html", f["window.html"])
    ecrire("fenetre.json", f["fenetre.json"])
    ecrire("pending.json", attente.page(fiche, False))
    for n, c in interface.pieces(fiche, sort=True).items():
        ecrire("essai/" + n, c)
    shutil.copytree(fiche.interface, os.path.join(vers, "app"), dirs_exist_ok=True)
    if fiche.assemblee:
        # The host page Düppel makes, next to the app's pages: it isn't in its interface.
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
    print(f"The interface is written in {vers}: its page is index.html, the whole folder goes with it.")
    if absolus:
        print(f"✗ the interface names files from the root ({absolus[0].decode()}): they won't be found outside window.py's server")
    if s := fiche.symboles:
        # As the page asks for them, without extension: the browser recognises the image by its content.
        for x in sorted(os.listdir(s["folder"])) if os.path.isdir(s["folder"]) else []:
            with open(os.path.join(s["folder"], x), "rb") as g:
                corps = g.read()
            for nom in (x, x.removesuffix(".png")):
                ecrire("app" + s["path"] + nom, corps)
    if fiche.servis:
        print(f"  The images the app makes ({', '.join(fiche.servis)}){', except its symbols,' if fiche.symboles else ''} will be missing from this export; window.py's server replaces them with a grey square.")
    return 1 if absolus else 0


def main():
    import workshop as atelier
    if sys.argv[1:] == ["--stop"]:
        sys.exit(atelier.arreter())
    f, _, opt = options(__doc__)
    val = lambda nom, sinon: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{nom}=")), sinon)
    if vers := val("export", None):
        sys.exit(exporter(f, vers))
    if "--real" not in opt and val("port", None) is None:
        f.releve_lu()
        sys.exit(atelier.ouvrir(f.chemin))
    liaison = relier.Liaison(f) if "--real" in opt else None
    try:
        s = serveur(f, int(val("port", 0)), personne=True, liaison=liaison, version=lambda: empreintes(f))
    except OSError as x:
        sys.exit(f"✗ port {val('port', 0)} can't be taken ({x.strerror}): without --port, Düppel finds one")
    if liaison:
        print("Connected to the real app, hidden, on its made-up data." if liaison.mac else f"The real app doesn't answer ({liaison.raison}): the page is simulated. Reloading it tries again.")
    print(f"The interface: http://127.0.0.1:{s.server_address[1]}/essai/window.html", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if liaison:
            liaison.fermer()


if __name__ == "__main__":
    main()
