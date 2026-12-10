// Aethel — Core UI, Chrome Gestures, Init, Models, Preferences & Auth/Settings
/* Clean Monochrome SVG Icon Library (Zero Emojis) */
const ICON = {
    pencil: `<svg class="w-[15px] h-[15px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/></svg>`,
    trash: `<svg class="w-[15px] h-[15px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>`,
    copy: `<svg class="w-[15px] h-[15px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>`,
    check: `<svg class="w-[15px] h-[15px] text-emerald-400" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`,
    refresh: `<svg class="w-[15px] h-[15px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/></svg>`,
    wand: `<svg class="w-[15px] h-[15px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m15 4-1 1 5 5 1-1a2.83 2.83 0 0 0-4-4Z"/><path d="m13 6-8.5 8.5a2.12 2.12 0 0 0 3 3L16 9"/><path d="M9 3v2"/><path d="M5 7H3"/></svg>`,
    send: `<svg class="w-[18px] h-[18px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><line x1="12" x2="12" y1="19" y2="5"/><polyline points="5 12 12 5 19 12"/></svg>`,
    spinner: `<svg class="w-4 h-4 animate-spin" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M21 12a9 9 0 1 1-6.219-8.56"/></svg>`,
    save: `<svg class="w-[15px] h-[15px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/></svg>`,
    download: `<svg class="w-[15px] h-[15px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/></svg>`,
    eye: `<svg class="w-[15px] h-[15px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg>`,
    play: `<svg class="w-[15px] h-[15px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polygon points="6 3 20 12 6 21 6 3"/></svg>`,
    close: `<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" x2="6" y1="6" y2="18"/><line x1="6" x2="18" y1="6" y2="18"/></svg>`,
    image: `<svg class="w-[15px] h-[15px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect width="18" height="18" x="3" y="3" rx="2" ry="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/></svg>`,
    video: `<svg class="w-[15px] h-[15px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m22 8-6 4 6 4V8Z"/><rect width="14" height="12" x="2" y="6" rx="2" ry="2"/></svg>`,
    chevronLeft: `<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6"/></svg>`,
    chevronRight: `<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"/></svg>`,
    file: `<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/><polyline points="14 2 14 8 20 8"/></svg>`,
    plus: `<svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><line x1="12" x2="12" y1="5" y2="19"/><line x1="5" x2="19" y1="12" y2="12"/></svg>`
};

/* External Browser Zoom Lock (Allows ONLY Site-Internal Lightbox Zoom) */
const isInsideSiteZoom = (target) => !!(target && target.closest && target.closest("#lightboxZoomStage"));
["gesturestart", "gesturechange", "gestureend"].forEach(evtName => {
    document.addEventListener(evtName, e => {
        if (!isInsideSiteZoom(e.target)) e.preventDefault();
    }, { passive: false });
});
document.addEventListener("touchstart", e => {
    if (e.touches && e.touches.length > 1 && !isInsideSiteZoom(e.target)) {
        e.preventDefault();
    }
}, { passive: false });
document.addEventListener("touchmove", e => {
    if (e.touches && e.touches.length > 1 && !isInsideSiteZoom(e.target)) {
        e.preventDefault();
    }
}, { passive: false });
document.addEventListener("wheel", e => {
    if (e.ctrlKey || e.metaKey) {
        e.preventDefault();
        if (isInsideSiteZoom(e.target)) {
            stepLightboxZoom(e.deltaY < 0 ? 0.25 : -0.25);
        }
    }
}, { passive: false });
document.addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && ["+", "-", "=", "_", "0"].includes(e.key)) {
        e.preventDefault();
    }
});

let STATE = {
    user: null, users_directory: [], dm_groups: [], settings: {}, models: [], characters: [], trained_models: [],
    chats: [], assistant_chats: [], media: [],
    quota: null, subscription_plans: [], cloned_voices: [],
    activeRpChat: null, activeAstChat: null, activeDmUser: null, activeDmGroup: null,
    dmAttachmentBase64: "", rpAttachments: [], astAttachments: [], astReferencedFileIds: [], avatarBase64: "", charRefBase64: "",
    imgSourceMedia: "", vidSourceMedia: "", activeTab: "assistant", astReasoningLevel: 2,
    editingCharId: null, multiEditImages: [],
    topChromeHidden: false, bottomChromeHidden: false,
    _recoveryKeyPrompted: false, _prefsTimer: null
};
let dmPollInterval = null;

/* Smooth Drag-to-Hide / Reveal Top & Bottom Chrome */
function setTopChromeHidden(hidden) {
    STATE.topChromeHidden = !!hidden;
    const hdr = document.getElementById("mobileTopHeader");
    const pull = document.getElementById("topPullZone");
    if (hdr) {
        hdr.style.transform = "";
        hdr.classList.toggle("chrome-hidden", STATE.topChromeHidden);
    }
    if (pull) pull.classList.toggle("hidden", !STATE.topChromeHidden);
    document.documentElement.style.setProperty("--top-chrome-h", STATE.topChromeHidden ? "0px" : (window.innerWidth < 1024 ? "54px" : "0px"));
}

function setBottomChromeHidden(hidden) {
    STATE.bottomChromeHidden = !!hidden;
    const nav = document.getElementById("mobileBottomNav");
    const pull = document.getElementById("bottomPullZone");
    if (nav) {
        nav.style.transform = "";
        nav.classList.toggle("chrome-hidden", STATE.bottomChromeHidden);
    }
    if (pull) pull.classList.toggle("hidden", !STATE.bottomChromeHidden);
    document.documentElement.style.setProperty("--bottom-chrome-h", STATE.bottomChromeHidden ? "0px" : (window.innerWidth < 1024 ? "62px" : "0px"));
}

function initChromeDragGestures() {
    const getY = (e) => (e.touches && e.touches[0]) ? e.touches[0].clientY : (e.changedTouches && e.changedTouches[0] ? e.changedTouches[0].clientY : e.clientY);

    function bindDrag(el, { onMove, onEnd, onTap }) {
        if (!el) return;
        let active = false, moved = false, startY = 0, lastDy = 0;

        const start = (e) => {
            if (window.innerWidth >= 1024) return;
            if (e.type === "mousedown" && e.button !== 0) return;
            startY = getY(e);
            lastDy = 0;
            moved = false;
            active = true;
        };
        const move = (e) => {
            if (!active) return;
            const dy = getY(e) - startY;
            if (!moved && Math.abs(dy) < 6) return;
            moved = true;
            lastDy = dy;
            if (e.cancelable) e.preventDefault();
            onMove(dy);
        };
        const end = () => {
            if (!active) return;
            active = false;
            if (!moved) {
                if (onTap) onTap();
            } else {
                onEnd(lastDy);
            }
        };

        el.addEventListener("touchstart", start, { passive: true });
        el.addEventListener("touchmove", move, { passive: false });
        el.addEventListener("touchend", end, { passive: true });
        el.addEventListener("touchcancel", end, { passive: true });
        el.addEventListener("mousedown", start);
        window.addEventListener("mousemove", move);
        window.addEventListener("mouseup", end);
    }

    const hdr = document.getElementById("mobileTopHeader");
    const topPull = document.getElementById("topPullZone");
    const nav = document.getElementById("mobileBottomNav");
    const bottomPull = document.getElementById("bottomPullZone");

    bindDrag(hdr, {
        onMove: (dy) => {
            if (dy < 0) {
                hdr.classList.add("chrome-dragging");
                hdr.style.transform = `translateY(${Math.max(dy, -64)}px)`;
            }
        },
        onEnd: (dy) => {
            hdr.classList.remove("chrome-dragging");
            setTopChromeHidden(dy < -18);
        }
    });

    bindDrag(topPull, {
        onMove: (dy) => {
            if (dy > 0 && hdr) {
                hdr.classList.remove("chrome-hidden");
                hdr.classList.add("chrome-dragging");
                const offset = Math.min(0, -54 + dy);
                hdr.style.transform = `translateY(${offset}px)`;
            }
        },
        onEnd: (dy) => {
            if (hdr) hdr.classList.remove("chrome-dragging");
            setTopChromeHidden(!(dy > 14));
        },
        onTap: () => setTopChromeHidden(false)
    });

    bindDrag(nav, {
        onMove: (dy) => {
            if (dy > 0) {
                nav.classList.add("chrome-dragging");
                nav.style.transform = `translateY(${Math.min(dy, 72)}px)`;
            }
        },
        onEnd: (dy) => {
            nav.classList.remove("chrome-dragging");
            setBottomChromeHidden(dy > 18);
        }
    });

    bindDrag(bottomPull, {
        onMove: (dy) => {
            if (dy < 0 && nav) {
                nav.classList.remove("chrome-hidden");
                nav.classList.add("chrome-dragging");
                const offset = Math.max(0, 62 + dy);
                nav.style.transform = `translateY(${offset}px)`;
            }
        },
        onEnd: (dy) => {
            if (nav) nav.classList.remove("chrome-dragging");
            setBottomChromeHidden(!(dy < -14));
        },
        onTap: () => setBottomChromeHidden(false)
    });

    let edgeMode = null, edgeStartY = 0, edgeLastDy = 0;
    document.addEventListener("touchstart", (e) => {
        if (window.innerWidth >= 1024 || !e.touches || e.touches.length !== 1) return;
        const y = e.touches[0].clientY;
        edgeLastDy = 0;
        if (STATE.topChromeHidden && y <= 28) { edgeMode = "top"; edgeStartY = y; }
        else if (STATE.bottomChromeHidden && y >= window.innerHeight - 28) { edgeMode = "bottom"; edgeStartY = y; }
        else edgeMode = null;
    }, { passive: true });
    document.addEventListener("touchmove", (e) => {
        if (!edgeMode || !e.touches || e.touches.length !== 1) return;
        const dy = e.touches[0].clientY - edgeStartY;
        edgeLastDy = dy;
        if (edgeMode === "top" && dy > 4 && hdr) {
            if (e.cancelable) e.preventDefault();
            hdr.classList.remove("chrome-hidden");
            hdr.classList.add("chrome-dragging");
            hdr.style.transform = `translateY(${Math.min(0, -54 + dy)}px)`;
        } else if (edgeMode === "bottom" && dy < -4 && nav) {
            if (e.cancelable) e.preventDefault();
            nav.classList.remove("chrome-hidden");
            nav.classList.add("chrome-dragging");
            nav.style.transform = `translateY(${Math.max(0, 62 + dy)}px)`;
        }
    }, { passive: false });
    const finishEdgeDrag = () => {
        if (!edgeMode) return;
        if (edgeMode === "top") {
            if (hdr) hdr.classList.remove("chrome-dragging");
            setTopChromeHidden(!(edgeLastDy > 20));
        } else if (edgeMode === "bottom") {
            if (nav) nav.classList.remove("chrome-dragging");
            setBottomChromeHidden(!(edgeLastDy < -20));
        }
        edgeMode = null;
        edgeLastDy = 0;
    };
    document.addEventListener("touchend", finishEdgeDrag, { passive: true });
    document.addEventListener("touchcancel", finishEdgeDrag, { passive: true });

    window.addEventListener("resize", () => {
        if (window.innerWidth >= 1024) {
            document.documentElement.style.setProperty("--top-chrome-h", "0px");
            document.documentElement.style.setProperty("--bottom-chrome-h", "0px");
        } else {
            document.documentElement.style.setProperty("--top-chrome-h", STATE.topChromeHidden ? "0px" : "54px");
            document.documentElement.style.setProperty("--bottom-chrome-h", STATE.bottomChromeHidden ? "0px" : "62px");
        }
    });
}
initChromeDragGestures();

function stripQueryParams(url) {
    if (!url || typeof url !== "string" || url.startsWith("data:")) return url || "";
    return url.split("?")[0].split("#")[0];
}

function escapeHtml(str) {
    if (!str) return "";
    return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function linkifySafeHtml(safeHtml) {
    if (!safeHtml) return "";
    const slots = [];
    // 1. Markdown links [label](https://...)
    let out = safeHtml.replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)<>"']+)\)/gi, (_, label, url) => {
        const idx = slots.length;
        slots.push(`<a href="${url}" target="_blank" rel="noopener noreferrer" class="text-[#a8c7fa] underline underline-offset-2 hover:text-white transition break-all">${label}</a>`);
        return `\u0001LINK${idx}\u0001`;
    });
    // 2. Bare URLs
    out = out.replace(/(https?:\/\/[^\s<>"'\)]+)/gi, (url) => {
        const idx = slots.length;
        slots.push(`<a href="${url}" target="_blank" rel="noopener noreferrer" class="text-[#a8c7fa] underline underline-offset-2 hover:text-white transition break-all">${url}</a>`);
        return `\u0001LINK${idx}\u0001`;
    });
    return out.replace(/\u0001LINK(\d+)\u0001/g, (_, i) => slots[Number(i)] || "");
}

function formatRpText(text) {
    if (!text) return "";
    /* escapeHtml turns user double quotes into &quot;, so HTML class="..." attributes are NEVER matched */
    let safe = escapeHtml(text);
    safe = safe.replace(/(?:^|\n)[ \t]*(?:\(\(([\s\S]*?)\)\)|\(\s*OOC\s*:\s*([^\n)]+)\)|\[\s*OOC\s*:\s*([^\n\]]+)\]|OOC\s*:\s*([^\n]+))(?=\n|$)/gi, (full, a, b, c, d) => {
        const lead = full.startsWith("\n") ? "\n" : "";
        const body = (a || b || c || d || "").trim();
        return `${lead}<div class="rp-ooc-card"><span class="rp-ooc-badge">OOC</span><span>${body}</span></div>`;
    });
    safe = safe.replace(/(?:\(\(([^)\n]+)\)\)|\(\s*OOC\s*:\s*([^)\n]+)\)|\[\s*OOC\s*:\s*([^\]\n]+)\])/gi, (_, a, b, c) => {
        const body = (a || b || c || "").trim();
        return `<span class="rp-ooc"><span class="font-bold mr-1">OOC:</span>${body}</span>`;
    });
    safe = safe.replace(/\*\*([^*]+)\*\*/g, '<strong class="rp-bold">$1</strong>');
    safe = safe.replace(/\*([^*]+)\*/g, '<span class="rp-action">$1</span>');
    safe = safe.replace(/&quot;((?:(?!&quot;).)+?)&quot;/g, '<span class="rp-quote">&ldquo;$1&rdquo;</span>');
    return linkifySafeHtml(safe).replace(/\n/g, "<br>").replace(/<\/div>(?:<br>)+/g, "</div>");
}

function toggleMobileDrawer() {
    const tab = STATE.activeTab;
    const panelId = tab === "rp" ? "rpSidebarPanel" : (tab === "assistant" ? "astSidebarPanel" : (tab === "dm" ? "dmSidebarPanel" : null));
    if (!panelId) return;
    const panel = document.getElementById(panelId);
    const backdrop = document.getElementById("mobileDrawerBackdrop");
    if (!panel) return;
    const isOpen = !panel.classList.contains("-translate-x-full");
    if (isOpen) {
        closeMobileDrawer();
    } else {
        ["rpSidebarPanel", "astSidebarPanel", "dmSidebarPanel"].forEach(id => {
            const el = document.getElementById(id);
            if (el && id !== panelId) el.classList.add("-translate-x-full");
        });
        panel.classList.remove("-translate-x-full");
        if (backdrop) backdrop.classList.remove("hidden");
    }
}

function closeMobileDrawer() {
    ["rpSidebarPanel", "astSidebarPanel", "dmSidebarPanel"].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.classList.add("-translate-x-full");
    });
    const backdrop = document.getElementById("mobileDrawerBackdrop");
    if (backdrop) backdrop.classList.add("hidden");
}

function getDeviceId() {
    let id = localStorage.getItem("aethel_device_id");
    if (!id) {
        id = "dev_" + (crypto.randomUUID ? crypto.randomUUID() : (Date.now().toString(36) + Math.random().toString(36).slice(2)));
        localStorage.setItem("aethel_device_id", id);
    }
    return id;
}

async function loadInit() {
    try {
        const devId = getDeviceId();
        const res = await fetch("/api/init?t=" + Date.now(), {
            cache: "no-store",
            headers: { "X-Device-Token": devId }
        });
        const data = await res.json();
        STATE.settings = data.settings || {};

        if (document.getElementById("vmTimeoutInput") && STATE.settings.vm_timeout_seconds) {
            document.getElementById("vmTimeoutInput").value = STATE.settings.vm_timeout_seconds;
        }
        if (document.getElementById("vmRamInput") && STATE.settings.vm_ram_mb) {
            document.getElementById("vmRamInput").value = STATE.settings.vm_ram_mb;
        }
        if (document.getElementById("vmCpuInput") && STATE.settings.vm_cpu_limit) {
            document.getElementById("vmCpuInput").value = STATE.settings.vm_cpu_limit;
        }

        document.getElementById("authSiteTitle").innerText = STATE.settings.site_title || "Aethel";
        document.getElementById("navSiteTitle").innerText = STATE.settings.site_title || "Aethel";
        document.getElementById("authSiteSubtitle").innerText = STATE.settings.site_subtitle || "";
        document.getElementById("navWelcome").innerText = STATE.settings.welcome_message || "";
        document.getElementById("btnGenImg").innerText = STATE.settings.ui_btn_generate_img || "Görsel Üret";
        document.getElementById("btnGenVid").innerText = STATE.settings.ui_btn_generate_vid || "Video Üret";

        STATE.device_authorized = !!data.device_authorized;
        STATE.venice_balance = data.venice_balance !== undefined ? data.venice_balance : null;
        const keyGate = document.getElementById("authKeyGateWrap");
        const credWrap = document.getElementById("authCredentialsWrap");
        const resetWrap = document.getElementById("authResetWrap");
        if (keyGate) keyGate.classList.toggle("hidden", STATE.device_authorized);
        if (credWrap) credWrap.classList.toggle("hidden", !STATE.device_authorized);
        if (resetWrap) resetWrap.classList.add("hidden");

        if (!data.authenticated) {
            document.getElementById("authScreen").classList.remove("hidden");
            return;
        }
        document.getElementById("authScreen").classList.add("hidden");

        STATE.user = data.user;
        STATE.users_directory = data.users_directory || [];
        STATE.models = data.models || [];
        STATE.characters = data.characters || [];
        STATE.trained_models = data.trained_models || [];
        STATE.chats = data.chats || [];
        STATE.assistant_chats = data.assistant_chats || [];
        STATE.media = data.media || [];
        STATE.quota = data.quota || null;
        STATE.subscription_plans = data.plans || data.subscription_plans || [];
        STATE.cloned_voices = data.cloned_voices || [];

        renderHeader();
        renderModels();
        applyUserPreferences();
        renderRpSidebar();
        renderAssistantSidebar();
        renderStudio();
        renderMediaGalleries();
        loadDmContacts();
        if (typeof upgradeAllNativeSelects === "function") upgradeAllNativeSelects(document);
        if (typeof populateAudioModelSelects === "function") populateAudioModelSelects();
        if (typeof syncReasoningButton === "function") syncReasoningButton();
        switchTab(STATE.activeTab || "assistant");

        if (!STATE.activeRpChat && STATE.chats.length > 0) selectRpChat(STATE.chats[0].id);
        else renderRpMessages();

        if (!STATE.activeAstChat && STATE.assistant_chats.length > 0) selectAstChat(STATE.assistant_chats[0].id);
        else renderAssistantMessages();

        if (typeof AethelLocalFS !== "undefined") {
            AethelLocalFS.init().then(() => {
                if (document.getElementById("astAppMode")?.checked && typeof onAstAppModeToggle === "function") {
                    onAstAppModeToggle();
                } else if (typeof refreshLocalProjectsUi === "function") {
                    refreshLocalProjectsUi();
                }
                if (typeof AethelRamMedia !== "undefined") AethelRamMedia.hydrateRelayCardsInDom();
            }).catch(() => {});
        }

        if (STATE.user && STATE.user.needs_recovery_key && !STATE._recoveryKeyPrompted) {
            STATE._recoveryKeyPrompted = true;
            openMissingRecoveryKeyModal();
        }
    } catch (err) {
        console.error("Başlangıç durumu yüklenemedi:", err);
    }
}

function handleBillingBadgeClick() {
    if (STATE.user && STATE.user.role === "admin") {
        openCreditPopover();
    } else if (typeof openSubscriptionModal === "function") {
        openSubscriptionModal();
    }
}

function renderHeader() {
    if (!STATE.user) return;
    const isAdmin = STATE.user.role === "admin";
    const deskBox = document.getElementById("userCreditsBox");
    const deskLbl = document.getElementById("userCreditsLabel");
    const mobBox = document.getElementById("userCreditsMobileBox");
    const quotaFill = document.getElementById("userQuotaBarFill");
    if (isAdmin) {
        const balText = (STATE.venice_balance !== null && STATE.venice_balance !== undefined)
            ? `$${Number(STATE.venice_balance).toFixed(2)}`
            : "Sınırsız";
        document.getElementById("userCredits").innerText = balText;
        document.getElementById("userCreditsMobile").innerText = balText;
        if (deskLbl) deskLbl.innerText = "Yönetici · Venice";
        if (quotaFill) {
            quotaFill.style.width = "100%";
            quotaFill.className = "h-full rounded-full bg-[#a8c7fa] transition-all duration-300";
        }
        if (deskBox) deskBox.className = "w-full px-3 py-2 rounded-xl bg-[#202226] hover:bg-[#2a2d33] border border-white/[0.12] hover:border-white/25 text-white text-xs font-medium flex flex-col gap-1.5 cursor-pointer transition";
        if (mobBox) mobBox.className = "px-2.5 h-7 rounded-full bg-[#202226] hover:bg-[#2a2d33] border border-white/[0.14] text-white text-[11px] font-semibold flex items-center gap-1.5 tabular-nums cursor-pointer transition";
    } else {
        const q = STATE.quota || {};
        const remPct = Math.max(0, Math.min(100, Number(q.remaining_percent ?? 100)));
        const remStr = remPct >= 99.99 ? "%100" : (remPct <= 0 ? "%0" : `%${(Math.floor(remPct * 10) / 10).toFixed(1)}`);
        const dPct = Math.max(0, Math.min(100, Number(q.daily_remaining_percent ?? remPct)));
        const wPct = Math.max(0, Math.min(100, Number(q.weekly_remaining_percent ?? remPct)));
        const planTitle = q.plan_name || "Aethel Free";
        const pctColor = remPct <= 15 ? "text-rose-400" : (remPct <= 35 ? "text-amber-300" : "text-emerald-400");
        const barColor = remPct <= 15 ? "bg-rose-400" : (remPct <= 35 ? "bg-amber-400" : "bg-emerald-400");
        const uCred = document.getElementById("userCredits");
        const uCredMob = document.getElementById("userCreditsMobile");
        if (uCred) {
            uCred.innerText = remStr;
            uCred.className = `font-semibold tabular-nums ${pctColor}`;
        }
        if (uCredMob) {
            uCredMob.innerText = remStr;
            uCredMob.className = `font-semibold tabular-nums ${pctColor}`;
        }
        if (deskLbl) deskLbl.innerText = planTitle;
        if (quotaFill) {
            quotaFill.style.width = `${remPct}%`;
            quotaFill.className = `h-full rounded-full transition-all duration-300 ${barColor}`;
        }
        const tip = `${planTitle} · Günlük Kalan: %${dPct.toFixed(1)} · Haftalık Kalan: %${wPct.toFixed(1)}`;
        if (deskBox) {
            deskBox.title = tip;
            deskBox.className = "w-full px-3 py-2 rounded-xl bg-[#202226] hover:bg-[#2a2d33] border border-white/[0.08] hover:border-white/20 text-[#eceef1] text-xs font-medium flex flex-col gap-1.5 cursor-pointer transition";
        }
        if (mobBox) {
            mobBox.title = tip;
            mobBox.className = "px-2.5 h-7 rounded-full bg-[#202226] hover:bg-[#2a2d33] border border-white/[0.08] text-[#eceef1] text-[11px] font-semibold flex items-center gap-1.5 tabular-nums cursor-pointer transition";
        }
    }
    document.getElementById("userNameBadge").innerText = STATE.user.persona_name || STATE.user.username;
    const avImg = document.getElementById("userAvatarImg");
    const avFb = document.getElementById("userAvatarFallback");
    if (avImg && avFb) {
        if (STATE.user.avatar_url) {
            avImg.src = stripQueryParams(STATE.user.avatar_url);
            avImg.classList.remove("hidden");
            avFb.classList.add("hidden");
        } else {
            avImg.classList.add("hidden");
            avFb.classList.remove("hidden");
        }
    }
    document.getElementById("adminPanelBtn").classList.toggle("hidden", !isAdmin);
    document.getElementById("adminPanelBtnMobile").classList.toggle("hidden", !isAdmin);
}

function renderModels() {
    const chatModels = STATE.models.filter(m => m.type === "chat" && m.active);
    const imgModels = STATE.models.filter(m => m.type === "image" && m.active);
    const vidModels = STATE.models.filter(m => m.type === "video" && m.active);
    const isAdmin = STATE.user && STATE.user.role === "admin";

    const fillChat = (elId, list) => {
        const el = document.getElementById(elId);
        if (!el) return;
        const prev = el.value;
        el.innerHTML = list.map(m => {
            if (isAdmin) {
                const est = m.est_credits_per_1k || m.cost || 1;
                return `<option value="${escapeHtml(m.id)}">${escapeHtml(m.name)} (~${est} cr/1K)</option>`;
            }
            const tier = m.tier_badge ? ` · ${m.tier_badge}` : "";
            return `<option value="${escapeHtml(m.id)}">${escapeHtml(m.name)}${escapeHtml(tier)}</option>`;
        }).join("");
        if (prev && list.some(m => m.id === prev)) el.value = prev;
    };
    const fillMedia = (elId, list, useEditCost = false) => {
        const el = document.getElementById(elId);
        if (!el) return;
        const prev = el.value;
        el.innerHTML = list.map(m => {
            if (isAdmin) {
                const c = useEditCost ? (m.edit_cost || m.cost || 1) : (m.cost || 1);
                return `<option value="${escapeHtml(m.id)}">${escapeHtml(m.name)} (${c} cr)</option>`;
            }
            const tier = m.tier_badge ? ` · ${m.tier_badge}` : "";
            return `<option value="${escapeHtml(m.id)}">${escapeHtml(m.name)}${escapeHtml(tier)}</option>`;
        }).join("");
        if (prev && list.some(m => m.id === prev)) el.value = prev;
    };

    fillChat("rpModelSelect", chatModels);
    fillChat("astModelSelect", chatModels);
    fillMedia("imgModelSelect", imgModels, false);
    fillMedia("i2iModelSelect", imgModels, true);
    fillMedia("vidModelSelect", vidModels, false);

    const imgTrn = STATE.trained_models.filter(t => t.type === "image_lora");
    const vidTrn = STATE.trained_models.filter(t => t.type === "video_lora");
    const memTrn = STATE.trained_models.filter(t => t.type === "memory_pack");

    const imgTrnEl = document.getElementById("imgTrainedSelect");
    if (imgTrnEl) imgTrnEl.innerHTML = `<option value="">-- LoRA Yok --</option>` + imgTrn.map(t => `<option value="${t.id}">${escapeHtml(t.name)}</option>`).join("");

    const vidTrnEl = document.getElementById("vidTrainedSelect");
    if (vidTrnEl) vidTrnEl.innerHTML = `<option value="">-- LoRA Yok --</option>` + vidTrn.map(t => `<option value="${t.id}">${escapeHtml(t.name)}</option>`).join("");

    const cTrnEl = document.getElementById("cTrainedModel");
    if (cTrnEl) cTrnEl.innerHTML = `<option value="">-- Hafıza Paketi Yok --</option>` + memTrn.map(t => `<option value="${t.id}">${escapeHtml(t.name)}</option>`).join("");
    syncModelPickerButtons();
    if (typeof populateAudioModelSelects === "function") populateAudioModelSelects();
    if (typeof upgradeAllNativeSelects === "function") upgradeAllNativeSelects(document);
}

/* Custom Model Picker UI (Replaces Native Browser <select> Popups) */
let MODEL_PICKER_CTX = null;
const MODEL_PICKER_META = {
    rpModelSelect: { type: "chat", title: "Roleplay Modeli", sub: "Roleplay oturumları için yapay zeka modelini seçin.", useEditCost: false },
    astModelSelect: { type: "chat", title: "Asistan Modeli", sub: "Asistan, Kod, Akıl Yürütme ve Belgeler için modeli seçin.", useEditCost: false },
    imgModelSelect: { type: "image", title: "Görsel Üretim Modeli", sub: "Görsel Stüdyo için model seçin.", useEditCost: false },
    i2iModelSelect: { type: "image", title: "Görsel Düzenleme (Img2Img) Modeli", sub: "Sohbet içi görsel düzenleme için model seçin.", useEditCost: true },
    vidModelSelect: { type: "video", title: "Video Üretim Modeli", sub: "Video Stüdyo için model seçin.", useEditCost: false }
};

function syncModelPickerButtons() {
    const isAdmin = STATE.user && STATE.user.role === "admin";
    Object.keys(MODEL_PICKER_META).forEach(selId => {
        const sel = document.getElementById(selId);
        const lbl = document.getElementById(selId + "Label");
        if (!sel || !lbl) return;
        const m = (STATE.models || []).find(x => x.id === sel.value);
        if (!m) {
            lbl.innerText = "Model Seç";
            return;
        }
        const meta = MODEL_PICKER_META[selId];
        if (!isAdmin) {
            lbl.innerText = m.name;
        } else if (m.type === "chat") {
            const est = m.est_credits_per_1k || m.cost || 1;
            lbl.innerText = `${m.name} · ~${est} kr`;
        } else {
            const c = meta.useEditCost ? (m.edit_cost || m.cost || 1) : (m.cost || 1);
            lbl.innerText = `${m.name} · ${c} kr`;
        }
    });
}

function openModelPicker(selectId) {
    const meta = MODEL_PICKER_META[selectId];
    if (!meta) return;
    MODEL_PICKER_CTX = Object.assign({ selectId }, meta);
    const modal = document.getElementById("modelPickerModal");
    if (!modal) return;
    document.getElementById("modelPickerTitle").innerText = meta.title;
    document.getElementById("modelPickerSub").innerText = meta.sub;
    const searchInput = document.getElementById("modelPickerSearch");
    const searchWrap = document.getElementById("modelPickerSearchWrap");
    if (searchInput) searchInput.value = "";
    const listCount = (STATE.models || []).filter(m => m.type === meta.type && m.active).length;
    if (searchWrap) searchWrap.classList.toggle("hidden", listCount <= 5);
    renderModelPickerList();
    modal.classList.remove("hidden");
    modal.classList.add("flex");
}

function toggleLegacyModelsSection() {
    const sec = document.getElementById("legacyModelsDropdownList");
    const chev = document.getElementById("legacyModelsChev");
    if (!sec) return;
    const isHidden = sec.classList.toggle("hidden");
    if (chev) chev.style.transform = isHidden ? "rotate(0deg)" : "rotate(180deg)";
}

function renderModelPickerList() {
    if (!MODEL_PICKER_CTX) return;
    const box = document.getElementById("modelPickerList");
    if (!box) return;
    const isAdmin = STATE.user && STATE.user.role === "admin";
    const sel = document.getElementById(MODEL_PICKER_CTX.selectId);
    const activeId = sel ? sel.value : "";
    const q = (document.getElementById("modelPickerSearch")?.value || "").trim().toLowerCase();
    const list = (STATE.models || []).filter(m => {
        if (!m.active || m.type !== MODEL_PICKER_CTX.type) return false;
        if (!q) return true;
        const matchName = (m.name || "").toLowerCase().includes(q);
        const matchDesc = (m.short_desc || "").toLowerCase().includes(q);
        const matchId = isAdmin && (m.api_model_id || "").toLowerCase().includes(q);
        return matchName || matchDesc || matchId;
    }).sort((a, b) => (Number(a.sort_order ?? 100) - Number(b.sort_order ?? 100)) || String(a.name || "").localeCompare(String(b.name || "")));

    if (!list.length) {
        box.innerHTML = `<div class="text-xs text-[#6c727a] text-center py-8">Eşleşen aktif model yok. Admin panelinden model ekleyebilirsiniz.</div>`;
        return;
    }

    const renderCard = (m) => {
        const isSelected = m.id === activeId;
        const tags = Array.isArray(m.tags) ? m.tags : [];
        const noticeTag = m.license_notice ? `<span class="px-1.5 py-0.5 rounded-md bg-emerald-500/10 border border-emerald-400/20 text-[10px] font-medium text-emerald-300">${escapeHtml(m.license_notice)}</span>` : "";
        const descHtml = m.short_desc ? `<div class="text-[11.5px] text-[#9aa0a6] mt-0.5 leading-snug line-clamp-2">${escapeHtml(m.short_desc)}</div>` : "";
        const tagsHtml = (tags.length || m.license_notice)
            ? `<div class="flex flex-wrap gap-1 mt-1.5">${noticeTag}${tags.map(t => `<span class="px-1.5 py-0.5 rounded-md bg-white/[0.06] border border-white/[0.07] text-[10px] font-medium text-[#c4c7c5]">${escapeHtml(t)}</span>`).join("")}</div>`
            : "";
        let priceMain = "";
        let priceSub = "";
        if (!isAdmin) {
            priceMain = m.tier_badge || (m.is_proprietary_external ? "Harici" : "Aethel");
            priceSub = (m.capabilities && m.capabilities.supportsReasoning) ? "Akıl Yürütme" : "Dahil";
        } else if (m.type === "chat") {
            const est = m.est_credits_per_1k || m.cost || 1;
            const inK = m.credits_per_1k_input || est;
            const outK = m.credits_per_1k_output || est;
            priceMain = `~${est} cr/1K`;
            priceSub = `In ${inK} · Out ${outK}`;
        } else {
            const c = MODEL_PICKER_CTX.useEditCost ? (m.edit_cost || m.cost || 1) : (m.cost || 1);
            priceMain = `${c} cr`;
            priceSub = MODEL_PICKER_CTX.useEditCost ? "per edit" : "per unit";
        }
        const safeId = escapeHtml(m.id).replace(/'/g, "\\'");
        return `
        <button type="button" onclick="selectModelFromPicker('${safeId}')" class="w-full text-left p-3.5 rounded-2xl border transition flex items-center justify-between gap-3 cursor-pointer ${isSelected ? 'bg-[#a8c7fa]/10 border-[#a8c7fa]/45' : 'bg-[#131417] hover:bg-[#1c1e23] border-white/[0.07] hover:border-white/[0.15]'}">
            <div class="min-w-0 flex-1">
                <div class="flex items-center gap-2">
                    <span class="text-[13.5px] font-semibold truncate ${isSelected ? 'text-white' : 'text-[#eceef1]'}">${escapeHtml(m.name)}</span>
                    ${isSelected ? `<span class="shrink-0">${ICON.check}</span>` : ""}
                </div>
                ${descHtml}
                ${tagsHtml}
            </div>
            <div class="text-right shrink-0">
                <div class="text-xs font-semibold font-mono tabular-nums ${isSelected ? 'text-[#a8c7fa]' : 'text-[#eceef1]'}">${escapeHtml(priceMain)}</div>
                <div class="text-[10px] text-[#9aa0a6] tabular-nums mt-0.5">${escapeHtml(priceSub)}</div>
            </div>
        </button>`;
    };

    const primaryModels = list.filter(m => !m.is_legacy);
    const legacyModels = list.filter(m => Boolean(m.is_legacy));
    const hasActiveLegacy = legacyModels.some(m => m.id === activeId);
    const expandLegacy = Boolean(q) || hasActiveLegacy || primaryModels.length === 0;

    let html = primaryModels.map(renderCard).join("");
    if (legacyModels.length > 0) {
        html += `
        <div class="pt-2 mt-2 border-t border-white/[0.08]">
            <button type="button" onclick="toggleLegacyModelsSection()" class="w-full flex items-center justify-between px-3 py-2 rounded-xl bg-[#181a1f] hover:bg-[#22252c] border border-white/[0.08] text-xs font-semibold text-[#c4c7c5] cursor-pointer transition">
                <span>Eski Modeller (${legacyModels.length})</span>
                <svg id="legacyModelsChev" class="w-4 h-4 text-[#9aa0a6] transition-transform duration-200" style="transform: ${expandLegacy ? 'rotate(180deg)' : 'rotate(0deg)'};" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"/></svg>
            </button>
            <div id="legacyModelsDropdownList" class="${expandLegacy ? '' : 'hidden'} space-y-2 mt-2">
                ${legacyModels.map(renderCard).join("")}
            </div>
        </div>`;
    }
    box.innerHTML = html;
}

function selectModelFromPicker(modelId) {
    if (!MODEL_PICKER_CTX) return;
    const sel = document.getElementById(MODEL_PICKER_CTX.selectId);
    if (sel) {
        sel.value = modelId;
        sel.dispatchEvent(new Event("change", { bubbles: true }));
    }
    syncModelPickerButtons();
    closeModelPicker();
}

function closeModelPicker() {
    const modal = document.getElementById("modelPickerModal");
    if (!modal) return;
    modal.classList.add("hidden");
    modal.classList.remove("flex");
    MODEL_PICKER_CTX = null;
}

function switchAuthMode(mode) {
    const isReg = (mode === "register");
    STATE.authMode = isReg ? "register" : "login";
    const loginBtn = document.getElementById("authModeLoginBtn");
    const regBtn = document.getElementById("authModeRegisterBtn");
    const notice = document.getElementById("authRegisterNotice");
    const submitBtn = document.getElementById("authSubmitBtn");
    const footer = document.getElementById("authLoginFooter");
    const errEl = document.getElementById("authError");
    if (errEl) errEl.classList.add("hidden");
    if (loginBtn) loginBtn.className = `py-2 rounded-xl text-xs transition ${!isReg ? 'font-semibold bg-[#23262d] text-white shadow-sm' : 'font-medium text-[#9aa0a6] hover:text-white'}`;
    if (regBtn) regBtn.className = `py-2 rounded-xl text-xs transition ${isReg ? 'font-semibold bg-[#23262d] text-white shadow-sm' : 'font-medium text-[#9aa0a6] hover:text-white'}`;
    if (notice) notice.classList.toggle("hidden", !isReg);
    if (footer) footer.classList.toggle("hidden", isReg);
    if (submitBtn) submitBtn.innerText = isReg ? "Hesap Oluştur" : "Giriş Yap";
}

function readLocalPreferences() {
    try {
        const raw = localStorage.getItem("aethel_user_prefs");
        return raw ? JSON.parse(raw) : {};
    } catch (e) { return {}; }
}

function applyUserPreferences() {
    const localPrefs = readLocalPreferences();
    const serverPrefs = (STATE.user && STATE.user.preferences) ? STATE.user.preferences : {};
    const prefs = Object.assign({}, localPrefs, serverPrefs);

    const selectIfAvailable = (elId, val) => {
        if (!val) return;
        const el = document.getElementById(elId);
        if (!el) return;
        const exists = Array.from(el.options).some(o => o.value === val);
        if (exists) el.value = val;
    };

    selectIfAvailable("rpModelSelect", prefs.rp_model_id);
    selectIfAvailable("rpMemoryKeepRecent", prefs.rp_memory_keep_recent !== undefined && prefs.rp_memory_keep_recent !== null ? String(prefs.rp_memory_keep_recent) : "");
    selectIfAvailable("rpContextLimit", prefs.rp_context_limit ? String(prefs.rp_context_limit) : "");
    selectIfAvailable("rpImageDetail", prefs.rp_image_detail);
    if (prefs.rp_temp !== undefined && prefs.rp_temp !== null && document.getElementById("rpTemp")) {
        document.getElementById("rpTemp").value = prefs.rp_temp;
        const rtv = document.getElementById("rpTempVal");
        if (rtv) rtv.innerText = parseFloat(prefs.rp_temp).toFixed(2);
    }
    selectIfAvailable("astModelSelect", prefs.ast_model_id);
    selectIfAvailable("astMaxTokens", prefs.ast_max_tokens ? String(prefs.ast_max_tokens) : "");
    selectIfAvailable("astContextLimit", prefs.ast_context_limit ? String(prefs.ast_context_limit) : "");
    selectIfAvailable("astImageDetail", prefs.ast_image_detail);
    if (prefs.ast_temp !== undefined && prefs.ast_temp !== null && document.getElementById("astTemp")) {
        document.getElementById("astTemp").value = prefs.ast_temp;
        const tv = document.getElementById("astTempVal");
        if (tv) tv.innerText = parseFloat(prefs.ast_temp).toFixed(2);
    }
    if (typeof prefs.ast_code_mode === "boolean" && document.getElementById("astCodeMode")) {
        document.getElementById("astCodeMode").checked = prefs.ast_code_mode;
    }
    if (typeof prefs.ast_web_search === "boolean" && document.getElementById("astWebSearch")) {
        document.getElementById("astWebSearch").checked = prefs.ast_web_search;
    }
    if (typeof prefs.ast_auto_media === "boolean" && document.getElementById("astAutoMedia")) {
        document.getElementById("astAutoMedia").checked = prefs.ast_auto_media;
    }
    if (prefs.ast_reasoning_level !== undefined && prefs.ast_reasoning_level !== null) {
        STATE.astReasoningLevel = Math.max(1, Math.min(6, parseInt(prefs.ast_reasoning_level, 10) || 2));
    }
    if (document.getElementById("astAppMode")) {
        const hasPref = (typeof prefs.ast_app_mode === "boolean");
        const appOn = hasPref ? prefs.ast_app_mode : (typeof AethelLocalFS !== "undefined" && AethelLocalFS.isNativeAppEnv());
        document.getElementById("astAppMode").checked = appOn;
        STATE.astAppMode = appOn;
    }
    syncModelPickerButtons();
    if (typeof syncReasoningButton === "function") syncReasoningButton();
    if (typeof syncOptionPickerButton === "function") {
        document.querySelectorAll("select").forEach(s => syncOptionPickerButton(s));
    }
}

function saveUserPreferences() {
    const prefs = {
        rp_model_id: document.getElementById("rpModelSelect")?.value || "",
        rp_memory_keep_recent: parseInt(document.getElementById("rpMemoryKeepRecent")?.value ?? "12", 10),
        rp_context_limit: parseInt(document.getElementById("rpContextLimit")?.value || "16384", 10),
        rp_temp: parseFloat(document.getElementById("rpTemp")?.value || "0.85"),
        rp_image_detail: document.getElementById("rpImageDetail")?.value || "auto",
        ast_model_id: document.getElementById("astModelSelect")?.value || "",
        ast_temp: parseFloat(document.getElementById("astTemp")?.value || "0.70"),
        ast_max_tokens: parseInt(document.getElementById("astMaxTokens")?.value || "4096", 10),
        ast_context_limit: parseInt(document.getElementById("astContextLimit")?.value || "16384", 10),
        ast_image_detail: document.getElementById("astImageDetail")?.value || "auto",
        ast_code_mode: Boolean(document.getElementById("astCodeMode")?.checked),
        ast_web_search: Boolean(document.getElementById("astWebSearch")?.checked),
        ast_auto_media: Boolean(document.getElementById("astAutoMedia")?.checked),
        ast_reasoning_level: STATE.astReasoningLevel || 2,
        ast_app_mode: Boolean(document.getElementById("astAppMode")?.checked)
    };
    try { localStorage.setItem("aethel_user_prefs", JSON.stringify(prefs)); } catch (e) {}
    if (STATE.user) STATE.user.preferences = prefs;
    if (STATE._prefsTimer) clearTimeout(STATE._prefsTimer);
    STATE._prefsTimer = setTimeout(() => {
        if (!STATE.user) return;
        fetch("/api/user/preferences", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(prefs)
        }).catch(() => {});
    }, 300);
}

function insertCommand(cmd, target = "dm") {
    const input = document.getElementById("dmInput");
    if (!input) return;
    input.value = cmd;
    input.focus();
}

function switchTab(tab) {
    if (tab === "global") tab = "dm";
    STATE.activeTab = tab; closeMobileDrawer();
    const titles = { assistant: "Yapay Zeka Asistanı", rp: "Yapay Zeka Roleplay", dm: "Mesajlar", image: "Görsel Stüdyo", video: "Video Stüdyo", audio: "Ses & Müzik", studio: "Karakterler ve LoRA" };
    const hdrTitle = document.getElementById("mobileHeaderTitle");
    if (hdrTitle) hdrTitle.innerText = titles[tab] || "Aethel";

    const drawerBtn = document.getElementById("mobileDrawerBtn");
    if (drawerBtn) {
        if (["rp", "assistant", "dm"].includes(tab)) drawerBtn.classList.remove("hidden");
        else drawerBtn.classList.add("hidden");
    }

    ["assistant", "rp", "dm", "image", "video", "audio", "studio"].forEach(t => {
        const sec = document.getElementById("tab_" + t);
        const pcBtn = document.getElementById("tabBtn_" + t);
        const mobBtn = document.getElementById("mTabBtn_" + t);
        if (sec) { sec.classList.add("hidden"); sec.classList.remove("flex"); }
        if (pcBtn) pcBtn.classList.toggle("nav-item-active", t === tab);
        if (mobBtn) mobBtn.classList.toggle("mob-nav-item-active", t === tab);
    });

    const target = document.getElementById("tab_" + tab);
    if (target) { target.classList.remove("hidden"); if (["rp", "assistant", "dm"].includes(tab)) target.classList.add("flex"); }

    if (dmPollInterval) { clearInterval(dmPollInterval); dmPollInterval = null; }

    if (tab === 'dm') { loadDmContacts(); loadDmMessages(); dmPollInterval = setInterval(() => { loadDmMessages(); loadDmContacts(); }, 3500); }
    else if (tab === 'image' || tab === 'video') { renderMediaGalleries(); }
    else if (tab === 'audio' && typeof initAudioStudio === "function") { initAudioStudio(); }
}

function toggleAuthResetMode(show) {
    const cred = document.getElementById("authCredentialsWrap");
    const rst = document.getElementById("authResetWrap");
    const err = document.getElementById("resetError");
    if (err) err.classList.add("hidden");
    if (cred) cred.classList.toggle("hidden", !!show);
    if (rst) rst.classList.toggle("hidden", !show);
    if (show) document.getElementById("resetUser")?.focus();
}

async function submitPasswordReset() {
    const username = (document.getElementById("resetUser")?.value || "").trim();
    const recovery_key = (document.getElementById("resetRecoveryKey")?.value || "").trim();
    const new_password = (document.getElementById("resetNewPass")?.value || "").trim();
    const errEl = document.getElementById("resetError");
    if (errEl) errEl.classList.add("hidden");
    if (!username || !recovery_key || !new_password) {
        if (errEl) { errEl.innerText = "Tüm alanlar zorunludur."; errEl.classList.remove("hidden"); }
        return;
    }
    const res = await fetch("/api/auth/reset-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, recovery_key, new_password })
    });
    const data = await res.json();
    if (!res.ok || data.error) {
        if (errEl) { errEl.innerText = data.error || "Parola sıfırlanamadı."; errEl.classList.remove("hidden"); }
        return;
    }
    document.getElementById("resetRecoveryKey").value = "";
    document.getElementById("resetNewPass").value = "";
    document.getElementById("authUser").value = username;
    toggleAuthResetMode(false);
    if (data.new_recovery_key) {
        openRecoveryKeyModal(data.new_recovery_key, "Parola Güncellendi — Yeni Anahtarınızı Kaydedin");
    }
}

function openRecoveryKeyModal(keyValue, titleText = "Kurtarma Anahtarınızı Kaydedin") {
    const modal = document.getElementById("recoveryKeyModal");
    if (!modal) return;
    document.getElementById("recoveryKeyModalTitle").innerText = titleText;
    document.getElementById("recoveryKeyValue").innerText = keyValue;
    document.getElementById("recoveryKeyGenerateView").classList.add("hidden");
    document.getElementById("recoveryKeyDisplayView").classList.remove("hidden");
    modal.classList.remove("hidden");
    modal.classList.add("flex");
}

function openMissingRecoveryKeyModal() {
    const modal = document.getElementById("recoveryKeyModal");
    if (!modal) return;
    document.getElementById("recoveryKeyModalTitle").innerText = "Hesabınızı Koruyun";
    document.getElementById("recoveryKeyDisplayView").classList.add("hidden");
    document.getElementById("recoveryKeyGenerateView").classList.remove("hidden");
    modal.classList.remove("hidden");
    modal.classList.add("flex");
}

async function generateMissingRecoveryKey() {
    const btn = document.getElementById("btnGenRecoveryKey");
    if (btn) { btn.disabled = true; btn.innerText = "Oluşturuluyor..."; }
    try {
        const res = await fetch("/api/auth/generate-recovery-key", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({})
        });
        const data = await res.json();
        if (!res.ok || data.error) return alert(data.error || "Kurtarma anahtarı oluşturulamadı.");
        if (STATE.user) {
            STATE.user.needs_recovery_key = false;
            STATE.user.has_recovery_key = true;
        }
        openRecoveryKeyModal(data.recovery_key, "Tek Kullanımlık Kurtarma Anahtarınızı Kaydedin");
    } catch (e) {
        alert("Hata: " + e.message);
    } finally {
        if (btn) { btn.disabled = false; btn.innerText = "Kurtarma Anahtarı Oluştur"; }
    }
}

function copyRecoveryKey(btnEl) {
    const val = (document.getElementById("recoveryKeyValue")?.innerText || "").trim();
    if (!val) return;
    copyTextToClipboard(val, null);
    if (btnEl) {
        const prev = btnEl.innerText;
        btnEl.innerText = "Kopyalandı";
        setTimeout(() => { btnEl.innerText = prev; }, 1600);
    }
}

function closeRecoveryKeyModal() {
    const modal = document.getElementById("recoveryKeyModal");
    if (!modal) return;
    modal.classList.add("hidden");
    modal.classList.remove("flex");
    document.getElementById("recoveryKeyValue").innerText = "XXXX-XXXX-XXXX-XXXX";
}

/* Module 6: Admin Credit Popover / User Subscription Redirect */
function getActiveModelCostText() {
    let selId = "rpModelSelect";
    if (STATE.activeTab === "assistant") selId = "astModelSelect";
    else if (STATE.activeTab === "image") selId = "imgModelSelect";
    else if (STATE.activeTab === "video") selId = "vidModelSelect";
    const mid = document.getElementById(selId)?.value;
    const m = (STATE.models || []).find(x => x.id === mid);
    if (!m) return "Model seçin";
    if (!STATE.user || STATE.user.role !== "admin") return m.name;
    if (m.type === "chat") {
        const inK = m.credits_per_1k_input || m.est_credits_per_1k || m.cost || 1;
        const outK = m.credits_per_1k_output || m.est_credits_per_1k || m.cost || 1;
        return `${m.name}: ~${m.est_credits_per_1k || m.cost} kr/1K (Giriş ${inK} · Çıkış ${outK})`;
    }
    return `${m.name}: ${m.cost || 1} kr / birim`;
}

async function openCreditPopover() {
    if (!STATE.user) return;
    if (STATE.user.role !== "admin" && typeof openSubscriptionModal === "function") {
        return openSubscriptionModal();
    }
    const modal = document.getElementById("creditPopoverModal");
    const balEl = document.getElementById("creditPopBalance");
    const costEl = document.getElementById("creditPopActiveCost");
    const txEl = document.getElementById("creditPopTxList");
    const subEl = document.getElementById("creditPopSub");
    if (!modal) return;

    costEl.innerText = getActiveModelCostText();
    if (STATE.user.role === "admin") {
        balEl.innerText = "Sınırsız (Yönetici)";
        subEl.innerText = (STATE.venice_balance !== null && STATE.venice_balance !== undefined)
            ? `Venice Bakiyesi: $${Number(STATE.venice_balance).toFixed(2)}`
            : "Yönetici sınırsız kullanım";
    } else {
        balEl.innerText = `${Number(STATE.user.credits || 0).toLocaleString()} kr`;
        subEl.innerText = "Gerçek zamanlı token ve medya kullanımı";
    }
    txEl.innerHTML = `<div class="text-xs text-[#6c727a] p-2">Son kullanımlar yükleniyor...</div>`;
    modal.classList.remove("hidden");
    modal.classList.add("flex");

    try {
        const res = await fetch("/api/user/credit-summary?t=" + Date.now(), { cache: "no-store" });
        const data = await res.json();
        if (res.ok && data.success) {
            if (data.is_admin) {
                STATE.venice_balance = data.venice_balance;
                balEl.innerText = "Sınırsız (Yönetici)";
                if (data.venice_balance !== null && data.venice_balance !== undefined) {
                    subEl.innerText = `Venice Bakiyesi: $${Number(data.venice_balance).toFixed(2)}`;
                }
            } else {
                STATE.user.credits = data.credits;
                balEl.innerText = `${Number(data.credits || 0).toLocaleString()} kr`;
                renderHeader();
            }
            const txs = data.recent_transactions || [];
            if (!txs.length) {
                txEl.innerHTML = `<div class="text-xs text-[#6c727a] p-2">Henüz işlem yok.</div>`;
            } else {
                txEl.innerHTML = txs.map(t => {
                    const inTok = t.input_tokens || t.prompt_tokens || 0;
                    const outTok = t.output_tokens || t.completion_tokens || 0;
                    const detail = t.media_count
                        ? `${t.media_count} medya`
                        : `${inTok} giriş / ${outTok} çıkış tok`;
                    return `
                    <div class="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-[#131417] border border-white/[0.06] text-xs">
                        <div class="min-w-0">
                            <div class="font-medium text-[#eceef1] truncate">${escapeHtml(t.model || t.action || 'Kullanım')}</div>
                            <div class="text-[10.5px] text-[#9aa0a6]">${escapeHtml(detail)} · ${escapeHtml(t.timestamp || '')}</div>
                        </div>
                        <span class="font-mono font-semibold text-[#a8c7fa] shrink-0">-${Number(t.credits_charged || 0).toLocaleString()} kr</span>
                    </div>`;
                }).join("");
            }
        }
    } catch (e) {
        txEl.innerHTML = `<div class="text-xs text-[#f28b82] p-2">İşlemler yüklenemedi.</div>`;
    }
}

function closeCreditPopover() {
    const modal = document.getElementById("creditPopoverModal");
    if (!modal) return;
    modal.classList.add("hidden");
    modal.classList.remove("flex");
}

/* Module 5: Shared In-Chat Img2Img Edit Modal (Assistant & Messages) */
let I2I_CTX = null;
function openImg2ImgModal(ctx) {
    I2I_CTX = ctx;
    const modal = document.getElementById("img2imgModal");
    if (!modal) return;
    const rawSrc = ctx.sourceUrl || "";
    document.getElementById("i2iPreviewThumb").src = /^https?:\/\//i.test(rawSrc) || rawSrc.startsWith("data:") ? rawSrc : stripQueryParams(rawSrc);
    document.getElementById("i2iPrompt").value = "";
    document.getElementById("i2iStrength").value = "0.65";
    document.getElementById("i2iStrengthVal").innerText = "0.65";
    modal.classList.remove("hidden");
    modal.classList.add("flex");
    setTimeout(() => document.getElementById("i2iPrompt")?.focus(), 40);
}

function closeImg2ImgModal() {
    const modal = document.getElementById("img2imgModal");
    if (!modal) return;
    modal.classList.add("hidden");
    modal.classList.remove("flex");
    I2I_CTX = null;
}

async function submitImg2ImgModal() {
    if (!I2I_CTX) return;
    const prompt = (document.getElementById("i2iPrompt")?.value || "").trim();
    if (!prompt) return alert("Lütfen düzenleme talimatı girin.");
    const strength = parseFloat(document.getElementById("i2iStrength")?.value || "0.65");
    const model_id = document.getElementById("i2iModelSelect")?.value || "";
    const btn = document.getElementById("i2iSubmitBtn");
    if (btn) { btn.disabled = true; btn.innerText = "Düzenleniyor..."; }

    try {
        if (I2I_CTX.scope === "ast") {
            const res = await fetch("/api/assistant/img2img", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    chat_id: STATE.activeAstChat ? STATE.activeAstChat.id : null,
                    file_id: I2I_CTX.fileId || "",
                    source_url: I2I_CTX.sourceUrl || "",
                    prompt,
                    strength,
                    model_id
                })
            });
            const data = await res.json();
            if (!res.ok || data.error) return alert(data.error || "Görsel düzenlenemedi.");
            if (data.chat) {
                const idx = STATE.assistant_chats.findIndex(c => c.id === data.chat.id);
                if (idx > -1) STATE.assistant_chats[idx] = data.chat;
                else STATE.assistant_chats.unshift(data.chat);
                STATE.activeAstChat = data.chat;
            }
            if (data.media) { STATE.media.unshift(data.media); renderMediaGalleries(); }
            if (data.credits !== undefined) STATE.user.credits = data.credits;
            renderHeader();
            renderAssistantSidebar();
            renderAssistantMessages();
            closeImg2ImgModal();
        } else if (I2I_CTX.scope === "dm") {
            const res = await fetch("/api/dm/img2img", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    target_user: STATE.activeDmUser || "",
                    group_id: STATE.activeDmGroup || "",
                    source_url: I2I_CTX.sourceUrl || "",
                    prompt,
                    strength,
                    model_id
                })
            });
            const data = await res.json();
            if (!res.ok || data.error) return alert(data.error || "Görsel düzenlenemedi.");
            if (data.credits !== undefined) STATE.user.credits = data.credits;
            renderHeader();
            loadDmMessages();
            loadDmContacts();
            closeImg2ImgModal();
        }
    } catch (e) {
        alert("Bağlantı hatası: " + e.message);
    } finally {
        if (btn) { btn.disabled = false; btn.innerText = "Düzenlemeyi Uygula"; }
    }
}

async function verifyAccessKeyGate() {
    const access_key = (document.getElementById("authAccessKey")?.value || "").trim();
    const errEl = document.getElementById("authKeyError");
    if (errEl) errEl.classList.add("hidden");
    if (!access_key) {
        if (errEl) { errEl.innerText = "Lütfen erişim anahtarını girin."; errEl.classList.remove("hidden"); }
        return;
    }
    const res = await fetch("/api/auth/verify-key", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ access_key, device_id: getDeviceId() })
    });
    const data = await res.json();
    if (data.error) {
        if (errEl) { errEl.innerText = data.error; errEl.classList.remove("hidden"); }
        return;
    }
    if (data.device_token) localStorage.setItem("aethel_device_id", data.device_token);
    STATE.device_authorized = true;
    document.getElementById("authKeyGateWrap")?.classList.add("hidden");
    document.getElementById("authCredentialsWrap")?.classList.remove("hidden");
    document.getElementById("authUser")?.focus();
}

async function submitAuth(mode) {
    const username = document.getElementById("authUser").value;
    const password = document.getElementById("authPass").value;
    const access_key = (document.getElementById("authAccessKey")?.value || "").trim();
    const errEl = document.getElementById("authError"); errEl.classList.add("hidden");
    const res = await fetch(`/api/auth/${mode}`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ username, password, access_key, device_id: getDeviceId() })
    });
    const data = await res.json();
    if (data.need_access_key) {
        document.getElementById("authKeyGateWrap")?.classList.remove("hidden");
        document.getElementById("authCredentialsWrap")?.classList.add("hidden");
    }
    if (data.error) { errEl.innerText = data.error; errEl.classList.remove("hidden"); return; }
    if (data.device_token) localStorage.setItem("aethel_device_id", data.device_token);
    const regRecoveryKey = data.recovery_key || "";
    if (regRecoveryKey) STATE._recoveryKeyPrompted = true;
    await loadInit();
    if (regRecoveryKey) {
        openRecoveryKeyModal(regRecoveryKey, "Kayıt Tamamlandı — Kurtarma Anahtarını Kaydedin");
    }
}
async function logout() {
    await fetch("/api/auth/logout", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ device_id: getDeviceId() })
    });
    location.reload();
}
function openPersonaModal() {
    document.getElementById("pNameInput").value = STATE.user.persona_name || STATE.user.username;
    document.getElementById("pDescInput").value = STATE.user.persona_desc || "";
    const dirEl = document.getElementById("pShowInDirectory");
    if (dirEl) dirEl.checked = STATE.user.show_in_directory !== false;
    document.getElementById("personaModal").classList.remove("hidden"); document.getElementById("personaModal").classList.add("flex");
}
function closePersonaModal() { document.getElementById("personaModal").classList.add("hidden"); document.getElementById("personaModal").classList.remove("flex"); }
async function savePersona() {
    const show_in_directory = document.getElementById("pShowInDirectory") ? document.getElementById("pShowInDirectory").checked : true;
    await fetch("/api/user/persona", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
            persona_name: document.getElementById("pNameInput").value,
            persona_desc: document.getElementById("pDescInput").value,
            show_in_directory
        })
    });
    closePersonaModal(); await loadInit();
}

/* Comprehensive Settings Modal & Data Saving Privacy Controls */
let SETTINGS_AVATAR_DATA = null;

function openSettingsModal(tab = "profile") {
    if (!STATE.user) return;
    SETTINGS_AVATAR_DATA = null;
    const modal = document.getElementById("settingsModal");
    if (!modal) return;

    const avUrl = STATE.user.avatar_url || "";
    const prev = document.getElementById("setAvatarPreview");
    const fb = document.getElementById("setAvatarFallback");
    if (prev && fb) {
        if (avUrl) {
            prev.src = stripQueryParams(avUrl);
            prev.classList.remove("hidden");
            fb.classList.add("hidden");
        } else {
            prev.classList.add("hidden");
            fb.classList.remove("hidden");
        }
    }

    document.getElementById("setDisplayName").value = STATE.user.persona_name || STATE.user.username || "";
    document.getElementById("setBio").value = STATE.user.bio || "";
    document.getElementById("setPersonaDesc").value = STATE.user.persona_desc || "";
    document.getElementById("setShowInDirectory").checked = STATE.user.show_in_directory !== false;

    const saveOn = STATE.user.save_data_enabled !== false;
    document.getElementById("setSaveDataEnabled").checked = saveOn;
    updateSaveDataBadge(saveOn);

    const prefs = STATE.user.preferences || {};
    if (document.getElementById("setDefaultRatio")) {
        document.getElementById("setDefaultRatio").value = prefs.default_aspect_ratio || "1:1";
    }
    if (document.getElementById("setAutoMediaDefault")) {
        document.getElementById("setAutoMediaDefault").checked = prefs.ast_auto_media !== false;
    }
    if (document.getElementById("setCompactMode")) {
        document.getElementById("setCompactMode").checked = Boolean(prefs.compact_mode);
    }
    if (document.getElementById("setSmoothAnim")) {
        document.getElementById("setSmoothAnim").checked = prefs.smooth_animations !== false;
    }

    if (document.getElementById("setAstCustomInstructions")) {
        document.getElementById("setAstCustomInstructions").value = STATE.user.assistant_custom_instructions || "";
    }
    const uMem = STATE.user.assistant_memory || { enabled: false, content: "", max_chars: 1000 };
    if (document.getElementById("setAstMemoryEnabled")) {
        document.getElementById("setAstMemoryEnabled").checked = Boolean(uMem.enabled);
    }
    if (document.getElementById("setAstMemoryContent")) {
        document.getElementById("setAstMemoryContent").value = (uMem.content || "").slice(0, 1000);
        updateAstMemoryCounterUI();
    }

    switchSettingsTab(tab);
    modal.classList.remove("hidden");
    modal.classList.add("flex");
}

function closeSettingsModal() {
    const modal = document.getElementById("settingsModal");
    if (!modal) return;
    modal.classList.add("hidden");
    modal.classList.remove("flex");
    SETTINGS_AVATAR_DATA = null;
}

function switchSettingsTab(tab) {
    ["profile", "privacy", "prefs", "apps"].forEach(t => {
        const body = document.getElementById("setTab_" + t);
        const btn = document.getElementById("setTabBtn_" + t);
        if (body) body.classList.toggle("hidden", t !== tab);
        if (btn) btn.className = `py-1.5 rounded-xl text-xs transition ${t === tab ? 'font-semibold bg-[#23262d] text-white' : 'font-medium text-[#9aa0a6] hover:text-white'}`;
    });
}

async function triggerSettingsPwaInstall() {
    if (window.__aethelInstallPrompt) {
        await window.installAethelApp();
        return;
    }
    const hint = document.getElementById("setPwaHint");
    if (hint) hint.classList.remove("hidden");
}

function handleSettingsAvatarUpload(input) {
    const file = input.files && input.files[0];
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
        alert("Profil fotoğrafı 5 MB altında olmalıdır.");
        return;
    }
    const reader = new FileReader();
    reader.onload = () => {
        SETTINGS_AVATAR_DATA = reader.result;
        const prev = document.getElementById("setAvatarPreview");
        const fb = document.getElementById("setAvatarFallback");
        if (prev && fb) {
            prev.src = reader.result;
            prev.classList.remove("hidden");
            fb.classList.add("hidden");
        }
    };
    reader.readAsDataURL(file);
    input.value = "";
}

function removeSettingsAvatar() {
    SETTINGS_AVATAR_DATA = "";
    const prev = document.getElementById("setAvatarPreview");
    const fb = document.getElementById("setAvatarFallback");
    if (prev && fb) {
        prev.src = "";
        prev.classList.add("hidden");
        fb.classList.remove("hidden");
    }
}

function updateSaveDataBadge(enabled) {
    const badge = document.getElementById("setSaveDataStatusBadge");
    if (!badge) return;
    if (enabled) {
        badge.className = "text-[11px] px-3 py-2 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300";
        badge.innerText = "Veri kaydetme açık. Sohbetleriniz ve oturum dosyalarınız oturumlar arasında korunur.";
    } else {
        badge.className = "text-[11px] px-3 py-2 rounded-xl bg-amber-500/10 border border-amber-400/25 text-amber-200";
        badge.innerText = "Uyarı: Veri kaydetme KAPALI. Uygulamayı kapattığınızda tüm etkinlik verileriniz kalıcı olarak silinir.";
    }
}

function onSaveDataToggleChange(cb) {
    if (!cb.checked) {
        const warn = document.getElementById("saveDataWarnModal");
        if (warn) {
            warn.classList.remove("hidden");
            warn.classList.add("flex");
        }
    } else {
        updateSaveDataBadge(true);
    }
}

function cancelDisableSaveData() {
    const cb = document.getElementById("setSaveDataEnabled");
    if (cb) cb.checked = true;
    updateSaveDataBadge(true);
    const warn = document.getElementById("saveDataWarnModal");
    if (warn) { warn.classList.add("hidden"); warn.classList.remove("flex"); }
}

function confirmDisableSaveData() {
    const cb = document.getElementById("setSaveDataEnabled");
    if (cb) cb.checked = false;
    updateSaveDataBadge(false);
    const warn = document.getElementById("saveDataWarnModal");
    if (warn) { warn.classList.add("hidden"); warn.classList.remove("flex"); }
}

function updateAstMemoryCounterUI() {
    const ta = document.getElementById("setAstMemoryContent");
    const cnt = document.getElementById("setAstMemoryCount");
    const warn = document.getElementById("setAstMemoryWarn");
    if (!ta) return;
    if (ta.value.length > 1000) ta.value = ta.value.slice(0, 1000);
    const len = ta.value.length;
    if (cnt) {
        cnt.innerText = `${len} / 1000`;
        cnt.className = `text-[11px] font-mono tabular-nums ${len >= 1000 ? 'text-rose-400 font-semibold' : (len >= 900 ? 'text-amber-300 font-semibold' : 'text-[#9aa0a6]')}`;
    }
    if (warn) {
        if (len >= 1000) {
            warn.innerText = "Kişisel hafıza tamamen doldu (1000/1000)! Yeni bilgiler eklenebilmesi için gereksiz satırları kısaltın.";
            warn.classList.remove("hidden");
        } else if (len >= 900) {
            warn.innerText = `Kişisel hafıza dolmak üzere (${len}/1000 karakter).`;
            warn.classList.remove("hidden");
        } else {
            warn.classList.add("hidden");
        }
    }
}

function clearAstPersonalMemory() {
    const ta = document.getElementById("setAstMemoryContent");
    if (ta) {
        ta.value = "";
        updateAstMemoryCounterUI();
    }
}

async function saveUserSettings() {
    const btn = document.getElementById("setSaveBtn");
    if (btn) { btn.disabled = true; btn.innerText = "Kaydediliyor..."; }
    try {
        const memContentEl = document.getElementById("setAstMemoryContent");
        const payload = {
            persona_name: document.getElementById("setDisplayName")?.value || "",
            bio: document.getElementById("setBio")?.value || "",
            persona_desc: document.getElementById("setPersonaDesc")?.value || "",
            show_in_directory: document.getElementById("setShowInDirectory")?.checked ?? true,
            save_data_enabled: document.getElementById("setSaveDataEnabled")?.checked ?? true,
            default_aspect_ratio: document.getElementById("setDefaultRatio")?.value || "1:1",
            ast_auto_media: document.getElementById("setAutoMediaDefault")?.checked ?? true,
            compact_mode: document.getElementById("setCompactMode")?.checked ?? false,
            smooth_animations: document.getElementById("setSmoothAnim")?.checked ?? true,
            assistant_custom_instructions: document.getElementById("setAstCustomInstructions")?.value || "",
            assistant_memory: {
                enabled: Boolean(document.getElementById("setAstMemoryEnabled")?.checked),
                content: (memContentEl ? memContentEl.value : "").slice(0, 1000)
            }
        };
        if (SETTINGS_AVATAR_DATA !== null) {
            payload.avatar_data = SETTINGS_AVATAR_DATA;
        }
        const res = await fetch("/api/user/settings", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok || data.error) return alert(data.error || "Ayarlar kaydedilemedi.");
        if (data.user) STATE.user = data.user;
        if (document.getElementById("imgRatio") && payload.default_aspect_ratio) {
            document.getElementById("imgRatio").value = payload.default_aspect_ratio;
        }
        if (document.getElementById("astAutoMedia")) {
            document.getElementById("astAutoMedia").checked = payload.ast_auto_media;
        }
        if (data.memory_warning) {
            alert(data.memory_warning);
        }
        closeSettingsModal();
        renderHeader();
        loadDmContacts();
    } catch (e) {
        alert("Ayarlar kaydedilirken hata: " + e.message);
    } finally {
        if (btn) { btn.disabled = false; btn.innerText = "Ayarları Kaydet"; }
    }
}

async function clearUserActivityNow() {
    if (!confirm("Tüm Roleplay sohbetlerinizi, Asistan geçmişinizi ve üretilen medyalarınızı kalıcı olarak silmek istiyor musunuz?")) return;
    const res = await fetch("/api/user/clear-activity", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ only_if_disabled: false, include_media: true })
    });
    const data = await res.json();
    if (data.success) {
        STATE.activeRpChat = null;
        STATE.activeAstChat = null;
        closeSettingsModal();
        await loadInit();
    }
}

let _lastCreditRefreshAt = 0;
let _creditRefreshInFlight = false;

function showAppToast(msg, durationMs = 2600) {
    if (!msg) return;
    let el = document.getElementById("aethelAppToast");
    if (!el) {
        el = document.createElement("div");
        el.id = "aethelAppToast";
        el.className = "fixed bottom-20 lg:bottom-6 left-1/2 -translate-x-1/2 z-[120] px-4 py-2 rounded-full bg-[#202226]/95 border border-white/15 text-[#eceef1] text-xs font-medium shadow-xl pointer-events-none transition-opacity duration-200 opacity-0";
        document.body.appendChild(el);
    }
    el.textContent = String(msg);
    el.style.opacity = "1";
    clearTimeout(el._hideTimer);
    el._hideTimer = setTimeout(() => {
        el.style.opacity = "0";
    }, durationMs);
}

async function refreshCreditsAndState(force = false) {
    if (!STATE.user || _creditRefreshInFlight) return;
    const now = Date.now();
    if (!force && (now - _lastCreditRefreshAt) < 3000) return;
    _lastCreditRefreshAt = now;
    _creditRefreshInFlight = true;
    try {
        const res = await fetch("/api/user/credit-summary?t=" + now, { cache: "no-store" });
        if (!res.ok) return;
        const data = await res.json();
        if (!data || !data.success) return;
        if (data.is_admin) {
            STATE.venice_balance = data.venice_balance;
        } else if (data.credits !== undefined) {
            STATE.user.credits = data.credits;
        }
        renderHeader();
        const modal = document.getElementById("creditPopoverModal");
        if (modal && !modal.classList.contains("hidden")) {
            const balEl = document.getElementById("creditPopBalance");
            if (balEl && !data.is_admin && data.credits !== undefined) {
                balEl.innerText = `${Number(data.credits || 0).toLocaleString()} cr`;
            }
        }
    } catch (_) {
        // Silent retry on next visibility/focus tick
    } finally {
        _creditRefreshInFlight = false;
    }
}

function _onAppForegroundResume(fromBfcache = false) {
    if (document.visibilityState === "hidden") return;
    if (fromBfcache) {
        const astBtn = document.getElementById("astSendBtn");
        const rpBtn = document.getElementById("rpSendBtn");
        if (astBtn) { astBtn.disabled = false; astBtn.innerHTML = ICON.send; }
        if (rpBtn) { rpBtn.disabled = false; rpBtn.innerHTML = ICON.send; }
        loadInit();
        return;
    }
    refreshCreditsAndState(false);
}

document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
        _onAppForegroundResume(false);
    }
});

window.addEventListener("pageshow", (e) => {
    _onAppForegroundResume(Boolean(e && e.persisted));
});

window.addEventListener("focus", () => {
    _onAppForegroundResume(false);
});

window.addEventListener("online", () => {
    refreshCreditsAndState(true);
});

setInterval(() => {
    if (document.visibilityState === "visible" && STATE.user) {
        refreshCreditsAndState(false);
    }
}, 30000);

window.addEventListener("pagehide", () => {
    if (STATE.user && STATE.user.save_data_enabled === false) {
        try { localStorage.removeItem("aethel_user_prefs"); } catch (e) {}
        if (navigator.sendBeacon) {
            const blob = new Blob([JSON.stringify({ only_if_disabled: true, include_media: true })], { type: "application/json" });
            navigator.sendBeacon("/api/user/clear-activity", blob);
        }
    }
});

document.addEventListener("DOMContentLoaded", () => {
    loadInit();
});
