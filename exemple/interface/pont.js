// Le seul passage de l'interface vers l'application : lire un objet, le suivre, faire une action. Rien d'autre ne sort d'ici.
window.pont = (() => {
  let num = 0;
  const attentes = new Map(), suivis = new Map();
  const envoyer = (m) => window.webkit.messageHandlers.mac.postMessage(m);
  const demander = (m) => new Promise((oui, non) => { attentes.set(++num, { oui, non }); envoyer({ ...m, num }); });
  return {
    lire: (objet, params = {}) => demander({ geste: "lire", objet, params }),
    faire: (action, args = {}) => demander({ geste: "faire", action, args }),
    /// `quand(valeur)` tout de suite, puis à chaque changement. Rend de quoi ne plus suivre.
    suivre(objet, quand, params = {}) {
      const n = ++num;
      suivis.set(n, quand);
      envoyer({ geste: "suivre", objet, params, num: n });
      return () => { suivis.delete(n); envoyer({ geste: "oublier", num: n }); };
    },
    recevoir(r) {
      if (suivis.has(r.num)) { if (!r.erreur) suivis.get(r.num)(r.valeur); return; }
      const a = attentes.get(r.num);
      if (!a) return;
      attentes.delete(r.num);
      if (r.erreur) a.non(r.erreur); else a.oui(r.valeur);
    },
  };
})();
