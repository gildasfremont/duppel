#!/usr/bin/env python3
"""The system symbols (SF Symbols) the interface asks its app for, drawn once on a Mac and kept with the app: the test page
then shows them everywhere, even on Linux, which has no way to draw them.

    python3 method/symbols.py <app.json>      on a Mac: draws all those named by the interface and the core

The manifest declares them:
    "symbols": {"path": "/img/sf-", "folder": "symboles", "size": 26, "weight": "regular"}
`path`: the start of their address, the symbol's name follows (/img/sf-mic, or /img/sf-mic.png). `folder`: where they are
kept, to commit. `size` and `weight`: those the app asks the system for; without, 26 and regular.

macOS draws them itself, through osascript: nothing to build, nothing on screen."""
import json, os, re, struct, subprocess, sys, tempfile, threading, zlib

WEIGHTS = {"ultralight": -0.8, "thin": -0.6, "light": -0.4, "regular": 0, "medium": 0.23, "semibold": 0.3, "bold": 0.4, "heavy": 0.56, "black": 0.62}
TEXTS = (".html", ".htm", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".css", ".json", ".swift")
NAME = r"[a-z0-9]+(?:\.[a-z0-9]+)*"
ONE_AT_A_TIME = threading.Lock()

# Black on transparent, two pixels per point: the interface tints it through a mask, or shows it as it is.
DRAW = """ObjC.import('AppKit');
function run([size, weight, folder, requests]) {
  const names = JSON.parse($.NSString.stringWithContentsOfFileEncodingError(requests, $.NSUTF8StringEncoding, null).js);
  const config = $.NSImageSymbolConfiguration.configurationWithPointSizeWeight(Number(size), Number(weight));
  return JSON.stringify(names.filter((name) => {
    const raw = $.NSImage.imageWithSystemSymbolNameAccessibilityDescription(name, $());
    if (raw.isNil()) return false;
    const i = raw.imageWithSymbolConfiguration(config), t = i.size;
    const r = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(
      null, Math.trunc(t.width * 2), Math.trunc(t.height * 2), 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
    r.size = t;
    $.NSGraphicsContext.saveGraphicsState;
    $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(r));
    i.drawInRect($.NSMakeRect(0, 0, t.width, t.height));
    $.NSGraphicsContext.restoreGraphicsState;
    return r.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $({})).writeToFileAtomically(folder + '/' + name + '.png', true);
  }));
}"""


def faults(s):
    """What the manifest gets wrong about its symbols."""
    if s is None:
        return []
    if not isinstance(s, dict) or not str(s.get("path", "")).startswith("/") or not s["path"].strip("/") or not s.get("folder"):
        return ["manifest, symbols: path (the start of their address, \"/img/sf-\") and folder (where they are kept) are needed"]
    l = [] if s.get("weight", "regular") in WEIGHTS else [f"manifest, symbols: weight is one of {', '.join(WEIGHTS)}"]
    return l + ([] if isinstance(s.get("size", 26), (int, float)) and s.get("size", 26) > 0 else ["manifest, symbols: size is a number of points"])


def draw(s, names):
    """Draws these symbols into their folder, and returns the names this macOS knows."""
    os.makedirs(s["folder"], exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as d:
        json.dump(sorted(names), d)
        d.flush()
        r = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", DRAW, str(s.get("size", 26)), str(WEIGHTS[s.get("weight", "regular")]), s["folder"], d.name],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
    if r.returncode:
        raise RuntimeError("macOS didn't draw the symbols: " + r.stderr.strip())
    return json.loads(r.stdout)


def name_of(s, path):
    """The symbol this address asks for, or None if it asks for none."""
    if not s or not path.startswith(s["path"]):
        return None
    name = path[len(s["path"]):].removesuffix(".png")
    return name if re.fullmatch(NAME, name) else None


def image(s, name):
    """The kept symbol; failing that, on a Mac, drawn right now and kept. None if it is neither kept nor drawable here."""
    f = os.path.join(s["folder"], name + ".png")
    with ONE_AT_A_TIME:
        if not os.path.isfile(f) and (sys.platform != "darwin" or not draw(s, [name])):
            return None
    with open(f, "rb") as d:
        return d.read()


def to_draw(side=32):
    """The place of a symbol not drawn yet: an empty dotted frame. It looks like something missing, not like an icon."""
    edge = lambda x, y: (min(x, y) in (2, 3) or max(x, y) in (side - 4, side - 3)) and 2 <= min(x, y) and max(x, y) <= side - 3
    rows = b"".join(b"\x00" + b"".join(b"\x00\xff" if edge(x, y) and (x + y) // 4 % 2 else b"\x00\x00" for x in range(side)) for y in range(side))
    m = lambda kind, d: struct.pack(">I", len(d)) + kind + d + struct.pack(">I", zlib.crc32(kind + d))
    return b"\x89PNG\r\n\x1a\n" + m(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 4, 0, 0, 0)) + m(b"IDAT", zlib.compress(rows)) + m(b"IEND", b"")


def named(manifest):
    """Everything in the interface, the core and the fake Mac that could be a symbol name: a whole string in quotes, or the end
    of an address. macOS does the sorting: a word that isn't one gives nothing."""
    start = re.escape(manifest.symbols["path"].rsplit("/", 1)[1])
    shapes = [re.compile(rf"""(?<=["'`]){NAME}(?=["'`])"""), re.compile(rf"(?<={start or '/'}){NAME}")]
    sources = [manifest.interface, manifest.recording, manifest.rules, manifest.f_contract, *manifest.scope["core"], *manifest.fake_mac, *manifest.simulated_files()]
    names = set()
    for x in filter(None, sources):
        for f in [x] if os.path.isfile(x) else (os.path.join(d, n) for d, _, l in os.walk(x) for n in l):
            if f.endswith(TEXTS):
                with open(f, encoding="utf-8", errors="replace") as d:
                    text = d.read()
                names |= {n.removesuffix(".png") for shape in shapes for n in shape.findall(text)}
    return names


def main():
    from manifest import Manifest
    if len(sys.argv) != 2 or sys.argv[1].startswith("--"):
        sys.exit(__doc__)
    f = Manifest(sys.argv[1])
    if not f.symbols:
        sys.exit("✗ the manifest declares no symbols: guide(\"System symbols\")")
    if sys.platform != "darwin":
        sys.exit("✗ only macOS can draw them: run this command on a Mac, then commit the folder")
    d = f.symbols["folder"]
    before = set(os.listdir(d)) if os.path.isdir(d) else set()
    done = draw(f.symbols, named(f))
    new = [n for n in done if n + ".png" not in before]
    print(f"✓ {len(done)} symbols in {d}, {len(new)} of them new{': ' + ', '.join(new) if new else ''}. To commit with the app.")


if __name__ == "__main__":
    main()
