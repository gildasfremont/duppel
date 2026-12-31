#!/usr/bin/env python3
"""Brancher une application sur Düppel, ou la remettre à niveau : le même geste, la même liste.

    python3 methode/configurer.py <app.json>

Rien ne retient ce qui a été fait avant, ni depuis quelle version : l'outil lit la fiche et les fichiers qu'elle nomme, tels
qu'ils sont, et dit ce qui est en place, ce qui reste à faire, ce qui se choisit. La fiche peut ne pas exister encore.
Il ne lance et ne modifie rien.

Un changement de Düppel qui demande quelque chose aux applications s'ajoute ici, en un réglage de plus : c'est ainsi qu'elles
l'apprennent toutes, la nouvelle venue comme celle qui se met à jour. Jamais une consigne faite pour une seule."""
import json, os, subprocess, sys

import fiche

FAIT, A_FAIRE, AU_CHOIX = "✓", "→", "·"
ICI = os.path.dirname(os.path.abspath(__file__))


class Lue(dict):
    """La fiche, qui retient les réglages que fiche.py lui demande : ce sont ceux que cette version connaît. Une liste écrite ici
    oublierait le prochain."""
    def __init__(self, d):
        super().__init__(d)
        self.connus = set()

    def get(self, k, *defaut):
        self.connus.add(k)
        return super().get(k, *defaut)

    def __getitem__(self, k):
        self.connus.add(k)
        return super().__getitem__(k)


class App:
    """La fiche brute, même incomplète, et de quoi interroger ses fichiers."""
    def __init__(self, chemin):
        self.chemin, self.dossier = os.path.abspath(chemin), os.path.dirname(os.path.abspath(chemin))
        self.la = os.path.isfile(self.chemin)
        self.faute, d = None, {}
        if self.la:
            try:
                with open(self.chemin, encoding="utf-8") as f:
                    d = json.load(f)
                if not isinstance(d, dict):
                    self.faute, d = "un objet JSON était attendu", {}
            except ValueError as x:
                self.faute = f"JSON illisible, {x}"
        self.d = d
        self.sien = bool(d.get("fauxMac"))

    def fichier(self, nom):
        return os.path.normpath(os.path.join(self.dossier, nom))

    def manque(self, *cles):
        """Parmi ces clés, celles qui ne sont pas dans la fiche, ou dont le fichier n'est pas là."""
        l = []
        for c in cles:
            v = self.d.get(c)
            if not v:
                l.append(c)
            else:
                l += [f"{c} ({x})" for x in (v if isinstance(v, list) else [v]) if isinstance(x, str) and not os.path.exists(self.fichier(x))]
        return l

    def lu(self, cle):
        try:
            with open(self.fichier(self.d[cle]), encoding="utf-8") as f:
                return json.load(f)
        except (KeyError, OSError, ValueError, TypeError):
            return {}

    def raccord(self):
        t = ""
        for x in self.d.get("fauxMac", []):
            if os.path.isfile(self.fichier(x)):
                with open(self.fichier(x), encoding="utf-8", errors="replace") as f:
                    t += f.read()
        return t


# Un réglage : son titre, la section du guide qui l'explique, et sa lecture de l'application. Elle rend (état, phrase), ou None
# s'il ne la concerne pas. L'ordre est celui où les faire.
def la_fiche(a):
    if not a.la:
        return A_FAIRE, f"elle n'existe pas encore : l'écrire dans {a.chemin}, en commençant par interface, entree, releve et formes"
    if a.faute:
        return A_FAIRE, a.faute
    if m := [k for k in ("interface", "entree", "releve", "formes") if not a.d.get(k)]:
        return A_FAIRE, "il manque " + ", ".join(m)
    lue, lire = Lue(a.d), fiche.lu
    fiche.lu = lambda f: lue if os.path.abspath(f) == a.chemin else lire(f)
    try:
        fiche.Fiche(a.chemin)
    except SystemExit as x:
        return A_FAIRE, str(x)
    except (KeyError, OSError, ValueError, TypeError, AttributeError) as x:
        return A_FAIRE, f"elle ne se lit pas : {type(x).__name__}, {x}"
    finally:
        fiche.lu = lire
    if x := sorted(set(a.d) - lue.connus):
        return A_FAIRE, f"cette version de Düppel ne connaît pas {', '.join(x)} : une faute de frappe, ou un réglage disparu"
    return FAIT, "elle se lit, et ses parties se tiennent"


def l_interface(a):
    if m := a.manque("interface"):
        return A_FAIRE, "il manque " + ", ".join(m)
    e = os.path.join(a.fichier(a.d["interface"]), a.d.get("entree", ""))
    return (FAIT, "sa page de départ est là") if a.d.get("entree") and os.path.isfile(e) else (A_FAIRE, f"sa page de départ n'est pas là : {e}")


def le_faux_mac(a):
    if a.sien:
        m = a.manque("fauxMac")
        return (A_FAIRE, "il manque " + ", ".join(m)) if m else (FAIT, "l'application garde le sien")
    if m := a.manque("contrat", "essais", "regles"):
        return A_FAIRE, f"il manque {', '.join(m)} ; ou fauxMac, si l'application a déjà le sien"
    return FAIT, "contrat, essais et règles sont là"


def le_releve(a):
    if a.manque("releve"):
        return A_FAIRE, "pas encore de relevé : " + ("le faire avec les moyens de l'application, sur un Mac" if a.sien else "cote_mac avec relever, sur un Mac")
    return FAIT, "il est là ; qu'il soit à jour se vérifie par cote_mac" if not a.sien else "il est là"


def la_vraie_app(a):
    if a.d.get("lancer"):
        return FAIT, "lancer est dans la fiche ; que l'app soit compilée ne se voit pas ici"
    return (AU_CHOIX if a.sien else A_FAIRE), "ajouter lancer : la vraie app, cachée, répond alors à la page d'essai (piloter avec vrai). Si son banc parle un autre langage, lancer nomme un petit programme qui traduit"


def le_dehors(a):
    if not a.d.get("lancer"):
        return None
    if a.d.get("bac"):
        return FAIT, "bac : l'app cachée est enfermée, loin des données de la personne et du réseau"
    if not (a.d.get("contrat") or a.d.get("auDehors")):
        return A_FAIRE, "rien ne retient l'app cachée : ajouter bac (l'enfermer), ou auDehors (dire quelles actions agissent pour de vrai)"
    return AU_CHOIX, "les actions qui agissent au-dehors sont dites. Ajouter bac si l'app sait lire de vraies données (contacts, agenda, fichiers)"


def le_raccord(a):
    if not (a.sien and a.d.get("lancer")):
        return None
    if a.d.get("pages"):
        return FAIT, "la fiche décrit la forme du faux Mac (pages), la méthode écrit le raccord"
    t = a.raccord()
    m = [k for k in ("objets", "accorder", "simuler", "demander", "lireAuVrai") if k not in t]
    if not m:
        return FAIT, "le faux Mac de l'application sait passer la main à la vraie"
    if a.d.get("contrat") and "FauxMac" in t:
        return AU_CHOIX, f"ne parle pas de {', '.join(m)} : à ajouter seulement si ses noms ne sont pas ceux du contrat"
    return A_FAIRE, f"le raccord ne parle pas de {', '.join(m)}. Si le monde du faux Mac est rangé par page, pages dans la fiche suffit"


def les_chemins(a):
    if not a.d.get("lancer") or a.d.get("chemins") or a.lu("releve").get("chemins"):
        return None
    return AU_CHOIX, "ni le relevé ni la fiche ne disent comment mener la vraie app à un lieu : elle part toujours de son départ. Ajouter chemins"


def les_symboles(a):
    s = a.d.get("symboles")
    if s:
        d = a.fichier(s["dossier"]) if isinstance(s, dict) and s.get("dossier") else ""
        return (FAIT, "ils sont dessinés et gardés avec l'application") if os.path.isdir(d) and os.listdir(d) else \
            (A_FAIRE, "la fiche les déclare, aucun n'est encore dessiné : lancer symboles sur un Mac, puis commiter le dossier")
    # Un cœur qui dessine des symboles du système, et une page qui reçoit des images de l'app : ils passent par là.
    for x in ((a.d.get("portee") or {}).get("coeur") or []) if a.d.get("servis") else []:
        x = a.fichier(x)
        for f in [x] if os.path.isfile(x) else (os.path.join(d, n) for d, _, l in os.walk(x) for n in l):
            if f.endswith(".swift"):
                with open(f, encoding="utf-8", errors="replace") as t:
                    if "systemSymbolName" in t.read():
                        return A_FAIRE, f"{os.path.relpath(f, a.dossier)} dessine des symboles du système. Si l'interface les demande à l'app, la page d'essai n'en montre qu'un carré gris : ajouter symboles"
    return None


def les_matieres(a):
    def nomme(ou, fins, mot):
        for x in ou:
            for f in [x] if os.path.isfile(x) else (os.path.join(d, n) for d, _, l in os.walk(x) for n in l):
                if f.endswith(fins):
                    with open(f, encoding="utf-8", errors="replace") as t:
                        if mot in t.read():
                            return os.path.relpath(f, a.dossier)
    demande = nomme([a.fichier(a.d["interface"])] if isinstance(a.d.get("interface"), str) else [], (".css", ".js", ".mjs", ".html", ".htm"), "-apple-visual-effect")
    if not demande:
        return None
    if a.d.get("matieres") == "macos":
        return FAIT, "celles que l'interface demande à macOS se montrent"
    active = nomme([a.fichier(x) for x in (a.d.get("portee") or {}).get("coeur") or []], (".swift", ".m", ".mm"), "seSystemAppearance")
    return (A_FAIRE, f"{demande} demande des matières à macOS, et {active} active le réglage qui les dessine : la page d'essai ne les montre pas. Ajouter matieres") if active else \
        (AU_CHOIX, f"{demande} demande des matières à macOS, sans que rien, dans les sources que portee nomme, n'active le réglage qui les dessine : l'app ne les montre pas, l'essai non plus. S'il est activé ailleurs, ajouter matieres")


def la_portee(a):
    p = a.d.get("portee") or {}
    if m := [k for k in ("coeur", "dansLApp") if not p.get(k)]:
        return A_FAIRE, f"portee ne dit pas {' ni '.join(m)} : prevoir ne peut pas annoncer si une modification demande une recompilation"
    return FAIT, "prevoir sait ce qu'une modification entraîne"


def les_simulations(a):
    actions = {**{k: 1 for k, c in (a.lu("contrat").get("actions") or {}).items() if isinstance(c, dict) and c.get("mac")}, **(a.d.get("auDehors") or {})}
    m = sorted(set(actions) - set(a.lu("simulations").get("actions") or {}))
    if m:
        return AU_CHOIX, f"sans simulation, ces actions ne montrent rien dans la page d'essai : {', '.join(m)}"
    return (FAIT, "les actions qui agissent au-dehors ont leurs issues") if actions else None


def les_copies(a):
    """Un fichier de methode/ recopié ailleurs dans le projet ne suit plus Düppel. Il se reconnaît à son nom et à ses lignes."""
    racine = subprocess.run(["git", "-C", a.dossier, "rev-parse", "--show-toplevel"], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip() if os.path.isdir(a.dossier) else ""
    duppel = os.path.realpath(os.path.dirname(ICI))
    if not racine or os.path.realpath(racine) == duppel:
        return None
    lignes = lambda f: {l.strip() for l in open(f, encoding="utf-8", errors="replace") if len(l.strip()) > 20}
    miens, copies, retard = {f: os.path.join(ICI, f) for f in os.listdir(ICI) if os.path.isfile(os.path.join(ICI, f))}, 0, []
    for f in subprocess.run(["git", "-C", racine, "ls-files", "-z"], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.split("\0"):
        la = os.path.join(racine, f)
        # Celles que `installer` a posées se renouvellent par lui.
        if os.path.basename(f) not in miens or f.startswith("outils/duppel/") or os.path.realpath(la).startswith(duppel + os.sep) or not os.path.isfile(la):
            continue
        d_ici, de_la = lignes(miens[os.path.basename(f)]), lignes(la)
        if d_ici and de_la and len(d_ici & de_la) >= min(len(d_ici), len(de_la)) / 4:
            copies += 1
            if n := len(d_ici - de_la):
                retard.append(f"{f} ({n} lignes de la version actuelle n'y sont pas)")
    if retard:
        return A_FAIRE, (f"copie d'un fichier de Düppel, en retard ou retouchée : {', '.join(retard)}. Se servir plutôt de celui de Düppel ;"
                         " sinon le reprendre entier, avec ce qu'il attend des autres (fenetre.html lit le fenetre.json qu'écrit mesures, dans fenetre.py)")
    return (FAIT, "les fichiers recopiés de Düppel sont à jour") if copies else None


REGLAGES = [("Fiche", "La reprendre pour une autre application", la_fiche),
            ("Interface", "L'essai d'interface", l_interface),
            ("Faux Mac", "Une application qui a déjà son faux Mac", le_faux_mac),
            ("Relevé", "Le relevé, à une heure figée", le_releve),
            ("Vraie application", "Reliée à la vraie application", la_vraie_app),
            ("Actions au-dehors", "Reliée à la vraie application", le_dehors),
            ("Raccord", "Une application qui a déjà son faux Mac", le_raccord),
            ("Chemins", "Une application qui a déjà son faux Mac", les_chemins),
            ("Symboles", "Les symboles du système", les_symboles),
            ("Matières", "Les matières du Mac", les_matieres),
            ("Portée", "Savoir avant de modifier", la_portee),
            ("Simulations", "Simuler l'extérieur", les_simulations),
            ("Copies", "Configurer, la première fois comme après une mise à jour", les_copies)]


def main():
    if len(sys.argv) != 2 or sys.argv[1].startswith("--"):
        sys.exit(__doc__)
    a, reste = App(sys.argv[1]), 0
    for titre, section, lire in REGLAGES:
        if r := lire(a):
            etat, dit = r
            reste += etat == A_FAIRE
            print(f"{etat} {titre} : {dit}" + ("" if etat == FAIT else f". guide(\"{section}\")"))
    print(f"\n{reste} à faire (→), dans cet ordre ; · se choisit. Après chaque réglage, relancer configurer." if reste else
          "\nRien à faire ; · se choisit.")
    print("Ce que l'app fait vraiment se prouve ensuite : interface et faux_mac partout" + (", piloter avec vrai sur un Mac où elle est compilée." if a.d.get("lancer") else "."))


if __name__ == "__main__":
    main()
