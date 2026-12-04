const { app, BrowserWindow, shell, ipcMain, Menu } = require("electron");
const path = require("path");
const fs = require("fs");

const CONFIG_PATH = path.join(app.getPath("userData"), "aethel-config.json");

function loadConfig() {
  try {
    if (fs.existsSync(CONFIG_PATH)) {
      return JSON.parse(fs.readFileSync(CONFIG_PATH, "utf8"));
    }
  } catch (e) {}
  return { serverUrl: process.env.AETHEL_SERVER_URL || "" };
}

function saveConfig(cfg) {
  try {
    fs.writeFileSync(CONFIG_PATH, JSON.stringify(cfg, null, 2), "utf8");
  } catch (e) {}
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
}

app.whenReady().then(createWindow);
app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});
