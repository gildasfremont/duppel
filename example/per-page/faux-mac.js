// A fake Mac the app wrote itself, before it knew the method. Its world is sorted by page, {page: {object: value}}, and the page
// being shown is kept apart (`page`): the `screen` object repeats it, but doesn't hold it. Its messages have the shape of its
// bridge, {action, num, …}. It has no adapter: the manifest describes its shape (`pages`), and the method does the rest (README,
// « Une application qui a déjà son faux Mac »). Its rules are the example's, run on the flattened world. Its method names
// (`monde`, `page`, `faire`, `recevoir`, `rafraichir`, `recus`, `poser`) are the ones the method expects of a fake Mac.
(() => {
  const PAGES = { list: ["tasks", "lists", "open", "search", "deleted"], calendar: ["week"],
    common: ["screen", "history", "window", "modal", "confirmation"] };
  const copy = (v) => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
  const byPage = (flat) => Object.fromEntries(Object.entries(PAGES).map(([p, os]) => [p, Object.fromEntries(os.map((o) => [o, copy(flat[o])]))]));
  const pageOf = (object) => Object.keys(PAGES).find((p) => PAGES[p].includes(object));

  class PerPage {
    constructor(releve, scene) {
      Object.assign(this, { releve, recus: [], watched: new Map() });
      // Reach the scene by the same path as the real app, so that the rules remember where you came from; then the recording
      // decides.
      this.monde = byPage(releve.lieux[releve.depart]); this.page = releve.lieux[releve.depart].screen.view;
      for (const a of releve.chemins[scene] || []) this.faire(a.action, copy(a.args));
      this.monde = byPage(releve.lieux[scene]); this.page = releve.lieux[scene].screen.view;
    }
    flat() {
      const m = Object.assign({}, ...Object.values(this.monde));
      return { ...m, screen: { ...m.screen, view: this.page } };
    }
    read(object, params = {}) {
      if (pageOf(object)) return { valeur: copy(this.flat()[object]) };
      const r = (this.releve.lectures[object] || []).find((x) => JSON.stringify(x.params) === JSON.stringify(params));
      return r ? { valeur: copy(r.valeur) } : { erreur: { code: "inconnu" } };
    }
    faire(action, args = {}) {
      const rule = window.REGLES[action];
      if (!rule) return { erreur: { code: "inconnu" } };
      const m = copy(this.flat()), code = rule(this, args, m);
      if (typeof code === "string") return { erreur: { code } };
      this.monde = byPage(m); this.page = m.screen.view;
      return { valeur: null };
    }
    recevoir(m) {
      const { action, num, ...rest } = m;
      if (action === "oublier") { this.recus.push({ geste: "oublier", num }); this.watched.delete(num); return; }
      if (action === "lire" || action === "suivre") {
        const params = rest.params || {}, r = this.read(rest.objet, params);
        this.recus.push({ geste: action, objet: rest.objet, params, num });
        if (action === "suivre") this.watched.set(num, { object: rest.objet, params, said: JSON.stringify(r) });
        this.reply(num, r);
        return;
      }
      this.recus.push({ geste: "faire", action, args: rest, num });
      this.reply(num, this.faire(action, rest));
      this.rafraichir();
    }
    reply(num, r) { setTimeout(() => window.pont.recevoir({ num, page: this.page, ...copy(r) })); }
    rafraichir() {
      for (const [num, s] of this.watched) {
        const r = this.read(s.object, s.params), said = JSON.stringify(r);
        if (said !== s.said) { s.said = said; this.reply(num, r); }
      }
    }
    poser(object, field, value) { this.monde[pageOf(object)][object][field] = value; this.rafraichir(); }
  }

  // A nested page talks to the host page's fake Mac.
  try { for (let w = window; w !== w.parent;) { w = w.parent; if (w.RELEVE) return; } } catch (x) { /* another origin */ }
  const scene = new URLSearchParams(location.search).get("lieu") || window.RELEVE.depart;
  window.FAUX_MAC = new PerPage(window.RELEVE, scene);
  window.webkit = { messageHandlers: { mac: { postMessage: (m) => window.FAUX_MAC.recevoir(copy(m)) } } };
})();
