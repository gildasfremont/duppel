// Le seul passage de l'interface vers l'application, quand l'application est faite avec Electron. Mêmes fonctions pour l'interface
// (lire, faire, suivre) : seul le transport diffère de exemple/interface/pont.js. Un canal par objet et par action, à son nom ; un
// objet qui change arrive sur le canal à son nom. `window.coeur` est ce que donne preload.js.
window.pont = (() => {
  // Electron enrobe le message d'un refus : « Error invoking remote method 'tache.ouvrir': Error: introuvable ».
  const code = (e) => String(e?.message ?? e).replace(/^Error invoking remote method '[^']*': (Error: )?/, "");
  const demander = (nom, args = {}) => window.coeur.demander(nom, args).catch((e) => { throw { code: code(e) }; });
  return {
    lire: demander,
    faire: demander,
    /// `quand(valeur)` tout de suite, puis à chaque changement. Rend de quoi ne plus suivre.
    suivre(objet, quand, params = {}) {
      let fini = false;
      const fin = window.coeur.ecouter(objet, (v) => { if (!fini) quand(v); });
      demander(objet, params).then((v) => { if (!fini) quand(v); });
      return () => { fini = true; fin(); };
    },
  };
})();
