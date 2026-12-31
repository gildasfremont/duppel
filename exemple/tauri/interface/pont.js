// Le seul passage de l'interface vers l'application, quand l'application est faite avec Tauri. Mêmes fonctions pour l'interface (lire,
// faire, suivre) : seul le transport diffère de exemple/interface/pont.js. Une commande par objet et par action ; un objet qui change
// arrive par un événement à son nom. `__TAURI_INTERNALS__` est ce qu'appelle la bibliothèque @tauri-apps/api.
window.pont = (() => {
  const T = window.__TAURI_INTERNALS__;
  // « tache.ouvrirAPart » est la commande tache_ouvrir_a_part.
  const commande = (nom) => nom.replace(/\./g, "_").replace(/[A-Z]/g, (c) => "_" + c.toLowerCase());
  const demander = (nom, args = {}) => T.invoke(commande(nom), args).catch((code) => { throw { code }; });
  return {
    lire: demander,
    faire: demander,
    /// `quand(valeur)` tout de suite, puis à chaque changement. Rend de quoi ne plus suivre.
    suivre(objet, quand, params = {}) {
      const event = commande(objet);
      let fini = false;
      const ecoute = T.invoke("plugin:event|listen", { event, target: { kind: "Any" }, handler: T.transformCallback((e) => { if (!fini) quand(e.payload); }) });
      ecoute.then(() => demander(objet, params)).then((v) => { if (!fini) quand(v); });
      return () => { fini = true; ecoute.then((eventId) => T.invoke("plugin:event|unlisten", { event, eventId })); };
    },
  };
})();
