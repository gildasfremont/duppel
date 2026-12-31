// The bridge of an app whose messages are {action, num, …}: "lire", "suivre" and "oublier" are actions like any other, and an
// action's arguments go flat into the message. The same functions for the interface as example/interface/pont.js.
window.pont = (() => {
  let num = 0;
  const pending = new Map(), watched = new Map();
  const send = (m) => window.webkit.messageHandlers.mac.postMessage(m);
  const ask = (m) => new Promise((resolve, reject) => { pending.set(++num, { resolve, reject }); send({ ...m, num }); });
  return {
    lire: (objet, params = {}) => ask({ action: "lire", objet, params }),
    faire: (action, args = {}) => ask({ ...args, action }),
    suivre(objet, onValue, params = {}) {
      const n = ++num;
      watched.set(n, onValue);
      send({ action: "suivre", objet, params, num: n });
      return () => { watched.delete(n); send({ action: "oublier", num: n }); };
    },
    // Each reply also repeats the page being shown (`page`): this interface takes it from the `screen` object, and doesn't read it.
    recevoir(r) {
      if (watched.has(r.num)) { if (!r.erreur) watched.get(r.num)(r.valeur); return; }
      const a = pending.get(r.num);
      if (!a) return;
      pending.delete(r.num);
      if (r.erreur) a.reject(r.erreur); else a.resolve(r.valeur);
    },
  };
})();
