"""The system font (San Francisco) and its monospaced version (SF Mono, `ui-monospace`), which only a Mac has. Their licence
allows them for mocking up a Mac app, but forbids redistributing them. Off a Mac, font.js puts others in their place: for the
system font, Apple's if the machine has it (prive/police-apple.woff2, next to methode/), otherwise a free substitute with the same
widths (font.woff2); for `ui-monospace`, a free substitute with SF Mono's widths (font-mono.woff2). An exported page
only takes the substitutes."""
import base64, os, re

ICI = os.path.dirname(os.path.abspath(__file__))
NOM, NOM_FIXE = b"Essai-Systeme", b"Essai-Chasse-Fixe"
LIBRE, APPLE = os.path.join(ICI, "font.woff2"), os.path.join(ICI, "..", "prive", "police-apple.woff2")
FIXE = os.path.join(ICI, "font-mono.woff2")
# The bare word, or at the start or end of a quoted list. Alone in quotes, in CSS it would name an ordinary font; in JavaScript,
# `fontFamily = "system-ui"` counts, and a comparison with "system-ui" is left alone.
MOT = rb"(system-ui|-apple-system|ui-monospace)"
NU = rb"""(?<![\w"'`.-])""" + MOT + rb"""(?![\w-])|(?<=["'`])""" + MOT + rb"""(?=\s*,)"""
EN_CSS = re.compile(NU)
EN_JS = re.compile(rb"""(font-?family["']?\s*[:=]\s*["'`])""" + MOT + rb"""(?=["'`])|""" + NU, re.I)


def _devant(mot):
    if mot == b"ui-monospace":
        return NOM_FIXE + b", " + mot
    # Chrome doesn't know `-apple-system`, even on a Mac; the app does.
    return NOM + b", " + mot + (b", system-ui" if mot == b"-apple-system" else b"")


def traduire(corps, nom):
    """A file of the interface, with the substitute named in front of the system font. On a Mac, that name points to nothing."""
    if not nom.endswith((".css", ".js", ".mjs", ".html", ".htm")):
        return corps
    if nom.endswith(".css"):
        return EN_CSS.sub(lambda m: _devant(m[1] or m[2]), corps)
    return EN_JS.sub(lambda m: (m[1] or b"") + _devant(m[2] or m[3] or m[4]), corps)


def fichier(sort=False):
    """`sort`: the page goes elsewhere, it only takes what can be redistributed."""
    return LIBRE if sort or not os.path.isfile(APPLE) else APPLE


def piece(sort=False):
    with open(fichier(sort), "rb") as d, open(FIXE, "rb") as e, open(os.path.join(ICI, "font.js"), "rb") as j:
        return (b"window.POLICE = 'data:font/woff2;base64," + base64.b64encode(d.read()) + b"';\n"
                b"window.POLICE_FIXE = 'data:font/woff2;base64," + base64.b64encode(e.read()) + b"';\n" + j.read())
