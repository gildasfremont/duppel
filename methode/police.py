"""La police du système (San Francisco) et sa version à chasse fixe (SF Mono, `ui-monospace`), que seul un Mac possède. Leur licence
les permet pour maquetter une app Mac, mais interdit de les redistribuer. Hors d'un Mac, police.js en pose d'autres à leur place : pour
la police du système, celle d'Apple si le poste l'a (prive/police-apple.woff2, à côté de methode/), sinon une remplaçante libre, aux
mêmes largeurs (police.woff2) ; pour `ui-monospace`, une remplaçante libre aux largeurs de SF Mono (police-chasse-fixe.woff2). Une page
qui s'exporte n'emporte que les remplaçantes."""
import base64, os, re

ICI = os.path.dirname(os.path.abspath(__file__))
NOM, NOM_FIXE = b"Essai-Systeme", b"Essai-Chasse-Fixe"
LIBRE, APPLE = os.path.join(ICI, "police.woff2"), os.path.join(ICI, "..", "prive", "police-apple.woff2")
FIXE = os.path.join(ICI, "police-chasse-fixe.woff2")
# Le mot nu, ou en tête ou en fin d'une liste entre guillemets. Seul entre guillemets, il nommerait en CSS une police ordinaire ; en
# JavaScript, `fontFamily = "system-ui"` compte, et une comparaison à "system-ui" ne se touche pas.
MOT = rb"(system-ui|-apple-system|ui-monospace)"
NU = rb"""(?<![\w"'`.-])""" + MOT + rb"""(?![\w-])|(?<=["'`])""" + MOT + rb"""(?=\s*,)"""
EN_CSS = re.compile(NU)
EN_JS = re.compile(rb"""(font-?family["']?\s*[:=]\s*["'`])""" + MOT + rb"""(?=["'`])|""" + NU, re.I)


def _devant(mot):
    if mot == b"ui-monospace":
        return NOM_FIXE + b", " + mot
    # Chrome ne connaît pas `-apple-system`, même sur un Mac ; l'app, si.
    return NOM + b", " + mot + (b", system-ui" if mot == b"-apple-system" else b"")


def traduire(corps, nom):
    """Un fichier de l'interface, la remplaçante nommée devant la police du système. Sur un Mac, ce nom ne désigne rien."""
    if not nom.endswith((".css", ".js", ".mjs", ".html", ".htm")):
        return corps
    if nom.endswith(".css"):
        return EN_CSS.sub(lambda m: _devant(m[1] or m[2]), corps)
    return EN_JS.sub(lambda m: (m[1] or b"") + _devant(m[2] or m[3] or m[4]), corps)


def fichier(sort=False):
    """`sort` : la page part ailleurs, elle ne prend que ce qui peut se redistribuer."""
    return LIBRE if sort or not os.path.isfile(APPLE) else APPLE


def piece(sort=False):
    with open(fichier(sort), "rb") as d, open(FIXE, "rb") as e, open(os.path.join(ICI, "police.js"), "rb") as j:
        return (b"window.POLICE = 'data:font/woff2;base64," + base64.b64encode(d.read()) + b"';\n"
                b"window.POLICE_FIXE = 'data:font/woff2;base64," + base64.b64encode(e.read()) + b"';\n" + j.read())
