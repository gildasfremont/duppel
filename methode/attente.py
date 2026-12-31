#!/usr/bin/env python3
"""Les modifications qui ne sont pas encore dans l'application, celles qui demandent le Mac (une recompilation) et les autres. La session les inscrit au fur et à mesure ; la personne les lit dans la barre
de la page d'essai (fenetre.py) et y donne son go. La liste est dans attente.json, à côté de la fiche, à commiter avec le travail.

    python3 methode/attente.py <app.json>                                 la liste
    … --ajouter [--a-ecrire] [--sans-mac] "<la modification, dite à la personne>" …     l'inscrire ; --a-ecrire : son code n'existe pas encore ;
                                                                           --sans-mac : que du web, rien à recompiler
    … --ecrit <repère> …                                                   son code est maintenant écrit
    … --go [<repère> …]                                                    la personne a dit go dans la conversation ; sans repère, tout
    … --attendre                                                           rend la main quand un go est donné dans la page : à lancer en arrière-plan
    … --fait [<repère> …]                                                  dans l'app : sort de la liste ; sans repère, ce qui a eu son go
    … --retirer <repère> …                                                 abandonné : sort de la liste sans être allé dans l'app

Un go ne vaut que pour ce que la personne a vu : une modification inscrite après attend le sien."""
import contextlib, fcntl, hashlib, json, os, sys, tempfile, time

from fiche import options

GESTES = ("ajouter", "ecrit", "go", "attendre", "fait", "retirer")


def chemin(fiche):
    return os.path.join(os.path.realpath(fiche.dossier), "attente.json")


def lire(fiche):
    if not os.path.exists(chemin(fiche)):
        return {"dernier": 0, "attente": []}
    with open(chemin(fiche), encoding="utf-8") as d:
        t = d.read()
    try:
        return json.loads(t)
    except ValueError:
        sys.exit(f"✗ {chemin(fiche)} ne se lit pas" + (" : deux branches l'ont changé, et git attend. Annuler cette fusion (git merge --abort), puis la refaire par ensemble.py --prendre, qui réunit les deux listes" if "<<<<<<<" in t else ""))


@contextlib.contextmanager
def changer(fiche):
    """La session et la page peuvent écrire au même moment : chacune son tour, et le fichier se remplace d'un coup."""
    f = chemin(fiche)
    with open(os.path.join(tempfile.gettempdir(), f"duppel-attente-{os.getuid()}-{hashlib.sha256(f.encode()).hexdigest()[:12]}"), "w") as verrou:
        fcntl.flock(verrou, fcntl.LOCK_EX)
        t = lire(fiche)
        yield t
        with open(f + ".neuf", "w", encoding="utf-8") as d:
            json.dump(t, d, ensure_ascii=False, indent=1)
            d.write("\n")
        os.replace(f + ".neuf", f)


def reunir(base, nous, eux):
    """La liste de deux branches : (la liste, ce qui a changé de repère). Une modification se reconnaît à sa phrase ; sortie d'un côté,
    elle est sortie ; écrite ou accordée d'un côté, elle l'est. Deux modifications au même repère : celle des autres en prend un neuf."""
    par = lambda t: {x["dit"]: x for x in t["attente"]}
    B, N, E = par(base), par(nous), par(eux)
    l = [{**E.get(k, {}), **x, "ecrit": x["ecrit"] or E.get(k, x)["ecrit"]} for k, x in N.items() if k in E or k not in B]
    dernier, pris, dits = max(nous["dernier"], eux["dernier"]), {x["id"] for x in l}, []
    for x in (dict(x) for k, x in E.items() if k not in N and k not in B):
        if x["id"] in pris:
            dernier += 1
            dits.append(f"« {x['dit']} » passe de {x['id']} à M{dernier}")
            x["id"] = f"M{dernier}"
        pris.add(x["id"])
        l.append(x)
    return {"dernier": dernier, "attente": l}, dits


def go(fiche, reperes):
    """Donner le go à ces repères. Un repère parti entre-temps est ignoré : il n'y a plus rien à compiler pour lui."""
    with changer(fiche) as t:
        for x in t["attente"]:
            if x["id"] in reperes and not x.get("go"):
                x["go"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def page(fiche, direct):
    """Ce que lit la barre. `direct` : son bouton écrit le go ici même ; sinon, il donne la phrase à coller dans la conversation."""
    return json.dumps({"attente": lire(fiche)["attente"], "direct": direct, "duree": fiche.portee["duree"],
                       "lue": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, ensure_ascii=False).encode()


def dite(x):
    return f"  {x['id']}  {x['dit']} ({'sans Mac' if x.get('sansMac') else 'Mac'}, {'code écrit' if x['ecrit'] else 'code à écrire'}{', GO donné' if x.get('go') else ''})"


def main():
    fiche, mots, opt = options(__doc__)
    gestes = [g for g in GESTES if "--" + g in opt]
    if len(gestes) > 1 or (inconnus := opt - {"--" + g for g in GESTES} - {"--a-ecrire", "--sans-mac"}):
        sys.exit("✗ un seul geste à la fois" if len(gestes) > 1 else f"✗ option inconnue : {', '.join(sorted(inconnus))}")
    geste = gestes[0] if gestes else None
    if (geste in ("ajouter", "ecrit", "retirer")) != bool(mots) and geste not in ("go", "fait"):
        sys.exit(f"✗ --{geste} demande au moins un nom" if geste and not mots else "✗ des mots sans geste, ou de trop : " + ", ".join(mots))
    la = lire(fiche)["attente"]
    if geste in ("ecrit", "go", "fait", "retirer") and (absents := [m for m in mots if m not in {x["id"] for x in la}]):
        sys.exit(f"✗ pas dans la liste : {', '.join(absents)}")
    if geste == "ajouter":
        with changer(fiche) as t:
            for m in mots:
                if m not in {x["dit"] for x in t["attente"]}:
                    t["dernier"] += 1
                    t["attente"].append({"id": f"M{t['dernier']}", "dit": m, "ecrit": "--a-ecrire" not in opt, "sansMac": "--sans-mac" in opt})
    elif geste == "ecrit":
        with changer(fiche) as t:
            for x in t["attente"]:
                x["ecrit"] = x["ecrit"] or x["id"] in mots
    elif geste == "go":
        go(fiche, mots or [x["id"] for x in la])
    elif geste in ("fait", "retirer"):
        partis = set(mots) or {x["id"] for x in la if x.get("go")}
        if not partis:
            sys.exit("✗ rien n'a eu de go : dire les repères de ce qui est dans l'app")
        with changer(fiche) as t:
            t["attente"] = [x for x in t["attente"] if x["id"] not in partis]
    elif geste == "attendre":
        while not any(x.get("go") for x in lire(fiche)["attente"]):
            time.sleep(1)
    la = lire(fiche)["attente"]
    print("\n".join([f"En attente ({len(la)}) :", *map(dite, la)]) if la else "Rien en attente.")
    if oui := [x["id"] for x in la if x.get("go")]:
        suite = "mettre dans l'app, sans recompiler" if all(x.get("sansMac") for x in la if x.get("go")) else "recompiler sur le Mac"
        print(f"\nGO de la personne pour {', '.join(oui)} : {suite}, puis --fait. Le reste attend le sien.")


if __name__ == "__main__":
    main()
