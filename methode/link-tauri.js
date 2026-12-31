// The link for an app built with Tauri, set up by the method when its manifest says `"tauri"`. In the test, the page has no Tauri:
// this file sets `window.__TAURI_INTERNALS__`, which the @tauri-apps/api library calls (2.x: `invoke`, `transformCallback`,
// `unregisterCallback`, `convertFileSrc`, `metadata`) and which an interface without the library calls itself, and
// `window.__TAURI_EVENT_PLUGIN_INTERNALS__`, which the library calls to stop listening to an event.
// Each command becomes a word of the contract again, through the table `window.TAURI_COMMANDES` that the test sets ({command:
// {objet} or {action}}, drawn from fiche.commande): an object's command reads it, any other runs the action. A command the
// contract doesn't know is sent under its own name, and the test sees it as outside the contract. Listening to an object's event
// (its name is the object's command) means watching it: the event arrives on each change, as the core emits it, never on
// listening. An error rejects the promise with its code, like the `Err` of a Tauri command.
(() => {
  const C = window.TAURI_COMMANDES || {};
  let num = 0, rappel = 0, ecoute = 0;
  const rappels = new Map(), attentes = new Map(), suivis = new Map(), ecoutes = new Map();
  const envoyer = (m) => window.webkit.messageHandlers[window.LIEN_NOM || "mac"].postMessage(m);
  const demander = (m) => new Promise((oui, non) => { const n = ++num; attentes.set(n, { oui, non }); envoyer({ ...m, num: n }); });
  const evenement = {
    listen({ event, handler }) {
      const id = ++ecoute, objet = C[event]?.objet;
      ecoutes.set(id, { event, handler });
      if (objet !== undefined) { const n = ++num; suivis.set(n, { id, premiere: true }); ecoutes.get(id).num = n; envoyer({ geste: "suivre", objet, params: {}, num: n }); }
      return Promise.resolve(id);
    },
    unlisten({ eventId }) {
      const e = ecoutes.get(eventId);
      if (e) { ecoutes.delete(eventId); if (e.num !== undefined) { suivis.delete(e.num); envoyer({ geste: "oublier", num: e.num }); } }
      return Promise.resolve(null);
    },
    // An event emitted by the page itself: it comes back to its own listeners, without going through the core.
    emit({ event, payload }) {
      for (const [id, e] of ecoutes) if (e.event === event) window.__TAURI_INTERNALS__.runCallback(e.handler, { event, id, payload });
      return Promise.resolve(null);
    },
  };
  // Tauri's plugins (`plugin:<name>|<command>`) are not the app's core but the system: the page answers them itself, doing
  // nothing, like a hidden window that doesn't move. Their names are kept in `window.TAURI_SYSTEME`, for the test.
  const vue = () => ({ width: Math.round(innerWidth * devicePixelRatio), height: Math.round(innerHeight * devicePixelRatio) });
  const SYSTEME = {
    "window|scale_factor": () => devicePixelRatio,
    "window|inner_size": vue, "window|outer_size": vue,
    "window|inner_position": () => ({ x: 0, y: 0 }), "window|outer_position": () => ({ x: 0, y: 0 }),
    "window|is_visible": () => true, "window|is_focused": () => true, "window|is_enabled": () => true,
    "window|is_decorated": () => true, "window|is_resizable": () => true, "window|is_closable": () => true,
    "window|is_maximizable": () => true, "window|is_minimizable": () => true,
    "window|title": () => document.title,
    "window|theme": () => (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"),
    // The windows and views the page can look up (getAllWindows, getByLabel): its own only.
    "window|get_all_windows": () => ["main"],
    "webview|get_all_webviews": () => [{ windowLabel: "main", label: "main" }],
    "app|name": () => document.title, "app|version": () => "0.0.0", "app|tauri_version": () => "2.0.0",
  };
  const systeme = (window.TAURI_SYSTEME = []);
  const repondre = (nom, args) => {
    if (!systeme.includes(nom)) systeme.push(nom);
    const f = SYSTEME[nom];
    // What the table doesn't know: “no” to a question (is_maximized, is_fullscreen…), nothing to a request.
    return Promise.resolve(f ? f(args) : /\|is_/.test(nom) ? false : null);
  };
  window.__TAURI_INTERNALS__ = {
    metadata: { currentWindow: { label: "main" }, currentWebview: { windowLabel: "main", label: "main" } },
    plugins: {},
    callbacks: rappels,
    transformCallback(f, once = false) {
      const id = ++rappel;
      rappels.set(id, (d) => { if (once) rappels.delete(id); return f && f(d); });
      return id;
    },
    unregisterCallback(id) { rappels.delete(id); },
    runCallback(id, d) { rappels.get(id)?.(d); },
    convertFileSrc(chemin, protocole = "asset") { return `${protocole}://localhost/${encodeURIComponent(chemin)}`; },
    invoke(cmd, args = {}) {
      const plugin = /^plugin:event\|(.+)$/.exec(cmd);
      if (plugin) return evenement[plugin[1]] ? evenement[plugin[1]](args || {}) : Promise.resolve(null);
      const autre = /^plugin:(.+)$/.exec(cmd);
      if (autre) return repondre(autre[1], args || {});
      const c = C[cmd];
      if (c?.objet !== undefined) return demander({ geste: "lire", objet: c.objet, params: args || {} });
      return demander({ geste: "faire", action: c?.action ?? cmd, args: args || {} });
    },
  };
  // As in Tauri: the removed listener takes its callback with it, not one that would carry the same number.
  window.__TAURI_EVENT_PLUGIN_INTERNALS__ = { unregisterListener(event, id) { const e = ecoutes.get(id); if (e) rappels.delete(e.handler); } };
  window.LIEN = {
    entrant: (m) => m,
    rendre(r) {
      const s = suivis.get(r.num);
      if (s) {
        // The first reply is the value at the moment of listening: Tauri doesn't send it.
        if (s.premiere) { s.premiere = false; return; }
        const e = ecoutes.get(s.id);
        if (e && !r.erreur) window.__TAURI_INTERNALS__.runCallback(e.handler, { event: e.event, id: s.id, payload: r.valeur });
        return;
      }
      const a = attentes.get(r.num);
      if (!a) return;
      attentes.delete(r.num);
      r.erreur ? a.non(r.erreur.code) : a.oui(r.valeur);
    },
  };
})();
