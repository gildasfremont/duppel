#!/usr/bin/env python3
"""Avant de modifier : cette remarque se règle-t-elle dans l'interface web, tout de suite, ou faut-il recompiler l'application ?
Rien n'est lancé ni modifié : la fiche, le contrat et le relevé suffisent. Sans Mac ni navigateur, une fraction de seconde.

    python3 methode/prevoir.py <app.json> "<la remarque> => <besoin ou fichier>, …" …
    python3 methode/prevoir.py <app.json> --depuis=<commit>    les fichiers déjà modifiés depuis ce commit (HEAD : pas encore commités)

Un besoin est un nom du contrat, ou celui qu'il faudrait y ajouter : un objet (`taches`), un champ (`taches.note`), une action
(`tache.deplacer`), un argument (`tache.deplacer.liste`). Un fichier est reconnu à son « / » ; son chemin part de la racine du projet.

  immédiat        que du web : visible tout de suite dans la page d'essai ; dans l'app, selon la fiche (`portee.dansLApp`)
  recompilation   que du cœur
  les deux        l'écran tout de suite, devant le faux Mac ; la donnée ou l'effet, pour de vrai, après une recompilation
  sans effet      des essais, de la documentation : rien ne change dans l'app
  inconnu         ni la fiche ni le relevé ne permettent de le dire : regarder le code avant de l'annoncer"""
import difflib, json, os, subprocess, sys

import attente
from fiche import lu, options

ICI = os.path.dirname(os.path.abspath(__file__))
WEB, COEUR, RIEN, INCONNU = "web", "cœur", "rien", "inconnu"
# Sans déclaration dans la fiche, ces fichiers entrent dans un programme compilé.
COMPILES = {".swift", ".m", ".mm", ".h", ".c", ".cc", ".cpp", ".rs", ".go", ".metal", ".xib", ".storyboard", ".plist", ".entitlements", ".xcconfig", ".pbxproj"}
COMPILES_NOMS = {"Package.resolved", "Cargo.toml", "Cargo.lock"}


def git(dossier, *a):
    # Une lecture : git ne rafraîchit pas son index en passant.
    r = subprocess.run(["git", "-C", dossier, *a], capture_output=True, text=True, stdin=subprocess.DEVNULL, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    return r.stdout if not r.returncode else None


def dans(f, dossiers):
    return any(f == d or f.startswith(d.rstrip(os.sep) + os.sep) for d in dossiers)


def du_fichier(fiche, f):
    """Où tombe un fichier, et pourquoi. Le cœur d'abord : un dossier d'interface trop large ne doit pas le cacher."""
    p, ext = fiche.portee, os.path.splitext(f)[1]
    if dans(f, p["coeur"]):
        return COEUR, "le cœur, d'après la fiche"
    if f == fiche.f_contrat:
        return COEUR, "le contrat : le changer engage le cœur"
    if f in (fiche.chemin, fiche.f_essais, fiche.releve, fiche.regles, fiche.lien_traduction, fiche.f_simulations, fiche.regles_simulees, *fiche.faux_mac, attente.chemin(fiche)) or dans(f, p["sansEffet"]):
        return RIEN, "ne sert qu'aux essais, ou la fiche le dit sans effet"
    if ext in COMPILES or os.path.basename(f) in COMPILES_NOMS:
        return COEUR, "un fichier compilé, d'après son nom"
    if dans(f, [fiche.interface, *p["interface"]]):
        return WEB, "l'interface"
    if ext == ".md" or dans(f, [ICI]):
        return RIEN, "de la documentation, ou un outil d'essai"
    return INCONNU, "la fiche ne le range nulle part (`portee`)"


def montres(fiche):
    """Ce que le vrai cœur a déjà montré, d'après le relevé : les objets et leurs champs, les actions et leurs arguments."""
    objets, actions = {}, {}
    # Un relevé qui va avec un faux Mac propre à l'app a sa propre forme : il ne se lit pas ici.
    if not os.path.exists(fiche.releve) or not fiche.f_contrat:
        return None
    r = lu(fiche.releve)
    vus = [x for m in [*r["lieux"].values(), *r["apres"]] for x in m.items()] + [(o, x["valeur"]) for o, l in r["lectures"].items() for x in l]
    for o, v in vus:
        champs = objets.setdefault(o, set())
        for x in v if isinstance(v, list) else [v]:
            champs |= set(x) if isinstance(x, dict) else set()
    # Un essai ajouté depuis le relevé n'a pas encore été joué sur le vrai cœur.
    joues = fiche.essais["essais"] if len(fiche.essais["essais"]) == len(r["apres"]) else []
    for e in [*joues, *(a for c in r["chemins"].values() for a in c)]:
        actions.setdefault(e["action"], set()).update(e.get("args", {}))
    return objets, actions


def du_besoin(fiche, nom, vu):
    C = fiche.contrat
    if any(nom == n or nom.startswith(n + ".") for g in C for n in C[g] if n not in fiche.contrat_du_coeur[g]):
        return COEUR, "simulé seulement : le vrai cœur ne le connaît pas encore"
    for genre, cle, mot in (("objets", "champs", "le champ"), ("actions", "args", "l'argument")):
        tete = max((n for n in C[genre] if nom == n or nom.startswith(n + ".")), key=len, default=None)
        if tete is None:
            continue
        reste, _, dedans = nom[len(tete) + 1:].partition(".")
        c = C[genre][tete]
        if reste and reste not in {**c.get(cle, {}), **(c.get("params", {}))}:
            return COEUR, f"{mot} « {reste} » n'est pas au contrat"
        if dedans:
            return INCONNU, f"le contrat ne décrit pas l'intérieur de « {tete}.{reste} »"
        if c.get("mac"):
            return WEB, f"déjà au contrat, mais jamais essayé sur le vrai cœur ({c['mac']})"
        if vu is None:
            return INCONNU, "au contrat, mais il n'y a pas encore de relevé : rien ne dit que le cœur le fait"
        montre = vu[genre == "actions"]
        if tete not in montre or (reste and reste not in montre[tete] and reste not in c.get("params", {})):
            return INCONNU, "au contrat, mais le relevé ne le montre pas : le cœur ne le fait peut-être pas encore"
        return WEB, "le cœur le fait déjà"
    noms = [*C["objets"], *C["actions"], *(f"{o}.{k}" for o, c in C["objets"].items() for k in c.get("champs", {}))]
    proches = difflib.get_close_matches(nom, noms, 3)
    return COEUR, "pas au contrat" + (f" (noms proches : {', '.join(proches)})" if proches else "")


def verdict(genres):
    if COEUR in genres:
        return "les deux" if WEB in genres else "recompilation"
    if INCONNU in genres or not genres:
        return "inconnu"
    return "immédiat" if WEB in genres else "sans effet"


def annonce(fiche, v):
    p = fiche.portee
    d = p["duree"]
    recompile = f"recompilation ({d['secondes']} s : {d['mesure']})" if d else "recompilation (durée jamais mesurée)"
    dans_l_app = {"rechargement": "dans l'app, en rechargeant sa page, sans recompiler", "relance": "dans l'app, en la relançant, sans recompiler",
                  "recompilation": f"dans l'app, seulement après une {recompile}, car elle embarque son interface",
                  None: "dans l'app ouverte, inconnu : la fiche ne dit pas comment elle lit son interface"}[p["dansLApp"]]
    return {"immédiat": f"Que du web : visible tout de suite dans la page d'essai ; {dans_l_app}.",
            "recompilation": f"Il faut une {recompile}. Rien ne se compile sans ton accord.",
            "les deux": f"Les deux. L'écran tout de suite dans la page d'essai, avec la part du cœur simulée ; pour de vrai, une {recompile}, pas sans ton accord.",
            "sans effet": "Rien ne change dans l'app : ni web, ni recompilation.",
            "inconnu": "Pas encore sûr que ce soit que du web : je vérifie dans le code avant d'y toucher."}[v]


def lue(mot):
    """« la remarque => a, b », ou la même chose en JSON quand elle vient du serveur."""
    if mot.startswith("{"):
        r = json.loads(mot)
        return r["remarque"], r.get("besoins", []), r.get("fichiers", [])
    dit, _, suite = mot.partition("=>")
    l = [x.strip() for x in suite.split(",") if x.strip()]
    return dit.strip(), [x for x in l if "/" not in x], [x for x in l if "/" in x]


def main():
    fiche, mots, opt = options(__doc__)
    racine = os.path.realpath((git(fiche.dossier, "rev-parse", "--show-toplevel") or fiche.dossier).strip())
    # La fiche et la racine peuvent se nommer par deux chemins : tout se compare une fois résolu.
    for k in ("interface", "releve", "regles", "f_essais", "f_contrat", "chemin", "lien_traduction", "f_simulations", "regles_simulees"):
        if getattr(fiche, k):
            setattr(fiche, k, os.path.realpath(getattr(fiche, k)))
    fiche.faux_mac = [os.path.realpath(x) for x in fiche.faux_mac]
    for k in ("coeur", "interface", "sansEffet"):
        fiche.portee[k] = [os.path.realpath(x) for x in fiche.portee[k]]
    # Vérifié ici seulement : la version d'avant que comparer extrait n'a pas le cœur, et s'en passe.
    if absents := [x for k in ("coeur", "interface", "sansEffet") for x in fiche.portee[k] if not os.path.exists(x)]:
        sys.exit("\n".join(f"✗ fiche, portee : {x} n'existe pas" for x in absents))
    remarques = [lue(m) for m in mots]
    if depuis := next((o.split("=", 1)[1] for o in opt if o.startswith("--depuis=")), None):
        changes, neufs = git(racine, "diff", "--name-only", "--no-renames", "-z", depuis, "--"), git(racine, "ls-files", "--others", "--exclude-standard", "-z")
        if changes is None or neufs is None:
            sys.exit(f"✗ « {depuis} » n'est pas un commit de {racine}")
        l = [f for f in (changes + neufs).split("\0") if f]
        if l:
            remarques.append((f"Déjà modifié depuis {depuis}", [], l))
        else:
            print(f"Aucun fichier modifié depuis {depuis}.")
    elif not remarques:
        sys.exit(__doc__)
    vu, verdicts = montres(fiche), []
    for dit, besoins, fichiers in remarques:
        faits = [(b, *du_besoin(fiche, b, vu)) for b in besoins]
        # Un nom absent du contrat est à montrer autant qu'à faire : il a toujours une part web.
        genres = {g for _, g, _ in faits} | ({WEB} if any(g == COEUR for _, g, _ in faits) else set())
        faits += [(f, *du_fichier(fiche, os.path.realpath(os.path.join(racine, f)))) for f in fichiers]
        genres |= {g for _, g, _ in faits}
        v = verdict(genres)
        verdicts.append(v)
        print(f"{dit} : {v.upper()}")
        for nom, g, raison in faits:
            print(f"  · {nom} : {g}, {raison}")
        if not faits:
            print("  · ni besoin ni fichier donné : nommer ceux que la remarque demande")
        if v in ("recompilation", "les deux") and INCONNU in genres:
            print("  · une part reste inconnue : la vérifier avant de l'annoncer")
        print()
    if not verdicts:
        return
    print("Le contrat dit les noms, pas les valeurs admises ni l'effet : une valeur nouvelle, une règle ou un calcul changés sont du cœur, même sous un nom déjà là. Corriger le verdict si c'est le cas.")
    # En dernier et tout prêt : c'est la dernière chose que la session lit avant de modifier.
    print("\nMESSAGE À ENVOYER MAINTENANT à la personne, en texte, avant tout autre appel d'outil (elle ne voit pas cette sortie, et au compte rendu final c'est trop tard) :\n")
    for (dit, _, _), v in zip(remarques, verdicts):
        print(f"- {dit} : {annonce(fiche, v)}")
    if sum(v in ("recompilation", "les deux") for v in verdicts) > 1:
        print("\nUne seule recompilation suffira pour toutes, quand tu voudras.")
    if any(v in ("recompilation", "les deux") for v in verdicts):
        print("\nPuis, pour toi : inscrire chaque modification qui recompile avec l'outil attente. La personne les lit dans la barre de la page d'essai et y donne son go ; ne pas en refaire la liste dans la conversation.")


if __name__ == "__main__":
    main()
