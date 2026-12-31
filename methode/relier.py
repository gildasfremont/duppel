"""Relier la page d'essai à la vraie application : c'est elle qui répond, cachée, sur ses données fictives.

Rien à ajouter à l'application : elle se lance et s'interroge comme pour cote_mac.py (`lancer` dans la fiche ; `neuf`, et `message`
avec lire et faire). Une page web ne peut pas parler à un programme ; ce serveur, sur le même poste, passe les messages.

La liaison ne bloque jamais. Un objet ou une action que le cœur ne connaît pas se simule ; une application absente, ou qui
s'arrête, laisse la page continuer devant le faux Mac, et c'est dit.

La poignée de main : à chaque départ, on lit tous les objets du contrat. Ceux que l'app donne sont pris tels quels, même s'ils
s'écartent du contrat (le juger est l'affaire de cote_mac.py) ; les autres (`absents`) sont simulés."""
import json, sys, threading

import lien


class Liaison:
    def __init__(self, fiche):
        # Sans contrat, une app au faux Mac à elle dit par son raccord quels objets lire (`objets`).
        if x := [k for k, v in (("lancer", fiche.lancer), ("contrat", fiche.f_contrat or fiche.faux_mac)) if not v]:
            sys.exit(f"✗ relier la vraie app demande {' et '.join(x)} dans la fiche")
        self.fiche, self.verrou, self.mac, self.raison = fiche, threading.Lock(), None, None
        if x := fiche.sans_garde():
            print("⚠ " + x, file=sys.stderr, flush=True)
        self.ouvrir()

    def ouvrir(self):
        try:
            self.mac, self.raison = lien.Mac(self.fiche), None
        except (SystemExit, OSError) as x:
            self.couper(x)

    def couper(self, x):
        x = "elle s'est arrêtée" if isinstance(x, OSError) and self.mac else x
        self.raison = " ".join(str(x).removeprefix("✗ ").split())[:300] or "elle s'est arrêtée"
        if self.mac:
            self.mac.fermer()
        self.mac = None

    def monde(self, objets=None):
        """Tous les objets qui se lisent sans clé, et ceux que l'app ne connaît pas : la page garde les siens. Un objet qu'elle
        connaît sans le servir en ce moment (refus « ailleurs ») n'est ni dans l'un ni dans l'autre."""
        m, absents = {}, []
        for o in objets or [o for o, c in self.fiche.contrat["objets"].items() if not c.get("params")]:
            try:
                if self.fiche.f_contrat and o not in self.fiche.contrat_du_coeur["objets"]:
                    raise lien.Refus("inconnu")
                # Toujours dans le même ordre : une app peut changer celui des champs, et la page se redessinerait pour rien.
                m[o] = json.loads(json.dumps(self.mac.lire(o), sort_keys=True))
            except lien.Refus as x:
                if str(x) != "ailleurs":
                    absents.append(o)
        return m, absents

    def agir(self, action, args):
        """Une app qui répondra plus tard, ou jamais, a quand même reçu la demande : son effet se verra dans ses objets."""
        try:
            self.mac.faire(action, args)
        except lien.SansReponse:
            pass

    def repondre(self, m):
        """{valeur} ou {erreur: {code}}, avec le monde quand il a pu changer ; {coupe: raison} si l'app n'est plus là."""
        with self.verrou:
            # Repartir à neuf rouvre une app qui s'était arrêtée, ou qu'on vient de compiler.
            if not self.mac and m.get("geste") == "neuf":
                self.ouvrir()
            if not self.mac:
                return {"coupe": self.raison}
            try:
                r, geste = {"valeur": None}, m.get("geste")
                if geste == "neuf":
                    self.mac.neuf()
                    releve = self.fiche.releve_lu()
                    chemin = releve.get("chemins", {}).get(m.get("lieu"))
                    if chemin is None:
                        chemin = self.fiche.chemins.get(m.get("lieu"))
                    if chemin is None and m.get("lieu") not in (None, releve["depart"]):
                        r["sansChemin"] = True
                    for a in chemin or []:
                        self.agir(a["action"], a.get("args", {}))
                elif geste == "faire":
                    # Hors du contrat du cœur, on le sait sans demander : chaque app a son mot pour dire « inconnu ».
                    if self.fiche.f_contrat and m.get("action") not in self.fiche.contrat_du_coeur["actions"]:
                        raise lien.Refus("inconnu")
                    self.agir(m.get("action"), m.get("args"))
                elif geste == "lire":
                    return {"valeur": self.mac.lire(m.get("objet"), m.get("params"))}
                elif geste != "monde":
                    return {"erreur": {"code": "inconnu"}}
            except lien.Refus as x:
                r = {"erreur": {"code": str(x)}}
            except (SystemExit, OSError, ValueError) as x:
                self.couper(x)
                return {"coupe": self.raison}
            try:
                monde, absents = self.monde(m.get("objets"))
                if geste == "neuf":
                    r["absents"] = absents
                return {**r, "monde": monde}
            except (SystemExit, OSError, ValueError) as x:
                self.couper(x)
                return {"coupe": self.raison}

    def fermer(self):
        with self.verrou:
            if self.mac:
                self.mac.fermer()
            self.mac = None
