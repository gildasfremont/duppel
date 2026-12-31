// The bridge of an app that already had its own: another name ("tasks"), another message shape, another function for the replies.
// The same functions for the interface (lire, faire, suivre): only the transport differs from example/interface/pont.js.
window.pont = (() => {
  let id = 0;
  const pending = new Map(), watched = new Map();
  const send = (m) => window.webkit.messageHandlers.tasks.postMessage(m);
  const ask = (m) => new Promise((resolve, reject) => { pending.set(++id, { resolve, reject }); send({ ...m, id }); });
  window.fromCore = ({ id: n, ok, result, reason }) => {
    if (watched.has(n)) { if (ok) watched.get(n)(result); return; }
    const a = pending.get(n);
    if (!a) return;
    pending.delete(n);
    if (ok) a.resolve(result); else a.reject({ code: reason });
  };
  return {
    lire: (object, params = {}) => ask({ type: "get", name: object, data: params }),
    faire: (action, args = {}) => ask({ type: "do", name: action, data: args }),
    suivre(object, onValue, params = {}) {
      const n = ++id;
      watched.set(n, onValue);
      send({ type: "watch", name: object, data: params, id: n });
      return () => { watched.delete(n); send({ type: "unwatch", id: n }); };
    },
  };
})();
