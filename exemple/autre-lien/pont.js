// Le pont d'une app qui avait déjà le sien : un autre nom (« taches »), une autre forme de messages, une autre fonction pour les
// réponses. Mêmes fonctions pour l'interface (lire, faire, suivre) : seul le transport diffère de exemple/interface/pont.js.
window.pont = (() => {
  let id = 0;
  const attentes = new Map(), suivis = new Map();
  const envoyer = (m) => window.webkit.messageHandlers.taches.postMessage(m);
  const demander = (m) => new Promise((oui, non) => { attentes.set(++id, { oui, non }); envoyer({ ...m, id }); });
  window.depuisLeCoeur = ({ id: n, ok, result, reason }) => {
    if (suivis.has(n)) { if (ok) suivis.get(n)(result); return; }
    const a = attentes.get(n);
    if (!a) return;
    attentes.delete(n);
    if (ok) a.oui(result); else a.non({ code: reason });
  };
  return {
    lire: (objet, params = {}) => demander({ type: "get", name: objet, data: params }),
    faire: (action, args = {}) => demander({ type: "do", name: action, data: args }),
    suivre(objet, quand, params = {}) {
      const n = ++id;
      suivis.set(n, quand);
      envoyer({ type: "watch", name: objet, data: params, id: n });
      return () => { suivis.delete(n); envoyer({ type: "unwatch", id: n }); };
    },
  };
})();
