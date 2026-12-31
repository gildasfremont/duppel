// The interface's single passage to the app, when the app is built with Tauri. The same functions for the interface (lire, faire,
// suivre): only the transport differs from example/interface/pont.js. One command per object and per action; an object that changes
// arrives in an event named after it. `__TAURI_INTERNALS__` is what the @tauri-apps/api library calls.
window.pont = (() => {
  const T = window.__TAURI_INTERNALS__;
  // "task.openDetached" is the command task_open_detached.
  const command = (name) => name.replace(/\./g, "_").replace(/[A-Z]/g, (c) => "_" + c.toLowerCase());
  const ask = (name, args = {}) => T.invoke(command(name), args).catch((code) => { throw { code }; });
  return {
    lire: ask,
    faire: ask,
    /// `onValue(value)` right away, then on every change. Returns a way to stop watching.
    suivre(object, onValue, params = {}) {
      const event = command(object);
      let done = false;
      const listening = T.invoke("plugin:event|listen", { event, target: { kind: "Any" }, handler: T.transformCallback((e) => { if (!done) onValue(e.payload); }) });
      listening.then(() => ask(object, params)).then((v) => { if (!done) onValue(v); });
      return () => { done = true; listening.then((eventId) => T.invoke("plugin:event|unlisten", { event, eventId })); };
    },
  };
})();
