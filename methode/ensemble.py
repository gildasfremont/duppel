#!/usr/bin/env python3
"""Plusieurs agents sur la même application, dans le cloud ou sur un poste : chacun sait qui fait quoi, prend le travail des autres au
fur et à mesure et donne le sien. Tout passe par les branches de git ; aucun autre système. Ensemble par défaut ; à part sur demande.

    python3 methode/ensemble.py <app.json>                       qui travaille, sur quoi, ce qu'il reste à prendre, ce qui se croise
    … --annoncer "<le travail, en une phrase>"                   en arrivant : l'écrire, le commiter et l'envoyer
    … --annoncer "<le travail>" --a-part="<raison>"              seulement si on l'a demandé : personne ne le prend, il ne prend que la branche principale
    … --prendre                                                  avant chaque petit pas, puis avant d'envoyer : fusionne ici le travail des autres
    … --envoyer                                                  après chaque pas commité et vérifié : les autres peuvent le prendre
    … --rejoindre <repère>                                       un travail à part revient avec les autres
    … --fini <repère>                                            terminé : il reste à prendre jusqu'à ce que la branche principale l'ait
    … --retirer <repère>                                         abandonné : personne ne le prendra plus
    … --principale                                               avec un geste, seulement si la personne l'a demandé : sur la branche principale
    … --nouvelles                                                ce qui accompagne les autres outils : rien ne se reçoit, rien ne s'écrit

Les gestes écrivent : ils commitent dans la branche courante et l'envoient au dépôt distant, ou y fusionnent le travail des
autres ; l'annonce est un fichier de travaux/ et un message de commit, publics si le dépôt l'est. Sur la branche principale,
ils refusent sans --principale. Sans geste, rien ne s'écrit dans la branche : on reçoit seulement les branches du dépôt distant,
à part (refs/duppel/*). --nouvelles ne joint pas le réseau : il relit ce que le dernier appel a reçu.

Chaque agent garde sa branche : une session du cloud n'a souvent le droit d'envoyer que la sienne. Une annonce est un fichier du
dossier travaux/, à côté de la fiche : une par travail, donc jamais deux agents sur le même. Seules les branches annoncées se prennent.
Un conflit laisse la fusion ouverte, avec ce que chacun voulait faire : le régler, `git add`, `git commit`, puis relancer --prendre.
Code de retour : 1 si un conflit attend, ou si rien n'a pu se faire."""
import fcntl, getpass, hashlib, json, os, secrets, subprocess, sys, tempfile, time

import attente

# Le plus long qu'on attend le dépôt distant, en secondes ; au-delà, on répond avec ce qu'on savait, et on le dit.
RESEAU = 20
# Combien de fichiers une ligne nomme.
NOMMES = 4
# Les branches du dépôt distant se lisent ici, à part : les références de la personne ne bougent pas.
REFS = "refs/duppel/"
GESTES = ("annoncer", "prendre", "envoyer", "rejoindre", "fini", "retirer", "nouvelles")
# Ceux qui commitent, fusionnent ou envoient.
ECRIVENT = ("annoncer", "prendre", "envoyer", "rejoindre", "fini", "retirer")


class Rate(Exception):
    pass


def age(t):
    m = max(0, int(time.time() - t)) // 60
    return "à l'instant" if m < 1 else f"il y a {m} min" if m < 60 else f"il y a {m // 60} h" if m < 2880 else f"il y a {m // 1440} jours"


def nommes(l):
    l = sorted(l)
    return ", ".join(l[:NOMMES]) + (f" et {len(l) - NOMMES} autres" if len(l) > NOMMES else "")


class Depot:
    def __init__(self, fiche, reseau=True, complet=False):
        """`reseau` : recevoir les branches du dépôt distant ; sinon, relire celles du dernier appel. `complet` : compléter une
        copie écourtée, ce dont une fusion a besoin."""
        self.dossier = os.path.dirname(os.path.realpath(fiche))
        self.racine = self.dossier
        r = self.git("rev-parse", "--show-toplevel", mou=True)
        if r is None:
            raise Rate("l'application n'est pas dans un dépôt git : rien à partager")
        self.racine = os.path.realpath(r)
        self.travaux = os.path.normpath(os.path.join(os.path.relpath(self.dossier, self.racine), "travaux"))
        self.f_attente = os.path.normpath(os.path.join(os.path.relpath(self.dossier, self.racine), "attente.json"))
        self.branche = self.git("symbolic-ref", "--short", "-q", "HEAD", mou=True)
        if not self.branche:
            raise Rate("aucune branche ici (HEAD détaché) : en prendre une d'abord")
        distants = (self.git("remote") or "").split()
        if not distants:
            raise Rate("ce dépôt n'a pas de dépôt distant : les autres ne verraient rien")
        self.distant = self.git("config", f"branch.{self.branche}.remote", mou=True)
        self.distant = self.distant if self.distant in distants else "origin" if "origin" in distants else distants[0]
        self.retard = self.recevoir(complet) if reseau else None
        tete = self.git("symbolic-ref", "--short", "-q", f"refs/remotes/{self.distant}/HEAD", mou=True)
        noms = [*([tete.split("/", 1)[1]] if tete else []), "main", "master"]
        self.principale = next((n for n in noms if self.existe(REFS + n)), None)
        # Sans nouvelles du dépôt distant, main et master le sont par leur nom.
        self.sur_principale = self.branche == self.principale or (self.principale is None and self.branche in ("main", "master"))
        self.lire()

    def git(self, *a, mou=False, delai=None):
        """La sortie, ou None en `mou` si git refuse."""
        try:
            r = subprocess.run(["git", "-c", "core.quotepath=off", "-C", self.racine, *a], capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                               timeout=delai, env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"})
        except subprocess.TimeoutExpired:
            raise Rate(f"le dépôt distant n'a pas répondu en {delai} s (RESEAU, ensemble.py)")
        if r.returncode and not mou:
            raise Rate(f"git {a[0]} : " + " ".join((r.stderr.strip() or r.stdout.strip() or f"code {r.returncode}").split())[:400])
        return None if r.returncode else r.stdout.strip()

    def existe(self, ref):
        return self.git("rev-parse", "-q", "--verify", ref + "^{commit}", mou=True) is not None

    def contient(self, a, b):
        """`a` a déjà tout le travail de `b`."""
        return self.git("merge-base", "--is-ancestor", b, a, mou=True) is not None

    def recevoir(self, complet):
        """Les branches du dépôt distant. Une copie écourtée (le cloud en fait) se complète pour une fusion : sans ancêtre commun,
        rien ne se fusionne."""
        commun = os.path.realpath(os.path.join(self.racine, self.git("rev-parse", "--git-common-dir")))
        # Deux agents sur la même copie : chacun son tour, sinon git refuse le second.
        with open(os.path.join(tempfile.gettempdir(), f"duppel-ensemble-{getpass.getuser()}-{hashlib.sha256(commun.encode()).hexdigest()[:12]}"), "w") as verrou:
            fcntl.flock(verrou, fcntl.LOCK_EX)
            court = ["--unshallow"] if complet and self.git("rev-parse", "--is-shallow-repository") == "true" else []
            try:
                self.git("fetch", "-q", "--no-tags", "--prune", *court, "--no-write-fetch-head", self.distant, f"+refs/heads/*:{REFS}*", delai=RESEAU)
            except Rate as x:
                return str(x)

    def annonces(self, ou):
        """{repère: annonce} telles qu'elles sont dans cette branche ; sans branche, dans le dossier."""
        l = {}
        if ou is None:
            d = os.path.join(self.racine, self.travaux)
            textes = [(x, open(os.path.join(d, x), encoding="utf-8").read()) for x in (os.listdir(d) if os.path.isdir(d) else []) if x.endswith(".json")]
        else:
            noms = (self.git("ls-tree", "--name-only", ou, self.travaux + "/", mou=True) or "").splitlines()
            textes = [(os.path.basename(n), self.git("show", f"{ou}:{n}", mou=True) or "") for n in noms if n.endswith(".json")]
        for n, t in textes:
            try:
                a = json.loads(t)
                l[n[:-5]] = {"dit": str(a["dit"]), "branche": str(a["branche"]), **{k: a[k] for k in ("aPart", "fini") if a.get(k)}}
            except (ValueError, KeyError, TypeError):
                continue
        return l

    def livre(self, repere):
        """La branche principale l'a reçu fini, même si elle l'a rangé depuis, et même par une fusion qui écrase les commits."""
        if repere in self.chez_principale:
            return bool(self.chez_principale[repere].get("fini"))
        return bool(self.principale and self.git("log", "-1", "--format=%H", REFS + self.principale, "--", f"{self.travaux}/{repere}.json"))

    def lire(self):
        self.chez_principale = self.annonces(REFS + self.principale) if self.principale else {}
        self.miennes = {r: a for r, a in self.annonces(None).items() if a["branche"] == self.branche and not self.livre(r)}
        self.tous = []
        branches = [l.split(" ", 1) for l in (self.git("for-each-ref", "--sort=committerdate", "--format=%(committerdate:unix) %(refname)", REFS) or "").splitlines()]
        for t, ref in branches:
            nom = ref[len(REFS):]
            l = {r: a for r, a in self.annonces(ref).items() if a["branche"] == nom and not self.livre(r)}
            if l:
                self.tous.append({"branche": nom, "ref": ref, "quand": int(t), "travaux": l, "aPart": next((a["aPart"] for a in l.values() if a.get("aPart")), None),
                                    "pris": self.contient("HEAD", ref), "fichiers": self.touches(ref)})
        self.autres = [b for b in self.tous if b["branche"] != self.branche]
        self.a_part = next((a["aPart"] for a in self.miennes.values() if a.get("aPart")), None)

    def touches(self, ref, sans=None):
        """Les fichiers que cette branche a changés elle-même, sans ceux qu'elle a pris aux autres ; `sans` : ni ce qu'une autre a déjà."""
        depuis = ([f"^{REFS}{self.principale}"] if self.principale else []) + ([f"^{sans}"] if sans else [])
        l = self.git("log", "--first-parent", "--no-merges", "--format=", "--name-only", ref, *depuis, mou=True) or ""
        # Les annonces ne se croisent jamais, et la liste d'attente se réunit seule.
        return {x for x in l.splitlines() if x and not x.startswith(self.travaux + "/") and x != self.f_attente}

    def ici(self):
        """Les fichiers changés ici : commités sur cette branche, ou pas encore."""
        return self.touches("HEAD") | set(self.en_cours()) - {self.f_attente}

    def croises(self, b):
        """Les fichiers changés ici et là-bas, que ni l'un ni l'autre n'a encore pris."""
        return (self.touches("HEAD", b["ref"]) | set(self.en_cours()) - {self.f_attente}) & self.touches(b["ref"], "HEAD")

    def en_cours(self):
        l = (self.git("status", "--porcelain", "-z", "--no-renames") or "").split("\0")
        # git() retire l'espace de tête de la première ligne : le nom commence après le premier blanc.
        return [x.strip().split(" ", 1)[1].strip() for x in l if x.strip() and f"{self.travaux}/" not in x]

    def a_prendre(self):
        """[(ref, phrase)] : la même branche ailleurs, la principale, puis les autres travaux, du plus ancien au plus récent."""
        l = [(REFS + self.branche, f"cette même branche, envoyée d'ailleurs ({self.branche})")] if self.existe(REFS + self.branche) else []
        l += [(REFS + self.principale, self.principale)] if self.principale and self.principale != self.branche else []
        if not self.a_part:
            l += [(b["ref"], f"{phrases(b)} ({b['branche']})") for b in self.autres if not b["aPart"]]
        return [(r, d) for r, d in l if not self.contient("HEAD", r)]


def phrases(b):
    return " ; ".join(f"« {a['dit']} »" for a in b["travaux"].values())


def etat(d):
    l = [f"⚠ {d.retard} : ce qui suit date de la dernière fois"] if d.retard else []
    l += [f"Ici, branche {d.branche} : " + ("branche principale : les gestes n'y écrivent pas sans --principale. Prendre une branche à soi, puis --annoncer" if d.sur_principale else "aucun travail annoncé. --annoncer, pour que les autres le sachent")] if not d.miennes else [f"Ici, branche {d.branche} :"]
    l += [f"  {r}  « {a['dit']} »" + (", fini" if a.get("fini") else "") + (f", À PART : {a['aPart']}" if a.get("aPart") else "") for r, a in d.miennes.items()]
    if x := d.en_cours():
        l.append(f"  pas encore commité : {nommes(x)}")
    if d.principale and not d.contient("HEAD", REFS + d.principale):
        l.append(f"  {d.principale} a avancé : --prendre l'apporte aussi")
    if not d.autres:
        return [*l, "Aucun autre travail annoncé."]
    l.append("Les autres :")
    for b in d.autres:
        for r, a in b["travaux"].items():
            l.append(f"  {r}  « {a['dit']} »" + (", fini, pas encore livré" if a.get("fini") else "") + f" · {b['branche']}, {age(b['quand'])}")
        l.append("      " + (f"À PART : {b['aPart']}" if b["aPart"] else "déjà pris ici" if b["pris"] else "pas pris : ici tu es à part" if d.a_part else "À PRENDRE") + (f" ; touche {nommes(x)}" if (x := d.touches(b["ref"], "HEAD")) else ""))
        if x := d.croises(b):
            l.append(f"      ⚠ se croise avec ici : {nommes(x)}")
    return l


def nouvelles(d):
    """En peu de mots, ce qui accompagne la réponse de chaque outil. Rien à dire : rien."""
    miens, l = d.ici(), []
    neufs = [b for b in d.autres if not b["aPart"] and not b["pris"]] if not d.a_part else []
    l += [f"- À prendre : {phrases(b)} ({b['branche']}, {age(b['quand'])})" + (f", touche {nommes(x)}" if (x := d.touches(b["ref"], "HEAD")) else "") for b in neufs]
    for b in d.autres:
        if x := d.croises(b):
            l.append(f"- Se croise avec {phrases(b)}{', à part' if b['aPart'] else ''} : {nommes(x)}")
    if d.sur_principale and (d.autres or miens):
        l.append(f"- Ici, branche principale ({d.branche}) : ensemble n'y écrit pas sans demande. Pour travailler avec les autres, prendre une branche à soi, puis annoncer")
    elif not d.miennes and (d.autres or miens):
        l.append("- Ton travail n'est pas annoncé : les autres agents ne le voient pas (annoncer)")
    if not l:
        return []
    return ["Travail à plusieurs, sur cette application (outil ensemble) :", *l] + (["Commiter le pas en cours, puis prendre, avant de continuer."] if neufs else []) + ([f"(pas rafraîchi : {d.retard})"] if d.retard else [])


def ecrire(d, repere, a):
    f = f"{d.travaux}/{repere}.json"
    os.makedirs(os.path.join(d.racine, d.travaux), exist_ok=True)
    with open(os.path.join(d.racine, f), "w", encoding="utf-8") as s:
        json.dump(a, s, ensure_ascii=False, indent=1)
        s.write("\n")
    return f


def garder(d, fichiers, dit):
    """Ces fichiers-là, et eux seuls : le reste du dossier est peut-être à quelqu'un d'autre."""
    d.git("add", "-A", "--", *fichiers)
    d.git("commit", "-q", "-m", dit, "--", *fichiers)


def envoyer(d):
    d.git("push", "-q", d.distant, f"HEAD:refs/heads/{d.branche}", delai=RESEAU)


def annoncer(d, dit, a_part):
    if a_part is None and d.a_part:
        raise Rate(f"cette branche est à part ({d.a_part}) : --rejoindre d'abord, ou annoncer aussi celui-ci à part")
    if a_part is not None and [r for r, a in d.miennes.items() if not a.get("aPart")]:
        raise Rate("un travail avec les autres est déjà annoncé sur cette branche : pour travailler à part, prendre une branche à soi")
    # Un travail que la branche principale a reçu fini n'a plus d'annonce à garder.
    vieux = [f"{d.travaux}/{r}.json" for r, a in d.annonces(None).items() if d.chez_principale.get(r, {}).get("fini")]
    for f in vieux:
        os.remove(os.path.join(d.racine, f))
    r = "T" + secrets.token_hex(2)
    garder(d, [*vieux, ecrire(d, r, {"dit": dit, "branche": d.branche, **({"aPart": a_part} if a_part is not None else {}), "depuis": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})], f"Travail annoncé : {dit}")
    return r


def noter(d, repere, change):
    if repere not in d.miennes:
        raise Rate(f"{repere} n'est pas annoncé sur cette branche. Ici : {', '.join(d.miennes) or 'rien'}")
    with open(os.path.join(d.racine, d.travaux, repere + ".json"), encoding="utf-8") as s:
        a = json.load(s)
    change(a)
    garder(d, [ecrire(d, repere, a)], f"Travail {'fini' if a.get('fini') else 'avec les autres'} : {a['dit']}")


def retirer(d, repere):
    if repere not in d.miennes:
        raise Rate(f"{repere} n'est pas annoncé sur cette branche. Ici : {', '.join(d.miennes) or 'rien'}")
    f = f"{d.travaux}/{repere}.json"
    os.remove(os.path.join(d.racine, f))
    garder(d, [f], f"Travail abandonné : {d.miennes[repere]['dit']}")


def en_fusion(d):
    return d.git("rev-parse", "-q", "--verify", "MERGE_HEAD", mou=True) is not None


def reunir_annonces(d):
    """Une même annonce, changée des deux côtés : finie d'un côté, elle l'est ; rangée d'un côté, elle l'est."""
    for f in (d.git("diff", "--name-only", "--diff-filter=U") or "").splitlines():
        if f.startswith(d.travaux + "/"):
            nous, eux = (d.git("show", f":{k}:{f}", mou=True) for k in (2, 3))
            if nous and eux:
                d.git("checkout", "--ours" if '"fini"' in nous else "--theirs", "--", f)
                d.git("add", "--", f)
            else:
                d.git("rm", "-q", "-f", "--", f)


def reunir_attente(d):
    """La liste d'attente se réunit par ses modifications, pas par ses lignes : deux branches y numérotent chacune la leur."""
    f = d.f_attente
    if f not in (d.git("diff", "--name-only", "--diff-filter=U") or "").splitlines():
        return []
    try:
        base, nous, eux = (json.loads(d.git("show", f":{k}:{f}", mou=True) or '{"dernier": 0, "attente": []}') for k in (1, 2, 3))
        t, dits = attente.reunir(base, nous, eux)
    except (ValueError, KeyError, TypeError):
        return []
    with open(os.path.join(d.racine, f), "w", encoding="utf-8") as s:
        json.dump(t, s, ensure_ascii=False, indent=1)
        s.write("\n")
    d.git("add", "--", f)
    return ["  liste d'attente réunie" + (" ; " + ", ".join(dits) if dits else "")]


def prendre(d):
    if en_fusion(d):
        reste = (d.git("diff", "--name-only", "--diff-filter=U") or "").splitlines()
        raise Rate("une fusion est déjà ouverte ici" + (f", en conflit dans {nommes(reste)}" if reste else ", sans conflit restant") + " : la régler, git add, git commit, puis relancer")
    depart = d.git("rev-parse", "--short", "HEAD")
    l, tout = [f"⚠ {d.retard} : le dernier travail des autres n'est pas vu"] if d.retard else [], d.a_prendre()
    for ref, dit in tout:
        # Une fusion précédente a pu l'apporter.
        if d.contient("HEAD", ref):
            l.append(f"✓ {dit} : venu avec le précédent")
            continue
        avant = d.git("rev-parse", "HEAD")
        d.git("merge", "--no-ff", "--no-edit", "-m", f"Prendre {dit}", ref, mou=True)
        if en_fusion(d):
            reunir_annonces(d)
            l += reunir_attente(d)
            reste = (d.git("diff", "--name-only", "--diff-filter=U") or "").splitlines()
            if reste:
                b = next((b for b in d.autres if b["ref"] == ref), None)
                l += [f"✗ {dit} : conflit dans {nommes(reste)}. La fusion est ouverte",
                      "  ici : " + (" ; ".join(f"« {a['dit']} »" for a in d.miennes.values()) or "travail non annoncé")]
                for f in reste[:NOMMES]:
                    l.append(f"  {f}, chez l'autre : " + (d.git("log", "-3", "--no-merges", "--format=%h « %s »", ref, "--not", avant, "--", f, mou=True) or "?").replace("\n", " ; "))
                return [*l, "Garder les deux intentions" + (f" ; un doute se demande à l'agent de la branche {b['branche']}, encore au travail" if b and not all(a.get("fini") for a in b["travaux"].values()) else "") + ". Puis git add, git commit, et relancer --prendre."], 1
            d.git("commit", "-q", "--no-edit")
        elif not d.contient("HEAD", ref):
            raise Rate(" ".join([*l, f"{dit} ne se prend pas : git refuse la fusion, sans doute à cause de fichiers pas encore commités ({nommes(d.en_cours()) or 'aucun vu'}). Les commiter d'abord, avec leurs chemins"]))
        l.append(f"✓ {dit} : pris")
    if tout and not [x for x in (d.git("diff", "--name-only", depart, "HEAD") or "").splitlines() if not x.startswith(d.travaux + "/")]:
        return [*l, "Rien que des annonces : l'application n'a pas changé. --envoyer."], 0
    return [*l, f"Vérifier que l'application tient encore, puis --envoyer. L'effet de cette prise : comparer, avec --avant={depart}."] if tout else [*l, f"Rien à prendre : ici tu es à part, et {d.principale} n'a rien de neuf." if d.a_part else "Rien à prendre : tout le travail des autres est déjà ici."], 0


def main():
    mots = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = {a.split("=", 1)[0][2:]: a.split("=", 1)[1] if "=" in a else "" for a in sys.argv[1:] if a.startswith("--")}
    if not mots or "help" in opt:
        sys.exit(__doc__)
    gestes = [g for g in GESTES if g in opt]
    if len(gestes) > 1 or (x := set(opt) - set(GESTES) - {"a-part", "principale"}):
        sys.exit("✗ un seul geste à la fois" if len(gestes) > 1 else f"✗ option inconnue : {', '.join('--' + o for o in sorted(x))}")
    geste, reste = gestes[0] if gestes else None, mots[1:]
    if (geste in ("annoncer", "rejoindre", "fini", "retirer")) != (len(reste) == 1) or (reste and not reste[0].strip()):
        sys.exit(f"✗ --{geste} demande une phrase ou un repère, un seul" if geste in ("annoncer", "rejoindre", "fini", "retirer") else "✗ des mots sans geste : " + ", ".join(reste))
    if "a-part" in opt and (geste != "annoncer" or not opt["a-part"].strip()):
        sys.exit("✗ --a-part=\"<raison>\" va avec --annoncer, et dit la raison")
    if "principale" in opt and geste not in ECRIVENT:
        sys.exit("✗ --principale va avec un geste qui écrit : " + ", ".join("--" + g for g in ECRIVENT))
    try:
        d, code = Depot(mots[0], reseau=geste != "nouvelles", complet=geste == "prendre"), 0
        if geste in ECRIVENT and d.sur_principale and "principale" not in opt:
            raise Rate(f"ici, c'est la branche principale ({d.branche}) : rien n'a été commité ni envoyé. Prendre une branche à soi"
                       " (git switch -c <nom>), puis relancer ; --principale seulement si la personne a demandé d'y travailler")
        if geste == "nouvelles":
            print("\n".join(nouvelles(d)))
            return
        if geste == "prendre":
            l, code = prendre(d)
            print("\n".join(l))
            sys.exit(code)
        if geste and en_fusion(d):
            raise Rate("une fusion est ouverte ici : la finir d'abord")
        if geste == "annoncer":
            print(f"Annoncé : {annoncer(d, reste[0].strip(), opt.get('a-part'))}")
        elif geste == "rejoindre":
            noter(d, reste[0], lambda a: a.pop("aPart", None))
        elif geste == "retirer":
            retirer(d, reste[0])
        elif geste == "fini":
            noter(d, reste[0], lambda a: a.update(fini=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())))
        if geste:
            try:
                envoyer(d)
            except Rate as x:
                raise Rate(f"rien n'est parti, les autres ne le voient pas encore : {x}. Si la branche a avancé ailleurs : --prendre, puis --envoyer")
            print(f"Envoyé sur {d.branche}.")
            d.lire()
            if geste == "retirer":
                print("Les commits restent sur cette branche ; un agent qui les avait déjà pris les a encore : le lui dire.")
            if geste == "envoyer" and (x := d.en_cours()):
                print(f"Resté ici, pas commité : {nommes(x)}")
            if geste == "fini" and (x := [b for b in d.autres if b["pris"] and not all(a.get("fini") for a in b["travaux"].values())]):
                print(f"Déjà pris ici, et pas fini : {' ; '.join(map(phrases, x))}. Livrer cette branche le livrerait aussi : au dernier qui finit de livrer, ou le dire.")
        print("\n".join(etat(d)))
    except Rate as x:
        if geste == "nouvelles":
            return
        sys.exit(f"✗ {x}")


if __name__ == "__main__":
    main()
