// Aethel — AI Roleplay & AI Assistant (Workspace, VM, Session Files, Streaming)
function renderRpSidebar() {
    if (!STATE.user) return;
    const myChars = STATE.characters.filter(c => c.creator === STATE.user.username);
    const communityChars = STATE.characters.filter(c => c.is_public && c.creator !== STATE.user.username);
    const isAdmin = STATE.user.role === "admin";

    const buildCharList = (chars) => chars.map(c => {
        const canManage = isAdmin || c.creator === STATE.user.username;
        const actionsHtml = canManage ? `
            <div class="flex items-center gap-0.5 shrink-0" onclick="event.stopPropagation()">
                <button onclick="openEditCharacter('${c.id}')" class="icon-btn w-7 h-7" title="Karakteri Düzenle" aria-label="Düzenle">${ICON.pencil}</button>
                <button onclick="deleteCharacter('${c.id}')" class="icon-btn icon-btn-danger w-7 h-7" title="Karakteri Sil" aria-label="Sil">${ICON.trash}</button>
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

    document.getElementById("rpCharListMy").innerHTML = buildCharList(myChars) || `<p class="text-xs text-[#6c727a] px-1">Henüz karakteriniz yok.</p>`;
    document.getElementById("rpCharListCommunity").innerHTML = buildCharList(communityChars) || `<p class="text-xs text-[#6c727a] px-1">Vitrin boş.</p>`;
    document.getElementById("rpChatList").innerHTML = STATE.chats.map(ch => `
        <div class="flex items-center justify-between px-3 py-2 rounded-xl text-[12.5px] cursor-pointer font-medium transition ${STATE.activeRpChat && STATE.activeRpChat.id === ch.id ? 'bg-[#202226] text-white' : 'hover:bg-white/[0.05] text-[#9aa0a6] hover:text-[#eceef1]'}">
            <span onclick="selectRpChat('${ch.id}'); closeMobileDrawer();" class="truncate flex-1">${escapeHtml(ch.title)}</span>
            <button onclick="deleteRpChat('${ch.id}')" class="icon-btn icon-btn-danger w-7 h-7 ml-1 shrink-0" title="Sohbeti Sil" aria-label="Sil">${ICON.trash}</button>
        </div>
    `).join("") || `<p class="text-xs text-[#6c727a] px-1">Kayıtlı sohbet yok.</p>`;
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
    document.getElementById("charFormHeading").innerText = `Karakteri Düzenle: ${c.name}`;
    document.getElementById("saveCharBtn").innerText = "Değişiklikleri Kaydet";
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
        document.getElementById("charRefStatus").innerText = "Mevcut Görsel";
    }
}

function resetCharacterForm() {
    STATE.editingCharId = null;
    STATE.avatarBase64 = "";
    STATE.charRefBase64 = "";
    document.getElementById("charFormHeading").innerText = "Yeni Karakter Oluştur";
    document.getElementById("saveCharBtn").innerText = "Karakteri Kaydet";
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
    document.getElementById("charRefStatus").innerText = "Seçilmedi";
}

async function deleteCharacter(charId) {
    if (!confirm("Bu karakteri silmek istediğinize emin misiniz?")) return;
    const res = await fetch(`/api/characters/${charId}`, { method: "DELETE" });
    const data = await res.json();
    if (!res.ok || data.error) return alert(data.error || "Karakter silinemedi.");
    await loadInit();
}

async function startNewRpChat(charId) {
    try {
        const res = await fetch("/api/rp/chats", { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({character_id: charId}) });
        const data = await res.json();
        if (data.chat) { STATE.chats.unshift(data.chat); selectRpChat(data.chat.id); renderRpSidebar(); }
    } catch (e) {
        alert("Sohbet başlatılamadı: " + e.message);
    }
}

function selectRpChat(chatId) {
    const chat = STATE.chats.find(c => c.id === chatId);
    if (!chat) return;
    STATE.activeRpChat = chat;
    const char = STATE.characters.find(c => c.id === chat.character_id) || {};
    document.getElementById("activeCharName").innerText = chat.character_name;
    document.getElementById("activeCharTitle").innerText = char.title || "Aktif Roleplay Oturumu";
    document.getElementById("activeCharAvatar").src = chat.character_avatar || "/static/og-image.jpg";
    document.getElementById("memorySummaryText").innerText = chat.memory_summary || "Henüz uzun süreli hafıza özetlenmedi.";
    document.getElementById("rpScenePrompt").value = "";
    document.getElementById("rpSceneDrawer").classList.add("hidden");
    renderRpMessages(); renderRpSidebar();
}

function renderRpMessages() {
    const box = document.getElementById("rpMessagesBox");
    if (!STATE.activeRpChat) {
        box.innerHTML = `
        <div class="h-full flex flex-col items-center justify-center text-center px-4">
            <div class="max-w-sm w-full space-y-4">
                <div class="w-12 h-12 mx-auto rounded-2xl bg-[#1c1e22] border border-white/[0.08] flex items-center justify-center text-[#a8c7fa]">
                    <svg class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.9 5.8a2 2 0 0 0 1.3 1.3L21 12l-5.8 1.9a2 2 0 0 0-1.3 1.3L12 21l-1.9-5.8a2 2 0 0 0-1.3-1.3L3 12l5.8-1.9a2 2 0 0 0 1.3-1.3Z"/></svg>
                </div>
                <h4 class="font-semibold text-base text-[#eceef1]">Sohbet Başlatın</h4>
                <p class="text-[13.5px] text-[#9aa0a6] leading-relaxed">Sol menüden bir karakter seçin veya Karakter Stüdyosundan yeni bir karakter oluşturun.</p>
                <div class="flex justify-center gap-2.5 pt-1">
                    <button onclick="toggleMobileDrawer()" class="lg:hidden px-4 py-2.5 rounded-full btn-surface text-xs font-medium">Karakterler</button>
                    <button onclick="openCreateCharacterTab()" class="px-5 py-2.5 rounded-full btn-primary text-xs font-semibold">Karakter Oluştur</button>
                </div>
            </div>
        </div>`;
        return;
    }

    const charAvatar = STATE.activeRpChat.character_avatar || "/static/og-image.jpg";
    box.innerHTML = `<div class="max-w-[780px] mx-auto w-full space-y-5">` + STATE.activeRpChat.messages.map(m => {
        const isUser = m.role === "user";
        const swipes = m.swipes || [m.content];
        const swipeNav = (!isUser && swipes.length > 1) ? `
            <div class="inline-flex items-center gap-0.5 bg-[#1b1c20] px-1.5 py-0.5 rounded-full border border-white/[0.08] text-[11px] text-[#9aa0a6]">
                <button onclick="swipeRpMsg('${m.id}', -1)" class="icon-btn w-5 h-5" title="Önceki Yanıt">${ICON.chevronLeft}</button>
                <span class="px-1 tabular-nums">${(m.active_swipe || 0) + 1}/${swipes.length}</span>
                <button onclick="swipeRpMsg('${m.id}', 1)" class="icon-btn w-5 h-5" title="Sonraki Yanıt">${ICON.chevronRight}</button>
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
            return `
            <div class="flex justify-end group">
                <div oncontextmenu="event.preventDefault(); openMsgContextMenu('rp', '${m.id}')" ontouchstart="startMsgLongPress(event, 'rp', '${m.id}')" ontouchmove="moveMsgLongPress(event)" ontouchend="cancelMsgLongPress()" ontouchcancel="cancelMsgLongPress()" class="max-w-[85%] lg:max-w-[75%] rounded-[22px] rounded-br-md px-4 py-3 bg-[#23252a] text-[#eceef1] space-y-1.5">
                    ${attHtml}
                    <div class="text-[14.5px] lg:text-[15px] leading-[1.68]">${formatRpText(m.content)}</div>
                    ${mediaHtml}
                    <div class="flex items-center justify-end gap-0.5 pt-0.5 opacity-60 group-hover:opacity-100 transition-opacity">
                        <button onclick="editRpMsg('${m.id}')" class="icon-btn w-7 h-7" title="Düzenle" aria-label="Düzenle">${ICON.pencil}</button>
                        <button onclick="deleteRpMsg('${m.id}')" class="icon-btn icon-btn-danger w-7 h-7" title="Sil" aria-label="Sil">${ICON.trash}</button>
                    </div>
                </div>
            </div>`;
        }

        return `
        <div class="flex justify-start gap-3 group">
            <img src="${charAvatar}" onerror="this.src='/static/og-image.jpg'" class="w-7 h-7 rounded-full object-cover border border-white/10 shrink-0 mt-1 hidden sm:block">
            <div oncontextmenu="event.preventDefault(); openMsgContextMenu('rp', '${m.id}')" ontouchstart="startMsgLongPress(event, 'rp', '${m.id}')" ontouchmove="moveMsgLongPress(event)" ontouchend="cancelMsgLongPress()" ontouchcancel="cancelMsgLongPress()" class="flex-1 min-w-0 space-y-1.5">
                <div class="flex items-center justify-between gap-2">
                    <span class="text-xs font-semibold text-[#eceef1]">${escapeHtml(STATE.activeRpChat.character_name)}</span>
                    <div class="flex items-center gap-0.5 opacity-70 group-hover:opacity-100 transition-opacity">
                        ${swipeNav}
                        <button onclick="editRpMsg('${m.id}')" class="icon-btn w-7 h-7" title="Düzenle" aria-label="Düzenle">${ICON.pencil}</button>
                        <button onclick="deleteRpMsg('${m.id}')" class="icon-btn icon-btn-danger w-7 h-7" title="Sil" aria-label="Sil">${ICON.trash}</button>
                    </div>
                </div>
                <div ${m._streamTarget ? 'id="rpStreamTarget"' : ''} class="text-[14.5px] lg:text-[15px] leading-[1.72] text-[#e3e5e8]">${formatRpText(m.content)}</div>
                ${mediaHtml}
            </div>
        </div>`;
    }).join("") + `</div>`;
    box.scrollTop = box.scrollHeight;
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
            <button type="button" onclick="removeRpAttachment(${idx})" class="icon-btn icon-btn-danger w-5 h-5" title="Kaldır">${ICON.close}</button>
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
            alert("Her mesajda en fazla 6 görsel ekleyebilirsiniz.");
            break;
        }
        if (f.size > 20 * 1024 * 1024) {
            alert(`${f.name} dosyası 20 MB sınırını aşıyor.`);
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
    if (!STATE.activeRpChat) return alert("Lütfen önce bir karakter seçin!");
    const btn = document.getElementById("rpSceneBtn");
    btn.disabled = true; btn.innerText = "Üretiliyor...";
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
        if (!res.ok || data.error) return alert(data.error || "Sahne görseli üretilemedi.");
        document.getElementById("rpScenePrompt").value = "";
        document.getElementById("rpSceneDrawer").classList.add("hidden");
        if (data.media) { STATE.media.unshift(data.media); renderMediaGalleries(); }
        updateChatInState(data.chat); STATE.user.credits = data.credits; renderHeader();
    } catch (err) {
        alert("Bağlantı hatası: " + err.message);
    } finally {
        btn.disabled = false; btn.innerText = "Sahneyi Çiz";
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
        await loadInit();
        if (kind === "ast" && prevChatId && Array.isArray(STATE.assistant_chats)) {
            const match = STATE.assistant_chats.find(c => c.id === prevChatId);
            if (match) {
                STATE.activeAstChat = match;
                renderAssistantSidebar();
                renderAssistantMessages();
            }
        } else if (kind === "rp" && prevChatId && Array.isArray(STATE.chats)) {
            const match = STATE.chats.find(c => c.id === prevChatId);
            if (match) {
                STATE.activeRpChat = match;
                renderRpSidebar();
                renderRpMessages();
            }
        }
        if (typeof showAppToast === "function") showAppToast("Bağlantı yenilendi");
        return true;
    } catch (_) {
        return false;
    }
}

async function sendRpMessage() {
    if (!STATE.activeRpChat) return alert("Lütfen önce yan menüden bir karakter seçin!");
    const input = document.getElementById("rpInput");
    const content = input.value.trim();
    const attsToSend = Array.isArray(STATE.rpAttachments) ? [...STATE.rpAttachments] : [];
    if (!content && !attsToSend.length) return;
    input.value = ""; input.style.height = '';
    STATE.rpAttachments = [];
    renderRpAttachStrip();
    const btn = document.getElementById("rpSendBtn");
    btn.disabled = true; btn.innerHTML = ICON.spinner;

    const box = document.getElementById("rpMessagesBox");
    const rpChatId = STATE.activeRpChat.id;
    const tempUserId = "tmp_u_" + Date.now();
    const tempAiId = "tmp_a_" + Date.now();
    STATE.activeRpChat.messages.push({ id: tempUserId, role: "user", content: content || "(Ekli Görsel)", attachments: attsToSend, swipes: [content || "(Ekli Görsel)"], active_swipe: 0 });
    STATE.activeRpChat.messages.push({ id: tempAiId, role: "assistant", content: "", swipes: [""], active_swipe: 0, _streamTarget: true });
    renderRpMessages();

    let streamText = "";
    let rafScheduled = false;
    const flushRpStreamDom = () => {
        rafScheduled = false;
        const targetEl = document.getElementById("rpStreamTarget");
        if (targetEl) {
            targetEl.innerHTML = formatRpText(streamText);
            if (box && (box.scrollHeight - box.clientHeight <= box.scrollTop + 140)) {
                box.scrollTop = box.scrollHeight;
            }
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
        const res = await fetch(`/api/rp/chats/${rpChatId}/message/stream`, {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
                content,
                attachments: attsToSend,
                model_id: document.getElementById("rpModelSelect").value,
                ...rpOpts
            })
        });
        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            throw new Error(errData.error || "Yanıt alınamadı.");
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
                if (evt.reset_stream) {
                    streamText = "";
                    const lastMsg = STATE.activeRpChat.messages[STATE.activeRpChat.messages.length - 1];
                    if (lastMsg && lastMsg.id === tempAiId) lastMsg.content = "";
                    scheduleRpUpdate();
                }
                if (evt.delta) {
                    streamText += evt.delta;
                    const lastMsg = STATE.activeRpChat.messages[STATE.activeRpChat.messages.length - 1];
                    if (lastMsg && lastMsg.id === tempAiId) lastMsg.content = streamText;
                    scheduleRpUpdate();
                }
                if (evt.done && evt.chat) {
                    completedCleanly = true;
                    updateChatInState(evt.chat);
                    STATE.user.credits = evt.credits;
                    renderHeader();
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
        if (_isTransientStreamNetErr(err, wasBackgrounded)) {
            const ok = await _recoverAfterBackgroundDisconnect("rp", rpChatId);
            if (ok) {
                completedCleanly = true;
                return;
            }
        }
        if (!streamText) {
            STATE.activeRpChat.messages = STATE.activeRpChat.messages.filter(m => m.id !== tempUserId && m.id !== tempAiId);
            renderRpMessages();
        }
        alert("Mesaj gönderilemedi: " + err.message);
    } finally {
        document.removeEventListener("visibilitychange", _visWatch);
        if (!completedCleanly && streamText) {
            flushRpStreamDom();
        }
        btn.disabled = false; btn.innerHTML = ICON.send;
    }
}

async function regenerateLastRp() {
    if (!STATE.activeRpChat || !STATE.activeRpChat.messages.length) return;
    const box = document.getElementById("rpMessagesBox");
    const rpChatId = STATE.activeRpChat.id;
    const msgs = STATE.activeRpChat.messages;
    const lastMsg = msgs[msgs.length - 1];
    const hasTrailingAi = (lastMsg && lastMsg.role === "assistant");
    if (hasTrailingAi) {
        lastMsg._streamTarget = true;
        lastMsg.content = "";
    } else {
        msgs.push({ id: "tmp_rp_" + Date.now(), role: "assistant", content: "", _streamTarget: true });
    }
    renderRpMessages();

    let streamText = "";
    let rafScheduled = false;
    const flushRpStreamDom = () => {
        rafScheduled = false;
        const targetEl = document.getElementById("rpStreamTarget");
        if (targetEl) {
            targetEl.innerHTML = formatRpText(streamText);
            if (box && (box.scrollHeight - box.clientHeight <= box.scrollTop + 140)) {
                box.scrollTop = box.scrollHeight;
            }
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
            body: JSON.stringify({model_id: document.getElementById("rpModelSelect").value, ...rpOpts})
        });
        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            throw new Error(errData.error || "Yeniden üretilemedi.");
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
                if (evt.delta) {
                    streamText += evt.delta;
                    const curMsgs = STATE.activeRpChat.messages;
                    if (curMsgs.length) curMsgs[curMsgs.length - 1].content = streamText;
                    scheduleRpUpdate();
                }
                if (evt.done && evt.chat) {
                    completedCleanly = true;
                    updateChatInState(evt.chat);
                    STATE.user.credits = evt.credits;
                    renderHeader();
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
        if (_isTransientStreamNetErr(err, wasBackgrounded)) {
            const ok = await _recoverAfterBackgroundDisconnect("rp", rpChatId);
            if (ok) {
                completedCleanly = true;
                return;
            }
        }
        alert("Hata: " + err.message);
    } finally {
        document.removeEventListener("visibilitychange", _visWatch);
        if (!completedCleanly && STATE.activeRpChat) {
            if (!hasTrailingAi && STATE.activeRpChat.messages.length && String(STATE.activeRpChat.messages[STATE.activeRpChat.messages.length - 1].id || "").startsWith("tmp_rp_")) {
                STATE.activeRpChat.messages.pop();
            } else if (STATE.activeRpChat.messages.length) {
                delete STATE.activeRpChat.messages[STATE.activeRpChat.messages.length - 1]._streamTarget;
            }
            renderRpMessages();
        }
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
    titleEl.innerText = ctx.role === "user" ? "İstemi Düzenle" : "Yanıtı Düzenle";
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
    if (!next) return alert("Mesaj boş olamaz.");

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
        document.getElementById("msgContextTitle").innerText = role === "user" ? "Mesaj İşlemleri" : "Asistan Yanıt İşlemleri";
        document.getElementById("ctxRegenBtn").classList.remove("hidden");
    } else if (scope === "rp" && STATE.activeRpChat) {
        const m = STATE.activeRpChat.messages.find(x => x.id === idOrIdx);
        if (!m) return;
        role = m.role;
        document.getElementById("msgContextTitle").innerText = role === "user" ? "RP Mesaj İşlemleri" : "Karakter Yanıt İşlemleri";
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
    updateChatInState(data.chat); alert("Hafıza özetlendi!");
}
function updateChatInState(updated) {
    const idx = STATE.chats.findIndex(c => c.id === updated.id);
    if (idx !== -1) STATE.chats[idx] = updated;
    STATE.activeRpChat = updated;
    document.getElementById("memorySummaryText").innerText = updated.memory_summary || "Henüz özetlenmiş hafıza yok.";
    renderRpMessages();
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
        tabsEl.innerHTML = `<span class="text-xs text-[#6c727a] px-1">Dosya yok. + ile oluşturun.</span>`;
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
            <button onclick="deleteWorkspaceFile('${escapeHtml(fpath)}')" class="icon-btn icon-btn-danger w-5 h-5" title="Dosyayı Sil">${ICON.close}</button>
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
    const name = prompt("Dosya veya klasör yolu girin (Örn: index.html, css/style.css, js/app.js):", "index.html");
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
    if (!confirm(`${fpath} dosyasını silmek istiyor musunuz?`)) return;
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
            if (showNotice) alert("Proje cihazdaki özel klasöre kaydedildi: " + proj);
        } catch (e) {
            if (showNotice) alert("Cihaza kaydedilemedi: " + e.message);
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
                if (showNotice) alert("Çalışma alanı veritabanına kaydedildi.");
            } catch (e) {
                if (showNotice) alert("Kaydedilemedi: " + e.message);
            }
        } else if (showNotice) {
            alert("Sohbete ilk mesajı gönderdiğinizde dosyalar otomatik kaydedilecektir.");
        }
    } else if (showNotice) {
        alert("Dosyalar hazır. Mesaj gönderdiğinizde sohbetle birlikte veritabanına kaydedilir.");
    }
}

function copyActiveWorkspaceFile() {
    if (!STATE.astActiveFile) return;
    copyTextToClipboard(STATE.astWorkspace[STATE.astActiveFile] || "", null);
    alert(`${STATE.astActiveFile} kopyalandı.`);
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
    if (!STATE.astActiveFile) return alert("Önce çalıştırılacak bir dosya (.py, .js, .sh) seçin.");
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
    outEl.innerText = `Sanal makinede çalıştırılıyor (${ram_mb} MB RAM · ${cpu_limit} CPU · ${timeout_seconds}s)...`;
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
        metaEl.innerText = `Sanal Makine (${data.ram_mb || ram_mb} MB RAM · ${cpu_limit} CPU · ${data.timeout_seconds || timeout_seconds}s) · Çıkış: ${data.exit_code} · ${data.duration_ms} ms`;
        const combined = [data.stdout, data.stderr ? `[STDERR]\n${data.stderr}` : ""].filter(Boolean).join("\n");
        outEl.className = data.exit_code === 0 ? "m-0 whitespace-pre-wrap text-emerald-300" : "m-0 whitespace-pre-wrap text-rose-300";
        outEl.innerText = combined || "(Çıktı yok)";
    } catch (e) {
        outEl.className = "m-0 whitespace-pre-wrap text-rose-400";
        outEl.innerText = "Bağlantı hatası: " + e.message;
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
            entryHtml = `<!DOCTYPE html><html><head><meta charset="utf-8">${cssAll}</head><body>${jsAll || "<p style='font-family:sans-serif;padding:16px'>Önizlemek için bir .html dosyası ekleyin.</p>"}</body></html>`;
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

    if (label) label.innerText = `Önizleme: ${entryName}`;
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

function closeHtmlPreviewModal() {
    const modal = document.getElementById("aethelHtmlPreviewModal");
    if (!modal) return;
    modal.classList.add("hidden");
    const frame = document.getElementById("aethelHtmlPreviewFrame");
    if (frame) frame.srcdoc = "";
}

function openHtmlPreviewModal(idx) {
    const item = CODE_BLOCKS_STORE[idx];
    if (!item) return;
    let modal = document.getElementById("aethelHtmlPreviewModal");
    if (!modal) {
        modal = document.createElement("div");
        modal.id = "aethelHtmlPreviewModal";
        modal.className = "fixed inset-0 z-[200] w-full h-[100dvh] bg-[#131417] flex flex-col p-0 m-0";
        modal.innerHTML = `
            <div class="w-full h-full flex flex-col overflow-hidden bg-[#131417]">
                <div class="flex items-center justify-between gap-2 px-3 py-2.5 border-b border-[#25272c] bg-[#18191d] shrink-0">
                    <span id="aethelHtmlPreviewTitle" class="text-xs sm:text-sm font-medium text-[#e3e3e3] truncate">HTML Önizleme</span>
                    <div class="flex items-center gap-1.5 shrink-0">
                        <button id="aethelHtmlPreviewDownloadBtn" type="button" class="px-2.5 py-1.5 rounded-lg bg-[#25272c] hover:bg-[#32353d] text-[#e3e3e3] text-xs font-medium flex items-center gap-1">
                            ${ICON.download}<span>İndir</span>
                        </button>
                        <button id="aethelHtmlPreviewWsBtn" type="button" class="px-2.5 py-1.5 rounded-lg bg-[#25272c] hover:bg-[#32353d] text-[#e3e3e3] text-xs font-medium hidden sm:inline-flex items-center gap-1">
                            ${ICON.save}<span>Çalışma Alanı</span>
                        </button>
                        <button type="button" onclick="closeHtmlPreviewModal()" class="px-3 py-1.5 rounded-lg bg-[#3c2020] hover:bg-[#522929] text-[#ffd6d6] text-xs font-medium">Kapat</button>
                    </div>
                </div>
                <iframe id="aethelHtmlPreviewFrame" class="w-full flex-1 min-h-0 bg-white border-0" sandbox="allow-scripts allow-forms allow-popups allow-modals allow-downloads"></iframe>
            </div>`;
        modal.addEventListener("click", (e) => {
            if (e.target === modal) closeHtmlPreviewModal();
        });
        document.body.appendChild(modal);
    }
    const titleEl = document.getElementById("aethelHtmlPreviewTitle");
    if (titleEl) titleEl.textContent = item.filename ? `Önizleme: ${item.filename}` : "HTML Canlı Önizleme";
    const dlBtn = document.getElementById("aethelHtmlPreviewDownloadBtn");
    if (dlBtn) dlBtn.onclick = () => downloadCodeBlock(idx);
    const wsBtn = document.getElementById("aethelHtmlPreviewWsBtn");
    if (wsBtn) wsBtn.onclick = () => { closeHtmlPreviewModal(); saveCodeBlockToWorkspace(idx, true); };
    const frame = document.getElementById("aethelHtmlPreviewFrame");
    if (frame) frame.srcdoc = item.code || "";
    modal.classList.remove("hidden");
}

function saveCodeBlockToWorkspace(idx, openPreview = false) {
    const item = CODE_BLOCKS_STORE[idx];
    if (!item) return;
    let targetPath = item.filename;
    if (!targetPath) {
        const extMap = { html: "index.html", css: "style.css", js: "app.js", javascript: "app.js", py: "main.py", python: "main.py", json: "data.json" };
        targetPath = prompt("Çalışma alanına hangi dosya adıyla kaydedilsin?", extMap[item.lang] || "code.txt");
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
        targetPath = prompt("Patch hangi dosyaya uygulansın?", targetPath || "index.html");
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
        alert("Geçerli bir satır bazlı patch komutu (REPLACE / INSERT_AFTER / DELETE) bulunamadı.");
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
        btnEl.innerText = "Uygulandı";
        setTimeout(() => { btnEl.innerText = "Satırları Uygula (Yama)"; }, 1800);
    }
}

window.handleInlineImgError = function (imgEl) {
    try {
        const card = (imgEl && imgEl.closest && imgEl.closest(".inline-img-card")) || (imgEl && imgEl.parentElement);
        if (!card) return;
        const alt = (imgEl.dataset && imgEl.dataset.alt) || card.getAttribute("data-alt") || "Görsel";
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
        alert("Görselleri etiketlemeden önce bir sohbet açın veya mesaj gönderin.");
        return;
    }
    const card = btnEl.closest && btnEl.closest(".inline-img-card");
    const rawUrl = btnEl.getAttribute("data-url") || (card && card.getAttribute("data-url")) || "";
    const title = btnEl.getAttribute("data-alt") || (card && card.getAttribute("data-alt")) || "Web Görseli";
    if (!rawUrl) return;

    const origText = btnEl.textContent || "Etiketle";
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
            alert((data && data.error) || "Görsel sohbete aktarılamadı.");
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
        btnEl.setAttribute("title", `Modele Etiketle (${fid})`);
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
        alert("Görsel içe aktarılamadı.");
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
        "FS_MKDIR|FS_LIST|FS_SEARCH|FS_READ|FS_DELETE|FETCH_MEDIA|DOWNLOAD_FILE|RELAY_MEDIA|ATTACH_VIDEO|ATTACH_FILE"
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
            .replace(/`?\[{1,2}\s*(?:GENERATE_IMAGE|GENERATE_VIDEO|EDIT_IMAGE|ATTACH_IMAGE|FETCH_IMAGE|SEND_IMAGE|SHOW_IMAGE|SHOW_FILE|EMBED_URL|IMAGE_SEARCH|SEARCH_IMAGES|FIND_IMAGES|FIRECRAWL_IMAGES|INSPECT_IMAGE|VIEW_IMAGE|ANALYZE_IMAGE|READ_FILE|READ_MEMORY|SEARCH_FILES|FIND_FILES|LIST_FILES|LABEL_FILE|TAG_FILE|TITLE_FILE|RENAME_FILE|FETCH_URL|WEB_SCRAPE|WEB_SEARCH|FIRECRAWL_SEARCH|SEARCH_WEB|FIRECRAWL_SCRAPE|FIRECRAWL_MAP|FIRECRAWL_CRAWL|FIRECRAWL_EXTRACT|FIRECRAWL|STATUS|HEADLINE|ERROR_REPORT|REPORT|FS_MKDIR|FS_LIST|FS_SEARCH|FS_READ|FS_DELETE|FS_WRITE|FS_PATCH|FETCH_MEDIA|DOWNLOAD_FILE|RELAY_MEDIA|ATTACH_VIDEO|ATTACH_FILE)\b[\s\S]*$/i, "");
    }
    return result.replace(/\n{3,}/g, "\n\n").trim();
}

function formatInlineMarkdown(text) {
    if (!text) return "";
    const codeSlots = [];
    let safe = escapeHtml(text);
    safe = safe.replace(/`([^`\n]+)`/g, (_, code) => {
        const idx = codeSlots.length;
        if (/^https?:\/\/[^\s<>"']+$/i.test(code)) {
            codeSlots.push(`<a href="${code}" target="_blank" rel="noopener noreferrer" class="text-[#a8c7fa] underline underline-offset-2 hover:text-white transition break-all"><code class="inline-code">${code}</code></a>`);
        } else {
            codeSlots.push(`<code class="inline-code">${code}</code>`);
        }
        return `\u0000CODE${idx}\u0000`;
    });
    safe = safe.replace(/!\[([^\]]*)\]\((https?:\/\/(?:[^\s()]+|\([^\s()]*\))+)(?:\s+(?:&quot;[^&]*&quot;|"[^"]*"))?\)/gi, (_, alt, url) => {
        const idx = codeSlots.length;
        const cleanAlt = alt || "Görsel";
        codeSlots.push(
            `<div class="inline-img-card my-2 max-w-sm rounded-2xl overflow-hidden bg-[#17181b] border border-white/[0.08] flex flex-col" data-url="${url}" data-alt="${cleanAlt}">` +
                `<img src="${url}" alt="${cleanAlt}" data-alt="${cleanAlt}" data-url="${url}" loading="lazy" onclick="openInlineMarkdownLightbox(this)" class="w-full max-h-72 object-cover cursor-pointer bg-black/20" onerror="handleInlineImgError(this)">` +
                `<div class="px-3 py-2 flex items-center justify-between gap-2 text-xs text-[#9aa0a6]">` +
                    `<span class="truncate">${cleanAlt}</span>` +
                    `<div class="flex items-center gap-1 shrink-0">` +
                        `<button type="button" data-url="${url}" data-alt="${cleanAlt}" onclick="importRemoteImageToAstChat(this)" class="px-2 h-7 rounded-lg text-[11px] font-medium transition border border-white/10 text-[#c4c7c5] hover:bg-white/[0.06] hover:text-white" title="Modele Aktar & Etiketle">Etiketle</button>` +
                        `<button type="button" data-url="${url}" data-alt="${cleanAlt}" onclick="AethelRamMedia.saveRemoteUrlCardToDeviceFolder(this)" class="px-2 h-7 rounded-lg text-[11px] font-medium transition border border-white/10 text-[#c4c7c5] hover:bg-white/[0.06] hover:text-white" title="Cihazdaki Özel Klasöre Kaydet">Kaydet</button>` +
                        `<button type="button" data-url="${url}" data-alt="${cleanAlt}" onclick="editInlineMarkdownImg(this)" class="icon-btn w-7 h-7 text-[#a8c7fa]" title="Düzenle (Img2Img)" aria-label="Görseli Düzenle">${ICON.wand}</button>` +
                        `<a href="${url}" target="_blank" rel="noopener noreferrer" class="icon-btn w-7 h-7 text-[#eceef1]" title="Orijinalini Aç">${ICON.eye}</a>` +
                    `</div>` +
                `</div>` +
            `</div>`
        );
        return `\u0000CODE${idx}\u0000`;
    });
    safe = safe.replace(/^### (.+)$/gm, '<div class="text-[15px] font-semibold text-white mt-3 mb-1">$1</div>');
    safe = safe.replace(/^## (.+)$/gm, '<div class="text-base font-semibold text-white mt-3.5 mb-1.5">$1</div>');
    safe = safe.replace(/^# (.+)$/gm, '<div class="text-lg font-semibold text-white mt-4 mb-2">$1</div>');
    safe = safe.replace(/\^([0-9,.\-\s]{1,16})\^/g, '<sup class="text-[10px] text-[#a8c7fa] ml-0.5">$1</sup>');
    safe = safe.replace(/\*\*([^*]+)\*\*/g, '<strong class="text-white font-semibold">$1</strong>');
    safe = safe.replace(/\*([^*\n]+)\*/g, '<em class="text-[#c4c7c5] italic">$1</em>');
    safe = linkifySafeHtml(safe);
    safe = safe.replace(/\u0000CODE(\d+)\u0000/g, (_, i) => codeSlots[Number(i)] || "");
    return safe.replace(/\n/g, "<br>");
}

function formatAssistantContent(rawText) {
    if (!rawText) return "";
    rawText = stripAstInternalTags(rawText, false);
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
            ? `<button onclick="applyVmConfigBlock(${blockIdx}, this)" class="px-2.5 py-1 rounded-lg btn-surface text-xs font-medium">VM Uygula</button>`
            : (isPatch
                ? `<button onclick="applyLinePatchBlock(${blockIdx}, this)" class="px-2.5 py-1 rounded-lg btn-surface text-xs font-medium">Uygula</button>
                   <button onclick="copyCodeBlock(${blockIdx}, this)" class="icon-btn w-7 h-7" title="Kopyala">${ICON.copy}</button>`
                : (isHtml
                    ? `<button onclick="openHtmlPreviewModal(${blockIdx})" class="px-2.5 py-1 rounded-lg bg-[#27462d] hover:bg-[#325b3a] text-[#d3f9d8] text-xs font-medium flex items-center gap-1" title="Site İçinde Aç">${ICON.eye}<span>Aç</span></button>
                       <button onclick="downloadCodeBlock(${blockIdx})" class="px-2.5 py-1 rounded-lg btn-surface text-xs font-medium flex items-center gap-1" title="HTML İndir">${ICON.download}<span>İndir</span></button>
                       <button onclick="copyCodeBlock(${blockIdx}, this)" class="icon-btn w-7 h-7" title="Kopyala">${ICON.copy}</button>
                       <button onclick="saveCodeBlockToWorkspace(${blockIdx}, false)" class="icon-btn w-7 h-7" title="Çalışma Alanına Kaydet">${ICON.save}</button>`
                    : `<button onclick="copyCodeBlock(${blockIdx}, this)" class="icon-btn w-7 h-7" title="Kopyala">${ICON.copy}</button>
                       <button onclick="saveCodeBlockToWorkspace(${blockIdx}, false)" class="icon-btn w-7 h-7" title="Çalışma Alanına Kaydet">${ICON.save}</button>
                       <button onclick="downloadCodeBlock(${blockIdx})" class="icon-btn w-7 h-7" title="İndir">${ICON.download}</button>`));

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

    const rest = rawText.slice(lastIdx);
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
            btnEl.innerText = "Uygulandı";
            setTimeout(() => { btnEl.innerText = "VM Ayarlarını Uygula"; }, 1800);
        }
    }
}

function renderAssistantSidebar() {
    document.getElementById("astChatList").innerHTML = STATE.assistant_chats.map(ch => `
        <div class="flex items-center justify-between px-3 py-2 rounded-xl text-[12.5px] cursor-pointer font-medium transition ${STATE.activeAstChat && STATE.activeAstChat.id === ch.id ? 'bg-[#202226] text-white' : 'hover:bg-white/[0.05] text-[#9aa0a6] hover:text-[#eceef1]'}">
            <span onclick="selectAstChat('${ch.id}'); closeMobileDrawer();" class="truncate flex-1">${escapeHtml(ch.title)}</span>
            <button onclick="deleteAstChat('${ch.id}')" class="icon-btn icon-btn-danger w-7 h-7 ml-1 shrink-0" title="Sohbeti Sil" aria-label="Sil">${ICON.trash}</button>
        </div>
    `).join("") || `<p class="text-xs text-[#6c727a] px-1">Sohbet geçmişi boş.</p>`;
}
function selectAstChat(chatId) {
    STATE.activeAstChat = STATE.assistant_chats.find(c => c.id === chatId) || null;
    STATE.astReferencedFileIds = [];
    toggleAstSessionFilesMenu(false);
    syncWorkspaceFromActiveChat();
    renderAstSessionFilesUI();
    renderAssistantSidebar();
    renderAssistantMessages();
}
function resetAssistantChat() {
    STATE.activeAstChat = null;
    STATE.astWorkspace = {};
    STATE.astActiveFile = "";
    STATE.astReferencedFileIds = [];
    toggleAstSessionFilesMenu(false);
    renderAstSessionFilesUI();
    renderWorkspaceUI();
    renderAssistantSidebar();
    renderAssistantMessages();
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
    const nextTitle = prompt("Bu görsel / dosya için açıklayıcı bir başlık girin:", curTitle);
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
            alert(data.error || "Başlık güncellenemedi.");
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
        alert("Bağlantı hatası: " + e.message);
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
            listEl.innerHTML = `<div class="text-xs text-[#6c727a] p-2">Bu sohbette henüz dosya veya görsel yok.</div>`;
        } else if (!ordered.length) {
            listEl.innerHTML = `<div class="text-xs text-[#6c727a] p-2">"${escapeHtml(q)}" ile eşleşen dosya bulunamadı.</div>`;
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
                        <button type="button" onclick="renameAstSessionFilePrompt('${safeFid}', event)" class="px-1.5 py-1 rounded-lg bg-[#202226] hover:bg-[#2a2d33] text-[10.5px] text-[#9aa0a6] hover:text-white transition" title="Başlığı düzenle">Başlık</button>
                        <button type="button" onclick="toggleRefSessionFile('${safeFid}')" class="text-[11px] font-medium px-1.5 py-1 rounded-lg ${selected ? 'text-[#a8c7fa]' : 'text-[#6c727a] hover:text-white'}">${selected ? 'Etiketli' : 'Etiketle'}</button>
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
                    <button type="button" onclick="toggleRefSessionFile('${safeFid}')" class="hover:text-white" title="Kaldır">${ICON.close}</button>
                </span>`;
            }).join("");
        }
    }

    if (typeof document !== "undefined" && document.querySelectorAll) {
        document.querySelectorAll("[data-tag-fid]").forEach(tagBtn => {
            const fid = tagBtn.getAttribute("data-tag-fid") || "";
            const tagged = !!(fid && STATE.astReferencedFileIds.includes(fid));
            tagBtn.textContent = tagged ? "Etiketli" : "Etiketle";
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
                <button onclick="removeAstAttachment(${idx})" class="icon-btn icon-btn-danger w-5 h-5" title="Kaldır">${ICON.close}</button>
            </div>`;
        }
        return `
        <div class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-[#202226] border border-white/[0.08] text-xs text-[#eceef1]">
            <span class="text-[#a8c7fa]">${ICON.file}</span>
            <span class="max-w-[140px] truncate">${escapeHtml(att.name)}</span>
            <button onclick="removeAstAttachment(${idx})" class="icon-btn icon-btn-danger w-5 h-5" title="Kaldır">${ICON.close}</button>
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
            alert("Her mesajda en fazla 10 dosya veya görsel ekleyebilirsiniz.");
            break;
        }
        if (f.size > 24 * 1024 * 1024) {
            alert(`${f.name} dosyası 24 MB sınırını aşıyor.`);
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

function renderAssistantMessages() {
    const box = document.getElementById("astMessagesBox");
    CODE_BLOCKS_STORE = [];
    renderAstSessionFilesUI();
    if (!STATE.activeAstChat) {
        box.innerHTML = `
        <div class="h-full flex flex-col items-center justify-center text-center px-4">
            <div class="max-w-md w-full space-y-3">
                <h4 class="font-display font-semibold text-2xl text-[#eceef1] tracking-tight">Size nasıl yardımcı olabilirim?</h4>
                <p class="text-[13.5px] text-[#9aa0a6] leading-relaxed">Dosya veya görsel yükleyin, web'de derin arama yapın, çalışma alanında kod test edin ya da görsel, video ve PDF üretin.</p>
            </div>
        </div>`;
        return;
    }
    box.innerHTML = `<div class="max-w-[780px] mx-auto w-full space-y-6">` + STATE.activeAstChat.messages.map((m, idx) => {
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
                    ${STATE.activeAstChat.id ? `<button type="button" onclick="event.stopPropagation(); openImg2ImgModal({scope:'ast', fileId:'${safeFid}', sourceUrl:'${safeSrc}'})" class="absolute bottom-2 right-2 px-2 py-1 rounded-full bg-black/75 hover:bg-black text-[#eceef1] border border-white/15 text-[11px] font-medium flex items-center gap-1 opacity-90 hover:opacity-100 transition" title="Görseli Düzenle (Img2Img)">${ICON.wand}<span>Düzenle</span></button>` : ""}
                </div>`;
            }
            return `<span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-[#1b1c20] border border-white/[0.08] text-xs font-mono text-[#c4c7c5]">${ICON.file}<span>${escapeHtml(a.name || "dosya")}</span></span>`;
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
                    const dispTitle = (matchedSf && matchedSf.title) || g.title || "Üretilen Görsel";
                    const isTagged = !!(effFid && STATE.astReferencedFileIds.includes(effFid));
                    const tagBtnHtml = effFid
                        ? `<button type="button" data-tag-fid="${escapeHtml(effFid)}" onclick="toggleRefSessionFile('${safeFid}')" class="px-2 h-7 rounded-lg text-[11px] font-medium transition border ${isTagged ? 'bg-[#a8c7fa]/20 border-[#a8c7fa]/50 text-[#a8c7fa]' : 'border-white/10 text-[#c4c7c5] hover:bg-white/[0.06] hover:text-white'}" title="Modele Etiketle (${escapeHtml(effFid)})">${isTagged ? 'Etiketli' : 'Etiketle'}</button>`
                        : `<button type="button" data-url="${escapeHtml(cleanUrl)}" data-alt="${escapeHtml(dispTitle)}" onclick="importRemoteImageToAstChat(this)" class="px-2 h-7 rounded-lg text-[11px] font-medium transition border border-white/10 text-[#c4c7c5] hover:bg-white/[0.06] hover:text-white" title="İçe Aktar ve Modele Etiketle">Etiketle</button>`;
                    return `
                    <div class="rounded-2xl overflow-hidden bg-[#17181b] border border-white/[0.08] flex flex-col">
                        <img src="${cleanUrl}" onclick="openLightbox('${safeUrl}', 'image', '${escapeHtml(g.id)}')" class="w-full max-h-72 object-cover cursor-pointer">
                        <div class="px-3 py-2 flex items-center justify-between gap-2 text-xs text-[#9aa0a6]">
                            <span class="truncate">${escapeHtml(dispTitle)}</span>
                            <div class="flex items-center gap-1 shrink-0">
                                ${tagBtnHtml}
                                <button type="button" onclick="openImg2ImgModal({scope:'ast', fileId:'${safeFid}', sourceUrl:'${safeUrl}'})" class="icon-btn w-7 h-7 text-[#a8c7fa]" title="Düzenle (Img2Img)" aria-label="Görseli Düzenle">${ICON.wand}</button>
                                <a href="/api/media/download/${escapeHtml(g.id)}" download class="icon-btn w-7 h-7 text-[#eceef1]" title="İndir">${ICON.download}</a>
                            </div>
                        </div>
                    </div>`;
                }).join("")}</div>`);
            }
            if (genOthers.length) {
                parts.push(genOthers.map(g => {
                    const cleanUrl = stripQueryParams(g.url || "");
                    const safeUrl = escapeHtml(cleanUrl).replace(/'/g, "\\'");
                    if (g.type === "video") {
                        return `
                        <div class="max-w-md rounded-2xl overflow-hidden bg-[#17181b] border border-white/[0.08]">
                            <video src="${cleanUrl}" controls preload="metadata" class="w-full max-h-72 bg-black"></video>
                            <div class="px-3 py-2 flex items-center justify-between gap-2 text-xs text-[#9aa0a6]">
                                <span class="truncate">${escapeHtml(g.title || "Üretilen Video")}</span>
                                <div class="flex items-center gap-1 shrink-0">
                                    <button onclick="openLightbox('${safeUrl}', 'video', '${escapeHtml(g.id)}')" class="icon-btn w-7 h-7" title="Tam Ekran">${ICON.eye}</button>
                                    <a href="/api/media/download/${escapeHtml(g.id)}" download class="icon-btn w-7 h-7 text-[#eceef1]" title="İndir">${ICON.download}</a>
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
                            <a href="${cleanUrl}" target="_blank" rel="noopener" class="icon-btn w-8 h-8" title="PDF Aç">${ICON.eye}</a>
                            <a href="/api/media/download/${escapeHtml(g.id)}" download class="icon-btn w-8 h-8 text-[#eceef1]" title="PDF İndir">${ICON.download}</a>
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

        const bodyHtml = m._streamTarget
            ? `${traceHtml}<div id="astStreamTarget" class="whitespace-pre-wrap leading-[1.74]">${escapeHtml(m.content)}</div><div id="astStreamStatus" class="hidden items-center gap-2 text-xs text-[#a8c7fa] pt-2"></div>`
            : (isUser ? `<div class="whitespace-pre-wrap leading-[1.68]">${escapeHtml(m.content)}</div>` : `${traceHtml}${formatAssistantContent(m.content)}`);
        const canMutate = !m._streamTarget && !!STATE.activeAstChat.id;

        if (isUser) {
            return `
            <div class="flex justify-end group">
                <div oncontextmenu="event.preventDefault(); openMsgContextMenu('ast', ${idx})" onmousedown="startMsgLongPress(event, 'ast', ${idx})" onmousemove="moveMsgLongPress(event)" onmouseup="cancelMsgLongPress()" ontouchstart="startMsgLongPress(event, 'ast', ${idx})" ontouchmove="moveMsgLongPress(event)" ontouchend="cancelMsgLongPress()" ontouchcancel="cancelMsgLongPress()" class="max-w-[85%] lg:max-w-[75%] bg-[#23252a] text-[#eceef1] rounded-[22px] rounded-br-md px-4 py-3 text-[14.5px] lg:text-[15px] select-text">
                    ${attHtml}
                    ${bodyHtml}
                    <div class="flex items-center justify-end gap-0.5 pt-1 opacity-60 group-hover:opacity-100 transition-opacity">
                        ${canMutate ? `<button onclick="editAstMsg(${idx})" class="icon-btn w-7 h-7" title="Düzenle" aria-label="Düzenle">${ICON.pencil}</button>` : ""}
                        <button onclick="copyTextToClipboard(STATE.activeAstChat.messages[${idx}].content, this)" class="icon-btn w-7 h-7" title="Kopyala" aria-label="Kopyala">${ICON.copy}</button>
                        ${canMutate ? `<button onclick="deleteAstMsg(${idx})" class="icon-btn icon-btn-danger w-7 h-7" title="Sil" aria-label="Sil">${ICON.trash}</button>` : ""}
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
                ${genHtml}
                ${relayHtml}
                <div class="flex items-center gap-0.5 pt-1 opacity-70 group-hover:opacity-100 transition-opacity">
                    <button onclick="copyTextToClipboard(STATE.activeAstChat.messages[${idx}].content, this)" class="icon-btn w-7 h-7" title="Kopyala" aria-label="Kopyala">${ICON.copy}</button>
                    ${canMutate ? `<button onclick="editAstMsg(${idx})" class="icon-btn w-7 h-7" title="Düzenle" aria-label="Düzenle">${ICON.pencil}</button>` : ""}
                    ${canMutate ? `<button onclick="deleteAstMsg(${idx})" class="icon-btn icon-btn-danger w-7 h-7" title="Sil" aria-label="Sil">${ICON.trash}</button>` : ""}
                </div>
            </div>
        </div>`;
    }).join("") + `</div>`;
    box.scrollTop = box.scrollHeight;
    if (typeof AethelRamMedia !== "undefined") AethelRamMedia.hydrateRelayCardsInDom();
}

window._AST_CURTAIN_OPEN = window._AST_CURTAIN_OPEN || {};

function toggleAgentCurtain(traceId) {
    const el = document.getElementById(traceId + "_panel");
    const lbl = document.getElementById(traceId + "_toggle_lbl");
    const isOpen = !window._AST_CURTAIN_OPEN[traceId];
    window._AST_CURTAIN_OPEN[traceId] = isOpen;
    if (el) el.classList.toggle("hidden", !isOpen);
    if (lbl) lbl.innerText = isOpen ? "Perdeyi Kapat" : "Detayları Aç";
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
            <span>Yanıt hazırlanıyor...</span>
        </div>`;
    }

    const isOpen = Boolean(window._AST_CURTAIN_OPEN[traceId]);
    const goals = Array.isArray(trace.goals) ? trace.goals : [];
    const logs = Array.isArray(trace.logs) ? trace.logs : [];
    const headline = trace.headline || (isStreaming ? "Çalışılıyor..." : "İşlem tamamlandı");
    const stepCount = trace.step || logs.length || 1;
    const activePulse = isStreaming && trace.active !== false;

    const goalsHtml = goals.length ? `
    <div class="space-y-1.5 pb-2 border-b border-white/[0.07]">
        <div class="text-[10.5px] uppercase tracking-wider font-semibold text-[#9aa0a6]">Hedefler (${goals.filter(g => g.status === "done").length}/${goals.length})</div>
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
                    <span class="text-[10px] font-mono text-[#6c727a] shrink-0">Adım ${escapeHtml(l.step)}</span>
                </div>
                ${l.detail ? `<div class="text-[#9aa0a6] leading-relaxed whitespace-pre-wrap break-words">${escapeHtml(l.detail)}</div>` : ""}
            </div>`;
        }).join("")}
    </div>` : `<div class="text-[11px] text-[#6c727a]">Henüz detaylı kayıt yok.</div>`;

    return `
    <div class="rounded-2xl bg-[#15171c] border border-white/[0.08] overflow-hidden">
        <div class="px-3 py-2 flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
                ${activePulse
                    ? `<span class="inline-flex items-center gap-1 shrink-0"><span class="w-1.5 h-1.5 rounded-full bg-[#a8c7fa] animate-bounce" style="animation-delay:0ms"></span><span class="w-1.5 h-1.5 rounded-full bg-[#a8c7fa] animate-bounce" style="animation-delay:150ms"></span><span class="w-1.5 h-1.5 rounded-full bg-[#a8c7fa] animate-bounce" style="animation-delay:300ms"></span></span>`
                    : `<svg class="w-3.5 h-3.5 text-[#a8c7fa] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>`}
                <span class="text-xs text-[#eceef1] font-medium truncate">${escapeHtml(headline)}</span>
                <span class="px-1.5 py-0.5 rounded-md bg-white/[0.06] text-[10px] font-mono text-[#9aa0a6] shrink-0">Adım ${escapeHtml(stepCount)}</span>
            </div>
            <button type="button" onclick="toggleAgentCurtain('${escapeHtml(traceId)}')" class="px-2.5 py-1 rounded-lg bg-[#20232a] hover:bg-[#2a2e38] border border-white/[0.08] text-[11px] font-medium text-[#a8c7fa] shrink-0 transition cursor-pointer">
                <span id="${escapeHtml(traceId)}_toggle_lbl">${isOpen ? "Perdeyi Kapat" : "Detayları Aç"}</span>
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
        agent_mode: document.getElementById("astAgentMode")?.checked ?? false,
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

async function runAstStreamFetch(url, bodyObj) {
    const btn = document.getElementById("astSendBtn");
    if (btn) { btn.disabled = true; btn.innerHTML = ICON.spinner; }
    const box = document.getElementById("astMessagesBox");
    let streamText = "";
    let rafScheduled = false;
    const flushAstStreamDom = () => {
        rafScheduled = false;
        const targetEl = document.getElementById("astStreamTarget");
        if (targetEl) {
            const visibleText = stripAstInternalTags(streamText, true);
            targetEl.textContent = visibleText;
            if (visibleText) {
                const liveBox = document.getElementById("astLiveTraceBox");
                const msgs = STATE.activeAstChat?.messages || [];
                const lastM = msgs[msgs.length - 1];
                if (liveBox && (!lastM || !lastM.agent_trace)) liveBox.innerHTML = "";
            } else if (streamText) {
                const stEl = document.getElementById("astStreamStatus");
                if (stEl && stEl.classList.contains("hidden")) {
                    stEl.classList.remove("hidden");
                    stEl.classList.add("flex");
                    stEl.innerHTML = `${ICON.spinner}<span>Araç çalıştırılıyor...</span>`;
                }
            }
            if (box && (box.scrollHeight - box.clientHeight <= box.scrollTop + 140)) {
                box.scrollTop = box.scrollHeight;
            }
        }
    };
    const scheduleAstUpdate = () => {
        if (!rafScheduled) {
            rafScheduled = true;
            requestAnimationFrame(flushAstStreamDom);
        }
    };

    let completedCleanly = false;
    const astChatId = STATE.activeAstChat?.id || null;
    let wasBackgrounded = (document.visibilityState === "hidden");
    const _visWatch = () => { if (document.visibilityState === "hidden") wasBackgrounded = true; };
    document.addEventListener("visibilitychange", _visWatch);
    try {
        const res = await fetch(url, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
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
                if (evt.reset_stream) {
                    streamText = "";
                    const msgs = STATE.activeAstChat.messages;
                    if (msgs.length) msgs[msgs.length - 1].content = "";
                    flushAstStreamDom();
                }
                if (evt.local_fs_op && typeof AethelLocalFS !== "undefined") {
                    AethelLocalFS.applyRemoteOp(evt.local_fs_op);
                }
                if (evt.local_relay_file && evt.local_relay_file.relay_id) {
                    const msgs = STATE.activeAstChat?.messages;
                    if (msgs && msgs.length) {
                        const lastM = msgs[msgs.length - 1];
                        if (!Array.isArray(lastM.local_relay_files)) lastM.local_relay_files = [];
                        if (!lastM.local_relay_files.some(x => x.relay_id === evt.local_relay_file.relay_id)) {
                            lastM.local_relay_files.push(evt.local_relay_file);
                        }
                    }
                    if (STATE._liveRelayIds) STATE._liveRelayIds.add(evt.local_relay_file.relay_id);
                    if (typeof AethelRamMedia !== "undefined") AethelRamMedia.fetchRelayToRam(evt.local_relay_file);
                }
                if (evt.agent_state) {
                    const msgs = STATE.activeAstChat.messages;
                    if (msgs.length) msgs[msgs.length - 1].agent_trace = evt.agent_state;
                    const liveBox = document.getElementById("astLiveTraceBox");
                    if (liveBox) {
                        liveBox.innerHTML = renderAgentTraceHtml(evt.agent_state, "ast_trace_live", true, false);
                        if (box && (box.scrollHeight - box.clientHeight <= box.scrollTop + 180)) {
                            box.scrollTop = box.scrollHeight;
                        }
                    }
                }
                if (evt.delta) {
                    streamText += evt.delta;
                    const msgs = STATE.activeAstChat.messages;
                    if (msgs.length) msgs[msgs.length - 1].content = streamText;
                    scheduleAstUpdate();
                }
                if (evt.status) {
                    const stEl = document.getElementById("astStreamStatus");
                    if (stEl) {
                        stEl.classList.remove("hidden");
                        stEl.classList.add("flex");
                        stEl.innerHTML = `${ICON.spinner}<span>${escapeHtml(evt.status)}</span>`;
                        if (box) box.scrollTop = box.scrollHeight;
                    }
                }
                if (evt.done && evt.chat) {
                    completedCleanly = true;
                    const idx = STATE.assistant_chats.findIndex(c => c.id === evt.chat.id);
                    if (idx > -1) STATE.assistant_chats[idx] = evt.chat;
                    else STATE.assistant_chats.unshift(evt.chat);
                    STATE.activeAstChat = evt.chat;
                    if (!document.getElementById("astAppMode")?.checked) {
                        syncWorkspaceFromActiveChat();
                    }
                    if (evt.credits !== undefined) STATE.user.credits = evt.credits;
                    renderHeader(); renderAssistantSidebar(); renderAssistantMessages();
                    if (typeof AethelRamMedia !== "undefined") AethelRamMedia.hydrateRelayCardsInDom();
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
        if (_isTransientStreamNetErr(err, wasBackgrounded)) {
            const ok = await _recoverAfterBackgroundDisconnect("ast", astChatId);
            if (ok) {
                completedCleanly = true;
                return;
            }
        }
        alert("Bağlantı hatası: " + err.message);
    } finally {
        document.removeEventListener("visibilitychange", _visWatch);
        if (!completedCleanly && STATE.activeAstChat) {
            const msgs = STATE.activeAstChat.messages;
            if (msgs.length) delete msgs[msgs.length - 1]._streamTarget;
            renderAssistantMessages();
        }
        if (btn) { btn.disabled = false; btn.innerHTML = ICON.send; }
    }
}

async function sendAssistantMessage() {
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
    renderAstAttachStrip();
    renderAstSessionFilesUI();

    if (!STATE.activeAstChat) {
        const titleSrc = content || (attsToSend[0]?.name || "Dosya Analizi");
        STATE.activeAstChat = { id: null, title: titleSrc.slice(0, 32), messages: [], session_files: [], workspace_files: { ...STATE.astWorkspace } };
    }
    STATE.activeAstChat.messages.push({ role: "user", content: content || "(Ekli Dosya/Görsel)", attachments: attsToSend });
    STATE.activeAstChat.messages.push({ role: "assistant", content: "", _streamTarget: true });
    renderAssistantMessages();

    const payload = Object.assign(getAstParamsPayload(), {
        chat_id: STATE.activeAstChat.id,
        content,
        attachments: attsToSend,
        referenced_file_ids: refsToSend
    });
    await runAstStreamFetch("/api/assistant/send/stream", payload);
}

async function regenerateAstChat() {
    if (!STATE.activeAstChat || !STATE.activeAstChat.id || !STATE.activeAstChat.messages.length) return;
    const msgs = STATE.activeAstChat.messages;
    if (msgs[msgs.length - 1].role === "assistant") {
        msgs[msgs.length - 1].content = "";
        msgs[msgs.length - 1]._streamTarget = true;
    } else {
        msgs.push({ role: "assistant", content: "", _streamTarget: true });
    }
    renderAssistantMessages();
    await runAstStreamFetch(`/api/assistant/chats/${STATE.activeAstChat.id}/regenerate/stream`, getAstParamsPayload());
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
