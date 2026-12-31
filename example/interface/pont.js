// The interface's single passage to the app: read an object, watch it, run an action. Nothing else leaves from here.
window.pont = (() => {
  let num = 0;
  const pending = new Map(), watched = new Map();
  const send = (m) => window.webkit.messageHandlers.mac.postMessage(m);
  const ask = (m) => new Promise((resolve, reject) => { pending.set(++num, { resolve, reject }); send({ ...m, num }); });
  return {
    lire: (objet, params = {}) => ask({ geste: "lire", objet, params }),
    faire: (action, args = {}) => ask({ geste: "faire", action, args }),
    /// `onValue(value)` right away, then on every change. Returns a way to stop watching.
    suivre(objet, onValue, params = {}) {
      const n = ++num;
      watched.set(n, onValue);
      send({ geste: "suivre", objet, params, num: n });
      return () => { watched.delete(n); send({ geste: "oublier", num: n }); };
    },
    recevoir(r) {
      if (watched.has(r.num)) { if (!r.erreur) watched.get(r.num)(r.valeur); return; }
      const a = pending.get(r.num);
      if (!a) return;
      pending.delete(r.num);
      if (r.erreur) a.reject(r.erreur); else a.resolve(r.valeur);
    },
  };
})();
