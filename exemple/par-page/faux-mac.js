// Un faux Mac que l'app a écrit elle-même, avant de connaître la méthode. Son monde est rangé par page, {page: {objet: valeur}},
// et la page qui se montre est à part (`page`) : l'objet `ecran` la redit, il ne la garde pas. Ses messages ont la forme de son
// pont, {action, num, …}. Il n'a aucun raccord : la fiche dit sa forme (`pages`), et la méthode fait le reste (METHODE.md, « Une
// application qui a déjà son faux Mac »). Ses règles sont celles de l'exemple, jouées sur le monde mis à plat.
(() => {
  const RANGEMENT = { liste: ["taches", "listes", "ouverte", "recherche", "supprimee"], calendrier: ["semaine"],
    commun: ["ecran", "historique", "fenetre", "modale", "confirmation"] };
  const copie = (v) => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
  const ranger = (plat) => Object.fromEntries(Object.entries(RANGEMENT).map(([p, os]) => [p, Object.fromEntries(os.map((o) => [o, copie(plat[o])]))]));
  const ou = (objet) => Object.keys(RANGEMENT).find((p) => RANGEMENT[p].includes(objet));

  class ParPage {
    constructor(releve, lieu) {
      Object.assign(this, { releve, recus: [], suivis: new Map() });
      // Aller au lieu par le même chemin que le vrai, pour que les règles se souviennent d'où l'on vient ; puis le relevé fait foi.
      this.monde = ranger(releve.lieux[releve.depart]); this.page = releve.lieux[releve.depart].ecran.vue;
      for (const a of releve.chemins[lieu] || []) this.faire(a.action, copie(a.args));
      this.monde = ranger(releve.lieux[lieu]); this.page = releve.lieux[lieu].ecran.vue;
    }
    plat() {
      const m = Object.assign({}, ...Object.values(this.monde));
      return { ...m, ecran: { ...m.ecran, vue: this.page } };
    }
    lire(objet, params = {}) {
      if (ou(objet)) return { valeur: copie(this.plat()[objet]) };
      const r = (this.releve.lectures[objet] || []).find((x) => JSON.stringify(x.params) === JSON.stringify(params));
      return r ? { valeur: copie(r.valeur) } : { erreur: { code: "inconnu" } };
    }
    faire(action, args = {}) {
      const regle = window.REGLES[action];
      if (!regle) return { erreur: { code: "inconnu" } };
      const m = copie(this.plat()), code = regle(this, args, m);
      if (typeof code === "string") return { erreur: { code } };
      this.monde = ranger(m); this.page = m.ecran.vue;
      return { valeur: null };
    }
    recevoir(m) {
      const { action, num, ...reste } = m;
      if (action === "oublier") { this.recus.push({ geste: "oublier", num }); this.suivis.delete(num); return; }
      if (action === "lire" || action === "suivre") {
        const params = reste.params || {}, r = this.lire(reste.objet, params);
        this.recus.push({ geste: action, objet: reste.objet, params, num });
        if (action === "suivre") this.suivis.set(num, { objet: reste.objet, params, dit: JSON.stringify(r) });
        this.repondre(num, r);
        return;
      }
      this.recus.push({ geste: "faire", action, args: reste, num });
      this.repondre(num, this.faire(action, reste));
      this.rafraichir();
    }
    repondre(num, r) { setTimeout(() => window.pont.recevoir({ num, page: this.page, ...copie(r) })); }
    rafraichir() {
      for (const [num, s] of this.suivis) {
        const r = this.lire(s.objet, s.params), dit = JSON.stringify(r);
        if (dit !== s.dit) { s.dit = dit; this.repondre(num, r); }
      }
    }
    poser(objet, champ, valeur) { this.monde[ou(objet)][objet][champ] = valeur; this.rafraichir(); }
  }

  // Une page emboîtée parle au faux Mac de la page hôte.
  try { for (let w = window; w !== w.parent;) { w = w.parent; if (w.RELEVE) return; } } catch (x) { /* une autre origine */ }
  const lieu = new URLSearchParams(location.search).get("lieu") || window.RELEVE.depart;
  window.FAUX_MAC = new ParPage(window.RELEVE, lieu);
  window.webkit = { messageHandlers: { mac: { postMessage: (m) => window.FAUX_MAC.recevoir(copie(m)) } } };
})();
