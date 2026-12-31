"""WebKit, le moteur de Safari et des WKWebView, piloté par Playwright ; Chromium, celui d'Electron, pour une app faite avec
Electron (`moteur` de la fiche). Sous Linux, ce qui manque s'installe seul ; sur un Mac,
rien ne s'installe sans le dire.

WebKit vient du site de Playwright. Si le réseau du poste le refuse, il vient de l'image Docker officielle de Playwright, que
Microsoft publie sur son registre : le même binaire, sans Docker. Beaucoup de postes du cloud n'ouvrent que les registres."""
import functools, getpass, hashlib, importlib, importlib.metadata, json, os, platform, shutil, subprocess, sys, tarfile, tempfile, urllib.request

A_LA_MAIN = "python3 -m pip install playwright && python3 -m playwright install webkit"


REGISTRE = "https://mcr.microsoft.com/v2/playwright/python"


def _manque(moteur="webkit"):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "playwright"
    with sync_playwright() as p:
        return None if os.path.exists(getattr(p, moteur).executable_path) else moteur


class _Lu:
    """Un flux qui se lit une fois, et dont l'empreinte se calcule au passage."""
    def __init__(self, flux):
        self.flux, self.empreinte = flux, hashlib.sha256()

    def read(self, n=-1):
        b = self.flux.read(n)
        self.empreinte.update(b)
        return b


def _du_registre(chemin):
    genres = ("application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json",
              "application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.v2+json")
    return urllib.request.urlopen(urllib.request.Request(f"{REGISTRE}/{chemin}", headers={"Accept": ", ".join(genres)}), timeout=60)


def _depuis_image():
    """Le dossier de WebKit, et lui seul, pris dans l'image de la même version de Playwright et de la même distribution."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        voulu = os.path.dirname(p.webkit.executable_path)
    version, nom = importlib.metadata.version("playwright"), platform.freedesktop_os_release().get("VERSION_CODENAME", "")
    puce = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())
    print(f"· le site de Playwright est refusé : WebKit se prend dans l'image {REGISTRE.split('/v2/')[1]}:v{version}-{nom} (mcr.microsoft.com)", file=sys.stderr, flush=True)
    with _du_registre(f"manifests/v{version}-{nom}") as r:
        image = next(m["digest"] for m in json.load(r)["manifests"] if m["platform"]["architecture"] == puce)
    with _du_registre(f"manifests/{image}") as r:
        couche = json.load(r)["layers"][-1]["digest"]    # la dernière couche de l'image est celle des navigateurs
    os.makedirs(os.path.dirname(voulu), exist_ok=True)
    # À côté de sa place, puis déplacé d'un coup : une installation coupée ne passe pas pour complète.
    brouillon = tempfile.mkdtemp(dir=os.path.dirname(voulu))
    try:
        dossier = f"ms-playwright/{os.path.basename(voulu)}"
        with _du_registre(f"blobs/{couche}") as r:
            lu = _Lu(r)
            with tarfile.open(fileobj=lu, mode="r|gz") as t:
                for m in t:
                    if m.name.startswith(dossier + "/"):
                        t.extract(m, brouillon, filter="data")
            while lu.read(1 << 20):
                pass
        if "sha256:" + lu.empreinte.hexdigest() != couche:
            raise OSError("l'image reçue n'a pas l'empreinte annoncée")
        os.rename(os.path.join(brouillon, dossier), voulu)
    finally:
        shutil.rmtree(brouillon, ignore_errors=True)


def compile_ici(source, suffixe, *options):
    """Un fichier Objective-C de ce dossier, compilé une fois par poste. Lève OSError ou SubprocessError si ce poste ne sait pas compiler."""
    source = os.path.join(os.path.dirname(os.path.abspath(__file__)), source)
    with open(source, "rb") as d:
        nom = hashlib.sha256(d.read()).hexdigest()[:12] + suffixe
    dossier = os.path.join(tempfile.gettempdir(), f"duppel-invisible-{getpass.getuser()}")
    os.makedirs(dossier, mode=0o700, exist_ok=True)
    if os.stat(dossier).st_uid != os.getuid():
        raise OSError(f"{dossier} est à quelqu'un d'autre")
    fait = os.path.join(dossier, nom)
    if not os.path.exists(fait):
        # À côté, puis déplacé d'un coup : plusieurs essais peuvent s'ouvrir en même temps.
        brouillon = f"{fait}.{os.getpid()}"
        subprocess.run(["/usr/bin/xcrun", "clang", "-fobjc-arc", "-framework", "AppKit", *options, source, "-o", brouillon], check=True, capture_output=True, timeout=60)
        os.replace(brouillon, fait)
    return fait


@functools.cache
def _invisible():
    """Ce qui rend transparentes les fenêtres de WebKit (invisible.m) ; None si ce poste ne sait pas compiler."""
    try:
        return compile_ici("invisible.m", ".dylib", "-dynamiclib")
    except (OSError, subprocess.SubprocessError) as x:
        print(f"· la fenêtre de WebKit n'a pas pu être rendue transparente ({x}) : elle est hors de l'écran, mais macOS peut l'y ramener", file=sys.stderr, flush=True)
        return None


def ouvrir(p, moteur="webkit"):
    """Le WebKit des essais, qui ne se voit jamais. Tout essai l'ouvre par ici. Chromium, sans tête, ne se voit pas non plus."""
    if moteur == "chromium":
        return p.chromium.launch()
    if sys.platform != "darwin" or not (fait := _invisible()):
        return p.webkit.launch()
    # Sans passer par le script de Playwright : macOS efface ces variables en chemin.
    d = os.path.dirname(p.webkit.executable_path)
    return p.webkit.launch(executable_path=os.path.join(d, "Playwright.app/Contents/MacOS/Playwright"),
                           env={**os.environ, "DYLD_FRAMEWORK_PATH": d, "DYLD_LIBRARY_PATH": d, "DYLD_INSERT_LIBRARIES": fait})


def assurer_paquet(commande, paquet, pour, sur_mac):
    """Une commande du système : sous Linux, son paquet s'installe seul (apt) ; ailleurs, on dit comment l'avoir."""
    if shutil.which(commande):
        return
    if sys.platform != "linux" or not shutil.which("apt-get"):
        sys.exit(f"✗ {pour} : {commande} manque ({sur_mac})")
    print(f"· {commande} manque sur ce poste : installation (apt-get install {paquet})", file=sys.stderr, flush=True)
    apt = ([] if os.geteuid() == 0 else ["sudo", "-n"]) + ["apt-get", "-q"]
    ok = lambda *a: subprocess.run([*apt, *a], stdout=subprocess.DEVNULL).returncode == 0
    # La liste des paquets d'un poste neuf peut être vide ou ancienne : on ne la relit que si l'installation échoue.
    if not (ok("install", "-y", paquet) or ok("update") and ok("install", "-y", paquet)) or not shutil.which(commande):
        sys.exit(f"✗ {pour} : {commande} manque, et l'installation a échoué (apt-get install {paquet})")


def assurer(moteur="webkit"):
    if not (m := _manque(moteur)):
        return
    if sys.platform != "linux":
        sys.exit(f"✗ il manque {m} : {A_LA_MAIN.replace('webkit', moteur)}")
    print(f"· {m} manque sur ce poste : installation", file=sys.stderr, flush=True)
    pip = [sys.executable, "-m", "pip", "install", "-q", "playwright"]
    try:
        if m == "playwright" and subprocess.run(pip).returncode:
            # Certaines distributions protègent leur Python : ce poste est jetable, on passe outre.
            subprocess.run([*pip, "--break-system-packages"], check=True)
        # Les bibliothèques du système d'abord, à part : elles viennent d'un autre endroit, et servent aux deux sources.
        subprocess.run([sys.executable, "-m", "playwright", "install-deps", moteur], check=True)
        if subprocess.run([sys.executable, "-m", "playwright", "install", moteur]).returncode:
            if moteur != "webkit":
                raise OSError(f"{moteur} ne s'installe pas depuis le site de Playwright")
            _depuis_image()
    except (subprocess.CalledProcessError, OSError, StopIteration, tarfile.TarError) as x:
        sys.exit(f"✗ installation impossible (le réseau de ce poste la refuse peut-être) : {x}")
    importlib.invalidate_caches()
