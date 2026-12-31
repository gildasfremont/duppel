#!/usr/bin/env python3
"""The system symbols (SF Symbols) the interface asks its app for, drawn once on a Mac and kept with the app: the test page
then shows them everywhere, even on Linux, which has no way to draw them.

    python3 methode/symbols.py <app.json>      on a Mac: draws all those named by the interface and the core

The manifest declares them:
    "symbols": {"path": "/img/sf-", "folder": "symboles", "size": 26, "weight": "regular"}
`path`: the start of their address, the symbol's name follows (/img/sf-mic, or /img/sf-mic.png). `folder`: where they are
kept, to commit. `size` and `weight`: those the app asks the system for; without, 26 and regular.

macOS draws them itself, through osascript: nothing to build, nothing on screen."""
import json, os, re, struct, subprocess, sys, tempfile, threading, zlib

GRAISSES = {"ultralight": -0.8, "thin": -0.6, "light": -0.4, "regular": 0, "medium": 0.23, "semibold": 0.3, "bold": 0.4, "heavy": 0.56, "black": 0.62}
TEXTES = (".html", ".htm", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".css", ".json", ".swift")
NOM = r"[a-z0-9]+(?:\.[a-z0-9]+)*"
UN_A_LA_FOIS = threading.Lock()

# Black on transparent, two pixels per point: the interface tints it through a mask, or shows it as it is.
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
    """What the manifest gets wrong about its symbols."""
    if s is None:
        return []
    if not isinstance(s, dict) or not str(s.get("path", "")).startswith("/") or not s["path"].strip("/") or not s.get("folder"):
        return ["manifest, symbols: path (the start of their address, \"/img/sf-\") and folder (where they are kept) are needed"]
    l = [] if s.get("weight", "regular") in GRAISSES else [f"manifest, symbols: weight is one of {', '.join(GRAISSES)}"]
    return l + ([] if isinstance(s.get("size", 26), (int, float)) and s.get("size", 26) > 0 else ["manifest, symbols: size is a number of points"])


def dessiner(s, noms):
    """Draws these symbols into their folder, and returns the names this macOS knows."""
    os.makedirs(s["folder"], exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as d:
        json.dump(sorted(noms), d)
        d.flush()
        r = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", DESSINER, str(s.get("size", 26)), str(GRAISSES[s.get("weight", "regular")]), s["folder"], d.name],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
    if r.returncode:
        raise RuntimeError("macOS didn't draw the symbols: " + r.stderr.strip())
    return json.loads(r.stdout)


def nom_de(s, chemin):
    """The symbol this address asks for, or None if it asks for none."""
    if not s or not chemin.startswith(s["path"]):
        return None
    nom = chemin[len(s["path"]):].removesuffix(".png")
    return nom if re.fullmatch(NOM, nom) else None


def image(s, nom):
    """The kept symbol; failing that, on a Mac, drawn right now and kept. None if it is neither kept nor drawable here."""
    f = os.path.join(s["folder"], nom + ".png")
    with UN_A_LA_FOIS:
        if not os.path.isfile(f) and (sys.platform != "darwin" or not dessiner(s, [nom])):
            return None
    with open(f, "rb") as d:
        return d.read()


def a_dessiner(cote=32):
    """The place of a symbol not drawn yet: an empty dotted frame. It looks like something missing, not like an icon."""
    bord = lambda x, y: (min(x, y) in (2, 3) or max(x, y) in (cote - 4, cote - 3)) and 2 <= min(x, y) and max(x, y) <= cote - 3
    lignes = b"".join(b"\x00" + b"".join(b"\x00\xff" if bord(x, y) and (x + y) // 4 % 2 else b"\x00\x00" for x in range(cote)) for y in range(cote))
    m = lambda genre, d: struct.pack(">I", len(d)) + genre + d + struct.pack(">I", zlib.crc32(genre + d))
    return b"\x89PNG\r\n\x1a\n" + m(b"IHDR", struct.pack(">IIBBBBB", cote, cote, 8, 4, 0, 0, 0)) + m(b"IDAT", zlib.compress(lignes)) + m(b"IEND", b"")


def nommes(fiche):
    """Everything in the interface, the core and the fake Mac that could be a symbol name: a whole string in quotes, or the end
    of an address. macOS does the sorting: a word that isn't one gives nothing."""
    debut = re.escape(fiche.symboles["path"].rsplit("/", 1)[1])
    formes = [re.compile(rf"""(?<=["'`]){NOM}(?=["'`])"""), re.compile(rf"(?<={debut or '/'}){NOM}")]
    sources = [fiche.interface, fiche.releve, fiche.regles, fiche.f_contrat, *fiche.portee["core"], *fiche.faux_mac, *fiche.fichiers_simules()]
    noms = set()
    for x in filter(None, sources):
        for f in [x] if os.path.isfile(x) else (os.path.join(d, n) for d, _, l in os.walk(x) for n in l):
            if f.endswith(TEXTES):
                with open(f, encoding="utf-8", errors="replace") as d:
                    texte = d.read()
                noms |= {n.removesuffix(".png") for forme in formes for n in forme.findall(texte)}
    return noms


def main():
    from manifest import Fiche
    if len(sys.argv) != 2 or sys.argv[1].startswith("--"):
        sys.exit(__doc__)
    f = Fiche(sys.argv[1])
    if not f.symboles:
        sys.exit("✗ the manifest declares no symbols: guide(\"System symbols\")")
    if sys.platform != "darwin":
        sys.exit("✗ only macOS can draw them: run this command on a Mac, then commit the folder")
    d = f.symboles["folder"]
    avant = set(os.listdir(d)) if os.path.isdir(d) else set()
    faits = dessiner(f.symboles, nommes(f))
    neufs = [n for n in faits if n + ".png" not in avant]
    print(f"✓ {len(faits)} symbols in {d}, {len(neufs)} of them new{': ' + ', '.join(neufs) if neufs else ''}. To commit with the app.")


if __name__ == "__main__":
    main()
