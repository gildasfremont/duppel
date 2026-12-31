// Le lien d'une app faite avec Tauri, posé par la méthode quand sa fiche dit `"tauri"`. Dans l'essai, la page n'a pas Tauri : ce
// fichier pose `window.__TAURI_INTERNALS__`, ce qu'appelle la bibliothèque @tauri-apps/api (2.x : `invoke`, `transformCallback`,
// `unregisterCallback`, `convertFileSrc`, `metadata`) et ce qu'une interface sans bibliothèque appelle elle-même, et
// `window.__TAURI_EVENT_PLUGIN_INTERNALS__`, que la bibliothèque appelle pour ne plus écouter un événement.
// Chaque commande redevient un mot du contrat, par la table `window.TAURI_COMMANDES` que pose l'essai ({commande: {objet} ou
// {action}}, tirée de fiche.commande) : une commande d'objet le lit, une autre fait l'action. Une commande que le contrat ne connaît
// pas part sous son nom, et l'essai la voit hors contrat. Écouter l'événement d'un objet (son nom est la commande de l'objet), c'est le
// suivre : l'événement arrive à chaque changement, comme le cœur l'émet, jamais à l'écoute. Un refus rejette la promesse avec son
// code, comme le `Err` d'une commande Tauri.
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
    // Un événement émis par la page elle-même : il revient à ses propres écoutes, sans passer par le cœur.
    emit({ event, payload }) {
      for (const [id, e] of ecoutes) if (e.event === event) window.__TAURI_INTERNALS__.runCallback(e.handler, { event, id, payload });
      return Promise.resolve(null);
    },
  };
  // Les extensions de Tauri (`plugin:<nom>|<commande>`) ne sont pas le cœur de l'app, mais le système : la page leur répond elle-même,
  // sans rien faire, comme une fenêtre cachée qui ne bouge pas. Leurs noms se gardent dans `window.TAURI_SYSTEME`, pour l'essai.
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
    // Les fenêtres et les vues que la page peut chercher (getAllWindows, getByLabel) : la sienne seule.
    "window|get_all_windows": () => ["main"],
    "webview|get_all_webviews": () => [{ windowLabel: "main", label: "main" }],
    "app|name": () => document.title, "app|version": () => "0.0.0", "app|tauri_version": () => "2.0.0",
  };
  const systeme = (window.TAURI_SYSTEME = []);
  const repondre = (nom, args) => {
    if (!systeme.includes(nom)) systeme.push(nom);
    const f = SYSTEME[nom];
    // Ce que la table ne connaît pas : « non » à une question (is_maximized, is_fullscreen…), rien à une demande.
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
  // Comme chez Tauri : l'écoute oubliée emporte son rappel, pas celui qui porterait le même numéro.
  window.__TAURI_EVENT_PLUGIN_INTERNALS__ = { unregisterListener(event, id) { const e = ecoutes.get(id); if (e) rappels.delete(e.handler); } };
  window.LIEN = {
    entrant: (m) => m,
    rendre(r) {
      const s = suivis.get(r.num);
      if (s) {
        // La première réponse est la valeur au moment d'écouter : Tauri ne l'envoie pas.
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
