// The link for an app built with Electron, with no hand-written link adapter: the app's preload runs as is in the page, with
// what it imports (preload.py bundles it, as modules or CommonJS), and what it asks of `electron` (contextBridge, ipcRenderer)
// talks to the fake Mac. The manifest says `"electron": true`, or the
// table of names that differ from the contract's, and `preload` if the file isn't called preload.js.
// Like Electron: `invoke(channel, …)` returns a promise, which an error rejects with “Error invoking remote method '<channel>':
// Error: <code>”; `on(channel, f)` receives f(event, value) on each change of the object of that name, never on subscribing.
// Set by interface.py before the preload: `window.LIEN_CANAUX`, {channel: {objet} or {action}, and `args`: the argument names
// of a channel that takes them one by one}, drawn from the contract and the manifest; `window.LIEN_HORS`, a library's channels
// (`horsCoeur` in the manifest), which are not sent: `invoke` returns null for them.
(() => {
  const canaux = window.LIEN_CANAUX || {}, hors = new Set(window.LIEN_HORS || []);
  // The fake Mac is set up after the preload: what is sent before it waits for it to arrive.
  const enAttente = [];
  const vider = () => { if (!window.webkit) return setTimeout(vider); for (const m of enAttente.splice(0)) envoyer(m); };
  const envoyer = (m) => { if (!window.webkit) { if (enAttente.push(m) === 1) setTimeout(vider); return; } window.webkit.messageHandlers[window.LIEN_NOM || "mac"].postMessage(m); };
  let num = 0;
  const attentes = new Map(), suivis = new Map(), ecoutes = new Map();

  /// What a page asks on a channel, in the method's words. A channel outside the contract is sent as an action of that name:
  /// R3 reports it.
  const message = (canal, a) => {
    const c = canaux[canal] || { action: canal };
    // A channel with one-by-one arguments: mapped to the contract's names; otherwise the first, as an object.
    const args = c.args ? Object.fromEntries(c.args.map((k, i) => [k, a[i]]).filter(([, v]) => v !== undefined)) : a[0] ?? {};
    return c.objet ? { geste: "lire", objet: c.objet, params: args } : { geste: "faire", action: c.action, args };
  };
  const evenement = (canal) => ({ sender: ipcRenderer, senderId: 0, ports: [], channel: canal });

  const ipcRenderer = {
    invoke(canal, ...a) {
      if (hors.has(canal)) return Promise.resolve(null);
      const n = ++num;
      return new Promise((oui, non) => { attentes.set(n, { canal, oui, non }); envoyer({ ...message(canal, a), num: n }); });
    },
    on(canal, f) {
      if (!ecoutes.has(canal)) {
        ecoutes.set(canal, new Set());
        // An object of the contract is watched; the first reply is its current value, which the real core doesn't send.
        const objet = canaux[canal]?.objet;
        if (objet) { const n = ++num; suivis.set(n, { canal, premiere: true }); envoyer({ geste: "suivre", objet, params: {}, num: n }); }
      }
      ecoutes.get(canal).add(f);
      return ipcRenderer;
    },
    once(canal, f) { const g = (...a) => { ipcRenderer.removeListener(canal, g); f(...a); }; return ipcRenderer.on(canal, g); },
    removeListener(canal, f) { ecoutes.get(canal)?.delete(f); return ipcRenderer; },
    removeAllListeners(canal) { canal === undefined ? ecoutes.forEach((s) => s.clear()) : ecoutes.get(canal)?.clear(); return ipcRenderer; },
    // No reply: a message sent, which must be in the contract like the others.
    send(canal, ...a) { if (!hors.has(canal)) envoyer({ ...message(canal, a), num: ++num }); },
    sendSync(canal) { throw new Error(`duppel: ipcRenderer.sendSync(“${canal}”) is not imitated; use invoke`); },
  };
  ipcRenderer.off = ipcRenderer.removeListener;
  ipcRenderer.addListener = ipcRenderer.on;

  const contextBridge = {
    // The page receives a frozen copy, as through Electron's bridge.
    exposeInMainWorld(cle, api) { Object.defineProperty(window, cle, { value: Object.freeze(api), enumerable: true }); },
  };
  const modules = { electron: { contextBridge, ipcRenderer, webFrame: { setZoomFactor() {}, getZoomFactor: () => 1 } } };
  window.LIEN_ELECTRON = {
    require(nom) {
      if (nom in modules) return modules[nom];
      throw new Error(`duppel: the preload asks LIEN_ELECTRON for “${nom}”, which only imitates electron`);
    },
    process: { platform: "darwin", versions: { electron: "duppel" }, env: {}, argv: [] },
  };

  window.LIEN = {
    entrant: (m) => m,
    rendre(r) {
      const s = suivis.get(r.num);
      if (s) {
        if (s.premiere) { s.premiere = false; return; }
        if (!r.erreur) for (const f of [...(ecoutes.get(s.canal) || [])]) f(evenement(s.canal), r.valeur);
        return;
      }
      const a = attentes.get(r.num);
      if (!a) return;
      attentes.delete(r.num);
      r.erreur ? a.non(new Error(`Error invoking remote method '${a.canal}': Error: ${r.erreur.code}`)) : a.oui(r.valeur);
    },
  };
})();
