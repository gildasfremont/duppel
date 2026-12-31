#!/usr/bin/env python3
"""Les symboles du système (SF Symbols) que l'interface demande à son app, dessinés une fois sur un Mac et gardés avec l'app :
la page d'essai les montre alors partout, même sous Linux, qui n'a aucun moyen de les dessiner.

    python3 methode/symboles.py <app.json>      sur un Mac : dessine tous ceux que nomment l'interface et le cœur

La fiche les déclare :
    "symboles": {"chemin": "/img/sf-", "dossier": "symboles", "taille": 26, "graisse": "regular"}
`chemin` : le début de leur adresse, le nom du symbole suit (/img/sf-mic, ou /img/sf-mic.png). `dossier` : où ils sont gardés,
à commiter. `taille` et `graisse` : celles que l'app demande au système ; sans, 26 et regular.

macOS les dessine lui-même, par osascript : rien à compiler, rien à l'écran."""
import json, os, re, struct, subprocess, sys, tempfile, threading, zlib

GRAISSES = {"ultralight": -0.8, "thin": -0.6, "light": -0.4, "regular": 0, "medium": 0.23, "semibold": 0.3, "bold": 0.4, "heavy": 0.56, "black": 0.62}
TEXTES = (".html", ".htm", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".css", ".json", ".swift")
NOM = r"[a-z0-9]+(?:\.[a-z0-9]+)*"
UN_A_LA_FOIS = threading.Lock()

# Noir sur transparent, à deux pixels par point : l'interface le teinte par un masque, ou le montre tel quel.
DESSINER = """ObjC.import('AppKit');
function run([taille, graisse, dossier, demandes]) {
  const noms = JSON.parse($.NSString.stringWithContentsOfFileEncodingError(demandes, $.NSUTF8StringEncoding, null).js);
  const reglage = $.NSImageSymbolConfiguration.configurationWithPointSizeWeight(Number(taille), Number(graisse));
  return JSON.stringify(noms.filter((nom) => {
    const brut = $.NSImage.imageWithSystemSymbolNameAccessibilityDescription(nom, $());
    if (brut.isNil()) return false;
    const i = brut.imageWithSymbolConfiguration(reglage), t = i.size;
    const r = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
      null, Math.trunc(t.width * 2), Math.trunc(t.height * 2), 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
    r.size = t;
    $.NSGraphicsContext.saveGraphicsState;
    $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(r));
    i.drawInRect($.NSMakeRect(0, 0, t.width, t.height));
    $.NSGraphicsContext.restoreGraphicsState;
    return r.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $({})).writeToFileAtomically(dossier + '/' + nom + '.png', true);
  }));
}"""


def fautes(s):
    """Ce que la fiche dit mal de ses symboles."""
    if s is None:
        return []
    if not isinstance(s, dict) or not str(s.get("chemin", "")).startswith("/") or not s["chemin"].strip("/") or not s.get("dossier"):
        return ["fiche, symboles : il faut chemin (le début de leur adresse, « /img/sf- ») et dossier (où ils sont gardés)"]
    l = [] if s.get("graisse", "regular") in GRAISSES else [f"fiche, symboles : graisse vaut {', '.join(GRAISSES)}"]
    return l + ([] if isinstance(s.get("taille", 26), (int, float)) and s.get("taille", 26) > 0 else ["fiche, symboles : taille est un nombre de points"])


def dessiner(s, noms):
    """Dessine ces symboles dans leur dossier, et rend les noms que ce macOS connaît."""
    os.makedirs(s["dossier"], exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as d:
        json.dump(sorted(noms), d)
        d.flush()
        r = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", DESSINER, str(s.get("taille", 26)), str(GRAISSES[s.get("graisse", "regular")]), s["dossier"], d.name],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
    if r.returncode:
        raise RuntimeError("macOS n'a pas dessiné les symboles : " + r.stderr.strip())
    return json.loads(r.stdout)


def nom_de(s, chemin):
    """Le symbole que demande cette adresse, ou None si elle n'en demande pas."""
    if not s or not chemin.startswith(s["chemin"]):
        return None
    nom = chemin[len(s["chemin"]):].removesuffix(".png")
    return nom if re.fullmatch(NOM, nom) else None


def image(s, nom):
    """Le symbole gardé ; à défaut, sur un Mac, dessiné à l'instant et gardé. None s'il n'est ni gardé, ni dessinable ici."""
    f = os.path.join(s["dossier"], nom + ".png")
    with UN_A_LA_FOIS:
        if not os.path.isfile(f) and (sys.platform != "darwin" or not dessiner(s, [nom])):
            return None
    with open(f, "rb") as d:
        return d.read()


def a_dessiner(cote=32):
    """La place d'un symbole pas encore dessiné : un cadre vide en pointillé. Il se voit comme un manque, pas comme une icône."""
    bord = lambda x, y: (min(x, y) in (2, 3) or max(x, y) in (cote - 4, cote - 3)) and 2 <= min(x, y) and max(x, y) <= cote - 3
    lignes = b"".join(b"\x00" + b"".join(b"\x00\xff" if bord(x, y) and (x + y) // 4 % 2 else b"\x00\x00" for x in range(cote)) for y in range(cote))
    m = lambda genre, d: struct.pack(">I", len(d)) + genre + d + struct.pack(">I", zlib.crc32(genre + d))
    return b"\x89PNG\r\n\x1a\n" + m(b"IHDR", struct.pack(">IIBBBBB", cote, cote, 8, 4, 0, 0, 0)) + m(b"IDAT", zlib.compress(lignes)) + m(b"IEND", b"")


def nommes(fiche):
    """Tout ce qui, dans l'interface, le cœur et le faux Mac, pourrait être un nom de symbole : un texte entier entre guillemets, ou
    la fin d'une adresse. C'est macOS qui trie : un mot qui n'en est pas un ne donne rien."""
    debut = re.escape(fiche.symboles["chemin"].rsplit("/", 1)[1])
    formes = [re.compile(rf"""(?<=["'`]){NOM}(?=["'`])"""), re.compile(rf"(?<={debut or '/'}){NOM}")]
    sources = [fiche.interface, fiche.releve, fiche.regles, fiche.f_contrat, *fiche.portee["coeur"], *fiche.faux_mac, *fiche.fichiers_simules()]
    noms = set()
    for x in filter(None, sources):
        for f in [x] if os.path.isfile(x) else (os.path.join(d, n) for d, _, l in os.walk(x) for n in l):
            if f.endswith(TEXTES):
                with open(f, encoding="utf-8", errors="replace") as d:
                    texte = d.read()
                noms |= {n.removesuffix(".png") for forme in formes for n in forme.findall(texte)}
    return noms


def main():
    from fiche import Fiche
    if len(sys.argv) != 2 or sys.argv[1].startswith("--"):
        sys.exit(__doc__)
    f = Fiche(sys.argv[1])
    if not f.symboles:
        sys.exit("✗ la fiche ne déclare pas de symboles : guide(\"Les symboles du système\")")
    if sys.platform != "darwin":
        sys.exit("✗ macOS seul sait les dessiner : lancer cette commande sur un Mac, puis commiter le dossier")
    d = f.symboles["dossier"]
    avant = set(os.listdir(d)) if os.path.isdir(d) else set()
    faits = dessiner(f.symboles, nommes(f))
    neufs = [n for n in faits if n + ".png" not in avant]
    print(f"✓ {len(faits)} symboles dans {d}, dont {len(neufs)} nouveaux{' : ' + ', '.join(neufs) if neufs else ''}. À commiter avec l'app.")


if __name__ == "__main__":
    main()
