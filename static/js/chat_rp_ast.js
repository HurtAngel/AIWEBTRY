// Aethel — AI Roleplay & AI Assistant (Workspace, VM, Session Files, Concurrent Streaming)
const RP_ACTIVE_STREAMS = new Map();
const AST_ACTIVE_STREAMS = new Map();

function _stopStreamSvgIcon() {
    return `<svg class="w-4 h-4" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="6" width="12" height="12" rx="2.5"/></svg>`;
}

function updateRpSendButton() {
    const btn = document.getElementById("rpSendBtn");
    if (!btn) return;
    const chatId = STATE.activeRpChat && STATE.activeRpChat.id;
    const isStreaming = Boolean(chatId && RP_ACTIVE_STREAMS.has(chatId));
    if (isStreaming) {
        btn.disabled = false;
        btn.className = "btn-stop-stream w-9 h-9 rounded-full flex items-center justify-center shrink-0 mb-0.5 cursor-pointer";
        btn.title = "Stop Reply";
        btn.innerHTML = _stopStreamSvgIcon();
    } else {
        btn.disabled = false;
        btn.className = "btn-primary w-9 h-9 rounded-full flex items-center justify-center shrink-0 mb-0.5 cursor-pointer";
        btn.title = "Send";
        btn.innerHTML = ICON.send;
    }
}

function stopRpStream(chatId) {
    const st = RP_ACTIVE_STREAMS.get(chatId);
    if (!st) return;
    st.userStopped = true;
    if (st.streamId) {
        fetch(`/api/stream/stop/${encodeURIComponent(st.streamId)}`, { method: "POST" }).catch(() => {});
    }
    if (st.abortCtrl) {
        setTimeout(() => {
            if (RP_ACTIVE_STREAMS.has(chatId)) {
                try { st.abortCtrl.abort(); } catch (_) {}
            }
        }, 600);
    }
    updateRpSendButton();
}

if (typeof STATE !== "undefined") {
    if (STATE.rpWhisperTo === undefined) STATE.rpWhisperTo = null;
    if (!Array.isArray(STATE.selectedGroupCharIds)) STATE.selectedGroupCharIds = [];
}

function _stripGroupCardTag(name) {
    const raw = String(name || "").replace(/\s+/g, " ").trim();
    const stripped = raw.replace(/\s*\((?:[^)]{1,24})\)\s*$/, "").trim();
    return stripped.length >= 2 ? stripped : raw;
}

function _getGroupDisplayNames(chat) {
    const out = {};
    if (!chat || !chat.character_states) return out;
    const states = chat.character_states;
    const ids = Array.isArray(chat.character_ids) ? chat.character_ids : Object.keys(states);
    const counts = {};
    const raws = {};
    for (const cid of ids) {
        const st = states[cid];
        if (!st || !st.name) continue;
        const raw = String(st.name).replace(/\s+/g, " ").trim();
        raws[cid] = raw;
        const base = _stripGroupCardTag(raw).toLowerCase();
        counts[base] = (counts[base] || 0) + 1;
    }
    for (const cid of Object.keys(raws)) {
        const raw = raws[cid];
        const base = _stripGroupCardTag(raw);
        out[cid] = (base && counts[base.toLowerCase()] === 1) ? base : raw;
    }
    return out;
}

function _getActiveGroupSpeakerColors() {
    const ch = STATE.activeRpChat;
    if (!ch || !ch.is_group || !ch.character_states) return null;
    const map = {};
    const dispMap = _getGroupDisplayNames(ch);
    for (const [cid, st] of Object.entries(ch.character_states)) {
        if (st && st.name && st.color) {
            map[st.name] = st.color;
            if (dispMap[cid]) map[dispMap[cid]] = st.color;
        }
    }
    return Object.keys(map).length ? map : null;
}

function _getGroupCharName(chat, cid) {
    if (!chat || !cid) return "";
    const st = (chat.character_states || {})[cid];
    if (st && st.name) return st.name;
    const c = (STATE.characters || []).find(x => x.id === cid);
    return (c && c.name) || cid;
}

function openCreateGroupRpModal() {
    STATE.selectedGroupCharIds = [];
    const modal = document.getElementById("createGroupRpModal");
    if (!modal) return;
    const titleEl = document.getElementById("grpRpTitle");
    const locEl = document.getElementById("grpRpLocation");
    const scEl = document.getElementById("grpRpScenario");
    const opEl = document.getElementById("grpRpOpening");
    if (titleEl) titleEl.value = "";
    if (locEl) locEl.value = "Main Room";
    if (scEl) scEl.value = "";
    if (opEl) opEl.value = "";
    renderGroupCharPicker();
    modal.classList.remove("hidden");
    modal.classList.add("flex");
}

function closeCreateGroupRpModal() {
    const modal = document.getElementById("createGroupRpModal");
    if (!modal) return;
    modal.classList.add("hidden");
    modal.classList.remove("flex");
}

function renderGroupCharPicker() {
    const grid = document.getElementById("grpRpCharPicker");
    const countEl = document.getElementById("grpRpSelectedCount");
    if (!grid) return;
    const chars = Array.isArray(STATE.characters) ? STATE.characters : [];
    const selected = Array.isArray(STATE.selectedGroupCharIds) ? STATE.selectedGroupCharIds : [];
    if (countEl) countEl.innerText = `${selected.length} selected`;
    if (!chars.length) {
        grid.innerHTML = `<p class="text-xs text-[#9aa0a6] col-span-full py-4 text-center">No characters available yet. Create characters in Studio first.</p>`;
        return;
    }
    grid.innerHTML = chars.map(c => {
        const isSel = selected.includes(c.id);
        const safeId = escapeHtml(c.id).replace(/'/g, "\\'");
        return `
        <button type="button" onclick="toggleGroupCharSelection('${safeId}')" class="flex items-center gap-2.5 p-2 rounded-2xl border text-left transition cursor-pointer ${isSel ? 'bg-[#1f293a] border-[#a8c7fa]/60 text-white' : 'bg-[#16181c] border-white/[0.08] hover:border-white/20 text-[#d1d5db]'}">
            <img src="${escapeHtml(c.avatar || '/static/og-image.jpg')}" onerror="this.src='/static/og-image.jpg'" class="w-9 h-9 rounded-full object-cover border border-white/10 shrink-0">
            <div class="min-w-0 flex-1">
                <div class="text-xs font-semibold truncate">${escapeHtml(c.name || 'Character')}</div>
                <div class="text-[10.5px] text-[#9aa0a6] truncate">${escapeHtml(c.title || 'Solo scenario disabled')}</div>
            </div>
            <span class="w-5 h-5 rounded-full border flex items-center justify-center shrink-0 text-[11px] font-bold ${isSel ? 'bg-[#a8c7fa] border-[#a8c7fa] text-[#0f1012]' : 'border-white/20 text-transparent'}">✓</span>
        </button>`;
    }).join("");
}

function toggleGroupCharSelection(charId) {
    if (!Array.isArray(STATE.selectedGroupCharIds)) STATE.selectedGroupCharIds = [];
    const idx = STATE.selectedGroupCharIds.indexOf(charId);
    if (idx !== -1) {
        STATE.selectedGroupCharIds.splice(idx, 1);
    } else {
        if (STATE.selectedGroupCharIds.length >= 6) {
            return alert("You can select up to 6 characters for a Group RP.");
        }
        STATE.selectedGroupCharIds.push(charId);
    }
    renderGroupCharPicker();
}

async function createGroupRpChat() {
    const selected = Array.isArray(STATE.selectedGroupCharIds) ? STATE.selectedGroupCharIds : [];
    const title = (document.getElementById("grpRpTitle")?.value || "").trim();
    const initial_location = (document.getElementById("grpRpLocation")?.value || "Main Room").trim() || "Main Room";
    const group_scenario = (document.getElementById("grpRpScenario")?.value || "").trim();
    const opening_message = (document.getElementById("grpRpOpening")?.value || "").trim();

    if (selected.length < 2) return alert("Select at least 2 characters for a Group RP.");
    if (!group_scenario) return alert("Please write a shared Group Scenario.");

    const btn = document.getElementById("grpRpCreateBtn");
    if (btn) { btn.disabled = true; btn.innerText = "Creating..."; }
    try {
        const res = await fetch("/api/rp/group-chats", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
                character_ids: selected,
                title,
                initial_location,
                group_scenario,
                opening_message,
            }),
        });
        const data = await res.json();
        if (!res.ok || data.error) return alert(data.error || "Could not create Group RP.");
        if (data.chat) {
            STATE.chats.unshift(data.chat);
            closeCreateGroupRpModal();
            selectRpChat(data.chat.id);
            renderRpSidebar();
        }
    } catch (e) {
        alert("Could not create Group RP: " + e.message);
    } finally {
        if (btn) { btn.disabled = false; btn.innerText = "Create Group RP"; }
    }
}

function renderRpWhisperBanner() {
    const banner = document.getElementById("rpWhisperBanner");
    if (!banner) return;
    const chat = STATE.activeRpChat;
    if (!chat || !chat.is_group || !STATE.rpWhisperTo) {
        banner.classList.add("hidden");
        banner.innerHTML = "";
        return;
    }
    const targetName = _getGroupCharName(chat, STATE.rpWhisperTo);
    const st = (chat.character_states || {})[STATE.rpWhisperTo] || {};
    const clr = /^#[0-9a-fA-F]{3,8}$/.test(String(st.color || "")) ? st.color : "#c084fc";
    banner.innerHTML = `
        <span class="truncate">Whispering privately to <strong style="color:${clr}">${escapeHtml(targetName)}</strong> (Fog-of-War active — others only see you whisper)</span>
        <button type="button" onclick="setRpWhisperTarget(null)" class="px-2 py-0.5 rounded-lg bg-white/10 hover:bg-white/20 text-[10.5px] font-semibold cursor-pointer shrink-0">Cancel</button>
    `;
    banner.classList.remove("hidden");
}

function setRpWhisperTarget(charId) {
    const chat = STATE.activeRpChat;
    if (!chat || !chat.is_group || !charId) {
        STATE.rpWhisperTo = null;
    } else if (STATE.rpWhisperTo === charId) {
        STATE.rpWhisperTo = null;
    } else {
        STATE.rpWhisperTo = charId;
    }
    renderRpWhisperBanner();
    renderRpGroupStageBar();
}

let _RP_GROUP_STAGE_DRAG_BOUND = false;

function setRpGroupStageCollapsed(collapsed) {
    STATE.rpGroupStageCollapsed = Boolean(collapsed);
    const wrap = document.getElementById("rpGroupStageWrap");
    const bar = document.getElementById("rpGroupStageBar");
    const pull = document.getElementById("rpGroupStagePullZone");
    if (!wrap || !bar || !pull) return;
    if (!STATE.activeRpChat || !STATE.activeRpChat.is_group) {
        wrap.classList.add("hidden");
        bar.classList.add("hidden");
        pull.classList.add("hidden");
        return;
    }
    wrap.classList.remove("hidden");
    bar.style.transform = "";
    bar.classList.toggle("hidden", STATE.rpGroupStageCollapsed);
    pull.classList.toggle("hidden", !STATE.rpGroupStageCollapsed);
}

function initRpGroupStageDragGestures() {
    if (_RP_GROUP_STAGE_DRAG_BOUND) return;
    const bar = document.getElementById("rpGroupStageBar");
    const handle = document.getElementById("rpGroupStageDragHandle");
    const pull = document.getElementById("rpGroupStagePullZone");
    if (!bar || !handle || !pull) return;
    _RP_GROUP_STAGE_DRAG_BOUND = true;

    const getY = (e) => (e.touches && e.touches[0]) ? e.touches[0].clientY : (e.changedTouches && e.changedTouches[0] ? e.changedTouches[0].clientY : e.clientY);

    function bindVerticalDrag(el, { onMove, onEnd, onTap, ignoreInteractive = false }) {
        let active = false, moved = false, startY = 0, lastDy = 0;
        const start = (e) => {
            if (e.type === "mousedown" && e.button !== 0) return;
            if (ignoreInteractive && e.target && e.target.closest("button, select, input, textarea, a")) return;
            startY = getY(e);
            lastDy = 0;
            moved = false;
            active = true;
        };
        const move = (e) => {
            if (!active) return;
            const dy = getY(e) - startY;
            if (!moved && Math.abs(dy) < 5) return;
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

    const hideGesture = {
        onMove: (dy) => {
            if (dy < 0) {
                bar.style.transition = "none";
                bar.style.transform = `translateY(${Math.max(dy, -52)}px)`;
            }
        },
        onEnd: (dy) => {
            bar.style.transition = "";
            setRpGroupStageCollapsed(dy < -16);
        },
        onTap: () => setRpGroupStageCollapsed(true),
    };
    bindVerticalDrag(handle, hideGesture);
    bindVerticalDrag(bar, { ...hideGesture, onTap: null, ignoreInteractive: true });

    bindVerticalDrag(pull, {
        onMove: (dy) => {
            if (dy > 4) {
                bar.classList.remove("hidden");
                bar.style.transition = "none";
                bar.style.transform = `translateY(${Math.min(0, -40 + dy)}px)`;
            }
        },
        onEnd: (dy) => {
            bar.style.transition = "";
            setRpGroupStageCollapsed(!(dy > 14));
        },
        onTap: () => setRpGroupStageCollapsed(false),
    });
}

function renderRpGroupStageBar() {
    const wrap = document.getElementById("rpGroupStageWrap");
    const content = document.getElementById("rpGroupStageContent");
    if (!wrap || !content) return;
    const chat = STATE.activeRpChat;
    if (!chat || !chat.is_group) {
        wrap.classList.add("hidden");
        content.innerHTML = "";
        return;
    }
    if (STATE.rpGroupStageCollapsed === undefined) {
        STATE.rpGroupStageCollapsed = true;
    }
    initRpGroupStageDragGestures();

    const userLoc = chat.user_location || "Main Room";
    const locations = Array.isArray(chat.locations) && chat.locations.length ? chat.locations : [userLoc];
    const states = chat.character_states || {};
    const charIds = Array.isArray(chat.character_ids) ? chat.character_ids : [];

    const roomOpts = locations.map(l => {
        const sel = l === userLoc ? "selected" : "";
        return `<option value="${escapeHtml(l)}" ${sel}>${escapeHtml(l)}</option>`;
    }).join("");

    let pendingOffscreen = 0;
    const pills = charIds.map(cid => {
        const st = states[cid] || {};
        const nm = st.name || cid;
        const clr = /^#[0-9a-fA-F]{3,8}$/.test(String(st.color || "")) ? st.color : "#a8c7fa";
        const isPresent = st.present !== false;
        const cLoc = st.location || userLoc;
        const isHere = isPresent && cLoc === userLoc;
        const offTurns = Number(st.offscreen_turns || 0);
        if (!isHere && isPresent && offTurns > 0) pendingOffscreen += offTurns;
        const isWhisper = STATE.rpWhisperTo === cid;
        const safeId = escapeHtml(cid).replace(/'/g, "\\'");
        const statusHint = !isPresent ? "away" : (isHere ? "here" : `${cLoc}${offTurns > 0 ? ` · ${offTurns}t` : ""}`);
        return `
        <button type="button" ${isHere ? `onclick="setRpWhisperTarget('${safeId}')"` : `onclick="toggleRpGroupDrawer()"`}
            class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full border text-[11px] transition cursor-pointer shrink-0 ${isWhisper ? 'bg-purple-500/20 border-purple-400/50 text-purple-100' : (isHere ? 'bg-[#1b1e24] border-white/[0.1] hover:border-white/25 text-[#eceef1]' : 'bg-[#15171a] border-white/[0.06] text-[#8b9098]')}"
            title="${isHere ? `Click to whisper privately to ${escapeHtml(nm)}` : `${escapeHtml(nm)} (${escapeHtml(statusHint)})`}">
            <span class="w-2 h-2 rounded-full shrink-0" style="background:${clr};${isHere ? '' : 'opacity:0.45'}"></span>
            <span class="font-medium">${escapeHtml(nm)}</span>
            ${isHere ? (isWhisper ? '<span class="text-[9.5px] uppercase tracking-wide text-purple-200">whisper</span>' : '') : `<span class="text-[10px] opacity-80">${escapeHtml(statusHint)}</span>`}
        </button>`;
    }).join("");

    content.innerHTML = `
        <div class="flex items-center gap-1.5 min-w-0 shrink-0">
            <select onchange="updateGroupRpState({ user_location: this.value })" class="rounded-lg px-2 py-0.5 text-[11px] bg-[#1b1e24] border border-white/[0.1] text-[#eceef1] cursor-pointer shrink-0" title="Your current room">
                ${roomOpts}
            </select>
            ${pills}
        </div>
        <div class="flex items-center gap-1.5 shrink-0">
            ${pendingOffscreen > 0 ? `<span class="text-[10.5px] text-amber-300 font-medium">${pendingOffscreen}t away</span>` : ''}
            <button type="button" onclick="toggleRpGroupDrawer()" class="px-2 py-0.5 rounded-lg bg-[#1d2026] hover:bg-[#272b33] border border-white/[0.09] text-[11px] font-medium text-[#d1d5db] cursor-pointer shrink-0">Cast &amp; Rooms</button>
        </div>
    `;
    setRpGroupStageCollapsed(STATE.rpGroupStageCollapsed);
}

function toggleRpGroupDrawer() {
    const drawer = document.getElementById("rpGroupDrawer");
    if (!drawer) return;
    const willOpen = drawer.classList.contains("hidden");
    document.getElementById("rpSceneDrawer")?.classList.add("hidden");
    document.getElementById("memoryDrawer")?.classList.add("hidden");
    document.getElementById("rpParamsDrawer")?.classList.add("hidden");
    if (willOpen) {
        renderRpGroupDrawer();
        drawer.classList.remove("hidden");
    } else {
        drawer.classList.add("hidden");
    }
}

function renderRpGroupDrawer() {
    const body = document.getElementById("rpGroupDrawerBody");
    const chat = STATE.activeRpChat;
    if (!body || !chat || !chat.is_group) return;
    const userLoc = chat.user_location || "Main Room";
    const locations = Array.isArray(chat.locations) && chat.locations.length ? chat.locations : [userLoc];
    const states = chat.character_states || {};
    const charIds = Array.isArray(chat.character_ids) ? chat.character_ids : [];
    const chatModels = (Array.isArray(STATE.models) ? STATE.models : []).filter(m => m.type === "chat" && m.active !== false);
    const availableToAdd = (Array.isArray(STATE.characters) ? STATE.characters : []).filter(c => !charIds.includes(c.id));

    const castRows = charIds.map(cid => {
        const st = states[cid] || {};
        const nm = st.name || cid;
        const clr = /^#[0-9a-fA-F]{3,8}$/.test(String(st.color || "")) ? st.color : "#a8c7fa";
        const isPresent = st.present !== false;
        const cLoc = st.location || userLoc;
        const offTurns = Number(st.offscreen_turns || 0);
        const safeId = escapeHtml(cid).replace(/'/g, "\\'");
        const locOpts = locations.map(l => `<option value="${escapeHtml(l)}" ${l === cLoc ? "selected" : ""}>${escapeHtml(l)}</option>`).join("");
        const modelOpts = `<option value="">Default (Scene Model)</option>` + chatModels.map(m => `<option value="${escapeHtml(m.id)}" ${m.id === (st.model_id || "") ? "selected" : ""}>${escapeHtml(m.name)}</option>`).join("");
        return `
        <div class="p-2.5 rounded-2xl bg-[#14161a] border border-white/[0.07] flex flex-wrap items-center gap-2 justify-between">
            <div class="flex items-center gap-2 min-w-[140px]">
                <span class="w-2.5 h-2.5 rounded-full shrink-0" style="background:${clr}"></span>
                <span class="font-semibold text-[#eceef1] text-xs">${escapeHtml(nm)}</span>
                ${offTurns > 0 ? `<span class="px-1.5 py-0.5 rounded bg-amber-500/15 border border-amber-400/25 text-amber-200 text-[10px]">${offTurns}t away</span>` : ""}
                ${st.memory ? `<span class="px-1.5 py-0.5 rounded bg-white/5 text-[#9aa0a6] text-[10px]" title="Private character memory exists (hidden from player)">has memory</span>` : ""}
            </div>
            <div class="flex flex-wrap items-center gap-1.5">
                <button type="button" onclick="updateGroupRpState({ character_updates: { '${safeId}': { present: ${!isPresent} } } })"
                    class="px-2 py-1 rounded-lg border text-[10.5px] font-medium cursor-pointer ${isPresent ? 'bg-emerald-500/15 border-emerald-400/30 text-emerald-200' : 'bg-white/5 border-white/10 text-[#9aa0a6]'}">${isPresent ? 'Present' : 'Away'}</button>
                <select onchange="updateGroupRpState({ character_updates: { '${safeId}': { location: this.value } } })" class="rounded-lg px-2 py-1 text-[10.5px] bg-[#1b1e24] border border-white/[0.1] text-[#eceef1]">${locOpts}</select>
                <select onchange="updateGroupRpState({ character_updates: { '${safeId}': { model_id: this.value } } })" class="rounded-lg px-2 py-1 text-[10.5px] bg-[#1b1e24] border border-white/[0.1] text-[#eceef1] max-w-[165px]" title="Per-character Actor model override">${modelOpts}</select>
                ${charIds.length > 1 ? `<button type="button" onclick="updateGroupRpState({ remove_character_id: '${safeId}' })" class="px-2 py-1 rounded-lg bg-red-500/10 hover:bg-red-500/20 border border-red-400/20 text-red-300 text-[10.5px] cursor-pointer">Remove</button>` : ""}
            </div>
        </div>`;
    }).join("");

    const addCharOpts = availableToAdd.map(c => `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name)}</option>`).join("");

    body.innerHTML = `
        <div class="space-y-1">
            <div class="flex items-center justify-between">
                <label class="text-[10.5px] text-[#9aa0a6]">Shared Group Scenario (solo scenarios disabled)</label>
                <button type="button" onclick="updateGroupRpState({ group_scenario: document.getElementById('grpDrawerScenario').value })" class="px-2.5 py-0.5 rounded-lg bg-[#20242c] hover:bg-[#2a2f3a] border border-white/[0.1] text-[10.5px] text-[#a8c7fa] font-medium cursor-pointer">Save Scenario</button>
            </div>
            <textarea id="grpDrawerScenario" rows="2" class="w-full rounded-xl px-2.5 py-1.5 text-xs bg-[#121417] border border-white/[0.08] text-[#e3e5e8] resize-y">${escapeHtml(chat.group_scenario || "")}</textarea>
        </div>

        <div class="flex flex-wrap items-center gap-2">
            <div class="flex items-center gap-1.5">
                <input id="grpNewRoomInput" type="text" maxlength="60" placeholder="New room name (e.g. Kitchen)" class="rounded-lg px-2.5 py-1 text-[11px] w-48">
                <button type="button" onclick="addGroupRpLocation()" class="px-2.5 py-1 rounded-lg btn-surface text-[11px] font-medium cursor-pointer">+ Room</button>
            </div>
            ${availableToAdd.length ? `
            <div class="flex items-center gap-1.5">
                <select id="grpAddCharSelect" class="rounded-lg px-2 py-1 text-[11px] bg-[#1b1e24] border border-white/[0.1] text-[#eceef1]">${addCharOpts}</select>
                <button type="button" onclick="updateGroupRpState({ add_character_id: document.getElementById('grpAddCharSelect').value })" class="px-2.5 py-1 rounded-lg btn-surface text-[11px] font-medium cursor-pointer">+ Add Character</button>
            </div>` : ""}
        </div>

        <div class="space-y-1.5">${castRows}</div>
        <p class="text-[10.5px] text-[#8b9098]">Private character memories stay hidden from the player to preserve Fog-of-War. Switching into a room with off-screen characters simulates their private catch-up automatically.</p>
    `;
}

async function addGroupRpLocation() {
    const inp = document.getElementById("grpNewRoomInput");
    const val = (inp?.value || "").trim();
    if (!val) return;
    if (inp) inp.value = "";
    await updateGroupRpState({ add_location: val });
}

async function updateGroupRpState(patchObj) {
    const chat = STATE.activeRpChat;
    if (!chat || !chat.is_group) return;
    try {
        const bodyObj = { ...(patchObj || {}) };
        if (!bodyObj.model_id) {
            bodyObj.model_id = document.getElementById("rpModelSelect")?.value || "";
        }
        const res = await fetch(`/api/rp/group-chats/${chat.id}/state`, {
            method: "PUT",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(bodyObj),
        });
        const data = await res.json();
        if (!res.ok || data.error) return alert(data.error || "Could not update group state.");
        if (data.chat) {
            if (STATE.rpWhisperTo) {
                const st = (data.chat.character_states || {})[STATE.rpWhisperTo];
                const uLoc = data.chat.user_location || "Main Room";
                if (!st || st.present === false || (st.location || "Main Room") !== uLoc) {
                    STATE.rpWhisperTo = null;
                }
            }
            updateChatInState(data.chat);
            if (Array.isArray(data.offscreen_rooms) && data.offscreen_rooms.length && typeof showAppToast === "function") {
                showAppToast(`Off-screen activity simulated (${data.offscreen_rooms.join(", ")})`);
            }
        }
    } catch (e) {
        alert("Could not update group state: " + e.message);
    }
}

async function triggerGroupOffscreenTick() {
    const chat = STATE.activeRpChat;
    if (!chat || !chat.is_group) return;
    const btn = document.getElementById("rpGroupOffscreenBtn");
    if (btn) { btn.disabled = true; btn.innerText = "Simulating..."; }
    try {
        const res = await fetch(`/api/rp/group-chats/${chat.id}/offscreen-tick`, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({ model_id: document.getElementById("rpModelSelect")?.value || "" }),
        });
        const data = await res.json();
        if (!res.ok || data.error) return alert(data.error || "Could not simulate off-screen characters.");
        if (data.chat) {
            updateChatInState(data.chat);
            if (typeof showAppToast === "function") {
                const rooms = Array.isArray(data.simulated_rooms) ? data.simulated_rooms : [];
                showAppToast(rooms.length ? `Simulated off-screen: ${rooms.join(", ")}` : "No off-screen characters in other rooms.");
            }
        }
    } catch (e) {
        alert("Simulation failed: " + e.message);
    } finally {
        if (btn) { btn.disabled = false; btn.innerText = "Simulate Off-Screen"; }
    }
}

function renderRpSidebar() {
    if (!STATE.user) return;
    const myChars = STATE.characters.filter(c => c.creator === STATE.user.username);
    const communityChars = STATE.characters.filter(c => c.is_public && c.creator !== STATE.user.username);
    const isAdmin = STATE.user.role === "admin";

    const buildCharList = (chars) => chars.map(c => {
        const canManage = isAdmin || c.creator === STATE.user.username;
        const actionsHtml = canManage ? `
            <div class="flex items-center gap-0.5 shrink-0" onclick="event.stopPropagation()">
                <button onclick="openEditCharacter('${c.id}')" class="icon-btn w-7 h-7" title="Edit Character" aria-label="Edit">${ICON.pencil}</button>
                <button onclick="deleteCharacter('${c.id}')" class="icon-btn icon-btn-danger w-7 h-7" title="Delete Character" aria-label="Delete">${ICON.trash}</button>
            </div>
        ` : "";
        return `
        <div onclick="startNewRpChat('${c.id}'); closeMobileDrawer();" class="card-surface p-2 rounded-2xl flex items-center gap-2.5 cursor-pointer">
            <img src="${c.avatar}" onerror="this.src='/static/og-image.jpg'" class="w-9 h-9 rounded-full object-cover shrink-0 border border-white/10">
            <div class="min-w-0 flex-1">
                <h4 class="text-[13px] font-medium truncate text-[#eceef1]">${escapeHtml(c.name)}</h4>
                <p class="text-[11px] text-[#9aa0a6] truncate">${escapeHtml(c.title || '')}</p>
            </div>
            ${actionsHtml}
        </div>`;
    }).join("");

    document.getElementById("rpCharListMy").innerHTML = buildCharList(myChars) || `<p class="text-xs text-[#6c727a] px-1">No characters yet.</p>`;
    document.getElementById("rpCharListCommunity").innerHTML = buildCharList(communityChars) || `<p class="text-xs text-[#6c727a] px-1">Community showcase is empty.</p>`;
    document.getElementById("rpChatList").innerHTML = STATE.chats.map(ch => {
        const isStreaming = RP_ACTIVE_STREAMS.has(ch.id);
        const pulseDot = isStreaming ? `<span class="w-2 h-2 rounded-full bg-[#a8c7fa] animate-pulse shrink-0 mr-1.5" title="Generating reply"></span>` : "";
        const grpBadge = ch.is_group ? `<span class="px-1.5 py-0.5 mr-1.5 rounded bg-[#a8c7fa]/15 border border-[#a8c7fa]/30 text-[#a8c7fa] text-[9px] font-bold tracking-wide shrink-0">GROUP</span>` : "";
        return `
        <div class="flex items-center justify-between px-3 py-2 rounded-xl text-[12.5px] cursor-pointer font-medium transition ${STATE.activeRpChat && STATE.activeRpChat.id === ch.id ? 'bg-[#202226] text-white' : 'hover:bg-white/[0.05] text-[#9aa0a6] hover:text-[#eceef1]'}">
            ${pulseDot}${grpBadge}<span onclick="selectRpChat('${ch.id}'); closeMobileDrawer();" class="truncate flex-1">${escapeHtml(ch.title)}</span>
            <button onclick="deleteRpChat('${ch.id}')" class="icon-btn icon-btn-danger w-7 h-7 ml-1 shrink-0" title="Delete Chat" aria-label="Delete">${ICON.trash}</button>
        </div>`;
    }).join("") || `<p class="text-xs text-[#6c727a] px-1">No saved chats yet.</p>`;
}

function openCreateCharacterTab() {
    resetCharacterForm();
    switchTab("studio");
}

function openEditCharacter(charId) {
    const c = STATE.characters.find(x => x.id === charId);
    if (!c) return;
    closeMobileDrawer();
    switchTab("studio");
    STATE.editingCharId = c.id;
    STATE.avatarBase64 = "";
    STATE.charRefBase64 = "";
    document.getElementById("charFormHeading").innerText = `Edit Character: ${c.name}`;
    document.getElementById("saveCharBtn").innerText = "Save Changes";
    document.getElementById("cancelCharEditBtn").classList.remove("hidden");
    document.getElementById("cName").value = c.name || "";
    document.getElementById("cTitle").value = c.title || "";
    document.getElementById("cAvatarUrl").value = c.avatar || "";
    document.getElementById("cPersonality").value = c.personality || "";
    document.getElementById("cScenario").value = c.scenario || "";
    document.getElementById("cFirstMsg").value = c.first_message || "";
    document.getElementById("cLorebook").value = c.lorebook || "";
    document.getElementById("cTrainedModel").value = c.trained_model_id || "";
    document.getElementById("cPublic").checked = Boolean(c.is_public);
    if (c.reference_image) {
        const prev = document.getElementById("cRefPreview");
        prev.src = c.reference_image;
        prev.classList.remove("hidden");
        document.getElementById("charRefStatus").innerText = "Current Image";
    }
}

function resetCharacterForm() {
    STATE.editingCharId = null;
    STATE.avatarBase64 = "";
    STATE.charRefBase64 = "";
    document.getElementById("charFormHeading").innerText = "Create New Character";
    document.getElementById("saveCharBtn").innerText = "Save Character";
    document.getElementById("cancelCharEditBtn").classList.add("hidden");
    document.getElementById("cName").value = "";
    document.getElementById("cTitle").value = "";
    document.getElementById("cAvatarUrl").value = "";
    document.getElementById("cPersonality").value = "";
    document.getElementById("cScenario").value = "";
    document.getElementById("cFirstMsg").value = "";
    document.getElementById("cLorebook").value = "";
    document.getElementById("cTrainedModel").value = "";
    document.getElementById("cPublic").checked = true;
    document.getElementById("cRefPreview").classList.add("hidden");
    document.getElementById("charRefStatus").innerText = "Not selected";
}

async function deleteCharacter(charId) {
    if (!confirm("Are you sure you want to delete this character?")) return;
    const res = await fetch(`/api/characters/${charId}`, { method: "DELETE" });
    const data = await res.json();
    if (!res.ok || data.error) return alert(data.error || "Could not delete character.");
    await loadInit();
}

async function startNewRpChat(charId) {
    try {
        const res = await fetch("/api/rp/chats", { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({character_id: charId}) });
        const data = await res.json();
        if (data.chat) { STATE.chats.unshift(data.chat); selectRpChat(data.chat.id); renderRpSidebar(); }
    } catch (e) {
        alert("Could not start chat: " + e.message);
    }
}

function selectRpChat(chatId) {
    const chat = STATE.chats.find(c => c.id === chatId);
    if (!chat) return;
    STATE.activeRpChat = chat;
    STATE.rpWhisperTo = null;
    const char = STATE.characters.find(c => c.id === chat.character_id) || {};
    document.getElementById("activeCharName").innerText = chat.character_name;
    const rpInp = document.getElementById("rpInput");
    if (chat.is_group) {
        const loc = chat.user_location || "Main Room";
        const states = chat.character_states || {};
        const presentHere = (chat.character_ids || []).filter(cid => {
            const st = states[cid] || {};
            return st.present !== false && (st.location || loc) === loc;
        }).length;
        document.getElementById("activeCharTitle").innerText = `Group RP • ${loc} • ${presentHere} present`;
        if (rpInp) rpInp.placeholder = "Message, /w Name, or blank to continue";
        renderRpGroupStageBar();
        if (!document.getElementById("rpGroupDrawer")?.classList.contains("hidden")) {
            renderRpGroupDrawer();
        }
    } else {
        document.getElementById("activeCharTitle").innerText = char.title || "Active Roleplay Session";
        if (rpInp) rpInp.placeholder = "*Action* or \"dialogue...\"";
        document.getElementById("rpGroupStageWrap")?.classList.add("hidden");
        document.getElementById("rpGroupDrawer")?.classList.add("hidden");
    }
    renderRpWhisperBanner();
    document.getElementById("activeCharAvatar").src = chat.character_avatar || "/static/og-image.jpg";
    document.getElementById("memorySummaryText").innerText = chat.memory_summary || "No long-term memory summary yet.";
    document.getElementById("rpScenePrompt").value = "";
    document.getElementById("rpSceneDrawer").classList.add("hidden");
    STATE.rpRenderLimit = 40;
    renderRpMessages(); renderRpSidebar(); updateRpSendButton();
    if (typeof scrollChatToBottom === "function") scrollChatToBottom("rpMessagesBox", false);
}

function renderRpMessages() {
    updateRpSendButton();
    const box = document.getElementById("rpMessagesBox");
    if (!STATE.activeRpChat) {
        box.innerHTML = `
        <div class="h-full flex flex-col items-center justify-center text-center px-4">
            <div class="max-w-sm w-full space-y-4">
                <div class="w-12 h-12 mx-auto rounded-2xl bg-[#1c1e22] border border-white/[0.08] flex items-center justify-center text-[#a8c7fa]">
                    <svg class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.9 5.8a2 2 0 0 0 1.3 1.3L21 12l-5.8 1.9a2 2 0 0 0-1.3 1.3L12 21l-1.9-5.8a2 2 0 0 0-1.3-1.3L3 12l5.8-1.9a2 2 0 0 0 1.3-1.3Z"/></svg>
                </div>
                <h4 class="font-semibold text-base text-[#eceef1]">Start a Chat</h4>
                <p class="text-[13.5px] text-[#9aa0a6] leading-relaxed">Select a character from the sidebar, start a Group RP, or create a new character in Studio.</p>
                <div class="flex justify-center gap-2.5 pt-1 flex-wrap">
                    <button onclick="toggleMobileDrawer()" class="lg:hidden px-4 py-2.5 rounded-full btn-surface text-xs font-medium">Characters</button>
                    <button onclick="openCreateGroupRpModal()" class="px-4 py-2.5 rounded-full btn-surface text-xs font-semibold text-[#a8c7fa]">+ Group RP</button>
                    <button onclick="openCreateCharacterTab()" class="px-5 py-2.5 rounded-full btn-primary text-xs font-semibold">Create Character</button>
                </div>
            </div>
        </div>`;
        return;
    }

    const activeChat = STATE.activeRpChat;
    const isGroup = Boolean(activeChat.is_group);
    const speakerColors = isGroup ? _getActiveGroupSpeakerColors() : null;
    const activeRpSt = RP_ACTIVE_STREAMS.get(activeChat.id);
    const charAvatar = activeChat.character_avatar || "/static/og-image.jpg";
    const msgsToRender = [...(activeChat.messages || [])];
    if (activeRpSt && !msgsToRender.some(x => x._streamTarget) && activeRpSt.msgObj) {
        msgsToRender.push(activeRpSt.msgObj);
    }
    const lastIdx = msgsToRender.length - 1;
    const rpLimit = Math.max(40, parseInt(STATE.rpRenderLimit || 40, 10) || 40);
    const rpStartIdx = Math.max(0, msgsToRender.length - rpLimit);
    const rpVisibleMsgs = msgsToRender.slice(rpStartIdx);
    const rpLoadMoreHtml = rpStartIdx > 0
        ? `<div class="flex justify-center pb-1"><button type="button" onclick="loadMoreRpMessages()" class="px-3.5 py-1.5 rounded-full bg-[#1b1d22] hover:bg-[#24272e] border border-white/[0.09] text-xs font-medium text-[#a8c7fa] transition cursor-pointer">Load older messages (${rpStartIdx} more)</button></div>`
        : "";

    let prevLocation = null;
    box.innerHTML = `<div class="max-w-[780px] mx-auto w-full space-y-5">` + rpLoadMoreHtml + rpVisibleMsgs.map((m, relIdx) => {
        const mIdx = rpStartIdx + relIdx;
        const isUser = m.role === "user";
        const activeSwipeIdx = m.active_swipe || 0;
        const sMeta = (!isUser && Array.isArray(m.swipe_meta) && m.swipe_meta[activeSwipeIdx] && typeof m.swipe_meta[activeSwipeIdx] === "object")
            ? m.swipe_meta[activeSwipeIdx]
            : null;
        const effSpeakers = (sMeta && Array.isArray(sMeta.speakers)) ? sMeta.speakers : (Array.isArray(m.speakers) ? m.speakers : []);
        const effFailed = (sMeta && Array.isArray(sMeta.failed_actors)) ? sMeta.failed_actors : (Array.isArray(m.failed_actors) ? m.failed_actors : []);
        const effPace = (sMeta && sMeta.pace) ? sMeta.pace : (m.pace || "");
        const effTruncated = (sMeta && sMeta.truncated !== undefined) ? Boolean(sMeta.truncated) : Boolean(m.truncated);

        let locDivider = "";
        if (isGroup && m.location && m.location !== prevLocation) {
            prevLocation = m.location;
            locDivider = `<div class="flex items-center justify-center py-1"><span class="px-2.5 py-0.5 rounded-full bg-white/[0.04] border border-white/[0.08] text-[10.5px] text-[#9aa0a6]">Room: <strong class="text-[#d1d5db]">${escapeHtml(m.location)}</strong></span></div>`;
        }
        const whisperBadge = (isGroup && m.whisper_to)
            ? `<span class="px-1.5 py-0.5 rounded bg-purple-500/20 border border-purple-400/35 text-purple-200 text-[10px] font-medium">Whisper → ${escapeHtml(_getGroupCharName(activeChat, m.whisper_to))}</span>`
            : "";
        const paceChip = (isGroup && !isUser && effPace && effPace !== "direct")
            ? `<span class="px-1.5 py-0.5 rounded bg-white/[0.04] border border-white/[0.08] text-[10px] text-[#8b9098] capitalize">${escapeHtml(effPace)}</span>`
            : "";
        const failedBadge = (isGroup && effFailed.length)
            ? `<div class="mt-1.5 inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-amber-500/10 border border-amber-400/25 text-amber-200 text-[10.5px]">Skipped this turn: ${escapeHtml(effFailed.map(f => (f && f.name) || f).join(", "))}</div>`
            : "";
        const continueBtn = (isGroup && !isUser && effTruncated && mIdx === lastIdx && !m._streamTarget && !activeRpSt)
            ? `<div class="mt-1.5"><button type="button" onclick="continueTruncatedRpMsg('${escapeHtml(m.id)}')" class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#a8c7fa]/15 hover:bg-[#a8c7fa]/25 border border-[#a8c7fa]/35 text-[#a8c7fa] text-[11px] font-medium cursor-pointer transition">Continue cut-off reply</button></div>`
            : "";

        const swipes = m.swipes || [m.content];
        const swipeNav = (!isUser && swipes.length > 1) ? `
            <div class="inline-flex items-center gap-0.5 bg-[#1b1c20] px-1.5 py-0.5 rounded-full border border-white/[0.08] text-[11px] text-[#9aa0a6]">
                <button onclick="swipeRpMsg('${m.id}', -1)" class="icon-btn w-5 h-5" title="Previous Reply">${ICON.chevronLeft}</button>
                <span class="px-1 tabular-nums">${activeSwipeIdx + 1}/${swipes.length}</span>
                <button onclick="swipeRpMsg('${m.id}', 1)" class="icon-btn w-5 h-5" title="Next Reply">${ICON.chevronRight}</button>
            </div>` : "";

        const cleanUrl = stripQueryParams(m.media_url);
        const mediaHtml = cleanUrl ? `<img src="${cleanUrl}" onclick="openLightbox('${cleanUrl}', 'image', '${m.media_id || ''}')" class="mt-3 rounded-2xl max-h-80 w-full object-cover border border-white/[0.08] cursor-pointer transition hover:opacity-95">` : "";
        const atts = Array.isArray(m.attachments) ? m.attachments : [];
        const attHtml = atts.length ? `<div class="flex flex-wrap gap-2 mb-2">${atts.map(a => {
            const src = stripQueryParams(a.media_url || a.data_url || "");
            if (src) {
                const safeSrc = escapeHtml(src).replace(/'/g, "\\'");
                return `<img src="${src}" onclick="openLightbox('${safeSrc}', 'image', '')" class="max-h-44 rounded-2xl border border-white/[0.08] cursor-pointer object-cover">`;
            }
            return "";
        }).join("")}</div>` : "";

        if (isUser) {
            return `${locDivider}
            <div class="flex justify-end group">
                <div oncontextmenu="event.preventDefault(); openMsgContextMenu('rp', '${m.id}')" ontouchstart="startMsgLongPress(event, 'rp', '${m.id}')" ontouchmove="moveMsgLongPress(event)" ontouchend="cancelMsgLongPress()" ontouchcancel="cancelMsgLongPress()" class="max-w-[85%] lg:max-w-[75%] rounded-[22px] rounded-br-md px-4 py-3 bg-[#23252a] text-[#eceef1] space-y-1.5">
                    ${whisperBadge ? `<div class="flex justify-end">${whisperBadge}</div>` : ""}
                    ${attHtml}
                    <div class="text-[14.5px] lg:text-[15px] leading-[1.68]">${formatRpText(m.content, speakerColors)}</div>
                    ${mediaHtml}
                    <div class="flex items-center justify-end gap-0.5 pt-0.5 opacity-60 group-hover:opacity-100 transition-opacity">
                        <button onclick="editRpMsg('${m.id}')" class="icon-btn w-7 h-7" title="Edit" aria-label="Edit">${ICON.pencil}</button>
                        <button onclick="deleteRpMsg('${m.id}')" class="icon-btn icon-btn-danger w-7 h-7" title="Delete" aria-label="Delete">${ICON.trash}</button>
                    </div>
                </div>
            </div>`;
        }

        const isLiveEmpty = Boolean(m._streamTarget && !m.content);
        const liveLabel = (m._statusText || (activeRpSt && activeRpSt.status) || "Typing...");
        const bodyFormatted = isLiveEmpty
            ? `<span class="inline-flex items-center gap-1.5 text-xs text-[#9aa0a6]"><span class="w-1.5 h-1.5 rounded-full bg-[#a8c7fa] animate-bounce"></span><span class="w-1.5 h-1.5 rounded-full bg-[#a8c7fa] animate-bounce" style="animation-delay:150ms"></span><span>${escapeHtml(liveLabel)}</span></span>`
            : (formatRpText(m.content, speakerColors) + (m._streamTarget ? `<span class="stream-cursor-bar"></span>` : ""));

        const headerLabel = (isGroup && effSpeakers.length)
            ? effSpeakers.join(", ")
            : activeChat.character_name;
        const safetyWarnHtml = m.safety_warning
            ? `<div class="p-2.5 rounded-xl bg-amber-500/10 border border-amber-400/30 text-[11.5px] text-amber-200 leading-relaxed">${escapeHtml(m.safety_warning)}</div>`
            : "";

        return `${locDivider}
        <div class="flex justify-start gap-3 group">
            <img src="${charAvatar}" onerror="this.src='/static/og-image.jpg'" class="w-7 h-7 rounded-full object-cover border border-white/10 shrink-0 mt-1 hidden sm:block">
            <div oncontextmenu="event.preventDefault(); openMsgContextMenu('rp', '${m.id}')" ontouchstart="startMsgLongPress(event, 'rp', '${m.id}')" ontouchmove="moveMsgLongPress(event)" ontouchend="cancelMsgLongPress()" ontouchcancel="cancelMsgLongPress()" class="flex-1 min-w-0 space-y-1.5">
                ${safetyWarnHtml}
                <div class="flex items-center justify-between gap-2 flex-wrap">
                    <div class="flex items-center gap-1.5 min-w-0 flex-wrap">
                        <span class="text-xs font-semibold text-[#eceef1] truncate">${escapeHtml(headerLabel)}</span>
                        ${paceChip}
                        ${whisperBadge}
                    </div>
                    <div class="flex items-center gap-0.5 opacity-70 group-hover:opacity-100 transition-opacity">
                        ${swipeNav}
                        <button onclick="editRpMsg('${m.id}')" class="icon-btn w-7 h-7" title="Edit" aria-label="Edit">${ICON.pencil}</button>
                        <button onclick="deleteRpMsg('${m.id}')" class="icon-btn icon-btn-danger w-7 h-7" title="Delete" aria-label="Delete">${ICON.trash}</button>
                    </div>
                </div>
                <div ${m._streamTarget ? 'id="rpStreamTarget"' : ''} class="text-[14.5px] lg:text-[15px] leading-[1.72] text-[#e3e5e8]">${bodyFormatted}</div>
                ${failedBadge}
                ${continueBtn}
                ${mediaHtml}
            </div>
        </div>`;
    }).join("") + `</div>`;
}

function toggleSceneDrawer() {
    document.getElementById("rpSceneDrawer")?.classList.toggle("hidden");
    document.getElementById("memoryDrawer")?.classList.add("hidden");
    document.getElementById("rpParamsDrawer")?.classList.add("hidden");
}
function toggleMemoryDrawer() {
    document.getElementById("memoryDrawer")?.classList.toggle("hidden");
    document.getElementById("rpSceneDrawer")?.classList.add("hidden");
    document.getElementById("rpParamsDrawer")?.classList.add("hidden");
}
function toggleRpParams() {
    document.getElementById("rpParamsDrawer")?.classList.toggle("hidden");
    document.getElementById("rpSceneDrawer")?.classList.add("hidden");
    document.getElementById("memoryDrawer")?.classList.add("hidden");
}

function getRpRequestOptions() {
    return {
        temperature: parseFloat(document.getElementById("rpTemp")?.value || "0.85"),
        context_limit: parseInt(document.getElementById("rpContextLimit")?.value || "16384", 10),
        memory_keep_recent: parseInt(document.getElementById("rpMemoryKeepRecent")?.value ?? "12", 10),
        image_detail: document.getElementById("rpImageDetail")?.value || "auto"
    };
}

function renderRpAttachStrip() {
    const strip = document.getElementById("rpAttachStrip");
    if (!strip) return;
    const list = Array.isArray(STATE.rpAttachments) ? STATE.rpAttachments : [];
    if (!list.length) {
        strip.classList.add("hidden");
        strip.innerHTML = "";
        return;
    }
    strip.classList.remove("hidden");
    strip.innerHTML = list.map((att, idx) => `
        <div class="flex items-center gap-2 pl-1.5 pr-2 py-1 rounded-xl bg-[#202226] border border-white/[0.08] text-xs text-[#eceef1]">
            <img src="${att.data_url}" class="w-7 h-7 rounded-lg object-cover">
            <span class="max-w-[120px] truncate">${escapeHtml(att.name)}</span>
            <button type="button" onclick="removeRpAttachment(${idx})" class="icon-btn icon-btn-danger w-5 h-5" title="Remove">${ICON.close}</button>
        </div>`
    ).join("");
}

function removeRpAttachment(idx) {
    if (!Array.isArray(STATE.rpAttachments)) return;
    STATE.rpAttachments.splice(idx, 1);
    renderRpAttachStrip();
}

async function handleRpFileSelect(input) {
    const files = Array.from(input.files || []);
    if (!files.length) return;
    if (!Array.isArray(STATE.rpAttachments)) STATE.rpAttachments = [];
    for (const f of files) {
        if (STATE.rpAttachments.length >= 6) {
            alert("You can attach up to 6 images per message.");
            break;
        }
        if (f.size > 20 * 1024 * 1024) {
            alert(`${f.name} exceeds the 20 MB limit.`);
            continue;
        }
        const att = await readFileAsAttachment(f);
        if (att && att.kind === "image") STATE.rpAttachments.push(att);
    }
    input.value = "";
    renderRpAttachStrip();
}

async function handleRpPaste(event) {
    const items = Array.from((event.clipboardData && event.clipboardData.items) || []);
    const imgItems = items.filter(it => it.type && it.type.startsWith("image/"));
    if (!imgItems.length) return;
    event.preventDefault();
    if (!Array.isArray(STATE.rpAttachments)) STATE.rpAttachments = [];
    for (const it of imgItems) {
        if (STATE.rpAttachments.length >= 6) break;
        const file = it.getAsFile();
        if (!file) continue;
        const att = await readFileAsAttachment(file);
        if (att && att.kind === "image") STATE.rpAttachments.push(att);
    }
    renderRpAttachStrip();
}

async function generateRpSceneImage() {
    if (!STATE.activeRpChat) return alert("Please select a character first!");
    const btn = document.getElementById("rpSceneBtn");
    btn.disabled = true; btn.innerText = "Generating...";
    try {
        const res = await fetch(`/api/rp/chats/${STATE.activeRpChat.id}/scene-image`, {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
                prompt: document.getElementById("rpScenePrompt").value,
                strength: document.getElementById("rpSceneStrength").value,
                model_id: document.getElementById("imgModelSelect").value
            })
        });
        const data = await res.json();
        if (!res.ok || data.error) return alert(data.error || "Could not generate scene image.");
        document.getElementById("rpScenePrompt").value = "";
        document.getElementById("rpSceneDrawer").classList.add("hidden");
        if (data.media) { STATE.media.unshift(data.media); renderMediaGalleries(); }
        updateChatInState(data.chat); STATE.user.credits = data.credits; renderHeader();
    } catch (err) {
        alert("Connection error: " + err.message);
    } finally {
        btn.disabled = false; btn.innerText = "Draw Scene";
    }
}

function _isTransientStreamNetErr(err, wasBackgrounded) {
    if (wasBackgrounded || document.visibilityState === "hidden") return true;
    const msg = String((err && err.message) || err || "");
    const name = String((err && err.name) || "");
    if (name === "AbortError" || name === "TypeError") {
        return /network|fetch|load failed|aborted|connection|body|stream|reset|eof/i.test(msg);
    }
    return /network error|failed to fetch|load failed|connection lost|err_network/i.test(msg);
}

async function _recoverAfterBackgroundDisconnect(kind, prevChatId) {
    if (document.visibilityState === "hidden") {
        await new Promise(resolve => {
            const onVis = () => {
                if (document.visibilityState === "visible") {
                    document.removeEventListener("visibilitychange", onVis);
                    resolve();
                }
            };
            document.addEventListener("visibilitychange", onVis);
            setTimeout(() => { document.removeEventListener("visibilitychange", onVis); resolve(); }, 15000);
        });
    }
    await new Promise(r => setTimeout(r, 450));
    try {
        for (let attempt = 0; attempt < 5; attempt++) {
            await loadInit();
            if (kind === "ast" && prevChatId && Array.isArray(STATE.assistant_chats)) {
                const match = STATE.assistant_chats.find(c => c.id === prevChatId);
                if (match) {
                    const mList = match.messages || [];
                    const lastM = mList[mList.length - 1];
                    if (lastM && lastM.role === "user" && attempt < 4) {
                        await new Promise(r => setTimeout(r, 1800));
                        continue;
                    }
                    STATE.activeAstChat = match;
                    renderAssistantSidebar();
                    renderAssistantMessages();
                    break;
                }
            } else if (kind === "rp" && prevChatId && Array.isArray(STATE.chats)) {
                const match = STATE.chats.find(c => c.id === prevChatId);
                if (match) {
                    const mList = match.messages || [];
                    const lastM = mList[mList.length - 1];
                    if (lastM && lastM.role === "user" && attempt < 4) {
                        await new Promise(r => setTimeout(r, 1800));
                        continue;
                    }
                    STATE.activeRpChat = match;
                    renderRpSidebar();
                    renderRpMessages();
                    break;
                }
            }
            break;
        }
        if (typeof showAppToast === "function") showAppToast("Connection restored");
        return true;
    } catch (_) {
        return false;
    }
}

async function sendRpMessage() {
    if (!STATE.activeRpChat) return alert("Please select a character from the sidebar first!");
    const rpChatId = STATE.activeRpChat.id;
    if (RP_ACTIVE_STREAMS.has(rpChatId)) {
        stopRpStream(rpChatId);
        return;
    }

    const input = document.getElementById("rpInput");
    const content = input.value.trim();
    const attsToSend = Array.isArray(STATE.rpAttachments) ? [...STATE.rpAttachments] : [];
    const chatRef = STATE.chats.find(c => c.id === rpChatId) || STATE.activeRpChat;
    const isGroupContinue = Boolean(chatRef && chatRef.is_group && !content && !attsToSend.length);
    if (!content && !attsToSend.length && !isGroupContinue) return;
    input.value = ""; input.style.height = '';
    STATE.rpAttachments = [];
    renderRpAttachStrip();

    const tempUserId = "tmp_u_" + Date.now();
    const tempAiId = "tmp_a_" + Date.now();
    const displayUserTxt = content || (isGroupContinue ? "(Continue)" : "(Attached Image)");
    chatRef.messages.push({ id: tempUserId, role: "user", content: displayUserTxt, is_continue: isGroupContinue || undefined, attachments: attsToSend, swipes: [displayUserTxt], active_swipe: 0 });
    const aiMsgObj = { id: tempAiId, role: "assistant", content: "", swipes: [""], active_swipe: 0, _streamTarget: true };
    chatRef.messages.push(aiMsgObj);

    const rpStreamState = {
        chatId: rpChatId,
        streamId: null,
        abortCtrl: new AbortController(),
        text: "",
        status: "",
        userStopped: false,
        msgObj: aiMsgObj
    };
    RP_ACTIVE_STREAMS.set(rpChatId, rpStreamState);
    renderRpSidebar();
    renderRpMessages();

    const activeWhisperTo = (chatRef && chatRef.is_group && STATE.rpWhisperTo) ? STATE.rpWhisperTo : null;
    if (activeWhisperTo) {
        chatRef.messages[chatRef.messages.length - 2].whisper_to = activeWhisperTo;
        if (chatRef.user_location) chatRef.messages[chatRef.messages.length - 2].location = chatRef.user_location;
    }

    let rafScheduled = false;
    const flushRpStreamDom = () => {
        rafScheduled = false;
        if (!STATE.activeRpChat || STATE.activeRpChat.id !== rpChatId) return;
        const targetEl = document.getElementById("rpStreamTarget");
        if (targetEl) {
            const spColors = STATE.activeRpChat.is_group ? _getActiveGroupSpeakerColors() : null;
            const liveLabel = rpStreamState.status || "Typing...";
            targetEl.innerHTML = rpStreamState.text
                ? (formatRpText(rpStreamState.text, spColors) + `<span class="stream-cursor-bar"></span>`)
                : `<span class="inline-flex items-center gap-1.5 text-xs text-[#9aa0a6]"><span class="w-1.5 h-1.5 rounded-full bg-[#a8c7fa] animate-bounce"></span><span>${escapeHtml(liveLabel)}</span></span>`;
        }
    };
    const scheduleRpUpdate = () => {
        if (!rafScheduled) {
            rafScheduled = true;
            requestAnimationFrame(flushRpStreamDom);
        }
    };

    const rpOpts = getRpRequestOptions();
    let completedCleanly = false;
    let wasBackgrounded = (document.visibilityState === "hidden");
    const _visWatch = () => { if (document.visibilityState === "hidden") wasBackgrounded = true; };
    document.addEventListener("visibilitychange", _visWatch);
    try {
        const reqBody = {
            content,
            attachments: attsToSend,
            model_id: document.getElementById("rpModelSelect").value,
            ...rpOpts
        };
        if (isGroupContinue) reqBody.continue_scene = true;
        if (activeWhisperTo) reqBody.whisper_to = activeWhisperTo;
        const res = await fetch(`/api/rp/chats/${rpChatId}/message/stream`, {
            method: "POST", headers: {"Content-Type": "application/json"},
            signal: rpStreamState.abortCtrl.signal,
            body: JSON.stringify(reqBody)
        });
        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            throw new Error(errData.error || "No response received.");
        }
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        const processLines = (lines) => {
            for (const line of lines) {
                const trimmed = line.trim();
                if (!trimmed.startsWith("data:")) continue;
                const evt = JSON.parse(trimmed.slice(5).trim());
                if (evt.error) throw new Error(evt.error);
                if (evt.stream_id) rpStreamState.streamId = evt.stream_id;
                if (evt.status) {
                    rpStreamState.status = evt.status;
                    aiMsgObj._statusText = evt.status;
                    scheduleRpUpdate();
                }
                if (evt.quota) {
                    STATE.quota = evt.quota;
                    renderHeader();
                }
                if (evt.safety_warning && typeof showAppToast === "function") {
                    showAppToast(evt.safety_warning);
                }
                if (evt.reset_stream) {
                    rpStreamState.text = "";
                    aiMsgObj.content = "";
                    scheduleRpUpdate();
                }
                if (evt.delta) {
                    rpStreamState.text += evt.delta;
                    aiMsgObj.content = rpStreamState.text;
                    scheduleRpUpdate();
                }
                if ((evt.done || evt.stopped) && evt.chat) {
                    completedCleanly = true;
                    RP_ACTIVE_STREAMS.delete(rpChatId);
                    if (evt.credits !== undefined && evt.credits !== null) STATE.user.credits = evt.credits;
                    if (evt.quota) STATE.quota = evt.quota;
                    renderHeader();
                    updateChatInState(evt.chat);
                    if (STATE.activeRpChat && STATE.activeRpChat.id !== rpChatId && typeof showAppToast === "function") {
                        showAppToast(`${evt.chat.character_name || "Roleplay"} reply ready`);
                    }
                }
            }
        };
        while (true) {
            const { value, done } = await reader.read();
            if (value) buffer += decoder.decode(value, { stream: true });
            const parts = buffer.split("\n\n");
            buffer = done ? "" : (parts.pop() || "");
            if (parts.length) processLines(parts);
            if (done) break;
        }
    } catch (err) {
        if (rpStreamState.userStopped) {
            completedCleanly = true;
            delete aiMsgObj._streamTarget;
            if (!rpStreamState.text) {
                chatRef.messages = chatRef.messages.filter(m => m.id !== tempAiId);
            }
            if (STATE.activeRpChat && STATE.activeRpChat.id === rpChatId) renderRpMessages();
            return;
        }
        if (_isTransientStreamNetErr(err, wasBackgrounded)) {
            const ok = await _recoverAfterBackgroundDisconnect("rp", rpChatId);
            if (ok) {
                completedCleanly = true;
                return;
            }
        }
        if (!rpStreamState.text) {
            chatRef.messages = chatRef.messages.filter(m => m.id !== tempUserId && m.id !== tempAiId);
            if (STATE.activeRpChat && STATE.activeRpChat.id === rpChatId) renderRpMessages();
        }
        alert("Could not send message: " + err.message);
    } finally {
        document.removeEventListener("visibilitychange", _visWatch);
        RP_ACTIVE_STREAMS.delete(rpChatId);
        if (!completedCleanly && rpStreamState.text) {
            delete aiMsgObj._streamTarget;
            flushRpStreamDom();
        }
        renderRpSidebar();
        updateRpSendButton();
    }
}

async function regenerateLastRp() {
    if (!STATE.activeRpChat || !STATE.activeRpChat.messages.length) return;
    const rpChatId = STATE.activeRpChat.id;
    if (RP_ACTIVE_STREAMS.has(rpChatId)) return;

    const box = document.getElementById("rpMessagesBox");
    const chatRef = STATE.chats.find(c => c.id === rpChatId) || STATE.activeRpChat;
    const msgs = chatRef.messages;
    const lastMsg = msgs[msgs.length - 1];
    const hasTrailingAi = (lastMsg && lastMsg.role === "assistant");
    let aiMsgObj;
    if (hasTrailingAi) {
        lastMsg._streamTarget = true;
        lastMsg.content = "";
        aiMsgObj = lastMsg;
    } else {
        aiMsgObj = { id: "tmp_rp_" + Date.now(), role: "assistant", content: "", _streamTarget: true };
        msgs.push(aiMsgObj);
    }

    const rpStreamState = {
        chatId: rpChatId,
        streamId: null,
        abortCtrl: new AbortController(),
        text: "",
        status: "",
        userStopped: false,
        msgObj: aiMsgObj
    };
    RP_ACTIVE_STREAMS.set(rpChatId, rpStreamState);
    renderRpSidebar();
    renderRpMessages();

    let rafScheduled = false;
    const flushRpStreamDom = () => {
        rafScheduled = false;
        if (!STATE.activeRpChat || STATE.activeRpChat.id !== rpChatId) return;
        const targetEl = document.getElementById("rpStreamTarget");
        if (targetEl) {
            const spColors = STATE.activeRpChat.is_group ? _getActiveGroupSpeakerColors() : null;
            const liveLabel = rpStreamState.status || "Typing...";
            targetEl.innerHTML = rpStreamState.text
                ? (formatRpText(rpStreamState.text, spColors) + `<span class="stream-cursor-bar"></span>`)
                : `<span class="inline-flex items-center gap-1.5 text-xs text-[#9aa0a6]"><span class="w-1.5 h-1.5 rounded-full bg-[#a8c7fa] animate-bounce"></span><span>${escapeHtml(liveLabel)}</span></span>`;
        }
    };
    const scheduleRpUpdate = () => {
        if (!rafScheduled) {
            rafScheduled = true;
            requestAnimationFrame(flushRpStreamDom);
        }
    };

    const rpOpts = getRpRequestOptions();
    let completedCleanly = false;
    let wasBackgrounded = (document.visibilityState === "hidden");
    const _visWatch = () => { if (document.visibilityState === "hidden") wasBackgrounded = true; };
    document.addEventListener("visibilitychange", _visWatch);
    try {
        const res = await fetch(`/api/rp/chats/${rpChatId}/regenerate/stream`, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            signal: rpStreamState.abortCtrl.signal,
            body: JSON.stringify({model_id: document.getElementById("rpModelSelect").value, ...rpOpts})
        });
        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            throw new Error(errData.error || "Could not regenerate.");
        }
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        const processLines = (lines) => {
            for (const line of lines) {
                const trimmed = line.trim();
                if (!trimmed.startsWith("data:")) continue;
                const evt = JSON.parse(trimmed.slice(5).trim());
                if (evt.error) throw new Error(evt.error);
                if (evt.stream_id) rpStreamState.streamId = evt.stream_id;
                if (evt.status) {
                    rpStreamState.status = evt.status;
                    aiMsgObj._statusText = evt.status;
                    scheduleRpUpdate();
                }
                if (evt.quota) { STATE.quota = evt.quota; renderHeader(); }
                if (evt.reset_stream) {
                    rpStreamState.text = "";
                    aiMsgObj.content = "";
                    scheduleRpUpdate();
                }
                if (evt.delta) {
                    rpStreamState.text += evt.delta;
                    aiMsgObj.content = rpStreamState.text;
                    scheduleRpUpdate();
                }
                if ((evt.done || evt.stopped) && evt.chat) {
                    completedCleanly = true;
                    RP_ACTIVE_STREAMS.delete(rpChatId);
                    if (evt.credits !== undefined && evt.credits !== null) STATE.user.credits = evt.credits;
                    if (evt.quota) STATE.quota = evt.quota;
                    renderHeader();
                    updateChatInState(evt.chat);
                }
            }
        };
        while (true) {
            const { value, done } = await reader.read();
            if (value) buffer += decoder.decode(value, { stream: true });
            const parts = buffer.split("\n\n");
            buffer = done ? "" : (parts.pop() || "");
            if (parts.length) processLines(parts);
            if (done) break;
        }
    } catch (err) {
        if (rpStreamState.userStopped) {
            completedCleanly = true;
            delete aiMsgObj._streamTarget;
            if (STATE.activeRpChat && STATE.activeRpChat.id === rpChatId) renderRpMessages();
            return;
        }
        if (_isTransientStreamNetErr(err, wasBackgrounded)) {
            const ok = await _recoverAfterBackgroundDisconnect("rp", rpChatId);
            if (ok) {
                completedCleanly = true;
                return;
            }
        }
        alert("Error: " + err.message);
    } finally {
        document.removeEventListener("visibilitychange", _visWatch);
        RP_ACTIVE_STREAMS.delete(rpChatId);
        if (!completedCleanly) {
            if (!hasTrailingAi && chatRef.messages.length && String(chatRef.messages[chatRef.messages.length - 1].id || "").startsWith("tmp_rp_")) {
                chatRef.messages.pop();
            } else if (chatRef.messages.length) {
                delete chatRef.messages[chatRef.messages.length - 1]._streamTarget;
            }
            if (STATE.activeRpChat && STATE.activeRpChat.id === rpChatId) renderRpMessages();
        }
        renderRpSidebar();
        updateRpSendButton();
    }
}

async function continueTruncatedRpMsg(msgId) {
    const chatRef = STATE.activeRpChat;
    if (!chatRef || !chatRef.is_group) return;
    const rpChatId = chatRef.id;
    if (RP_ACTIVE_STREAMS.has(rpChatId)) return;
    const targetMsg = (chatRef.messages || []).find(m => m.id === msgId && m.role === "assistant");
    if (!targetMsg) return;

    const origText = String(targetMsg.content || "");
    targetMsg._streamTarget = true;
    const rpStreamState = {
        chatId: rpChatId,
        streamId: null,
        abortCtrl: new AbortController(),
        text: origText,
        status: "Continuing...",
        userStopped: false,
        msgObj: targetMsg,
    };
    RP_ACTIVE_STREAMS.set(rpChatId, rpStreamState);
    renderRpSidebar();
    renderRpMessages();

    let rafScheduled = false;
    const flushDom = () => {
        rafScheduled = false;
        if (!STATE.activeRpChat || STATE.activeRpChat.id !== rpChatId) return;
        const el = document.getElementById("rpStreamTarget");
        if (el) {
            const spColors = _getActiveGroupSpeakerColors();
            el.innerHTML = formatRpText(rpStreamState.text, spColors) + `<span class="stream-cursor-bar"></span>`;
        }
    };
    const scheduleDom = () => {
        if (!rafScheduled) {
            rafScheduled = true;
            requestAnimationFrame(flushDom);
        }
    };

    let completed = false;
    try {
        const res = await fetch(`/api/rp/group-chats/${rpChatId}/continue-message/stream`, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            signal: rpStreamState.abortCtrl.signal,
            body: JSON.stringify({
                msg_id: msgId,
                model_id: document.getElementById("rpModelSelect")?.value || "",
            }),
        });
        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            throw new Error(errData.error || "Could not continue reply.");
        }
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        while (true) {
            const { value, done } = await reader.read();
            if (value) buffer += decoder.decode(value, { stream: true });
            const parts = buffer.split("\n\n");
            buffer = done ? "" : (parts.pop() || "");
            for (const line of parts) {
                const trimmed = line.trim();
                if (!trimmed.startsWith("data:")) continue;
                const evt = JSON.parse(trimmed.slice(5).trim());
                if (evt.error) throw new Error(evt.error);
                if (evt.status) {
                    rpStreamState.status = evt.status;
                }
                if (evt.reset_stream) {
                    rpStreamState.text = "";
                    targetMsg.content = "";
                    scheduleDom();
                }
                if (evt.delta) {
                    rpStreamState.text += evt.delta;
                    targetMsg.content = rpStreamState.text;
                    scheduleDom();
                }
                if (evt.done && evt.chat) {
                    completed = true;
                    RP_ACTIVE_STREAMS.delete(rpChatId);
                    if (evt.credits !== undefined && evt.credits !== null) STATE.user.credits = evt.credits;
                    if (evt.quota) STATE.quota = evt.quota;
                    renderHeader();
                    updateChatInState(evt.chat);
                }
            }
            if (done) break;
        }
    } catch (err) {
        if (!rpStreamState.userStopped) {
            alert("Could not continue reply: " + err.message);
        }
    } finally {
        RP_ACTIVE_STREAMS.delete(rpChatId);
        if (!completed) {
            delete targetMsg._streamTarget;
            if (STATE.activeRpChat && STATE.activeRpChat.id === rpChatId) renderRpMessages();
        }
        renderRpSidebar();
        updateRpSendButton();
    }
}

let MSG_EDIT_CTX = null;
let MSG_CTX_TARGET = null;
let LONG_PRESS_TIMER = null;
let LONG_PRESS_START = null;

function openMsgEditModal(ctx) {
    MSG_EDIT_CTX = ctx;
    const modal = document.getElementById("msgEditModal");
    const ta = document.getElementById("msgEditTextarea");
    const titleEl = document.getElementById("msgEditTitle");
    const regenBtn = document.getElementById("msgEditRegenBtn");
    titleEl.innerText = ctx.role === "user" ? "Edit Prompt" : "Edit Reply";
    ta.value = ctx.content || "";
    if (ctx.role === "user") regenBtn.classList.remove("hidden");
    else regenBtn.classList.add("hidden");
    modal.classList.remove("hidden");
    modal.classList.add("flex");
    setTimeout(() => ta.focus(), 40);
}

function closeMsgEditModal() {
    const modal = document.getElementById("msgEditModal");
    modal.classList.add("hidden");
    modal.classList.remove("flex");
    MSG_EDIT_CTX = null;
}

async function saveMsgEdit(andRegenerate) {
    if (!MSG_EDIT_CTX) return;
    const ctx = MSG_EDIT_CTX;
    const next = document.getElementById("msgEditTextarea").value.trim();
    if (!next) return alert("Message cannot be empty.");

    if (ctx.scope === "rp" && STATE.activeRpChat) {
        const res = await fetch(`/api/rp/chats/${STATE.activeRpChat.id}/message/${ctx.msgId}`, {
            method: "PUT",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({ content: next, trim_after: !!andRegenerate })
        });
        const data = await res.json();
        if (data.error) return alert(data.error);
        if (data.chat) updateChatInState(data.chat);
        closeMsgEditModal();
        if (andRegenerate) await regenerateLastRp();
    } else if (ctx.scope === "ast" && STATE.activeAstChat && STATE.activeAstChat.id) {
        const res = await fetch(`/api/assistant/chats/${STATE.activeAstChat.id}/message/${ctx.idx}`, {
            method: "PUT",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({ content: next, trim_after: !!andRegenerate })
        });
        const data = await res.json();
        if (data.error) return alert(data.error);
        if (data.chat) {
            const cIdx = STATE.assistant_chats.findIndex(c => c.id === data.chat.id);
            if (cIdx > -1) STATE.assistant_chats[cIdx] = data.chat;
            STATE.activeAstChat = data.chat;
            renderAssistantSidebar();
            renderAssistantMessages();
        }
        closeMsgEditModal();
        if (andRegenerate) await regenerateAstChat();
    } else {
        closeMsgEditModal();
    }
}

function startMsgLongPress(e, scope, idOrIdx) {
    if (e.target && e.target.closest && e.target.closest('button, a, input, textarea, select, pre, code')) return;
    cancelMsgLongPress();
    const pt = e.touches && e.touches[0] ? e.touches[0] : e;
    LONG_PRESS_START = { x: pt.clientX || 0, y: pt.clientY || 0 };
    LONG_PRESS_TIMER = setTimeout(() => {
        LONG_PRESS_TIMER = null;
        const sel = window.getSelection ? window.getSelection().toString() : "";
        if (sel && sel.length > 0) return;
        openMsgContextMenu(scope, idOrIdx);
    }, 480);
}

function moveMsgLongPress(e) {
    if (!LONG_PRESS_TIMER || !LONG_PRESS_START) return;
    const pt = e.touches && e.touches[0] ? e.touches[0] : e;
    if (Math.abs((pt.clientX || 0) - LONG_PRESS_START.x) > 10 || Math.abs((pt.clientY || 0) - LONG_PRESS_START.y) > 10) {
        cancelMsgLongPress();
    }
}

function cancelMsgLongPress() {
    if (LONG_PRESS_TIMER) { clearTimeout(LONG_PRESS_TIMER); LONG_PRESS_TIMER = null; }
    LONG_PRESS_START = null;
}

function openMsgContextMenu(scope, idOrIdx) {
    let role = "assistant";
    if (scope === "ast" && STATE.activeAstChat) {
        const m = STATE.activeAstChat.messages[idOrIdx];
        if (!m) return;
        role = m.role;
        document.getElementById("msgContextTitle").innerText = role === "user" ? "Message Actions" : "Assistant Reply Actions";
        document.getElementById("ctxRegenBtn").classList.remove("hidden");
    } else if (scope === "rp" && STATE.activeRpChat) {
        const m = STATE.activeRpChat.messages.find(x => x.id === idOrIdx);
        if (!m) return;
        role = m.role;
        document.getElementById("msgContextTitle").innerText = role === "user" ? "RP Message Actions" : "Character Reply Actions";
        document.getElementById("ctxRegenBtn").classList.remove("hidden");
    } else {
        return;
    }
    MSG_CTX_TARGET = { scope, idOrIdx, role };
    const menu = document.getElementById("msgContextMenu");
    menu.classList.remove("hidden");
    menu.classList.add("flex");
}

function closeMsgContextMenu() {
    const menu = document.getElementById("msgContextMenu");
    menu.classList.add("hidden");
    menu.classList.remove("flex");
    MSG_CTX_TARGET = null;
}

async function handleCtxAction(action) {
    const target = MSG_CTX_TARGET;
    closeMsgContextMenu();
    if (!target) return;
    if (target.scope === "ast" && STATE.activeAstChat) {
        const idx = target.idOrIdx;
        const m = STATE.activeAstChat.messages[idx];
        if (!m) return;
        if (action === "copy") return copyTextToClipboard(m.content || "");
        if (action === "edit") return editAstMsg(idx);
        if (action === "delete") return deleteAstMsg(idx);
        if (action === "regen") return regenerateAstFromIdx(idx);
    } else if (target.scope === "rp" && STATE.activeRpChat) {
        const msgId = target.idOrIdx;
        const m = STATE.activeRpChat.messages.find(x => x.id === msgId);
        if (!m) return;
        if (action === "copy") return copyTextToClipboard(m.content || "");
        if (action === "edit") return editRpMsg(msgId);
        if (action === "delete") return deleteRpMsg(msgId);
        if (action === "regen") {
            if (m.role === "user") {
                const res = await fetch(`/api/rp/chats/${STATE.activeRpChat.id}/message/${msgId}`, {
                    method: "PUT", headers: {"Content-Type": "application/json"},
                    body: JSON.stringify({ content: m.content, trim_after: true })
                });
                const data = await res.json();
                if (data.chat) updateChatInState(data.chat);
            }
            return regenerateLastRp();
        }
    }
}

async function swipeRpMsg(msgId, dir) {
    const res = await fetch(`/api/rp/chats/${STATE.activeRpChat.id}/swipe`, { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({msg_id: msgId, direction: dir}) });
    const data = await res.json(); if (data.chat) updateChatInState(data.chat);
}
async function editRpMsg(msgId) {
    const msg = STATE.activeRpChat && STATE.activeRpChat.messages.find(m => m.id === msgId);
    if (!msg) return;
    openMsgEditModal({ scope: "rp", msgId, role: msg.role, content: msg.content });
}
async function deleteRpMsg(msgId) {
    const res = await fetch(`/api/rp/chats/${STATE.activeRpChat.id}/message/${msgId}`, {method: "DELETE"});
    const data = await res.json(); if (data.chat) updateChatInState(data.chat);
}
async function deleteRpChat(chatId) {
    await fetch(`/api/rp/chats/${chatId}`, {method: "DELETE"});
    STATE.chats = STATE.chats.filter(c => c.id !== chatId);
    if (STATE.activeRpChat && STATE.activeRpChat.id === chatId) STATE.activeRpChat = STATE.chats[0] || null;
    renderRpSidebar(); renderRpMessages();
}
async function manualCompressMemory() {
    if (!STATE.activeRpChat) return;
    const rpOpts = getRpRequestOptions();
    const res = await fetch(`/api/rp/chats/${STATE.activeRpChat.id}/compress`, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ memory_keep_recent: rpOpts.memory_keep_recent })
    });
    const data = await res.json();
    if (data.error) return alert(data.error);
    updateChatInState(data.chat); alert("Memory summarized!");
}
function updateChatInState(updated) {
    if (!updated) return;
    const idx = STATE.chats.findIndex(c => c.id === updated.id);
    if (idx !== -1) STATE.chats[idx] = updated;
    else STATE.chats.unshift(updated);
    if (!STATE.activeRpChat || STATE.activeRpChat.id === updated.id) {
        STATE.activeRpChat = updated;
        const memEl = document.getElementById("memorySummaryText");
        if (memEl) memEl.innerText = updated.memory_summary || "No memory summary yet.";
        const nameEl = document.getElementById("activeCharName");
        if (nameEl) nameEl.innerText = updated.character_name || updated.title || "";
        if (updated.is_group) {
            const loc = updated.user_location || "Main Room";
            const states = updated.character_states || {};
            const presentHere = (updated.character_ids || []).filter(cid => {
                const st = states[cid] || {};
                return st.present !== false && (st.location || loc) === loc;
            }).length;
            const titleEl = document.getElementById("activeCharTitle");
            if (titleEl) titleEl.innerText = `Group RP • ${loc} • ${presentHere} present`;
            renderRpGroupStageBar();
            if (!document.getElementById("rpGroupDrawer")?.classList.contains("hidden")) {
                renderRpGroupDrawer();
            }
        } else {
            document.getElementById("rpGroupStageWrap")?.classList.add("hidden");
            document.getElementById("rpGroupDrawer")?.classList.add("hidden");
        }
        renderRpWhisperBanner();
        renderRpMessages();
    }
    renderRpSidebar();
}

let CODE_BLOCKS_STORE = [];
STATE.astWorkspace = {};
STATE.astActiveFile = "";
STATE.astWsView = "editor";

function toggleAstParams() {
    document.getElementById("astParamsDrawer").classList.toggle("hidden");
}

function onAstCodeModeToggle() {
    const on = document.getElementById("astCodeMode").checked;
    const tempEl = document.getElementById("astTemp");
    if (tempEl) {
        tempEl.value = on ? "0.30" : "0.70";
        document.getElementById("astTempVal").innerText = parseFloat(tempEl.value).toFixed(2);
    }
}

function toggleAstWorkspace(forceOpen = null) {
    const panel = document.getElementById("astWorkspacePanel");
    if (!panel) return;
    const open = forceOpen !== null ? forceOpen : panel.classList.contains("hidden");
    panel.classList.toggle("hidden", !open);
    const btn = document.getElementById("astWorkspaceToggleBtn");
    if (btn) btn.classList.toggle("active", open);
    if (open) renderWorkspaceUI();
}

function setAstWsView(view) {
    STATE.astWsView = view;
    const edWrap = document.getElementById("astWsEditorWrap");
    const pvWrap = document.getElementById("astWsPreviewWrap");
    const localWrap = document.getElementById("astWsLocalMediaWrap");
    const tabsEl = document.getElementById("astWsFileTabs");
    const bEd = document.getElementById("wsTabEditor");
    const bPv = document.getElementById("wsTabPreview");
    const bLocal = document.getElementById("wsTabLocalMedia");
    if (bEd) bEd.classList.remove("active");
    if (bPv) bPv.classList.remove("active");
    if (bLocal) bLocal.classList.remove("active");
    if (edWrap) edWrap.classList.add("hidden");
    if (pvWrap) { pvWrap.classList.add("hidden"); pvWrap.classList.remove("flex"); }
    if (localWrap) { localWrap.classList.add("hidden"); localWrap.classList.remove("flex"); }

    if (view === "preview") {
        if (tabsEl) tabsEl.classList.remove("hidden");
        if (pvWrap) { pvWrap.classList.remove("hidden"); pvWrap.classList.add("flex"); }
        if (bPv) bPv.classList.add("active");
        runWorkspacePreview();
    } else if (view === "local") {
        if (tabsEl) tabsEl.classList.add("hidden");
        if (localWrap) { localWrap.classList.remove("hidden"); localWrap.classList.add("flex"); }
        if (bLocal) bLocal.classList.add("active");
        if (typeof renderLocalMediaTab === "function") renderLocalMediaTab();
    } else {
        if (tabsEl) tabsEl.classList.remove("hidden");
        if (edWrap) edWrap.classList.remove("hidden");
        if (bEd) bEd.classList.add("active");
        renderWorkspaceUI();
    }
}

function syncWorkspaceFromActiveChat() {
    if (document.getElementById("astAppMode")?.checked && typeof onAstAppModeToggle === "function") {
        onAstAppModeToggle();
        return;
    }
    if (STATE.activeAstChat && STATE.activeAstChat.workspace_files && typeof STATE.activeAstChat.workspace_files === "object") {
        STATE.astWorkspace = { ...STATE.activeAstChat.workspace_files };
    } else {
        STATE.astWorkspace = {};
    }
    const keys = Object.keys(STATE.astWorkspace);
    if (!STATE.astActiveFile || !STATE.astWorkspace.hasOwnProperty(STATE.astActiveFile)) {
        STATE.astActiveFile = keys[0] || "";
    }
    renderWorkspaceUI();
}

function renderWorkspaceUI() {
    if (typeof refreshLocalProjectsUi === "function") refreshLocalProjectsUi();
    const tabsEl = document.getElementById("astWsFileTabs");
    const editorEl = document.getElementById("astWsEditor");
    if (!tabsEl || !editorEl) return;

    const files = Object.keys(STATE.astWorkspace).sort();
    if (!files.length) {
        tabsEl.innerHTML = `<span class="text-xs text-[#6c727a] px-1">No files. Click + to create one.</span>`;
        editorEl.value = "";
        updateWorkspaceLineNumbers();
        return;
    }
    if (!STATE.astActiveFile || !STATE.astWorkspace.hasOwnProperty(STATE.astActiveFile)) {
        STATE.astActiveFile = files[0];
    }

    tabsEl.innerHTML = files.map(fpath => {
        const active = fpath === STATE.astActiveFile;
        return `
        <div class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-mono shrink-0 cursor-pointer transition ${active ? 'bg-[#202226] text-[#eceef1] border border-white/15' : 'text-[#9aa0a6] hover:text-white border border-transparent hover:bg-white/[0.04]'}">
            <span onclick="selectWorkspaceFile('${escapeHtml(fpath)}')">${escapeHtml(fpath)}</span>
            <button onclick="deleteWorkspaceFile('${escapeHtml(fpath)}')" class="icon-btn icon-btn-danger w-5 h-5" title="Delete File">${ICON.close}</button>
        </div>`;
    }).join("");

    editorEl.value = STATE.astWorkspace[STATE.astActiveFile] ?? "";
    updateWorkspaceLineNumbers();
}

function selectWorkspaceFile(fpath) {
    STATE.astActiveFile = fpath;
    renderWorkspaceUI();
    if (STATE.astWsView === "preview") runWorkspacePreview();
}

function createWorkspaceFile() {
    const name = prompt("Enter file or folder path (e.g. index.html, css/style.css):", "index.html");
    if (!name || !name.trim()) return;
    const clean = name.trim().replace(/^\/+/, "");
    if (!STATE.astWorkspace.hasOwnProperty(clean)) {
        STATE.astWorkspace[clean] = "";
    }
    STATE.astActiveFile = clean;
    toggleAstWorkspace(true);
    setAstWsView("editor");
    renderWorkspaceUI();
    if (document.getElementById("astAppMode")?.checked && typeof AethelLocalFS !== "undefined") {
        AethelLocalFS.writeProjectFile(STATE.astLocalProject || "default", clean, STATE.astWorkspace[clean]);
    } else {
        saveWorkspaceToServer(false);
    }
}

function deleteWorkspaceFile(fpath) {
    if (!confirm(`Delete ${fpath}?`)) return;
    delete STATE.astWorkspace[fpath];
    if (STATE.astActiveFile === fpath) {
        STATE.astActiveFile = Object.keys(STATE.astWorkspace)[0] || "";
    }
    renderWorkspaceUI();
    if (document.getElementById("astAppMode")?.checked && typeof AethelLocalFS !== "undefined") {
        AethelLocalFS.deleteProjectFile(STATE.astLocalProject || "default", fpath);
    } else {
        saveWorkspaceToServer(false);
    }
}

function onWorkspaceEditorInput() {
    const editorEl = document.getElementById("astWsEditor");
    if (!STATE.astActiveFile) {
        STATE.astActiveFile = "index.html";
    }
    STATE.astWorkspace[STATE.astActiveFile] = editorEl.value;
    updateWorkspaceLineNumbers();
    if (document.getElementById("astAppMode")?.checked && typeof AethelLocalFS !== "undefined") {
        const activeFile = STATE.astActiveFile;
        const val = editorEl.value;
        const proj = STATE.astLocalProject || "default";
        clearTimeout(window._astLocalSaveTimer);
        window._astLocalSaveTimer = setTimeout(() => {
            AethelLocalFS.writeProjectFile(proj, activeFile, val);
        }, 350);
    }
}

function updateWorkspaceLineNumbers() {
    const editorEl = document.getElementById("astWsEditor");
    const lnEl = document.getElementById("astWsLineNumbers");
    if (!editorEl || !lnEl) return;
    const count = Math.max(1, (editorEl.value || "").split("\n").length);
    let out = "";
    for (let i = 1; i <= count; i++) out += i + (i < count ? "\n" : "");
    lnEl.textContent = out;
}

function syncWorkspaceLineScroll() {
    const editorEl = document.getElementById("astWsEditor");
    const lnEl = document.getElementById("astWsLineNumbers");
    if (editorEl && lnEl) lnEl.scrollTop = editorEl.scrollTop;
}

async function saveWorkspaceToServer(showNotice = false) {
    if (document.getElementById("astAppMode")?.checked && typeof AethelLocalFS !== "undefined") {
        const proj = STATE.astLocalProject || "default";
        try {
            await AethelLocalFS.init();
            await AethelLocalFS.createProject(proj);
            for (const [p, c] of Object.entries(STATE.astWorkspace || {})) {
                await AethelLocalFS.writeProjectFile(proj, p, c);
            }
            if (showNotice) alert("Project saved to device folder: " + proj);
        } catch (e) {
            if (showNotice) alert("Could not save to device: " + e.message);
        }
        return;
    }
    if (STATE.activeAstChat) {
        STATE.activeAstChat.workspace_files = { ...STATE.astWorkspace };
        if (STATE.activeAstChat.id) {
            try {
                await fetch(`/api/assistant/chats/${STATE.activeAstChat.id}/workspace`, {
                    method: "POST",
                    headers: {"Content-Type": "application/json"},
                    body: JSON.stringify({ workspace_files: STATE.astWorkspace })
                });
                if (showNotice) alert("Workspace saved to database.");
            } catch (e) {
                if (showNotice) alert("Could not save: " + e.message);
            }
        } else if (showNotice) {
            alert("Files will auto-save once you send your first message.");
        }
    } else if (showNotice) {
        alert("Files ready. They will be saved when you send a message.");
    }
}

function copyActiveWorkspaceFile() {
    if (!STATE.astActiveFile) return;
    copyTextToClipboard(STATE.astWorkspace[STATE.astActiveFile] || "", null);
    alert(`Copied ${STATE.astActiveFile}.`);
}

function downloadActiveWorkspaceFile() {
    if (!STATE.astActiveFile) return;
    downloadTextFile(STATE.astActiveFile.split("/").pop(), STATE.astWorkspace[STATE.astActiveFile] || "");
}

async function saveVmConfigFromUi() {
    const timeout_seconds = parseInt(document.getElementById("vmTimeoutInput")?.value || "120", 10);
    const ram_mb = parseInt(document.getElementById("vmRamInput")?.value || "64", 10);
    const cpu_limit = (document.getElementById("vmCpuInput")?.value || "0.01").trim();
    try {
        const res = await fetch("/api/assistant/vm-config", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({ timeout_seconds, ram_mb, cpu_limit })
        });
        const data = await res.json();
        if (data.success) {
            const metaEl = document.getElementById("astVmMeta");
            if (metaEl) metaEl.innerText = `Sanal Makine (${data.ram_mb} MB RAM · ${data.cpu_limit} CPU · ${data.timeout_seconds}s)`;
        }
    } catch (e) {}
}

async function runWorkspaceInVm() {
    if (!STATE.astActiveFile) return alert("Select a file (.py, .js, .sh) to run first.");
    if (STATE.astActiveFile.toLowerCase().endsWith(".html")) {
        setAstWsView("preview");
        return;
    }
    const wrap = document.getElementById("astVmOutputWrap");
    const outEl = document.getElementById("astVmOutput");
    const metaEl = document.getElementById("astVmMeta");
    const btn = document.getElementById("wsRunVmBtn");
    const timeout_seconds = parseInt(document.getElementById("vmTimeoutInput")?.value || "120", 10);
    const ram_mb = parseInt(document.getElementById("vmRamInput")?.value || "64", 10);
    const cpu_limit = (document.getElementById("vmCpuInput")?.value || "0.01").trim();

    wrap.classList.remove("hidden");
    outEl.className = "m-0 whitespace-pre-wrap text-zinc-300";
    outEl.innerText = `Running in VM (${ram_mb} MB RAM · ${cpu_limit} CPU · ${timeout_seconds}s)...`;
    btn.disabled = true;
    try {
        const res = await fetch("/api/assistant/run", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
                workspace_files: STATE.astWorkspace,
                entry_file: STATE.astActiveFile,
                timeout_seconds,
                ram_mb
            })
        });
        const data = await res.json();
        if (!res.ok && data.error) {
            outEl.className = "m-0 whitespace-pre-wrap text-rose-400";
            outEl.innerText = data.error;
            return;
        }
        metaEl.innerText = `VM (${data.ram_mb || ram_mb} MB RAM · ${cpu_limit} CPU · ${data.timeout_seconds || timeout_seconds}s) · Exit: ${data.exit_code} · ${data.duration_ms} ms`;
        const combined = [data.stdout, data.stderr ? `[STDERR]\n${data.stderr}` : ""].filter(Boolean).join("\n");
        outEl.className = data.exit_code === 0 ? "m-0 whitespace-pre-wrap text-emerald-300" : "m-0 whitespace-pre-wrap text-rose-300";
        outEl.innerText = combined || "(No output)";
    } catch (e) {
        outEl.className = "m-0 whitespace-pre-wrap text-rose-400";
        outEl.innerText = "Connection error: " + e.message;
    } finally {
        btn.disabled = false;
    }
}

function runWorkspacePreview() {
    const frame = document.getElementById("astPreviewFrame");
    const label = document.getElementById("astPreviewLabel");
    if (!frame) return;

    const files = STATE.astWorkspace;
    let entryHtml = "";
    let entryName = "";

    if (STATE.astActiveFile && STATE.astActiveFile.toLowerCase().endsWith(".html")) {
        entryName = STATE.astActiveFile;
        entryHtml = files[entryName] || "";
    } else if (files["index.html"]) {
        entryName = "index.html";
        entryHtml = files["index.html"];
    } else {
        const anyHtml = Object.keys(files).find(k => k.toLowerCase().endsWith(".html"));
        if (anyHtml) {
            entryName = anyHtml;
            entryHtml = files[anyHtml];
        } else {
            const cssAll = Object.entries(files).filter(([k]) => k.endsWith(".css")).map(([,v]) => `<style>${v}</style>`).join("\n");
            const jsAll = Object.entries(files).filter(([k]) => k.endsWith(".js")).map(([,v]) => `<script>${v}<\/script>`).join("\n");
            entryName = STATE.astActiveFile || "sandbox";
            entryHtml = `<!DOCTYPE html><html><head><meta charset="utf-8">${cssAll}</head><body>${jsAll || "<p style='font-family:sans-serif;padding:16px'>Add an .html file to preview.</p>"}</body></html>`;
        }
    }

    // Inline local <link rel="stylesheet" href="..."> and <script src="..."> from virtual workspace
    let bundled = entryHtml;
    bundled = bundled.replace(/<link[^>]+href=["']([^"']+)["'][^>]*>/gi, (match, href) => {
        const norm = href.replace(/^\.?\//, "");
        if (files[norm] !== undefined) return `<style>\n${files[norm]}\n</style>`;
        return match;
    });
    bundled = bundled.replace(/<script[^>]+src=["']([^"']+)["'][^>]*><\/script>/gi, (match, src) => {
        const norm = src.replace(/^\.?\//, "");
        if (files[norm] !== undefined) return `<script>\n${files[norm]}\n<\/script>`;
        return match;
    });

    if (label) label.innerText = `Preview: ${entryName}`;
    frame.srcdoc = bundled;
}

function copyTextToClipboard(text, btnEl) {
    const flashDone = () => {
        if (!btnEl) return;
        const prevHtml = btnEl.innerHTML;
        btnEl.innerHTML = ICON.check;
        setTimeout(() => { btnEl.innerHTML = prevHtml; }, 1400);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(flashDone).catch(() => {
            const ta = document.createElement("textarea");
            ta.value = text;
            document.body.appendChild(ta);
            ta.select();
            document.execCommand("copy");
            document.body.removeChild(ta);
            flashDone();
        });
    } else {
        const ta = document.createElement("textarea");
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
        flashDone();
    }
}

function downloadTextFile(filename, content) {
    const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename || "code.txt";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(a.href);
}

function copyCodeBlock(idx, btnEl) {
    const item = CODE_BLOCKS_STORE[idx];
    if (!item) return;
    copyTextToClipboard(item.code, btnEl);
}

function downloadCodeBlock(idx) {
    const item = CODE_BLOCKS_STORE[idx];
    if (!item) return;
    const extMap = { html: "html", css: "css", js: "js", javascript: "js", py: "py", python: "py", json: "json", ts: "ts", sql: "sql" };
    const fname = item.filename ? item.filename.split("/").pop() : `snippet.${extMap[item.lang] || "txt"}`;
    downloadTextFile(fname, item.code);
}

let _HTML_PREVIEW_ACTIVE_IDX = null;
let _HTML_PREVIEW_RAW_CODE = "";
let _HTML_PREVIEW_RECORDING = false;

function buildResponsiveHtmlPreviewSrcdoc(rawHtml) {
    const code = String(rawHtml || "");
    const bridgeScript = `
<script data-aethel-preview-bridge>
(function(){
  var rec = null, chunks = [];
  function findBestCanvas(){
    var list = Array.prototype.slice.call(document.querySelectorAll("canvas"));
    if (!list.length) return null;
    list.sort(function(a, b){ return (b.width * b.height) - (a.width * a.height); });
    return list[0];
  }
  function notifyMeta(){
    try {
      var c = findBestCanvas();
      window.parent.postMessage({ type: "aethel_preview_meta", hasCanvas: !!c }, "*");
    } catch (_) {}
  }
  window.addEventListener("load", function(){ setTimeout(notifyMeta, 60); setTimeout(notifyMeta, 450); });
  setTimeout(notifyMeta, 120);
  window.addEventListener("message", function(ev){
    var d = ev && ev.data;
    if (!d || typeof d !== "object") return;
    if (d.type === "aethel_start_canvas_record") {
      var canvas = findBestCanvas();
      if (!canvas || typeof canvas.captureStream !== "function" || typeof MediaRecorder === "undefined") {
        window.parent.postMessage({ type: "aethel_canvas_record_error", error: "Canvas stream recording is not supported in this browser." }, "*");
        return;
      }
      try {
        chunks = [];
        var stream = canvas.captureStream(30);
        var mime = MediaRecorder.isTypeSupported("video/webm;codecs=vp9")
          ? "video/webm;codecs=vp9"
          : (MediaRecorder.isTypeSupported("video/webm") ? "video/webm" : "");
        rec = mime ? new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: 4000000 }) : new MediaRecorder(stream);
        rec.ondataavailable = function(e){ if (e.data && e.data.size > 0) chunks.push(e.data); };
        rec.onstop = function(){
          try {
            var blob = new Blob(chunks, { type: rec.mimeType || "video/webm" });
            var reader = new FileReader();
            reader.onloadend = function(){
              window.parent.postMessage({ type: "aethel_canvas_video", dataUrl: reader.result, mimeType: blob.type || "video/webm" }, "*");
            };
            reader.readAsDataURL(blob);
          } catch (err) {
            window.parent.postMessage({ type: "aethel_canvas_record_error", error: String(err && err.message || err) }, "*");
          }
          rec = null;
        };
        rec.start(250);
        window.parent.postMessage({ type: "aethel_canvas_record_started" }, "*");
      } catch (err) {
        window.parent.postMessage({ type: "aethel_canvas_record_error", error: String(err && err.message || err) }, "*");
      }
    } else if (d.type === "aethel_stop_canvas_record") {
      if (rec && rec.state !== "inactive") rec.stop();
    }
  });
})();
<\/script>`;

    let out = code;
    const viewportMeta = `<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">`;
    const responsiveStyle = `<style data-aethel-resp>html,body{max-width:100vw;box-sizing:border-box;}canvas{touch-action:none;max-width:100%;}</style>`;

    if (!/name\s*=\s*["']viewport["']/i.test(out)) {
        if (/<head[^>]*>/i.test(out)) out = out.replace(/<head[^>]*>/i, (m) => m + "\n" + viewportMeta);
        else out = viewportMeta + "\n" + out;
    }
    if (/<\/head>/i.test(out)) out = out.replace(/<\/head>/i, responsiveStyle + "\n</head>");
    else out = responsiveStyle + "\n" + out;

    if (/<\/body>/i.test(out)) out = out.replace(/<\/body>/i, bridgeScript + "\n</body>");
    else out = out + "\n" + bridgeScript;

    return out;
}

function isInteractiveAnimationHtml(item) {
    if (!item || !item.code) return false;
    const lang = String(item.lang || "").toLowerCase();
    if (lang !== "html" && lang !== "htm") return false;
    const c = String(item.code);
    const isFullDoc = /<html|<body|<!doctype/i.test(c);
    if (!isFullDoc) return false;
    return /(<canvas\b|<svg\b|requestAnimationFrame|three\.js|\bTHREE\.|gsap\b|matter\.js|p5\.js|@keyframes)/i.test(c);
}

window.addEventListener("message", (ev) => {
    const d = ev && ev.data;
    if (!d || typeof d !== "object") return;
    const recBtn = document.getElementById("aethelHtmlPreviewRecordBtn");
    const recLbl = document.getElementById("aethelHtmlPreviewRecordLabel");
    if (d.type === "aethel_preview_meta") {
        if (recBtn) recBtn.classList.toggle("hidden", !d.hasCanvas);
    } else if (d.type === "aethel_canvas_record_started") {
        _HTML_PREVIEW_RECORDING = true;
        if (recBtn) recBtn.className = "px-2.5 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer animate-pulse";
        if (recLbl) recLbl.textContent = "Stop & Save (.webm)";
    } else if (d.type === "aethel_canvas_video" && d.dataUrl) {
        _HTML_PREVIEW_RECORDING = false;
        if (recBtn) recBtn.className = "px-2.5 py-1.5 rounded-lg bg-[#25272c] hover:bg-[#32353d] text-[#e3e3e3] text-xs font-medium flex items-center gap-1.5 cursor-pointer";
        if (recLbl) recLbl.textContent = "Record (.webm)";
        const a = document.createElement("a");
        a.href = d.dataUrl;
        a.download = `aethel-animation-${Date.now()}.webm`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        if (typeof showAppToast === "function") showAppToast("Animation exported as .webm");
    } else if (d.type === "aethel_canvas_record_error") {
        _HTML_PREVIEW_RECORDING = false;
        if (recBtn) recBtn.className = "px-2.5 py-1.5 rounded-lg bg-[#25272c] hover:bg-[#32353d] text-[#e3e3e3] text-xs font-medium flex items-center gap-1.5 cursor-pointer";
        if (recLbl) recLbl.textContent = "Record (.webm)";
        alert(d.error || "Could not record canvas animation.");
    }
});

function restartHtmlPreview() {
    const frame = document.getElementById("aethelHtmlPreviewFrame");
    if (!frame || !_HTML_PREVIEW_RAW_CODE) return;
    _HTML_PREVIEW_RECORDING = false;
    const recBtn = document.getElementById("aethelHtmlPreviewRecordBtn");
    const recLbl = document.getElementById("aethelHtmlPreviewRecordLabel");
    if (recBtn) {
        recBtn.className = "hidden px-2.5 py-1.5 rounded-lg bg-[#25272c] hover:bg-[#32353d] text-[#e3e3e3] text-xs font-medium flex items-center gap-1.5 cursor-pointer";
    }
    if (recLbl) recLbl.textContent = "Record (.webm)";
    frame.srcdoc = "";
    setTimeout(() => {
        frame.srcdoc = buildResponsiveHtmlPreviewSrcdoc(_HTML_PREVIEW_RAW_CODE);
    }, 25);
}

function toggleHtmlPreviewRecording() {
    const frame = document.getElementById("aethelHtmlPreviewFrame");
    if (!frame || !frame.contentWindow) return;
    if (_HTML_PREVIEW_RECORDING) {
        frame.contentWindow.postMessage({ type: "aethel_stop_canvas_record" }, "*");
    } else {
        frame.contentWindow.postMessage({ type: "aethel_start_canvas_record" }, "*");
    }
}

function closeHtmlPreviewModal() {
    const modal = document.getElementById("aethelHtmlPreviewModal");
    if (!modal) return;
    _HTML_PREVIEW_RECORDING = false;
    modal.classList.add("hidden");
    const frame = document.getElementById("aethelHtmlPreviewFrame");
    if (frame) frame.srcdoc = "";
}

function openHtmlPreviewModal(idx) {
    const item = CODE_BLOCKS_STORE[idx];
    if (!item) return;
    _HTML_PREVIEW_ACTIVE_IDX = idx;
    _HTML_PREVIEW_RAW_CODE = item.code || "";
    _HTML_PREVIEW_RECORDING = false;
    let modal = document.getElementById("aethelHtmlPreviewModal");
    if (!modal) {
        modal = document.createElement("div");
        modal.id = "aethelHtmlPreviewModal";
        modal.className = "fixed inset-0 z-[200] w-full h-[100dvh] bg-[#131417] flex flex-col p-0 m-0";
        modal.innerHTML = `
            <div class="w-full h-full flex flex-col overflow-hidden bg-[#131417]">
                <div class="flex items-center justify-between gap-2 px-3 py-2.5 border-b border-[#25272c] bg-[#18191d] shrink-0 overflow-x-auto">
                    <span id="aethelHtmlPreviewTitle" class="text-xs sm:text-sm font-medium text-[#e3e3e3] truncate min-w-0">Live HTML Preview</span>
                    <div class="flex items-center gap-1.5 shrink-0">
                        <button id="aethelHtmlPreviewRestartBtn" type="button" onclick="restartHtmlPreview()" class="px-2.5 py-1.5 rounded-lg bg-[#25272c] hover:bg-[#32353d] text-[#e3e3e3] text-xs font-medium flex items-center gap-1 cursor-pointer" title="Restart Animation">
                            <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>
                            <span>Restart</span>
                        </button>
                        <button id="aethelHtmlPreviewRecordBtn" type="button" onclick="toggleHtmlPreviewRecording()" class="hidden px-2.5 py-1.5 rounded-lg bg-[#25272c] hover:bg-[#32353d] text-[#e3e3e3] text-xs font-medium flex items-center gap-1.5 cursor-pointer" title="Record Canvas to Video (.webm)">
                            <span class="w-2 h-2 rounded-full bg-rose-400"></span>
                            <span id="aethelHtmlPreviewRecordLabel">Record (.webm)</span>
                        </button>
                        <button id="aethelHtmlPreviewDownloadBtn" type="button" class="px-2.5 py-1.5 rounded-lg bg-[#25272c] hover:bg-[#32353d] text-[#e3e3e3] text-xs font-medium flex items-center gap-1 cursor-pointer">
                            ${ICON.download}<span>Download</span>
                        </button>
                        <button id="aethelHtmlPreviewWsBtn" type="button" class="px-2.5 py-1.5 rounded-lg bg-[#25272c] hover:bg-[#32353d] text-[#e3e3e3] text-xs font-medium hidden sm:inline-flex items-center gap-1 cursor-pointer">
                            ${ICON.save}<span>Workspace</span>
                        </button>
                        <button type="button" onclick="closeHtmlPreviewModal()" class="px-3 py-1.5 rounded-lg bg-[#3c2020] hover:bg-[#522929] text-[#ffd6d6] text-xs font-medium cursor-pointer">Close</button>
                    </div>
                </div>
                <iframe id="aethelHtmlPreviewFrame" class="w-full flex-1 min-h-0 bg-white border-0" sandbox="allow-scripts allow-forms allow-popups allow-modals allow-downloads"></iframe>
            </div>`;
        modal.addEventListener("click", (e) => {
            if (e.target === modal) closeHtmlPreviewModal();
        });
        document.body.appendChild(modal);
    }
    const recBtn = document.getElementById("aethelHtmlPreviewRecordBtn");
    const recLbl = document.getElementById("aethelHtmlPreviewRecordLabel");
    if (recBtn) recBtn.className = "hidden px-2.5 py-1.5 rounded-lg bg-[#25272c] hover:bg-[#32353d] text-[#e3e3e3] text-xs font-medium flex items-center gap-1.5 cursor-pointer";
    if (recLbl) recLbl.textContent = "Record (.webm)";
    const titleEl = document.getElementById("aethelHtmlPreviewTitle");
    if (titleEl) titleEl.textContent = item.filename ? `Preview: ${item.filename}` : "Live HTML Preview";
    const dlBtn = document.getElementById("aethelHtmlPreviewDownloadBtn");
    if (dlBtn) dlBtn.onclick = () => downloadCodeBlock(idx);
    const wsBtn = document.getElementById("aethelHtmlPreviewWsBtn");
    if (wsBtn) wsBtn.onclick = () => { closeHtmlPreviewModal(); saveCodeBlockToWorkspace(idx, true); };
    const frame = document.getElementById("aethelHtmlPreviewFrame");
    if (frame) frame.srcdoc = buildResponsiveHtmlPreviewSrcdoc(_HTML_PREVIEW_RAW_CODE);
    modal.classList.remove("hidden");
}

function saveCodeBlockToWorkspace(idx, openPreview = false) {
    const item = CODE_BLOCKS_STORE[idx];
    if (!item) return;
    let targetPath = item.filename;
    if (!targetPath) {
        const extMap = { html: "index.html", css: "style.css", js: "app.js", javascript: "app.js", py: "main.py", python: "main.py", json: "data.json" };
        targetPath = prompt("Save to workspace as:", extMap[item.lang] || "code.txt");
        if (!targetPath || !targetPath.trim()) return;
        targetPath = targetPath.trim().replace(/^\/+/, "");
    }
    STATE.astWorkspace[targetPath] = item.code;
    STATE.astActiveFile = targetPath;
    toggleAstWorkspace(true);
    renderWorkspaceUI();
    if (document.getElementById("astAppMode")?.checked && typeof AethelLocalFS !== "undefined") {
        AethelLocalFS.writeProjectFile(STATE.astLocalProject || "default", targetPath, STATE.astWorkspace[targetPath]);
    } else {
        saveWorkspaceToServer(false);
    }
    if (openPreview) setAstWsView("preview");
    else setAstWsView("editor");
}

function applyLinePatchBlock(idx, btnEl) {
    const item = CODE_BLOCKS_STORE[idx];
    if (!item) return;
    let targetPath = item.filename || STATE.astActiveFile;
    if (!targetPath || !STATE.astWorkspace.hasOwnProperty(targetPath)) {
        targetPath = prompt("Apply patch to which file?", targetPath || "index.html");
        if (!targetPath) return;
    }
    const original = STATE.astWorkspace[targetPath] ?? "";
    let lines = original.split("\n");

    const patchLines = item.code.split("\n");
    const ops = [];
    let i = 0;
    while (i < patchLines.length) {
        const header = patchLines[i].trim();
        let m = header.match(/^REPLACE\s+(\d+)(?:\s*-\s*(\d+))?$/i);
        if (m) {
            const start = parseInt(m[1], 10);
            const end = m[2] ? parseInt(m[2], 10) : start;
            const body = [];
            i++;
            while (i < patchLines.length && patchLines[i].trim() !== "END") {
                body.push(patchLines[i]);
                i++;
            }
            ops.push({ type: "replace", start, end, body });
            i++;
            continue;
        }
        m = header.match(/^INSERT_AFTER\s+(\d+)$/i);
        if (m) {
            const lineNo = parseInt(m[1], 10);
            const body = [];
            i++;
            while (i < patchLines.length && patchLines[i].trim() !== "END") {
                body.push(patchLines[i]);
                i++;
            }
            ops.push({ type: "insert", start: lineNo, end: lineNo, body });
            i++;
            continue;
        }
        m = header.match(/^DELETE\s+(\d+)(?:\s*-\s*(\d+))?$/i);
        if (m) {
            const start = parseInt(m[1], 10);
            const end = m[2] ? parseInt(m[2], 10) : start;
            ops.push({ type: "delete", start, end, body: [] });
            i++;
            continue;
        }
        i++;
    }

    if (!ops.length) {
        alert("No valid patch command (REPLACE / INSERT_AFTER / DELETE) found.");
        return;
    }

    // Apply bottom-up so earlier line numbers stay valid
    ops.sort((a, b) => b.start - a.start);
    for (const op of ops) {
        if (op.type === "replace") {
            const idxStart = Math.max(0, op.start - 1);
            const delCount = Math.max(0, op.end - op.start + 1);
            lines.splice(idxStart, delCount, ...op.body);
        } else if (op.type === "insert") {
            const idxAfter = Math.min(lines.length, Math.max(0, op.start));
            lines.splice(idxAfter, 0, ...op.body);
        } else if (op.type === "delete") {
            const idxStart = Math.max(0, op.start - 1);
            const delCount = Math.max(0, op.end - op.start + 1);
            lines.splice(idxStart, delCount);
        }
    }

    STATE.astWorkspace[targetPath] = lines.join("\n");
    STATE.astActiveFile = targetPath;
    toggleAstWorkspace(true);
    renderWorkspaceUI();
    if (STATE.astWsView === "preview") runWorkspacePreview();
    if (document.getElementById("astAppMode")?.checked && typeof AethelLocalFS !== "undefined") {
        AethelLocalFS.writeProjectFile(STATE.astLocalProject || "default", targetPath, STATE.astWorkspace[targetPath]);
    } else {
        saveWorkspaceToServer(false);
    }
    if (btnEl) {
        btnEl.innerText = "Applied";
        setTimeout(() => { btnEl.innerText = "Apply Patch"; }, 1800);
    }
}

window.handleInlineImgError = function (imgEl) {
    try {
        const card = (imgEl && imgEl.closest && imgEl.closest(".inline-img-card")) || (imgEl && imgEl.parentElement);
        if (!card) return;
        const alt = (imgEl.dataset && imgEl.dataset.alt) || card.getAttribute("data-alt") || "Image";
        const u = (imgEl.dataset && imgEl.dataset.url) || card.getAttribute("data-url") || imgEl.getAttribute("src") || "";
        if (card.tagName === "A") {
            card.className = "text-[#a8c7fa] underline underline-offset-2 hover:text-white transition break-all";
            card.textContent = u ? `${alt} (${u})` : alt;
            return;
        }
        const link = document.createElement("a");
        link.href = u || "#";
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.className = "text-[#a8c7fa] underline underline-offset-2 hover:text-white transition break-all inline-block my-1";
        link.textContent = u ? `${alt} (${u})` : alt;
        card.replaceWith(link);
    } catch (_) {}
};

window.openInlineMarkdownLightbox = function (imgEl) {
    const card = imgEl && imgEl.closest && imgEl.closest(".inline-img-card");
    const u = (card && card.getAttribute("data-local-url")) || (imgEl && imgEl.getAttribute("src")) || (card && card.getAttribute("data-url")) || "";
    if (!u) return;
    if (typeof openLightbox === "function") openLightbox(u, "image", "");
};

window.editInlineMarkdownImg = function (btnEl) {
    const card = btnEl && btnEl.closest && btnEl.closest(".inline-img-card");
    const localUrl = (btnEl && btnEl.getAttribute("data-local-url")) || (card && card.getAttribute("data-local-url")) || "";
    const fid = (btnEl && btnEl.getAttribute("data-fid")) || (card && card.getAttribute("data-fid")) || "";
    const rawUrl = localUrl || (btnEl && btnEl.getAttribute("data-url")) || (card && card.getAttribute("data-url")) || "";
    if (!rawUrl || typeof openImg2ImgModal !== "function") return;
    openImg2ImgModal({ scope: "ast", fileId: fid, sourceUrl: rawUrl });
};

window.importRemoteImageToAstChat = async function (btnEl) {
    if (!btnEl) return;
    const existingFid = btnEl.getAttribute("data-tag-fid") || "";
    if (existingFid) {
        toggleRefSessionFile(existingFid);
        return;
    }
    if (!STATE.activeAstChat || !STATE.activeAstChat.id) {
        alert("Open a chat or send a message before tagging images.");
        return;
    }
    const card = btnEl.closest && btnEl.closest(".inline-img-card");
    const rawUrl = btnEl.getAttribute("data-url") || (card && card.getAttribute("data-url")) || "";
    const title = btnEl.getAttribute("data-alt") || (card && card.getAttribute("data-alt")) || "Web Image";
    if (!rawUrl) return;

    const origText = btnEl.textContent || "Tag";
    btnEl.disabled = true;
    btnEl.textContent = "...";

    const tryImport = async (payload) => {
        const res = await fetch(`/api/assistant/chats/${STATE.activeAstChat.id}/import-image`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        let data = {};
        try { data = await res.json(); } catch (_) {}
        return { res, data };
    };

    try {
        let { res, data } = await tryImport({ url: rawUrl, caption: title });
        if ((!res.ok || !data.success) && card) {
            const imgEl = card.querySelector("img");
            if (imgEl && imgEl.complete && imgEl.naturalWidth > 0) {
                try {
                    const canvas = document.createElement("canvas");
                    canvas.width = imgEl.naturalWidth;
                    canvas.height = imgEl.naturalHeight;
                    const ctx = canvas.getContext("2d");
                    if (ctx) {
                        ctx.drawImage(imgEl, 0, 0);
                        const dataUrl = canvas.toDataURL("image/png");
                        if (dataUrl && dataUrl.startsWith("data:image/")) {
                            ({ res, data } = await tryImport({ url: rawUrl, caption: title, data_url: dataUrl }));
                        }
                    }
                } catch (_) {}
            }
        }

        if (!res.ok || !data.success || !data.file || !data.file.file_id) {
            btnEl.textContent = origText;
            alert((data && data.error) || "Could not import image to chat.");
            return;
        }

        const fid = data.file.file_id;
        const localUrl = data.media_url || data.file.media_url || "";
        if (data.chat) {
            const idx = STATE.assistant_chats.findIndex(c => c.id === data.chat.id);
            if (idx > -1) STATE.assistant_chats[idx] = data.chat;
            else STATE.assistant_chats.unshift(data.chat);
            STATE.activeAstChat = data.chat;
        } else {
            if (!Array.isArray(STATE.activeAstChat.session_files)) STATE.activeAstChat.session_files = [];
            STATE.activeAstChat.session_files.push(data.file);
        }

        if (!STATE.astReferencedFileIds.includes(fid)) {
            STATE.astReferencedFileIds.push(fid);
        }

        btnEl.setAttribute("data-tag-fid", fid);
        btnEl.setAttribute("title", `Tag for Model (${fid})`);
        if (card) {
            card.setAttribute("data-fid", fid);
            if (localUrl) card.setAttribute("data-local-url", localUrl);
            const editBtn = card.querySelector('[onclick*="editInlineMarkdownImg"]');
            if (editBtn) {
                editBtn.setAttribute("data-fid", fid);
                if (localUrl) editBtn.setAttribute("data-local-url", localUrl);
            }
        }
        renderAstSessionFilesUI();
    } catch (e) {
        btnEl.textContent = origText;
        alert("Could not import image.");
    } finally {
        btnEl.disabled = false;
    }
};

function stripAstInternalTags(rawText, hideIncompleteTail = false) {
    if (!rawText) return "";
    let out = String(rawText)
        .replace(/\[\[\s*GENERATE_PDF\s*:[^\]]*\]\][\s\S]*?\[\[\s*\/GENERATE_PDF\s*\]\]/gi, "")
        .replace(/`?\[{1,2}\s*FS_WRITE\s*:[^\]]*\]{1,2}[\s\S]*?\[{1,2}\s*\/FS_WRITE\s*\]{1,2}`?/gi, "")
        .replace(/`?\[{1,2}\s*FS_PATCH\s*:[^\]]*\]{1,2}[\s\S]*?\[{1,2}\s*\/FS_PATCH\s*\]{1,2}`?/gi, "")
        .replace(/`?\[{1,2}\s*LIST_FILES\s*\]{1,2}`?/gi, "")
        .replace(/\[GOALS:\s*\[[\s\S]*?\]\s*\]/gi, "")
        .replace(/\[\s*Assistant\s+Generated\/Attached\s+Media\s*:[^\]]*\]/gi, "")
        .replace(/\(Delivered in this turn:[^\n\)]*\)/gi, "");

    const tagNames = (
        "GENERATE_IMAGE|GENERATE_VIDEO|EDIT_IMAGE|ATTACH_IMAGE|FETCH_IMAGE|SEND_IMAGE|SHOW_IMAGE|SHOW_FILE|EMBED_URL|" +
        "IMAGE_SEARCH|SEARCH_IMAGES|FIND_IMAGES|FIRECRAWL_IMAGES|INSPECT_IMAGE|VIEW_IMAGE|ANALYZE_IMAGE|" +
        "READ_FILE|READ_MEMORY|SEARCH_FILES|FIND_FILES|LIST_FILES|LABEL_FILE|TAG_FILE|TITLE_FILE|RENAME_FILE|" +
        "FETCH_URL|WEB_SCRAPE|WEB_SEARCH|FIRECRAWL_SEARCH|SEARCH_WEB|" +
        "FIRECRAWL_SCRAPE|FIRECRAWL_MAP|FIRECRAWL_CRAWL|FIRECRAWL_EXTRACT|FIRECRAWL|STATUS|HEADLINE|ERROR_REPORT|REPORT|" +
        "FS_MKDIR|FS_LIST|FS_SEARCH|FS_READ|FS_DELETE|FETCH_MEDIA|DOWNLOAD_FILE|RELAY_MEDIA|ATTACH_VIDEO|ATTACH_FILE|" +
        "ASK_USER|IDENTITY_SEARCH|TTS_SPEAK|GENERATE_MUSIC|GENERATE_SFX|PROJECT_FILES"
    );
    const openRe = new RegExp("`?(\\[{1,2})\\s*(?:" + tagNames + ")\\s*:", "ig");
    let result = "";
    let cursor = 0;
    let m;
    while ((m = openRe.exec(out)) !== null) {
        result += out.slice(cursor, m.index);
        const openCount = m[1].length;
        let i = openRe.lastIndex;
        let braceDepth = 0;
        let bracketDepth = 0;
        let inStr = false;
        let strCh = "";
        let esc = false;
        let endIdx = -1;
        while (i < out.length) {
            const ch = out[i];
            if (inStr) {
                if (esc) esc = false;
                else if (ch === "\\") esc = true;
                else if (ch === strCh) inStr = false;
            } else {
                if (braceDepth > 0 && (ch === '"' || ch === "'")) {
                    inStr = true;
                    strCh = ch;
                } else if (ch === "{") {
                    braceDepth++;
                } else if (ch === "}") {
                    if (braceDepth > 0) braceDepth--;
                } else if (ch === "[") {
                    bracketDepth++;
                } else if (ch === "]") {
                    if (braceDepth === 0 && bracketDepth === 0) {
                        if (openCount === 2 && i + 1 < out.length && out[i + 1] === "]") {
                            endIdx = i + 2;
                        } else {
                            endIdx = i + 1;
                        }
                        if (endIdx < out.length && out[endIdx] === "`") endIdx++;
                        break;
                    } else if (bracketDepth > 0) {
                        bracketDepth--;
                    }
                }
            }
            i++;
        }
        if (endIdx !== -1) {
            cursor = endIdx;
            openRe.lastIndex = endIdx;
        } else {
            if (hideIncompleteTail) {
                cursor = out.length;
                break;
            }
            result += out.slice(m.index, openRe.lastIndex);
            cursor = openRe.lastIndex;
        }
    }
    if (cursor < out.length) result += out.slice(cursor);

    if (hideIncompleteTail) {
        result = result
            .replace(/`?\[\[\s*GENERATE_PDF\s*:[\s\S]*$/i, "")
            .replace(/`?\[{1,2}\s*FS_(?:WRITE|PATCH)\s*:[\s\S]*$/i, "")
            .replace(/`?\[GOALS\s*:[\s\S]*$/i, "")
            .replace(/`?\[{1,2}\s*(?:GENERATE_IMAGE|GENERATE_VIDEO|EDIT_IMAGE|ATTACH_IMAGE|FETCH_IMAGE|SEND_IMAGE|SHOW_IMAGE|SHOW_FILE|EMBED_URL|IMAGE_SEARCH|SEARCH_IMAGES|FIND_IMAGES|FIRECRAWL_IMAGES|INSPECT_IMAGE|VIEW_IMAGE|ANALYZE_IMAGE|READ_FILE|READ_MEMORY|SEARCH_FILES|FIND_FILES|LIST_FILES|LABEL_FILE|TAG_FILE|TITLE_FILE|RENAME_FILE|FETCH_URL|WEB_SCRAPE|WEB_SEARCH|FIRECRAWL_SEARCH|SEARCH_WEB|FIRECRAWL_SCRAPE|FIRECRAWL_MAP|FIRECRAWL_CRAWL|FIRECRAWL_EXTRACT|FIRECRAWL|STATUS|HEADLINE|ERROR_REPORT|REPORT|FS_MKDIR|FS_LIST|FS_SEARCH|FS_READ|FS_DELETE|FS_WRITE|FS_PATCH|FETCH_MEDIA|DOWNLOAD_FILE|RELAY_MEDIA|ATTACH_VIDEO|ATTACH_FILE|ASK_USER|IDENTITY_SEARCH|TTS_SPEAK|GENERATE_MUSIC|GENERATE_SFX|PROJECT_FILES)\b[\s\S]*$/i, "");
    }
    return result.replace(/\n{3,}/g, "\n\n").trim();
}

function _applyInlineRichFormatting(s) {
    let x = s.replace(/\^([0-9,.\-\s]{1,16})\^/g, '<sup class="text-[10px] text-[#a8c7fa] ml-0.5">$1</sup>');
    x = x.replace(/~~([^~]+)~~/g, '<del class="text-[#9aa0a6] line-through">$1</del>');
    x = x.replace(/\*\*([^*]+)\*\*/g, '<strong class="text-white font-semibold">$1</strong>');
    x = x.replace(/\*([^*\n]+)\*/g, '<em class="text-[#c4c7c5] italic">$1</em>');
    x = linkifySafeHtml(x);
    return x;
}

function formatInlineMarkdown(text) {
    if (!text) return "";
    const codeSlots = [];
    const putSlot = (html) => {
        const idx = codeSlots.length;
        codeSlots.push(html);
        return `\u0000CODE${idx}\u0000`;
    };

    let safe = escapeHtml(text);
    safe = safe.replace(/`([^`\n]+)`/g, (_, code) => {
        if (/^https?:\/\/[^\s<>"']+$/i.test(code)) {
            return putSlot(`<a href="${code}" target="_blank" rel="noopener noreferrer" class="text-[#a8c7fa] underline underline-offset-2 hover:text-white transition break-all"><code class="inline-code">${code}</code></a>`);
        }
        return putSlot(`<code class="inline-code">${code}</code>`);
    });
    safe = safe.replace(/!\[([^\]]*)\]\((https?:\/\/(?:[^\s()]+|\([^\s()]*\))+)(?:\s+(?:&quot;[^&]*&quot;|"[^"]*"))?\)/gi, (_, alt, url) => {
        const cleanAlt = alt || "Image";
        return putSlot(
            `<div class="inline-img-card my-2 max-w-sm rounded-2xl overflow-hidden bg-[#17181b] border border-white/[0.08] flex flex-col" data-url="${url}" data-alt="${cleanAlt}">` +
                `<img src="${url}" alt="${cleanAlt}" data-alt="${cleanAlt}" data-url="${url}" loading="lazy" onclick="openInlineMarkdownLightbox(this)" class="w-full max-h-72 object-cover cursor-pointer bg-black/20" onerror="handleInlineImgError(this)">` +
                `<div class="px-3 py-2 flex items-center justify-between gap-2 text-xs text-[#9aa0a6]">` +
                    `<span class="truncate">${cleanAlt}</span>` +
                    `<div class="flex items-center gap-1 shrink-0">` +
                        `<button type="button" data-url="${url}" data-alt="${cleanAlt}" onclick="importRemoteImageToAstChat(this)" class="px-2 h-7 rounded-lg text-[11px] font-medium transition border border-white/10 text-[#c4c7c5] hover:bg-white/[0.06] hover:text-white" title="Import & Tag for Model">Tag</button>` +
                        `<button type="button" data-url="${url}" data-alt="${cleanAlt}" onclick="AethelRamMedia.saveRemoteUrlCardToDeviceFolder(this)" class="px-2 h-7 rounded-lg text-[11px] font-medium transition border border-white/10 text-[#c4c7c5] hover:bg-white/[0.06] hover:text-white" title="Save to Device Folder">Save</button>` +
                        `<button type="button" data-url="${url}" data-alt="${cleanAlt}" onclick="editInlineMarkdownImg(this)" class="icon-btn w-7 h-7 text-[#a8c7fa]" title="Edit (Img2Img)" aria-label="Edit Image">${ICON.wand}</button>` +
                        `<a href="${url}" target="_blank" rel="noopener noreferrer" class="icon-btn w-7 h-7 text-[#eceef1]" title="Open Original">${ICON.eye}</a>` +
                    `</div>` +
                `</div>` +
            `</div>`
        );
    });

    // Markdown Tables
    safe = safe.replace(/(?:^|\n)(\|[^\n]+\|\n\|[\s:|\-]+\|\n(?:\|[^\n]+\|(?:\n|$))+)/g, (full, tblRaw) => {
        const lead = full.startsWith("\n") ? "\n" : "";
        const rows = tblRaw.trim().split("\n").map(r => r.trim());
        if (rows.length < 3) return full;
        const parseCells = (line) => line.replace(/^\||\|$/g, "").split("|").map(c => _applyInlineRichFormatting(c.trim()));
        const headers = parseCells(rows[0]);
        const bodyRows = rows.slice(2).map(parseCells);
        const thHtml = headers.map(h => `<th>${h}</th>`).join("");
        const trHtml = bodyRows.map(cols => `<tr>${cols.map(c => `<td>${c}</td>`).join("")}</tr>`).join("");
        return lead + putSlot(`<div class="ast-md-table-wrap"><table class="ast-md-table"><thead><tr>${thHtml}</tr></thead><tbody>${trHtml}</tbody></table></div>`);
    });

    safe = safe.replace(/^#### (.+)$/gm, '<div class="text-[14px] font-semibold text-[#dbeafe] mt-2.5 mb-1">$1</div>');
    safe = safe.replace(/^### (.+)$/gm, '<div class="text-[15px] font-semibold text-white mt-3 mb-1">$1</div>');
    safe = safe.replace(/^## (.+)$/gm, '<div class="text-base font-semibold text-white mt-3.5 mb-1.5">$1</div>');
    safe = safe.replace(/^# (.+)$/gm, '<div class="text-lg font-semibold text-white mt-4 mb-2">$1</div>');
    safe = safe.replace(/^[ \t]*(?:-{3,}|\*{3,})[ \t]*$/gm, '<hr class="ast-md-hr">');

    safe = _applyInlineRichFormatting(safe);

    // Blockquotes
    safe = safe.replace(/(?:^|\n)((?:&gt; ?[^\n]*(?:\n|$))+)/g, (full, qBlock) => {
        const lead = full.startsWith("\n") ? "\n" : "";
        const inner = qBlock.trim().split("\n").map(ln => ln.replace(/^&gt;\s?/, "")).join("<br>");
        return lead + putSlot(`<blockquote class="ast-md-blockquote">${inner}</blockquote>`);
    });

    // Unordered Lists
    safe = safe.replace(/(?:^|\n)((?:[ \t]*(?:-|\*|•) [^\n]+(?:\n|$))+)/g, (full, uBlock) => {
        const lead = full.startsWith("\n") ? "\n" : "";
        const items = uBlock.trim().split("\n").map(ln => `<li>${ln.replace(/^[ \t]*(?:-|\*|•) /, "")}</li>`).join("");
        return lead + putSlot(`<ul class="ast-md-list">${items}</ul>`);
    });

    // Ordered Lists
    safe = safe.replace(/(?:^|\n)((?:[ \t]*\d+\. [^\n]+(?:\n|$))+)/g, (full, oBlock) => {
        const lead = full.startsWith("\n") ? "\n" : "";
        const items = oBlock.trim().split("\n").map(ln => `<li>${ln.replace(/^[ \t]*\d+\. /, "")}</li>`).join("");
        return lead + putSlot(`<ol class="ast-md-list">${items}</ol>`);
    });

    for (let pass = 0; pass < 2; pass++) {
        safe = safe.replace(/\u0000CODE(\d+)\u0000/g, (_, i) => codeSlots[Number(i)] || "");
    }
    return safe.replace(/\n/g, "<br>").replace(/(<\/(?:table|div|blockquote|ul|ol)>|<hr[^>]*>)(?:<br>)+/gi, "$1");
}

function formatAssistantContent(rawText, isStreaming = false) {
    if (!rawText) return "";
    rawText = stripAstInternalTags(rawText, isStreaming);
    const regex = /```([^\n]*)\n([\s\S]*?)```/g;
    let lastIdx = 0;
    let out = "";
    let match;

    while ((match = regex.exec(rawText)) !== null) {
        const before = rawText.slice(lastIdx, match.index);
        if (before.trim()) {
            out += `<div class="leading-[1.74]">${formatInlineMarkdown(before)}</div>`;
        }
        const headerRaw = (match[1] || "").trim();
        const codeBody = (match[2] || "").replace(/\n$/, "");
        let lang = "code";
        let filename = "";
        if (headerRaw.includes(":")) {
            const parts = headerRaw.split(":");
            lang = (parts[0] || "code").trim().toLowerCase();
            filename = parts.slice(1).join(":").trim();
        } else if (headerRaw) {
            lang = headerRaw.toLowerCase();
        }

        const blockIdx = CODE_BLOCKS_STORE.length;
        CODE_BLOCKS_STORE.push({ lang, filename, code: codeBody });

        const isPatch = (lang === "patch");
        const isVmConfig = (lang === "vm" && filename === "config");
        const isHtml = (lang === "html" || filename.toLowerCase().endsWith(".html"));
        const badgeText = filename ? `${lang} / ${filename}` : lang;

        const codeLinesHtml = codeBody.split("\n").map((ln, idx) =>
            `<div class="code-line"><span class="code-ln">${idx + 1}</span><span class="code-txt">${escapeHtml(ln)}</span></div>`
        ).join("");

        const actionBtns = isVmConfig
            ? `<button onclick="applyVmConfigBlock(${blockIdx}, this)" class="px-2.5 py-1 rounded-lg btn-surface text-xs font-medium">Apply VM</button>`
            : (isPatch
                ? `<button onclick="applyLinePatchBlock(${blockIdx}, this)" class="px-2.5 py-1 rounded-lg btn-surface text-xs font-medium">Apply</button>
                   <button onclick="copyCodeBlock(${blockIdx}, this)" class="icon-btn w-7 h-7" title="Copy">${ICON.copy}</button>`
                : (isHtml
                    ? `<button onclick="openHtmlPreviewModal(${blockIdx})" class="px-2.5 py-1 rounded-lg bg-[#27462d] hover:bg-[#325b3a] text-[#d3f9d8] text-xs font-medium flex items-center gap-1" title="Open In-App">${ICON.eye}<span>Open</span></button>
                       <button onclick="downloadCodeBlock(${blockIdx})" class="px-2.5 py-1 rounded-lg btn-surface text-xs font-medium flex items-center gap-1" title="HTML Download">${ICON.download}<span>Download</span></button>
                       <button onclick="copyCodeBlock(${blockIdx}, this)" class="icon-btn w-7 h-7" title="Copy">${ICON.copy}</button>
                       <button onclick="saveCodeBlockToWorkspace(${blockIdx}, false)" class="icon-btn w-7 h-7" title="Workspacena Save">${ICON.save}</button>`
                    : `<button onclick="copyCodeBlock(${blockIdx}, this)" class="icon-btn w-7 h-7" title="Copy">${ICON.copy}</button>
                       <button onclick="saveCodeBlockToWorkspace(${blockIdx}, false)" class="icon-btn w-7 h-7" title="Workspacena Save">${ICON.save}</button>
                       <button onclick="downloadCodeBlock(${blockIdx})" class="icon-btn w-7 h-7" title="Download">${ICON.download}</button>`));

        out += `
        <div class="code-card">
            <div class="code-card-header">
                <span class="text-xs font-mono font-medium text-[#9aa0a6]">${escapeHtml(badgeText)}</span>
                <div class="flex items-center gap-0.5">${actionBtns}</div>
            </div>
            <div class="code-pre">${codeLinesHtml}</div>
        </div>`;
        lastIdx = regex.lastIndex;
    }

    let rest = rawText.slice(lastIdx);
    if (isStreaming && rest.includes("```")) {
        const openIdx = rest.indexOf("```");
        const beforeOpen = rest.slice(0, openIdx);
        if (beforeOpen.trim()) {
            out += `<div class="leading-[1.74]">${formatInlineMarkdown(beforeOpen)}</div>`;
        }
        const liveFence = rest.slice(openIdx + 3);
        const nlPos = liveFence.indexOf("\n");
        const hdr = nlPos >= 0 ? liveFence.slice(0, nlPos).trim() : liveFence.trim();
        const body = nlPos >= 0 ? liveFence.slice(nlPos + 1) : "";
        const liveLines = body.split("\n").map((ln, idx) =>
            `<div class="code-line"><span class="code-ln">${idx + 1}</span><span class="code-txt">${escapeHtml(ln)}</span></div>`
        ).join("");
        out += `
        <div class="code-card border-[#a8c7fa]/30">
            <div class="code-card-header">
                <span class="text-xs font-mono font-medium text-[#a8c7fa]">${escapeHtml(hdr || "code")} · writing...</span>
            </div>
            <div class="code-pre">${liveLines}</div>
        </div>`;
        rest = "";
    }
    if (rest) {
        out += `<div class="leading-[1.74]">${formatInlineMarkdown(rest)}</div>`;
    }
    return out;
}

async function applyVmConfigBlock(idx, btnEl) {
    const item = CODE_BLOCKS_STORE[idx];
    if (!item) return;
    const payload = {};
    item.code.split("\n").forEach(line => {
        const m = line.trim().match(/^(timeout|ram|cpu)\s*=\s*(.+)$/i);
        if (!m) return;
        const k = m[1].toLowerCase();
        const v = m[2].trim();
        if (k === "timeout") payload.timeout_seconds = parseInt(v, 10);
        if (k === "ram") payload.ram_mb = parseInt(v, 10);
        if (k === "cpu") payload.cpu_limit = v;
    });
    const res = await fetch("/api/assistant/vm-config", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (data.success) {
        if (document.getElementById("vmTimeoutInput")) document.getElementById("vmTimeoutInput").value = data.timeout_seconds;
        if (document.getElementById("vmRamInput")) document.getElementById("vmRamInput").value = data.ram_mb;
        if (document.getElementById("vmCpuInput")) document.getElementById("vmCpuInput").value = data.cpu_limit;
        const metaEl = document.getElementById("astVmMeta");
        if (metaEl) metaEl.innerText = `Sanal Makine (${data.ram_mb} MB RAM · ${data.cpu_limit} CPU · ${data.timeout_seconds}s)`;
        if (btnEl) {
            btnEl.innerText = "Applied";
            setTimeout(() => { btnEl.innerText = "Apply VM Settings"; }, 1800);
        }
    }
}

function getAstStreamKey(chat) {
    if (!chat) return null;
    return chat.id || chat._streamKey || null;
}

function updateAstSendButton() {
    const btn = document.getElementById("astSendBtn");
    if (!btn) return;
    const key = getAstStreamKey(STATE.activeAstChat);
    const isStreaming = Boolean(key && AST_ACTIVE_STREAMS.has(key));
    if (isStreaming) {
        btn.disabled = false;
        btn.className = "btn-stop-stream w-9 h-9 rounded-full flex items-center justify-center shrink-0 mb-0.5 cursor-pointer";
        btn.title = "Stop Reply";
        btn.innerHTML = _stopStreamSvgIcon();
    } else {
        btn.disabled = false;
        btn.className = "btn-primary w-9 h-9 rounded-full flex items-center justify-center shrink-0 mb-0.5 cursor-pointer";
        btn.title = "Send";
        btn.innerHTML = ICON.send;
    }
}

function handleAstSendOrStop() {
    const key = getAstStreamKey(STATE.activeAstChat);
    if (key && AST_ACTIVE_STREAMS.has(key)) {
        stopAssistantStream(key);
        return;
    }
    sendAssistantMessage();
}

function stopAssistantStream(key) {
    const st = AST_ACTIVE_STREAMS.get(key);
    if (!st) return;
    st.userStopped = true;
    if (st.streamId) {
        fetch(`/api/stream/stop/${encodeURIComponent(st.streamId)}`, { method: "POST" }).catch(() => {});
    }
    if (st.abortCtrl) {
        setTimeout(() => {
            if (AST_ACTIVE_STREAMS.has(key)) {
                try { st.abortCtrl.abort(); } catch (_) {}
            }
        }, 650);
    }
    updateAstSendButton();
}

const AST_SLASH_COMMANDS = [
    { cmd: "/code", title: "Multi-File Project", desc: "Create folder-structured code & ZIP export", tpl: "Create clean, modular multi-file source code using ```lang:folder/file.ext``` blocks for:\n" },
    { cmd: "/search", title: "Deep Web Research", desc: "Live web search with cited summary", tpl: "Search the web and provide a cited research summary on:\n" },
    { cmd: "/identity", title: "Cross-Platform Identity", desc: "Search GitHub, Bluesky, Reddit & link hubs", tpl: "Search public sources for linked accounts and aliases of:\n" },
    { cmd: "/ask", title: "Interactive Plan & Ask", desc: "Clarify choices with [ASK_USER] cards first", tpl: "Before starting, ask me for my preferences using [ASK_USER] interactive cards, then proceed:\n" },
    { cmd: "/voice", title: "Text-to-Speech (TTS)", desc: "Generate AI voiceover audio", tpl: "Speak this text using TTS and share the audio player:\n" },
    { cmd: "/music", title: "Music & Sound Effects", desc: "Generate AI music or SFX", tpl: "Generate high-quality music or sound effects for:\n" },
    { cmd: "/image", title: "Generate Image", desc: "Create an image directly in chat", tpl: "Generate a detailed image of:\n" },
    { cmd: "/pdf", title: "Downloadable PDF Report", desc: "Export as a formatted PDF document", tpl: "Prepare a comprehensive, well-structured downloadable PDF document about:\n" }
];

function toggleAstSlashMenu(forceState = null) {
    const menu = document.getElementById("astSlashMenu");
    if (!menu) return;
    const open = forceState !== null ? forceState : menu.classList.contains("hidden");
    menu.classList.toggle("hidden", !open);
    if (open) {
        menu.innerHTML = `
            <div class="text-[10.5px] uppercase tracking-wider font-semibold text-[#9aa0a6] px-2 pb-1 border-b border-white/[0.06] flex items-center justify-between">
                <span>Quick Commands (/)</span>
                <button type="button" onclick="toggleAstSlashMenu(false)" class="text-[#9aa0a6] hover:text-white text-xs cursor-pointer">✕</button>
            </div>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-1 pt-1 max-h-56 overflow-y-auto">
                ${AST_SLASH_COMMANDS.map((c, i) => `
                <button type="button" onclick="applyAstSlashCommand(${i})" class="text-left px-2.5 py-2 rounded-xl bg-[#131417] hover:bg-[#1e2128] border border-white/[0.06] transition cursor-pointer">
                    <div class="flex items-center gap-2">
                        <span class="font-mono text-xs font-bold text-[#a8c7fa]">${escapeHtml(c.cmd)}</span>
                        <span class="text-xs font-medium text-white truncate">${escapeHtml(c.title)}</span>
                    </div>
                    <div class="text-[10.5px] text-[#9aa0a6] truncate mt-0.5">${escapeHtml(c.desc)}</div>
                </button>`).join("")}
            </div>`;
    }
}

function handleAstInputSlash(ta) {
    if (!ta) return;
    const val = ta.value || "";
    if (val === "/" || /^\/[a-z]{0,10}$/i.test(val.trim())) {
        toggleAstSlashMenu(true);
    } else if (!val.startsWith("/")) {
        toggleAstSlashMenu(false);
    }
}

function applyAstSlashCommand(idx) {
    const c = AST_SLASH_COMMANDS[idx];
    if (!c) return;
    const inp = document.getElementById("astInput");
    if (c.cmd === "/ara" || c.cmd === "/kimlik") {
        const ws = document.getElementById("astWebSearch");
        if (ws && !ws.checked) { ws.checked = true; saveUserPreferences(); }
    } else if (c.cmd === "/kod") {
        const cm = document.getElementById("astCodeMode");
        if (cm && !cm.checked) { cm.checked = true; saveUserPreferences(); }
    }
    toggleAstSlashMenu(false);
    if (inp) {
        inp.value = c.tpl;
        inp.focus();
        inp.style.height = "";
        inp.style.height = Math.min(inp.scrollHeight, 140) + "px";
    }
}

function useAstStarterPrompt(text, opts = {}) {
    if (opts.web && document.getElementById("astWebSearch")) document.getElementById("astWebSearch").checked = true;
    if (opts.code && document.getElementById("astCodeMode")) document.getElementById("astCodeMode").checked = true;
    if (opts.reasoning && typeof setReasoningLevel === "function") setReasoningLevel(opts.reasoning, false);
    if (typeof saveUserPreferences === "function") saveUserPreferences();
    const inp = document.getElementById("astInput");
    if (inp) {
        inp.value = text;
        inp.focus();
        inp.style.height = "";
        inp.style.height = Math.min(inp.scrollHeight, 140) + "px";
    }
}

function _sortAssistantChats() {
    if (!Array.isArray(STATE.assistant_chats)) return;
    STATE.assistant_chats.sort((a, b) => {
        const pa = a && a.pinned ? 1 : 0;
        const pb = b && b.pinned ? 1 : 0;
        if (pa !== pb) return pb - pa;
        return String(b?.updated_at || "").localeCompare(String(a?.updated_at || ""));
    });
}

async function togglePinAstChat(chatId, evt) {
    if (evt && typeof evt.stopPropagation === "function") evt.stopPropagation();
    const ch = STATE.assistant_chats.find(c => c.id === chatId);
    if (!ch) return;
    const nextPinned = !ch.pinned;
    const res = await fetch(`/api/assistant/chats/${encodeURIComponent(chatId)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pinned: nextPinned })
    });
    const data = await res.json();
    if (res.ok && data.chat) {
        const idx = STATE.assistant_chats.findIndex(c => c.id === chatId);
        if (idx > -1) STATE.assistant_chats[idx] = data.chat;
        if (STATE.activeAstChat && STATE.activeAstChat.id === chatId) STATE.activeAstChat = data.chat;
        renderAssistantSidebar();
    }
}

async function renameAstChat(chatId, evt) {
    if (evt && typeof evt.stopPropagation === "function") evt.stopPropagation();
    const ch = STATE.assistant_chats.find(c => c.id === chatId);
    if (!ch) return;
    const nextTitle = prompt("Rename chat:", ch.title || "");
    if (nextTitle === null) return;
    const clean = nextTitle.trim();
    if (!clean) return;
    const res = await fetch(`/api/assistant/chats/${encodeURIComponent(chatId)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: clean })
    });
    const data = await res.json();
    if (res.ok && data.chat) {
        const idx = STATE.assistant_chats.findIndex(c => c.id === chatId);
        if (idx > -1) STATE.assistant_chats[idx] = data.chat;
        if (STATE.activeAstChat && STATE.activeAstChat.id === chatId) STATE.activeAstChat = data.chat;
        renderAssistantSidebar();
    }
}

function renderAssistantSidebar() {
    _sortAssistantChats();
    document.getElementById("astChatList").innerHTML = STATE.assistant_chats.map(ch => {
        const key = getAstStreamKey(ch);
        const isStreaming = Boolean(key && AST_ACTIVE_STREAMS.has(key));
        const isPinned = Boolean(ch.pinned);
        const pulseDot = isStreaming ? `<span class="w-2 h-2 rounded-full bg-[#a8c7fa] animate-pulse shrink-0 mr-1.5" title="Generating reply"></span>` : "";
        const pinSvg = `<svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="${isPinned ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="17" x2="12" y2="22"/><path d="M5 17h14v-1.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V6h1a2 2 0 0 0 0-4H8a2 2 0 0 0 0 4h1v4.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24Z"/></svg>`;
        return `
        <div class="flex items-center justify-between gap-1 px-2.5 py-2 rounded-xl text-[12.5px] cursor-pointer font-medium transition ${STATE.activeAstChat && getAstStreamKey(STATE.activeAstChat) === key ? 'bg-[#202226] text-white' : 'hover:bg-white/[0.05] text-[#9aa0a6] hover:text-[#eceef1]'}">
            ${pulseDot}<span onclick="selectAstChat('${escapeHtml(ch.id || ch._streamKey || "")}'); closeMobileDrawer();" class="truncate flex-1">${escapeHtml(ch.title)}</span>
            ${ch.id ? `<div class="flex items-center shrink-0">
                <button onclick="togglePinAstChat('${ch.id}', event)" class="icon-btn w-6 h-6 ${isPinned ? 'text-[#a8c7fa]' : 'opacity-60 hover:opacity-100'}" title="${isPinned ? 'Unpin' : 'Pin'}" aria-label="${isPinned ? 'Unpin' : 'Pin'}">${pinSvg}</button>
                <button onclick="renameAstChat('${ch.id}', event)" class="icon-btn w-6 h-6 opacity-60 hover:opacity-100" title="Rename" aria-label="Rename">${ICON.pencil}</button>
                <button onclick="deleteAstChat('${ch.id}')" class="icon-btn icon-btn-danger w-6 h-6 opacity-70 hover:opacity-100" title="Delete chat" aria-label="Delete">${ICON.trash}</button>
            </div>` : ""}
        </div>`;
    }).join("") || `<p class="text-xs text-[#6c727a] px-1">Chat history is empty.</p>`;
}
function selectAstChat(chatId) {
    STATE.activeAstChat = STATE.assistant_chats.find(c => c.id === chatId || c._streamKey === chatId) || null;
    STATE.astReferencedFileIds = [];
    toggleAstSessionFilesMenu(false);
    toggleAstSlashMenu(false);
    syncWorkspaceFromActiveChat();
    renderAstSessionFilesUI();
    STATE.astRenderLimit = 40;
    renderAssistantSidebar();
    renderAssistantMessages();
    updateAstSendButton();
    if (typeof scrollChatToBottom === "function") scrollChatToBottom("astMessagesBox", false);
}
function resetAssistantChat() {
    STATE.activeAstChat = null;
    STATE.astWorkspace = {};
    STATE.astActiveFile = "";
    STATE.astReferencedFileIds = [];
    toggleAstSessionFilesMenu(false);
    toggleAstSlashMenu(false);
    renderAstSessionFilesUI();
    renderWorkspaceUI();
    renderAssistantSidebar();
    renderAssistantMessages();
    updateAstSendButton();
}
async function deleteAstChat(chatId) {
    await fetch(`/api/assistant/chats/${chatId}`, {method: "DELETE"});
    STATE.assistant_chats = STATE.assistant_chats.filter(c => c.id !== chatId);
    if (STATE.activeAstChat && STATE.activeAstChat.id === chatId) STATE.activeAstChat = STATE.assistant_chats[0] || null;
    STATE.astReferencedFileIds = [];
    syncWorkspaceFromActiveChat();
    renderAstSessionFilesUI();
    renderAssistantSidebar(); renderAssistantMessages();
}

/* Module 3: Persistent Session File Picker, Search & Labeling */
function toggleAstSessionFilesMenu(forceState = null) {
    const menu = document.getElementById("astSessionFilesMenu");
    if (!menu) return;
    const open = forceState !== null ? forceState : menu.classList.contains("hidden");
    menu.classList.toggle("hidden", !open);
    if (open) {
        renderAstSessionFilesUI();
        const sr = document.getElementById("astSessionFilesSearch");
        if (sr) setTimeout(() => { try { sr.focus(); } catch (_) {} }, 30);
    }
}

function toggleAstSessionFilesSort() {
    STATE.astSessionFilesReverse = !Boolean(STATE.astSessionFilesReverse);
    renderAstSessionFilesUI();
}

async function renameAstSessionFilePrompt(fileId, ev) {
    if (ev && ev.stopPropagation) ev.stopPropagation();
    const chat = STATE.activeAstChat;
    if (!chat || !chat.id || !fileId) return;
    const files = Array.isArray(chat.session_files) ? chat.session_files : [];
    const cur = files.find(f => f && f.file_id === fileId);
    const curTitle = (cur && (cur.title || cur.name)) || "";
    const nextTitle = prompt("Enter a descriptive title for this image / file:", curTitle);
    if (nextTitle === null) return;
    const clean = nextTitle.trim();
    if (!clean || clean === curTitle) return;
    try {
        const res = await fetch(`/api/assistant/chats/${encodeURIComponent(chat.id)}/files/${encodeURIComponent(fileId)}/label`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ title: clean })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data.success) {
            alert(data.error || "Could not update title.");
            return;
        }
        if (data.chat) {
            const idx = STATE.assistant_chats.findIndex(c => c.id === data.chat.id);
            if (idx > -1) STATE.assistant_chats[idx] = data.chat;
            STATE.activeAstChat = data.chat;
        } else if (cur) {
            cur.title = clean;
        }
        renderAstSessionFilesUI();
        renderAssistantMessages();
    } catch (e) {
        alert("Connection error: " + e.message);
    }
}

function toggleRefSessionFile(fileId) {
    const idx = STATE.astReferencedFileIds.indexOf(fileId);
    if (idx > -1) STATE.astReferencedFileIds.splice(idx, 1);
    else STATE.astReferencedFileIds.push(fileId);
    renderAstSessionFilesUI();
}

function renderAstSessionFilesUI() {
    const btn = document.getElementById("astSessionFilesBtn");
    const countEl = document.getElementById("astSessionFilesCount");
    const listEl = document.getElementById("astSessionFilesList");
    const strip = document.getElementById("astRefFilesStrip");
    const sortBtn = document.getElementById("astSessionFilesSortBtn");
    const searchEl = document.getElementById("astSessionFilesSearch");
    const files = (STATE.activeAstChat && Array.isArray(STATE.activeAstChat.session_files)) ? STATE.activeAstChat.session_files : [];

    if (btn) btn.classList.toggle("hidden", files.length === 0);
    if (countEl) countEl.innerText = String(files.length);
    if (sortBtn) sortBtn.textContent = STATE.astSessionFilesReverse ? "Yeniden Eskiye" : "Eskiden Yeniye";

    let imgCounter = 0;
    const enriched = files.map((sf, i) => {
        const isImg = sf && sf.kind === "image";
        if (isImg) imgCounter++;
        return {
            sf,
            idx: sf.index || (i + 1),
            imgIdx: sf.img_index || (isImg ? imgCounter : null)
        };
    });

    if (listEl) {
        const q = (searchEl && searchEl.value ? searchEl.value : "").trim().toLowerCase();
        let filtered = enriched;
        if (q) {
            filtered = enriched.filter(({ sf, idx, imgIdx }) => {
                const badgeStr = imgIdx ? `img #${imgIdx} #${idx}` : `#${idx}`;
                const hay = `${badgeStr} ${sf.file_id || ""} ${sf.title || ""} ${sf.name || ""} ${sf.summary || ""} ${sf.kind || ""}`.toLowerCase();
                return hay.includes(q);
            });
        }
        const ordered = STATE.astSessionFilesReverse ? filtered.slice().reverse() : filtered;

        if (!files.length) {
            listEl.innerHTML = `<div class="text-xs text-[#6c727a] p-2">No files or images in this chat yet.</div>`;
        } else if (!ordered.length) {
            listEl.innerHTML = `<div class="text-xs text-[#6c727a] p-2">"${escapeHtml(q)}" matched no files.</div>`;
        } else {
            listEl.innerHTML = ordered.map(({ sf, idx, imgIdx }) => {
                const fid = sf.file_id || "";
                const selected = STATE.astReferencedFileIds.includes(fid);
                const isImg = sf.kind === "image" && sf.media_url;
                const safeFid = escapeHtml(fid).replace(/'/g, "\\'");
                const dispTitle = sf.title || sf.name || fid;
                const badgeTxt = imgIdx ? `Img #${imgIdx}` : `#${idx}`;
                const turnHint = sf.turn_idx ? ` · tur #${sf.turn_idx}` : "";
                return `
                <div class="w-full flex items-center justify-between gap-2 px-2.5 py-2 rounded-xl text-left text-xs transition ${selected ? 'bg-[#a8c7fa]/15 border border-[#a8c7fa]/40 text-white' : 'bg-[#131417] hover:bg-[#1e2024] border border-white/[0.06] text-[#c4c7c5]'}">
                    <button type="button" onclick="toggleRefSessionFile('${safeFid}')" class="flex items-center gap-2 min-w-0 flex-1 text-left">
                        ${isImg ? `<img src="${stripQueryParams(sf.media_url)}" loading="lazy" class="w-8 h-8 rounded-lg object-cover shrink-0 border border-white/10">` : `<span class="w-8 h-8 rounded-lg bg-[#202226] text-[#a8c7fa] flex items-center justify-center shrink-0">${ICON.file}</span>`}
                        <div class="min-w-0 flex-1">
                            <div class="flex items-center gap-1.5 min-w-0">
                                <span class="px-1.5 py-0.5 rounded bg-white/[0.07] text-[10px] font-mono text-[#a8c7fa] shrink-0">${escapeHtml(badgeTxt)}</span>
                                <span class="font-medium truncate text-[#eceef1]">${escapeHtml(dispTitle)}</span>
                            </div>
                            <div class="text-[10px] text-[#9aa0a6] font-mono truncate mt-0.5">${escapeHtml(fid)} · ${escapeHtml(sf.kind || 'file')}${escapeHtml(turnHint)}</div>
                        </div>
                    </button>
                    <div class="flex items-center gap-1.5 shrink-0">
                        <button type="button" onclick="renameAstSessionFilePrompt('${safeFid}', event)" class="px-1.5 py-1 rounded-lg bg-[#202226] hover:bg-[#2a2d33] text-[10.5px] text-[#9aa0a6] hover:text-white transition" title="Edit title">Title</button>
                        <button type="button" onclick="toggleRefSessionFile('${safeFid}')" class="text-[11px] font-medium px-1.5 py-1 rounded-lg ${selected ? 'text-[#a8c7fa]' : 'text-[#6c727a] hover:text-white'}">${selected ? 'Tagged' : 'Tag'}</button>
                        <button type="button" onclick="deleteAstSessionFile('${safeFid}', event)" class="icon-btn icon-btn-danger w-6 h-6" title="Delete file" aria-label="Delete file">${ICON.trash}</button>
                    </div>
                </div>`;
            }).join("");
        }
    }

    if (strip) {
        const tagged = STATE.astReferencedFileIds
            .map(fid => enriched.find(x => x.sf && x.sf.file_id === fid))
            .filter(Boolean);
        if (!tagged.length) {
            strip.classList.add("hidden");
            strip.innerHTML = "";
        } else {
            strip.classList.remove("hidden");
            strip.innerHTML = `<span class="text-[11px] text-[#9aa0a6] mr-1">Referans:</span>` + tagged.map(({ sf, idx, imgIdx }) => {
                const safeFid = escapeHtml(sf.file_id).replace(/'/g, "\\'");
                const dispTitle = sf.title || sf.name || sf.file_id;
                const badgeTxt = imgIdx ? `Img #${imgIdx}` : `#${idx}`;
                return `
                <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#a8c7fa]/15 border border-[#a8c7fa]/35 text-[#a8c7fa] text-[11px] font-medium">
                    <span class="font-mono">${escapeHtml(badgeTxt)}</span>
                    <span class="max-w-[140px] truncate text-[#eceef1]">${escapeHtml(dispTitle)}</span>
                    <button type="button" onclick="toggleRefSessionFile('${safeFid}')" class="hover:text-white" title="Remove">${ICON.close}</button>
                </span>`;
            }).join("");
        }
    }

    if (typeof document !== "undefined" && document.querySelectorAll) {
        document.querySelectorAll("[data-tag-fid]").forEach(tagBtn => {
            const fid = tagBtn.getAttribute("data-tag-fid") || "";
            const tagged = !!(fid && STATE.astReferencedFileIds.includes(fid));
            tagBtn.textContent = tagged ? "Tagged" : "Tag";
            tagBtn.className = "px-2 h-7 rounded-lg text-[11px] font-medium transition border " + (
                tagged
                    ? "bg-[#a8c7fa]/20 border-[#a8c7fa]/50 text-[#a8c7fa]"
                    : "border-white/10 text-[#c4c7c5] hover:bg-white/[0.06] hover:text-white"
            );
        });
    }
}

function renderAstAttachStrip() {
    const strip = document.getElementById("astAttachStrip");
    if (!strip) return;
    if (!STATE.astAttachments.length) {
        strip.classList.add("hidden");
        strip.innerHTML = "";
        return;
    }
    strip.classList.remove("hidden");
    strip.innerHTML = STATE.astAttachments.map((att, idx) => {
        if (att.kind === "image") {
            return `
            <div class="flex items-center gap-2 pl-1.5 pr-2 py-1 rounded-xl bg-[#202226] border border-white/[0.08] text-xs text-[#eceef1]">
                <img src="${att.data_url}" class="w-7 h-7 rounded-lg object-cover">
                <span class="max-w-[120px] truncate">${escapeHtml(att.name)}</span>
                <button onclick="removeAstAttachment(${idx})" class="icon-btn icon-btn-danger w-5 h-5" title="Remove">${ICON.close}</button>
            </div>`;
        }
        return `
        <div class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-[#202226] border border-white/[0.08] text-xs text-[#eceef1]">
            <span class="text-[#a8c7fa]">${ICON.file}</span>
            <span class="max-w-[140px] truncate">${escapeHtml(att.name)}</span>
            <button onclick="removeAstAttachment(${idx})" class="icon-btn icon-btn-danger w-5 h-5" title="Remove">${ICON.close}</button>
        </div>`;
    }).join("");
}

function removeAstAttachment(idx) {
    STATE.astAttachments.splice(idx, 1);
    renderAstAttachStrip();
}

function readFileAsAttachment(file) {
    return new Promise((resolve) => {
        const reader = new FileReader();
        reader.onload = () => {
            const mime = (file.type || "").toLowerCase();
            const isImg = mime.startsWith("image/") || /\.(png|jpe?g|gif|webp|bmp)$/i.test(file.name || "");
            resolve({
                name: file.name || (isImg ? "image.png" : "file.txt"),
                mime: mime || (isImg ? "image/png" : "application/octet-stream"),
                kind: isImg ? "image" : "file",
                data_url: reader.result
            });
        };
        reader.onerror = () => resolve(null);
        reader.readAsDataURL(file);
    });
}

async function handleAstFileSelect(input) {
    const files = Array.from(input.files || []);
    if (!files.length) return;
    for (const f of files) {
        if (STATE.astAttachments.length >= 10) {
            alert("You can attach up to 10 files or images per message.");
            break;
        }
        if (f.size > 24 * 1024 * 1024) {
            alert(`${f.name} exceeds the 24 MB limit.`);
            continue;
        }
        const att = await readFileAsAttachment(f);
        if (att) STATE.astAttachments.push(att);
    }
    input.value = "";
    renderAstAttachStrip();
}

async function handleAstPaste(event) {
    const items = Array.from((event.clipboardData && event.clipboardData.items) || []);
    const imgItems = items.filter(it => it.type && it.type.startsWith("image/"));
    if (!imgItems.length) return;
    event.preventDefault();
    for (const it of imgItems) {
        if (STATE.astAttachments.length >= 10) break;
        const file = it.getAsFile();
        if (!file) continue;
        const att = await readFileAsAttachment(file);
        if (att) STATE.astAttachments.push(att);
    }
    renderAstAttachStrip();
}

window._AST_REASON_OPEN = window._AST_REASON_OPEN || {};

function toggleAstReasoningAccordion(domId) {
    const panel = document.getElementById(domId + "_panel");
    const lbl = document.getElementById(domId + "_lbl");
    const next = !window._AST_REASON_OPEN[domId];
    window._AST_REASON_OPEN[domId] = next;
    if (panel) panel.classList.toggle("hidden", !next);
    if (lbl) lbl.innerText = next ? "Hide" : "Show";
}

function renderReasoningBoxHtml(reasonText, domId, isLive = false) {
    if (!reasonText) return "";
    const isOpen = (domId in window._AST_REASON_OPEN) ? window._AST_REASON_OPEN[domId] : isLive;
    const chars = String(reasonText).length;
    return `
    <div class="mb-2 rounded-2xl bg-[#14161c] border border-white/[0.08] overflow-hidden">
        <div class="px-3 py-1.5 flex items-center justify-between gap-2 bg-[#181b22]">
            <div class="flex items-center gap-2 min-w-0">
                ${isLive ? `<span class="w-2 h-2 rounded-full bg-[#a8c7fa] animate-pulse shrink-0"></span>` : `<svg class="w-3.5 h-3.5 text-[#a8c7fa] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><line x1="12" x2="12.01" y1="17" y2="17"/></svg>`}
                <span class="text-[11.5px] font-semibold text-[#eceef1] truncate">${isLive ? "Thinking..." : "Thinking Process"}</span>
                <span class="text-[10px] font-mono text-[#6c727a] shrink-0">• ${chars} chars</span>
            </div>
            <button type="button" onclick="toggleAstReasoningAccordion('${escapeHtml(domId)}')" class="px-2 py-0.5 rounded-lg bg-[#20232a] hover:bg-[#2a2e38] text-[10.5px] text-[#a8c7fa] font-medium cursor-pointer shrink-0">
                <span id="${escapeHtml(domId)}_lbl">${isOpen ? "Hide" : "Show"}</span>
            </button>
        </div>
        <div id="${escapeHtml(domId)}_panel" class="${isOpen ? "" : "hidden"} px-3 py-2.5 text-xs text-[#b5bcc7] leading-relaxed whitespace-pre-wrap max-h-60 overflow-y-auto border-t border-white/[0.06]">${escapeHtml(reasonText)}</div>
    </div>`;
}

function renderAssistantMessages() {
    updateAstSendButton();
    syncAstPinInstructionBadge();
    const box = document.getElementById("astMessagesBox");
    CODE_BLOCKS_STORE = [];
    renderAstSessionFilesUI();

    const curAstKey = getAstStreamKey(STATE.activeAstChat);
    const activeAstSt = curAstKey ? AST_ACTIVE_STREAMS.get(curAstKey) : null;
    const curMsgs = STATE.activeAstChat ? [...(STATE.activeAstChat.messages || [])] : [];
    if (activeAstSt && !curMsgs.some(x => x._streamTarget) && activeAstSt.msgObj) {
        curMsgs.push(activeAstSt.msgObj);
    }

    if (!STATE.activeAstChat || (!curMsgs.length && !activeAstSt)) {
        box.innerHTML = `
        <div class="h-full flex flex-col items-center justify-center text-center px-4 py-8">
            <div class="max-w-2xl w-full space-y-6">
                <div class="space-y-2">
                    <div class="w-11 h-11 mx-auto rounded-2xl bg-[#1c1e22] border border-white/[0.1] flex items-center justify-center text-[#a8c7fa] shadow-inner">
                        <svg class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3L4.5 20h3.3L12 10.2L16.2 20h3.3L12 3z"/><path d="M7.2 15.6Q12 12.6 16.8 15.6"/><circle cx="12" cy="17.2" r="1.4" fill="currentColor" stroke="none"/></svg>
                    </div>
                    <h4 class="font-display font-semibold text-2xl text-[#eceef1] tracking-tight">How can I help you today?</h4>
                    <p class="text-[13.5px] text-[#9aa0a6] leading-relaxed max-w-lg mx-auto">6-level reasoning, deep web &amp; identity research, multi-file projects, audio/music studio, image and PDF tools in one assistant.</p>
                </div>
                <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-left">
                    <button type="button" onclick="useAstStarterPrompt('Create a modular multi-file dashboard project (you may ask planning questions first).', {code:true, reasoning:4})" class="p-3.5 rounded-2xl card-surface space-y-1 cursor-pointer text-left">
                        <div class="text-xs font-semibold text-white">Multi-File Code &amp; ZIP</div>
                        <div class="text-[11px] text-[#9aa0a6] leading-snug">Browse folder tree and download files or ZIP.</div>
                    </button>
                    <button type="button" onclick="useAstStarterPrompt('Search public web sources and cross-platform links for: ', {web:true, reasoning:4})" class="p-3.5 rounded-2xl card-surface space-y-1 cursor-pointer text-left">
                        <div class="text-xs font-semibold text-white">Deep Web &amp; Identity Search</div>
                        <div class="text-[11px] text-[#9aa0a6] leading-snug">Cross-platform accounts and live web summaries.</div>
                    </button>
                    <button type="button" onclick="useAstStarterPrompt('Generate cinematic background music or voiceover for: ', {reasoning:2})" class="p-3.5 rounded-2xl card-surface space-y-1 cursor-pointer text-left">
                        <div class="text-xs font-semibold text-white">Voice, Music &amp; SFX</div>
                        <div class="text-[11px] text-[#9aa0a6] leading-snug">Generate TTS, music, and sound effects in chat.</div>
                    </button>
                    <button type="button" onclick="useAstStarterPrompt('Ask me interactive [ASK_USER] questions to plan a new app idea.', {reasoning:3})" class="p-3.5 rounded-2xl card-surface space-y-1 cursor-pointer text-left">
                        <div class="text-xs font-semibold text-white">Interactive Planning Cards</div>
                        <div class="text-[11px] text-[#9aa0a6] leading-snug">Decide with option cards, save notes, and proceed.</div>
                    </button>
                </div>
            </div>
        </div>`;
        return;
    }

    const astLimit = Math.max(40, parseInt(STATE.astRenderLimit || 40, 10) || 40);
    const astStartIdx = Math.max(0, curMsgs.length - astLimit);
    const astVisibleMsgs = curMsgs.slice(astStartIdx);
    const astLoadMoreHtml = astStartIdx > 0
        ? `<div class="flex justify-center pb-1"><button type="button" onclick="loadMoreAstMessages()" class="px-3.5 py-1.5 rounded-full bg-[#1b1d22] hover:bg-[#24272e] border border-white/[0.09] text-xs font-medium text-[#a8c7fa] transition cursor-pointer">Load older messages (${astStartIdx} more)</button></div>`
        : "";

    box.innerHTML = `<div class="max-w-[780px] mx-auto w-full space-y-6">` + astLoadMoreHtml + astVisibleMsgs.map((m, relIdx) => {
        const idx = astStartIdx + relIdx;
        const isUser = m.role === "user";
        const atts = Array.isArray(m.attachments) ? m.attachments : [];
        const attHtml = atts.length ? `<div class="flex flex-wrap gap-2 mb-2.5">${atts.map(a => {
            const src = stripQueryParams(a.media_url || a.data_url || "");
            if (a.kind === "image" && src) {
                const safeSrc = escapeHtml(src).replace(/'/g, "\\'");
                const safeFid = escapeHtml(a.file_id || "").replace(/'/g, "\\'");
                return `
                <div class="relative inline-block group/att">
                    <img src="${src}" onclick="openLightbox('${safeSrc}', 'image', '')" class="max-h-44 rounded-2xl border border-white/[0.08] cursor-pointer object-cover">
                    ${STATE.activeAstChat.id ? `<button type="button" onclick="event.stopPropagation(); openImg2ImgModal({scope:'ast', fileId:'${safeFid}', sourceUrl:'${safeSrc}'})" class="absolute bottom-2 right-2 px-2 py-1 rounded-full bg-black/75 hover:bg-black text-[#eceef1] border border-white/15 text-[11px] font-medium flex items-center gap-1 opacity-90 hover:opacity-100 transition" title="Edit Image (Img2Img)">${ICON.wand}<span>Edit</span></button>` : ""}
                </div>`;
            }
            return `<span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-[#1b1c20] border border-white/[0.08] text-xs font-mono text-[#c4c7c5]">${ICON.file}<span>${escapeHtml(a.name || "file")}</span></span>`;
        }).join("")}</div>` : "";

        const genFiles = Array.isArray(m.generated_files) ? m.generated_files : [];
        const genImages = genFiles.filter(g => g.type === "image");
        const genOthers = genFiles.filter(g => g.type !== "image");
        let genHtml = "";
        if (genFiles.length) {
            let parts = [];
            if (genImages.length) {
                const gridCls = genImages.length > 1
                    ? "grid grid-cols-1 sm:grid-cols-2 gap-3 max-w-2xl"
                    : "inline-block max-w-sm";
                parts.push(`<div class="${gridCls}">${genImages.map(g => {
                    const rawGUrl = g.url || "";
                    const cleanUrl = /^https?:\/\//i.test(rawGUrl) ? rawGUrl : stripQueryParams(rawGUrl);
                    const safeUrl = escapeHtml(cleanUrl).replace(/'/g, "\\'");
                    const sFiles = (STATE.activeAstChat && Array.isArray(STATE.activeAstChat.session_files)) ? STATE.activeAstChat.session_files : [];
                    const matchedSf = g.file_id
                        ? sFiles.find(sf => sf.file_id === g.file_id)
                        : sFiles.find(sf => (g.id && sf.media_id === g.id) || stripQueryParams(sf.media_url || "") === stripQueryParams(cleanUrl));
                    const effFid = g.file_id || (matchedSf && matchedSf.file_id) || "";
                    const safeFid = escapeHtml(effFid).replace(/'/g, "\\'");
                    const dispTitle = (matchedSf && matchedSf.title) || g.title || "Generated Image";
                    const isTagged = !!(effFid && STATE.astReferencedFileIds.includes(effFid));
                    const tagBtnHtml = effFid
                        ? `<button type="button" data-tag-fid="${escapeHtml(effFid)}" onclick="toggleRefSessionFile('${safeFid}')" class="px-2 h-7 rounded-lg text-[11px] font-medium transition border ${isTagged ? 'bg-[#a8c7fa]/20 border-[#a8c7fa]/50 text-[#a8c7fa]' : 'border-white/10 text-[#c4c7c5] hover:bg-white/[0.06] hover:text-white'}" title="Tag for Model (${escapeHtml(effFid)})">${isTagged ? 'Tagged' : 'Tag'}</button>`
                        : `<button type="button" data-url="${escapeHtml(cleanUrl)}" data-alt="${escapeHtml(dispTitle)}" onclick="importRemoteImageToAstChat(this)" class="px-2 h-7 rounded-lg text-[11px] font-medium transition border border-white/10 text-[#c4c7c5] hover:bg-white/[0.06] hover:text-white" title="Import & Tag for Model">Tag</button>`;
                    return `
                    <div class="rounded-2xl overflow-hidden bg-[#17181b] border border-white/[0.08] flex flex-col">
                        <img src="${cleanUrl}" onclick="openLightbox('${safeUrl}', 'image', '${escapeHtml(g.id)}')" class="w-full max-h-72 object-cover cursor-pointer">
                        <div class="px-3 py-2 flex items-center justify-between gap-2 text-xs text-[#9aa0a6]">
                            <span class="truncate">${escapeHtml(dispTitle)}</span>
                            <div class="flex items-center gap-1 shrink-0">
                                ${tagBtnHtml}
                                <button type="button" onclick="openImg2ImgModal({scope:'ast', fileId:'${safeFid}', sourceUrl:'${safeUrl}'})" class="icon-btn w-7 h-7 text-[#a8c7fa]" title="Edit (Img2Img)" aria-label="Edit Image">${ICON.wand}</button>
                                <a href="/api/media/download/${escapeHtml(g.id)}" download class="icon-btn w-7 h-7 text-[#eceef1]" title="Download">${ICON.download}</a>
                            </div>
                        </div>
                    </div>`;
                }).join("")}</div>`);
            }
            if (genOthers.length) {
                parts.push(genOthers.map(g => {
                    const cleanUrl = stripQueryParams(g.url || "");
                    const safeUrl = escapeHtml(cleanUrl).replace(/'/g, "\\'");
                    if (g.type === "audio") {
                        return `
                        <div class="max-w-md p-3 rounded-2xl bg-[#17181b] border border-white/[0.08] space-y-2">
                            <div class="flex items-center justify-between gap-2 text-xs text-[#9aa0a6]">
                                <span class="font-medium text-[#eceef1] truncate">${escapeHtml(g.title || "Generated Audio / Music")}</span>
                                <a href="/api/media/download/${escapeHtml(g.id)}" download class="icon-btn w-7 h-7 text-[#eceef1]" title="Download">${ICON.download}</a>
                            </div>
                            <audio controls src="${cleanUrl}" preload="metadata" class="w-full h-9"></audio>
                        </div>`;
                    }
                    if (g.type === "video") {
                        return `
                        <div class="max-w-md rounded-2xl overflow-hidden bg-[#17181b] border border-white/[0.08]">
                            <video src="${cleanUrl}" controls preload="metadata" class="w-full max-h-72 bg-black"></video>
                            <div class="px-3 py-2 flex items-center justify-between gap-2 text-xs text-[#9aa0a6]">
                                <span class="truncate">${escapeHtml(g.title || "Generated Video")}</span>
                                <div class="flex items-center gap-1 shrink-0">
                                    <button onclick="openLightbox('${safeUrl}', 'video', '${escapeHtml(g.id)}')" class="icon-btn w-7 h-7" title="Fullscreen">${ICON.eye}</button>
                                    <a href="/api/media/download/${escapeHtml(g.id)}" download class="icon-btn w-7 h-7 text-[#eceef1]" title="Download">${ICON.download}</a>
                                </div>
                            </div>
                        </div>`;
                    }
                    return `
                    <div class="max-w-md flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-2xl bg-[#17181b] border border-white/[0.08]">
                        <div class="flex items-center gap-2.5 min-w-0">
                            <div class="w-9 h-9 rounded-xl bg-[#a8c7fa]/15 text-[#a8c7fa] flex items-center justify-center shrink-0">${ICON.file}</div>
                            <div class="min-w-0">
                                <div class="text-[13px] font-medium text-[#eceef1] truncate">${escapeHtml(g.title || "Belge.pdf")}</div>
                                <div class="text-[11px] text-[#9aa0a6]">PDF Belgesi · ${escapeHtml(g.size_kb || "")} KB</div>
                            </div>
                        </div>
                        <div class="flex items-center gap-1 shrink-0">
                            <a href="${cleanUrl}" target="_blank" rel="noopener" class="icon-btn w-8 h-8" title="Open PDF">${ICON.eye}</a>
                            <a href="/api/media/download/${escapeHtml(g.id)}" download class="icon-btn w-8 h-8 text-[#eceef1]" title="PDF Download">${ICON.download}</a>
                        </div>
                    </div>`;
                }).join(""));
            }
            genHtml = `<div class="space-y-3 pt-2">${parts.join("")}</div>`;
        }

        const relayList = Array.isArray(m.local_relay_files) ? m.local_relay_files : [];
        let relayHtml = "";
        if (relayList.length && typeof AethelRamMedia !== "undefined") {
            relayHtml = `<div class="space-y-2.5 pt-2">${relayList.map(rf => AethelRamMedia.renderLocalRelayCardHtml(rf)).join("")}</div>`;
        }

        const traceId = m._streamTarget ? "ast_trace_live" : `ast_trace_${idx}`;
        const traceHtml = m._streamTarget
            ? `<div id="astLiveTraceBox" class="mb-2">${renderAgentTraceHtml(m.agent_trace, traceId, true, !m.content)}</div>`
            : (m.agent_trace ? `<div class="mb-2">${renderAgentTraceHtml(m.agent_trace, traceId, false, false)}</div>` : "");
        const reasonHtml = m._streamTarget
            ? `<div id="astLiveReasoningBox">${renderReasoningBoxHtml(m.reasoning_content || "", "ast_reason_live", true)}</div>`
            : renderReasoningBoxHtml(m.reasoning_content || "", `ast_reason_${idx}`, false);

        const astSafetyWarnHtml = (!isUser && m.safety_warning)
            ? `<div class="mb-2.5 p-2.5 rounded-xl bg-amber-500/10 border border-amber-400/30 text-[11.5px] text-amber-200 leading-relaxed">${escapeHtml(m.safety_warning)}</div>`
            : "";

        const bodyHtml = m._streamTarget
            ? `${astSafetyWarnHtml}${reasonHtml}${traceHtml}<div id="astStreamTarget" class="space-y-1.5 leading-[1.74]">${m.content ? formatAssistantContent(m.content, true) : ""}<span class="stream-cursor-bar"></span></div><div id="astStreamStatus" class="hidden items-center gap-2 text-xs text-[#a8c7fa] pt-2"></div>`
            : (isUser ? `<div class="whitespace-pre-wrap leading-[1.68]">${escapeHtml(m.content)}</div>` : `${astSafetyWarnHtml}${reasonHtml}${traceHtml}${formatAssistantContent(m.content, false)}`);

        const projExpHtml = (!isUser && !m._streamTarget && typeof renderProjectExplorerCard === "function")
            ? renderProjectExplorerCard(m.content, idx)
            : "";
        const iqHtml = (!isUser && !m._streamTarget && typeof renderInteractiveQuestionsHtml === "function")
            ? renderInteractiveQuestionsHtml(m, idx)
            : "";
        const canMutate = !m._streamTarget && !!STATE.activeAstChat.id;

        if (isUser) {
            return `
            <div class="flex justify-end group">
                <div oncontextmenu="event.preventDefault(); openMsgContextMenu('ast', ${idx})" onmousedown="startMsgLongPress(event, 'ast', ${idx})" onmousemove="moveMsgLongPress(event)" onmouseup="cancelMsgLongPress()" ontouchstart="startMsgLongPress(event, 'ast', ${idx})" ontouchmove="moveMsgLongPress(event)" ontouchend="cancelMsgLongPress()" ontouchcancel="cancelMsgLongPress()" class="max-w-[85%] lg:max-w-[75%] bg-[#23252a] text-[#eceef1] rounded-[22px] rounded-br-md px-4 py-3 text-[14.5px] lg:text-[15px] select-text">
                    ${attHtml}
                    ${bodyHtml}
                    <div class="flex items-center justify-end gap-0.5 pt-1 opacity-60 group-hover:opacity-100 transition-opacity">
                        ${canMutate ? `<button onclick="editAstMsg(${idx})" class="icon-btn w-7 h-7" title="Edit" aria-label="Edit">${ICON.pencil}</button>` : ""}
                        <button onclick="copyTextToClipboard(STATE.activeAstChat.messages[${idx}].content, this)" class="icon-btn w-7 h-7" title="Copy" aria-label="Copy">${ICON.copy}</button>
                        ${canMutate ? `<button onclick="deleteAstMsg(${idx})" class="icon-btn icon-btn-danger w-7 h-7" title="Delete" aria-label="Delete">${ICON.trash}</button>` : ""}
                    </div>
                </div>
            </div>`;
        }

        return `
        <div class="flex justify-start gap-3 group">
            <div class="w-7 h-7 rounded-full bg-[#1c1e22] border border-white/[0.08] flex items-center justify-center text-[#a8c7fa] shrink-0 mt-0.5 hidden sm:flex"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3L4.5 20h3.3L12 10.2L16.2 20h3.3L12 3z"/><path d="M7.2 15.6Q12 12.6 16.8 15.6"/><circle cx="12" cy="17.2" r="1.4" fill="currentColor" stroke="none"/></svg></div>
            <div oncontextmenu="event.preventDefault(); openMsgContextMenu('ast', ${idx})" onmousedown="startMsgLongPress(event, 'ast', ${idx})" onmousemove="moveMsgLongPress(event)" onmouseup="cancelMsgLongPress()" ontouchstart="startMsgLongPress(event, 'ast', ${idx})" ontouchmove="moveMsgLongPress(event)" ontouchend="cancelMsgLongPress()" ontouchcancel="cancelMsgLongPress()" class="flex-1 min-w-0 text-[#e3e5e8] text-[14.5px] lg:text-[15px] select-text space-y-2">
                ${attHtml}
                ${bodyHtml}
                ${projExpHtml}
                ${iqHtml}
                ${genHtml}
                ${relayHtml}
                <div class="flex items-center gap-0.5 pt-1 opacity-70 group-hover:opacity-100 transition-opacity">
                    <button onclick="copyTextToClipboard(STATE.activeAstChat.messages[${idx}].content, this)" class="icon-btn w-7 h-7" title="Copy" aria-label="Copy">${ICON.copy}</button>
                    ${canMutate && typeof speakAssistantMessage === "function" ? `<button type="button" onclick="speakAssistantMessage(${idx}, this)" class="icon-btn w-7 h-7" title="Read Aloud (TTS)" aria-label="Read Aloud"><svg class="w-[15px] h-[15px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg></button>` : ""}
                    ${canMutate ? `<button onclick="editAstMsg(${idx})" class="icon-btn w-7 h-7" title="Edit" aria-label="Edit">${ICON.pencil}</button>` : ""}
                    ${canMutate ? `<button onclick="deleteAstMsg(${idx})" class="icon-btn icon-btn-danger w-7 h-7" title="Delete" aria-label="Delete">${ICON.trash}</button>` : ""}
                </div>
            </div>
        </div>`;
    }).join("") + `</div>`;
    if (typeof AethelRamMedia !== "undefined") AethelRamMedia.hydrateRelayCardsInDom();
}

window._AST_CURTAIN_OPEN = window._AST_CURTAIN_OPEN || {};

function toggleAgentCurtain(traceId) {
    const el = document.getElementById(traceId + "_panel");
    const lbl = document.getElementById(traceId + "_toggle_lbl");
    const isOpen = !window._AST_CURTAIN_OPEN[traceId];
    window._AST_CURTAIN_OPEN[traceId] = isOpen;
    if (el) el.classList.toggle("hidden", !isOpen);
    if (lbl) lbl.innerText = isOpen ? "Hide Details" : "Show Details";
}

function renderAgentTraceHtml(trace, traceId, isStreaming = false, showWaitingAnim = false) {
    if (!trace) {
        if (!isStreaming || !showWaitingAnim) return "";
        return `
        <div class="inline-flex items-center gap-2 px-3 py-1.5 rounded-2xl bg-[#16181d] border border-white/[0.08] text-xs text-[#9aa0a6]">
            <span class="inline-flex items-center gap-1">
                <span class="w-1.5 h-1.5 rounded-full bg-[#a8c7fa] animate-bounce" style="animation-delay:0ms"></span>
                <span class="w-1.5 h-1.5 rounded-full bg-[#a8c7fa] animate-bounce" style="animation-delay:150ms"></span>
                <span class="w-1.5 h-1.5 rounded-full bg-[#a8c7fa] animate-bounce" style="animation-delay:300ms"></span>
            </span>
            <span>Preparing response...</span>
        </div>`;
    }

    const isOpen = Boolean(window._AST_CURTAIN_OPEN[traceId]);
    const goals = Array.isArray(trace.goals) ? trace.goals : [];
    const logs = Array.isArray(trace.logs) ? trace.logs : [];
    const headline = trace.headline || (isStreaming ? "Working..." : "Completed");
    const stepCount = trace.step || logs.length || 1;
    const activePulse = isStreaming && trace.active !== false;

    const goalsHtml = goals.length ? `
    <div class="space-y-1.5 pb-2 border-b border-white/[0.07]">
        <div class="text-[10.5px] uppercase tracking-wider font-semibold text-[#9aa0a6]">Goals (${goals.filter(g => g.status === "done").length}/${goals.length})</div>
        <div class="space-y-1">
            ${goals.map(g => {
                if (g.status === "done") {
                    return `<div class="flex items-start gap-2 text-xs text-emerald-300"><svg class="w-3.5 h-3.5 mt-0.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg><span>${escapeHtml(g.text)}</span></div>`;
                }
                if (g.status === "failed") {
                    return `<div class="flex items-start gap-2 text-xs text-rose-300 line-through opacity-80"><svg class="w-3.5 h-3.5 mt-0.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg><span>${escapeHtml(g.text)}</span></div>`;
                }
                if (g.status === "active") {
                    return `<div class="flex items-start gap-2 text-xs text-[#eceef1] font-medium"><span class="w-2 h-2 rounded-full bg-[#a8c7fa] animate-pulse mt-1.5 ml-0.5 mr-1 shrink-0"></span><span>${escapeHtml(g.text)}</span></div>`;
                }
                return `<div class="flex items-start gap-2 text-xs text-[#9aa0a6]"><span class="w-2 h-2 rounded-full border border-[#6c727a] mt-1.5 ml-0.5 mr-1 shrink-0"></span><span>${escapeHtml(g.text)}</span></div>`;
            }).join("")}
        </div>
    </div>` : "";

    const logsHtml = logs.length ? `
    <div class="space-y-1.5 max-h-64 overflow-y-auto pr-1">
        ${logs.map(l => {
            const isErr = l.type === "error";
            const isFb = l.type === "fallback";
            const borderCls = isErr
                ? "border-rose-400/25 bg-rose-500/[0.06]"
                : (isFb ? "border-amber-400/25 bg-amber-500/[0.06]" : "border-white/[0.06] bg-[#111216]");
            const tagCls = isErr
                ? "text-rose-300"
                : (isFb ? "text-amber-300" : "text-[#a8c7fa]");
            return `
            <div class="p-2 rounded-xl border ${borderCls} text-[11.5px] space-y-0.5">
                <div class="flex items-center justify-between gap-2">
                    <span class="font-semibold ${tagCls}">${escapeHtml(l.headline || l.type)}</span>
                    <span class="text-[10px] font-mono text-[#6c727a] shrink-0">Step ${escapeHtml(l.step)}</span>
                </div>
                ${l.detail ? `<div class="text-[#9aa0a6] leading-relaxed whitespace-pre-wrap break-words">${escapeHtml(l.detail)}</div>` : ""}
            </div>`;
        }).join("")}
    </div>` : `<div class="text-[11px] text-[#6c727a]">No detailed logs yet.</div>`;

    return `
    <div class="rounded-2xl bg-[#15171c] border border-white/[0.08] overflow-hidden">
        <div class="px-3 py-2 flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
                ${activePulse
                    ? `<span class="inline-flex items-center gap-1 shrink-0"><span class="w-1.5 h-1.5 rounded-full bg-[#a8c7fa] animate-bounce" style="animation-delay:0ms"></span><span class="w-1.5 h-1.5 rounded-full bg-[#a8c7fa] animate-bounce" style="animation-delay:150ms"></span><span class="w-1.5 h-1.5 rounded-full bg-[#a8c7fa] animate-bounce" style="animation-delay:300ms"></span></span>`
                    : `<svg class="w-3.5 h-3.5 text-[#a8c7fa] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>`}
                <span class="text-xs text-[#eceef1] font-medium truncate">${escapeHtml(headline)}</span>
                <span class="px-1.5 py-0.5 rounded-md bg-white/[0.06] text-[10px] font-mono text-[#9aa0a6] shrink-0">Step ${escapeHtml(stepCount)}</span>
            </div>
            <button type="button" onclick="toggleAgentCurtain('${escapeHtml(traceId)}')" class="px-2.5 py-1 rounded-lg bg-[#20232a] hover:bg-[#2a2e38] border border-white/[0.08] text-[11px] font-medium text-[#a8c7fa] shrink-0 transition cursor-pointer">
                <span id="${escapeHtml(traceId)}_toggle_lbl">${isOpen ? "Hide Details" : "Show Details"}</span>
            </button>
        </div>
        <div id="${escapeHtml(traceId)}_panel" class="${isOpen ? "" : "hidden"} px-3 pb-3 pt-2 border-t border-white/[0.07] space-y-2.5 bg-[#121318]">
            ${goalsHtml}
            ${logsHtml}
        </div>
    </div>`;
}

function getAstParamsPayload() {
    const appOn = Boolean(document.getElementById("astAppMode")?.checked);
    return {
        model_id: document.getElementById("astModelSelect").value,
        code_mode: document.getElementById("astCodeMode")?.checked ?? false,
        web_search: document.getElementById("astWebSearch")?.checked ?? false,
        auto_media: document.getElementById("astAutoMedia")?.checked ?? false,
        subject_memory: document.getElementById("astSubjectMemory")?.checked ?? true,
        reasoning_level: STATE.astReasoningLevel || 2,
        app_mode: appOn,
        image_detail: document.getElementById("astImageDetail")?.value || "auto",
        temperature: parseFloat(document.getElementById("astTemp")?.value || "0.70"),
        max_tokens: parseInt(document.getElementById("astMaxTokens")?.value || "4096", 10),
        context_limit: parseInt(document.getElementById("astContextLimit")?.value || "16384", 10),
        system_prompt: (document.getElementById("astSystemPrompt")?.value || "").trim(),
        workspace_files: appOn ? undefined : STATE.astWorkspace,
        active_file: STATE.astActiveFile,
        referenced_file_ids: (STATE.astReferencedFileIds || []).slice(),
        local_project_name: appOn ? (STATE.astLocalProject || "default") : undefined,
        local_project_list: appOn ? (STATE.astLocalProjects || ["default"]) : undefined,
        local_project_files: appOn ? STATE.astWorkspace : undefined
    };
}

async function runAstStreamFetch(url, bodyObj, targetChat, aiMsgObj, initialKey) {
    const streamKey = initialKey || getAstStreamKey(targetChat) || ("ast_" + Date.now());
    const astStreamState = {
        key: streamKey,
        chatId: targetChat?.id || null,
        chatObj: targetChat,
        streamId: null,
        abortCtrl: new AbortController(),
        text: "",
        reasoning: "",
        userStopped: false,
        msgObj: aiMsgObj
    };
    AST_ACTIVE_STREAMS.set(streamKey, astStreamState);
    renderAssistantSidebar();
    updateAstSendButton();

    const isViewing = () => {
        if (!STATE.activeAstChat) return false;
        const ak = getAstStreamKey(STATE.activeAstChat);
        return (ak === astStreamState.key) || (Boolean(astStreamState.chatId) && STATE.activeAstChat.id === astStreamState.chatId);
    };

    let rafScheduled = false;
    let lastMdRenderTs = 0;
    const flushAstStreamDom = (force = false) => {
        rafScheduled = false;
        if (!isViewing()) return;
        const now = Date.now();
        if (!force && (now - lastMdRenderTs < 55)) {
            if (!rafScheduled) {
                rafScheduled = true;
                setTimeout(() => requestAnimationFrame(() => flushAstStreamDom(false)), 60);
            }
            return;
        }
        lastMdRenderTs = now;
        const box = document.getElementById("astMessagesBox");
        const targetEl = document.getElementById("astStreamTarget");
        if (targetEl) {
            const visibleText = stripAstInternalTags(astStreamState.text, true);
            if (visibleText) {
                targetEl.innerHTML = formatAssistantContent(visibleText, true) + `<span class="stream-cursor-bar"></span>`;
                const liveBox = document.getElementById("astLiveTraceBox");
                if (liveBox && (!aiMsgObj || !aiMsgObj.agent_trace)) liveBox.innerHTML = "";
            } else if (astStreamState.text) {
                targetEl.innerHTML = `<span class="stream-cursor-bar"></span>`;
                const stEl = document.getElementById("astStreamStatus");
                if (stEl && stEl.classList.contains("hidden")) {
                    stEl.classList.remove("hidden");
                    stEl.classList.add("flex");
                    stEl.innerHTML = `${ICON.spinner}<span>Running tool...</span>`;
                }
            }
        }
        const reasonBox = document.getElementById("astLiveReasoningBox");
        if (reasonBox && astStreamState.reasoning) {
            reasonBox.innerHTML = renderReasoningBoxHtml(astStreamState.reasoning, "ast_reason_live", true);
        }
    };
    const scheduleAstUpdate = () => {
        if (!rafScheduled) {
            rafScheduled = true;
            requestAnimationFrame(() => flushAstStreamDom(false));
        }
    };

    let completedCleanly = false;
    let wasBackgrounded = (document.visibilityState === "hidden");
    const _visWatch = () => { if (document.visibilityState === "hidden") wasBackgrounded = true; };
    document.addEventListener("visibilitychange", _visWatch);
    try {
        const res = await fetch(url, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            signal: astStreamState.abortCtrl.signal,
            body: JSON.stringify(bodyObj)
        });
        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            throw new Error(errData.error || "Assistant failed to respond.");
        }
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        const processLines = (lines) => {
            for (const line of lines) {
                const trimmed = line.trim();
                if (!trimmed.startsWith("data:")) continue;
                const evt = JSON.parse(trimmed.slice(5).trim());
                if (evt.error) throw new Error(evt.error);
                if (evt.stream_id) astStreamState.streamId = evt.stream_id;
                if (evt.chat_id && evt.chat_id !== astStreamState.chatId) {
                    const oldKey = astStreamState.key;
                    AST_ACTIVE_STREAMS.delete(oldKey);
                    astStreamState.chatId = evt.chat_id;
                    astStreamState.key = evt.chat_id;
                    if (targetChat) targetChat.id = evt.chat_id;
                    AST_ACTIVE_STREAMS.set(evt.chat_id, astStreamState);
                    renderAssistantSidebar();
                    updateAstSendButton();
                }
                if (evt.quota) {
                    STATE.quota = evt.quota;
                    renderHeader();
                }
                if (evt.reset_stream) {
                    astStreamState.text = "";
                    astStreamState.reasoning = "";
                    if (aiMsgObj) { aiMsgObj.content = ""; aiMsgObj.reasoning_content = ""; }
                    flushAstStreamDom(true);
                }
                if (evt.local_fs_op && typeof AethelLocalFS !== "undefined") {
                    AethelLocalFS.applyRemoteOp(evt.local_fs_op);
                }
                if (evt.local_relay_file && evt.local_relay_file.relay_id) {
                    if (aiMsgObj) {
                        if (!Array.isArray(aiMsgObj.local_relay_files)) aiMsgObj.local_relay_files = [];
                        if (!aiMsgObj.local_relay_files.some(x => x.relay_id === evt.local_relay_file.relay_id)) {
                            aiMsgObj.local_relay_files.push(evt.local_relay_file);
                        }
                    }
                    if (STATE._liveRelayIds) STATE._liveRelayIds.add(evt.local_relay_file.relay_id);
                    if (typeof AethelRamMedia !== "undefined") AethelRamMedia.fetchRelayToRam(evt.local_relay_file);
                }
                if (evt.agent_state) {
                    if (aiMsgObj) aiMsgObj.agent_trace = evt.agent_state;
                    if (isViewing()) {
                        const liveBox = document.getElementById("astLiveTraceBox");
                        const box = document.getElementById("astMessagesBox");
                        if (liveBox) {
                            liveBox.innerHTML = renderAgentTraceHtml(evt.agent_state, "ast_trace_live", true, false);
                        }
                    }
                }
                if (evt.reasoning_delta) {
                    astStreamState.reasoning += evt.reasoning_delta;
                    if (aiMsgObj) aiMsgObj.reasoning_content = astStreamState.reasoning;
                    scheduleAstUpdate();
                }
                if (evt.delta) {
                    astStreamState.text += evt.delta;
                    if (aiMsgObj) aiMsgObj.content = astStreamState.text;
                    scheduleAstUpdate();
                }
                if (evt.interactive_questions && aiMsgObj) {
                    aiMsgObj.interactive_questions = evt.interactive_questions;
                }
                if (evt.status && isViewing()) {
                    const stEl = document.getElementById("astStreamStatus");
                    if (stEl) {
                        stEl.classList.remove("hidden");
                        stEl.classList.add("flex");
                        stEl.innerHTML = `${ICON.spinner}<span>${escapeHtml(evt.status)}</span>`;
                    }
                }
                if ((evt.done || evt.stopped) && evt.chat) {
                    completedCleanly = true;
                    AST_ACTIVE_STREAMS.delete(astStreamState.key);
                    AST_ACTIVE_STREAMS.delete(streamKey);
                    if (evt.chat.id) AST_ACTIVE_STREAMS.delete(evt.chat.id);

                    const viewingNow = isViewing();
                    let idx = STATE.assistant_chats.findIndex(c => c.id === evt.chat.id);
                    if (idx === -1 && targetChat) idx = STATE.assistant_chats.indexOf(targetChat);
                    if (idx > -1) STATE.assistant_chats[idx] = evt.chat;
                    else STATE.assistant_chats.unshift(evt.chat);

                    if (evt.quota) STATE.quota = evt.quota;
                    if (evt.credits !== undefined && evt.credits !== null) STATE.user.credits = evt.credits;
                    if (evt.assistant_memory && STATE.user) STATE.user.assistant_memory = evt.assistant_memory;
                    renderHeader();

                    if (evt.memory_warning && typeof showAppToast === "function") {
                        showAppToast(evt.memory_warning);
                    }
                    if (evt.safety_warning && typeof showAppToast === "function") {
                        showAppToast(evt.safety_warning);
                    }

                    if (viewingNow) {
                        STATE.activeAstChat = evt.chat;
                        if (!document.getElementById("astAppMode")?.checked) {
                            syncWorkspaceFromActiveChat();
                        }
                        renderAssistantMessages();
                        if (typeof AethelRamMedia !== "undefined") AethelRamMedia.hydrateRelayCardsInDom();
                        if (evt.done && Array.isArray(CODE_BLOCKS_STORE) && CODE_BLOCKS_STORE.length) {
                            const lastMsg = (evt.chat.messages || [])[evt.chat.messages.length - 1];
                            const lastContent = lastMsg ? String(lastMsg.content || "") : "";
                            for (let bi = CODE_BLOCKS_STORE.length - 1; bi >= 0; bi--) {
                                const cand = CODE_BLOCKS_STORE[bi];
                                if (isInteractiveAnimationHtml(cand) && lastContent.includes(cand.code.slice(0, 60))) {
                                    openHtmlPreviewModal(bi);
                                    break;
                                }
                            }
                        }
                    } else if (typeof showAppToast === "function") {
                        showAppToast(`"${evt.chat.title || "Chat"}" reply ready`);
                    }
                    syncAstPinInstructionBadge();
                    renderAssistantSidebar();
                    updateAstSendButton();
                }
            }
        };
        while (true) {
            const { value, done } = await reader.read();
            if (value) buffer += decoder.decode(value, { stream: true });
            const parts = buffer.split("\n\n");
            buffer = done ? "" : (parts.pop() || "");
            if (parts.length) processLines(parts);
            if (done) break;
        }
        if (buffer.trim()) {
            processLines([buffer]);
            buffer = "";
        }
        if (!completedCleanly && !astStreamState.userStopped) {
            const ok = await _recoverAfterBackgroundDisconnect("ast", astStreamState.chatId);
            if (ok) completedCleanly = true;
        }
    } catch (err) {
        if (astStreamState.userStopped) {
            completedCleanly = true;
            if (aiMsgObj) delete aiMsgObj._streamTarget;
            if (isViewing()) renderAssistantMessages();
            return;
        }
        if (_isTransientStreamNetErr(err, wasBackgrounded)) {
            const ok = await _recoverAfterBackgroundDisconnect("ast", astStreamState.chatId);
            if (ok) {
                completedCleanly = true;
                return;
            }
        }
        alert("Connection error: " + err.message);
    } finally {
        document.removeEventListener("visibilitychange", _visWatch);
        AST_ACTIVE_STREAMS.delete(astStreamState.key);
        AST_ACTIVE_STREAMS.delete(streamKey);
        if (astStreamState.chatId) AST_ACTIVE_STREAMS.delete(astStreamState.chatId);
        if (!completedCleanly && targetChat) {
            const msgs = targetChat.messages || [];
            if (msgs.length && msgs[msgs.length - 1] === aiMsgObj) {
                if (!aiMsgObj.content && !aiMsgObj.reasoning_content) {
                    msgs.pop();
                } else {
                    delete msgs[msgs.length - 1]._streamTarget;
                }
            }
            if (isViewing()) renderAssistantMessages();
        }
        renderAssistantSidebar();
        updateAstSendButton();
    }
}

async function sendAssistantMessage() {
    const curKey = getAstStreamKey(STATE.activeAstChat);
    if (curKey && AST_ACTIVE_STREAMS.has(curKey)) {
        stopAssistantStream(curKey);
        return;
    }

    const input = document.getElementById("astInput");
    const content = input.value.trim();
    const attsToSend = STATE.astAttachments.slice();
    const refsToSend = (STATE.astReferencedFileIds || []).slice();
    if (!content && !attsToSend.length && !refsToSend.length) return;
    input.value = "";
    input.style.height = "";
    STATE.astAttachments = [];
    STATE.astReferencedFileIds = [];
    toggleAstSessionFilesMenu(false);
    toggleAstSlashMenu(false);
    renderAstAttachStrip();
    renderAstSessionFilesUI();

    let targetChat = STATE.activeAstChat;
    if (!targetChat) {
        const titleSrc = content || (attsToSend[0]?.name || "File Analysis");
        const draftKey = "draft_" + Date.now();
        targetChat = {
            id: null,
            _streamKey: draftKey,
            title: titleSrc.slice(0, 32),
            messages: [],
            session_files: [],
            workspace_files: { ...STATE.astWorkspace }
        };
        STATE.assistant_chats.unshift(targetChat);
        STATE.activeAstChat = targetChat;
    } else if (!targetChat._streamKey && !targetChat.id) {
        targetChat._streamKey = "draft_" + Date.now();
    }

    targetChat.messages.push({ role: "user", content: content || "(Attached File/Image)", attachments: attsToSend });
    const aiMsgObj = { role: "assistant", content: "", reasoning_content: "", _streamTarget: true };
    targetChat.messages.push(aiMsgObj);
    renderAssistantSidebar();
    renderAssistantMessages();

    const payload = Object.assign(getAstParamsPayload(), {
        chat_id: targetChat.id,
        content,
        attachments: attsToSend,
        referenced_file_ids: refsToSend
    });
    const streamKey = getAstStreamKey(targetChat);
    await runAstStreamFetch("/api/assistant/send/stream", payload, targetChat, aiMsgObj, streamKey);
}

async function regenerateAstChat() {
    if (!STATE.activeAstChat || !STATE.activeAstChat.id || !STATE.activeAstChat.messages.length) return;
    const chatRef = STATE.activeAstChat;
    const streamKey = getAstStreamKey(chatRef);
    if (AST_ACTIVE_STREAMS.has(streamKey)) return;

    const msgs = chatRef.messages;
    let aiMsgObj;
    if (msgs[msgs.length - 1].role === "assistant") {
        msgs[msgs.length - 1].content = "";
        msgs[msgs.length - 1].reasoning_content = "";
        msgs[msgs.length - 1]._streamTarget = true;
        aiMsgObj = msgs[msgs.length - 1];
    } else {
        aiMsgObj = { role: "assistant", content: "", reasoning_content: "", _streamTarget: true };
        msgs.push(aiMsgObj);
    }
    renderAssistantMessages();
    await runAstStreamFetch(`/api/assistant/chats/${chatRef.id}/regenerate/stream`, getAstParamsPayload(), chatRef, aiMsgObj, streamKey);
}

async function regenerateAstFromIdx(idx) {
    if (!STATE.activeAstChat || !STATE.activeAstChat.id) return;
    const msgs = STATE.activeAstChat.messages;
    const m = msgs[idx];
    if (!m) return;
    if (idx === msgs.length - 1) return regenerateAstChat();

    let trimIdx = idx;
    if (m.role === "assistant") {
        if (idx > 0 && msgs[idx - 1].role === "user") trimIdx = idx - 1;
    }
    const targetMsg = msgs[trimIdx];
    if (targetMsg) {
        const res = await fetch(`/api/assistant/chats/${STATE.activeAstChat.id}/message/${trimIdx}`, {
            method: "PUT",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({ content: targetMsg.content, trim_after: true })
        });
        const data = await res.json();
        if (data.chat) {
            STATE.activeAstChat = data.chat;
        }
    }
    await regenerateAstChat();
}

async function editAstMsg(idx) {
    if (!STATE.activeAstChat || !STATE.activeAstChat.id) return;
    const m = STATE.activeAstChat.messages[idx];
    if (!m) return;
    openMsgEditModal({ scope: "ast", idx, role: m.role, content: m.content });
}

async function deleteAstMsg(idx) {
    if (!STATE.activeAstChat || !STATE.activeAstChat.id) return;
    const res = await fetch(`/api/assistant/chats/${STATE.activeAstChat.id}/message/${idx}`, { method: "DELETE" });
    const data = await res.json();
    if (data.chat) {
        const cIdx = STATE.assistant_chats.findIndex(c => c.id === data.chat.id);
        if (cIdx > -1) STATE.assistant_chats[cIdx] = data.chat;
        STATE.activeAstChat = data.chat;
        renderAssistantSidebar();
        renderAssistantMessages();
    }
}

async function deleteAstSessionFile(fileId, evt) {
    if (evt && typeof evt.stopPropagation === "function") evt.stopPropagation();
    if (!STATE.activeAstChat || !STATE.activeAstChat.id || !fileId) return;
    if (!confirm("Delete this file/media from chat permanently?")) return;
    const res = await fetch(`/api/assistant/chats/${STATE.activeAstChat.id}/files/${encodeURIComponent(fileId)}`, { method: "DELETE" });
    const data = await res.json();
    if (!res.ok || data.error) {
        if (typeof showAppToast === "function") showAppToast(data.error || "Could not delete file.");
        else alert(data.error || "Could not delete file.");
        return;
    }
    if (Array.isArray(STATE.astReferencedFileIds)) {
        STATE.astReferencedFileIds = STATE.astReferencedFileIds.filter(id => id !== fileId);
    }
    if (data.chat) {
        const cIdx = STATE.assistant_chats.findIndex(c => c.id === data.chat.id);
        if (cIdx > -1) STATE.assistant_chats[cIdx] = data.chat;
        STATE.activeAstChat = data.chat;
        renderAssistantSidebar();
        renderAssistantMessages();
    }
}

function syncAstPinInstructionBadge() {
    const btn = document.getElementById("astPinInstructionBtn");
    const dot = document.getElementById("astPinInstructionDot");
    const pinned = Boolean(STATE.activeAstChat && String(STATE.activeAstChat.pinned_instruction || "").trim());
    if (dot) dot.classList.toggle("hidden", !pinned);
    if (btn) {
        btn.classList.toggle("border-[#a8c7fa]/50", pinned);
        btn.classList.toggle("bg-[#a8c7fa]/10", pinned);
        btn.title = pinned ? "Pinned Chat Instruction (Active)" : "Pin Chat Instruction";
    }
}

function openAstPinInstructionModal() {
    const modal = document.getElementById("astPinInstructionModal");
    if (!modal) return;
    if (!STATE.activeAstChat || !STATE.activeAstChat.id) {
        if (typeof showAppToast === "function") showAppToast("Start or select a chat first.");
        else alert("Start or select a chat first.");
        return;
    }
    const ta = document.getElementById("astPinnedInstructionInput");
    const unpinBtn = document.getElementById("astUnpinInstructionBtn");
    const cur = String(STATE.activeAstChat.pinned_instruction || "");
    if (ta) ta.value = cur;
    if (unpinBtn) unpinBtn.classList.toggle("hidden", !cur.trim());
    modal.classList.remove("hidden");
    modal.classList.add("flex");
}

function closeAstPinInstructionModal() {
    const modal = document.getElementById("astPinInstructionModal");
    if (!modal) return;
    modal.classList.add("hidden");
    modal.classList.remove("flex");
}

async function saveAstPinnedInstruction(customText = null) {
    if (!STATE.activeAstChat || !STATE.activeAstChat.id) return;
    const ta = document.getElementById("astPinnedInstructionInput");
    const text = customText !== null ? String(customText) : String(ta ? ta.value : "").trim();
    try {
        const res = await fetch(`/api/assistant/chats/${STATE.activeAstChat.id}/pinned-instruction`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ instruction: text })
        });
        const data = await res.json();
        if (!res.ok || data.error) return alert(data.error || "Could not save instruction.");
        if (data.chat) {
            STATE.activeAstChat = data.chat;
            const cIdx = STATE.assistant_chats.findIndex(c => c.id === data.chat.id);
            if (cIdx > -1) STATE.assistant_chats[cIdx] = data.chat;
        } else {
            STATE.activeAstChat.pinned_instruction = text;
        }
        syncAstPinInstructionBadge();
        closeAstPinInstructionModal();
        if (typeof showAppToast === "function") {
            showAppToast(text.trim() ? "Chat instruction pinned." : "Chat instruction unpinned.");
        }
    } catch (e) {
        alert("Error saving instruction: " + e.message);
    }
}

async function unpinAstInstruction() {
    await saveAstPinnedInstruction("");
}

function scrollChatToBottom(boxId, animated = false) {
    const box = document.getElementById(boxId);
    if (!box) return;
    if (!animated) {
        const snap = () => {
            const el = document.getElementById(boxId);
            if (!el) return;
            const prevBehavior = el.style.scrollBehavior;
            el.style.scrollBehavior = "auto";
            el.scrollTop = el.scrollHeight;
            el.style.scrollBehavior = prevBehavior;
        };
        snap();
        requestAnimationFrame(snap);
        setTimeout(snap, 120);
        return;
    }
    const startTop = box.scrollTop;
    const targetTop = Math.max(0, box.scrollHeight - box.clientHeight);
    const dist = targetTop - startTop;
    if (dist <= 2) return;
    const duration = Math.min(340, Math.max(180, Math.round(dist * 0.16)));
    const startTime = performance.now();
    const prevBehavior = box.style.scrollBehavior;
    box.style.scrollBehavior = "auto";
    function step(now) {
        const p = Math.min(1, (now - startTime) / duration);
        const ease = 1 - Math.pow(1 - p, 3);
        const liveTarget = Math.max(0, box.scrollHeight - box.clientHeight);
        box.scrollTop = startTop + (liveTarget - startTop) * ease;
        if (p < 1) {
            requestAnimationFrame(step);
        } else {
            box.scrollTop = liveTarget;
            box.style.scrollBehavior = prevBehavior;
        }
    }
    requestAnimationFrame(step);
}

function loadMoreRpMessages() {
    const box = document.getElementById("rpMessagesBox");
    const prevHeight = box ? box.scrollHeight : 0;
    const prevTop = box ? box.scrollTop : 0;
    STATE.rpRenderLimit = Math.max(40, parseInt(STATE.rpRenderLimit || 40, 10) || 40) + 40;
    renderRpMessages();
    if (box) {
        const prevBehavior = box.style.scrollBehavior;
        box.style.scrollBehavior = "auto";
        box.scrollTop = Math.max(0, prevTop + (box.scrollHeight - prevHeight));
        box.style.scrollBehavior = prevBehavior;
    }
}

function loadMoreAstMessages() {
    const box = document.getElementById("astMessagesBox");
    const prevHeight = box ? box.scrollHeight : 0;
    const prevTop = box ? box.scrollTop : 0;
    STATE.astRenderLimit = Math.max(40, parseInt(STATE.astRenderLimit || 40, 10) || 40) + 40;
    renderAssistantMessages();
    if (box) {
        const prevBehavior = box.style.scrollBehavior;
        box.style.scrollBehavior = "auto";
        box.scrollTop = Math.max(0, prevTop + (box.scrollHeight - prevHeight));
        box.style.scrollBehavior = prevBehavior;
    }
}

(function initChatBottomTripleTap() {
    const boxIds = ["rpMessagesBox", "astMessagesBox", "dmMessagesBox"];
    const state = {};
    const bindAll = () => {
        boxIds.forEach((id) => {
            const el = document.getElementById(id);
            if (!el || el._tripleTapBound) return;
            el._tripleTapBound = true;
            state[id] = { count: 0, lastAt: 0 };
            el.addEventListener("pointerup", (e) => {
                if (e.button !== undefined && e.button !== 0) return;
                if (e.target && e.target.closest && e.target.closest("button, a, input, textarea, select, audio, video, summary, [contenteditable='true']")) {
                    state[id].count = 0;
                    return;
                }
                const rect = el.getBoundingClientRect();
                // Trigger only in the lower zone right above the composer/input bar (130px)
                if (e.clientY < rect.bottom - 130 || e.clientY > rect.bottom + 8) {
                    state[id].count = 0;
                    return;
                }
                const now = Date.now();
                if (now - state[id].lastAt > 550) {
                    state[id].count = 1;
                } else {
                    state[id].count += 1;
                }
                state[id].lastAt = now;
                if (state[id].count >= 3) {
                    state[id].count = 0;
                    scrollChatToBottom(id, true);
                }
            }, { passive: true });
        });
    };
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", bindAll);
    } else {
        bindAll();
    }
})();

