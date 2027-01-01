#!/usr/bin/env python3
"""The app's interface, alone, in a browser, for a person to use. Two states: in a window, resized by its edges within the page,
down to the minimum size allowed; and full screen. Nothing imitates a Mac.

    python3 method/window.py <app.json>                     open it: a single address per machine, every branch (workshop.py)
    python3 method/window.py --stop                         stop this server
    python3 method/window.py <app.json> --export=<folder>   write it as files, to publish as they are: a link is then enough
    python3 method/window.py <app.json> --real              connected to the real app, hidden, on the Mac where it is built
    … --port=<n>                                              this page alone, on this port, as long as the command runs

A file of the interface that changes shows at once, where you were; `?lieu=<name>` opens it in a scene of the recording. It is
the real interface, in front of the fake Mac, on the recorded data.

Its bar shows the changes waiting for a rebuild (pending.py), with a button to give the go."""
import hashlib, html, json, os, re, shutil, sys

import pending, interface, connect
from manifest import options

HERE = os.path.dirname(os.path.abspath(__file__))


def hashes(manifest):
    """What changed on disk: styles alone are replaced without reloading; a changed recording starts again from the start."""
    h = {"styles": hashlib.sha256(), "reste": hashlib.sha256(), "releve": hashlib.sha256()}
    l = [os.path.join(d, x) for d, _, y in os.walk(manifest.interface) for x in y]
    l += [manifest.path, *([manifest.rules] if manifest.rules else []), *manifest.fake_mac, *manifest.simulated_files(), *([manifest.link_adapter] if manifest.link_adapter else [])]
    for f in [*sorted(l), manifest.recording]:
        try:
            s = os.stat(f)
        except OSError:
            continue
        h["releve" if f == manifest.recording else "styles" if f.endswith(".css") else "reste"].update(f"{f} {s.st_mtime_ns} {s.st_size}\n".encode())
    return {k: v.hexdigest()[:16] for k, v in h.items()}


def measures(manifest, page, live=False):
    """What the page must know about the app: its name, its scenes, and what was measured on its real window."""
    r = manifest.read_recording()
    title = re.search(r"<title>(.*?)</title>", interface.entry_read(manifest).decode("utf-8", "replace"), re.S)
    scenes = [r["start"], *(l for l in r["scenes"] if l != r["start"])]
    return {"nom": html.unescape(title[1]).strip() if title and title[1].strip() else "Application", "page": page, "lieux": scenes,
            "feux": r["window"]["trafficLights"], "tailleMin": r["window"]["minSize"], "pleinEcran": manifest.full_screen,
            "simulations": manifest.simulations, "relie": manifest.connected, "mac": manifest.outside(),
            "aPart": detached(manifest, page), "vif": live, "taille": interface.shape_size(manifest, next(iter(manifest.shapes)))["size"]}


def detached(manifest, page):
    """The windows the app opens besides the main one: the object that says which are open, their page, their sizes."""
    base = page.rpartition("/")[0] + "/"
    l = [{"objet": x["object"], "page": base + x["entry"], "fermer": x.get("close"), **{k: manifest.window_of(scene)[n] for k, n in (("taille", "size"), ("tailleMin", "minSize"), ("feux", "trafficLights"))}}
         for scene, x in manifest.extra_windows.items() if x.get("object")]
    return [x for i, x in enumerate(l) if (x["objet"], x["page"]) not in [(y["objet"], y["page"]) for y in l[:i]]]


def files(manifest, page, live=False):
    with open(os.path.join(HERE, "window.html"), "rb") as d:
        page_html = d.read()
    # fenetre.html, the page's former address, still answers: a tab opened before keeps working.
    return {"window.html": page_html, "fenetre.html": page_html, "fenetre.json": json.dumps(measures(manifest, page, live), ensure_ascii=False).encode()}


def server(manifest, port=0, person=False, connection=None, version=None):
    """`person`: the page is opened by a person, their go is recorded. A session that drives can't give it to itself.
    `connection`: the real app, instead of the fake Mac. `version`: the hashes, read again by the page, which then keeps up to date."""
    if connection:
        manifest.connect()
    return interface.server(manifest, port, {**{"/essai/" + n: c for n, c in files(manifest, "/", bool(version)).items()}, **({"/essai/version.json": lambda: json.dumps(version()).encode()} if version else {}), "/essai/pending.json": lambda: pending.page(manifest, person),
                                                   # Its former address: a tab opened before keeps reading it.
                                                   "/essai/attente.json": lambda: pending.page(manifest, person)},
                             {**({"/essai/go": lambda x: pending.go(manifest, x["reperes"])} if person else {}), **({"/vrai": connection.answer} if connection else {})}, editing=bool(version))


def export(manifest, folder):
    folder = os.path.abspath(folder)
    if os.path.exists(folder) and os.listdir(folder) and not os.path.exists(os.path.join(folder, "fenetre.json")):
        sys.exit(f"✗ {folder} isn't empty, and isn't an export already made: nothing was written")
    if os.path.commonpath([folder, os.path.realpath(manifest.interface)]) == os.path.realpath(manifest.interface):
        sys.exit("✗ the export folder can't be inside the interface")

    def write(name, content):
        os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
        with open(os.path.join(folder, name), "wb") as d:
            d.write(content)
    f = files(manifest, "app/" + manifest.entry)
    write("index.html", f["window.html"])
    write("fenetre.json", f["fenetre.json"])
    write("pending.json", pending.page(manifest, False))
    for n, c in interface.parts(manifest, sort=True).items():
        write("essai/" + n, c)
    shutil.copytree(manifest.interface, os.path.join(folder, "app"), dirs_exist_ok=True)
    if manifest.composed:
        # The host page Düppel makes, next to the app's pages: it isn't in its interface.
        write("app/" + manifest.entry, interface.made_page(manifest, "../essai/"))
    for d, _, l in os.walk(os.path.join(folder, "app")):
        for x in (os.path.join(d, x) for x in l if x.endswith((".css", ".js", ".mjs"))):
            with open(x, "rb") as g:
                body = g.read()
            if (changed := interface.translated(manifest, body, x)) != body:
                write(os.path.relpath(x, folder), changed)
    absolute = []
    for d, _, l in os.walk(os.path.join(folder, "app")):
        for x in (x for x in l if x.endswith((".html", ".htm")) and not (manifest.composed and d == os.path.join(folder, "app") and x == manifest.entry)):
            name = os.path.relpath(os.path.join(d, x), folder).replace(os.sep, "/")
            with open(os.path.join(folder, name), "rb") as g:
                body = g.read()
            absolute += re.findall(rb"""(?:src|href)=["'](/[^/"'][^"']*)""", body)
            write(name, interface.headed(interface.translated(manifest, body, name), name == "app/" + manifest.entry, "../" * name.count("/") + "essai/"))
    print(f"The interface is written in {folder}: its page is index.html, the whole folder goes with it.")
    if absolute:
        print(f"✗ the interface names files from the root ({absolute[0].decode()}): they won't be found outside window.py's server")
    if s := manifest.symbols:
        # As the page asks for them, without extension: the browser recognises the image by its content.
        for x in sorted(os.listdir(s["folder"])) if os.path.isdir(s["folder"]) else []:
            with open(os.path.join(s["folder"], x), "rb") as g:
                body = g.read()
            for name in (x, x.removesuffix(".png")):
                write("app" + s["path"] + name, body)
    if manifest.served:
        print(f"  The images the app makes ({', '.join(manifest.served)}){', except its symbols,' if manifest.symbols else ''} will be missing from this export; window.py's server replaces them with a grey square.")
    return 1 if absolute else 0


def main():
    import workshop
    if sys.argv[1:] == ["--stop"]:
        sys.exit(workshop.stop())
    f, _, opt = options(__doc__)
    value = lambda name, default: next((o.split("=", 1)[1] for o in opt if o.startswith(f"--{name}=")), default)
    if folder := value("export", None):
        sys.exit(export(f, folder))
    if "--real" not in opt and value("port", None) is None:
        f.read_recording()
        sys.exit(workshop.open_page(f.path))
    connection = connect.Connection(f) if "--real" in opt else None
    try:
        s = server(f, int(value("port", 0)), person=True, connection=connection, version=lambda: hashes(f))
    except OSError as x:
        sys.exit(f"✗ port {value('port', 0)} can't be taken ({x.strerror}): without --port, Düppel finds one")
    if connection:
        print("Connected to the real app, hidden, on its made-up data." if connection.mac else f"The real app doesn't answer ({connection.reason}): the page is simulated. Reloading it tries again.")
    print(f"The interface: http://127.0.0.1:{s.server_address[1]}/essai/window.html", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if connection:
            connection.close()


if __name__ == "__main__":
    main()
