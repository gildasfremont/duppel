// A fake Mac: it answers the interface with what the real app answered (the recording), and its objects change when an
// action arrives. It knows only scenes, objects and actions. The effect of each action is written by the app, in its rules
// file (`window.RULES`, or `window.REGLES`, its former name); fake_mac.py checks that these rules do what the real Mac does.
// The link has the name the app gives it (`window.LIEN_NOM`, "mac" by default). An app whose messages have another shape
// provides its link adapter, `window.LIEN = { entrant(m), rendre(r) }`: `entrant` turns a message from the interface into a
// message of the method ({geste, objet, params} or {geste, action, args}, with `num`); `rendre` hands a reply of the method
// ({num, valeur} or {num, erreur: {code}}) back to the interface in the shape it expects. Without it, messages pass through
// unchanged and replies go to `window.pont.recevoir`.
// An action that needs the outside world (sending, a microphone) can have several outcomes, declared in `window.SIMULATIONS`:
// its rule receives the name of the chosen outcome as fourth argument, and `f.later(name, ms, (m) => …)` gives it a follow-up over time.
// A rules file written before the English names keeps working: `f.releve` is `f.recording`, with its former keys too
// (`f.releve.heure`), and `f.plusTard`, `f.arreter` are `f.later`, `f.stop`.
(() => {
  const copie = (v) => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
  const pareil = (a, b) => JSON.stringify(Object.entries(a).sort()) === JSON.stringify(Object.entries(b).sort());

  // Connected to the real app: how often to read its objects again, in milliseconds, for what changes without being asked.
  const RELIRE = 1000;
  // And right after an action, whose effect an app may finish a moment later: these reads, one after the other.
  const APRES = [100, 200, 400];
  const POUR_DE_VRAI = "for real";
  // The recording's former keys, French, read only: a rule written before still finds `f.releve.heure`.
  const ANCIENS = { lieux: "scenes", depart: "start", chemins: "paths", lectures: "reads", apres: "after", heure: "time", fenetre: "window", aPart: "extraWindows", places: "placements" };
  const avecAnciens = (r) => {
    if (!r || typeof r !== "object") return r;
    const ancien = (o, a, n) => { if (o && typeof o === "object" && !(a in o)) Object.defineProperty(o, a, { get: () => o[n], enumerable: false }); };
    for (const [a, n] of Object.entries(ANCIENS)) ancien(r, a, n);
    for (const l of Object.values(r.reads || {})) for (const x of Array.isArray(l) ? l : []) ancien(x, "valeur", "value");
    return r;
  };

  // When connected, an app that has its own fake Mac keeps it: only the link is grafted onto it. Its adapter does the rest (METHODE.md, the
  // section on an app that already has its own fake Mac).
  const LIAISON = ["relier", "coupee", "accorder", "demanderAuVrai", "demander", "lireAuVrai", "relireApres", "issue", "choisir"];

  class FauxMac {
    constructor(releve, regles, lieu, simulations = window.SIMULATIONS) {
      // `suivis`: by page (the host page, or a frame) then by number, since each page numbers its own messages.
      releve = avecAnciens(releve);
      Object.assign(this, { recording: releve, regles, recus: [], sansRegle: [], horsReleve: [], suivis: new Map(), simulations: simulations || { actions: {}, start: {} }, choisies: {}, vrai: null, coupure: null, absents: [], faites: [], simules: [], attente: [] });
      // Get there by the same path as the real one, so that the rules remember what no object says (where you came from, what
      // you just deleted); then defer to the recording, which wins. `rejoue`: the world as the rules made it.
      if (!releve.scenes[lieu]) throw new Error(`the scene “${lieu}” is not in the recording`);
      // `start`: the objects the core doesn't have yet, so missing from the recording.
      this.monde = { ...copie(this.simulations.start), ...copie(releve.scenes[releve.start]) };
      for (const a of releve.paths?.[lieu] || []) this.faire(a.action, copie(a.args));
      this.rejoue = this.monde;
      this.monde = { ...copie(this.simulations.start), ...copie(releve.scenes[lieu]) };
      this.sansRegle = []; this.simules = [];
    }
    lire(objet, params = {}) {
      if (objet in this.monde) return { valeur: copie(this.monde[objet]) };
      const l = this.recording.reads?.[objet];
      if (!l) return { erreur: { code: "inconnu" } };
      const r = l.find((x) => pareil(x.params, params));
      if (r) return { valeur: copie(r.value) };
      // The real Mac would have answered something; here nobody knows what. Keeping quiet would pass a gap off as an error.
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

    // --- Simulations: the outcome of each action, and its follow-up over time.
    /// The outcome a simulated action will take: the chosen one, otherwise the first declared.
    issue(action) {
      const s = this.simulations.actions[action], c = this.choisies[action];
      return s && (c && (this.vrai || c !== POUR_DE_VRAI) ? c : Object.keys(s.outcomes)[0]);
    }
    choisir(action, issue) {
      issue = { "pour de vrai": "for real", "sans effet": "no effect" }[issue] || issue;
      if (!this.simulations.actions[action]?.outcomes[issue]) throw new Error(`not an outcome of ${action}: ${issue}`);
      this.choisies[action] = issue;
    }
    /// An action's follow-up, `ms` from now. `nom` is used to stop it: a sending that is cancelled never arrives.
    later(nom, ms, faire) {
      const x = { nom, quand: performance.now() + ms, faire };
      x.minuterie = setTimeout(() => this.jouer(x), ms);
      this.attente.push(x);
    }
    jouer(x) { clearTimeout(x.minuterie); this.attente = this.attente.filter((y) => y !== x); x.faire(this.monde); this.rafraichir(); }
    stop(nom) { this.attente = this.attente.filter((x) => x.nom !== nom || clearTimeout(x.minuterie)); }
    /// Straight to the end, without waiting. A follow-up that keeps restarting itself stops at a thousand.
    finir() {
      for (let n = 0; this.attente.length; n++) {
        if (n === 1000) throw new Error("a simulation never finishes");
        this.jouer(this.attente.reduce((a, b) => (b.quand < a.quand ? b : a)));
      }
    }

    // --- The real app, when connected (connect.py). The world here mirrors its own; what it doesn't know stays simulated,
    // and a lost link hands control back to the rules.
    /// `appeler(m)`: a message to the real app, and its reply. `r`: its first reply, at the start.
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
    /// Only an object that changed over there is replaced here: what a simulation put on top stays until then.
    accorder(monde) {
      for (const [o, v] of Object.entries(monde || {})) {
        const dit = JSON.stringify(v);
        if (this.vrai.dits[o] !== dit) { this.vrai.dits[o] = dit; this.monde[o] = v; }
      }
      this.rafraichir();
    }
    /// One message after another, in order. Returns `null` if the link is lost.
    demanderAuVrai(m) {
      if (!this.vrai) return Promise.resolve(null);
      return this.vrai.file = this.vrai.file.then(async () => {
        if (!this.vrai) return null;
        const r = await this.vrai.appeler({ ...m, objets: this.objets?.() }).catch((x) => ({ coupe: "the page's server stopped responding" }));
        if (this.coupee(r)) return null;
        if (r.monde) this.accorder(r.monde);
        return r;
      });
    }
    /// An action, by the real app if it is connected and can do it; otherwise by the rules.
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
    /// `suite`: the promise of these reads; drive.py waits for it before looking.
    async relireApres() {
      for (const ms of APRES) { await new Promise((r) => setTimeout(r, ms)); await this.demanderAuVrai({ geste: "monde" }); }
    }
    simuler(action, args) { return this.faire(action, args); }
    async lireAuVrai(objet, params) {
      const r = await this.demanderAuVrai({ geste: "lire", objet, params });
      return r && r.erreur?.code !== "inconnu" ? r : this.lire(objet, params);
    }

    // --- The link with the interface, the same as in the app. A nested page talks to the same fake Mac, under its name
    // (`page`, its window), and the reply comes back to it alone.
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
    /// What a page watches. A frame that changed page keeps its window, but the new page watches nothing yet.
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
          // A keyed object, read from the real app: its value is not here.
          if (x.cle) continue;
          const r = this.lire(x.m.objet, x.m.params), dit = JSON.stringify(r);
          if (dit !== x.dit) { x.dit = dit; this.repondre({ num, ...r }, page); }
        }
      }
    }
    // Like the real one: the reply comes afterwards, never during the send.
    repondre(r, page = window) { setTimeout(() => (page.LIEN?.rendre || ((x) => page.pont.recevoir(x)))(copie(r))); }
    /// What macOS does to the window without the interface asking (going full screen).
    poser(objet, champ, valeur) { this.monde[objet][champ] = valeur; this.rafraichir(); }
    /// A layer (a modal, a confirmation) is an object of the contract, null when closed. Closing it from here reveals the
    /// window it covered, without asking anything of the interface.
    ouverts(calques) { return calques.filter((o) => this.monde[o] !== null); }
    fermer(calque) { this.monde[calque] = null; this.rafraichir(); }
    // Former names, for a rules file written before the English names.
    get releve() { return this.recording; }
    set releve(r) { this.recording = avecAnciens(r); }
    plusTard(...a) { return this.later(...a); }
    arreter(...a) { return this.stop(...a); }
  }
  // The first reply is awaited: the interface must not open on the recording, then change before your eyes.
  const brancher = (f, lieu) => {
    const tetes = { "Content-Type": "application/json" }, x = new XMLHttpRequest();
    let r;
    try { x.open("POST", window.VRAI, false); for (const [k, v] of Object.entries(tetes)) x.setRequestHeader(k, v); x.send(JSON.stringify({ geste: "neuf", lieu, objets: f.objets?.() })); r = JSON.parse(x.responseText); }
    catch (e) { r = { coupe: "the page's server isn't responding" }; }
    f.relier(async (m) => (await fetch(window.VRAI, { method: "POST", headers: tetes, body: JSON.stringify(m) })).json(), r);
  };
  // The adapter for a fake Mac of a common shape, which the manifest describes (`pages`) instead of writing it: `monde` stored by
  // page, {page: {object: value}}; `page`, the one shown; `faire(action, args)`, which returns {valeur} or {erreur: {code}}; and
  // `recevoir(m)`, which goes through `faire` for an action, whatever the shape of its messages. `noms`: under which name the
  // real app serves an object, "page/objet" or "objet"; `montree`: the real app's object, or its field, that says the page.
  const raccorder = (f, P) => {
    const noms = P.noms === "objet" ? (p, o) => o : (p, o) => `${p}/${o}`;
    if (f.page !== undefined && !P.montree) console.error("manifest, pages: this fake Mac has a page that is shown, but nothing says which one in the real app (montree)");
    const places = () => Object.entries(f.monde).flatMap(([p, os]) => Object.keys(os).map((o) => [noms(p, o), p, o]));
    f.objets ||= () => [...new Set(places().map(([n]) => n))];
    // Like the method's, plus the page: without it, once the app has moved on, the fake Mac would think it is still at the start,
    // and the first click that leads back there would change nothing.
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
    // An action goes to the real app first; then the message is replayed to the fake Mac, whose `faire` then returns what the
    // real app answered: the reply, and the page it reports, take the app's shape. This replay doesn't count twice.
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
  const lieuVoulu = () => new URLSearchParams(location.search).get("lieu") || window.RECORDING.start;
  const regles = () => window.RULES ?? window.REGLES;
  if (window.A_ELLE) {
    const f = window.FAUX_MAC;
    if (!f) return; // a nested page: its message goes to the host page's fake Mac
    if (window.PAGES) raccorder(f, window.PAGES);
    for (const k of [...LIAISON, "simuler"]) if (!f[k] || k === "choisir") f[k] = FauxMac.prototype[k];
    Object.assign(f, { simulations: window.SIMULATIONS || { actions: {}, start: {} }, choisies: {}, vrai: null, coupure: null, absents: [], faites: [] });
    brancher(f, lieuVoulu());
    return;
  }
  window.FauxMac = FauxMac;
  // A nested page: the fake Mac is the host page's.
  // It is looked for frame by frame: the whole app may itself live in a frame (window.html). A separate window is a sibling
  // frame there: the test page says where the main window is (`PRINCIPALE`), and both talk to the same fake Mac.
  const hote = (() => { try { for (let w = window; w !== w.parent;) { const d = w; w = w.parent; if (w.RECORDING) return w; const p = w.PRINCIPALE?.(); if (p && p !== d && p.RECORDING) return p; } } catch (x) { /* a page from another origin */ } return null; })();
  const releve = hote ? hote.RECORDING : window.RECORDING;
  if (!releve) return;

  // The clock starts from the recording's time: "yesterday" stays true there, whatever the day of the test. For a screenshot, it
  // stays on that time (`HORLOGE_ARRETEE`): otherwise a time, a duration or a "now" line to the second follows the loading time.
  const D = Date, depart = D.parse(releve.time), ecart = depart - D.now();
  const maintenant = window.HORLOGE_ARRETEE ? () => depart : () => D.now() + ecart;
  window.Date = class extends D {
    constructor(...a) { if (a.length) super(...a); else super(maintenant()); }
    static now() { return maintenant(); }
  };
  if (hote) {
    // The message goes through a copy made in the host: its rules only see objects from their own page.
    const traduit = window.LIEN?.entrant || ((m) => m);
    window.webkit = { messageHandlers: { [window.LIEN_NOM || "mac"]: { postMessage: (m) => hote.FAUX_MAC.recevoir(hote.JSON.parse(JSON.stringify(traduit(copie(m)) ?? null)), window) } } };
    return;
  }
  window.FAUX_MAC = new FauxMac(window.RECORDING, regles(), lieuVoulu());
  if (window.VRAI) brancher(window.FAUX_MAC, lieuVoulu());
  const entrant = window.LIEN?.entrant || ((m) => m);
  window.webkit = { messageHandlers: { [window.LIEN_NOM || "mac"]: { postMessage: (m) => window.FAUX_MAC.recevoir(entrant(copie(m))) } } };
})();
