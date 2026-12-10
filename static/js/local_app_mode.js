// Aethel — App Mode: On-Device Private Folder (Electron / OPFS / IDB / FSAA),
// Zero-Storage Server Relay into Device RAM, Persistent Save, and Workspace Ctrl+F Search

(function (global) {
    "use strict";

    if (typeof STATE === "undefined") {
        global.STATE = {};
    }
    if (!STATE.ramMediaStore) STATE.ramMediaStore = {};
    if (!STATE._liveRelayIds) STATE._liveRelayIds = new Set();
    if (!STATE.astLocalSavedMedia) STATE.astLocalSavedMedia = {};
    if (!STATE.astLocalProjects) STATE.astLocalProjects = ["default"];
    if (!STATE.astLocalProject) {
        try {
            STATE.astLocalProject = localStorage.getItem("aethel_active_local_project") || "default";
        } catch (_) {
            STATE.astLocalProject = "default";
        }
    }

    const _escHtml = (s) => {
        if (typeof escapeHtml === "function") return escapeHtml(s);
        return String(s || "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    };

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

    function formatBytes(bytes) {
        const n = Number(bytes || 0);
        if (!n || n <= 0) return "";
        if (n < 1024) return `${n} B`;
        if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
        return `${(n / (1024 * 1024)).toFixed(2)} MB`;
    }

    function hashStringHex(str) {
        let h = 2166136261;
        const s = String(str || "");
        for (let i = 0; i < s.length; i++) {
            h ^= s.charCodeAt(i);
            h = Math.imul(h, 16777619);
        }
        return (h >>> 0).toString(16).padStart(8, "0");
    }

    function arrayBufferToBase64(buf) {
        const bytes = new Uint8Array(buf);
        const chunkSize = 0x8000;
        let binary = "";
        for (let i = 0; i < bytes.length; i += chunkSize) {
            binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunkSize));
        }
        return btoa(binary);
    }

    function base64ToBlob(b64, mime) {
        const bin = atob(b64);
        const len = bin.length;
        const arr = new Uint8Array(len);
        for (let i = 0; i < len; i++) arr[i] = bin.charCodeAt(i);
        return new Blob([arr], { type: mime || "application/octet-stream" });
    }

    /* ---------------- IndexedDB + OPFS Mirror ---------------- */
    const IDB_NAME = "AethelStudioLocalDB";
    const IDB_VER = 1;
    let _idbPromise = null;

    function openLocalIdb() {
        if (typeof indexedDB === "undefined") return Promise.resolve(null);
        if (_idbPromise) return _idbPromise;
        _idbPromise = new Promise((resolve) => {
            try {
                const req = indexedDB.open(IDB_NAME, IDB_VER);
                req.onupgradeneeded = (e) => {
                    const db = e.target.result;
                    if (!db.objectStoreNames.contains("projects")) db.createObjectStore("projects", { keyPath: "name" });
                    if (!db.objectStoreNames.contains("saved_media")) db.createObjectStore("saved_media", { keyPath: "relay_id" });
                    if (!db.objectStoreNames.contains("meta")) db.createObjectStore("meta", { keyPath: "key" });
                };
                req.onsuccess = () => resolve(req.result);
                req.onerror = () => resolve(null);
            } catch (_) {
                resolve(null);
            }
        });
        return _idbPromise;
    }

    async function idbGet(storeName, key) {
        const db = await openLocalIdb();
        if (!db) return null;
        return new Promise((resolve) => {
            try {
                const tx = db.transaction(storeName, "readonly");
                const req = tx.objectStore(storeName).get(key);
                req.onsuccess = () => resolve(req.result || null);
                req.onerror = () => resolve(null);
            } catch (_) { resolve(null); }
        });
    }

    async function idbGetAll(storeName) {
        const db = await openLocalIdb();
        if (!db) return [];
        return new Promise((resolve) => {
            try {
                const tx = db.transaction(storeName, "readonly");
                const req = tx.objectStore(storeName).getAll();
                req.onsuccess = () => resolve(Array.isArray(req.result) ? req.result : []);
                req.onerror = () => resolve([]);
            } catch (_) { resolve([]); }
        });
    }

    async function idbPut(storeName, obj) {
        const db = await openLocalIdb();
        if (!db) return false;
        return new Promise((resolve) => {
            try {
                const tx = db.transaction(storeName, "readwrite");
                tx.objectStore(storeName).put(obj);
                tx.oncomplete = () => resolve(true);
                tx.onerror = () => resolve(false);
            } catch (_) { resolve(false); }
        });
    }

    async function idbDelete(storeName, key) {
        const db = await openLocalIdb();
        if (!db) return false;
        return new Promise((resolve) => {
            try {
                const tx = db.transaction(storeName, "readwrite");
                tx.objectStore(storeName).delete(key);
                tx.oncomplete = () => resolve(true);
                tx.onerror = () => resolve(false);
            } catch (_) { resolve(false); }
        });
    }

    async function getOpfsAppDir() {
        try {
            if (typeof navigator === "undefined" || !navigator.storage || !navigator.storage.getDirectory) return null;
            const root = await navigator.storage.getDirectory();
            const appDir = await root.getDirectoryHandle("AethelStudio", { create: true });
            await appDir.getDirectoryHandle("projects", { create: true });
            await appDir.getDirectoryHandle("saved_media", { create: true });
            return appDir;
        } catch (_) {
            return null;
        }
    }

    async function ensureNestedDir(rootDirHandle, segs) {
        let cur = rootDirHandle;
        for (const s of segs) {
            if (!s) continue;
            cur = await cur.getDirectoryHandle(s, { create: true });
        }
        return cur;
    }

    async function writeFileToDirHandle(baseDirHandle, segs, fileName, data) {
        if (!baseDirHandle || !fileName) return;
        try {
            const parent = await ensureNestedDir(baseDirHandle, segs);
            const fh = await parent.getFileHandle(fileName, { create: true });
            const w = await fh.createWritable();
            await w.write(data);
            await w.close();
        } catch (_) {}
    }

    async function removeEntryFromDirHandle(baseDirHandle, segs, targetName, recursive = false) {
        if (!baseDirHandle || !targetName) return;
        try {
            let cur = baseDirHandle;
            for (const s of segs) {
                if (!s) continue;
                cur = await cur.getDirectoryHandle(s, { create: false });
            }
            await cur.removeEntry(targetName, { recursive });
        } catch (_) {}
    }

    /* ---------------- Unified AethelLocalFS Engine ---------------- */
    const _savedObjectUrls = {};
    let _electronInfo = null;
    let _fsaaRootHandle = null;
    let _opfsRootHandle = null;
    let _initPromise = null;
    let _remoteOpChain = Promise.resolve();

    const AethelLocalFS = {
        isNativeAppEnv() {
            try {
                if (global.aethelDesktop && global.aethelDesktop.fs) return true;
                if (global.Capacitor) return true;
                if (global.matchMedia && global.matchMedia("(display-mode: standalone)").matches) return true;
                if (global.navigator && global.navigator.standalone === true) return true;
            } catch (_) {}
            return false;
        },

        isElectron() {
            return Boolean(global.aethelDesktop && global.aethelDesktop.fs);
        },

        async init() {
            if (_initPromise) return _initPromise;
            _initPromise = (async () => {
                if (this.isElectron()) {
                    try {
                        _electronInfo = await global.aethelDesktop.fs.getInfo();
                    } catch (_) {}
                } else {
                    await openLocalIdb();
                    _opfsRootHandle = await getOpfsAppDir();
                    try {
                        if (typeof navigator !== "undefined" && navigator.storage && navigator.storage.persist) {
                            navigator.storage.persist().catch(() => {});
                        }
                    } catch (_) {}
                    const existingDefault = await idbGet("projects", "default");
                    if (!existingDefault) {
                        await idbPut("projects", { name: "default", files: {}, dirs: [], updated_at: Date.now() });
                    }
                }
                await this.listProjects();
                await this.listSavedMedia();
                return true;
            })();
            return _initPromise;
        },

        getBackendLabel() {
            if (this.isElectron() && _electronInfo && _electronInfo.rootDir) {
                return `Cihaz Klasörü: ${_electronInfo.rootDir}`;
            }
            if (_fsaaRootHandle) {
                return `Bağlı Klasör: ${_fsaaRootHandle.name}/AethelStudio`;
            }
            if (_opfsRootHandle) {
                return "Özel Uygulama Klasörü (OPFS + IndexedDB)";
            }
            return "Özel Uygulama Klasörü (Cihaz Depolama)";
        },

        canChooseOsFolder() {
            return this.isElectron() || (typeof global.showDirectoryPicker === "function");
        },

        async bindOrOpenOsFolder() {
            if (this.isElectron()) {
                return await global.aethelDesktop.fs.openRoot();
            }
            if (typeof global.showDirectoryPicker !== "function") {
                return { ok: false, error: "Bu tarayıcı doğrudan klasör seçimini desteklemiyor; dosyalar özel uygulama deposunda saklanır." };
            }
            try {
                const picked = await global.showDirectoryPicker({ mode: "readwrite" });
                const appDir = await picked.getDirectoryHandle("AethelStudio", { create: true });
                await appDir.getDirectoryHandle("projects", { create: true });
                await appDir.getDirectoryHandle("saved_media", { create: true });
                _fsaaRootHandle = appDir;
                // Sync current IDB projects & saved media into chosen folder
                const allProjs = await idbGetAll("projects");
                for (const p of allProjs) {
                    const fMap = p.files || {};
                    for (const [relPath, content] of Object.entries(fMap)) {
                        const segs = relPath.split("/");
                        const fname = segs.pop();
                        await writeFileToDirHandle(_fsaaRootHandle, ["projects", p.name, ...segs], fname, content);
                    }
                }
                const allMedia = await idbGetAll("saved_media");
                for (const m of allMedia) {
                    if (m && m.blob && m.stored_file) {
                        await writeFileToDirHandle(_fsaaRootHandle, ["saved_media"], m.stored_file, m.blob);
                    }
                }
                return { ok: true, name: picked.name };
            } catch (e) {
                return { ok: false, canceled: true };
            }
        },

        async changeElectronRootFolder() {
            if (!this.isElectron()) return { ok: false };
            const res = await global.aethelDesktop.fs.chooseRoot();
            if (res && res.ok && res.rootDir) {
                _electronInfo = { ok: true, rootDir: res.rootDir, backend: "electron" };
            }
            return res;
        },

        async listProjects() {
            let names = ["default"];
            if (this.isElectron()) {
                try {
                    const res = await global.aethelDesktop.fs.listProjects();
                    if (res && res.ok && Array.isArray(res.projects) && res.projects.length) {
                        names = res.projects;
                    }
                } catch (_) {}
            } else {
                const rows = await idbGetAll("projects");
                names = Array.from(new Set(["default", ...rows.map(r => r && r.name).filter(Boolean)])).sort();
            }
            STATE.astLocalProjects = names;
            if (!names.includes(STATE.astLocalProject)) {
                STATE.astLocalProject = names[0] || "default";
            }
            return names;
        },

        async createProject(name) {
            const pname = sanitizeProjectName(name);
            if (this.isElectron()) {
                await global.aethelDesktop.fs.createProject(pname);
            } else {
                const cur = await idbGet("projects", pname);
                if (!cur) {
                    await idbPut("projects", { name: pname, files: {}, dirs: [], updated_at: Date.now() });
                }
                if (_opfsRootHandle) await ensureNestedDir(_opfsRootHandle, ["projects", pname]);
                if (_fsaaRootHandle) await ensureNestedDir(_fsaaRootHandle, ["projects", pname]);
            }
            await this.listProjects();
            return pname;
        },

        async deleteProject(name) {
            const pname = sanitizeProjectName(name);
            if (pname === "default") return { ok: false, error: "default klasörü silinemez." };
            if (this.isElectron()) {
                await global.aethelDesktop.fs.deleteProject(pname);
            } else {
                await idbDelete("projects", pname);
                if (_opfsRootHandle) await removeEntryFromDirHandle(_opfsRootHandle, ["projects"], pname, true);
                if (_fsaaRootHandle) await removeEntryFromDirHandle(_fsaaRootHandle, ["projects"], pname, true);
            }
            if (STATE.astLocalProject === pname) {
                STATE.astLocalProject = "default";
                try { localStorage.setItem("aethel_active_local_project", "default"); } catch (_) {}
            }
            await this.listProjects();
            return { ok: true };
        },

        async readProjectFiles(name) {
            const pname = sanitizeProjectName(name || STATE.astLocalProject || "default");
            if (this.isElectron()) {
                try {
                    const res = await global.aethelDesktop.fs.readProject(pname);
                    if (res && res.ok && res.files) return { ...res.files };
                } catch (_) {}
                return {};
            }
            const rec = await idbGet("projects", pname);
            return rec && rec.files ? { ...rec.files } : {};
        },

        async writeProjectFile(proj, relPath, content) {
            const pname = sanitizeProjectName(proj || STATE.astLocalProject || "default");
            const rel = sanitizeRelPath(relPath);
            if (!rel) return false;
            const txt = String(content ?? "");
            if (this.isElectron()) {
                await global.aethelDesktop.fs.writeFile(pname, rel, txt);
            } else {
                const rec = (await idbGet("projects", pname)) || { name: pname, files: {}, dirs: [] };
                rec.files = rec.files || {};
                rec.files[rel] = txt;
                rec.updated_at = Date.now();
                await idbPut("projects", rec);
                const segs = rel.split("/");
                const fname = segs.pop();
                if (_opfsRootHandle) await writeFileToDirHandle(_opfsRootHandle, ["projects", pname, ...segs], fname, txt);
                if (_fsaaRootHandle) await writeFileToDirHandle(_fsaaRootHandle, ["projects", pname, ...segs], fname, txt);
            }
            return true;
        },

        async deleteProjectFile(proj, relPath) {
            const pname = sanitizeProjectName(proj || STATE.astLocalProject || "default");
            const rel = sanitizeRelPath(relPath);
            if (!rel) return false;
            if (this.isElectron()) {
                await global.aethelDesktop.fs.deleteFile(pname, rel);
            } else {
                const rec = await idbGet("projects", pname);
                if (rec && rec.files) {
                    delete rec.files[rel];
                    rec.updated_at = Date.now();
                    await idbPut("projects", rec);
                }
                const segs = rel.split("/");
                const fname = segs.pop();
                if (_opfsRootHandle) await removeEntryFromDirHandle(_opfsRootHandle, ["projects", pname, ...segs], fname, false);
                if (_fsaaRootHandle) await removeEntryFromDirHandle(_fsaaRootHandle, ["projects", pname, ...segs], fname, false);
            }
            return true;
        },

        async mkdirInProject(proj, relDir) {
            const pname = sanitizeProjectName(proj || STATE.astLocalProject || "default");
            const rel = sanitizeRelPath(relDir);
            if (!rel) return false;
            if (this.isElectron()) {
                await global.aethelDesktop.fs.mkdir(pname, rel);
            } else {
                const rec = (await idbGet("projects", pname)) || { name: pname, files: {}, dirs: [] };
                rec.dirs = Array.isArray(rec.dirs) ? rec.dirs : [];
                if (!rec.dirs.includes(rel)) rec.dirs.push(rel);
                rec.updated_at = Date.now();
                await idbPut("projects", rec);
                const segs = rel.split("/");
                if (_opfsRootHandle) await ensureNestedDir(_opfsRootHandle, ["projects", pname, ...segs]);
                if (_fsaaRootHandle) await ensureNestedDir(_fsaaRootHandle, ["projects", pname, ...segs]);
            }
            return true;
        },

        applyRemoteOp(op) {
            const self = this;
            const next = _remoteOpChain.then(() => self._applyRemoteOpNow(op));
            _remoteOpChain = next.catch(() => {});
            return next;
        },

        async _applyRemoteOpNow(op) {
            if (!op || typeof op !== "object") return;
            await this.init();
            const proj = sanitizeProjectName(op.project || STATE.astLocalProject || "default");
            if (op.op === "switch_project") {
                await this.createProject(proj);
                STATE.astLocalProject = proj;
                try { localStorage.setItem("aethel_active_local_project", proj); } catch (_) {}
                STATE.astWorkspace = await this.readProjectFiles(proj);
                const keys = Object.keys(STATE.astWorkspace);
                STATE.astActiveFile = keys[0] || "";
                if (typeof refreshLocalProjectsUi === "function") refreshLocalProjectsUi();
                if (typeof toggleAstWorkspace === "function") toggleAstWorkspace(true);
                if (typeof renderWorkspaceUI === "function") renderWorkspaceUI();
                return;
            }
            if (op.op === "mkdir") {
                await this.createProject(proj);
                if (op.path) await this.mkdirInProject(proj, op.path);
                if (typeof refreshLocalProjectsUi === "function") refreshLocalProjectsUi();
                return;
            }
            if (op.op === "write" && op.path) {
                const rel = sanitizeRelPath(op.path);
                if (!rel) return;
                if (proj !== STATE.astLocalProject) {
                    await this.createProject(proj);
                    STATE.astLocalProject = proj;
                    try { localStorage.setItem("aethel_active_local_project", proj); } catch (_) {}
                    STATE.astWorkspace = await this.readProjectFiles(proj);
                }
                await this.writeProjectFile(proj, rel, op.content ?? "");
                STATE.astWorkspace[rel] = String(op.content ?? "");
                STATE.astActiveFile = rel;
                if (typeof refreshLocalProjectsUi === "function") refreshLocalProjectsUi();
                if (typeof toggleAstWorkspace === "function") toggleAstWorkspace(true);
                if (typeof renderWorkspaceUI === "function") renderWorkspaceUI();
                if (STATE.astWsView === "preview" && typeof runWorkspacePreview === "function") runWorkspacePreview();
                return;
            }
            if (op.op === "delete" && op.path) {
                const rel = sanitizeRelPath(op.path);
                if (!rel) return;
                await this.deleteProjectFile(proj, rel);
                if (proj === STATE.astLocalProject) {
                    delete STATE.astWorkspace[rel];
                    if (STATE.astActiveFile === rel) {
                        STATE.astActiveFile = Object.keys(STATE.astWorkspace)[0] || "";
                    }
                    if (typeof renderWorkspaceUI === "function") renderWorkspaceUI();
                }
            }
        },

        async saveMedia(relayId, meta, blob) {
            await this.init();
            const rid = sanitizeProjectName(relayId || ("rly_" + Date.now()));
            const fname = (meta && meta.filename ? String(meta.filename) : `${rid}.bin`).replace(/[^a-zA-Z0-9._-]+/g, "_").slice(0, 80);
            const storedFile = `${rid}_${fname}`;
            if (this.isElectron()) {
                const buf = await blob.arrayBuffer();
                const b64 = arrayBufferToBase64(buf);
                const res = await global.aethelDesktop.fs.saveMedia(rid, Object.assign({}, meta, { filename: fname }), b64);
                const rec = (res && res.record) || { relay_id: rid, title: meta?.title || fname, filename: fname, kind: meta?.kind || "file", mime: blob.type || meta?.mime || "application/octet-stream", size_bytes: blob.size, url: meta?.url || "", saved_at: new Date().toISOString() };
                STATE.astLocalSavedMedia[rid] = rec;
                if (_savedObjectUrls[rid]) {
                    try { URL.revokeObjectURL(_savedObjectUrls[rid]); } catch (_) {}
                }
                _savedObjectUrls[rid] = URL.createObjectURL(blob);
                return rec;
            }
            const rec = {
                relay_id: rid,
                title: (meta && meta.title) || fname,
                filename: fname,
                stored_file: storedFile,
                kind: (meta && meta.kind) || "file",
                mime: (blob && blob.type) || (meta && meta.mime) || "application/octet-stream",
                size_bytes: (blob && blob.size) || (meta && meta.size_bytes) || 0,
                url: (meta && meta.url) || "",
                saved_at: new Date().toISOString(),
                blob: blob
            };
            await idbPut("saved_media", rec);
            if (_opfsRootHandle) await writeFileToDirHandle(_opfsRootHandle, ["saved_media"], storedFile, blob);
            if (_fsaaRootHandle) await writeFileToDirHandle(_fsaaRootHandle, ["saved_media"], storedFile, blob);
            const lite = Object.assign({}, rec);
            delete lite.blob;
            STATE.astLocalSavedMedia[rid] = lite;
            if (_savedObjectUrls[rid]) {
                try { URL.revokeObjectURL(_savedObjectUrls[rid]); } catch (_) {}
            }
            _savedObjectUrls[rid] = URL.createObjectURL(blob);
            return lite;
        },

        async listSavedMedia() {
            let items = [];
            if (this.isElectron()) {
                try {
                    const res = await global.aethelDesktop.fs.listMedia();
                    if (res && res.ok && Array.isArray(res.items)) items = res.items;
                } catch (_) {}
            } else {
                const rows = await idbGetAll("saved_media");
                items = rows.map(r => {
                    const c = Object.assign({}, r);
                    delete c.blob;
                    return c;
                });
            }
            const map = {};
            for (const it of items) {
                if (it && it.relay_id) map[it.relay_id] = it;
            }
            STATE.astLocalSavedMedia = map;
            return items.sort((a, b) => String(b.saved_at || "").localeCompare(String(a.saved_at || "")));
        },

        isMediaSaved(relayId) {
            return Boolean(relayId && STATE.astLocalSavedMedia && STATE.astLocalSavedMedia[relayId]);
        },

        async getSavedMediaObjectUrl(relayId) {
            if (!relayId) return "";
            if (_savedObjectUrls[relayId]) return _savedObjectUrls[relayId];
            if (this.isElectron()) {
                try {
                    const res = await global.aethelDesktop.fs.readMedia(relayId);
                    if (res && res.ok && res.base64) {
                        const blob = base64ToBlob(res.base64, res.record && res.record.mime);
                        _savedObjectUrls[relayId] = URL.createObjectURL(blob);
                        return _savedObjectUrls[relayId];
                    }
                } catch (_) {}
                return "";
            }
            const rec = await idbGet("saved_media", relayId);
            if (rec && rec.blob) {
                _savedObjectUrls[relayId] = URL.createObjectURL(rec.blob);
                return _savedObjectUrls[relayId];
            }
            return "";
        },

        async deleteSavedMedia(relayId) {
            if (!relayId) return;
            const prev = STATE.astLocalSavedMedia && STATE.astLocalSavedMedia[relayId];
            if (this.isElectron()) {
                await global.aethelDesktop.fs.deleteMedia(relayId);
            } else {
                await idbDelete("saved_media", relayId);
                if (prev && prev.stored_file) {
                    if (_opfsRootHandle) await removeEntryFromDirHandle(_opfsRootHandle, ["saved_media"], prev.stored_file, false);
                    if (_fsaaRootHandle) await removeEntryFromDirHandle(_fsaaRootHandle, ["saved_media"], prev.stored_file, false);
                }
            }
            if (_savedObjectUrls[relayId]) {
                try { URL.revokeObjectURL(_savedObjectUrls[relayId]); } catch (_) {}
                delete _savedObjectUrls[relayId];
            }
            if (STATE.astLocalSavedMedia) delete STATE.astLocalSavedMedia[relayId];
        }
    };

    /* ---------------- Ephemeral RAM Media Store & Card Renderer ---------------- */
    const AethelRamMedia = {
        proxyUrl(rawUrl, filename, asDownload = false) {
            return `/api/assistant/relay-download?url=${encodeURIComponent(rawUrl || "")}&filename=${encodeURIComponent(filename || "")}${asDownload ? "&download=1" : ""}`;
        },

        async fetchRelayToRam(item) {
            if (!item || !item.relay_id || !item.url) return null;
            const rid = item.relay_id;
            const existing = STATE.ramMediaStore[rid];
            if (existing && (existing.status === "loading" || existing.status === "ready")) {
                return existing;
            }
            STATE.ramMediaStore[rid] = { status: "loading", meta: item };
            this.updateRelayCardInDom(rid);

            try {
                const res = await fetch(this.proxyUrl(item.url, item.filename, false));
                if (!res.ok) {
                    let errMsg = `HTTP ${res.status}`;
                    try {
                        const j = await res.json();
                        if (j && j.error) errMsg = j.error;
                    } catch (_) {}
                    throw new Error(errMsg);
                }
                const blob = await res.blob();
                if (!blob || blob.size === 0) throw new Error("Empty file response.");
                const objUrl = URL.createObjectURL(blob);
                const entry = {
                    status: "ready",
                    blob,
                    objectUrl: objUrl,
                    mime: blob.type || item.mime || "application/octet-stream",
                    size_bytes: blob.size || item.size_bytes || 0,
                    meta: Object.assign({}, item, { mime: blob.type || item.mime, size_bytes: blob.size || item.size_bytes })
                };
                STATE.ramMediaStore[rid] = entry;
                this.updateRelayCardInDom(rid);
                if (typeof renderLocalMediaTab === "function") renderLocalMediaTab();
                return entry;
            } catch (err) {
                STATE.ramMediaStore[rid] = { status: "error", error: err.message || "Fetch error", meta: item };
                this.updateRelayCardInDom(rid);
                return null;
            }
        },

        findRelayMetaById(relayId) {
            if (STATE.ramMediaStore[relayId] && STATE.ramMediaStore[relayId].meta) {
                return STATE.ramMediaStore[relayId].meta;
            }
            if (STATE.astLocalSavedMedia[relayId]) return STATE.astLocalSavedMedia[relayId];
            const msgs = (STATE.activeAstChat && STATE.activeAstChat.messages) || [];
            for (let i = msgs.length - 1; i >= 0; i--) {
                const list = msgs[i].local_relay_files || [];
                const hit = list.find(x => x && x.relay_id === relayId);
                if (hit) return hit;
            }
            return null;
        },

        async saveRelayToDeviceFolder(relayId) {
            const meta = this.findRelayMetaById(relayId);
            if (!meta) return;
            let entry = STATE.ramMediaStore[relayId];
            if (!entry || entry.status !== "ready" || !entry.blob) {
                entry = await this.fetchRelayToRam(meta);
            }
            if (!entry || !entry.blob) {
                alert((entry && entry.error) || "Dosya cihaz RAM'ine çekilemedi.");
                return;
            }
            await AethelLocalFS.saveMedia(relayId, entry.meta || meta, entry.blob);
            this.updateRelayCardInDom(relayId);
            if (typeof renderLocalMediaTab === "function") renderLocalMediaTab();
        },

        async saveRemoteUrlCardToDeviceFolder(btnEl) {
            if (!btnEl) return;
            const card = btnEl.closest && btnEl.closest(".inline-img-card");
            const rawUrl = btnEl.getAttribute("data-url") || (card && card.getAttribute("data-url")) || "";
            const title = btnEl.getAttribute("data-alt") || (card && card.getAttribute("data-alt")) || "Web Image";
            if (!rawUrl) return;
            const relayId = "rly_web_" + hashStringHex(rawUrl);
            if (AethelLocalFS.isMediaSaved(relayId)) {
                btnEl.textContent = "Klasörde";
                return;
            }
            const prevTxt = btnEl.textContent || "Save";
            btnEl.disabled = true;
            btnEl.textContent = "...";
            try {
                let blob = null;
                try {
                    const res = await fetch(this.proxyUrl(rawUrl, "web_image.png", false));
                    if (res.ok) blob = await res.blob();
                } catch (_) {}
                if ((!blob || blob.size === 0) && card) {
                    const imgEl = card.querySelector("img");
                    if (imgEl && imgEl.complete && imgEl.naturalWidth > 0) {
                        blob = await new Promise((resolve) => {
                            try {
                                const c = document.createElement("canvas");
                                c.width = imgEl.naturalWidth;
                                c.height = imgEl.naturalHeight;
                                const ctx = c.getContext("2d");
                                if (!ctx) return resolve(null);
                                ctx.drawImage(imgEl, 0, 0);
                                c.toBlob((b) => resolve(b), "image/png");
                            } catch (_) { resolve(null); }
                        });
                    }
                }
                if (!blob || blob.size === 0) throw new Error("Görsel cihaza indirilemedi.");
                await AethelLocalFS.saveMedia(relayId, {
                    relay_id: relayId, url: rawUrl, title,
                    filename: `${title.replace(/[^a-zA-Z0-9._-]+/g, "_").slice(0, 40) || "image"}.png`,
                    kind: "image", mime: blob.type || "image/png"
                }, blob);
                btnEl.textContent = "Klasörde";
                btnEl.className = "px-2 h-7 rounded-lg text-[11px] font-medium transition border bg-emerald-500/15 border-emerald-400/40 text-emerald-300";
                if (typeof renderLocalMediaTab === "function") renderLocalMediaTab();
            } catch (e) {
                btnEl.textContent = prevTxt;
                alert(e.message || "Özel klasöre kaydedilemedi.");
            } finally {
                btnEl.disabled = false;
            }
        },

        async removeSavedRelay(relayId) {
            await AethelLocalFS.deleteSavedMedia(relayId);
            this.updateRelayCardInDom(relayId);
            if (typeof renderLocalMediaTab === "function") renderLocalMediaTab();
        },

        renderLocalRelayCardHtml(item, opts = {}) {
            if (!item || !item.relay_id) return "";
            const rid = item.relay_id;
            const safeRid = _escHtml(rid).replace(/'/g, "\\'");
            const savedRec = opts.savedRecord || (STATE.astLocalSavedMedia && STATE.astLocalSavedMedia[rid]) || null;
            const isSaved = Boolean(opts.isSaved !== undefined ? opts.isSaved : savedRec);
            const ramEntry = opts.ramEntry !== undefined ? opts.ramEntry : STATE.ramMediaStore[rid];
            const savedObjUrl = opts.savedObjectUrl || _savedObjectUrls[rid] || "";
            const activeObjUrl = isSaved ? savedObjUrl : (ramEntry && ramEntry.status === "ready" ? ramEntry.objectUrl : "");

            const title = _escHtml((savedRec && savedRec.title) || item.title || item.filename || "Medya / Dosya");
            const filename = _escHtml((savedRec && savedRec.filename) || item.filename || "dosya");
            const kind = (savedRec && savedRec.kind) || item.kind || "file";
            const sizeStr = formatBytes((savedRec && savedRec.size_bytes) || (ramEntry && ramEntry.size_bytes) || item.size_bytes);
            const downloadHref = activeObjUrl || this.proxyUrl(item.url, item.filename, true);
            const dlAttr = `download="${filename}"`;

            const renderPreview = (srcUrl) => {
                if (!srcUrl) return "";
                const safeSrc = _escHtml(srcUrl);
                if (kind === "video") {
                    return `<video src="${safeSrc}" controls preload="metadata" class="w-full max-h-72 bg-black"></video>`;
                }
                if (kind === "image") {
                    return `<img src="${safeSrc}" onclick="if(typeof openLightbox==='function')openLightbox('${safeSrc}','image','')" class="w-full max-h-72 object-cover cursor-pointer">`;
                }
                if (kind === "audio") {
                    return `<div class="p-3 bg-[#121316]"><audio src="${safeSrc}" controls class="w-full"></audio></div>`;
                }
                return "";
            };

            if (isSaved) {
                const bodyPreview = activeObjUrl
                    ? renderPreview(activeObjUrl)
                    : `<div class="px-3.5 py-2.5 text-[11px] text-[#9aa0a6]">Özel klasörden yükleniyor...</div>`;
                return `
                <div class="local-relay-card max-w-md rounded-2xl overflow-hidden bg-[#17181b] border border-emerald-500/30" data-relay-id="${_escHtml(rid)}" data-hydrated="${activeObjUrl ? "1" : "0"}">
                    ${bodyPreview}
                    <div class="px-3.5 py-2.5 space-y-2">
                        <div class="flex items-center justify-between gap-2">
                            <div class="min-w-0">
                                <div class="text-[13px] font-medium text-[#eceef1] truncate">${title}</div>
                                <div class="text-[11px] text-[#9aa0a6] truncate">${filename}${sizeStr ? ` · ${sizeStr}` : ""}</div>
                            </div>
                            <span class="px-2 py-0.5 rounded-full bg-emerald-500/15 border border-emerald-400/35 text-emerald-300 text-[10px] font-medium shrink-0">Özel Klasörde Kayıtlı (Kalıcı)</span>
                        </div>
                        <div class="flex flex-wrap items-center justify-end gap-1.5">
                            ${activeObjUrl ? `<a href="${_escHtml(activeObjUrl)}" target="_blank" rel="noopener" class="px-2.5 py-1 rounded-lg bg-[#202226] hover:bg-[#2a2d33] text-[#eceef1] text-[11px] font-medium">Aç</a>` : ""}
                            <a href="${_escHtml(downloadHref)}" ${dlAttr} class="px-2.5 py-1 rounded-lg bg-[#202226] hover:bg-[#2a2d33] text-[#eceef1] text-[11px] font-medium">Download</a>
                            <button type="button" onclick="AethelRamMedia.removeSavedRelay('${safeRid}')" class="px-2.5 py-1 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 border border-rose-400/25 text-rose-300 text-[11px] font-medium">Klasörden Delete</button>
                        </div>
                    </div>
                </div>`;
            }

            if (ramEntry && ramEntry.status === "loading") {
                return `
                <div class="local-relay-card max-w-md rounded-2xl overflow-hidden bg-[#17181b] border border-white/[0.08] px-3.5 py-3 flex items-center gap-2.5 text-xs text-[#a8c7fa]" data-relay-id="${_escHtml(rid)}">
                    <span>Cihaz RAM'ine indiriliyor (sunucuda tutulmaz): ${filename}</span>
                </div>`;
            }

            if (ramEntry && ramEntry.status === "error") {
                return `
                <div class="local-relay-card max-w-md rounded-2xl overflow-hidden bg-[#17181b] border border-rose-400/30 px-3.5 py-3 space-y-2 text-xs" data-relay-id="${_escHtml(rid)}">
                    <div class="text-rose-300 font-medium">Cihaz RAM'ine aktarılamadı: ${_escHtml(ramEntry.error || "Hata")}</div>
                    <div class="text-[11px] text-[#9aa0a6] truncate">${filename}</div>
                    <div class="flex gap-1.5">
                        <button type="button" onclick="AethelRamMedia.fetchRelayToRam(AethelRamMedia.findRelayMetaById('${safeRid}'))" class="px-2.5 py-1 rounded-lg bg-[#202226] text-[#eceef1] text-[11px] font-medium">Tekrar Dene</button>
                    </div>
                </div>`;
            }

            if (ramEntry && ramEntry.status === "ready" && activeObjUrl) {
                return `
                <div class="local-relay-card max-w-md rounded-2xl overflow-hidden bg-[#17181b] border border-amber-400/30" data-relay-id="${_escHtml(rid)}" data-hydrated="1">
                    ${renderPreview(activeObjUrl)}
                    <div class="px-3.5 py-2.5 space-y-2">
                        <div class="flex items-start justify-between gap-2">
                            <div class="min-w-0">
                                <div class="text-[13px] font-medium text-[#eceef1] truncate">${title}</div>
                                <div class="text-[11px] text-[#9aa0a6] truncate">${filename}${sizeStr ? ` · ${sizeStr}` : ""}</div>
                            </div>
                            <span class="px-2 py-0.5 rounded-full bg-amber-500/15 border border-amber-400/35 text-amber-300 text-[10px] font-medium shrink-0">RAM'de · Kaydedilmezse çık-girde yok olur</span>
                        </div>
                        <div class="flex flex-wrap items-center justify-end gap-1.5">
                            <button type="button" onclick="AethelRamMedia.saveRelayToDeviceFolder('${safeRid}')" class="px-3 py-1 rounded-lg bg-[#a8c7fa] hover:bg-[#bdd6fb] text-[#0b0c0e] text-[11px] font-semibold">Özel Klasöre Save</button>
                            ${kind === "pdf" || kind === "file" ? `<a href="${_escHtml(activeObjUrl)}" target="_blank" rel="noopener" class="px-2.5 py-1 rounded-lg bg-[#202226] hover:bg-[#2a2d33] text-[#eceef1] text-[11px] font-medium">Aç</a>` : ""}
                            <a href="${_escHtml(downloadHref)}" ${dlAttr} class="px-2.5 py-1 rounded-lg bg-[#202226] hover:bg-[#2a2d33] text-[#eceef1] text-[11px] font-medium">Download</a>
                        </div>
                    </div>
                </div>`;
            }

            // Reopened after close without saving -> ephemeral RAM cleared notice
            return `
            <div class="local-relay-card max-w-md rounded-2xl overflow-hidden bg-[#141518] border border-white/[0.08] px-3.5 py-3 space-y-2" data-relay-id="${_escHtml(rid)}">
                <div class="flex items-start justify-between gap-2">
                    <div class="min-w-0">
                        <div class="text-[13px] font-medium text-[#c4c7c5] truncate">${title}</div>
                        <div class="text-[11px] text-[#6c727a] truncate">${filename}${sizeStr ? ` · ${sizeStr}` : ""}</div>
                    </div>
                    <span class="px-2 py-0.5 rounded-full bg-white/[0.06] border border-white/[0.1] text-[#9aa0a6] text-[10px] shrink-0">RAM Temizlendi</span>
                </div>
                <div class="text-[11px] text-amber-300/90">Geçici RAM dosyası — kaydedilmediği için çık-girde temizlendi</div>
                <div class="flex flex-wrap items-center justify-end gap-1.5">
                    <button type="button" onclick="AethelRamMedia.fetchRelayToRam(AethelRamMedia.findRelayMetaById('${safeRid}'))" class="px-2.5 py-1 rounded-lg bg-[#202226] hover:bg-[#2a2d33] text-[#eceef1] text-[11px] font-medium">Tekrar Çek (RAM'e)</button>
                    <button type="button" onclick="AethelRamMedia.saveRelayToDeviceFolder('${safeRid}')" class="px-2.5 py-1 rounded-lg bg-[#a8c7fa]/15 hover:bg-[#a8c7fa]/25 border border-[#a8c7fa]/40 text-[#a8c7fa] text-[11px] font-semibold">Özel Klasöre Save</button>
                </div>
            </div>`;
        },

        updateRelayCardInDom(relayId) {
            if (typeof document === "undefined" || !document.querySelectorAll) return;
            const meta = this.findRelayMetaById(relayId);
            if (!meta) return;
            document.querySelectorAll(`.local-relay-card[data-relay-id="${CSS.escape ? CSS.escape(relayId) : relayId}"]`).forEach(el => {
                el.outerHTML = this.renderLocalRelayCardHtml(meta);
            });
        },

        async hydrateRelayCardsInDom() {
            if (typeof document === "undefined" || !document.querySelectorAll) return;
            await AethelLocalFS.init();
            const cards = Array.from(document.querySelectorAll(".local-relay-card[data-relay-id]"));
            for (const el of cards) {
                const rid = el.getAttribute("data-relay-id") || "";
                if (!rid) continue;
                if (AethelLocalFS.isMediaSaved(rid)) {
                    if (el.getAttribute("data-hydrated") !== "1") {
                        const objUrl = await AethelLocalFS.getSavedMediaObjectUrl(rid);
                        if (objUrl) {
                            const meta = this.findRelayMetaById(rid);
                            if (meta) el.outerHTML = this.renderLocalRelayCardHtml(meta, { isSaved: true, savedObjectUrl: objUrl });
                        }
                    }
                } else if (STATE._liveRelayIds && STATE._liveRelayIds.has(rid) && !STATE.ramMediaStore[rid]) {
                    const meta = this.findRelayMetaById(rid);
                    if (meta) this.fetchRelayToRam(meta);
                }
            }
        }
    };

    /* ---------------- Ctrl+F Multi-File Keyword Search Engine ---------------- */
    function findKeywordHitsInWorkspace(query, activeOnly = false, activeFile = "", workspaceObj = {}) {
        const qRaw = String(query || "").trim();
        if (!qRaw) return { hits: [], totalCount: 0, error: "" };
        let isRegex = false;
        let patRe = null;
        if (qRaw.toLowerCase().startsWith("regex:")) {
            isRegex = true;
            try {
                patRe = new RegExp(qRaw.slice(6).trim(), "i");
            } catch (e) {
                return { hits: [], totalCount: 0, error: e.message };
            }
        } else if (qRaw.length >= 2 && qRaw.startsWith("/") && qRaw.endsWith("/")) {
            isRegex = true;
            try {
                patRe = new RegExp(qRaw.slice(1, -1), "i");
            } catch (e) {
                return { hits: [], totalCount: 0, error: e.message };
            }
        }
        const qLow = qRaw.toLowerCase();
        const ws = workspaceObj && typeof workspaceObj === "object" ? workspaceObj : {};
        const targetFiles = (activeOnly && activeFile && ws.hasOwnProperty(activeFile))
            ? [activeFile]
            : Object.keys(ws).sort();

        const hits = [];
        let totalCount = 0;
        for (const fpath of targetFiles) {
            const lines = String(ws[fpath] ?? "").split("\n");
            for (let idx = 0; idx < lines.length; idx++) {
                const ln = lines[idx];
                let col = -1;
                if (isRegex && patRe) {
                    const m = ln.match(patRe);
                    if (m) col = m.index || 0;
                } else {
                    col = ln.toLowerCase().indexOf(qLow);
                }
                if (col > -1) {
                    totalCount++;
                    if (hits.length < 120) {
                        hits.push({
                            file: fpath,
                            line: idx + 1,
                            col,
                            text: ln.trim().slice(0, 160)
                        });
                    }
                }
            }
        }
        return { hits, totalCount, error: "" };
    }

    let _wsSearchActiveOnly = false;

    async function onAstAppModeToggle() {
        const appOn = Boolean(document.getElementById("astAppMode")?.checked);
        STATE.astAppMode = appOn;
        if (appOn) {
            await AethelLocalFS.init();
            STATE.astWorkspace = await AethelLocalFS.readProjectFiles(STATE.astLocalProject || "default");
            const keys = Object.keys(STATE.astWorkspace);
            STATE.astActiveFile = keys[0] || "";
            refreshLocalProjectsUi();
            if (typeof renderWorkspaceUI === "function") renderWorkspaceUI();
            if (STATE.astWsView === "local") renderLocalMediaTab();
        } else {
            refreshLocalProjectsUi();
            if (typeof syncWorkspaceFromActiveChat === "function") syncWorkspaceFromActiveChat();
        }
    }

    function refreshLocalProjectsUi() {
        if (typeof document === "undefined") return;
        const bar = document.getElementById("astWsProjectBar");
        const sel = document.getElementById("astLocalProjectSelect");
        const folderBtn = document.getElementById("astLocalFolderBtn");
        const appOn = Boolean(document.getElementById("astAppMode")?.checked);
        if (bar) bar.classList.toggle("hidden", !appOn);
        if (sel) {
            const list = Array.isArray(STATE.astLocalProjects) && STATE.astLocalProjects.length ? STATE.astLocalProjects : ["default"];
            sel.innerHTML = list.map(p => `<option value="${_escHtml(p)}">${_escHtml(p)}</option>`).join("");
            if (list.includes(STATE.astLocalProject)) sel.value = STATE.astLocalProject;
        }
        if (folderBtn) {
            folderBtn.title = AethelLocalFS.getBackendLabel();
        }
    }

    async function selectLocalProject(name) {
        const pname = sanitizeProjectName(name);
        await AethelLocalFS.init();
        await AethelLocalFS.createProject(pname);
        STATE.astLocalProject = pname;
        try { localStorage.setItem("aethel_active_local_project", pname); } catch (_) {}
        STATE.astWorkspace = await AethelLocalFS.readProjectFiles(pname);
        const keys = Object.keys(STATE.astWorkspace);
        STATE.astActiveFile = keys[0] || "";
        refreshLocalProjectsUi();
        if (typeof renderWorkspaceUI === "function") renderWorkspaceUI();
    }

    async function createLocalProjectPrompt() {
        const raw = prompt("Yeni proje klasörü adı (Örn: my-react-app, bot-v2):", "");
        if (!raw || !raw.trim()) return;
        await selectLocalProject(raw);
    }

    async function deleteCurrentLocalProject() {
        const cur = STATE.astLocalProject || "default";
        if (cur === "default") return alert("'default' proje klasörü silinemez.");
        if (!confirm(`'${cur}' klasörünü cihazdan silmek istiyor musunuz?`)) return;
        await AethelLocalFS.deleteProject(cur);
        await selectLocalProject("default");
    }

    function toggleWorkspaceSearchBar(forceOpen = null) {
        if (typeof document === "undefined") return;
        const bar = document.getElementById("astWsSearchBar");
        const inp = document.getElementById("astWsSearchInput");
        if (!bar) return;
        const open = forceOpen !== null ? forceOpen : bar.classList.contains("hidden");
        bar.classList.toggle("hidden", !open);
        if (open) {
            if (typeof toggleAstWorkspace === "function") toggleAstWorkspace(true);
            if (typeof setAstWsView === "function" && STATE.astWsView === "local") setAstWsView("editor");
            if (inp) {
                inp.focus();
                inp.select();
            }
            runWorkspaceKeywordSearch();
        }
    }

    function toggleWorkspaceSearchScope() {
        _wsSearchActiveOnly = !_wsSearchActiveOnly;
        const btn = document.getElementById("astWsSearchScopeBtn");
        if (btn) btn.textContent = _wsSearchActiveOnly ? "Active Dosya" : "Tüm Dosyalar";
        runWorkspaceKeywordSearch();
    }

    function runWorkspaceKeywordSearch() {
        if (typeof document === "undefined") return;
        const inp = document.getElementById("astWsSearchInput");
        const cntEl = document.getElementById("astWsSearchCount");
        const resEl = document.getElementById("astWsSearchResults");
        if (!inp || !resEl) return;
        const q = inp.value || "";
        if (!q.trim()) {
            if (cntEl) cntEl.textContent = "0 eşleşme";
            resEl.innerHTML = "";
            resEl.classList.add("hidden");
            return;
        }
        const out = findKeywordHitsInWorkspace(q, _wsSearchActiveOnly, STATE.astActiveFile, STATE.astWorkspace || {});
        if (out.error) {
            if (cntEl) cntEl.textContent = "Hata";
            resEl.classList.remove("hidden");
            resEl.innerHTML = `<div class="text-[11px] text-rose-300 px-2 py-1">${_escHtml(out.error)}</div>`;
            return;
        }
        if (cntEl) cntEl.textContent = `${out.totalCount} eşleşme`;
        if (!out.hits.length) {
            resEl.classList.remove("hidden");
            resEl.innerHTML = `<div class="text-[11px] text-[#6c727a] px-2 py-1">Eşleşme bulunamadı.</div>`;
            return;
        }
        resEl.classList.remove("hidden");
        resEl.innerHTML = out.hits.map(h => {
            const safeF = _escHtml(h.file).replace(/'/g, "\\'");
            return `
            <button type="button" onclick="jumpToWorkspaceSearchHit('${safeF}', ${h.line})" class="w-full text-left px-2 py-1 rounded-lg hover:bg-white/[0.06] flex items-center gap-2 text-[11px] font-mono">
                <span class="text-[#a8c7fa] shrink-0">${_escHtml(h.file)}:${h.line}</span>
                <span class="text-[#c4c7c5] truncate">${_escHtml(h.text)}</span>
            </button>`;
        }).join("");
    }

    function jumpToWorkspaceSearchHit(fpath, lineNo) {
        if (!fpath) return;
        STATE.astActiveFile = fpath;
        if (typeof setAstWsView === "function") setAstWsView("editor");
        if (typeof renderWorkspaceUI === "function") renderWorkspaceUI();
        const ed = document.getElementById("astWsEditor");
        if (!ed) return;
        const lines = (ed.value || "").split("\n");
        const targetIdx = Math.max(0, Math.min(lines.length - 1, (lineNo || 1) - 1));
        let charStart = 0;
        for (let i = 0; i < targetIdx; i++) {
            charStart += lines[i].length + 1;
        }
        const q = (document.getElementById("astWsSearchInput")?.value || "").trim().toLowerCase();
        let selStart = charStart;
        let selEnd = charStart + (lines[targetIdx] ? lines[targetIdx].length : 0);
        if (q && !q.startsWith("regex:")) {
            const col = (lines[targetIdx] || "").toLowerCase().indexOf(q);
            if (col > -1) {
                selStart = charStart + col;
                selEnd = selStart + q.length;
            }
        }
        ed.focus();
        try { ed.setSelectionRange(selStart, selEnd); } catch (_) {}
        const approxLinePx = 20;
        ed.scrollTop = Math.max(0, (targetIdx - 3) * approxLinePx);
        if (typeof syncWorkspaceLineScroll === "function") syncWorkspaceLineScroll();
    }

    async function renderLocalMediaTab() {
        if (typeof document === "undefined") return;
        const wrap = document.getElementById("astWsLocalMediaWrap");
        if (!wrap) return;
        await AethelLocalFS.init();
        const savedList = await AethelLocalFS.listSavedMedia();
        const ramItems = Object.values(STATE.ramMediaStore || {}).filter(e => e && e.meta && !AethelLocalFS.isMediaSaved(e.meta.relay_id));
        const backendLbl = AethelLocalFS.getBackendLabel();
        const canChoose = AethelLocalFS.canChooseOsFolder();

        const ramHtml = ramItems.length
            ? ramItems.map(e => AethelRamMedia.renderLocalRelayCardHtml(e.meta, { isSaved: false, ramEntry: e })).join("")
            : `<div class="text-xs text-[#6c727a]">RAM'de bekleyen geçici medya/dosya yok.</div>`;

        const savedHtml = savedList.length
            ? savedList.map(rec => AethelRamMedia.renderLocalRelayCardHtml(rec, { isSaved: true, savedRecord: rec })).join("")
            : `<div class="text-xs text-[#6c727a]">Özel klasörde henüz kaydedilmiş dosya yok.</div>`;

        wrap.innerHTML = `
        <div class="p-3.5 space-y-4 overflow-y-auto flex-1">
            <div class="p-3 rounded-2xl bg-[#17181b] border border-white/[0.08] flex flex-wrap items-center justify-between gap-2">
                <div class="min-w-0">
                    <div class="text-xs font-semibold text-[#eceef1]">Cihaz Özel Klasörü</div>
                    <div class="text-[11px] text-[#9aa0a6] truncate">${_escHtml(backendLbl)}</div>
                </div>
                <div class="flex items-center gap-1.5 shrink-0">
                    ${canChoose ? `<button type="button" onclick="AethelLocalFS.bindOrOpenOsFolder().then(()=>renderLocalMediaTab())" class="px-2.5 py-1.5 rounded-xl bg-[#202226] hover:bg-[#2a2d33] text-[#eceef1] text-[11px] font-medium">${AethelLocalFS.isElectron() ? "Klasörü Aç" : "Klasör Bağla"}</button>` : ""}
                    ${AethelLocalFS.isElectron() ? `<button type="button" onclick="AethelLocalFS.changeElectronRootFolder().then(()=>renderLocalMediaTab())" class="px-2.5 py-1.5 rounded-xl bg-[#202226] hover:bg-[#2a2d33] text-[#a8c7fa] text-[11px] font-medium">Konum Değiştir</button>` : ""}
                </div>
            </div>
            <div class="space-y-2">
                <div class="text-xs font-semibold text-amber-300">RAM'deki Geçici Dosyalar (Kaydedilmezse çık-girde yok olur)</div>
                <div class="space-y-2">${ramHtml}</div>
            </div>
            <div class="space-y-2">
                <div class="text-xs font-semibold text-emerald-300">Özel Klasörde Kayıtlı Dosyalar (Çık-girde kalıcı)</div>
                <div class="space-y-2">${savedHtml}</div>
            </div>
        </div>`;
        AethelRamMedia.hydrateRelayCardsInDom();
    }

    if (typeof document !== "undefined" && document.addEventListener) {
        document.addEventListener("keydown", (e) => {
            if ((e.ctrlKey || e.metaKey) && String(e.key || "").toLowerCase() === "f") {
                const wsPanel = document.getElementById("astWorkspacePanel");
                if (wsPanel && !wsPanel.classList.contains("hidden") && wsPanel.contains(document.activeElement)) {
                    e.preventDefault();
                    toggleWorkspaceSearchBar(true);
                }
            }
        });
    }

    global.AethelLocalFS = AethelLocalFS;
    global.AethelRamMedia = AethelRamMedia;
    global.findKeywordHitsInWorkspace = findKeywordHitsInWorkspace;
    global.onAstAppModeToggle = onAstAppModeToggle;
    global.refreshLocalProjectsUi = refreshLocalProjectsUi;
    global.selectLocalProject = selectLocalProject;
    global.createLocalProjectPrompt = createLocalProjectPrompt;
    global.deleteCurrentLocalProject = deleteCurrentLocalProject;
    global.toggleWorkspaceSearchBar = toggleWorkspaceSearchBar;
    global.toggleWorkspaceSearchScope = toggleWorkspaceSearchScope;
    global.runWorkspaceKeywordSearch = runWorkspaceKeywordSearch;
    global.jumpToWorkspaceSearchHit = jumpToWorkspaceSearchHit;
    global.renderLocalMediaTab = renderLocalMediaTab;
})(typeof window !== "undefined" ? window : globalThis);
