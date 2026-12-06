const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("aethelDesktop", {
  getUrl: () => ipcRenderer.invoke("aethel:get-url"),
  setUrl: (url) => ipcRenderer.invoke("aethel:set-url", url),
  fs: {
    getInfo: () => ipcRenderer.invoke("aethel:fs-get-info"),
    chooseRoot: () => ipcRenderer.invoke("aethel:fs-choose-root"),
    openRoot: () => ipcRenderer.invoke("aethel:fs-open-root"),
    listProjects: () => ipcRenderer.invoke("aethel:fs-list-projects"),
    createProject: (name) => ipcRenderer.invoke("aethel:fs-create-project", name),
    deleteProject: (name) => ipcRenderer.invoke("aethel:fs-delete-project", name),
    readProject: (name) => ipcRenderer.invoke("aethel:fs-read-project", name),
    writeFile: (proj, relPath, content) => ipcRenderer.invoke("aethel:fs-write-file", proj, relPath, content),
    deleteFile: (proj, relPath) => ipcRenderer.invoke("aethel:fs-delete-file", proj, relPath),
    mkdir: (proj, relDir) => ipcRenderer.invoke("aethel:fs-mkdir", proj, relDir),
    saveMedia: (relayId, meta, base64Data) => ipcRenderer.invoke("aethel:fs-save-media", relayId, meta, base64Data),
    listMedia: () => ipcRenderer.invoke("aethel:fs-list-media"),
    readMedia: (relayId) => ipcRenderer.invoke("aethel:fs-read-media", relayId),
    deleteMedia: (relayId) => ipcRenderer.invoke("aethel:fs-delete-media", relayId)
  }
});
