// Le lien d'une app faite avec Electron, sans traduction écrite à la main : le preload de l'app se joue tel quel dans la page, avec
// ce qu'il prend (preload.py le rassemble, en modules ou en CommonJS), et ce qu'il demande à `electron` (contextBridge, ipcRenderer)
// parle au faux Mac. La fiche dit `"electron": true`, ou la
// table des noms qui ne sont pas ceux du contrat, et `preload` si le fichier ne s'appelle pas preload.js.
// Comme Electron : `invoke(canal, …)` rend une promesse, qu'un refus rejette d'une erreur « Error invoking remote method '<canal>':
// Error: <code> » ; `on(canal, f)` reçoit f(événement, valeur) à chaque changement de l'objet à ce nom, jamais à l'inscription.
// Posé par interface.py devant le preload : `window.LIEN_CANAUX`, {canal: {objet} ou {action}, et `args` : les noms des arguments
// d'un canal qui les prend un par un}, tiré du contrat et de la fiche ; `window.LIEN_HORS`, les canaux d'une bibliothèque (`horsCoeur`
// de la fiche), qui ne partent pas : `invoke` y rend null.
(() => {
  const canaux = window.LIEN_CANAUX || {}, hors = new Set(window.LIEN_HORS || []);
  // Le faux Mac se pose après le preload : ce qui part avant lui attend son arrivée.
  const enAttente = [];
  const vider = () => { if (!window.webkit) return setTimeout(vider); for (const m of enAttente.splice(0)) envoyer(m); };
  const envoyer = (m) => { if (!window.webkit) { if (enAttente.push(m) === 1) setTimeout(vider); return; } window.webkit.messageHandlers[window.LIEN_NOM || "mac"].postMessage(m); };
  let num = 0;
  const attentes = new Map(), suivis = new Map(), ecoutes = new Map();

  /// Ce qu'une page demande sur un canal, dans les mots de la méthode. Un canal hors du contrat part comme une action à son nom :
  /// R3 le relève.
  const message = (canal, a) => {
    const c = canaux[canal] || { action: canal };
    // Un canal aux arguments un par un : rendus aux noms du contrat ; sinon le premier, en un objet.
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
        // Un objet du contrat se suit ; la première réponse est sa valeur du moment, que le vrai cœur n'envoie pas.
        const objet = canaux[canal]?.objet;
        if (objet) { const n = ++num; suivis.set(n, { canal, premiere: true }); envoyer({ geste: "suivre", objet, params: {}, num: n }); }
      }
      ecoutes.get(canal).add(f);
      return ipcRenderer;
    },
    once(canal, f) { const g = (...a) => { ipcRenderer.removeListener(canal, g); f(...a); }; return ipcRenderer.on(canal, g); },
    removeListener(canal, f) { ecoutes.get(canal)?.delete(f); return ipcRenderer; },
    removeAllListeners(canal) { canal === undefined ? ecoutes.forEach((s) => s.clear()) : ecoutes.get(canal)?.clear(); return ipcRenderer; },
    // Sans réponse : un message parti, qui doit être au contrat comme les autres.
    send(canal, ...a) { if (!hors.has(canal)) envoyer({ ...message(canal, a), num: ++num }); },
    sendSync(canal) { throw new Error(`duppel : ipcRenderer.sendSync(« ${canal} ») n'est pas imité ; passer par invoke`); },
  };
  ipcRenderer.off = ipcRenderer.removeListener;
  ipcRenderer.addListener = ipcRenderer.on;

  const contextBridge = {
    // La page reçoit une copie gelée, comme à travers le pont d'Electron.
    exposeInMainWorld(cle, api) { Object.defineProperty(window, cle, { value: Object.freeze(api), enumerable: true }); },
  };
  const modules = { electron: { contextBridge, ipcRenderer, webFrame: { setZoomFactor() {}, getZoomFactor: () => 1 } } };
  window.LIEN_ELECTRON = {
    require(nom) {
      if (nom in modules) return modules[nom];
      throw new Error(`duppel : le preload demande « ${nom} » à LIEN_ELECTRON, qui n'imite que electron`);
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
