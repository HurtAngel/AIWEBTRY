// Aethel — Messages (DM/Groups), Image/Video Studio, Characters & Lightbox
function filterDmContacts() {
    const q = (document.getElementById("dmSearchInput").value || "").toLowerCase();
    const filteredUsers = STATE.users_directory.filter(u => u.username.toLowerCase().includes(q) || (u.persona_name || "").toLowerCase().includes(q));
    const filteredGroups = STATE.dm_groups.filter(g => (g.name || "").toLowerCase().includes(q));
    renderDmGroups(filteredGroups);
    renderDmContacts(filteredUsers);
}
function renderDmGroups(list) {
    const box = document.getElementById("dmGroupsList");
    if (!box) return;
    if (!list.length) {
        box.innerHTML = `<p class="text-xs text-[#6c727a] px-1">No groups yet.</p>`;
        return;
    }
    box.innerHTML = list.map(g => `
        <div onclick="selectDmGroup('${g.id}'); closeMobileDrawer();" class="p-2.5 rounded-2xl cursor-pointer flex items-center justify-between transition ${STATE.activeDmGroup === g.id ? 'bg-[#202226] text-white border border-white/15' : 'card-surface'}">
            <div class="min-w-0 flex-1">
                <div class="flex items-center justify-between gap-1.5">
                    <span class="font-medium text-[13px] text-[#eceef1] truncate">${escapeHtml(g.name)}</span>
                    <span class="text-[11px] text-[#9aa0a6] shrink-0">${(g.members || []).length} üye</span>
                </div>
                <p class="text-[11px] text-[#9aa0a6] truncate mt-0.5">${escapeHtml(g.last_message || 'Grup sohbeti')}</p>
            </div>
        </div>`).join("");
}
function renderDmContacts(list) {
    const box = document.getElementById("dmContactsList");
    if (!list.length) { box.innerHTML = `<p class="text-xs text-[#6c727a] p-2">Kullanıcı bulunamadı.</p>`; return; }
    box.innerHTML = list.map(u => {
        if (STATE.user && u.username === STATE.user.username) return "";
        return `
        <div onclick="selectDmUser('${u.username}'); closeMobileDrawer();" class="p-2.5 rounded-2xl cursor-pointer flex items-center justify-between transition ${STATE.activeDmUser === u.username ? 'bg-[#202226] text-white border border-white/15' : 'card-surface'}">
            <div class="min-w-0">
                <div class="flex items-center gap-1.5">
                    <span class="font-medium text-[13px] text-[#eceef1] truncate">${escapeHtml(u.persona_name)}</span>
                    <span class="text-[11px] text-[#9aa0a6]">@${escapeHtml(u.username)}</span>
                </div>
                <p class="text-[11px] text-[#9aa0a6] truncate mt-0.5">${escapeHtml(u.last_message || 'Sohbet başlat')}</p>
            </div>
        </div>`;
    }).join("");
}
async function loadDmContacts() {
    try {
        const res = await fetch("/api/dm/list"); const data = await res.json();
        STATE.users_directory = data.contacts || [];
        STATE.dm_groups = data.groups || [];
        filterDmContacts();
    } catch (e) {}
}
function selectDmUser(username) {
    STATE.activeDmGroup = null;
    STATE.activeDmUser = username;
    document.getElementById("activeDmUserTitle").innerText = `@${username}`;
    const sub = document.getElementById("activeDmSubtitle");
    if (sub) sub.innerText = "AI-assisted private messaging";
    const delBtn = document.getElementById("deleteDmGroupBtn");
    if (delBtn) delBtn.classList.add("hidden");
    filterDmContacts(); loadDmMessages();
}
function selectDmGroup(groupId) {
    STATE.activeDmUser = null;
    STATE.activeDmGroup = groupId;
    const grp = STATE.dm_groups.find(g => g.id === groupId);
    document.getElementById("activeDmUserTitle").innerText = grp ? grp.name : "Grup";
    const sub = document.getElementById("activeDmSubtitle");
    if (sub) sub.innerText = grp ? `Members: ${(grp.members || []).join(", ")}` : "Group Chat";
    const delBtn = document.getElementById("deleteDmGroupBtn");
    if (delBtn) {
        if (grp && STATE.user && (grp.creator === STATE.user.username || STATE.user.role === "admin")) delBtn.classList.remove("hidden");
        else delBtn.classList.add("hidden");
    }
    filterDmContacts(); loadDmMessages();
}
function openCreateGroupModal() {
    const box = document.getElementById("groupMembersSelect");
    document.getElementById("groupNameInput").value = "";
    const users = (STATE.users_directory || []).filter(u => !STATE.user || u.username !== STATE.user.username);
    box.innerHTML = users.map(u => `
        <label class="flex items-center justify-between p-2.5 rounded-2xl bg-[#131417] border border-white/[0.06] cursor-pointer text-xs">
            <span><strong class="text-[#eceef1] font-medium">${escapeHtml(u.persona_name || u.username)}</strong> <span class="text-[#9aa0a6]">@${escapeHtml(u.username)}</span></span>
            <input type="checkbox" value="${escapeHtml(u.username)}" class="dm-group-member-cb accent-[#a8c7fa]">
        </label>`).join("") || `<p class="text-xs text-[#6c727a]">Eklenecek başka kullanıcı bulunamadı.</p>`;
    const modal = document.getElementById("dmGroupModal");
    modal.classList.remove("hidden"); modal.classList.add("flex");
}
function closeCreateGroupModal() {
    const modal = document.getElementById("dmGroupModal");
    modal.classList.add("hidden"); modal.classList.remove("flex");
}
async function createDmGroup() {
    const name = (document.getElementById("groupNameInput").value || "").trim();
    const members = Array.from(document.querySelectorAll(".dm-group-member-cb:checked")).map(el => el.value);
    if (!name) return alert("Grup adı zorunludur.");
    if (!members.length) return alert("En az 1 üye seçmelisiniz.");
    const res = await fetch("/api/dm/groups", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ name, members })
    });
    const data = await res.json();
    if (data.error) return alert(data.error);
    closeCreateGroupModal();
    await loadDmContacts();
    if (data.group) selectDmGroup(data.group.id);
}
async function deleteActiveDmGroup() {
    if (!STATE.activeDmGroup) return;
    if (!confirm("Bu grubu kalıcı olarak silmek istiyor musunuz?")) return;
    const res = await fetch(`/api/dm/groups/${STATE.activeDmGroup}`, { method: "DELETE" });
    const data = await res.json();
    if (data.error) return alert(data.error);
    STATE.activeDmGroup = null;
    document.getElementById("activeDmUserTitle").innerText = "Select a Person or Group";
    document.getElementById("deleteDmGroupBtn").classList.add("hidden");
    document.getElementById("dmMessagesBox").innerHTML = `<div class="text-center text-[#6c727a] text-xs mt-20">Sol listeden bir kullanıcı veya grup seçerek sohbete başlayın.</div>`;
    await loadDmContacts();
}
function encodeDmAttachment(input) {
    const file = input.files[0]; if (!file) return;
    const reader = new FileReader();
    reader.onload = () => { STATE.dmAttachmentBase64 = reader.result; document.getElementById("dmInput").placeholder = "[Dosya eklendi] Mesaj yazın..."; };
    reader.readAsDataURL(file);
}
async function loadDmMessages() {
    if (!STATE.activeDmUser && !STATE.activeDmGroup) return;
    const url = STATE.activeDmGroup ? `/api/dm/groups/${STATE.activeDmGroup}` : `/api/dm/${STATE.activeDmUser}`;
    const res = await fetch(url); const data = await res.json();
    const box = document.getElementById("dmMessagesBox");
    if (!data.messages || !data.messages.length) { box.innerHTML = `<div class="text-center text-[#6c727a] text-xs mt-20">Send the first message.</div>`; return; }
    box.innerHTML = `<div class="max-w-[780px] mx-auto w-full space-y-3">` + data.messages.map(m => {
        const isMine = m.sender === STATE.user.username; const canDel = isMine || STATE.user.role === "admin";
        const isAi = (m.sender === "Aethel" || m.sender === "AETHER");
        const cleanMedia = stripQueryParams(m.media_url);
        const safeMedia = escapeHtml(cleanMedia).replace(/'/g, "\\'");
        let cH = cleanMedia ? (cleanMedia.includes(".mp4")
                    ? `<video src="${cleanMedia}" class="mt-2 w-full max-w-xs rounded-2xl border border-white/[0.08]" controls></video>`
                    : `<div class="relative mt-2 inline-block">
                        <img src="${cleanMedia}" onclick="openLightbox('${safeMedia}', 'image', '')" class="rounded-2xl max-h-60 w-full object-cover cursor-pointer border border-white/[0.08]">
                        <button type="button" onclick="event.stopPropagation(); openImg2ImgModal({scope:'dm', sourceUrl:'${safeMedia}'})" class="absolute bottom-2 right-2 px-2 py-1 rounded-full bg-black/75 hover:bg-black text-[#eceef1] border border-white/15 text-[11px] font-medium flex items-center gap-1 opacity-90 hover:opacity-100 transition" title="Edit Image (Img2Img)">${ICON.wand}<span>Edit</span></button>
                       </div>`) : "";

        return `<div class="flex ${isMine ? 'justify-end' : (isAi ? 'justify-center' : 'justify-start')} group">
            <div class="max-w-[85%] lg:max-w-lg rounded-[22px] ${isMine ? 'rounded-br-md bg-[#23252a]' : (isAi ? 'bg-[#1a1c20] border border-white/[0.08]' : 'rounded-bl-md bg-[#17181b] border border-white/[0.06]')} px-4 py-3 space-y-1">
                <div class="flex items-center justify-between gap-4 text-[11px] text-[#9aa0a6]">
                    <span class="font-medium ${isAi ? 'text-[#a8c7fa]' : 'text-[#c4c7c5]'}">${isAi ? 'Aethel' : '@' + escapeHtml(m.sender)}</span>
                    <div class="flex items-center gap-1">
                        <span>${m.timestamp}</span>
                        ${canDel ? `<button onclick="deleteDmMessage('${m.id}')" class="icon-btn icon-btn-danger w-6 h-6" title="Delete" aria-label="Delete">${ICON.trash}</button>` : ''}
                    </div>
                </div>
                <div class="text-[14.5px] leading-[1.6] text-[#eceef1]">${linkifySafeHtml(escapeHtml(m.content))}</div>
                ${cH}
            </div></div>`;
    }).join("") + `</div>`;
    box.scrollTop = box.scrollHeight;
}
async function sendDmMessage() {
    if (!STATE.activeDmUser && !STATE.activeDmGroup) return alert("Please select a person or group from the sidebar first!");
    const input = document.getElementById("dmInput"); const content = input.value.trim();
    if (!content && !STATE.dmAttachmentBase64) return;
    input.value = ""; input.placeholder = "Message or @command...";
    const media_data = STATE.dmAttachmentBase64; STATE.dmAttachmentBase64 = "";
    const url = STATE.activeDmGroup ? `/api/dm/groups/${STATE.activeDmGroup}/send` : `/api/dm/${STATE.activeDmUser}/send`;
    const res = await fetch(url, { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({content, media_data}) });
    const data = await res.json(); if (data.error) return alert(data.error);
    if (data.credits !== undefined) STATE.user.credits = data.credits;
    renderHeader(); loadDmMessages(); loadDmContacts();
}
async function deleteDmMessage(msgId) {
    if (!STATE.activeDmUser && !STATE.activeDmGroup) return;
    const url = STATE.activeDmGroup ? `/api/dm/groups/${STATE.activeDmGroup}/message/${msgId}` : `/api/dm/${STATE.activeDmUser}/message/${msgId}`;
    await fetch(url, {method: "DELETE"});
    loadDmMessages(); loadDmContacts();
}

function handleSourceFileUpload(input, tType) {
    const file = input.files[0]; if (!file) return;
    const reader = new FileReader();
    reader.onload = () => { setSourceMediaForStudio(tType, reader.result); };
    reader.readAsDataURL(file);
}

function setSourceMediaForStudio(tType, urlOrData) {
    const cleanSource = urlOrData.startsWith("data:") ? urlOrData : stripQueryParams(urlOrData);
    if (tType === "image") {
        STATE.imgSourceMedia = cleanSource;
        document.getElementById("imgSourcePreview").src = cleanSource;
        document.getElementById("imgSourcePreviewWrap").classList.replace("hidden", "flex");
        document.getElementById("clearImgSourceBtn").classList.remove("hidden");
        document.getElementById("imgModeBadge").innerText = "IMG2IMG";
    } else {
        STATE.vidSourceMedia = cleanSource;
        const isVid = cleanSource.endsWith(".mp4") || cleanSource.startsWith("data:video");
        document.getElementById("vidSourceThumbBox").innerHTML = isVid ? "MP4" : `<img src="${cleanSource}" class="w-full h-full object-cover">`;
        document.getElementById("vidSourcePreviewWrap").classList.replace("hidden", "flex");
        document.getElementById("clearVidSourceBtn").classList.remove("hidden");
        document.getElementById("vidModeBadge").innerText = isVid ? "VID2VID" : "IMG2VID";
    }
}

function clearSourceMedia(tType) {
    if (tType === "image") {
        STATE.imgSourceMedia = ""; document.getElementById("imgSourceFile").value = "";
        document.getElementById("imgSourcePreviewWrap").classList.replace("flex", "hidden");
        document.getElementById("clearImgSourceBtn").classList.add("hidden");
        document.getElementById("imgModeBadge").innerText = "TXT2IMG";
    } else {
        STATE.vidSourceMedia = ""; document.getElementById("vidSourceFile").value = "";
        document.getElementById("vidSourcePreviewWrap").classList.replace("flex", "hidden");
        document.getElementById("clearVidSourceBtn").classList.add("hidden");
        document.getElementById("vidModeBadge").innerText = "TXT2VID";
    }
}

function sendGalleryMediaToStudio(fileUrl, tStudio, promptText) {
    switchTab(tStudio);
    setSourceMediaForStudio(tStudio, stripQueryParams(fileUrl));
    if (promptText) document.getElementById(tStudio === "image" ? "imgPrompt" : "vidPrompt").value = promptText;
}

function applyPromptPreset(presetText) {
    const el = document.getElementById("imgPrompt");
    if (!el) return;
    const cur = el.value.trim();
    el.value = cur ? `${cur}, ${presetText}` : presetText;
}

function addMultiEditImages(event) {
    const files = Array.from(event.target.files || []);
    files.slice(0, 4 - STATE.multiEditImages.length).forEach(file => {
        const reader = new FileReader();
        reader.onload = (e) => {
            STATE.multiEditImages.push(e.target.result);
            renderMultiEditPreview();
        };
        reader.readAsDataURL(file);
    });
    event.target.value = "";
}

function removeMultiEditImage(idx) {
    STATE.multiEditImages.splice(idx, 1);
    renderMultiEditPreview();
}

function renderMultiEditPreview() {
    const strip = document.getElementById("multiEditPreviewStrip");
    if (!strip) return;
    strip.innerHTML = STATE.multiEditImages.map((src, i) => `
        <div class="relative w-14 h-14 rounded-xl overflow-hidden border border-white/15 bg-[#17181b]">
            <img src="${src}" class="w-full h-full object-cover">
            <button type="button" onclick="removeMultiEditImage(${i})" class="absolute top-1 right-1 w-5 h-5 rounded-full bg-black/80 text-white hover:bg-black flex items-center justify-center transition" title="Remove" aria-label="Remove">${ICON.close}</button>
        </div>
    `).join("");
}

async function generateMedia(type) {
    const btn = document.getElementById(type === "image" ? "btnGenImg" : "btnGenVid");
    const originalText = btn.innerText;
    btn.disabled = true;
    btn.innerText = "Generating...";

    try {
        const sourceMedia = type === "image" ? STATE.imgSourceMedia : STATE.vidSourceMedia;
        const multiImgs = type === "image" ? [...(sourceMedia ? [sourceMedia] : []), ...(STATE.multiEditImages || [])] : [];
        const strEl = document.getElementById(type === "image" ? "imgStrength" : "vidStrength");
        const str = strEl ? strEl.value : "0.65";
        const trnEl = document.getElementById(type === "image" ? "imgTrainedSelect" : "vidTrainedSelect");
        const trainedId = trnEl ? trnEl.value : "";

        let mode = type === "image"
            ? ((sourceMedia || multiImgs.length > 0) ? "img2img" : "txt2img")
            : (sourceMedia ? (sourceMedia.includes("mp4") || sourceMedia.startsWith("data:video") ? "vid2vid" : "img2vid") : "txt2vid");

        const payload = {
            type, mode,
            prompt: document.getElementById(type === "image" ? "imgPrompt" : "vidPrompt").value,
            negative_prompt: type === "image" ? document.getElementById("imgNegPrompt").value : "",
            aspect_ratio: type === "image" ? document.getElementById("imgRatio").value : "16:9",
            resolution: type === "video" ? document.getElementById("vidResolution").value : "720p",
            model_id: document.getElementById(type === "image" ? "imgModelSelect" : "vidModelSelect").value,
            trained_id: trainedId,
            source_media: sourceMedia,
            source_images: multiImgs,
            strength: parseFloat(str || 0.65)
        };

        let wasBg = (document.visibilityState === "hidden");
        const _visWatch = () => { if (document.visibilityState === "hidden") wasBg = true; };
        document.addEventListener("visibilitychange", _visWatch);
        try {
            const res = await fetch("/api/media/generate", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify(payload)
            });
            const data = await res.json();
            if (!res.ok || data.error) {
                alert(data.error || "An error occurred during media generation.");
                return;
            }
            if (data.media) {
                STATE.media.unshift(data.media);
            }
            if (typeof data.credits !== "undefined") {
                STATE.user.credits = data.credits;
            }
            renderHeader();
            renderMediaGalleries();
        } finally {
            document.removeEventListener("visibilitychange", _visWatch);
        }
    } catch (err) {
        if (document.visibilityState === "hidden" || /network|fetch|load failed|aborted/i.test(String(err?.message || ""))) {
            try {
                await new Promise(r => setTimeout(r, 500));
                await loadInit();
                if (typeof showAppToast === "function") showAppToast("Bağlantı yenilendi");
                return;
            } catch (_) {}
        }
        alert("Server connection lost or timed out: " + err.message);
    } finally {
        btn.disabled = false;
        btn.innerText = originalText;
    }
}

function renderMediaGalleries() {
    const imgs = (STATE.media || []).filter(m => m && m.type === "image" && m.mode !== "char_ref");
    const vids = (STATE.media || []).filter(m => m && m.type === "video");

    const imgBox = document.getElementById("imageGallery");
    if (imgBox) {
        imgBox.innerHTML = imgs.map(m => {
            const cleanUrl = stripQueryParams(m.preview_url || m.file_path);
            return `
            <div class="card-surface rounded-2xl overflow-hidden flex flex-col group">
                <div class="relative w-full h-48 lg:h-56 cursor-pointer overflow-hidden bg-[#141518]" onclick="openLightbox('${cleanUrl}', 'image', '${m.id}')">
                    <img src="${cleanUrl}" loading="lazy" class="w-full h-full object-cover transition-transform duration-300 ease-out group-hover:scale-[1.03]">
                    <span class="absolute top-2.5 left-2.5 px-2 py-0.5 rounded-full bg-black/70 text-[10px] font-medium tracking-wide uppercase text-[#eceef1] border border-white/10">${escapeHtml(m.mode || 'img')}</span>
                </div>
                <div class="p-3.5 space-y-2.5">
                    <p class="text-xs text-[#c4c7cc] truncate" title="${escapeHtml(m.prompt)}">${escapeHtml(m.prompt)}</p>
                    <div class="flex items-center justify-between gap-1">
                        <div class="flex items-center gap-1">
                            <button onclick="sendGalleryMediaToStudio('${cleanUrl}', 'image', '')" class="icon-btn w-8 h-8" title="Edit Image (img2img)" aria-label="img2img">${ICON.image}</button>
                            <button onclick="sendGalleryMediaToStudio('${cleanUrl}', 'video', '')" class="icon-btn w-8 h-8" title="Convert to Video (img2vid)" aria-label="img2vid">${ICON.video}</button>
                            <button onclick="openLightbox('${cleanUrl}', 'image', '${m.id}')" class="icon-btn w-8 h-8" title="Zoom / Preview" aria-label="Önizle">${ICON.eye}</button>
                        </div>
                        <a href="/api/media/download/${m.id}" download class="icon-btn w-8 h-8 text-[#eceef1]" title="Download" aria-label="Download">${ICON.download}</a>
                    </div>
                </div>
            </div>`;
        }).join("") || `<p class="text-xs text-[#6c727a]">Henüz üretilmiş görsel yok.</p>`;
    }

    const vidBox = document.getElementById("videoGallery");
    if (vidBox) {
        vidBox.innerHTML = vids.map(m => {
            const cleanUrl = stripQueryParams(m.preview_url || m.file_path);
            return `
            <div class="card-surface rounded-2xl overflow-hidden flex flex-col group">
                <div class="relative w-full h-48 lg:h-56 bg-[#141518]">
                    <video src="${cleanUrl}" controls preload="metadata" class="w-full h-full object-cover"></video>
                    <span class="absolute top-2.5 left-2.5 px-2 py-0.5 rounded-full bg-black/70 text-[10px] font-medium tracking-wide uppercase text-[#eceef1] border border-white/10 z-10 pointer-events-none">${escapeHtml(m.mode || 'vid')}</span>
                </div>
                <div class="p-3.5 space-y-2.5">
                    <p class="text-xs text-[#c4c7cc] truncate" title="${escapeHtml(m.prompt)}">${escapeHtml(m.prompt)}</p>
                    <div class="flex items-center justify-between gap-1">
                        <div class="flex items-center gap-1">
                            <button onclick="sendGalleryMediaToStudio('${cleanUrl}', 'video', '')" class="icon-btn w-8 h-8" title="Edit Video (vid2vid)" aria-label="vid2vid">${ICON.video}</button>
                            <button onclick="openLightbox('${cleanUrl}', 'video', '${m.id}')" class="icon-btn w-8 h-8" title="Fullscreen / Zoom" aria-label="Tam Ekran">${ICON.eye}</button>
                        </div>
                        <a href="/api/media/download/${m.id}" download class="icon-btn w-8 h-8 text-[#eceef1]" title="Download" aria-label="Download">${ICON.download}</a>
                    </div>
                </div>
            </div>`;
        }).join("") || `<p class="text-xs text-[#6c727a]">Henüz üretilmiş video yok.</p>`;
    }
}

/* Site-Internal Lightbox Zoom & Pan Engine */
const LB_ZOOM = {
    scale: 1, x: 0, y: 0,
    dragging: false, startX: 0, startY: 0, baseX: 0, baseY: 0,
    pinchDist: 0, pinchScale: 1, lastTap: 0
};

function clampLightboxPan() {
    const stage = document.getElementById("lightboxZoomStage");
    if (!stage || LB_ZOOM.scale <= 1) {
        LB_ZOOM.x = 0; LB_ZOOM.y = 0;
        return;
    }
    const maxX = (stage.clientWidth * (LB_ZOOM.scale - 1)) * 0.65;
    const maxY = (stage.clientHeight * (LB_ZOOM.scale - 1)) * 0.65;
    LB_ZOOM.x = Math.min(maxX, Math.max(-maxX, LB_ZOOM.x));
    LB_ZOOM.y = Math.min(maxY, Math.max(-maxY, LB_ZOOM.y));
}

function applyLightboxTransform(animate = false) {
    const target = document.getElementById("lightboxZoomTarget");
    const label = document.getElementById("lightboxZoomLabel");
    const stage = document.getElementById("lightboxZoomStage");
    if (target) {
        target.style.transition = animate ? "transform 0.22s cubic-bezier(0.22, 1, 0.36, 1)" : "none";
        target.style.transform = `translate3d(${LB_ZOOM.x}px, ${LB_ZOOM.y}px, 0) scale(${LB_ZOOM.scale})`;
        target.style.transformOrigin = "center center";
    }
    if (label) label.innerText = `${Math.round(LB_ZOOM.scale * 100)}%`;
    if (stage) {
        stage.style.cursor = LB_ZOOM.scale > 1 ? (LB_ZOOM.dragging ? "grabbing" : "grab") : "zoom-in";
    }
}

function stepLightboxZoom(delta) {
    const next = Math.min(4, Math.max(1, +(LB_ZOOM.scale + delta).toFixed(2)));
    LB_ZOOM.scale = next <= 1.02 ? 1 : next;
    clampLightboxPan();
    applyLightboxTransform(true);
}

function resetLightboxZoom() {
    LB_ZOOM.scale = 1;
    LB_ZOOM.x = 0;
    LB_ZOOM.y = 0;
    LB_ZOOM.dragging = false;
    LB_ZOOM.pinchDist = 0;
    applyLightboxTransform(true);
}

function initLightboxZoomGestures() {
    const stage = document.getElementById("lightboxZoomStage");
    if (!stage) return;

    stage.addEventListener("wheel", (e) => {
        if (!e.ctrlKey && !e.metaKey) {
            e.preventDefault();
            stepLightboxZoom(e.deltaY < 0 ? 0.25 : -0.25);
        }
    }, { passive: false });

    stage.addEventListener("dblclick", (e) => {
        if (e.target && e.target.tagName === "VIDEO") return;
        if (LB_ZOOM.scale > 1.05) {
            resetLightboxZoom();
        } else {
            LB_ZOOM.scale = 2.25;
            clampLightboxPan();
            applyLightboxTransform(true);
        }
    });

    stage.addEventListener("mousedown", (e) => {
        if (e.button !== 0 || LB_ZOOM.scale <= 1) return;
        if (e.target && e.target.tagName === "VIDEO") return;
        e.preventDefault();
        LB_ZOOM.dragging = true;
        LB_ZOOM.startX = e.clientX;
        LB_ZOOM.startY = e.clientY;
        LB_ZOOM.baseX = LB_ZOOM.x;
        LB_ZOOM.baseY = LB_ZOOM.y;
        applyLightboxTransform(false);
    });
    window.addEventListener("mousemove", (e) => {
        if (!LB_ZOOM.dragging) return;
        LB_ZOOM.x = LB_ZOOM.baseX + (e.clientX - LB_ZOOM.startX);
        LB_ZOOM.y = LB_ZOOM.baseY + (e.clientY - LB_ZOOM.startY);
        clampLightboxPan();
        applyLightboxTransform(false);
    });
    window.addEventListener("mouseup", () => {
        if (!LB_ZOOM.dragging) return;
        LB_ZOOM.dragging = false;
        applyLightboxTransform(false);
    });

    stage.addEventListener("touchstart", (e) => {
        if (e.touches.length === 2) {
            const dx = e.touches[0].clientX - e.touches[1].clientX;
            const dy = e.touches[0].clientY - e.touches[1].clientY;
            LB_ZOOM.pinchDist = Math.hypot(dx, dy) || 1;
            LB_ZOOM.pinchScale = LB_ZOOM.scale;
            LB_ZOOM.dragging = false;
        } else if (e.touches.length === 1) {
            const now = Date.now();
            if (now - LB_ZOOM.lastTap < 280 && (!e.target || e.target.tagName !== "VIDEO")) {
                LB_ZOOM.lastTap = 0;
                if (LB_ZOOM.scale > 1.05) resetLightboxZoom();
                else { LB_ZOOM.scale = 2.25; clampLightboxPan(); applyLightboxTransform(true); }
                return;
            }
            LB_ZOOM.lastTap = now;
            if (LB_ZOOM.scale > 1) {
                LB_ZOOM.dragging = true;
                LB_ZOOM.startX = e.touches[0].clientX;
                LB_ZOOM.startY = e.touches[0].clientY;
                LB_ZOOM.baseX = LB_ZOOM.x;
                LB_ZOOM.baseY = LB_ZOOM.y;
            }
        }
    }, { passive: true });

    stage.addEventListener("touchmove", (e) => {
        if (e.touches.length === 2 && LB_ZOOM.pinchDist > 0) {
            e.preventDefault();
            const dx = e.touches[0].clientX - e.touches[1].clientX;
            const dy = e.touches[0].clientY - e.touches[1].clientY;
            const dist = Math.hypot(dx, dy);
            const next = Math.min(4, Math.max(1, LB_ZOOM.pinchScale * (dist / LB_ZOOM.pinchDist)));
            LB_ZOOM.scale = next <= 1.02 ? 1 : next;
            clampLightboxPan();
            applyLightboxTransform(false);
        } else if (e.touches.length === 1 && LB_ZOOM.dragging && LB_ZOOM.scale > 1) {
            e.preventDefault();
            LB_ZOOM.x = LB_ZOOM.baseX + (e.touches[0].clientX - LB_ZOOM.startX);
            LB_ZOOM.y = LB_ZOOM.baseY + (e.touches[0].clientY - LB_ZOOM.startY);
            clampLightboxPan();
            applyLightboxTransform(false);
        }
    }, { passive: false });

    const endTouch = () => {
        LB_ZOOM.dragging = false;
        LB_ZOOM.pinchDist = 0;
        applyLightboxTransform(false);
    };
    stage.addEventListener("touchend", endTouch, { passive: true });
    stage.addEventListener("touchcancel", endTouch, { passive: true });

    stage.addEventListener("click", (e) => {
        if (LB_ZOOM.scale === 1 && (e.target === stage || e.target.id === "lightboxContent")) {
            closeLightbox();
        }
    });

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
            const modal = document.getElementById("lightbox");
            if (modal && !modal.classList.contains("hidden")) closeLightbox();
        }
    });
}
initLightboxZoomGestures();

function openLightbox(url, type, id) {
    const modal = document.getElementById("lightbox");
    const rawUrl = url || "";
    const cleanUrl = /^https?:\/\//i.test(rawUrl) || rawUrl.startsWith("data:") ? rawUrl : stripQueryParams(rawUrl);
    const safeSrc = escapeHtml(cleanUrl);
    document.getElementById("lightboxContent").innerHTML = type === "image"
        ? `<img id="lightboxZoomTarget" src="${safeSrc}" draggable="false" class="max-w-full max-h-[78vh] object-contain rounded-2xl border border-white/10 select-none will-change-transform">`
        : `<video id="lightboxZoomTarget" src="${safeSrc}" controls autoplay class="max-w-full max-h-[78vh] rounded-2xl border border-white/10 will-change-transform"></video>`;
    document.getElementById("lightboxDownloadBtn").href = id ? `/api/media/download/${id}` : cleanUrl;
    modal.classList.remove("hidden"); modal.classList.add("flex");
    resetLightboxZoom();
}
function closeLightbox() {
    const modal = document.getElementById("lightbox");
    modal.classList.add("hidden"); modal.classList.remove("flex");
    document.getElementById("lightboxContent").innerHTML = "";
    resetLightboxZoom();
}

function encodeAvatarFile(input) {
    const file = input.files[0]; if (!file) return; const reader = new FileReader();
    reader.onload = () => { STATE.avatarBase64 = reader.result; document.getElementById("cAvatarUrl").value = "[Dosyadan Seçildi]"; };
    reader.readAsDataURL(file);
}
function encodeCharRefFile(input) {
    const file = input.files[0]; if (!file) return; const reader = new FileReader();
    reader.onload = () => {
        STATE.charRefBase64 = reader.result;
        const prev = document.getElementById("cRefPreview"); prev.src = reader.result; prev.classList.remove("hidden");
        document.getElementById("charRefStatus").innerText = "Selected from file";
    };
    reader.readAsDataURL(file);
}
async function generateCharReferenceImage() {
    const promptVal = document.getElementById("cRefPrompt").value.trim() || document.getElementById("cPersonality").value.trim();
    if (!promptVal) return alert("Please describe the reference appearance!");
    const btn = document.getElementById("btnGenCharRef"); btn.disabled = true; btn.innerText = "Generating...";
    try {
        const res = await fetch("/api/media/generate", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
                type: "image", mode: "char_ref",
                prompt: `character reference portrait, consistent face, plain background, ${promptVal}`,
                aspect_ratio: "1:1",
                model_id: document.getElementById("imgModelSelect").value
            })
        });
        const data = await res.json();
        if (!res.ok || data.error) return alert(data.error || "Failed to generate reference image.");
        STATE.charRefBase64 = data.media.preview_url;
        if (!STATE.avatarBase64 && !document.getElementById("cAvatarUrl").value.trim()) document.getElementById("cAvatarUrl").value = data.media.preview_url;
        const prev = document.getElementById("cRefPreview"); prev.src = data.media.preview_url; prev.classList.remove("hidden");
        document.getElementById("charRefStatus").innerText = "AI Generated";
        STATE.user.credits = data.credits; renderHeader();
    } catch (err) {
        alert("Error: " + err.message);
    } finally {
        btn.disabled = false; btn.innerText = "Generate Portrait";
    }
}
function renderStudio() {
    if (!STATE.user) return;
    const myChars = STATE.characters.filter(c => c.creator === STATE.user.username).length;
    const myTrn = STATE.trained_models.filter(t => t.creator === STATE.user.username).length;
    document.getElementById("charQuotaBadge").innerText = `Quota: ${myChars}/${STATE.user.char_limit}`;
    document.getElementById("trainQuotaBadge").innerText = `Quota: ${myTrn}/${STATE.user.train_limit}`;
    document.getElementById("trainedModelsList").innerHTML = STATE.trained_models.map(t => `
        <div class="flex items-center justify-between px-3.5 py-2.5 rounded-2xl bg-[#202226] border border-white/[0.07] text-xs">
            <div class="min-w-0 flex-1">
                <span class="font-semibold text-[#eceef1] block truncate">${escapeHtml(t.name)}</span>
                <span class="text-[11px] text-[#9aa0a6] uppercase tracking-wide">${escapeHtml(t.type)}</span>
            </div>
            <button onclick="deleteTrainedModel('${t.id}')" class="icon-btn icon-btn-danger w-8 h-8 ml-3 shrink-0" title="Delete Model" aria-label="Delete">${ICON.trash}</button>
        </div>
    `).join("") || `<p class="text-xs text-[#6c727a]">No trained models yet.</p>`;
}
async function saveCharacter() {
    const avatarUrlVal = document.getElementById("cAvatarUrl").value.trim();
    const avatar = STATE.avatarBase64 || (avatarUrlVal !== "[Dosyadan Seçildi]" ? avatarUrlVal : "");
    const payload = {
        name: document.getElementById("cName").value,
        title: document.getElementById("cTitle").value,
        avatar,
        reference_image: STATE.charRefBase64 || avatar,
        personality: document.getElementById("cPersonality").value,
        scenario: document.getElementById("cScenario").value,
        first_message: document.getElementById("cFirstMsg").value,
        lorebook: document.getElementById("cLorebook").value,
        trained_model_id: document.getElementById("cTrainedModel").value,
        is_public: document.getElementById("cPublic").checked
    };
    const url = STATE.editingCharId ? `/api/characters/${STATE.editingCharId}` : "/api/characters";
    const method = STATE.editingCharId ? "PUT" : "POST";
    const res = await fetch(url, {
        method, headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok || data.error) return alert(data.error || "Failed to save character.");
    resetCharacterForm();
    await loadInit();
    switchTab("rp");
}
async function trainCustomModel() {
    const res = await fetch("/api/trained-models", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
            name: document.getElementById("tName").value,
            type: document.getElementById("tType").value,
            trigger_word: document.getElementById("tTrigger").value,
            training_data: document.getElementById("tData").value
        })
    });
    const data = await res.json(); if (data.error) return alert(data.error);
    await loadInit(); alert("Model added to pool!");
}
async function deleteTrainedModel(id) { await fetch(`/api/trained-models/${id}`, {method: "DELETE"}); await loadInit(); }
