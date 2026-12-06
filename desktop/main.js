const { app, BrowserWindow, shell, ipcMain, Menu, dialog } = require("electron");
const path = require("path");
const fs = require("fs");

const CONFIG_PATH = path.join(app.getPath("userData"), "aethel-config.json");

function loadConfig() {
  try {
    if (fs.existsSync(CONFIG_PATH)) {
      return JSON.parse(fs.readFileSync(CONFIG_PATH, "utf8"));
    }
  } catch (e) {}
  return { serverUrl: process.env.AETHEL_SERVER_URL || "", localRootDir: "" };
}

function saveConfig(cfg) {
  try {
    const merged = Object.assign(loadConfig(), cfg || {});
    fs.writeFileSync(CONFIG_PATH, JSON.stringify(merged, null, 2), "utf8");
  } catch (e) {}
}

function getDefaultLocalRoot() {
  try {
    const docs = app.getPath("documents");
    if (docs) return path.join(docs, "AethelStudio");
  } catch (e) {}
  return path.join(app.getPath("userData"), "AethelStudio");
}

function getLocalRootDir() {
  const cfg = loadConfig();
  const root = (cfg.localRootDir && typeof cfg.localRootDir === "string") ? cfg.localRootDir : getDefaultLocalRoot();
  fs.mkdirSync(path.join(root, "projects", "default"), { recursive: true });
  fs.mkdirSync(path.join(root, "saved_media"), { recursive: true });
  return root;
}

function sanitizeProjectName(name) {
  const raw = String(name || "").trim().replace(/\\/g, "/").split("/").pop().trim();
  const cleaned = raw.replace(/[^a-zA-Z0-9._-]+/g, "-").replace(/^[.-]+|[.-]+$/g, "");
  if (!cleaned || cleaned === "." || cleaned === "..") return "default";
  return cleaned.slice(0, 60);
}

function sanitizeRelPath(relPath) {
  let raw = String(relPath || "").trim().replace(/^["']|["']$/g, "").replace(/\\/g, "/");
  raw = raw.replace(/^(\.\/)+/, "").replace(/^\/+/, "");
  if (!raw || raw.length > 240) return "";
  const segs = raw.split("/");
  if (segs.some(s => !s || s === "." || s === "..")) return "";
  return segs.join("/");
}

function safeJoin(baseDir, ...parts) {
  const resolvedBase = path.resolve(baseDir);
  const resolvedTarget = path.resolve(baseDir, ...parts);
  if (resolvedTarget !== resolvedBase && !resolvedTarget.startsWith(resolvedBase + path.sep)) {
    throw new Error("Path traversal blocked.");
  }
  return resolvedTarget;
}

function walkProjectFiles(dirPath, baseDir, outMap, stateCounter) {
  if (!fs.existsSync(dirPath)) return;
  const entries = fs.readdirSync(dirPath, { withFileTypes: true });
  for (const ent of entries) {
    if (stateCounter.files >= 150) break;
    if (ent.name === ".git" || ent.name === "node_modules" || ent.name === "__pycache__") continue;
    const full = path.join(dirPath, ent.name);
    if (ent.isDirectory()) {
      walkProjectFiles(full, baseDir, outMap, stateCounter);
    } else if (ent.isFile()) {
      const stat = fs.statSync(full);
      if (stat.size > 450 * 1024 || stateCounter.bytes + stat.size > 4 * 1024 * 1024) continue;
      const rel = path.relative(baseDir, full).replace(/\\/g, "/");
      try {
        outMap[rel] = fs.readFileSync(full, "utf8");
        stateCounter.files += 1;
        stateCounter.bytes += stat.size;
      } catch (e) {}
    }
  }
}

const MEDIA_INDEX_FILE = "index.json";
function loadMediaIndex(rootDir) {
  const idxPath = path.join(rootDir, "saved_media", MEDIA_INDEX_FILE);
  try {
    if (fs.existsSync(idxPath)) {
      const parsed = JSON.parse(fs.readFileSync(idxPath, "utf8"));
      if (parsed && typeof parsed === "object") return parsed;
    }
  } catch (e) {}
  return {};
}
function saveMediaIndex(rootDir, idxObj) {
  const idxPath = path.join(rootDir, "saved_media", MEDIA_INDEX_FILE);
  fs.writeFileSync(idxPath, JSON.stringify(idxObj || {}, null, 2), "utf8");
}

function createWindow() {
  const win = new BrowserWindow({
    width: 1360,
    height: 880,
    minWidth: 920,
    minHeight: 620,
    backgroundColor: "#0b0c0e",
    title: "Aethel Studio",
    autoHideMenuBar: true,
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, "preload.js")
    }
  });

  win.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("http://") || url.startsWith("https://")) {
      shell.openExternal(url);
    }
    return { action: "deny" };
  });

  const cfg = loadConfig();
  if (cfg.serverUrl && /^https?:\/\//i.test(cfg.serverUrl)) {
    win.loadURL(cfg.serverUrl);
  } else {
    win.loadFile(path.join(__dirname, "connect.html"));
  }

  const menu = Menu.buildFromTemplate([
    {
      label: "Aethel",
      submenu: [
        {
          label: "Open AethelStudio Folder",
          click: () => shell.openPath(getLocalRootDir())
        },
        {
          label: "Change Server URL",
          click: () => win.loadFile(path.join(__dirname, "connect.html"))
        },
        { role: "reload" },
        { role: "toggleDevTools" },
        { type: "separator" },
        { role: "quit" }
      ]
    },
    { role: "editMenu" },
    { role: "viewMenu" }
  ]);
  Menu.setApplicationMenu(menu);

  ipcMain.handle("aethel:get-url", () => loadConfig().serverUrl || "");
  ipcMain.handle("aethel:set-url", (_, url) => {
    const clean = String(url || "").trim().replace(/\/+$/, "");
    if (!/^https?:\/\//i.test(clean)) return { ok: false, error: "Include http:// or https://" };
    saveConfig({ serverUrl: clean });
    win.loadURL(clean);
    return { ok: true };
  });

  ipcMain.handle("aethel:fs-get-info", () => {
    const root = getLocalRootDir();
    return { ok: true, rootDir: root, backend: "electron" };
  });

  ipcMain.handle("aethel:fs-choose-root", async () => {
    const res = await dialog.showOpenDialog(win, {
      title: "Select AethelStudio Device App Folder",
      defaultPath: getLocalRootDir(),
      properties: ["openDirectory", "createDirectory"]
    });
    if (res.canceled || !res.filePaths || !res.filePaths[0]) {
      return { ok: false, canceled: true };
    }
    const chosen = path.join(res.filePaths[0], "AethelStudio");
    saveConfig({ localRootDir: chosen });
    getLocalRootDir();
    return { ok: true, rootDir: chosen };
  });

  ipcMain.handle("aethel:fs-open-root", () => {
    const root = getLocalRootDir();
    shell.openPath(root);
    return { ok: true, rootDir: root };
  });

  ipcMain.handle("aethel:fs-list-projects", () => {
    const root = getLocalRootDir();
    const pDir = path.join(root, "projects");
    const items = fs.readdirSync(pDir, { withFileTypes: true })
      .filter(d => d.isDirectory())
      .map(d => d.name)
      .sort();
    if (!items.includes("default")) {
      fs.mkdirSync(path.join(pDir, "default"), { recursive: true });
      items.unshift("default");
    }
    return { ok: true, projects: items };
  });

  ipcMain.handle("aethel:fs-create-project", (_, name) => {
    const root = getLocalRootDir();
    const pname = sanitizeProjectName(name);
    const target = safeJoin(path.join(root, "projects"), pname);
    fs.mkdirSync(target, { recursive: true });
    return { ok: true, project: pname };
  });

  ipcMain.handle("aethel:fs-delete-project", (_, name) => {
    const root = getLocalRootDir();
    const pname = sanitizeProjectName(name);
    if (pname === "default") return { ok: false, error: "Cannot delete default project." };
    const target = safeJoin(path.join(root, "projects"), pname);
    fs.rmSync(target, { recursive: true, force: true });
    return { ok: true };
  });

  ipcMain.handle("aethel:fs-read-project", (_, name) => {
    const root = getLocalRootDir();
    const pname = sanitizeProjectName(name);
    const target = safeJoin(path.join(root, "projects"), pname);
    fs.mkdirSync(target, { recursive: true });
    const outMap = {};
    walkProjectFiles(target, target, outMap, { files: 0, bytes: 0 });
    return { ok: true, project: pname, files: outMap };
  });

  ipcMain.handle("aethel:fs-write-file", (_, proj, relPath, content) => {
    const root = getLocalRootDir();
    const pname = sanitizeProjectName(proj);
    const rel = sanitizeRelPath(relPath);
    if (!rel) return { ok: false, error: "Invalid file path." };
    const projDir = safeJoin(path.join(root, "projects"), pname);
    const target = safeJoin(projDir, rel);
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, String(content ?? ""), "utf8");
    return { ok: true, path: rel };
  });

  ipcMain.handle("aethel:fs-delete-file", (_, proj, relPath) => {
    const root = getLocalRootDir();
    const pname = sanitizeProjectName(proj);
    const rel = sanitizeRelPath(relPath);
    if (!rel) return { ok: false, error: "Invalid file path." };
    const projDir = safeJoin(path.join(root, "projects"), pname);
    const target = safeJoin(projDir, rel);
    if (fs.existsSync(target)) fs.unlinkSync(target);
    return { ok: true };
  });

  ipcMain.handle("aethel:fs-mkdir", (_, proj, relDir) => {
    const root = getLocalRootDir();
    const pname = sanitizeProjectName(proj);
    const rel = sanitizeRelPath(relDir);
    if (!rel) return { ok: false, error: "Invalid directory path." };
    const projDir = safeJoin(path.join(root, "projects"), pname);
    const target = safeJoin(projDir, rel);
    fs.mkdirSync(target, { recursive: true });
    return { ok: true, path: rel };
  });

  ipcMain.handle("aethel:fs-save-media", (_, relayId, meta, base64Data) => {
    const root = getLocalRootDir();
    const cleanId = sanitizeProjectName(relayId || ("rly_" + Date.now()));
    const safeName = sanitizeRelPath((meta && meta.filename) || "").split("/").pop() || `${cleanId}.bin`;
    const storedFileName = `${cleanId}_${safeName.replace(/[^a-zA-Z0-9._-]+/g, "_")}`.slice(0, 120);
    const mediaDir = path.join(root, "saved_media");
    const target = safeJoin(mediaDir, storedFileName);
    const buf = Buffer.from(String(base64Data || ""), "base64");
    fs.writeFileSync(target, buf);
    const idx = loadMediaIndex(root);
    idx[cleanId] = {
      relay_id: cleanId,
      title: (meta && meta.title) || safeName,
      filename: safeName,
      stored_file: storedFileName,
      kind: (meta && meta.kind) || "file",
      mime: (meta && meta.mime) || "application/octet-stream",
      size_bytes: buf.length,
      url: (meta && meta.url) || "",
      saved_at: new Date().toISOString()
    };
    saveMediaIndex(root, idx);
    return { ok: true, record: idx[cleanId] };
  });

  ipcMain.handle("aethel:fs-list-media", () => {
    const root = getLocalRootDir();
    const idx = loadMediaIndex(root);
    return { ok: true, items: Object.values(idx) };
  });

  ipcMain.handle("aethel:fs-read-media", (_, relayId) => {
    const root = getLocalRootDir();
    const cleanId = sanitizeProjectName(relayId);
    const idx = loadMediaIndex(root);
    const rec = idx[cleanId];
    if (!rec || !rec.stored_file) return { ok: false, error: "Not found" };
    const target = safeJoin(path.join(root, "saved_media"), rec.stored_file);
    if (!fs.existsSync(target)) return { ok: false, error: "File missing on disk" };
    const b64 = fs.readFileSync(target).toString("base64");
    return { ok: true, record: rec, base64: b64 };
  });

  ipcMain.handle("aethel:fs-delete-media", (_, relayId) => {
    const root = getLocalRootDir();
    const cleanId = sanitizeProjectName(relayId);
    const idx = loadMediaIndex(root);
    const rec = idx[cleanId];
    if (rec && rec.stored_file) {
      try {
        const target = safeJoin(path.join(root, "saved_media"), rec.stored_file);
        if (fs.existsSync(target)) fs.unlinkSync(target);
      } catch (e) {}
    }
    delete idx[cleanId];
    saveMediaIndex(root, idx);
    return { ok: true };
  });
}

app.whenReady().then(createWindow);
app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});
