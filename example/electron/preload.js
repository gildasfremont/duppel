// What the page gets from the app: request on a channel, listen to a channel. Nothing else from Node or Electron reaches it.
const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("core", {
  request: (channel, args) => ipcRenderer.invoke(channel, args),
  /// Returns a way to stop listening.
  listen(channel, onValue) {
    const f = (_, v) => onValue(v);
    ipcRenderer.on(channel, f);
    return () => ipcRenderer.removeListener(channel, f);
  },
});
