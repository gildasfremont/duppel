"""La fiche d'une application (`app.json`) et son contrat : ce que chaque application fournit aux outils de ce dossier.
Les outils ne connaissent rien d'autre d'elle."""
import json, os, re, sys

from urllib.parse import quote

import matieres, symboles

# Les réglages que tout navigateur connaît, et le mot qui dit, dans les fichiers d'une interface, qu'elle en tient compte. L'app
# déclare les siens dans sa fiche (`parametres`), autant qu'elle veut ; un de ceux-ci n'a pas à l'être, sauf pour le changer.
CONNUS = {"thème": (r"prefers-color-scheme", {"clair": {"theme": "light"}, "sombre": {"theme": "dark"}}),
          "contraste": (r"prefers-contrast", {"ordinaire": {}, "renforcé": {"contraste": "more"}})}
# Les façons de poser une valeur : langue, theme et contraste sont ceux du navigateur ; adresse, stockage et poser prennent un
# objet ({clé: valeur}, et {"objet.champ": valeur} pour poser) ; script, un fichier joué avant la page.
MOYENS = ("langue", "theme", "contraste", "adresse", "stockage", "poser", "script")
TYPES = {"texte": str, "nombre": (int, float), "oui-non": bool, "liste": list, "objet": dict}

# L'issue qu'une action qui agit au-dehors reçoit en plus quand la vraie app est reliée ; faux-mac.js la nomme aussi.
POUR_DE_VRAI = "pour de vrai"
# Le nom de la page hôte que Düppel fabrique pour une fenêtre que le Swift assemble de plusieurs pages (`fenetreFaite`).
PAGE_FAITE = "duppel-fenetre.html"


def lu(f):
    with open(f, encoding="utf-8") as d:
        return json.load(d)


class Fiche:
    def __init__(self, chemin):
        self.chemin = os.path.abspath(chemin)
        self.dossier = os.path.dirname(self.chemin)
        d = lu(chemin)
        ici = lambda f: os.path.normpath(os.path.join(self.dossier, f))
        # L'app se lance depuis le dossier de la fiche : ses arguments en partent aussi.
        self.lancer = [ici(d["lancer"][0]), *d["lancer"][1:]] if d.get("lancer") else None
        # `bac` : l'app cachée est enfermée (bac.sb), sans les données de la personne, ni réseau, ni autre app à ouvrir.
        self.bac = bool(d.get("bac"))
        # Une fenêtre que le Swift assemble de plusieurs pages, sans page qui contienne les autres : `fenetreFaite` les nomme,
        # {pages: {nom: fichier de l'interface}, selon: [objets dont dépend leur place, « objet? » pour sa seule présence],
        # titre, fond}, et Düppel fabrique la page
        # hôte (assemblee.js) d'après la place de chacune, que le relevé dit. Elle tient lieu d'entrée.
        ff = d.get("fenetreFaite")
        self.assemblee = {"titre": "", "fond": "#ececec", "selon": [], **ff} if isinstance(ff, dict) else None
        self.f_fenetre_faite = ff
        self.interface = ici(d["interface"])
        self.entree = PAGE_FAITE if self.assemblee and not d.get("entree") else d.get("entree")
        self.entree_donnee = bool(d.get("entree"))
        if not self.entree:
            sys.exit("✗ fiche : il manque entree (ou fenetreFaite, pour une fenêtre que le Swift assemble de plusieurs pages)")
        # Une app qui a déjà son faux Mac le garde : ses fichiers, dans l'ordre, le dernier le raccordant à la méthode (METHODE.md, « Une
        # application qui a déjà son faux Mac »). Ses règles, son contrat et ses essais peuvent alors rester sous leur forme à elle.
        self.faux_mac = [ici(x) for x in d.get("fauxMac", [])]
        # Un faux Mac à elle d'une forme courante, rangé par page : la méthode le relie sans raccord (faux-mac.js, `PAGES`).
        self.pages = d.get("pages")
        if x := [k for k in ("lancer", "regles", "essais", "contrat") if not d.get(k) and not self.faux_mac]:
            sys.exit(f"✗ fiche : il manque {', '.join(x)}")
        self.regles, self.f_essais, self.f_contrat = (ici(d[k]) if d.get(k) else None for k in ("regles", "essais", "contrat"))
        # Sans contrat, les actions qui agissent au-dehors (un envoi, un micro) se disent ici, {action: ce qu'elle fait pour de vrai} :
        # devant la vraie app, elles restent simulées sauf demande. Avec un contrat, c'est `mac` qui les marque.
        self.f_au_dehors = d.get("auDehors", {})
        self.releve, self.fenetre = ici(d["releve"]), d.get("fenetre")
        # Comment mener la vraie app à chaque lieu, quand le relevé ne le dit pas (une app au faux Mac à elle) : {lieu: [{action,
        # args}]}, ou le fichier qui le porte. Ses actions sont celles que la vraie app comprend ; le relevé, s'il en a, passe avant.
        c = d.get("chemins", {})
        self.f_chemins = ici(c) if isinstance(c, str) else None
        self.chemins = (lu(self.f_chemins) if os.path.isfile(self.f_chemins) else {}) if self.f_chemins else c
        self.contrat = lu(self.f_contrat) if self.f_contrat else {"objets": {}, "actions": {}}
        self.essais = lu(self.f_essais) if self.f_essais else {"lieux": {}, "ambiants": {}, "essais": []}
        # Une app sans objet à clé ni réglage du système n'écrit ni `lectures` ni `ambiants`.
        self.essais.setdefault("lectures", []); self.essais.setdefault("ambiants", {})
        # {paramètre: {valeur: {moyen: …}}} ; la première valeur est celle de départ. Une langue se dit aussi par son seul code.
        self.declares = {k: ({l: {"langue": l} for l in v} if k == "langue" and isinstance(v, list) else v) for k, v in d.get("parametres", {}).items()}
        # Les différences que la personne veut, et que incoherences.py ne redit plus : {repère: raison}.
        self.voulues = d.get("voulues", {})
        self.plein_ecran, self.formes, self.calques = d.get("pleinEcran"), d["formes"], d.get("calques", [])
        # Une fenêtre en plus de la principale : le lieu du relevé où elle est ouverte, et sa page (METHODE.md, « Une app à plusieurs
        # fenêtres »). {lieu: {entree: « page.html?id=$id », objet, fermer: {action, args}, depuis, taille, tailleMin, feux}} : `objet`, la
        # liste du contrat qui dit lesquelles sont ouvertes ; « $id », le champ id de celle qu'on montre ;
        # `depuis`, un lieu du relevé dont celui-ci reprend l'état, quand rien d'autre que la fenêtre ne les sépare.
        self.a_part = d.get("aPart", {})
        # L'interface principale, quand ce n'est pas la première fenêtre ouverte (une app de barre des menus, dont la première est une
        # page de travail cachée) : {} pour la page d'entrée, où qu'elle soit parmi les fenêtres ; {ouvrir: {action, args}} pour une
        # page qui ne s'ouvre qu'à la demande, par une action du contrat ; false pour une app sans interface principale, dont M4 ne
        # juge que les fenêtres à part. Absente : la première fenêtre ouverte.
        self.principale = d.get("principale")
        # Une app qui montre des accolades exprès ({qui} dans un exemple de modèle) : R4 ne les prend plus pour une variable oubliée.
        self.accolades_voulues = d.get("accoladesVoulues", False)
        # Le lien de l'interface vers le cœur : son nom dans `messageHandlers`, et, si ses messages n'ont pas la forme de la
        # méthode, le fichier qui les traduit (`window.LIEN`, voir faux-mac.js).
        lien = d.get("lien", {})
        self.lien_nom = lien.get("nom", "mac")
        self.lien_traduction = ici(lien["traduction"]) if lien.get("traduction") else None
        # Une app faite avec Tauri : son cœur reçoit des commandes, une par objet et par action (`commande`). `tauri` vaut true, ou
        # {nom au contrat: commande} pour celles qui ne suivent pas la règle.
        self.tauri = {} if d.get("tauri") is True else d.get("tauri")
        # Une app faite avec Electron : un canal par objet et par action, à son nom au contrat (`ipcMain.handle`). `electron` vaut
        # true, ou {nom au contrat: canal} pour ceux qui en ont un autre ; {nom: {canal, args: [noms]}} pour un canal qui prend ses
        # arguments un par un, dans cet ordre, plutôt qu'en un seul objet.
        self.electron = {} if d.get("electron") is True else d.get("electron")
        # Son preload, que l'essai d'interface joue tel quel dans Chromium (lien-electron.js) : preload.js à côté de la fiche, ou
        # `preload`. Les apps sans Electron s'essaient dans WebKit, le moteur de leurs vues web.
        # Les canaux qu'une bibliothèque pose entre la page et l'app (un journal, `__ELECTRON_LOG__`), et non le cœur : ni l'essai du
        # cœur ni celui de l'interface ne les jugent ; dans l'interface, la page les envoie sans que rien ne réponde.
        self.hors_coeur = set(d.get("horsCoeur", []))
        self.preload = (ici(d["preload"]) if d.get("preload") else os.path.join(self.dossier, "preload.js")) if self.electron is not None else None
        self.moteur = "chromium" if self.electron is not None else "webkit"
        # Les chemins que l'app sert elle-même à son interface (des images qu'elle fabrique) : l'essai y répond par une image
        # neutre. Un fichier absent hors de ces chemins reste une faute.
        self.servis = d.get("servis", [])
        # Parmi eux, les symboles du système, montrés tels que macOS les dessine (symboles.py). `sans_symbole` : ceux que l'essai a
        # demandés et que personne n'a encore dessinés.
        self.fautes_symboles, self.sans_symbole = symboles.fautes(d.get("symboles")), set()
        self.symboles = {**d["symboles"], "dossier": ici(d["symboles"]["dossier"])} if d.get("symboles") and not self.fautes_symboles else None
        # « macos » : l'app a activé le réglage privé d'Apple, et macOS dessine les matières qu'elle nomme (matieres.py).
        self.matieres, self.fautes_matieres = d.get("matieres"), matieres.fautes(d.get("matieres"))
        # Ce qui a besoin de l'extérieur, ou que le cœur ne fait pas encore : ses issues, ses fausses données (« Simuler l'extérieur »
        # de METHODE.md). `contrat_du_coeur` : le contrat sans ce que seules les simulations connaissent.
        self.relie = False
        self.f_simulations = ici(d["simulations"]) if d.get("simulations") else None
        s = lu(self.f_simulations) if self.f_simulations else {}
        self.simulations = {"depart": s.get("depart", {}), "actions": s.get("actions", {}), "remplir": s.get("remplir", [])}
        self.regles_simulees = os.path.normpath(os.path.join(os.path.dirname(self.f_simulations), s["regles"])) if s.get("regles") else None
        self.contrat_du_coeur = self.contrat
        self.contrat = {k: {**self.contrat[k], **s.get("contrat", {}).get(k, {})} for k in ("objets", "actions")}
        # Ce qu'une modification entraîne (prevoir.py) : les chemins compilés dans l'app, les sources de l'interface si elle se
        # construit ailleurs, les fichiers sans effet sur l'app ; comment l'app ouverte prend un changement de son interface ;
        # la durée d'une recompilation, seulement si elle a été mesurée.
        self.portee = {"dansLApp": None, "duree": None, **d.get("portee", {})}
        for k in ("coeur", "interface", "sansEffet"):
            self.portee[k] = [ici(x) for x in self.portee.get(k, [])]
        if x := self.incoherences():
            sys.exit("\n".join("✗ " + l for l in x))

    def incoherences(self):
        """Le contrat et les essais se tiennent-ils, avant de lancer quoi que ce soit ?"""
        l, C, E = [], self.contrat, self.essais
        for p, vs in self.declares.items():
            if vs is False and p in CONNUS:
                continue
            if p == "taille":
                l.append("fiche, parametres : les tailles se déclarent dans formes")
            elif not isinstance(vs, dict) or not vs or not all(isinstance(m, dict) for m in vs.values()):
                l.append(f"fiche, parametres : « {p} » demande {{valeur: {{moyen: …}}}} (langue accepte une liste de codes)")
            else:
                l += [f"fiche, parametres, {p}, {v} : « {m} » n'est pas un moyen ({', '.join(MOYENS)})" for v, ms in vs.items() for m in ms if m not in MOYENS]
                l += [f"fiche, parametres, {p}, {v} : {ms['script']} manque" for v, ms in vs.items() if "script" in ms and not os.path.isfile(self.script(ms))]
        l += self.fautes_symboles + self.fautes_matieres
        l += [f"fiche : le faux Mac manque, {f}" for f in self.faux_mac if not os.path.isfile(f)]
        if self.f_chemins and not os.path.isfile(self.f_chemins):
            l.append(f"fiche, chemins : {self.f_chemins} manque")
        elif not isinstance(self.chemins, dict) or not all(isinstance(c, list) and all(isinstance(a, dict) and "action" in a for a in c) for c in self.chemins.values()):
            l.append("fiche, chemins : {lieu: [{action, args}]}, ou le fichier qui le porte")
        if not isinstance(self.voulues, dict) or not all(isinstance(r, str) and r.strip() for r in self.voulues.values()):
            l.append("fiche, voulues : {repère: raison}, et chaque différence voulue dit sa raison")
        if not isinstance(self.f_au_dehors, dict) or not all(isinstance(p, str) and p.strip() for p in self.f_au_dehors.values()):
            l.append("fiche, auDehors : {action: ce qu'elle fait pour de vrai}, une phrase par action")
        elif self.f_au_dehors and self.f_contrat:
            l.append("fiche, auDehors : avec un contrat, une action qui agit au-dehors se marque par mac au contrat")
        l += self.fautes_assemblee() + self.fautes_a_part() + self.fautes_principale()
        P = self.pages
        if P is not None and (not self.faux_mac or not isinstance(P, dict) or P.get("noms", "page/objet") not in ("page/objet", "objet")
                              or not isinstance(P.get("montree", ""), str)):
            l.append("fiche, pages : avec fauxMac, {noms: « page/objet » ou « objet », montree: « objet » ou « objet.champ »}")
        if self.faux_mac and not self.f_contrat:
            return l + ["fiche : des calques demandent un contrat"] * bool(self.calques)
        if next(iter(E["lieux"].values()), None):
            l.append("essais : le premier lieu est le départ de l'app, il n'a donc aucune action")
        l += [f"fiche : « {c} » dans servis doit commencer par / et nommer un dossier, pas la racine" for c in self.servis
              if not c.startswith("/") or not c.strip("/")]
        P = self.portee
        if P["dansLApp"] not in (None, "rechargement", "relance", "recompilation"):
            l.append("fiche, portee : dansLApp vaut rechargement, relance ou recompilation ; ne pas le mettre si on ne le sait pas")
        if P["duree"] is not None and not (isinstance(P["duree"], dict) and P["duree"].get("secondes") and P["duree"].get("mesure")):
            l.append("fiche, portee : duree demande secondes et mesure (sur quel poste, quand) ; pas de mesure, pas de durée")
        if self.lien_traduction and not os.path.isfile(self.lien_traduction):
            l.append(f"fiche : la traduction du lien manque, {self.lien_traduction}")
        feux = (self.fenetre or {}).get("feux")
        if feux is not None and not (isinstance(feux, list) and len(feux) == 4 and all(isinstance(x, (int, float)) for x in feux)):
            l.append("fiche : fenetre.feux est le rectangle des feux, quatre nombres [gauche, haut, droite, bas], comme dans le relevé")
        if self.preload and not os.path.isfile(self.preload):
            l.append(f"fiche : le preload d'Electron manque, {self.preload} (`preload` dans la fiche s'il est ailleurs)")
        if self.preload and self.lien_traduction:
            l.append("fiche : une app Electron a son lien tiré de son preload ; lien.traduction n'y sert pas")
        l += [f"fiche : le calque « {o} » doit être un objet du contrat, vide quand il est fermé" for o in self.calques if not C["objets"].get(o, {}).get("vide")]
        S = self.simulations
        l += [f"simulations : l'objet « {o} » de depart n'est pas au contrat" for o in S["depart"] if o not in C["objets"]]
        for a, s in S["actions"].items():
            if a not in C["actions"]:
                l.append(f"simulations : « {a} » n'est pas au contrat")
            if not s.get("imite") or not s.get("issues"):
                l.append(f"simulations, {a} : il faut imite (ce que l'action ferait pour de vrai) et issues ({{nom: phrase}}, la première est celle par défaut)")
        for r in S["remplir"]:
            if not r.get("nom") or not r.get("champs"):
                l.append("simulations, remplir : chaque jeu demande nom et champs")
            l += [f"simulations, remplir « {r.get('nom')} » : {a} n'a pas d'issue « {i} »" for a, i in r.get("issues", {}).items()
                  if i not in S["actions"].get(a, {}).get("issues", {})]
        for o, c in C["objets"].items():
            if ("champs" in c) == ("valeur" in c):
                l.append(f"contrat, {o} : un objet a ses champs (champs) ou n'est qu'une valeur (valeur), l'un des deux")
            l += [f"contrat, {o}{'.' + k if k else ''} : {x}" for k, t in ([(None, c["valeur"])] if "valeur" in c else list(c.get("champs", {}).items()))
                  if (x := faute_de_type(t))]
        for a, c in C["actions"].items():
            l += [f"contrat, {a} : change « {o} », qui n'est pas un objet" for o in c["change"] if o not in C["objets"]]
        suites = [*E["lieux"].values(), E["essais"]]
        for e in [x for s in suites for x in s]:
            if e["action"] not in C["actions"]:
                l.append(f"essais : « {e['action']} » n'est pas au contrat")
            elif x := [a for a in e.get("args", {}) if a not in C["actions"][e["action"]].get("args", {})]:
                l.append(f"essais, {e['action']} : argument hors du contrat, {', '.join(x)}")
        l += [f"essais : le lieu « {e['lieu']} » n'existe pas" for e in E["essais"] if e["lieu"] not in E["lieux"]]
        return l

    def fautes_assemblee(self):
        ff, A = self.f_fenetre_faite, self.assemblee
        if ff is None:
            return []
        if not A or not isinstance(A.get("pages"), dict) or not A["pages"] or not isinstance(A["selon"], list):
            return ["fiche, fenetreFaite : {pages: {nom: fichier}, selon: [objets dont dépend la place des pages]}"]
        l = ["fiche : entree ou fenetreFaite, pas les deux ; avec fenetreFaite, la page hôte est fabriquée"] * self.entree_donnee
        l += [f"fiche, fenetreFaite, {n} : {x} manque dans l'interface" for n, x in A["pages"].items()
              if not os.path.isfile(os.path.join(self.interface, str(x).split("?")[0]))]
        l += [f"fiche, fenetreFaite, selon : « {o} » n'est pas un objet du contrat" for o in A["selon"]
              if self.f_contrat and str(o).removesuffix("?") not in self.contrat["objets"]]
        return l

    def fautes_a_part(self):
        if not isinstance(self.a_part, dict) or not all(isinstance(x, dict) and isinstance(x.get("entree"), str) for x in self.a_part.values()):
            return ["fiche, aPart : {lieu: {entree: page, objet, fermer, depuis, taille, tailleMin, feux}}"]
        l = []
        for lieu, x in self.a_part.items():
            ou = f"fiche, aPart, {lieu} : "
            if not os.path.isfile(os.path.join(self.interface, x["entree"].split("?")[0])):
                l.append(ou + f"{x['entree'].split('?')[0]} manque dans l'interface")
            if inconnus := set(x) - {"entree", "objet", "fermer", "depuis", "taille", "tailleMin", "feux"}:
                l.append(ou + f"« {', '.join(sorted(inconnus))} » n'est pas connu")
            if "$" in x["entree"] + json.dumps(x.get("fermer", {})) and not x.get("objet"):
                l.append(ou + "« $ » prend un champ de la fenêtre dans une liste du contrat, que objet doit nommer")
            if self.f_contrat:
                if x.get("objet") and not self.contrat["objets"].get(str(x["objet"]).rpartition("/")[2], {}).get("liste"):
                    l.append(ou + f"objet, « {x['objet']} » n'est pas une liste du contrat")
                if x.get("fermer") and x["fermer"].get("action") not in self.contrat["actions"]:
                    l.append(ou + f"fermer, « {x['fermer'].get('action')} » n'est pas au contrat")
            if self.f_essais and not x.get("depuis") and lieu not in self.essais["lieux"]:
                l.append(ou + "ce lieu n'existe pas dans les essais")
        return l

    def fautes_principale(self):
        P, forme = self.principale, "fiche, principale : {} (la page d'entrée, où qu'elle soit), {ouvrir: {action, args}}, ou false"
        if P is None or P is False:
            return []
        if not isinstance(P, dict) or set(P) - {"ouvrir"}:
            return [forme]
        o = P.get("ouvrir")
        if o is None:
            return []
        if not isinstance(o, dict) or not isinstance(o.get("action"), str) or not isinstance(o.get("args", {}), dict):
            return [forme]
        if self.f_contrat and o["action"] not in self.contrat["actions"]:
            return [f"fiche, principale, ouvrir : « {o['action']} » n'est pas au contrat"]
        return []

    def page_principale(self):
        """La page de l'interface principale, sans ce qui suit « ? » ; None : la première fenêtre ouverte, quelle qu'elle soit."""
        return None if self.principale is None or self.principale is False else self.entree.split("?")[0]

    def fenetre_de(self, lieu):
        """La fenêtre que montre un lieu : {feux, tailleMin}, et {taille} pour une fenêtre à part, telle qu'elle s'ouvre."""
        r = self.releve_lu()
        x = self.a_part.get(lieu)
        if not x:
            return r["fenetre"]
        f = {**r["fenetre"], **r.get("aPart", {}).get(lieu, {}), **{k: x[k] for k in ("taille", "tailleMin", "feux") if k in x}}
        if "taille" not in f:
            sys.exit(f"✗ « {lieu} » s'ouvre dans sa propre fenêtre, et ni le relevé ni la fiche n'en disent la taille : cote_mac.py --relever, ou taille et tailleMin dans aPart")
        return f

    def canaux(self):
        """{canal: {"objet": nom} ou {"action": nom}} : ce qu'une page d'Electron demande, dans les mots du contrat."""
        C, p = self.contrat, lambda n: {"args": self.positions(n)} if self.positions(n) is not None else {}
        return {**{self.commande(a): {"action": a, **p(a)} for a in C["actions"]}, **{self.commande(o): {"objet": o, **p(o)} for o in C["objets"]}}

    def positions(self, nom):
        """Les noms des arguments d'un canal d'Electron qui les prend un par un, dans leur ordre ; None s'il les prend en un objet."""
        x = (self.electron or {}).get(nom)
        return x.get("args") if isinstance(x, dict) else None

    def en_positions(self, nom, args):
        """Les arguments du contrat, tels que le canal les prend : un objet, ou une liste dans l'ordre de la fiche."""
        p = self.positions(nom)
        return args if p is None else [(args or {}).get(k) for k in p]

    def du_canal(self, nom, args):
        """Ce qu'une page a passé au canal, rendu aux noms du contrat : l'inverse de `en_positions`. Un seul argument se note seul."""
        p = self.positions(nom)
        if p is None:
            return args or {}
        l = args if len(p) > 1 and isinstance(args, list) else [args]
        return {k: v for k, v in zip(p, l) if v is not None}

    def commande(self, nom):
        """La commande Tauri d'un objet ou d'une action : « tache.ouvrirAPart » est tache_ouvrir_a_part. Pour Electron, le canal
        garde le nom du contrat."""
        if self.electron is not None:
            x = self.electron.get(nom)
            return (x.get("canal") or nom) if isinstance(x, dict) else (x or nom)
        return self.tauri.get(nom) or re.sub("[A-Z]", lambda c: "_" + c[0].lower(), nom.replace(".", "_"))

    def page_de(self, lieu, monde=None):
        """La page que montre un lieu : celle d'entrée, ou celle de sa fenêtre à part, avec ce qui dit son sujet.
        `monde` : les objets de l'app dans ce lieu ; sans lui, ceux du relevé."""
        x = self.a_part.get(lieu)
        if not x:
            return ""
        page, _, q = x["entree"].partition("?")
        if x.get("objet") and not (ouvertes := dans(monde or self.releve_lu()["lieux"][lieu], x["objet"])):
            sys.exit(f"✗ « {lieu} » : {x['objet']} n'y nomme aucune fenêtre ouverte")
        l = [c.partition("=") for c in q.split("&") if c]
        return page + "".join("&?"[i == 0] + f"{k}={quote(str(valeurs(v, ouvertes[0]) if v.startswith('$') else v), safe='%')}" for i, (k, _, v) in enumerate(l))

    def fautes_places(self, r):
        """Le relevé dit-il la place des pages d'une fenêtre assemblée ? Une page qu'il place et que la fiche ne nomme pas, ou une
        forme de la fiche qu'il n'a jamais relevée, est une faute : on essaierait une autre fenêtre que la vraie."""
        if not self.assemblee:
            return []
        P = r.get("places")
        if not isinstance(P, list) or not P:
            return ["le relevé ne dit pas la place des pages de la fenêtre : lancer cote_mac.py avec --relever, sur un Mac"]
        l = sorted({f"relevé, places : la page « {p.get('page')} » n'est pas dans fenetreFaite" for x in P for p in x.get("pages", [])
                    if p.get("page") not in self.assemblee["pages"]})
        l += sorted({f"relevé, places : le lieu « {x.get('lieu')} » n'est pas au relevé" for x in P if x.get("lieu") not in r["lieux"]})
        for nom, forme in self.formes.items():
            t, plein = r["fenetre"]["tailleMin"] if forme["taille"] == "min" else forme["taille"], bool(forme.get("pleinEcran"))
            if not any(list(x.get("taille", [])) == list(t) and bool(x.get("pleinEcran")) == plein for x in P):
                l.append(f"relevé, places : la forme « {nom} » ({t[0]}×{t[1]}{', plein écran' if plein else ''}) n'a pas été relevée")
        return l

    def au_dehors(self, coeur=False):
        """Les actions qui agissent au-dehors, {action: ce qu'elle fait pour de vrai} : `mac` au contrat, ou `auDehors` sans lui.
        `coeur` : seulement celles que la vraie app connaît, sans celles qui n'existent que simulées."""
        C = self.contrat_du_coeur if coeur else self.contrat
        return {**{a: c["mac"] for a, c in C["actions"].items() if c.get("mac")}, **self.f_au_dehors}

    def relier(self):
        """Devant la vraie application : une action qui agit au-dehors ne le fait que si on le choisit."""
        self.relie = True
        for a, mac in self.au_dehors(coeur=True).items():
            s = self.simulations["actions"].setdefault(a, {"imite": f"« {a} »", "issues": {"sans effet": "Rien ne se passe."}})
            s["issues"][POUR_DE_VRAI] = f"La vraie app le fait : {mac}."

    def sans_garde(self):
        """Reliée sans contrat, sans `bac` et sans `auDehors`, rien ne retient une action qui agit au-dehors : à dire, sans bloquer."""
        if not (self.f_contrat or self.bac or self.f_au_dehors):
            return ("sans contrat, ni bac, ni auDehors dans la fiche : rien ne dit quelles actions agissent au-dehors, toutes partent"
                    " à la vraie app (un courriel part, le micro s'ouvre)")

    def script(self, moyens):
        return os.path.normpath(os.path.join(self.dossier, moyens["script"]))

    def depart(self):
        """Les paramètres déclarés, chacun à sa première valeur : ce que voient tous les essais."""
        return {p: next(iter(vs)) for p, vs in self.declares.items() if vs}

    def textes(self):
        """Les fichiers de l'interface où un réglage du navigateur se lit."""
        for d, _, l in os.walk(self.interface):
            for x in (x for x in l if x.endswith((".css", ".js", ".mjs", ".html", ".htm"))):
                with open(os.path.join(d, x), encoding="utf-8", errors="replace") as f:
                    yield f.read()

    def parametres(self):
        """Tous les paramètres : ceux que l'app déclare, et les connus dont son interface tient compte."""
        t = "\n".join(self.textes())
        r = {p: vs for p, vs in self.declares.items() if vs}
        return {**r, **{p: vs for p, (mot, vs) in CONNUS.items() if p not in self.declares and re.search(mot, t)}}

    def moyens(self, reglage):
        """Tout ce qu'il faut poser pour ce réglage, {paramètre: valeur}, réuni par moyen."""
        r = {"adresse": {}, "stockage": {}, "poser": {}, "scripts": []}
        for p, v in reglage.items():
            for m, x in (self.declares.get(p) or CONNUS[p][1])[v].items():
                if m == "script":
                    r["scripts"].append(self.script({"script": x}))
                elif isinstance(x, dict):
                    r[m].update(x)
                else:
                    r[m] = x
        return r

    def regles_lues(self):
        """Les règles du faux Mac, celles des simulations à la suite, et leur déclaration."""
        l = [b"window.SIMULATIONS = " + json.dumps(self.simulations, ensure_ascii=False).encode() + b";"]
        for f in (self.regles, self.regles_simulees):
            if f:
                with open(f, "rb") as d:
                    l.append(d.read())
        return b"\n".join(l)

    def fichiers_simules(self):
        return [f for f in (self.f_simulations, self.regles_simulees) if f]

    def releve_lu(self):
        if not os.path.exists(self.releve):
            sys.exit("✗ pas encore de relevé : lancer cote_mac.py avec --relever, sur un Mac")
        r = lu(self.releve)
        r.setdefault("depart", next(iter(r["lieux"])))
        for lieu, x in self.a_part.items():
            if (d := x.get("depuis")) and d not in r["lieux"]:
                sys.exit(f"✗ fiche, aPart, {lieu} : depuis, « {d} » n'est pas au relevé")
            if d:
                r["lieux"][lieu] = r["lieux"][d]
                if d in r.get("chemins", {}):
                    r["chemins"][lieu] = r["chemins"][d]
        # La fiche passe avant le relevé, mesure par mesure : un relevé pris hors d'un Mac n'a ni feux ni plus petite taille.
        if self.fenetre:
            r["fenetre"] = {**r.get("fenetre", {}), **self.fenetre}
        if "fenetre" not in r:
            sys.exit("✗ ni le relevé ni la fiche ne disent la fenêtre : fenetre, avec feux et tailleMin")
        if x := [k for k in ("feux", "tailleMin") if r["fenetre"].get(k) is None]:
            sys.exit(f"✗ le relevé ne dit pas {' ni '.join(x)} : pris hors d'un Mac, il ne les mesure pas ; cote_mac.py --relever sur un Mac, ou fenetre dans la fiche")
        if x := self.fautes_places(r):
            sys.exit("\n".join("✗ " + t for t in x))
        return r

    def contrat_exige(self, quoi):
        """Pour un outil qui juge le contrat : une app au faux Mac à elle le juge par ses propres essais."""
        if not (self.f_contrat and self.f_essais and self.regles and self.lancer):
            sys.exit(f"✗ {quoi} : cette app a son propre faux Mac et ses propres essais, sa fiche ne donne pas lancer, contrat, essais et regles")


def du_type(t, v):
    """La valeur est-elle de ce type ? Plusieurs types se séparent par « | » (« texte|nombre|oui-non ») : un réglage, par exemple,
    n'en a pas qu'un. Un oui-non n'est jamais un nombre."""
    return any(isinstance(v, TYPES[x]) and not (isinstance(v, bool) and x != "oui-non") for x in t.rstrip("?").split("|"))


def faute_de_type(t):
    """Ce qu'un type écrit au contrat a de faux, ou None."""
    x = [n for n in t.rstrip("?").split("|") if n not in TYPES] if isinstance(t, str) else [t]
    return f"« {t} » n'est pas un type ({', '.join(TYPES)}, séparés par | s'il y en a plusieurs, ? à la fin s'il peut manquer)" if x else None


def ecarts_de_type(champs, valeur, ou):
    """Les écarts entre un objet JSON et les champs déclarés. « ? » à la fin d'un type : la valeur peut manquer ou être nulle."""
    if not isinstance(valeur, dict):
        return [f"{ou} : un objet était attendu"]
    l = [f"{ou}.{k} : hors du contrat" for k in valeur if k not in champs]
    for k, t in champs.items():
        v = valeur.get(k)
        if v is None:
            if not t.endswith("?"):
                l.append(f"{ou}.{k} : manque")
        elif not du_type(t, v):
            l.append(f"{ou}.{k} : « {t} » attendu, reçu {json.dumps(v, ensure_ascii=False)[:40]}")
    return l


def ecarts_de_valeur(t, v, ou):
    """Un objet qui n'est qu'une valeur (un texte, un nombre, un oui-non) : `valeur` au contrat, à la place de `champs`."""
    return [] if du_type(t, v) else [f"{ou} : « {t} » attendu, reçu {json.dumps(v, ensure_ascii=False)[:40]}"]


def ecarts_objet(contrat, nom, valeur):
    c = contrat["objets"].get(nom)
    if c is None:
        return [f"« {nom} » n'est pas un objet du contrat"]
    if valeur is None:
        return [] if c.get("vide") or c.get("valeur", "").endswith("?") else [f"{nom} : vide, alors que le contrat ne le permet pas"]
    juge = (lambda v: ecarts_de_valeur(c["valeur"], v, nom)) if "valeur" in c else (lambda v: ecarts_de_type(c["champs"], v, nom))
    if c.get("liste"):
        if not isinstance(valeur, list):
            return [f"{nom} : une liste était attendue"]
        return sorted({x for v in valeur for x in juge(v)})
    return juge(valeur)


def ecarts_message(contrat, m):
    """Ce qu'un message de l'interface a de contraire au contrat."""
    if not isinstance(m, dict):
        return [f"message inconnu : {json.dumps(m, ensure_ascii=False)[:80]}"]
    if m.get("geste") == "oublier":
        return []
    if not contrat["objets"] and not contrat["actions"]:
        return []  # Une app au faux Mac à elle, dont le contrat a une autre forme : rien à quoi comparer, et l'essai le dit.
    if m.get("geste") == "faire":
        nom, genre, donnes, cle = m.get("action"), "actions", m.get("args") or {}, "args"
    elif m.get("geste") in ("lire", "suivre"):
        nom, genre, donnes, cle = m.get("objet"), "objets", m.get("params") or {}, "params"
    else:
        return [f"message inconnu : {json.dumps(m, ensure_ascii=False)[:80]}"]
    c = contrat[genre].get(nom)
    if c is None:
        return [f"« {nom} » n'est pas au contrat"]
    return ecarts_de_type(c.get(cle, {}), donnes, nom)


def dans(monde, objet):
    """La valeur d'un objet dans un monde. « page/objet » : un objet rangé sous une page ; il se cherche sous ce nom entier, puis
    par ce chemin, puis par son dernier morceau, si le monde est à plat (celui que cote_mac.py lit, aux noms du contrat)."""
    if objet in monde:
        return monde[objet]
    v = monde
    for c in objet.split("/"):
        v = v.get(c) if isinstance(v, dict) else None
    return v if v is not None or "/" not in objet else monde.get(objet.rpartition("/")[2])


def valeurs(v, monde):
    """« $taches.0.id » : une valeur prise dans ce que l'app vient de répondre, jamais recopiée à la main dans un essai."""
    if isinstance(v, dict):
        return {k: valeurs(x, monde) for k, x in v.items()}
    if isinstance(v, list):
        return [valeurs(x, monde) for x in v]
    if not (isinstance(v, str) and v.startswith("$")):
        return v
    for c in v[1:].split("."):
        if not isinstance(monde, (list, dict)):
            raise KeyError(v)
        monde = monde[int(c)] if isinstance(monde, list) else monde[c]
    return monde


def depliees(params, monde):
    """« $taches.*.liste » dans une lecture : une lecture par élément de la liste."""
    for k, v in params.items():
        if isinstance(v, str) and (m := re.match(r"^\$(.+?)\.\*(.*)$", v)):
            n = len(valeurs("$" + m[1], monde))
            return [x for i in range(n) for x in depliees({**params, k: f"${m[1]}.{i}{m[2]}"}, monde)]
    return [valeurs(params, monde)]


def options(aide):
    """La fiche, les mots donnés et les options ; l'aide si la fiche manque."""
    mots = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not mots or "--help" in sys.argv:
        sys.exit(aide)
    return Fiche(mots[0]), mots[1:], {a for a in sys.argv[1:] if a.startswith("--")}
