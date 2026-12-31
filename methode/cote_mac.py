#!/usr/bin/env python3
"""La moitié « Mac » : le contrat vérifié sur la vraie application, cachée. À lancer sur un Mac ; une app Tauri ou Electron
s'y essaie aussi sous Linux (`xvfb-run -a`), sans les mesures que le poste ne donne pas (`nonMesures`).

    python3 methode/cote_mac.py <app.json>              vérifier
    python3 methode/cote_mac.py <app.json> --relever    vérifier, puis réécrire le relevé et l'effet attendu de chaque essai
    python3 methode/cote_mac.py <app.json> --epreuve    une casse posée exprès par règle : chacune doit se voir
    python3 methode/cote_mac.py <app.json> --photos=<dossier>
                                                        vérifier, et photographier la fenêtre cachée à chaque lieu et chaque
                                                        forme (une fenêtre que le Swift assemble, fenetreFaite)

  M1. chaque objet rend ce que le contrat déclare : ses champs et leurs types, ou sa seule valeur et son type ;
  M2. chaque essai rend ce qu'il annonce et change exactement les objets annoncés, que le contrat permet de changer ;
  M3. le relevé est à jour : l'app répond aujourd'hui ce qu'il contient, et, pour une fenêtre que le Swift assemble, pose
      chaque page là où il le dit ;
  M4. la vraie interface, dans la vraie fenêtre cachée, rejoint le cœur, chaque page emboîtée comprise, et ne lui dit rien
      d'étranger au contrat ; chaque fenêtre à part (aPart) aussi, et l'app en a ouvert autant que le cœur le dit. L'interface
      est la première fenêtre ouverte, ou la page d'entrée si la fiche dit `principale` (ouverte par une action du contrat si
      elle ne s'ouvre qu'à la demande) ; `principale: false`, une app sans interface principale : M4 ne juge que les fenêtres à part ;
  M5. rien ne vient à l'écran : aucune fenêtre visible, aucun focus pris.

Une interface vide sur un poste qui n'affiche aucune page (un bac à sable) n'est pas une faute M4 : une page témoin, sans rien
de l'application, le distingue, et la sortie dit « poste » et par où passer."""
import json, os, sys, time, urllib.parse

from fiche import dans, depliees, ecarts_message, ecarts_objet, options, valeurs
from lien import Mac, Refus

REGLES = ("M1", "M2", "M3", "M4", "M5")


def monde(f, mac):
    """Tous les objets qui se lisent sans clé, à cet instant."""
    return {o: mac.lire(o) for o, c in f.contrat["objets"].items() if not c.get("params")}


def aller(f, mac, lieu, chemin=None):
    mac.neuf()
    for a in f.essais["lieux"][lieu]:
        args = valeurs(a.get("args", {}), monde(f, mac))
        mac.faire(a["action"], args)
        if chemin is not None:
            chemin.append({"action": a["action"], "args": args})
    return monde(f, mac)


def formes(f, mini):
    """Les tailles de la fiche, une fois chacune : (taille, plein écran)."""
    l = [(list(mini if x["taille"] == "min" else x["taille"]), bool(x.get("pleinEcran"))) for x in f.formes.values()]
    return [x for i, x in enumerate(l) if x not in l[:i]]


def places(f, mac, lieu, mini, photos=None):
    """Où le Swift pose chaque page dans ce lieu, à chaque forme : relevé sur la vraie fenêtre cachée, au format qu'attend
    assemblee.js. Le nom d'une page vient de son adresse, rapportée aux fichiers de fenetreFaite ; son sujet, de ?sujet=.
    z : 0 pour une page qui n'en recouvre aucune, sinon un de plus que la plus haute de celles qu'elle recouvre."""
    noms = {os.path.realpath(os.path.join(f.interface, x.split("?")[0])): n for n, x in f.assemblee["pages"].items()}
    l = []
    for taille, plein in formes(f, mini):
        photo = photos and os.path.join(photos, f"{lieu}-{taille[0]}x{taille[1]}{'-plein' if plein else ''}.png".replace(" ", "-"))
        d, pages = mac.places(taille, plein, photo), []
        for v in d["vues"]:
            u = urllib.parse.urlparse(v["url"])
            chemin = os.path.realpath(urllib.parse.unquote(u.path))
            p = {"page": noms.get(chemin, os.path.basename(chemin)), "cadre": v["cadre"], "visible": v["visible"]}
            if s := urllib.parse.parse_qs(u.query).get("sujet"):
                p["sujet"] = s[0]
            x, y, w, h = p["cadre"]
            dessous = [q["z"] for q in pages if min(x + w, q["cadre"][0] + q["cadre"][2]) > max(x, q["cadre"][0])
                       and min(y + h, q["cadre"][1] + q["cadre"][3]) > max(y, q["cadre"][1])]
            p["z"] = max(dessous) + 1 if dessous else 0
            pages.append(p)
        l.append({"lieu": lieu, "taille": taille, "pleinEcran": plein, "pages": pages, **({"photo": d["photo"]} if photos else {})})
    return l


def fige(f, m):
    """Ce qui dépend de cette machine (place sur le disque…) entre au relevé avec une valeur d'exemple."""
    return {o: f.essais["ambiants"].get(o, v) for o, v in m.items()}


def attendre(voir, bon, au_plus=10):
    """Regarder jusqu'à ce que ce soit bon : un effet attendu, jamais un délai supposé suffisant."""
    fin = time.monotonic() + au_plus
    while not bon(d := voir()) and time.monotonic() < fin:
        time.sleep(0.05)
    return d


def ouvertes(f, monde):
    """Combien de fenêtres à part le cœur dit ouvertes."""
    return sum(len(dans(monde, o) or []) for o in {x["objet"] for x in f.a_part.values() if x.get("objet")})


def est_principale(f, x):
    """Cette fenêtre montre-t-elle l'interface principale que la fiche nomme (`principale`) ?"""
    return (x.get("adresse") or "").split("?")[0] == f.page_principale()


def interface_principale(f, mac):
    """Ce que montre l'interface principale : la première fenêtre ouverte, ou, si la fiche dit `principale`, celle de sa page
    d'entrée, parmi toutes. None : elle n'est pas ouverte."""
    i = mac.dit("interface")
    if f.page_principale() is None:
        return i
    return next((x for x in [i, *mac.dit("apart")["fenetres"]] if est_principale(f, x)), None)


def a_part_ouvertes(f, fenetres):
    """Les fenêtres que l'app a ouvertes en plus de la principale. Si la fiche dit `principale`, seules comptent celles qui montrent
    une page d'aPart : une page de travail cachée n'est pas une fenêtre à part."""
    if f.page_principale() is None and f.principale is not False:
        return fenetres
    pages = {x["entree"].split("?")[0] for x in f.a_part.values()}
    return [x for x in fenetres if (x.get("adresse") or "").split("?")[0] in pages]


def deja(f):
    """Le relevé d'avant, s'il y en a un. Le premier, pris hors d'un Mac, laisse vides les mesures que le poste ne prend pas."""
    return f.releve_lu() if os.path.exists(f.releve) else {}


def mesurer(w, cles, ancien, non):
    """Les mesures d'une fenêtre. Celles que le poste ne sait pas prendre (`nonMesures` : les feux et la plus petite taille, hors
    d'un Mac) sont reprises du relevé, et nommées dans `non` : rien d'inventé, rien de jugé."""
    for k in w.get("nonMesures", []):
        non.add(k)
    return {k: (ancien() or {}).get(k) if k in w.get("nonMesures", []) else w[k] for k in cles}


def fenetre_a_part(f, mac, lieu, monde, casse, non=None):
    """La fenêtre à part de ce lieu, cachée : ses mesures, et ce qu'on lui reproche (M4)."""
    if (o := f.a_part[lieu].get("objet")) and not dans(monde, o):
        return None, [f"lieu {lieu} : {o} n'y nomme aucune fenêtre ouverte"]
    page = f.page_de(lieu, monde)
    vue = lambda d: next((x for x in d["fenetres"] if x["adresse"] == page), None)
    w = vue(attendre(lambda: mac.dit("apart"), lambda d: (x := vue(d)) and x["texte"].strip() and x["messages"]))
    if casse == "M4" and w:
        w = {**w, "texte": ""}
    if not w:
        return None, [f"lieu {lieu} : l'app n'a pas ouvert de fenêtre sur {page}"]
    l = [f"lieu {lieu} : la fenêtre à part est restée vide"] * (not w["texte"].strip())
    l += [f"lieu {lieu} : la fenêtre à part n'a rien demandé au cœur"] * (not w["messages"])
    ancien = lambda: (deja(f).get("aPart") or {}).get(lieu)
    return mesurer(w, ("feux", "taille", "tailleMin"), ancien, non if non is not None else set()), l + [x for m in w["messages"] for x in ecarts_message(f.contrat, m)]


def passage(f, casse=None, photos=None):
    """Tout jouer une fois. Rend le relevé, l'effet de chaque essai, et les fautes [(règle, texte)].
    `photos` : un dossier où photographier la fenêtre cachée, à chaque lieu et chaque forme (fenetreFaite seulement)."""
    C, E, fautes, effets = f.contrat, f.essais, [], []
    faute = lambda r, t: (r, t) in fautes or fautes.append((r, t))
    mac = Mac(f, casse)
    try:
        releve = {"heure": E["heure"], "depart": next(iter(E["lieux"])), "lieux": {}, "chemins": {}, "lectures": {}, "apres": []}
        # Une fenêtre que le Swift assemble : la place de chaque page, dans chaque lieu et chaque forme, entre au relevé.
        mini = mac.dit("fenetre")["tailleMin"] if f.assemblee else None
        if f.assemblee:
            releve["places"] = []
        if f.a_part:
            releve["aPart"] = {}
        a_part, non = [], set()

        def compter(ou, m):
            if f.a_part and (n := len(a_part_ouvertes(f, mac.dit("apart")["fenetres"]))) != ouvertes(f, m):
                faute("M4", f"{ou} : le cœur dit {ouvertes(f, m)} fenêtre(s) à part, l'app en a {n}")
        for lieu in E["lieux"]:
            try:
                vrai = aller(f, mac, lieu, chemin := [])
            except (Refus, KeyError, IndexError) as x:
                faute("M2", f"lieu {lieu} : inaccessible ({x})")
                continue
            releve["lieux"][lieu], releve["chemins"][lieu] = fige(f, vrai), chemin
            if f.assemblee:
                releve["places"] += places(f, mac, lieu, mini, photos)
            compter(f"lieu {lieu}", vrai)
            if lieu in f.a_part:
                mesures, reproches = fenetre_a_part(f, mac, lieu, vrai, casse, non)
                releve["aPart"][lieu] = mesures
                a_part += reproches
            for o, v in vrai.items():
                for x in ecarts_objet(C, o, v):
                    faute("M1", x)
            for l in E["lectures"]:
                if l["lieu"] == lieu:
                    for p in depliees(l["params"], vrai):
                        try:
                            v = mac.lire(l["objet"], p)
                        except Refus as x:
                            faute("M1", f"{l['objet']} {p} : refus {x}")
                            continue
                        for x in ecarts_objet(C, l["objet"], v):
                            faute("M1", x)
                        if {"params": p, "valeur": v} not in releve["lectures"].setdefault(l["objet"], []):
                            releve["lectures"][l["objet"]].append({"params": p, "valeur": v})
        for e in E["essais"]:
            try:
                avant = aller(f, mac, e["lieu"])
            except (Refus, KeyError, IndexError) as x:
                effets.append({"rend": f"lieu inaccessible ({x})", "change": []})
                releve["apres"].append({})
                continue
            try:
                mac.faire(e["action"], valeurs(e.get("args", {}), avant))
                rend = "fait"
            except Refus as x:
                rend = f"refus {x}"
            except (KeyError, IndexError) as x:
                rend = f"argument introuvable ({x})"
            apres, permis = monde(f, mac), C["actions"][e["action"]]
            compter(f"{e['action']} ({e['lieu']})", apres)
            change = sorted(o for o in apres if o not in E["ambiants"] and apres[o] != avant[o])
            effets.append({"rend": rend, "change": change})
            releve["apres"].append({o: apres[o] for o in change})
            if x := [o for o in change if o not in permis["change"]]:
                faute("M2", f"{e['action']} ({e['lieu']}) change {', '.join(x)}, que le contrat n'annonce pas")
            if rend.startswith("refus ") and rend[6:] not in permis.get("refus", []):
                faute("M2", f"{e['action']} ({e['lieu']}) : {rend}, que le contrat n'annonce pas")
        mac.neuf()
        # Une interface principale qui ne s'ouvre qu'à la demande (fiche, principale) : l'action du contrat qui l'ouvre.
        page, ouvrir = f.page_principale(), (f.principale or {}).get("ouvrir")
        if ouvrir:
            try:
                mac.faire(ouvrir["action"], valeurs(ouvrir.get("args", {}), monde(f, mac)))
            except (Refus, KeyError, IndexError) as x:
                faute("M4", f"l'interface principale ({page}) ne s'ouvre pas : {ouvrir['action']}, {x}")
        w = mac.dit("fenetre")
        # Les mesures de la fenêtre principale ; ouverte après la première, ce sont celles de sa fenêtre à elle. Sans interface
        # principale, il n'y a rien à mesurer.
        vue = page and next((x for x in mac.dit("apart")["fenetres"] if est_principale(f, x)), None)
        releve["fenetre"] = {} if f.principale is False else mesurer(vue or w, ("feux", "tailleMin"), lambda: deja(f).get("fenetre"), non)
        if non:
            print(f"· {', '.join(sorted(non))} : pas mesurés sur ce poste, repris du relevé ; M3 ne les juge pas ici, un Mac le fait")
        if casse == "M5":
            w["visibles"] = 1
        # `vues` : même repartie depuis, une fenêtre qui est passée à l'écran compte. Un banc plus ancien ne la dit pas.
        if w["visibles"] or w["devant"] or w.get("vues"):
            faute("M5", f"l'app est venue à l'écran : {w['visibles']} fenêtre(s) visible(s), premier plan : {'oui' if w['devant'] else 'non'}"
                  + "".join(f" ; vue pendant l'essai : {x}" for x in w.get("vues", [])))
        # L'interface s'est-elle dessinée avec ce que le cœur lui a répondu ?
        # Une interface faite de plusieurs pages n'est dessinée que si chaque page emboîtée a parlé au cœur et montre ses réponses.
        # Sans interface principale (fiche, principale : false), M4 ne juge que les fenêtres à part.
        absente = {"texte": "", "messages": [], "absente": True}
        i = None if f.principale is False else attendre(
            lambda: interface_principale(f, mac) or absente, lambda d: d["texte"].strip() and d["messages"]
            and len(d.get("cadres", [])) >= d.get("emboitees", 0) and all(t.strip() for t in d.get("cadres", [])))
        if casse == "M4" and i:
            i = {"texte": "", "messages": []}
        # Une interface muette sur un poste qui n'affiche aucune page (un bac à sable) n'accuse pas l'application. Un poste qui
        # n'affiche aucune page ne prouve rien non plus contre une fenêtre à part.
        juge = True
        if (i and not (i["messages"] and i["texte"].strip())) or (i is None and a_part):
            t = attendre(lambda: mac.dit("temoin"), lambda d: d["texte"].strip() == d["attendu"] or d["etat"] != "en chargement")
            if t["texte"].strip() != t["attendu"]:
                faute("poste", "ce poste n'affiche aucune page : la page témoin, sans rien de l'application, est restée vide"
                      + f" ({t['etat']})" + ". M4 n'est pas jugée, l'application n'est pas en cause."
                      " Lancer l'essai hors du bac à sable de la session : par l'outil MCP cote_mac du serveur de Düppel")
                juge = False
        i = i if juge else None
        for x in a_part if juge else []:
            faute("M4", x)
        if i and i.get("absente"):
            faute("M4", f"l'interface principale ({page}) n'est ouverte dans aucune fenêtre"
                  + ("" if ouvrir else " : si elle ne s'ouvre qu'à la demande, la fiche dit l'action qui l'ouvre (principale, ouvrir)"))
            i = None
        # La première fenêtre n'est peut-être pas l'interface : une page de travail cachée, dans une app de barre des menus.
        autre = "" if page or f.principale is False else " ; si cette première fenêtre n'est pas l'interface, la fiche le dit (principale)"
        if i and not i["messages"]:
            faute("M4", "la vraie interface n'a rien demandé au cœur" + autre)
        if i and not i["texte"].strip():
            faute("M4", "la vraie interface est restée vide" + autre)
        if i and (n := i.get("emboitees", 0) - len(i.get("cadres", []))) > 0:
            faute("M4", f"{n} page(s) emboîtée(s) sur {i['emboitees']} n'ont rien demandé au cœur")
        if i and (n := sum(not t.strip() for t in i.get("cadres", []))):
            faute("M4", f"{n} page(s) emboîtée(s) sont restées vides")
        for m in i["messages"] if i else []:
            for x in ecarts_message(C, m):
                faute("M4", x)
    finally:
        mac.fermer()
    return releve, effets, fautes


def differences(a, b, ou=""):
    """Où deux relevés diffèrent, en chemins lisibles."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(a.keys() | b.keys()) for x in differences(a.get(k), b.get(k), f"{ou}.{k}" if ou else k)]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in differences(p, q, f"{ou}.{i}")]
    return [] if a == b else [ou]


def juger(f, releve, effets, ancien):
    fautes = []
    for e, d in zip(f.essais["essais"], effets):
        if d != {"rend": e.get("rend", "fait"), "change": e.get("change")}:
            fautes.append(("M2", f"{e['action']} ({e['lieu']}) : {d['rend']}, change {d['change']} ; attendu {e.get('rend', 'fait')}, {e.get('change')}"))
    if x := differences(ancien, releve):
        fautes.append(("M3", f"le relevé n'est plus à jour ({', '.join(x[:4])}{'…' if len(x) > 4 else ''}) : --relever si c'est voulu"))
    return fautes


def ecrire_essais(f):
    """Une ligne par lieu, par lecture et par essai : un changement se lit dans l'historique."""
    dit = lambda v: json.dumps(v, ensure_ascii=False)
    def bloc(v):
        if isinstance(v, list) and v and isinstance(v[0], dict):
            return "[\n    " + ",\n    ".join(map(dit, v)) + "\n  ]"
        if isinstance(v, dict):
            return "{\n    " + ",\n    ".join(f"{dit(k)}: {dit(x)}" for k, x in v.items()) + "\n  }"
        return dit(v)
    with open(f.f_essais, "w", encoding="utf-8") as d:
        d.write("{\n  " + ",\n  ".join(f"{dit(k)}: {bloc(v)}" for k, v in f.essais.items()) + "\n}\n")


def main():
    f, _, opt = options(__doc__)
    # Le vrai cœur se juge sur son contrat à lui, sans les objets et les actions qui n'existent que simulés.
    f.contrat_exige("cote_mac")
    f.contrat = f.contrat_du_coeur
    if "--epreuve" in opt:
        ancien, rates = f.releve_lu(), 0
        for r in REGLES + ("M3 places",) * bool(f.assemblee):
            if r == "M4" and f.principale is False and not f.a_part:
                print("· M4 : rien à juger, l'app n'a ni interface principale (fiche, principale : false) ni fenêtre à part")
                continue
            releve, effets, fautes = passage(f, r)
            # M3 : l'app n'a pas changé, c'est le relevé qu'on vieillit ; « M3 places » : une page y est décalée de 10 points,
            # comme une fenêtre qui n'existe plus.
            vieux = {**ancien, "fenetre": {}} if r == "M3" else ancien
            if r == "M3 places":
                vieux = json.loads(json.dumps(releve))
                vieux["places"][0]["pages"][0]["cadre"][0] += 10
            if poste := [t for x, t in fautes if x == "poste"]:
                sys.exit(f"✗ épreuve impossible : {poste[0]}")
            vue = r.split()[0] in {x for x, _ in fautes + juger(f, releve, effets, vieux)}
            rates += not vue
            print(f"{'✓' if vue else '✗'} {r} : la casse posée exprès est {'vue' if vue else 'passée sans être vue'}")
        sys.exit(1 if rates else 0)
    debut = time.monotonic()
    photos = next((o.split("=", 1)[1] for o in opt if o.startswith("--photos=")), None)
    if photos:
        os.makedirs(photos, exist_ok=True)
    releve, effets, fautes = passage(f, photos=photos and os.path.abspath(photos))
    if photos:
        print(f"Photos de la fenêtre cachée : {photos} ({sum(bool(x.get('photo')) for x in releve.get('places', []))} écrites)")
        for x in releve.get("places", []):
            x.pop("photo", None)
    if "--relever" in opt and fautes:
        print("Rien n'est réécrit : un relevé pris sur une app en faute ferait de la faute la référence.")
    elif "--relever" in opt:
        for e, d in zip(f.essais["essais"], effets):
            e.pop("rend", None)
            e["change"] = d["change"]
            if d["rend"] != "fait":
                e["rend"] = d["rend"]
        ecrire_essais(f)
        with open(f.releve, "w", encoding="utf-8") as d:
            json.dump(releve, d, ensure_ascii=False, indent=1, sort_keys=True)
            d.write("\n")
        print("Relevé et effets réécrits : les relire avant de les garder, ils deviennent ce qui est attendu.")
    else:
        fautes += juger(f, releve, effets, f.releve_lu())
    for e, d in zip(f.essais["essais"], effets):
        print(f"· {e['action']} ({e['lieu']}) : {d['rend']}, {'change ' + ', '.join(d['change']) if d['change'] else 'ne change rien'}")
    A, faites = f.contrat["actions"], {e["action"] for e in f.essais["essais"]}
    lus = {o for m in releve["lieux"].values() for o in m} | set(releve["lectures"])
    for a in A:
        if a not in faites:
            print(f"  sans essai : {a}" + (f" ({A[a]['mac']})" if A[a].get("mac") else ""))
    for r, t in fautes:
        print(f"✗ {r} {t}")
    print(f"{len(lus)} objets lus sur {len(f.contrat['objets'])}, {len(faites)} actions essayées sur {len(A)}, "
          f"{len(effets)} essais, {len(fautes)} faute(s), {time.monotonic() - debut:.0f} s")
    sys.exit(1 if fautes else 0)


if __name__ == "__main__":
    main()
