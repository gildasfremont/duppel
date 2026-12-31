// Ce que la page reçoit de l'app : demander sur un canal, écouter un canal. Rien d'autre de Node ni d'Electron ne lui parvient.
const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("coeur", {
  demander: (canal, args) => ipcRenderer.invoke(canal, args),
  /// Rend de quoi ne plus écouter.
  ecouter(canal, quand) {
    const f = (_, v) => quand(v);
    ipcRenderer.on(canal, f);
    return () => ipcRenderer.removeListener(canal, f);
  },
});
