"""The system font (San Francisco) and its monospaced version (SF Mono, `ui-monospace`), which only a Mac has. Their licence
allows them for mocking up a Mac app, but forbids redistributing them. Off a Mac, font.js puts others in their place: for the
system font, Apple's if the machine has it (prive/police-apple.woff2, next to method/), otherwise a free substitute with the same
widths (font.woff2); for `ui-monospace`, a free substitute with SF Mono's widths (font-mono.woff2). An exported page
only takes the substitutes."""
import base64, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
NAME, MONO_NAME = b"Duppel-System", b"Duppel-Mono"
FREE, APPLE = os.path.join(HERE, "font.woff2"), os.path.join(HERE, "..", "prive", "police-apple.woff2")
MONO = os.path.join(HERE, "font-mono.woff2")
# The bare word, or at the start or end of a quoted list. Alone in quotes, in CSS it would name an ordinary font; in JavaScript,
# `fontFamily = "system-ui"` counts, and a comparison with "system-ui" is left alone.
WORD = rb"(system-ui|-apple-system|ui-monospace)"
BARE = rb"""(?<![\w"'`.-])""" + WORD + rb"""(?![\w-])|(?<=["'`])""" + WORD + rb"""(?=\s*,)"""
IN_CSS = re.compile(BARE)
IN_JS = re.compile(rb"""(font-?family["']?\s*[:=]\s*["'`])""" + WORD + rb"""(?=["'`])|""" + BARE, re.I)


def _in_front(word):
    if word == b"ui-monospace":
        return MONO_NAME + b", " + word
    # Chrome doesn't know `-apple-system`, even on a Mac; the app does.
    return NAME + b", " + word + (b", system-ui" if word == b"-apple-system" else b"")


def translate(body, name):
    """A file of the interface, with the substitute named in front of the system font. On a Mac, that name points to nothing."""
    if not name.endswith((".css", ".js", ".mjs", ".html", ".htm")):
        return body
    if name.endswith(".css"):
        return IN_CSS.sub(lambda m: _in_front(m[1] or m[2]), body)
    return IN_JS.sub(lambda m: (m[1] or b"") + _in_front(m[2] or m[3] or m[4]), body)


def file(leaving=False):
    """`leaving`: the page goes elsewhere, it only takes what can be redistributed."""
    return FREE if leaving or not os.path.isfile(APPLE) else APPLE


def script(leaving=False):
    with open(file(leaving), "rb") as system, open(MONO, "rb") as mono, open(os.path.join(HERE, "font.js"), "rb") as code:
        return (b"window.FONT = 'data:font/woff2;base64," + base64.b64encode(system.read()) + b"';\n"
                b"window.FONT_MONO = 'data:font/woff2;base64," + base64.b64encode(mono.read()) + b"';\n" + code.read())


# Former names, for a copy of another Düppel file written before (a project may have retouched one).
traduire, fichier, piece = translate, file, script
