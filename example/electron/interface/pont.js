// The interface's single passage to the app, when the app is built with Electron. The same functions for the interface (lire,
// faire, suivre): only the transport differs from example/interface/pont.js. One channel per object and per action, named after
// it; an object that changes arrives on the channel named after it. `window.core` is what preload.js provides.
window.pont = (() => {
  // Electron wraps an error's message: "Error invoking remote method 'task.open': Error: not-found".
  const code = (e) => String(e?.message ?? e).replace(/^Error invoking remote method '[^']*': (Error: )?/, "");
  const request = (name, args = {}) => window.core.request(name, args).catch((e) => { throw { code: code(e) }; });
  return {
    lire: request,
    faire: request,
    /// `onValue(value)` right away, then on every change. Returns a way to stop watching.
    suivre(object, onValue, params = {}) {
      let done = false;
      const stop = window.core.listen(object, (v) => { if (!done) onValue(v); });
      request(object, params).then((v) => { if (!done) onValue(v); });
      return () => { done = true; stop(); };
    },
  };
})();
