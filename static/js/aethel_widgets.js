// Aethel — Interactive Widgets: Custom Pickers, 6-Level Animated Reasoning, [ASK_USER] Cards,
// Multi-File Folder Project Explorer, Subscription & Bank Checkout, Capability-Adaptive Audio Studio

const _wEsc = (s) => (typeof escapeHtml === "function" ? escapeHtml(s) : String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"));

/* =========================================================================
   1. UNIVERSAL DARK-GLASS CUSTOM SELECT PICKER (REPLACES ALL NATIVE <select>)
   ========================================================================= */
let OPTION_PICKER_CTX = null;
const _SELECT_OBSERVERS = new WeakMap();

function syncOptionPickerButton(sel) {
    if (!sel || !sel.id) return;
    const btnLbl = document.getElementById(sel.id + "__pickerLabel");
    if (!btnLbl) return;
    const opt = sel.options && sel.selectedIndex >= 0 ? sel.options[sel.selectedIndex] : null;
    btnLbl.innerText = opt ? opt.text : "Select";
}

function upgradeNativeSelect(sel) {
    if (!sel || !sel.id) return;
    if (sel.dataset.customPicker === "1" || sel.dataset.skipPicker === "1") {
        syncOptionPickerButton(sel);
        return;
    }
    // Skip selects that already have a dedicated modelPickerModal trigger button
    if (document.getElementById(sel.id + "Btn")) {
        sel.dataset.skipPicker = "1";
        return;
    }
    if (sel.classList.contains("hidden")) {
        sel.dataset.skipPicker = "1";
        return;
    }

    sel.dataset.customPicker = "1";
    const origClasses = (sel.className || "").replace(/\b(w-full|rounded-xl|px-\S+|py-\S+|text-xs|flex-1|min-w-0)\b/g, "").trim();
    const isFull = sel.className.includes("w-full") || sel.className.includes("flex-1");
    sel.classList.add("hidden");

    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = sel.id + "__pickerBtn";
    btn.className = `${isFull ? "w-full" : ""} flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-[#181a1f] hover:bg-[#22252c] border border-white/[0.1] hover:border-white/25 text-[#eceef1] text-xs font-medium cursor-pointer transition min-w-0 text-left ${origClasses}`.trim();
    btn.onclick = () => openOptionPicker(sel.id);

    const spanLbl = document.createElement("span");
    spanLbl.id = sel.id + "__pickerLabel";
    spanLbl.className = "truncate flex-1";
    btn.appendChild(spanLbl);

    const chev = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    chev.setAttribute("class", "w-3.5 h-3.5 text-[#9aa0a6] shrink-0");
    chev.setAttribute("viewBox", "0 0 24 24");
    chev.setAttribute("fill", "none");
    chev.setAttribute("stroke", "currentColor");
    chev.setAttribute("stroke-width", "2");
    chev.setAttribute("stroke-linecap", "round");
    chev.setAttribute("stroke-linejoin", "round");
    chev.innerHTML = `<polyline points="6 9 12 15 18 9"/>`;
    btn.appendChild(chev);

    sel.parentNode.insertBefore(btn, sel.nextSibling);
    syncOptionPickerButton(sel);

    if (!_SELECT_OBSERVERS.has(sel)) {
        const mo = new MutationObserver(() => syncOptionPickerButton(sel));
        mo.observe(sel, { childList: true, subtree: true, attributes: true });
        sel.addEventListener("change", () => syncOptionPickerButton(sel));
        _SELECT_OBSERVERS.set(sel, mo);
    }
}

function upgradeAllNativeSelects(root = document) {
    if (!root || !root.querySelectorAll) return;
    root.querySelectorAll("select").forEach(sel => upgradeNativeSelect(sel));
}

function openOptionPicker(selectId) {
    const sel = document.getElementById(selectId);
    const modal = document.getElementById("optionPickerModal");
    if (!sel || !modal) return;

    let labelTitle = sel.getAttribute("data-title") || "";
    if (!labelTitle && sel.previousElementSibling && sel.previousElementSibling.tagName === "LABEL") {
        labelTitle = sel.previousElementSibling.innerText.trim();
    }
    if (!labelTitle) labelTitle = "Select Option";

    OPTION_PICKER_CTX = { selectId };
    document.getElementById("optionPickerTitle").innerText = labelTitle;
    const searchInput = document.getElementById("optionPickerSearch");
    const searchWrap = document.getElementById("optionPickerSearchWrap");
    if (searchInput) searchInput.value = "";
    if (searchWrap) searchWrap.classList.toggle("hidden", (sel.options ? sel.options.length : 0) <= 7);

    renderOptionPickerList();
    modal.classList.remove("hidden");
    modal.classList.add("flex");
}

function renderOptionPickerList() {
    if (!OPTION_PICKER_CTX) return;
    const sel = document.getElementById(OPTION_PICKER_CTX.selectId);
    const box = document.getElementById("optionPickerList");
    if (!sel || !box) return;
    const q = (document.getElementById("optionPickerSearch")?.value || "").trim().toLowerCase();
    const curVal = sel.value;

    const opts = Array.from(sel.options || []).filter(o => !q || (o.text || "").toLowerCase().includes(q));
    if (!opts.length) {
        box.innerHTML = `<div class="text-xs text-[#6c727a] text-center py-6">No matching options.</div>`;
        return;
    }

    box.innerHTML = opts.map(o => {
        const isSel = o.value === curVal;
        const disabled = !!o.disabled;
        const safeVal = _wEsc(o.value).replace(/'/g, "\\'");
        return `
        <button type="button" ${disabled ? "disabled" : ""} onclick="selectOptionFromPicker('${safeVal}')" class="w-full text-left px-3.5 py-2.5 rounded-xl border transition flex items-center justify-between gap-2 ${disabled ? 'opacity-40 cursor-not-allowed' : 'cursor-pointer'} ${isSel ? 'bg-[#a8c7fa]/12 border-[#a8c7fa]/50 text-white' : 'bg-[#131417] hover:bg-[#1c1e24] border-white/[0.07] text-[#eceef1]'}">
            <span class="text-xs font-medium truncate">${_wEsc(o.text)}</span>
            ${isSel ? `<span class="shrink-0 text-[#a8c7fa]"><svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg></span>` : ""}
        </button>`;
    }).join("");
}

function selectOptionFromPicker(val) {
    if (!OPTION_PICKER_CTX) return;
    const sel = document.getElementById(OPTION_PICKER_CTX.selectId);
    if (sel) {
        sel.value = val;
        sel.dispatchEvent(new Event("change", { bubbles: true }));
        syncOptionPickerButton(sel);
    }
    closeOptionPicker();
}

function closeOptionPicker() {
    const modal = document.getElementById("optionPickerModal");
    if (!modal) return;
    modal.classList.add("hidden");
    modal.classList.remove("flex");
    OPTION_PICKER_CTX = null;
}

/* =========================================================================
   2. 6-LEVEL ANIMATED 2D REASONING PICKER ENGINE
   ========================================================================= */
const REASONING_LEVELS = [
    { level: 1, name: "Efficient (Eco)", short: "Efficient", effort: "Off / Instant", color: "#34d399", bg: "rgba(52,211,153,0.14)", desc: "Light and fast like drifting leaves. Zero-latency replies for everyday questions." },
    { level: 2, name: "Balanced (Breeze)", short: "Balanced", effort: "Minimal", color: "#38bdf8", bg: "rgba(56,189,248,0.14)", desc: "Clean flow and crisp clarity. Accurate reasoning without unnecessary verbosity." },
    { level: 3, name: "Focused (Spark)", short: "Focused", effort: "Low / Sharp", color: "#fbbf24", bg: "rgba(251,191,36,0.14)", desc: "Spark-fast logic checks. Step-by-step verification for code and facts." },
    { level: 4, name: "Deep (Orbit)", short: "Deep", effort: "Medium", color: "#a78bfa", bg: "rgba(167,139,250,0.16)", desc: "Multi-layered orbital analysis. Evaluates alternatives on complex problems." },
    { level: 5, name: "Maximum (Solar)", short: "Maximum", effort: "High", color: "#fb923c", bg: "rgba(251,146,60,0.18)", desc: "High-energy cross-verification and multi-step planning when needed." },
    { level: 6, name: "Inferno (Blaze)", short: "Inferno", effort: "Max Blaze", color: "#ef4444", bg: "rgba(239,68,68,0.22)", desc: "Full-intensity reasoning for the hardest architecture, code, and research tasks." }
];

let _REASONING_RAF = null;
let _REASONING_PREVIEW_LVL = 2;

function getReasoningLevelMeta(lvl) {
    const n = Math.max(1, Math.min(6, parseInt(lvl || 2, 10) || 2));
    return REASONING_LEVELS[n - 1];
}

function getAllowedMaxReasoning() {
    if (typeof STATE !== "undefined" && STATE.user && STATE.user.role === "admin") return 6;
    if (typeof STATE !== "undefined" && STATE.quota && STATE.quota.max_reasoning_level) {
        return Math.max(1, Math.min(6, parseInt(STATE.quota.max_reasoning_level, 10) || 2));
    }
    return 6;
}

function syncReasoningButton() {
    const lvl = (typeof STATE !== "undefined" && STATE.astReasoningLevel) ? STATE.astReasoningLevel : 2;
    const meta = getReasoningLevelMeta(lvl);
    const lblEl = document.getElementById("astReasoningBtnLabel");
    const dotEl = document.getElementById("astReasoningBtnDot");
    const btnEl = document.getElementById("astReasoningBtn");
    if (lblEl) lblEl.innerText = meta.short;
    if (dotEl) {
        dotEl.style.backgroundColor = meta.color;
        dotEl.style.boxShadow = `0 0 8px ${meta.color}`;
    }
    if (btnEl) {
        btnEl.style.borderColor = lvl >= 5 ? `${meta.color}66` : "";
    }
}

function setReasoningLevel(lvl, applyClose = false) {
    const maxAllowed = getAllowedMaxReasoning();
    const target = Math.max(1, Math.min(6, parseInt(lvl || 2, 10) || 2));
    if (target > maxAllowed) {
        _REASONING_PREVIEW_LVL = target;
        updateReasoningModalUi(target, maxAllowed);
        return;
    }
    if (typeof STATE !== "undefined") STATE.astReasoningLevel = target;
    _REASONING_PREVIEW_LVL = target;
    syncReasoningButton();
    updateReasoningModalUi(target, maxAllowed);
    if (typeof saveUserPreferences === "function") saveUserPreferences();
    if (applyClose) closeReasoningPicker();
}

function updateReasoningModalUi(lvl, maxAllowed) {
    const meta = getReasoningLevelMeta(lvl);
    const locked = lvl > maxAllowed;
    const slider = document.getElementById("reasoningLevelSlider");
    if (slider) slider.value = String(lvl);

    const titleEl = document.getElementById("reasoningStageTitle");
    const badgeEl = document.getElementById("reasoningStageBadge");
    const descEl = document.getElementById("reasoningStageDesc");
    const lockWarn = document.getElementById("reasoningLockNotice");
    const applyBtn = document.getElementById("reasoningApplyBtn");

    if (titleEl) {
        titleEl.innerText = `Seviye ${meta.level} · ${meta.name}`;
        titleEl.style.color = meta.color;
    }
    if (badgeEl) {
        badgeEl.innerText = meta.effort;
        badgeEl.style.backgroundColor = meta.bg;
        badgeEl.style.color = meta.color;
        badgeEl.style.borderColor = `${meta.color}44`;
    }
    if (descEl) descEl.innerText = meta.desc;
    if (lockWarn) lockWarn.classList.toggle("hidden", !locked);
    if (applyBtn) {
        if (locked) {
            applyBtn.innerText = "Upgrade Plan";
            applyBtn.onclick = () => { closeReasoningPicker(); openSubscriptionModal(); };
        } else {
            applyBtn.innerText = `Seviye ${lvl} Uygula`;
            applyBtn.onclick = () => setReasoningLevel(_REASONING_PREVIEW_LVL, true);
        }
    }

    document.querySelectorAll("[data-rlvl-pill]").forEach(btn => {
        const bLvl = parseInt(btn.getAttribute("data-rlvl-pill"), 10);
        const bm = getReasoningLevelMeta(bLvl);
        const isCur = bLvl === lvl;
        const isLocked = bLvl > maxAllowed;
        btn.style.borderColor = isCur ? bm.color : "rgba(255,255,255,0.08)";
        btn.style.backgroundColor = isCur ? bm.bg : "rgba(255,255,255,0.03)";
        btn.style.color = isCur ? "#ffffff" : (isLocked ? "#6c727a" : "#c4c7c5");
    });
}

function startReasoningCanvasAnimation() {
    stopReasoningCanvasAnimation();
    const canvas = document.getElementById("reasoningAnimCanvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const particles = [];
    for (let i = 0; i < 65; i++) {
        particles.push({
            x: Math.random(),
            y: Math.random(),
            vx: (Math.random() - 0.5) * 0.004,
            vy: -0.002 - Math.random() * 0.006,
            size: 3 + Math.random() * 7,
            phase: Math.random() * Math.PI * 2,
            life: Math.random()
        });
    }

    let t = 0;
    const render = () => {
        const modal = document.getElementById("reasoningPickerModal");
        if (!modal || modal.classList.contains("hidden")) {
            _REASONING_RAF = null;
            return;
        }
        const rect = canvas.getBoundingClientRect();
        const w = Math.max(280, Math.floor(rect.width || 360));
        const h = Math.max(130, Math.floor(rect.height || 140));
        if (canvas.width !== w || canvas.height !== h) {
            canvas.width = w;
            canvas.height = h;
        }
        t += 0.032;
        const lvl = _REASONING_PREVIEW_LVL || 2;
        const meta = getReasoningLevelMeta(lvl);

        ctx.clearRect(0, 0, w, h);
        // Ambient radial gradient glow matching level
        const grad = ctx.createRadialGradient(w * 0.5, lvl === 6 ? h * 0.85 : h * 0.5, 10, w * 0.5, h * 0.5, w * 0.6);
        grad.addColorStop(0, lvl === 6 ? "rgba(239,68,68,0.28)" : meta.bg);
        grad.addColorStop(1, "rgba(15,16,18,0)");
        ctx.fillStyle = grad;
        ctx.fillRect(0, 0, w, h);

        if (lvl === 1) {
            // Level 1: Floating gently swaying 2D botanical leaves
            particles.slice(0, 22).forEach((p, idx) => {
                p.x += Math.sin(t + p.phase) * 0.0018 + 0.0008;
                p.y += 0.0014 + Math.cos(t * 0.7 + idx) * 0.0004;
                if (p.y > 1.1) { p.y = -0.1; p.x = Math.random(); }
                if (p.x > 1.1) p.x = -0.05;
                const px = p.x * w, py = p.y * h;
                ctx.save();
                ctx.translate(px, py);
                ctx.rotate(Math.sin(t * 1.1 + p.phase) * 0.5 + 0.4);
                ctx.fillStyle = idx % 2 === 0 ? "rgba(52,211,153,0.55)" : "rgba(110,231,183,0.42)";
                ctx.beginPath();
                ctx.ellipse(0, 0, p.size * 1.15, p.size * 0.48, 0, 0, Math.PI * 2);
                ctx.fill();
                ctx.strokeStyle = "rgba(167,243,208,0.4)";
                ctx.lineWidth = 0.8;
                ctx.beginPath(); ctx.moveTo(-p.size, 0); ctx.lineTo(p.size, 0); ctx.stroke();
                ctx.restore();
            });
        } else if (lvl === 2) {
            // Level 2: Smooth wind ribbons & crisp motes
            for (let b = 0; b < 4; b++) {
                ctx.beginPath();
                ctx.strokeStyle = `rgba(56,189,248,${0.18 + b * 0.07})`;
                ctx.lineWidth = 1.6;
                for (let x = 0; x <= w; x += 12) {
                    const y = h * (0.28 + b * 0.16) + Math.sin(x * 0.018 - t * (1.8 + b * 0.4)) * 10;
                    if (x === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
                }
                ctx.stroke();
            }
            particles.slice(0, 20).forEach(p => {
                p.x += 0.006;
                if (p.x > 1.05) { p.x = -0.05; p.y = Math.random(); }
                ctx.fillStyle = "rgba(125,211,252,0.55)";
                ctx.fillRect(p.x * w, p.y * h, p.size * 1.4, 1.5);
            });
        } else if (lvl === 3) {
            // Level 3: Crisp amber sparks & lightning filaments
            particles.slice(0, 32).forEach((p, idx) => {
                p.x += (Math.sin(t * 2 + p.phase) * 0.005);
                p.y -= 0.004;
                if (p.y < -0.05) { p.y = 1.05; p.x = 0.15 + Math.random() * 0.7; }
                ctx.fillStyle = idx % 3 === 0 ? "rgba(254,240,138,0.85)" : "rgba(251,191,36,0.7)";
                ctx.beginPath();
                ctx.arc(p.x * w, p.y * h, p.size * 0.28, 0, Math.PI * 2);
                ctx.fill();
            });
            for (let a = 0; a < 3; a++) {
                ctx.beginPath();
                let lx = w * (0.2 + a * 0.3), ly = h * 0.85;
                ctx.moveTo(lx, ly);
                for (let s = 0; s < 5; s++) {
                    lx += (Math.sin(t * 7 + a + s) * 18);
                    ly -= h * 0.14;
                    ctx.lineTo(lx, ly);
                }
                ctx.strokeStyle = "rgba(251,191,36,0.35)";
                ctx.lineWidth = 1.3;
                ctx.stroke();
            }
        } else if (lvl === 4) {
            // Level 4: Deep Orbital Rings & Orbiting Nodes
            const cx = w * 0.5, cy = h * 0.5;
            for (let r = 0; r < 3; r++) {
                ctx.save();
                ctx.translate(cx, cy);
                ctx.rotate(t * (0.4 + r * 0.25) * (r % 2 === 0 ? 1 : -1));
                ctx.strokeStyle = `rgba(167,139,250,${0.25 + r * 0.12})`;
                ctx.lineWidth = 1.5;
                ctx.beginPath();
                ctx.ellipse(0, 0, 34 + r * 26, 14 + r * 11, 0, 0, Math.PI * 2);
                ctx.stroke();
                const dotA = t * (1.8 + r * 0.5);
                ctx.fillStyle = "#c4b5fd";
                ctx.beginPath();
                ctx.arc(Math.cos(dotA) * (34 + r * 26), Math.sin(dotA) * (14 + r * 11), 3.2, 0, Math.PI * 2);
                ctx.fill();
                ctx.restore();
            }
            ctx.fillStyle = "rgba(167,139,250,0.85)";
            ctx.beginPath(); ctx.arc(cx, cy, 6 + Math.sin(t * 2) * 1.5, 0, Math.PI * 2); ctx.fill();
        } else if (lvl === 5) {
            // Level 5: Solar Corona Rays & Plasma Flares
            const cx = w * 0.5, cy = h * 0.5;
            for (let i = 0; i < 16; i++) {
                const ang = (i / 16) * Math.PI * 2 + t * 0.5;
                const len = 36 + Math.sin(t * 3 + i) * 14;
                ctx.strokeStyle = "rgba(251,146,60,0.45)";
                ctx.lineWidth = 2;
                ctx.beginPath();
                ctx.moveTo(cx + Math.cos(ang) * 16, cy + Math.sin(ang) * 16);
                ctx.lineTo(cx + Math.cos(ang) * len, cy + Math.sin(ang) * len);
                ctx.stroke();
            }
            particles.slice(0, 40).forEach(p => {
                p.phase += 0.04;
                const rad = 20 + (p.life * 60 + t * 18) % 65;
                const px = cx + Math.cos(p.phase) * rad * 1.4;
                const py = cy + Math.sin(p.phase) * rad * 0.75;
                ctx.fillStyle = "rgba(253,186,116,0.6)";
                ctx.beginPath(); ctx.arc(px, py, 2.2, 0, Math.PI * 2); ctx.fill();
            });
            ctx.fillStyle = "#fb923c";
            ctx.beginPath(); ctx.arc(cx, cy, 14 + Math.sin(t * 4) * 2, 0, Math.PI * 2); ctx.fill();
        } else {
            // Level 6: Roaring Animated 2D Fire Tongues + Rising Embers!
            for (let f = 0; f < 14; f++) {
                const bx = (w * 0.1) + (f / 13) * (w * 0.8);
                const fh = (h * 0.48) + Math.sin(t * 6.5 + f * 1.4) * (h * 0.22) + (Math.cos(t * 9 + f) * 10);
                const fw = 22 + Math.sin(t * 3 + f) * 6;
                const fGrad = ctx.createLinearGradient(bx, h, bx, h - fh);
                fGrad.addColorStop(0, "rgba(239,68,68,0.88)");
                fGrad.addColorStop(0.5, "rgba(249,115,22,0.72)");
                fGrad.addColorStop(1, "rgba(253,224,71,0.05)");
                ctx.fillStyle = fGrad;
                ctx.beginPath();
                ctx.moveTo(bx - fw, h);
                ctx.quadraticCurveTo(bx - fw * 0.4 + Math.sin(t * 7 + f) * 8, h - fh * 0.6, bx + Math.cos(t * 8 + f) * 9, h - fh);
                ctx.quadraticCurveTo(bx + fw * 0.4, h - fh * 0.55, bx + fw, h);
                ctx.closePath();
                ctx.fill();
            }
            particles.forEach((p, idx) => {
                p.y -= 0.011 + (idx % 3) * 0.004;
                p.x += Math.sin(t * 5 + p.phase) * 0.004;
                if (p.y < -0.05) { p.y = 0.98; p.x = 0.08 + Math.random() * 0.84; }
                ctx.fillStyle = idx % 2 === 0 ? "rgba(253,224,71,0.9)" : "rgba(251,146,60,0.85)";
                ctx.beginPath();
                ctx.arc(p.x * w, p.y * h, 1.5 + (p.size * 0.25), 0, Math.PI * 2);
                ctx.fill();
            });
        }
        _REASONING_RAF = requestAnimationFrame(render);
    };
    _REASONING_RAF = requestAnimationFrame(render);
}

function stopReasoningCanvasAnimation() {
    if (_REASONING_RAF) {
        cancelAnimationFrame(_REASONING_RAF);
        _REASONING_RAF = null;
    }
}

function openReasoningPicker() {
    const modal = document.getElementById("reasoningPickerModal");
    if (!modal) return;
    const cur = (typeof STATE !== "undefined" && STATE.astReasoningLevel) ? STATE.astReasoningLevel : 2;
    _REASONING_PREVIEW_LVL = cur;
    const pillsBox = document.getElementById("reasoningLevelPills");
    const maxAllowed = getAllowedMaxReasoning();
    if (pillsBox) {
        pillsBox.innerHTML = REASONING_LEVELS.map(r => {
            const locked = r.level > maxAllowed;
            return `
            <button type="button" data-rlvl-pill="${r.level}" onclick="_REASONING_PREVIEW_LVL=${r.level}; updateReasoningModalUi(${r.level}, ${maxAllowed});" class="px-2.5 py-2 rounded-xl border text-[11px] font-medium transition flex flex-col items-center gap-0.5 cursor-pointer">
                <span class="font-bold">Sv.${r.level}</span>
                <span class="truncate max-w-full">${_wEsc(r.short)}${locked ? " · Kilitli" : ""}</span>
            </button>`;
        }).join("");
    }
    updateReasoningModalUi(cur, maxAllowed);
    modal.classList.remove("hidden");
    modal.classList.add("flex");
    startReasoningCanvasAnimation();
}

function closeReasoningPicker() {
    stopReasoningCanvasAnimation();
    const modal = document.getElementById("reasoningPickerModal");
    if (!modal) return;
    modal.classList.add("hidden");
    modal.classList.remove("flex");
}

/* =========================================================================
   3. INTERACTIVE [ASK_USER] QUESTION CARDS
   ========================================================================= */
function renderInteractiveQuestionsHtml(msgObj, msgIdx) {
    const cards = msgObj && Array.isArray(msgObj.interactive_questions) ? msgObj.interactive_questions : [];
    if (!cards.length) return "";
    return cards.map((card, cIdx) => {
        const cardDomId = `iqCard_${msgIdx}_${cIdx}`;
        const isAnswered = !!card.answered;
        const userAns = card.user_answers || {};
        const qList = Array.isArray(card.questions) ? card.questions : [];

        const questionsHtml = qList.map((q) => {
            const qKey = `${cardDomId}__${q.id}`;
            const savedVal = userAns[q.id];
            const opts = Array.isArray(q.options) ? q.options : [];
            const customVal = userAns[q.id + "__custom"] || "";

            let controlsHtml = "";
            if (isAnswered) {
                const disp = Array.isArray(savedVal) ? savedVal.join(", ") : (savedVal || customVal || "—");
                controlsHtml = `<div class="px-3 py-1.5 rounded-lg bg-[#a8c7fa]/10 border border-[#a8c7fa]/30 text-xs text-[#eceef1] font-medium">${_wEsc(String(disp))}</div>`;
            } else {
                if (opts.length && (q.type === "single" || q.type === "multi")) {
                    const inputType = q.type === "multi" ? "checkbox" : "radio";
                    controlsHtml += `<div class="flex flex-wrap gap-1.5">` + opts.map((opt) => `
                        <label class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#181a1f] hover:bg-[#23262e] border border-white/[0.1] text-xs text-[#eceef1] cursor-pointer transition select-none">
                            <input type="${inputType}" name="${_wEsc(qKey)}" value="${_wEsc(opt)}" class="accent-[#a8c7fa]">
                            <span>${_wEsc(opt)}</span>
                        </label>
                    `).join("") + `</div>`;
                }
                if (q.type === "text" || q.allow_custom) {
                    controlsHtml += `<input type="text" data-iq-text="${_wEsc(q.id)}" placeholder="${_wEsc(q.placeholder || (opts.length ? 'Or type custom answer...' : 'Type your answer...'))}" class="mt-2 w-full rounded-xl px-3 py-2 text-xs bg-[#121316] border border-white/10 text-white placeholder-[#6c727a] outline-none focus:border-[#a8c7fa]">`;
                }
            }

            return `
            <div class="space-y-1.5" data-iq-qid="${_wEsc(q.id)}">
                <div class="text-xs font-semibold text-[#eceef1]">${_wEsc(q.label)}</div>
                ${controlsHtml}
            </div>`;
        }).join("");

        const actionsHtml = isAnswered
            ? `<div class="text-[11px] text-emerald-400 font-medium flex items-center gap-1.5 pt-1">${card.answer_mode === "note" ? "Saved to chat notes" : "Answered & sent to model"}</div>`
            : `<div class="flex flex-wrap items-center gap-2 pt-2 border-t border-white/[0.07]">
                <button type="button" onclick="submitInteractiveQuestion('${cardDomId}', '${_wEsc(card.id)}', 'continue')" class="px-3.5 py-2 rounded-xl btn-primary text-xs font-semibold cursor-pointer">Submit &amp; Continue</button>
                <button type="button" onclick="submitInteractiveQuestion('${cardDomId}', '${_wEsc(card.id)}', 'note')" class="px-3.5 py-2 rounded-xl btn-surface text-xs font-medium cursor-pointer">Save as Note</button>
            </div>`;

        return `
        <div id="${cardDomId}" class="my-3 rounded-2xl bg-[#16181d] border border-[#a8c7fa]/25 p-4 space-y-3 shadow-lg">
            <div class="flex items-center justify-between gap-2">
                <span class="text-xs font-bold uppercase tracking-wider text-[#a8c7fa]">${_wEsc(card.title || "Interactive Question")}</span>
                <span class="px-2 py-0.5 rounded-full bg-white/[0.06] text-[10px] text-[#9aa0a6]">${isAnswered ? "Completed" : "Awaiting Selection"}</span>
            </div>
            <div class="space-y-3">${questionsHtml}</div>
            ${actionsHtml}
        </div>`;
    }).join("");
}

async function submitInteractiveQuestion(cardDomId, qcardId, mode = "continue") {
    const el = document.getElementById(cardDomId);
    const chatId = (typeof STATE !== "undefined" && STATE.activeAstChat) ? STATE.activeAstChat.id : "";
    if (!el || !chatId) return;

    const answers = {};
    const lines = [];
    el.querySelectorAll("[data-iq-qid]").forEach(row => {
        const qid = row.getAttribute("data-iq-qid");
        const qTitle = (row.querySelector("div.text-xs")?.innerText || qid).trim();
        const checked = Array.from(row.querySelectorAll("input[type='radio']:checked, input[type='checkbox']:checked")).map(x => x.value);
        const customInput = row.querySelector("[data-iq-text]");
        const customVal = customInput ? customInput.value.trim() : "";

        let combined = "";
        if (checked.length > 0 && customVal) {
            answers[qid] = [...checked, customVal];
            combined = `${checked.join(", ")} (${customVal})`;
        } else if (checked.length > 0) {
            answers[qid] = checked.length === 1 && row.querySelector("input[type='radio']") ? checked[0] : checked;
            combined = checked.join(", ");
        } else if (customVal) {
            answers[qid] = customVal;
            combined = customVal;
        }
        if (combined) {
            lines.push(`- **${qTitle}**: ${combined}`);
        }
    });

    if (!lines.length) {
        alert("Please select at least one option or enter an answer.");
        return;
    }

    const summaryText = lines.join("\n");
    const cardTitle = (el.querySelector("span.uppercase")?.innerText || "Tercihler").trim();
    try {
        const res = await fetch(`/api/assistant/chats/${chatId}/answer-question`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ question_card_id: qcardId, answers, mode, title: cardTitle, summary_text: summaryText })
        });
        const data = await res.json();
        if (res.ok && data.success && data.chat && typeof STATE !== "undefined") {
            const idx = STATE.assistant_chats.findIndex(c => c.id === data.chat.id);
            if (idx > -1) STATE.assistant_chats[idx] = data.chat;
            STATE.activeAstChat = data.chat;
            if (typeof renderAssistantMessages === "function") renderAssistantMessages();
        }
        if (mode === "continue") {
            const inp = document.getElementById("astInput");
            if (inp) {
                inp.value = `My Selections / Answers:\n${summaryText}`;
                if (typeof sendAssistantMessage === "function") sendAssistantMessage();
            }
        }
    } catch (e) {
        alert("Could not save answer: " + e.message);
    }
}

/* =========================================================================
   4. MULTI-FILE FOLDER PROJECT EXPLORER + ZIP EXPORT
   ========================================================================= */
const EXPLORER_PROJECTS_STORE = {};

function collectProjectFilesFromMarkdown(rawText) {
    if (!rawText) return [];
    const files = {};
    const re = /```([^\n]*)\n([\s\S]*?)```/g;
    let m;
    while ((m = re.exec(rawText)) !== null) {
        const hdr = (m[1] || "").trim();
        if (!hdr.includes(":")) continue;
        const colonIdx = hdr.indexOf(":");
        const lang = hdr.slice(0, colonIdx).trim().toLowerCase();
        const fname = hdr.slice(colonIdx + 1).trim();
        if (!fname || lang === "patch" || (lang === "vm" && fname === "config")) continue;
        files[fname] = (m[2] || "").replace(/\n$/, "");
    }
    return Object.entries(files).map(([path, code]) => ({ path, code }));
}

function buildFolderTreeHtml(filesArr, projKey, activePath) {
    // Group by folder hierarchy cleanly
    const sorted = [...filesArr].sort((a, b) => a.path.localeCompare(b.path));
    const seenFolders = new Set();
    const rows = [];
    for (const f of sorted) {
        const parts = f.path.split("/").filter(Boolean);
        for (let i = 0; i < parts.length - 1; i++) {
            const folderPath = parts.slice(0, i + 1).join("/");
            if (!seenFolders.has(folderPath)) {
                seenFolders.add(folderPath);
                const pad = i * 12;
                rows.push(`<div style="padding-left:${pad + 6}px" class="py-1 text-[11px] font-semibold text-[#9aa0a6] flex items-center gap-1.5 select-none"><svg class="w-3.5 h-3.5 text-[#a8c7fa] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/></svg><span class="truncate">${_wEsc(parts[i])}</span></div>`);
            }
        }
        const pad = Math.max(0, parts.length - 1) * 12;
        const fname = parts[parts.length - 1] || f.path;
        const isAct = f.path === activePath;
        const safeP = _wEsc(f.path).replace(/'/g, "\\'");
        rows.push(`<button type="button" onclick="selectExplorerFile('${projKey}', '${safeP}')" style="padding-left:${pad + 8}px" class="w-full text-left py-1.5 pr-2 rounded-lg text-[11.5px] flex items-center gap-1.5 cursor-pointer transition ${isAct ? 'bg-[#a8c7fa]/15 text-white font-semibold' : 'text-[#c4c7c5] hover:bg-white/[0.06]'}"><svg class="w-3.5 h-3.5 shrink-0 opacity-75" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/><polyline points="14 2 14 8 20 8"/></svg><span class="truncate">${_wEsc(fname)}</span></button>`);
    }
    return rows.join("");
}

function renderProjectExplorerCard(rawText, msgIdx) {
    const filesArr = collectProjectFilesFromMarkdown(rawText);
    if (!filesArr.length) return "";
    const projKey = `proj_${msgIdx}_${filesArr.length}`;
    EXPLORER_PROJECTS_STORE[projKey] = {
        files: filesArr,
        activePath: filesArr[0].path,
        projectName: "aethel_project"
    };
    const first = filesArr[0];
    const codeLines = first.code.split("\n").map((ln, idx) =>
        `<div class="code-line"><span class="code-ln">${idx + 1}</span><span class="code-txt">${_wEsc(ln)}</span></div>`
    ).join("");

    return `
    <div id="expWrap_${projKey}" class="my-3 rounded-2xl bg-[#131417] border border-white/[0.1] overflow-hidden shadow-lg">
        <div class="px-3.5 py-2.5 bg-[#191b20] border-b border-white/[0.08] flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
                <svg class="w-4 h-4 text-[#a8c7fa] shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/></svg>
                <span class="text-xs font-semibold text-white truncate">Project Files (${filesArr.length} dosya)</span>
            </div>
            <div class="flex items-center gap-1.5 shrink-0">
                <button type="button" onclick="downloadSingleExplorerFile('${projKey}')" class="px-2.5 py-1 rounded-lg btn-surface text-[11px] font-medium cursor-pointer">Download File</button>
                <button type="button" onclick="downloadProjectZip('${projKey}', this)" class="px-2.5 py-1 rounded-lg btn-primary text-[11px] font-semibold cursor-pointer">ZIP Download</button>
                <button type="button" onclick="openProjectExplorerModal('${projKey}')" class="px-2.5 py-1 rounded-lg btn-surface text-[11px] font-medium cursor-pointer">Tam Ekran</button>
            </div>
        </div>
        <div class="grid grid-cols-1 md:grid-cols-12 min-h-[210px] max-h-[360px]">
            <div id="expTree_${projKey}" class="md:col-span-4 border-b md:border-b-0 md:border-r border-white/[0.07] p-2 overflow-y-auto bg-[#15171c]">
                ${buildFolderTreeHtml(filesArr, projKey, first.path)}
            </div>
            <div class="md:col-span-8 flex flex-col min-w-0 overflow-hidden">
                <div id="expPathHdr_${projKey}" class="px-3 py-1.5 bg-[#16181d] border-b border-white/[0.06] text-[11px] font-mono text-[#a8c7fa] truncate">${_wEsc(first.path)}</div>
                <div id="expCode_${projKey}" class="flex-1 overflow-auto p-2 code-pre text-xs">${codeLines}</div>
            </div>
        </div>
    </div>`;
}

function selectExplorerFile(projKey, path) {
    const store = EXPLORER_PROJECTS_STORE[projKey];
    if (!store) return;
    const f = store.files.find(x => x.path === path);
    if (!f) return;
    store.activePath = path;

    const codeLines = f.code.split("\n").map((ln, idx) =>
        `<div class="code-line"><span class="code-ln">${idx + 1}</span><span class="code-txt">${_wEsc(ln)}</span></div>`
    ).join("");

    const treeEl = document.getElementById("expTree_" + projKey);
    const hdrEl = document.getElementById("expPathHdr_" + projKey);
    const codeEl = document.getElementById("expCode_" + projKey);
    if (treeEl) treeEl.innerHTML = buildFolderTreeHtml(store.files, projKey, path);
    if (hdrEl) hdrEl.innerText = path;
    if (codeEl) codeEl.innerHTML = codeLines;

    const modTree = document.getElementById("modalExpTree");
    const modHdr = document.getElementById("modalExpPath");
    const modCode = document.getElementById("modalExpCode");
    if (document.getElementById("projectExplorerModal") && !document.getElementById("projectExplorerModal").classList.contains("hidden")) {
        if (modTree) modTree.innerHTML = buildFolderTreeHtml(store.files, projKey, path);
        if (modHdr) modHdr.innerText = path;
        if (modCode) modCode.innerHTML = codeLines;
    }
}

function downloadSingleExplorerFile(projKey) {
    const store = EXPLORER_PROJECTS_STORE[projKey];
    if (!store) return;
    const f = store.files.find(x => x.path === store.activePath) || store.files[0];
    if (!f) return;
    const fname = f.path.split("/").pop() || "file.txt";
    const blob = new Blob([f.code], { type: "text/plain;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = fname;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 200);
}

async function downloadProjectZip(projKey, btnEl) {
    const store = EXPLORER_PROJECTS_STORE[projKey];
    if (!store || !store.files.length) return;
    const filesMap = {};
    store.files.forEach(f => { filesMap[f.path] = f.code; });
    const prev = btnEl ? btnEl.innerText : "";
    if (btnEl) { btnEl.disabled = true; btnEl.innerText = "Preparing..."; }
    try {
        const res = await fetch("/api/assistant/export-zip", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ project_name: store.projectName || "aethel_project", files: filesMap })
        });
        if (!res.ok) {
            const errD = await res.json().catch(() => ({}));
            return alert(errD.error || "Could not create ZIP.");
        }
        const blob = await res.blob();
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `${store.projectName || "aethel_project"}.zip`;
        document.body.appendChild(a);
        a.click();
        setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 300);
    } catch (e) {
        alert("Download error: " + e.message);
    } finally {
        if (btnEl) { btnEl.disabled = false; btnEl.innerText = prev; }
    }
}

function openProjectExplorerModal(projKey) {
    const store = EXPLORER_PROJECTS_STORE[projKey];
    const modal = document.getElementById("projectExplorerModal");
    if (!store || !modal) return;
    modal.dataset.activeProjKey = projKey;
    const f = store.files.find(x => x.path === store.activePath) || store.files[0];
    document.getElementById("modalExpTree").innerHTML = buildFolderTreeHtml(store.files, projKey, f.path);
    document.getElementById("modalExpPath").innerText = f.path;
    document.getElementById("modalExpCode").innerHTML = f.code.split("\n").map((ln, idx) =>
        `<div class="code-line"><span class="code-ln">${idx + 1}</span><span class="code-txt">${_wEsc(ln)}</span></div>`
    ).join("");
    document.getElementById("modalExpZipBtn").onclick = () => downloadProjectZip(projKey, document.getElementById("modalExpZipBtn"));
    document.getElementById("modalExpDlBtn").onclick = () => downloadSingleExplorerFile(projKey);
    modal.classList.remove("hidden");
    modal.classList.add("flex");
}

function closeProjectExplorerModal() {
    const modal = document.getElementById("projectExplorerModal");
    if (!modal) return;
    modal.classList.add("hidden");
    modal.classList.remove("flex");
}

/* =========================================================================
   5. SUBSCRIPTION & HIDDEN % QUOTA MODAL + EXTERNAL BANK CHECKOUT
   ========================================================================= */
let _BILLING_POLL_TIMER = null;

async function openSubscriptionModal() {
    const modal = document.getElementById("subscriptionModal");
    if (!modal) return;
    modal.classList.remove("hidden");
    modal.classList.add("flex");

    const statusEl = document.getElementById("subCheckoutStatusBanner");
    if (statusEl) statusEl.classList.add("hidden");

    try {
        const res = await fetch("/api/billing/status?t=" + Date.now(), { cache: "no-store" });
        const data = await res.json();
        if (res.ok && data.success) {
            if (typeof STATE !== "undefined") {
                STATE.quota = data.quota;
                STATE.subscription_plans = data.plans;
                if (typeof renderHeader === "function") renderHeader();
            }
            renderSubscriptionModalContent(data.quota, data.plans, data.bank_configured);
        }
    } catch (e) {}
}

function closeSubscriptionModal() {
    if (_BILLING_POLL_TIMER) {
        clearInterval(_BILLING_POLL_TIMER);
        _BILLING_POLL_TIMER = null;
    }
    const modal = document.getElementById("subscriptionModal");
    if (!modal) return;
    modal.classList.add("hidden");
    modal.classList.remove("flex");
}

function renderSubscriptionModalContent(quota, plans, bankConfigured) {
    const q = quota || {};
    const isAdmin = !!q.is_admin;
    const remPct = isAdmin ? 100 : Math.max(0, Math.min(100, Number(q.remaining_percent ?? 100)));
    const usedPct = isAdmin ? 0 : Math.max(0, Math.min(100, Number(q.used_percent ?? 0)));
    const dPct = isAdmin ? 100 : Math.max(0, Math.min(100, Number(q.daily_remaining_percent ?? remPct)));
    const wPct = isAdmin ? 100 : Math.max(0, Math.min(100, Number(q.weekly_remaining_percent ?? remPct)));

    document.getElementById("subCurrentPlanName").innerText = q.plan_name || "Aethel Free";
    document.getElementById("subRemainingPctLabel").innerText = isAdmin
        ? "Admin (Unlimited)"
        : `Daily Remaining: %${dPct.toFixed(1)} · Weekly Remaining: %${wPct.toFixed(1)}` + (q.weekly_exhausted ? " (Weekly limit reached — daily quota will not renew until weekly reset)" : "");
    const bar = document.getElementById("subQuotaBarFill");
    if (bar) {
        bar.style.width = `${usedPct}%`;
        bar.className = `h-full rounded-full transition-all duration-500 ${usedPct > 85 ? 'bg-rose-400' : (usedPct > 60 ? 'bg-amber-400' : 'bg-emerald-400')}`;
    }
    const renewEl = document.getElementById("subRenewLabel");
    if (renewEl) {
        const dRes = q.daily_reset_at ? `Daily Reset: ${String(q.daily_reset_at).slice(0, 10)}` : "";
        const wRes = q.weekly_reset_at ? `Weekly Reset: ${String(q.weekly_reset_at).slice(0, 10)}` : "";
        renewEl.innerText = [dRes, wRes].filter(Boolean).join(" · ");
    }

    const listEl = document.getElementById("subPlansGrid");
    if (!listEl) return;
    const planList = Array.isArray(plans) ? plans : [];
    listEl.innerHTML = planList.map(p => {
        const isCurrent = p.id === q.plan_id;
        const priceTxt = Number(p.price || 0) === 0 ? "Free" : `${Number(p.price).toLocaleString()} ${_wEsc(p.currency || "TRY")} / ay`;
        const hlHtml = (p.highlights || []).map(h => `<li class="flex items-start gap-1.5 text-[11.5px] text-[#c4c7c5]"><span class="text-emerald-400 shrink-0 mt-0.5"><svg class="w-3 h-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"><polyline points="20 6 9 17 4 12"/></svg></span><span>${_wEsc(h)}</span></li>`).join("");
        const actionBtn = isCurrent
            ? `<button type="button" disabled class="w-full py-2.5 rounded-xl bg-white/[0.08] text-[#9aa0a6] text-xs font-semibold">Current Plan</button>`
            : (Number(p.price || 0) === 0
                ? `<button type="button" disabled class="w-full py-2.5 rounded-xl btn-surface text-xs opacity-60">Base Plan</button>`
                : `<button type="button" onclick="startBankCheckout('${_wEsc(p.id)}', this)" class="w-full py-2.5 rounded-xl btn-primary text-xs font-semibold cursor-pointer">${bankConfigured ? "Upgrade via Bank" : "Start Checkout"}</button>`);

        return `
        <div class="p-4 rounded-2xl border flex flex-col justify-between gap-4 ${isCurrent ? 'bg-[#a8c7fa]/10 border-[#a8c7fa]/50' : 'bg-[#15171c] border-white/[0.08]'}">
            <div class="space-y-2.5">
                <div class="flex items-center justify-between gap-2">
                    <span class="font-bold text-sm text-white">${_wEsc(p.name)}</span>
                    ${p.badge ? `<span class="px-2 py-0.5 rounded-full bg-white/[0.08] text-[10px] font-semibold text-[#a8c7fa]">${_wEsc(p.badge)}</span>` : ""}
                </div>
                <div class="text-lg font-bold text-white tabular-nums">${priceTxt}</div>
                <ul class="space-y-1.5">${hlHtml}</ul>
            </div>
            ${actionBtn}
        </div>`;
    }).join("");
}

async function startBankCheckout(planId, btnEl) {
    const prev = btnEl ? btnEl.innerText : "";
    if (btnEl) { btnEl.disabled = true; btnEl.innerText = "Preparing..."; }
    try {
        const res = await fetch("/api/billing/checkout-intent", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ plan_id: planId, return_url: window.location.origin + "/" })
        });
        const data = await res.json();
        if (!res.ok || !data.success || !data.intent) {
            return alert(data.error || "Could not start checkout session.");
        }
        const intent = data.intent;
        const banner = document.getElementById("subCheckoutStatusBanner");
        if (intent.checkout_url) {
            window.open(intent.checkout_url, "_blank", "noopener,noreferrer");
            if (banner) {
                banner.innerHTML = `<div class="text-xs text-[#a8c7fa]">Bank checkout opened (Oturum: <code>${_wEsc(intent.session_id)}</code>). Your plan will activate automatically once payment is confirmed.</div>`;
                banner.classList.remove("hidden");
            }
            if (_BILLING_POLL_TIMER) clearInterval(_BILLING_POLL_TIMER);
            _BILLING_POLL_TIMER = setInterval(async () => {
                try {
                    const pr = await fetch(`/api/billing/checkout-status/${intent.session_id}`);
                    const pd = await pr.json();
                    if (pd.success && pd.status === "completed") {
                        clearInterval(_BILLING_POLL_TIMER);
                        _BILLING_POLL_TIMER = null;
                        if (typeof STATE !== "undefined") STATE.quota = pd.quota;
                        if (typeof renderHeader === "function") renderHeader();
                        openSubscriptionModal();
                    } else if (pd.success && (pd.status === "failed" || pd.status === "canceled" || pd.status === "expired")) {
                        clearInterval(_BILLING_POLL_TIMER);
                        _BILLING_POLL_TIMER = null;
                        if (banner) {
                            const reasonTxt = pd.failure_reason ? ` (${_wEsc(pd.failure_reason)})` : "";
                            const label = pd.status === "canceled" ? "Ödeme iptal edildi." : (pd.status === "expired" ? "Ödeme oturumu zaman aşımına uğradı." : "Ödeme başarısız oldu.");
                            banner.innerHTML = `<div class="text-xs text-rose-300">${label}${reasonTxt}</div>`;
                            banner.classList.remove("hidden");
                        }
                    }
                } catch (_) {}
            }, 3000);
        } else if (banner) {
            banner.innerHTML = `<div class="text-xs text-amber-300">Checkout intent created (<code>${_wEsc(intent.session_id)}</code>). Once an external Bank URL is connected in the Admin Panel, users will be redirected to the bank checkout page.</div>`;
            banner.classList.remove("hidden");
        }
    } catch (e) {
        alert("Connection error: " + e.message);
    } finally {
        if (btnEl) { btnEl.disabled = false; btnEl.innerText = prev; }
    }
}

/* =========================================================================
   6. CAPABILITY-ADAPTIVE AUDIO & MUSIC STUDIO + MIC STT + IN-CHAT TTS
   ========================================================================= */
let AUDIO_STUDIO_MODE = "tts";
let _AST_MIC_RECORDER = null;
let _AST_MIC_CHUNKS = [];
let _AST_MIC_STREAM = null;

function initAudioStudio() {
    switchAudioStudioMode(AUDIO_STUDIO_MODE || "tts");
    renderAudioGallery();
}

function switchAudioStudioMode(mode) {
    AUDIO_STUDIO_MODE = mode;
    ["tts", "clone", "music", "changer"].forEach(m => {
        const b = document.getElementById("audSubBtn_" + m);
        const p = document.getElementById("audPanel_" + m);
        if (b) b.className = `px-3.5 py-2 rounded-xl text-xs font-semibold transition cursor-pointer ${m === mode ? 'bg-[#a8c7fa] text-[#0b0d11]' : 'btn-surface text-[#c4c7c5]'}`;
        if (p) p.classList.toggle("hidden", m !== mode);
    });
    populateAudioModelSelects();
    renderAudioStudioControls();
}

function populateAudioModelSelects() {
    const models = (typeof STATE !== "undefined" && Array.isArray(STATE.models)) ? STATE.models.filter(m => m.active) : [];
    const ttsList = models.filter(m => m.type === "tts");
    const cloneList = ttsList.filter(m => m.capabilities && m.capabilities.voice_cloning);
    const musList = models.filter(m => m.type === "music" && !(m.capabilities && m.capabilities.voice_changer));
    const vcList = models.filter(m => m.type === "music" && m.capabilities && m.capabilities.voice_changer);
    const asrList = models.filter(m => m.type === "asr");

    const fill = (id, list, fbLabel) => {
        const el = document.getElementById(id);
        if (!el) return;
        const prev = el.value;
        el.innerHTML = list.length
            ? list.map(m => `<option value="${_wEsc(m.id)}">${_wEsc(m.name)}</option>`).join("")
            : `<option value="">${_wEsc(fbLabel)}</option>`;
        if (prev && list.some(x => x.id === prev)) el.value = prev;
        if (typeof upgradeAllNativeSelects === "function") upgradeAllNativeSelects(el.parentElement || document);
        syncOptionPickerButton(el);
    };

    fill("audTtsModelSelect", ttsList, "Default TTS (Voice Lite)");
    fill("audCloneModelSelect", cloneList.length ? cloneList : ttsList, "Default Clone HD");
    fill("audMusicModelSelect", musList, "Default Music (Beat Studio)");
    fill("audVcModelSelect", vcList, "Default Voice Changer");
    fill("audAsrModelSelect", asrList, "Default STT (Whisper)");
    renderClonedVoicesList();
}

function renderAudioStudioControls() {
    const models = (typeof STATE !== "undefined" && Array.isArray(STATE.models)) ? STATE.models : [];

    // 1. TTS dynamic capabilities (voices, formats, speed, cloned voices)
    const ttsId = document.getElementById("audTtsModelSelect")?.value;
    const ttsM = models.find(x => x.id === ttsId) || { capabilities: { voices: ["af_sky", "af_bella", "am_adam", "am_michael"], supported_formats: ["mp3", "wav", "opus"], voice_cloning: false } };
    const tCaps = ttsM.capabilities || {};
    const voiceSel = document.getElementById("audTtsVoiceSelect");
    if (voiceSel) {
        const cloned = (typeof STATE !== "undefined" && Array.isArray(STATE.cloned_voices)) ? STATE.cloned_voices : [];
        const baseVoices = Array.isArray(tCaps.voices) && tCaps.voices.length ? tCaps.voices : ["af_sky", "af_bella", "am_adam", "am_michael"];
        let html = "";
        if (tCaps.voice_cloning && cloned.length) {
            html += cloned.map(cv => `<option value="${_wEsc(cv.id)}">[Klon] ${_wEsc(cv.name || cv.id)}</option>`).join("");
        }
        html += baseVoices.map(v => `<option value="${_wEsc(v)}">${_wEsc(v)}</option>`).join("");
        voiceSel.innerHTML = html;
        syncOptionPickerButton(voiceSel);
    }
    const fmtSel = document.getElementById("audTtsFormatSelect");
    if (fmtSel) {
        const fmts = Array.isArray(tCaps.supported_formats) && tCaps.supported_formats.length ? tCaps.supported_formats : ["mp3", "wav", "opus"];
        fmtSel.innerHTML = fmts.map(f => `<option value="${_wEsc(f)}">${_wEsc(f.toUpperCase())}</option>`).join("");
        if (tCaps.default_format && fmts.includes(tCaps.default_format)) fmtSel.value = tCaps.default_format;
        syncOptionPickerButton(fmtSel);
    }
    const cloneHint = document.getElementById("audTtsCloneBadge");
    if (cloneHint) cloneHint.classList.toggle("hidden", !tCaps.voice_cloning);

    // 2. Music / SFX dynamic capabilities
    const musId = document.getElementById("audMusicModelSelect")?.value;
    const musM = models.find(x => x.id === musId) || { capabilities: { duration_options: [60, 90, 120, 150, 180], supports_force_instrumental: true } };
    const mCaps = musM.capabilities || {};
    const durSel = document.getElementById("audMusicDurationSelect");
    if (durSel) {
        let durs = Array.isArray(mCaps.duration_options) && mCaps.duration_options.length ? mCaps.duration_options : null;
        if (!durs) {
            const minD = parseInt(mCaps.min_duration || (mCaps.is_sfx ? 2 : 15), 10);
            const maxD = parseInt(mCaps.max_duration || (mCaps.is_sfx ? 22 : 120), 10);
            durs = mCaps.is_sfx ? [minD, 5, 10, 15, maxD].filter((v, i, a) => v >= minD && v <= maxD && a.indexOf(v) === i) : [30, 60, 90, 120].filter(v => v >= minD && v <= maxD);
            if (!durs.length) durs = [minD];
        }
        durSel.innerHTML = durs.map(d => `<option value="${d}">${d} saniye</option>`).join("");
        syncOptionPickerButton(durSel);
    }
    const instWrap = document.getElementById("audMusicInstrumentalWrap");
    if (instWrap) instWrap.classList.toggle("hidden", !mCaps.supports_force_instrumental);
    const lyrWrap = document.getElementById("audMusicLyricsWrap");
    if (lyrWrap) lyrWrap.classList.toggle("hidden", !!mCaps.is_sfx);
}

function renderClonedVoicesList() {
    const box = document.getElementById("audClonedVoicesList");
    if (!box) return;
    const list = (typeof STATE !== "undefined" && Array.isArray(STATE.cloned_voices)) ? STATE.cloned_voices : [];
    if (!list.length) {
        box.innerHTML = `<div class="text-xs text-[#6c727a]">No cloned voices yet.</div>`;
        return;
    }
    box.innerHTML = list.map(cv => `
        <div class="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-[#131417] border border-white/[0.08] text-xs">
            <div class="min-w-0">
                <div class="font-semibold text-white truncate">${_wEsc(cv.name || cv.id)}</div>
                <div class="text-[10.5px] text-[#9aa0a6] font-mono truncate">${_wEsc(cv.id)}</div>
            </div>
            <button type="button" onclick="deleteClonedVoice('${_wEsc(cv.id)}')" class="icon-btn icon-btn-danger w-7 h-7 shrink-0" title="Delete">✕</button>
        </div>
    `).join("");
}

function renderAudioGallery() {
    const box = document.getElementById("audGalleryGrid");
    if (!box || typeof STATE === "undefined") return;
    const audios = (STATE.media || []).filter(m => m.type === "audio");
    if (!audios.length) {
        box.innerHTML = `<div class="text-xs text-[#6c727a]">No generated audio or music yet.</div>`;
        return;
    }
    box.innerHTML = audios.slice(0, 24).map(m => {
        const src = (typeof stripQueryParams === "function") ? stripQueryParams(m.file_path) : m.file_path;
        return `
        <div class="p-3.5 rounded-2xl bg-[#16181d] border border-white/[0.08] space-y-2.5">
            <div class="flex items-center justify-between gap-2">
                <span class="text-xs font-semibold text-white truncate">${_wEsc(m.prompt || m.mode || "Ses")}</span>
                <span class="px-2 py-0.5 rounded-full bg-white/[0.06] text-[10px] text-[#a8c7fa] uppercase shrink-0">${_wEsc(m.mode || "audio")}</span>
            </div>
            <audio controls src="${_wEsc(src)}" class="w-full h-9"></audio>
            <div class="flex items-center justify-between text-[10.5px] text-[#9aa0a6]">
                <span class="truncate">${_wEsc(m.model || "")}</span>
                <a href="${_wEsc(src)}" download class="text-[#a8c7fa] hover:underline shrink-0">Download</a>
            </div>
        </div>`;
    }).join("");
}

async function runAudioTts() {
    const text = (document.getElementById("audTtsText")?.value || "").trim();
    if (!text) return alert("Enter text to speak.");
    const btn = document.getElementById("audTtsRunBtn");
    const prev = btn ? btn.innerText : "";
    if (btn) { btn.disabled = true; btn.innerText = "Generating..."; }
    try {
        const res = await fetch("/api/audio/speech", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                model_id: document.getElementById("audTtsModelSelect")?.value || "",
                voice: document.getElementById("audTtsVoiceSelect")?.value || "",
                response_format: document.getElementById("audTtsFormatSelect")?.value || "mp3",
                speed: parseFloat(document.getElementById("audTtsSpeed")?.value || "1.0"),
                text
            })
        });
        const data = await res.json();
        if (!res.ok || !data.success) return alert(data.error || "Could not generate speech.");
        if (data.media && typeof STATE !== "undefined") STATE.media.unshift(data.media);
        if (data.quota && typeof STATE !== "undefined") { STATE.quota = data.quota; if (typeof renderHeader === "function") renderHeader(); }
        renderAudioGallery();
    } catch (e) {
        alert("Hata: " + e.message);
    } finally {
        if (btn) { btn.disabled = false; btn.innerText = prev; }
    }
}

async function runVoiceClone() {
    const fileInp = document.getElementById("audCloneFile");
    const nameInp = document.getElementById("audCloneName");
    if (!fileInp || !fileInp.files || !fileInp.files[0]) return alert("Please select a reference audio file.");
    const btn = document.getElementById("audCloneRunBtn");
    const prev = btn ? btn.innerText : "";
    if (btn) { btn.disabled = true; btn.innerText = "Cloning..."; }
    try {
        const fd = new FormData();
        fd.append("file", fileInp.files[0]);
        fd.append("name", (nameInp?.value || fileInp.files[0].name).trim());
        fd.append("model_id", document.getElementById("audCloneModelSelect")?.value || "");
        const res = await fetch("/api/audio/voices/clone", { method: "POST", body: fd });
        const data = await res.json();
        if (!res.ok || !data.success) return alert(data.error || "Could not clone voice.");
        if (typeof STATE !== "undefined") STATE.cloned_voices = data.cloned_voices || [];
        fileInp.value = "";
        if (nameInp) nameInp.value = "";
        renderClonedVoicesList();
        renderAudioStudioControls();
        alert("Voice cloned! You can now use it in TTS.");
    } catch (e) {
        alert("Hata: " + e.message);
    } finally {
        if (btn) { btn.disabled = false; btn.innerText = prev; }
    }
}

async function deleteClonedVoice(vid) {
    if (!confirm("Remove this cloned voice from your list?")) return;
    try {
        const res = await fetch(`/api/audio/voices/cloned/${encodeURIComponent(vid)}`, { method: "DELETE" });
        const data = await res.json();
        if (res.ok && data.success && typeof STATE !== "undefined") {
            STATE.cloned_voices = data.cloned_voices || [];
            renderClonedVoicesList();
            renderAudioStudioControls();
        }
    } catch (_) {}
}

async function runAudioMusic() {
    const prompt = (document.getElementById("audMusicPrompt")?.value || "").trim();
    if (!prompt) return alert("Describe the music or sound effect.");
    const btn = document.getElementById("audMusicRunBtn");
    const prev = btn ? btn.innerText : "";
    if (btn) { btn.disabled = true; btn.innerText = "Besteleniyor..."; }
    try {
        const res = await fetch("/api/audio/music", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                model_id: document.getElementById("audMusicModelSelect")?.value || "",
                prompt,
                duration_seconds: parseInt(document.getElementById("audMusicDurationSelect")?.value || "60", 10),
                force_instrumental: Boolean(document.getElementById("audMusicInstrumental")?.checked),
                lyrics: (document.getElementById("audMusicLyrics")?.value || "").trim()
            })
        });
        const data = await res.json();
        if (!res.ok || !data.success) return alert(data.error || "Could not generate music.");
        if (data.media && typeof STATE !== "undefined") STATE.media.unshift(data.media);
        if (data.quota && typeof STATE !== "undefined") { STATE.quota = data.quota; if (typeof renderHeader === "function") renderHeader(); }
        renderAudioGallery();
    } catch (e) {
        alert("Hata: " + e.message);
    } finally {
        if (btn) { btn.disabled = false; btn.innerText = prev; }
    }
}

async function runVoiceChanger() {
    const fileInp = document.getElementById("audVcFile");
    if (!fileInp || !fileInp.files || !fileInp.files[0]) return alert("Select an audio file.");
    const btn = document.getElementById("audVcRunBtn");
    const prev = btn ? btn.innerText : "";
    if (btn) { btn.disabled = true; btn.innerText = "Converting..."; }
    try {
        const fd = new FormData();
        fd.append("file", fileInp.files[0]);
        fd.append("model_id", document.getElementById("audVcModelSelect")?.value || "");
        fd.append("voice", (document.getElementById("audVcTargetVoice")?.value || "Rachel").trim());
        fd.append("remove_background_noise", document.getElementById("audVcNoise")?.checked ? "true" : "false");
        const res = await fetch("/api/audio/voice-change", { method: "POST", body: fd });
        const data = await res.json();
        if (!res.ok || !data.success) return alert(data.error || "Could not convert audio.");
        if (data.media && typeof STATE !== "undefined") STATE.media.unshift(data.media);
        if (data.quota && typeof STATE !== "undefined") { STATE.quota = data.quota; if (typeof renderHeader === "function") renderHeader(); }
        renderAudioGallery();
    } catch (e) {
        alert("Hata: " + e.message);
    } finally {
        if (btn) { btn.disabled = false; btn.innerText = prev; }
    }
}

async function runAudioTranscribe() {
    const fileInp = document.getElementById("audAsrFile");
    if (!fileInp || !fileInp.files || !fileInp.files[0]) return alert("Select an audio file to transcribe.");
    const btn = document.getElementById("audAsrRunBtn");
    const outBox = document.getElementById("audAsrResultBox");
    const prev = btn ? btn.innerText : "";
    if (btn) { btn.disabled = true; btn.innerText = "Transcribing..."; }
    try {
        const fd = new FormData();
        fd.append("file", fileInp.files[0]);
        fd.append("model_id", document.getElementById("audAsrModelSelect")?.value || "");
        fd.append("timestamps", document.getElementById("audAsrTimestamps")?.checked ? "true" : "false");
        const res = await fetch("/api/audio/transcribe", { method: "POST", body: fd });
        const data = await res.json();
        if (!res.ok || !data.success) return alert(data.error || "Could not transcribe audio.");
        if (outBox) {
            outBox.value = data.text || "";
            outBox.classList.remove("hidden");
        }
        if (data.quota && typeof STATE !== "undefined") { STATE.quota = data.quota; if (typeof renderHeader === "function") renderHeader(); }
    } catch (e) {
        alert("Hata: " + e.message);
    } finally {
        if (btn) { btn.disabled = false; btn.innerText = prev; }
    }
}

/* Assistant Composer Microphone STT + Message TTS */
async function toggleAstMicInput() {
    const btn = document.getElementById("astMicBtn");
    const inp = document.getElementById("astInput");
    if (!btn || !inp) return;

    if (_AST_MIC_RECORDER && _AST_MIC_RECORDER.state === "recording") {
        _AST_MIC_RECORDER.stop();
        return;
    }

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        // Fallback Web Speech API if MediaRecorder missing
        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SR) return alert("Your browser does not support microphone dictation.");
        const rec = new SR();
        rec.lang = "tr-TR";
        btn.classList.add("text-rose-400", "animate-pulse");
        rec.onresult = (ev) => {
            const tr = ev.results[0][0].transcript;
            inp.value = (inp.value ? inp.value + " " : "") + tr;
            inp.dispatchEvent(new Event("input"));
        };
        rec.onend = () => btn.classList.remove("text-rose-400", "animate-pulse");
        rec.start();
        return;
    }

    try {
        _AST_MIC_STREAM = await navigator.mediaDevices.getUserMedia({ audio: true });
        _AST_MIC_CHUNKS = [];
        _AST_MIC_RECORDER = new MediaRecorder(_AST_MIC_STREAM);
        _AST_MIC_RECORDER.ondataavailable = e => { if (e.data && e.data.size > 0) _AST_MIC_CHUNKS.push(e.data); };
        _AST_MIC_RECORDER.onstop = async () => {
            btn.classList.remove("text-rose-400", "animate-pulse");
            if (_AST_MIC_STREAM) _AST_MIC_STREAM.getTracks().forEach(t => t.stop());
            const blob = new Blob(_AST_MIC_CHUNKS, { type: "audio/webm" });
            if (blob.size < 200) return;
            const origTitle = btn.title;
            btn.title = "Listening...";
            try {
                const fd = new FormData();
                fd.append("file", blob, "mic.webm");
                const res = await fetch("/api/audio/transcribe", { method: "POST", body: fd });
                const data = await res.json();
                if (res.ok && data.success && data.text) {
                    inp.value = (inp.value ? inp.value + " " : "") + data.text;
                    inp.dispatchEvent(new Event("input"));
                    inp.focus();
                } else if (data.error) {
                    alert(data.error);
                }
                if (data.quota && typeof STATE !== "undefined") { STATE.quota = data.quota; if (typeof renderHeader === "function") renderHeader(); }
            } catch (e) {
                alert("Speech recognition error: " + e.message);
            } finally {
                btn.title = origTitle;
            }
        };
        _AST_MIC_RECORDER.start();
        btn.classList.add("text-rose-400", "animate-pulse");
    } catch (e) {
        alert("Microphone permission denied: " + e.message);
    }
}

async function speakAssistantMessage(msgIdx, btnEl) {
    const chat = typeof STATE !== "undefined" ? STATE.activeAstChat : null;
    if (!chat || !chat.messages || !chat.messages[msgIdx]) return;
    const raw = (typeof stripAstInternalTags === "function" ? stripAstInternalTags(chat.messages[msgIdx].content || "", false) : (chat.messages[msgIdx].content || ""));
    const clean = raw.replace(/```[\s\S]*?```/g, " (code block) ").trim();
    if (!clean) return;

    const orig = btnEl ? btnEl.innerHTML : "";
    if (btnEl) { btnEl.disabled = true; btnEl.innerHTML = `<span class="text-[10px]">...</span>`; }
    try {
        const res = await fetch("/api/audio/speech", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ text: clean.slice(0, 3800) })
        });
        const data = await res.json();
        if (!res.ok || !data.success || !data.audio) {
            return alert(data.error || "Seslendirilemedi.");
        }
        if (data.quota && typeof STATE !== "undefined") { STATE.quota = data.quota; if (typeof renderHeader === "function") renderHeader(); }
        const aud = new Audio(data.audio.media_url);
        aud.play().catch(() => {});
    } catch (e) {
        alert("Audio error: " + e.message);
    } finally {
        if (btnEl) { btnEl.disabled = false; btnEl.innerHTML = orig; }
    }
}

function exportActiveAstChat() {
    const chat = typeof STATE !== "undefined" ? STATE.activeAstChat : null;
    if (!chat || !chat.messages || !chat.messages.length) return alert("No messages to export.");
    const lines = [`# ${chat.title || "Aethel Chat"}\n`];
    chat.messages.forEach(m => {
        lines.push(`## ${m.role === "user" ? "User" : "Aethel Assistant"}\n${m.content || ""}\n`);
    });
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${(chat.title || "aethel_chat").replace(/[^a-zA-Z0-9_-]+/g, "_")}.md`;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 200);
}

window.upgradeAllNativeSelects = upgradeAllNativeSelects;
window.syncOptionPickerButton = syncOptionPickerButton;
window.openOptionPicker = openOptionPicker;
window.closeOptionPicker = closeOptionPicker;
window.openReasoningPicker = openReasoningPicker;
window.closeReasoningPicker = closeReasoningPicker;
window.setReasoningLevel = setReasoningLevel;
window.syncReasoningButton = syncReasoningButton;
window.getReasoningLevelMeta = getReasoningLevelMeta;
window.renderInteractiveQuestionsHtml = renderInteractiveQuestionsHtml;
window.submitInteractiveQuestion = submitInteractiveQuestion;
window.renderProjectExplorerCard = renderProjectExplorerCard;
window.openProjectExplorerModal = openProjectExplorerModal;
window.closeProjectExplorerModal = closeProjectExplorerModal;
window.selectExplorerFile = selectExplorerFile;
window.downloadSingleExplorerFile = downloadSingleExplorerFile;
window.downloadProjectZip = downloadProjectZip;
window.openSubscriptionModal = openSubscriptionModal;
window.closeSubscriptionModal = closeSubscriptionModal;
window.startBankCheckout = startBankCheckout;
window.initAudioStudio = initAudioStudio;
window.switchAudioStudioMode = switchAudioStudioMode;
window.renderAudioStudioControls = renderAudioStudioControls;
window.runAudioTts = runAudioTts;
window.runVoiceClone = runVoiceClone;
window.deleteClonedVoice = deleteClonedVoice;
window.runAudioMusic = runAudioMusic;
window.runVoiceChanger = runVoiceChanger;
window.runAudioTranscribe = runAudioTranscribe;
window.toggleAstMicInput = toggleAstMicInput;
window.speakAssistantMessage = speakAssistantMessage;
window.exportActiveAstChat = exportActiveAstChat;

document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
        closeOptionPicker();
        closeReasoningPicker();
        closeSubscriptionModal();
        closeProjectExplorerModal();
    }
});

document.addEventListener("DOMContentLoaded", () => {
    try {
        const params = new URLSearchParams(window.location.search);
        const chkStatus = params.get("checkout_status");
        const chkSession = params.get("session_id") || "";
        if (!chkStatus) return;

        params.delete("checkout_status");
        params.delete("session_id");
        params.delete("plan_id");
        const cleanQuery = params.toString();
        const cleanUrl = window.location.pathname + (cleanQuery ? `?${cleanQuery}` : "") + window.location.hash;
        window.history.replaceState({}, document.title, cleanUrl);

        setTimeout(async () => {
            if (typeof openSubscriptionModal !== "function") return;
            await openSubscriptionModal();
            const banner = document.getElementById("subCheckoutStatusBanner");
            if (!banner) return;
            if (chkStatus === "success") {
                banner.innerHTML = `<div class="text-xs text-emerald-300">Ödeme tamamlandı${chkSession ? ` (Oturum: <code>${_wEsc(chkSession)}</code>)` : ""}. Abonelik paketiniz güncellendi.</div>`;
            } else if (chkStatus === "canceled") {
                banner.innerHTML = `<div class="text-xs text-amber-300">Ödeme işlemi kullanıcı tarafından iptal edildi${chkSession ? ` (Oturum: <code>${_wEsc(chkSession)}</code>)` : ""}.</div>`;
            } else {
                banner.innerHTML = `<div class="text-xs text-rose-300">Ödeme tamamlanamadı${chkSession ? ` (Oturum: <code>${_wEsc(chkSession)}</code>)` : ""}.</div>`;
            }
            banner.classList.remove("hidden");
        }, 400);
    } catch (_) {}
});
