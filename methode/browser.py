"""WebKit, the engine of Safari and of WKWebViews, driven by Playwright; Chromium, Electron's engine, for an app built with
Electron (`moteur` in the manifest). On Linux, whatever is missing installs itself; on a Mac, nothing installs without saying so.

WebKit comes from Playwright's website. If the machine's network refuses it, it comes from Playwright's official Docker image,
which Microsoft publishes on its registry: the same binary, without Docker. Many cloud machines only open the registries."""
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
    """A stream read once, whose hash is computed on the way."""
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
    """The WebKit folder, and only it, taken from the image of the same Playwright version and the same distribution."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        voulu = os.path.dirname(p.webkit.executable_path)
    version, nom = importlib.metadata.version("playwright"), platform.freedesktop_os_release().get("VERSION_CODENAME", "")
    puce = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())
    print(f"· Playwright's website is refused: WebKit is taken from the image {REGISTRE.split('/v2/')[1]}:v{version}-{nom} (mcr.microsoft.com)", file=sys.stderr, flush=True)
    with _du_registre(f"manifests/v{version}-{nom}") as r:
        image = next(m["digest"] for m in json.load(r)["manifests"] if m["platform"]["architecture"] == puce)
    with _du_registre(f"manifests/{image}") as r:
        couche = json.load(r)["layers"][-1]["digest"]    # the image's last layer is the browsers'
    os.makedirs(os.path.dirname(voulu), exist_ok=True)
    # Next to its place, then moved in one go: an interrupted installation doesn't pass for a complete one.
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
            raise OSError("the image received doesn't have the announced hash")
        os.rename(os.path.join(brouillon, dossier), voulu)
    finally:
        shutil.rmtree(brouillon, ignore_errors=True)


def compile_ici(source, suffixe, *options):
    """An Objective-C file of this folder, built once per machine. Raises OSError or SubprocessError if this machine can't build."""
    source = os.path.join(os.path.dirname(os.path.abspath(__file__)), source)
    with open(source, "rb") as d:
        nom = hashlib.sha256(d.read()).hexdigest()[:12] + suffixe
    dossier = os.path.join(tempfile.gettempdir(), f"duppel-invisible-{getpass.getuser()}")
    os.makedirs(dossier, mode=0o700, exist_ok=True)
    if os.stat(dossier).st_uid != os.getuid():
        raise OSError(f"{dossier} belongs to someone else")
    fait = os.path.join(dossier, nom)
    if not os.path.exists(fait):
        # Next to it, then moved in one go: several tests may open at the same time.
        brouillon = f"{fait}.{os.getpid()}"
        subprocess.run(["/usr/bin/xcrun", "clang", "-fobjc-arc", "-framework", "AppKit", *options, source, "-o", brouillon], check=True, capture_output=True, timeout=60)
        os.replace(brouillon, fait)
    return fait


@functools.cache
def _invisible():
    """What makes WebKit's windows transparent (invisible.m); None if this machine can't build."""
    try:
        return compile_ici("invisible.m", ".dylib", "-dynamiclib")
    except (OSError, subprocess.SubprocessError) as x:
        print(f"· WebKit's window couldn't be made transparent ({x}): it is off screen, but macOS may bring it back", file=sys.stderr, flush=True)
        return None


def ouvrir(p, moteur="webkit"):
    """The tests' WebKit, which is never seen. Every test opens it through here. Chromium, headless, isn't seen either."""
    if moteur == "chromium":
        return p.chromium.launch()
    if sys.platform == "linux":
        # Skia on the CPU rather than OpenGL in software (llvmpipe): as close to the real Mac, and the pages render faster (measured
        # on the likeness score). It is Düppel's rendering on Linux everywhere, not for one tool; a value set outside wins.
        return p.webkit.launch(env={"WEBKIT_SKIA_ENABLE_CPU_RENDERING": "1", **os.environ})
    if sys.platform != "darwin" or not (fait := _invisible()):
        return p.webkit.launch()
    # Without going through Playwright's script: macOS wipes these variables on the way.
    d = os.path.dirname(p.webkit.executable_path)
    return p.webkit.launch(executable_path=os.path.join(d, "Playwright.app/Contents/MacOS/Playwright"),
                           env={**os.environ, "DYLD_FRAMEWORK_PATH": d, "DYLD_LIBRARY_PATH": d, "DYLD_INSERT_LIBRARIES": fait})


def assurer_paquet(commande, paquet, pour, sur_mac):
    """A system command: on Linux, its package installs itself (apt); elsewhere, we say how to get it."""
    if shutil.which(commande):
        return
    if sys.platform != "linux" or not shutil.which("apt-get"):
        sys.exit(f"✗ {pour}: {commande} is missing ({sur_mac})")
    print(f"· {commande} is missing on this machine: installing (apt-get install {paquet})", file=sys.stderr, flush=True)
    apt = ([] if os.geteuid() == 0 else ["sudo", "-n"]) + ["apt-get", "-q"]
    ok = lambda *a: subprocess.run([*apt, *a], stdout=subprocess.DEVNULL).returncode == 0
    # A new machine's package list may be empty or old: it is only read again if the installation fails.
    if not (ok("install", "-y", paquet) or ok("update") and ok("install", "-y", paquet)) or not shutil.which(commande):
        sys.exit(f"✗ {pour}: {commande} is missing, and the installation failed (apt-get install {paquet})")


def assurer(moteur="webkit"):
    if not (m := _manque(moteur)):
        return
    if sys.platform != "linux":
        sys.exit(f"✗ {m} is missing: {A_LA_MAIN.replace('webkit', moteur)}")
    print(f"· {m} is missing on this machine: installing", file=sys.stderr, flush=True)
    pip = [sys.executable, "-m", "pip", "install", "-q", "playwright"]
    try:
        if m == "playwright" and subprocess.run(pip).returncode:
            # Some distributions protect their Python: this machine is disposable, we override it.
            subprocess.run([*pip, "--break-system-packages"], check=True)
        # The system libraries first, separately: they come from somewhere else, and serve both sources.
        subprocess.run([sys.executable, "-m", "playwright", "install-deps", moteur], check=True)
        if subprocess.run([sys.executable, "-m", "playwright", "install", moteur]).returncode:
            if moteur != "webkit":
                raise OSError(f"{moteur} doesn't install from Playwright's website")
            _depuis_image()
    except (subprocess.CalledProcessError, OSError, StopIteration, tarfile.TarError) as x:
        sys.exit(f"✗ installation impossible (this machine's network may refuse it): {x}")
    importlib.invalidate_caches()
