// Un faux Mac : il répond à l'interface ce que la vraie application a répondu (le relevé), et ses objets changent quand une
// action arrive. Il ne connaît que des lieux, des objets et des actions. L'effet de chaque action est écrit par l'application,
// dans son fichier de règles (`window.REGLES`) ; faux_mac.py vérifie que ces règles font ce que fait le vrai Mac.
// Le lien porte le nom que l'app lui donne (`window.LIEN_NOM`, « mac » par défaut). Une app dont les messages ont une autre forme
// fournit sa traduction, `window.LIEN = { entrant(m), rendre(r) }` : `entrant` fait d'un message de l'interface un message de la
// méthode ({geste, objet, params} ou {geste, action, args}, avec `num`) ; `rendre` remet à l'interface une réponse de la méthode
// ({num, valeur} ou {num, erreur: {code}}) sous la forme qu'elle attend. Sans elle, les messages passent tels quels et les
// réponses vont à `window.pont.recevoir`.
// Une action qui a besoin de l'extérieur (un envoi, un micro) peut avoir plusieurs issues, déclarées dans `window.SIMULATIONS` :
// sa règle reçoit en quatrième le nom de l'issue choisie, et `f.plusTard(nom, ms, (m) => …)` lui donne une suite dans le temps.
(() => {
  const copie = (v) => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
  const pareil = (a, b) => JSON.stringify(Object.entries(a).sort()) === JSON.stringify(Object.entries(b).sort());

  // Reliée à la vraie app : à quel rythme relire ses objets, en millisecondes, pour ce qui change sans qu'on l'ait demandé.
  const RELIRE = 1000;
  // Et juste après une action, dont une app peut finir l'effet un instant plus tard : ces relectures-là, l'une après l'autre.
  const APRES = [100, 200, 400];
  const POUR_DE_VRAI = "pour de vrai";

  // Reliée, une app qui a son faux Mac le garde : on lui greffe seulement la liaison. Son raccord dit la suite (METHODE.md, « Une
  // application qui a déjà son faux Mac »).
  const LIAISON = ["relier", "coupee", "accorder", "demanderAuVrai", "demander", "lireAuVrai", "relireApres", "issue", "choisir"];

  class FauxMac {
    constructor(releve, regles, lieu, simulations = window.SIMULATIONS) {
      // `suivis` : par page (la page hôte, ou un cadre) puis par numéro, puisque chaque page compte ses messages.
      Object.assign(this, { releve, regles, recus: [], sansRegle: [], horsReleve: [], suivis: new Map(), simulations: simulations || { actions: {}, depart: {} }, choisies: {}, vrai: null, coupure: null, absents: [], faites: [], simules: [], attente: [] });
      // Y aller par le même chemin que le vrai, pour que les règles retiennent ce qu'un objet ne dit pas (d'où l'on vient, ce
      // qu'on vient d'effacer) ; puis s'en remettre au relevé, qui fait foi. `rejoue` : le monde tel que les règles l'ont fait.
      if (!releve.lieux[lieu]) throw new Error(`le lieu « ${lieu} » n'est pas au relevé`);
      // `depart` : les objets que le cœur n'a pas encore, donc absents du relevé.
      this.monde = { ...copie(this.simulations.depart), ...copie(releve.lieux[releve.depart]) };
      for (const a of releve.chemins?.[lieu] || []) this.faire(a.action, copie(a.args));
      this.rejoue = this.monde;
      this.monde = { ...copie(this.simulations.depart), ...copie(releve.lieux[lieu]) };
      this.sansRegle = []; this.simules = [];
    }
    lire(objet, params = {}) {
      if (objet in this.monde) return { valeur: copie(this.monde[objet]) };
      const l = this.releve.lectures[objet];
      if (!l) return { erreur: { code: "inconnu" } };
      const r = l.find((x) => pareil(x.params, params));
      if (r) return { valeur: copie(r.valeur) };
      // Le vrai Mac aurait répondu quelque chose ; ici personne ne le sait. Le taire ferait passer une lacune pour un refus.
      this.horsReleve.push({ objet, params });
      return { erreur: { code: "hors-releve" } };
    }
    faire(action, args = {}) {
      const regle = this.regles[action];
      if (!regle) { this.sansRegle.push(action); return { valeur: null }; }
      const issue = this.issue(action);
      if (issue) this.simules.push({ action, issue });
      const code = regle(this, args, this.monde, issue);
      return typeof code === "string" ? { erreur: { code } } : { valeur: null };
    }

    // --- Les simulations : l'issue de chaque action, et sa suite dans le temps.
    /// L'issue que prendra une action simulée : celle qu'on a choisie, sinon la première déclarée.
    issue(action) {
      const s = this.simulations.actions[action], c = this.choisies[action];
      return s && (c && (this.vrai || c !== POUR_DE_VRAI) ? c : Object.keys(s.issues)[0]);
    }
    choisir(action, issue) {
      if (!this.simulations.actions[action]?.issues[issue]) throw new Error(`pas une issue de ${action} : ${issue}`);
      this.choisies[action] = issue;
    }
    /// La suite d'une action, `ms` après maintenant. `nom` sert à l'arrêter : un envoi qu'on annule n'arrive jamais.
    plusTard(nom, ms, faire) {
      const x = { nom, quand: performance.now() + ms, faire };
      x.minuterie = setTimeout(() => this.jouer(x), ms);
      this.attente.push(x);
    }
    jouer(x) { clearTimeout(x.minuterie); this.attente = this.attente.filter((y) => y !== x); x.faire(this.monde); this.rafraichir(); }
    arreter(nom) { this.attente = this.attente.filter((x) => x.nom !== nom || clearTimeout(x.minuterie)); }
    /// Tout de suite à la fin, sans attendre. Une suite qui se relance elle-même sans fin s'arrête à mille.
    finir() {
      for (let n = 0; this.attente.length; n++) {
        if (n === 1000) throw new Error("une simulation ne finit pas");
        this.jouer(this.attente.reduce((a, b) => (b.quand < a.quand ? b : a)));
      }
    }

    // --- La vraie app, quand elle est reliée (relier.py). Le monde d'ici devient le reflet du sien ; ce qu'elle ne connaît pas
    // reste simulé, et une liaison coupée laisse la main aux règles.
    /// `appeler(m)` : un message à la vraie app, et sa réponse. `r` : sa première réponse, au départ.
    relier(appeler, r) {
      this.vrai = { appeler, dits: {}, inconnues: new Set(), file: Promise.resolve() };
      if (this.coupee(r)) return;
      this.absents = r.absents || []; this.sansChemin = !!r.sansChemin;
      this.accorder(r.monde);
      const relire = () => document.visibilityState === "visible" ? this.demanderAuVrai({ geste: "monde" }) : null;
      this.vrai.veille = setInterval(relire, RELIRE);
    }
    coupee(r) {
      if (!r.coupe) return false;
      clearInterval(this.vrai?.veille);
      this.vrai = null; this.coupure = r.coupe;
      return true;
    }
    /// Seul un objet qui a changé là-bas se remplace ici : ce qu'une simulation a posé par-dessus reste jusque-là.
    accorder(monde) {
      for (const [o, v] of Object.entries(monde || {})) {
        const dit = JSON.stringify(v);
        if (this.vrai.dits[o] !== dit) { this.vrai.dits[o] = dit; this.monde[o] = v; }
      }
      this.rafraichir();
    }
    /// Un message après l'autre, dans l'ordre. Rend `null` si la liaison est coupée.
    demanderAuVrai(m) {
      if (!this.vrai) return Promise.resolve(null);
      return this.vrai.file = this.vrai.file.then(async () => {
        if (!this.vrai) return null;
        const r = await this.vrai.appeler({ ...m, objets: this.objets?.() }).catch((x) => ({ coupe: "le serveur de la page ne répond plus" }));
        if (this.coupee(r)) return null;
        if (r.monde) this.accorder(r.monde);
        return r;
      });
    }
    /// Une action, par la vraie app si elle est reliée et sait la faire ; sinon par les règles.
    async demander(action, args = {}) {
      const issue = this.issue(action);
      if (this.vrai && !this.vrai.inconnues.has(action) && (!issue || issue === POUR_DE_VRAI)) {
        const r = await this.demanderAuVrai({ geste: "faire", action, args });
        if (r && r.erreur?.code !== "inconnu") {
          if (issue) this.faites.push(action);
          this.suite = this.relireApres();
          return r.erreur ? { erreur: r.erreur } : { valeur: null };
        }
        if (r) this.vrai.inconnues.add(action);
      }
      const r = this.simuler(action, args);
      this.rafraichir();
      return r;
    }
    /// `suite` : la promesse de ces relectures ; piloter.py l'attend avant de regarder.
    async relireApres() {
      for (const ms of APRES) { await new Promise((r) => setTimeout(r, ms)); await this.demanderAuVrai({ geste: "monde" }); }
    }
    simuler(action, args) { return this.faire(action, args); }
    async lireAuVrai(objet, params) {
      const r = await this.demanderAuVrai({ geste: "lire", objet, params });
      return r && r.erreur?.code !== "inconnu" ? r : this.lire(objet, params);
    }

    // --- Le lien avec l'interface, le même que dans l'application. Une page emboîtée parle au même faux Mac, sous son nom
    // (`page`, sa fenêtre), et la réponse revient à elle seule.
    recevoir(m, page = window) {
      this.recus.push(m);
      if (!m || typeof m !== "object") return;
      const suivis = this.suivisDe(page);
      if (m.geste === "oublier") { suivis.delete(m.num); return; }
      if (this.vrai && m.geste === "faire") { this.demander(m.action, m.args).then((r) => this.repondre({ num: m.num, ...r }, page)); return; }
      if (this.vrai && !(m.objet in this.monde)) {
        this.lireAuVrai(m.objet, m.params || {}).then((r) => { if (m.geste === "suivre") suivis.set(m.num, { m, dit: JSON.stringify(r), cle: true }); this.repondre({ num: m.num, ...r }, page); });
        return;
      }
      if (m.geste === "faire") { this.repondre({ num: m.num, ...this.faire(m.action, m.args) }, page); this.rafraichir(); return; }
      const r = this.lire(m.objet, m.params);
      if (m.geste === "suivre") suivis.set(m.num, { m, dit: JSON.stringify(r) });
      this.repondre({ num: m.num, ...r }, page);
    }
    /// Ce que suit une page. Un cadre qui a changé de page garde sa fenêtre, mais la nouvelle page ne suit rien encore.
    suivisDe(page) {
      const s = this.suivis.get(page);
      if (s && s.doc === page.document) return s.l;
      const l = new Map();
      this.suivis.set(page, { doc: page.document, l });
      return l;
    }
    rafraichir() {
      for (const [page, s] of this.suivis) {
        if (page.closed || s.doc !== page.document) { this.suivis.delete(page); continue; }
        for (const [num, x] of s.l) {
          // Un objet à clé, lu chez la vraie app : sa valeur n'est pas ici.
          if (x.cle) continue;
          const r = this.lire(x.m.objet, x.m.params), dit = JSON.stringify(r);
          if (dit !== x.dit) { x.dit = dit; this.repondre({ num, ...r }, page); }
        }
      }
    }
    // Comme le vrai : la réponse arrive après, jamais pendant l'envoi.
    repondre(r, page = window) { setTimeout(() => (page.LIEN?.rendre || ((x) => page.pont.recevoir(x)))(copie(r))); }
    /// Ce que macOS fait à la fenêtre sans que l'interface l'ait demandé (passer en plein écran).
    poser(objet, champ, valeur) { this.monde[objet][champ] = valeur; this.rafraichir(); }
    /// Un calque (une modale, une confirmation) est un objet du contrat, vide quand il est fermé. Le fermer d'ici laisse voir la
    /// fenêtre qu'il couvrait, sans rien demander à l'interface.
    ouverts(calques) { return calques.filter((o) => this.monde[o] !== null); }
    fermer(calque) { this.monde[calque] = null; this.rafraichir(); }
  }
  // La première réponse s'attend : l'interface ne doit pas s'ouvrir sur le relevé, puis changer sous les yeux.
  const brancher = (f, lieu) => {
    const tetes = { "Content-Type": "application/json" }, x = new XMLHttpRequest();
    let r;
    try { x.open("POST", window.VRAI, false); for (const [k, v] of Object.entries(tetes)) x.setRequestHeader(k, v); x.send(JSON.stringify({ geste: "neuf", lieu, objets: f.objets?.() })); r = JSON.parse(x.responseText); }
    catch (e) { r = { coupe: "le serveur de la page ne répond pas" }; }
    f.relier(async (m) => (await fetch(window.VRAI, { method: "POST", headers: tetes, body: JSON.stringify(m) })).json(), r);
  };
  // Le raccord d'un faux Mac de forme courante, que la fiche décrit (`pages`) au lieu de l'écrire : `monde` rangé par page,
  // {page: {objet: valeur}} ; `page`, celle qui se montre ; `faire(action, args)`, qui rend {valeur} ou {erreur: {code}} ; et
  // `recevoir(m)`, qui passe par `faire` pour une action, quelle que soit la forme de ses messages. `noms` : sous quel nom la
  // vraie app sert un objet, « page/objet » ou « objet » ; `montree` : l'objet de la vraie app, ou son champ, qui dit la page.
  const raccorder = (f, P) => {
    const noms = P.noms === "objet" ? (p, o) => o : (p, o) => `${p}/${o}`;
    if (f.page !== undefined && !P.montree) console.error("fiche, pages : ce faux Mac a une page qui se montre, mais rien ne dit laquelle chez la vraie app (montree)");
    const places = () => Object.entries(f.monde).flatMap(([p, os]) => Object.keys(os).map((o) => [noms(p, o), p, o]));
    f.objets ||= () => [...new Set(places().map(([n]) => n))];
    // Comme celui de la méthode, plus la page : sans elle, une fois l'app partie, le faux Mac se croirait encore au départ, et le
    // premier clic qui y ramène ne changerait rien.
    f.accorder ||= function (monde) {
      const [mo, ...champ] = (P.montree || "").split("."), ou = places();
      for (const [n, v] of Object.entries(monde || {})) {
        const dit = JSON.stringify(v);
        if (this.vrai.dits[n] === dit) continue;
        this.vrai.dits[n] = dit;
        for (const [, p, o] of ou.filter(([x]) => x === n)) this.monde[p][o] = copie(v);
        const page = n === mo ? champ.reduce((x, c) => x?.[c], v) : undefined;
        if (typeof page === "string") this.page = page;
      }
      this.rafraichir();
    };
    // Une action passe d'abord chez la vraie app ; puis le message est rejoué devant le faux Mac, dont `faire` rend alors ce
    // qu'elle a répondu : la réponse, et la page qu'il redit, prennent la forme de l'app. Ce rejeu ne compte pas deux fois.
    const recevoir = f.recevoir;
    f.recevoir = function (m, ...plus) {
      if (!this.vrai) return recevoir.call(this, m, ...plus);
      const faire = this.faire;
      let pris = null;
      this.faire = (action, args) => { throw (pris = { action, args }); };
      try { return recevoir.call(this, m, ...plus); } catch (x) { if (!pris || x !== pris) throw x; } finally { this.faire = faire; }
      this.demander(pris.action, pris.args).then((r) => {
        const n = this.recus.length;
        this.faire = () => r;
        try { recevoir.call(this, m, ...plus); } finally { this.faire = faire; this.recus.splice(n); }
      });
    };
  };
  const lieuVoulu = () => new URLSearchParams(location.search).get("lieu") || window.RELEVE.depart;
  if (window.A_ELLE) {
    const f = window.FAUX_MAC;
    if (!f) return; // une page emboîtée : son message va au faux Mac de la page hôte
    if (window.PAGES) raccorder(f, window.PAGES);
    for (const k of [...LIAISON, "simuler"]) if (!f[k] || k === "choisir") f[k] = FauxMac.prototype[k];
    Object.assign(f, { simulations: window.SIMULATIONS || { actions: {}, depart: {} }, choisies: {}, vrai: null, coupure: null, absents: [], faites: [] });
    brancher(f, lieuVoulu());
    return;
  }
  window.FauxMac = FauxMac;
  // Une page emboîtée : le faux Mac est celui de la page hôte.
  // Elle se cherche de cadre en cadre : l'app entière peut elle-même vivre dans un cadre (fenetre.html). Une fenêtre à part y est un
  // cadre voisin : la page d'essai dit où est la fenêtre principale (`PRINCIPALE`), et les deux parlent au même faux Mac.
  const hote = (() => { try { for (let w = window; w !== w.parent;) { const d = w; w = w.parent; if (w.RELEVE) return w; const p = w.PRINCIPALE?.(); if (p && p !== d && p.RELEVE) return p; } } catch (x) { /* une page d'une autre origine */ } return null; })();
  const releve = hote ? hote.RELEVE : window.RELEVE;
  if (!releve) return;

  // L'horloge part de l'heure du relevé : « hier » y reste vrai, quel que soit le jour de l'essai. Pour une photo, elle reste sur
  // cette heure (`HORLOGE_ARRETEE`) : sinon une heure, une durée ou une ligne « maintenant » à la seconde suit le temps de chargement.
  const D = Date, depart = D.parse(releve.heure), ecart = depart - D.now();
  const maintenant = window.HORLOGE_ARRETEE ? () => depart : () => D.now() + ecart;
  window.Date = class extends D {
    constructor(...a) { if (a.length) super(...a); else super(maintenant()); }
    static now() { return maintenant(); }
  };
  if (hote) {
    // Le message passe par une copie faite chez l'hôte : ses règles ne voient que des objets de leur page.
    const traduit = window.LIEN?.entrant || ((m) => m);
    window.webkit = { messageHandlers: { [window.LIEN_NOM || "mac"]: { postMessage: (m) => hote.FAUX_MAC.recevoir(hote.JSON.parse(JSON.stringify(traduit(copie(m)) ?? null)), window) } } };
    return;
  }
  window.FAUX_MAC = new FauxMac(window.RELEVE, window.REGLES, lieuVoulu());
  if (window.VRAI) brancher(window.FAUX_MAC, lieuVoulu());
  const entrant = window.LIEN?.entrant || ((m) => m);
  window.webkit = { messageHandlers: { [window.LIEN_NOM || "mac"]: { postMessage: (m) => window.FAUX_MAC.recevoir(entrant(copie(m))) } } };
})();
