const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("aethelDesktop", {
  getUrl: () => ipcRenderer.invoke("aethel:get-url"),
  setUrl: (url) => ipcRenderer.invoke("aethel:set-url", url)
});
