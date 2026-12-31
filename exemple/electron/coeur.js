// Le cœur de l'app, le même que celui en Swift (exemple/Sources/Coeur/Taches.swift) et celui en Rust (exemple/tauri/src/coeur.rs) :
// des listes, des tâches, l'endroit où l'on se trouve. Tout tient en mémoire, rien ne s'écrit sur le disque. Il ne sait rien de
// l'interface, ni d'Electron.

/// Un refus prévu par le contrat : son code, et rien de plus.
class Refus extends Error {}
const refus = (code) => { throw new Refus(code); };

/// Les objets qui se suivent : chacun est redit quand il change.
const SUIVIS = ["ecran", "historique", "listes", "taches", "ouverte", "aPart", "recherche", "modale", "confirmation", "supprimee", "fenetre", "semaine"];

const DEPART = { listes: [{ id: "l1", nom: "À faire" }], taches: [] };
const copie = (x) => JSON.parse(JSON.stringify(x));
const memeEndroit = (a, b) => a.vue === b.vue && (a.liste ?? null) === (b.liste ?? null);

class Taches {
  /// `depart` : les données fictives ; `heure` : l'heure figée d'un essai (ISO 8601), sans elle celle du système.
  constructor(depart, heure, premierJour = 2) {
    this.depart = {
      listes: (depart || DEPART).listes.map(({ id, nom }) => ({ id, nom })),
      taches: (depart || DEPART).taches.map(({ id, titre, liste, note, echeance, priorite, faiteLe }) => ({ id, titre, liste, note, echeance, priorite, faiteLe })),
    };
    this.heure = heure ? new Date(heure) : null;
    this.premierJour = premierJour;
    this.pleinEcran = false;
    this.remettreANeuf();
  }

  remettreANeuf() {
    this.d = copie(this.depart);
    this.ici = { vue: "liste", liste: this.d.listes[0]?.id ?? null };
    this.avant = [];
    this.apres = [];
    this.mois = this.maintenant().slice(0, 7);
    this.recherche = "";
    this.prochain = 1;
    this.ouverte = this.modale = this.aSupprimer = this.supprimee = null;
    this.aPart = [];
  }

  maintenant() { return (this.heure || new Date()).toISOString().replace(/\.\d+Z$/, "Z"); }

  // Les objets

  lire(objet) {
    switch (objet) {
      case "ecran": return { vue: this.ici.vue, liste: this.ici.liste ?? null, mois: this.mois };
      case "historique": return { retour: this.avant.length > 0, avance: this.apres.length > 0 };
      case "listes": return copie(this.d.listes);
      case "taches": return this.d.taches.map((t) => ({
        id: t.id, titre: t.titre, liste: t.liste, note: t.note ?? "", priorite: t.priorite ?? "normale", echeance: t.echeance ?? null, faiteLe: t.faiteLe ?? null,
      }));
      case "ouverte": return this.ouverte === null ? null : { id: this.ouverte };
      case "aPart": return this.aPart.map((id) => ({ id }));
      case "recherche": return { texte: this.recherche };
      case "modale": return this.modale === null ? null : { ...this.modale };
      case "confirmation": return this.aSupprimer === null ? null : { id: this.aSupprimer };
      case "supprimee": return this.supprimee === null ? null : { titre: this.supprimee.tache.titre };
      case "fenetre": return { pleinEcran: this.pleinEcran };
      // Le premier jour de la semaine : 1 pour dimanche, 2 pour lundi.
      case "semaine": return { premierJour: this.premierJour };
      default: return null;
    }
  }

  static feries(annee) {
    return { annee, jours: [
      { date: `${annee}-01-01`, nom: "Jour de l'an" },
      { date: `${annee}-05-01`, nom: "Fête du Travail" },
      { date: `${annee}-12-25`, nom: "Noël" },
    ] };
  }

  // Les actions

  rang(id) { const i = this.d.taches.findIndex((t) => t.id === id); return i < 0 ? refus("introuvable") : i; }
  liste(id) { return id != null && this.d.listes.some((l) => l.id === id) ? id : refus("introuvable"); }
  static texte(t) { return typeof t === "string" && t.trim() ? t.trim() : refus("invalide"); }

  /// Changer d'endroit ; rend celui qu'on quitte.
  aller(e) {
    this.recherche = "";
    this.ouverte = null;
    const quitte = this.ici;
    this.ici = e;
    return quitte;
  }

  visiter(e) {
    this.avant.push(this.aller(e));
    this.apres = [];
  }

  "ecran.aller"({ vue, liste }) {
    let e;
    if (vue === "liste") e = { vue: "liste", liste: this.liste(liste) };
    else if (vue === "calendrier") e = { vue: "calendrier", liste: null };
    else refus("invalide");
    if (!memeEndroit(e, this.ici)) this.visiter(e);
  }

  "ecran.mois"({ mois }) {
    const m = /^(\d{4})-(\d{2})$/.exec(mois ?? "");
    if (!m || +m[2] < 1 || +m[2] > 12) refus("invalide");
    this.mois = mois;
  }

  "historique.reculer"() {
    if (!this.avant.length) refus("rien");
    this.apres.push(this.aller(this.avant.pop()));
  }

  "historique.avancer"() {
    if (!this.apres.length) refus("rien");
    this.avant.push(this.aller(this.apres.pop()));
  }

  "recherche.ecrire"({ texte }) { this.recherche = texte; }

  "tache.ouvrir"({ id }) { this.rang(id); this.ouverte = id; }

  "tache.fermer"() { this.ouverte = null; }

  /// Rend vrai quand elle l'était déjà : rien ne change au cœur, sa fenêtre revient devant.
  "tache.ouvrirAPart"({ id }) {
    this.rang(id);
    const deja = this.aPart.includes(id);
    if (!deja) this.aPart.push(id);
    return deja;
  }

  "tache.fermerAPart"({ id }) {
    const i = this.aPart.indexOf(id);
    if (i < 0) refus("introuvable");
    this.aPart.splice(i, 1);
  }

  "tache.cocher"({ id }) {
    const t = this.d.taches[this.rang(id)];
    t.faiteLe = t.faiteLe == null ? this.maintenant() : null;
  }

  "tache.deplacer"({ id, liste }) {
    const i = this.rang(id);
    this.d.taches[i].liste = this.liste(liste);
  }

  "tache.prioriser"({ id, priorite }) {
    const i = this.rang(id);
    if (!["basse", "normale", "haute"].includes(priorite)) refus("invalide");
    this.d.taches[i].priorite = priorite;
  }

  "modale.ouvrir"({ genre, id = null }) {
    if (genre === "tache") {
      if (id != null) this.rang(id);
      this.modale = { genre: "tache", id };
    } else if (genre === "liste") this.modale = { genre: "liste", id: null };
    else refus("invalide");
  }

  "modale.fermer"() { this.modale = null; }

  "tache.creer"({ titre, liste, echeance = null }) {
    const t = { titre: Taches.texte(titre), liste: this.liste(liste), id: `n${this.prochain}`, note: null, echeance, priorite: null, faiteLe: null };
    this.d.taches.push(t);
    this.prochain += 1;
    this["modale.fermer"]();
  }

  "tache.modifier"({ id, titre, liste, note = null, echeance = null }) {
    const i = this.rang(id), bon = Taches.texte(titre), l = this.liste(liste);
    Object.assign(this.d.taches[i], { titre: bon, liste: l, note, echeance });
    this["modale.fermer"]();
  }

  "liste.creer"({ nom }) {
    const l = { id: null, nom: Taches.texte(nom) };
    l.id = `n${this.prochain}`;
    this.prochain += 1;
    this.visiter({ vue: "liste", liste: l.id });
    this.d.listes.push(l);
    this["modale.fermer"]();
  }

  "confirmation.ouvrir"({ id }) { this.rang(id); this.aSupprimer = id; }

  "confirmation.fermer"() { this.aSupprimer = null; }

  "tache.supprimer"({ id }) {
    const i = this.rang(id);
    this.supprimee = { tache: this.d.taches.splice(i, 1)[0], rang: i };
    this.aSupprimer = null;
    if (this.ouverte === id) this.ouverte = null;
    // Sa fenêtre part avec elle.
    this.aPart = this.aPart.filter((x) => x !== id);
    this["modale.fermer"]();
  }

  "suppression.annuler"() {
    if (!this.supprimee) refus("rien");
    const { tache, rang } = this.supprimee;
    this.supprimee = null;
    this.d.taches.splice(Math.min(rang, this.d.taches.length), 0, tache);
  }

  "suppression.oublier"() { this.supprimee = null; }
}

/// Les actions du cœur, par leur nom au contrat.
const ACTIONS = Object.getOwnPropertyNames(Taches.prototype).filter((n) => n.includes("."));

module.exports = { Taches, Refus, SUIVIS, ACTIONS };
