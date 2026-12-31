// Le pont d'une app dont les messages sont {action, num, …} : « lire », « suivre » et « oublier » sont des actions comme les
// autres, et les arguments d'une action vont à plat dans le message. Mêmes fonctions pour l'interface que exemple/interface/pont.js.
window.pont = (() => {
  let num = 0;
  const attentes = new Map(), suivis = new Map();
  const envoyer = (m) => window.webkit.messageHandlers.mac.postMessage(m);
  const demander = (m) => new Promise((oui, non) => { attentes.set(++num, { oui, non }); envoyer({ ...m, num }); });
  return {
    lire: (objet, params = {}) => demander({ action: "lire", objet, params }),
    faire: (action, args = {}) => demander({ ...args, action }),
    suivre(objet, quand, params = {}) {
      const n = ++num;
      suivis.set(n, quand);
      envoyer({ action: "suivre", objet, params, num: n });
      return () => { suivis.delete(n); envoyer({ action: "oublier", num: n }); };
    },
    // Chaque réponse redit aussi la page qui se montre (`page`) : cette interface la tire de l'objet `ecran`, et ne la lit pas.
    recevoir(r) {
      if (suivis.has(r.num)) { if (!r.erreur) suivis.get(r.num)(r.valeur); return; }
      const a = attentes.get(r.num);
      if (!a) return;
      attentes.delete(r.num);
      if (r.erreur) a.non(r.erreur); else a.oui(r.valeur);
    },
  };
})();
