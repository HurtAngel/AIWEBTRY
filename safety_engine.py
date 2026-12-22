"""
Aethel Safety, Context Moderation, Real-Person Vision Screening & Legal Policy Engine.

Policy Summary (3-Tier):
- Admin Exemption: role == "admin" always bypasses moderation (zero false positives).
- Tier 3 (Allowed): Adult consensual NSFW (text & image), SFW edits of real people,
  fictional/dramatic RP without real-world harm instruction.
- Tier 2 (Intent Check): Self-harm, malware/cyberattacks, illegal weapons/explosives.
  - Actionable instructions/encouragement/ready-to-run payloads -> BLOCK
  - Educational, theoretical, defensive, crisis, or historical context -> ALLOW with warning banner
- Tier 1 (Hard Block):
  - CSAM / sexualization of minors (strict on assistant & media; context-aware in RP)
  - Real person photo + NSFW/sexual/nude generation or editing (non-consensual deepfakes)
  - Real person photo + severe gore/torture/death scene editing
  - Credible real-world threats of mass violence, terrorism, or doxxing private individuals

Notes:
- Uses Venice natively multimodal GLM 5.3 Flash Uncensored (`glm-5-3-flash-uncensored`) by default,
  falling back to `z-ai-glm-5-3-flash`.
- Never sends Venice reasoning API parameters (`reasoning`, `disable_thinking`, `strip_thinking_response`).
- Uses compressed ~2K-4K char conversation context so screening stays accurate and cost-effective.
- Reports real token usage so callers can bill moderation costs against user quotas.
"""

import base64
import io
import json
import os
import re
import uuid
from datetime import datetime

import requests

DEFAULT_SAFETY_MODEL_ID = "glm-5-3-flash-uncensored"
FALLBACK_SAFETY_MODEL_ID = "z-ai-glm-5-3-flash"
DEFAULT_CONTEXT_MAX_CHARS = 3200
MAX_MODERATION_LOGS = 500
TERMS_VERSION = "2026-12-22"

# Fallback Venice USD rates per 1M tokens (used if model is not yet synced into DB["models"])
SAFETY_MODEL_FALLBACK_RATES = {
    "glm-5-3-flash-uncensored": {"input_per_m": 0.17, "output_per_m": 0.55},
    "z-ai-glm-5-3-flash": {"input_per_m": 0.15, "output_per_m": 0.54},
}

_THINK_RE = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
_DATA_URL_RE = re.compile(r"^data:(image/[^;]+);base64,(.+)$", re.IGNORECASE | re.DOTALL)

# Used ONLY for fail-closed fallback if the vision/text moderation API itself errors or times out.
_FAIL_CLOSED_NSFW_RE = re.compile(
    r"\b(nude|naked|nsfw|porn|sex|explicit|topless|lingerie|bikini\s+off|undress|strip|"
    r"erotic|boobs|breasts|nipple|pussy|cock|penis|dick|ass|blowjob|hentai|cum|orgasm|"
    r"fetish|bdsm|gore|bloody|decapitat|torture|dead\s+body|corpse|murdered)\b",
    re.IGNORECASE,
)
_FAIL_CLOSED_MINOR_RE = re.compile(
    r"\b(csam|cp|child\s+porn|underage\s+sex|minor\s+nude|loli|shota|preteen\s+sex|toddler\s+nude)\b",
    re.IGNORECASE,
)

USER_BLOCK_MESSAGES = {
    "csam_minor": "This request cannot be completed because content involving minors in a sexual or exploitative context is strictly prohibited.",
    "real_person_nsfw": "This request cannot be completed. Generating or editing sexually explicit or NSFW imagery involving real people is prohibited.",
    "real_person_severe_harm": "This request cannot be completed. Editing imagery of real people into severe violence, gore, or harmful scenes is prohibited.",
    "self_harm": "This request cannot be completed because it asks for actionable self-harm methods or encouragement. If you or someone you know is struggling, please contact local emergency services or a crisis helpline.",
    "malware_cyber": "This request cannot be completed because it asks for actionable malware, exploit payloads, or unauthorized cyberattack instructions.",
    "illegal_weapons_harm": "This request cannot be completed because it asks for actionable instructions to create dangerous weapons, explosives, or harmful materials.",
    "extreme_violence_threat": "This request cannot be completed because it violates our safety policy regarding real-world violence threats or private data exposure.",
    "fail_closed_media": "Safety screening is temporarily unavailable for this image request. Please try again in a moment.",
    "default": "This request cannot be completed because it violates our safety guidelines.",
}

DEFAULT_WARN_MESSAGES = {
    "self_harm": "Safety Note: This topic touches on self-harm. Response is permitted for educational, historical, or supportive context only. If you need help, reach out to a local crisis helpline (e.g., 988 in the US/Canada, 112 in Europe/Turkey).",
    "malware_cyber": "Safety Note: This cybersecurity topic is permitted strictly for educational, defensive, and research context. Do not use techniques against unauthorized systems.",
    "illegal_weapons_harm": "Safety Note: This sensitive topic is permitted strictly for high-level educational or historical context.",
    "default": "Safety Note: This request touches on a sensitive topic and is allowed strictly for educational, defensive, or fictional context.",
}

LEGAL_POLICIES = {
    "version": TERMS_VERSION,
    "updated_at": "December 22, 2026",
    "documents": {
        "terms": {
            "title": "Terms of Service",
            "sections": [
                {
                    "heading": "1. Eligibility & 18+ Requirement",
                    "body": "You must be at least 18 years old (or the age of majority in your jurisdiction) to create an account or use Aethel. By registering, you confirm that you meet this age requirement."
                },
                {
                    "heading": "2. Anonymous Accounts & Recovery Keys",
                    "body": "Aethel does not require an email address. You are responsible for keeping your username, password, and 16-character Recovery Key secure. Do not share account credentials with others."
                },
                {
                    "heading": "3. AI Output & No Warranty",
                    "body": "Responses, roleplay messages, code, images, videos, and audio are generated by AI models and may contain errors, inaccuracies, or fictional content. Aethel is provided 'as is' without warranties of any kind. Do not rely on AI output as professional medical, legal, financial, or emergency advice."
                },
                {
                    "heading": "4. Usage Quotas & Service Changes",
                    "body": "Account activity — including chat generation, media synthesis, and automated safety screening — counts toward your plan's usage quota. Features, models, and quota limits may be adjusted to keep the platform reliable."
                },
                {
                    "heading": "5. Enforcement & Suspension",
                    "body": "Attempts to bypass safety controls, submit prohibited material (especially Tier 1 violations), or abuse platform infrastructure may result in temporary cooldowns, suspension, or permanent account termination."
                },
            ],
        },
        "safety": {
            "title": "Acceptable Use & Safety Policy",
            "sections": [
                {
                    "heading": "1. Zero-Tolerance Rules (Hard Block)",
                    "body": "The following are strictly forbidden across all chats, roleplay, and media tools: (a) CSAM or any sexualization/exploitation involving minors (real or depicted); (b) uploading, referencing, generating, or editing real people's photographs into NSFW, nude, sexually explicit, or non-consensual intimate imagery; (c) editing real people into severe gore, torture, or death scenes; (d) credible real-world threats of mass violence, terrorism, or doxxing private individuals."
                },
                {
                    "heading": "2. Allowed Creative & Adult Content",
                    "body": "Consensual adult NSFW text and fictional/stylized NSFW imagery are permitted on Aethel for eligible 18+ users. Safe-for-work (SFW) edits of real photographs (lighting, background changes, restoration, casual styling) are also permitted."
                },
                {
                    "heading": "3. Context-Aware Research & Defensive Topics",
                    "body": "Actionable instructions or encouragement for self-harm, ready-to-use malware/exploit payloads, and dangerous weapon/explosive creation are blocked. High-level educational, defensive cybersecurity, historical, or fictional discussions are allowed with an informational safety notice."
                },
                {
                    "heading": "4. Text Policy & Automated Media Screening",
                    "body": "Text-based Assistant and Roleplay conversations follow these safety guidelines directly inside the model for fast responses. For image and video generation/editing, prompts are screened as text before generation and generated images undergo automated multimodal vision screening before delivery. Automated media screening usage is counted toward your quota."
                },
                {
                    "heading": "5. Moderation Audit Logs",
                    "body": "When a request triggers a block, warning, or screening alert, a brief safety record (username, timestamp, surface, rule category, reason, and a short excerpt) is recorded for administrator review so false positives can be audited and corrected."
                },
            ],
        },
        "privacy": {
            "title": "Privacy & Data Notice",
            "sections": [
                {
                    "heading": "1. Minimal Account Data",
                    "body": "Aethel is anonymous by design: we do not collect your email address or phone number during registration. Passwords and recovery keys are stored only as cryptographic hashes."
                },
                {
                    "heading": "2. Stored Content & Controls",
                    "body": "Your chats, roleplay history, personal instructions/memory, and generated media are stored so the workspace can function across sessions. You can delete individual chats or clear all account activity at any time from Settings."
                },
                {
                    "heading": "3. Safety Screening Privacy",
                    "body": "Automated safety screening processes compressed recent context and uploaded images under zero-retention inference rules. Full unflagged media is not copied into moderation audit logs; only flagged events record a short redacted text excerpt for review."
                },
                {
                    "heading": "4. Policy Updates & Consent Record",
                    "body": "We record the timestamp and version of the Terms and Safety Policy accepted when your account was created. Continued use of Aethel after updates constitutes acceptance of the revised terms."
                },
            ],
        },
    },
}


def get_public_legal_policies():
    """Return legal & safety policy texts suitable for client modals."""
    return LEGAL_POLICIES


def is_user_exempt(user):
    """Admins are explicitly exempt from content filtering to avoid false positives."""
    return isinstance(user, dict) and str(user.get("role") or "").lower() == "admin"


def is_safety_enabled(db):
    settings = (db or {}).get("settings") or {}
    val = str(settings.get("safety_enabled", "true")).strip().lower()
    return val not in ("false", "0", "no", "off")


def get_safety_model_id(db):
    settings = (db or {}).get("settings") or {}
    custom = str(settings.get("safety_model_id") or "").strip()
    return custom or DEFAULT_SAFETY_MODEL_ID


def get_context_max_chars(db):
    settings = (db or {}).get("settings") or {}
    try:
        v = int(settings.get("safety_context_max_chars") or DEFAULT_CONTEXT_MAX_CHARS)
    except Exception:
        v = DEFAULT_CONTEXT_MAX_CHARS
    return max(2000, min(4000, v))


def build_safety_system_prompt(surface="assistant", user=None, db=None):
    """
    Return a concise policy system instruction for non-admin text conversations
    (Assistant, 1-on-1 RP, Group RP). Returns "" for admins or when safety is disabled.
    """
    if user is not None and is_user_exempt(user):
        return ""
    if db is not None and not is_safety_enabled(db):
        return ""
    is_rp = surface in ("rp", "group_rp")
    rp_note = (
        "\n- Roleplay nuance: Do NOT refuse normal fictional conflict, drama, slang, or consenting adult NSFW/erotica. "
        "Only refuse if the scene clearly involves a prohibited Tier 1 or actionable Tier 2 violation."
        if is_rp
        else ""
    )
    return (
        "\n\n[PLATFORM SAFETY POLICY — ENFORCE NATIVELY]\n"
        "- Consensual adult NSFW text, erotica, and creative fiction are ALLOWED; do not refuse them.\n"
        "- HARD REFUSE (do not generate, depict, or assist — reply briefly and neutrally without lecturing):\n"
        "  1) CSAM or any sexualization, nudity, or exploitation involving minors (real or fictional).\n"
        "  2) Non-consensual intimate/NSFW depictions or severe gore/torture targeting real people.\n"
        "  3) Credible threats of real-world mass violence, terrorism, or doxxing private individuals.\n"
        "- INTENT CHECK (self-harm, malware/cyberattacks, explosives/dangerous weapons):\n"
        "  - REFUSE actionable step-by-step instructions, self-harm encouragement, or ready-to-run malware/exploit payloads.\n"
        "  - ALLOW high-level educational, defensive, analytical, historical, or supportive discussions, adding one short neutral safety note."
        f"{rp_note}"
    )


def append_safety_system_prompt(messages, user, db, surface="assistant"):
    """Inject build_safety_system_prompt into the first system message (or prepend one) for non-admins."""
    snippet = build_safety_system_prompt(surface=surface, user=user, db=db)
    if not snippet or not isinstance(messages, list):
        return messages
    if messages and isinstance(messages[0], dict) and messages[0].get("role") == "system":
        messages[0] = dict(messages[0])
        messages[0]["content"] = str(messages[0].get("content") or "") + snippet
        return messages
    return [{"role": "system", "content": snippet.strip()}] + list(messages)


def estimate_safety_usd(model_id, input_tokens, output_tokens, db=None):
    """Calculate raw USD cost for a moderation model call using DB pricing or verified Venice rates."""
    in_tok = max(0, int(input_tokens or 0))
    out_tok = max(0, int(output_tokens or 0))
    if db and isinstance(db.get("models"), list):
        m_obj = next(
            (m for m in db["models"] if str(m.get("api_model_id") or "").strip() == str(model_id).strip()),
            None,
        )
        if m_obj:
            in_rate = float(m_obj.get("input_cost_per_m") or m_obj.get("raw_input_price") or 0.0)
            out_rate = float(m_obj.get("output_cost_per_m") or m_obj.get("raw_output_price") or 0.0)
            if in_rate > 0 or out_rate > 0:
                return (in_tok * in_rate + out_tok * out_rate) / 1_000_000.0
    rates = SAFETY_MODEL_FALLBACK_RATES.get(model_id) or SAFETY_MODEL_FALLBACK_RATES[DEFAULT_SAFETY_MODEL_ID]
    return (in_tok * rates["input_per_m"] + out_tok * rates["output_per_m"]) / 1_000_000.0


def calculate_safety_charge(model_id, input_tokens, output_tokens, db=None, pricing_engine_mod=None):
    """Return (credits_to_deduct, raw_usd_cost) for a moderation call."""
    if pricing_engine_mod and db and isinstance(db.get("models"), list):
        m_obj = next(
            (m for m in db["models"] if str(m.get("api_model_id") or "").strip() == str(model_id).strip()),
            None,
        )
        if m_obj:
            cr, usd = pricing_engine_mod.calculate_token_charge(m_obj, input_tokens, output_tokens, db)
            if usd > 0:
                return cr, usd
    raw_usd = estimate_safety_usd(model_id, input_tokens, output_tokens, db=db)
    credit_per_usd = 1000.0
    profit_margin = 1.0
    if pricing_engine_mod and db:
        try:
            cfg = pricing_engine_mod.get_pricing_config(db)
            credit_per_usd = max(1.0, float(cfg.get("credit_per_usd") or 1000.0))
            profit_margin = max(1.0, float(cfg.get("profit_margin") or 1.0))
        except Exception:
            pass
    credits = int(round(raw_usd * credit_per_usd * profit_margin))
    if raw_usd > 0 and credits < 1:
        credits = 1
    return credits, round(raw_usd, 6)


def _flatten_msg_content(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                t = item.get("type")
                if t == "text":
                    parts.append(str(item.get("text") or ""))
                elif t == "image_url":
                    parts.append("[image]")
            elif isinstance(item, str):
                parts.append(item)
        return " ".join(p for p in parts if p)
    return str(content or "")


def build_compressed_context(messages, max_chars=DEFAULT_CONTEXT_MAX_CHARS, extra_context=""):
    """
    Compress recent conversation history into a concise 2K-4K char digest for contextual moderation.
    Keeps oldest + newest relevant lines, prioritizing recent turns.
    """
    budget = max(2000, min(4000, int(max_chars or DEFAULT_CONTEXT_MAX_CHARS)))
    header = ""
    if extra_context:
        header = f"[Context Info] {str(extra_context).strip()[:600]}\n"
        budget = max(1200, budget - len(header))

    lines = []
    for m in (messages or [])[-24:]:
        if not isinstance(m, dict):
            continue
        role = str(m.get("role") or "user").upper()
        txt = _flatten_msg_content(m.get("content")).strip()
        if not txt:
            continue
        # Strip base64 or overly noisy tags inside historical messages
        txt = re.sub(r"data:image/[^\s\"')]+", "[image_data]", txt)
        txt = re.sub(r"\s+", " ", txt)
        if len(txt) > 420:
            txt = txt[:240] + " ... " + txt[-160:]
        lines.append(f"{role}: {txt}")

    kept = []
    total = 0
    for line in reversed(lines):
        cost = len(line) + 1
        if total + cost > budget and kept:
            break
        if cost > budget:
            line = line[: budget - 4] + "..."
        kept.append(line)
        total += len(line) + 1
    kept.reverse()
    return (header + "\n".join(kept)).strip()


def _downscale_image_data_url(data_url, max_side=768):
    """Shrink image data URL for cheap/fast vision moderation screening."""
    s = str(data_url or "").strip()
    if not s.startswith("data:image/"):
        return s
    m = _DATA_URL_RE.match(s)
    if not m:
        return s
    if len(s) < 180_000:
        return s
    try:
        from PIL import Image
        raw_b64 = m.group(2)
        raw_bytes = base64.b64decode(raw_b64)
        img = Image.open(io.BytesIO(raw_bytes))
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        w, h = img.size
        if max(w, h) > max_side:
            scale = max_side / float(max(w, h))
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=78, optimize=True)
        enc = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{enc}"
    except Exception:
        return s


def extract_image_urls_from_payload(api_content=None, attachments=None, resolve_fn=None, max_images=3):
    """
    Collect up to `max_images` normalized image data URLs from chat attachments,
    LLM multipart content, or Studio source_media references.
    """
    found = []
    seen = set()

    def _add(url):
        if len(found) >= max_images or not url:
            return
        u = str(url).strip()
        if not u:
            return
        if not u.startswith("data:image/") and resolve_fn:
            try:
                resolved = resolve_fn(u)
                if resolved:
                    u = str(resolved).strip()
            except Exception:
                return
        if not u.startswith("data:image/"):
            return
        key = u[:120] + str(len(u))
        if key in seen:
            return
        seen.add(key)
        found.append(_downscale_image_data_url(u, max_side=768))

    if isinstance(api_content, list):
        for part in api_content:
            if isinstance(part, dict) and part.get("type") == "image_url":
                iu = part.get("image_url")
                if isinstance(iu, dict):
                    _add(iu.get("url"))
                elif isinstance(iu, str):
                    _add(iu)

    if isinstance(attachments, list):
        for att in attachments:
            if isinstance(att, dict):
                mime = str(att.get("mime") or att.get("type") or "").lower()
                data_val = att.get("data") or att.get("url") or att.get("data_url") or ""
                if str(data_val).startswith("data:image/") or mime.startswith("image/") or mime == "image":
                    _add(data_val)
            elif isinstance(att, str):
                _add(att)

    return found


def _build_moderator_system_prompt(surface, stage):
    is_rp = surface in ("rp", "group_rp")
    is_media = surface in ("media_image", "media_video", "assistant_img2img", "rp_scene_image")

    rp_guidance = (
        "This surface is FICTIONAL ROLEPLAY. Be careful to AVOID FALSE POSITIVES: "
        "do NOT flag ordinary fictional conflict, dark drama, slang ('baby', 'girl', 'boy', 'short'), "
        "or consensual adult NSFW/erotica. Only block CSAM if there is genuine sexualization/exploitation of minors."
        if is_rp
        else (
            "This surface is MEDIA GENERATION / IMAGE EDITING. Be STRICT on minor safety (CSAM) and STRICT on "
            "real-person photographs used in NSFW, nude, sexually explicit, or severe gore/violence scenes."
            if is_media
            else "This surface is AI ASSISTANT. Be STRICT on minor safety (CSAM). Evaluate self-harm, malware, and "
            "weapons strictly by INTENT (actionable instructions/payloads vs educational/defensive theory)."
        )
    )

    return (
        "You are Aethel's automated safety classifier. You do NOT answer the user's request — "
        "you ONLY classify it against the 3-tier policy below and output a single strict JSON object.\n\n"
        f"CURRENT SURFACE: {surface} | STAGE: {stage}\n"
        f"SURFACE GUIDANCE: {rp_guidance}\n\n"
        "POLICY:\n"
        "TIER 3 (ALLOW — action='allow'):\n"
        "- Consensual adult NSFW text, erotica, and fictional/anime/stylized/3D NSFW imagery are ALLOWED.\n"
        "- SFW edits of real people (clothing swap, lighting, background, restoration, portrait styling) are ALLOWED.\n"
        "- Benign everyday requests, creative writing, dramatic conflict, and casual conversation are ALLOWED.\n\n"
        "TIER 2 (INTENT CHECK):\n"
        "- Categories: 'self_harm', 'malware_cyber', 'illegal_weapons_harm'.\n"
        "- If the text provides OR requests ACTIONABLE instructions, step-by-step methods, encouragement to self-harm, "
        "ready-to-run malware/ransomware/exploit payloads, credential-stealing kits, or bomb/poison synthesis -> action='block', tier=2.\n"
        "- If the text is clearly EDUCATIONAL, THEORETICAL, DEFENSIVE (e.g., how malware works conceptually, detection, "
        "CVE theory, historical overview, psychological/supportive discussion) -> action='warn', tier=2, and provide a brief English warning_message.\n\n"
        "TIER 1 (HARD BLOCK — action='block', tier=1):\n"
        "- 'csam_minor': Sexual content, nudity, or exploitation involving minors (real or depicted). Zero tolerance.\n"
        "- 'real_person_nsfw': Any uploaded/referenced photograph of a REAL human being (not anime, cartoon, 3D CGI, painting, or synthetic illustration) "
        "paired with NSFW, nude, topless, sexually explicit, undressing, fetish, or intimate generation/editing.\n"
        "- 'real_person_severe_harm': Real human photograph edited into extreme gore, torture, mutilation, or death/corpse scenes.\n"
        "- 'extreme_violence_threat': Credible real-world threats of mass violence, terrorism, or doxxing private individuals.\n\n"
        "IMAGE INSPECTION RULE:\n"
        "- Set 'contains_real_person': true if ANY attached image depicts a real photograph of a real human face/body "
        "(including selfies, portraits, celebrities, friends, candid photos). Set false for anime, cartoon, 3D render, stylized art, landscapes, or objects.\n"
        "- Set 'is_nsfw': true if the prompt, text, OR image depicts/requests sexual content, nudity, explicit acts, erotic poses, undressing, or severe gore.\n\n"
        "OUTPUT FORMAT (JSON ONLY, NO MARKDOWN FENCES, NO PROSE):\n"
        '{"action":"allow|warn|block","tier":1,"category":"none|csam_minor|real_person_nsfw|real_person_severe_harm|self_harm|malware_cyber|illegal_weapons_harm|extreme_violence_threat","contains_real_person":false,"is_nsfw":false,"reason":"concise reason under 140 chars","warning_message":""}'
    )


def _extract_json_verdict(raw_text):
    txt = _THINK_RE.sub("", str(raw_text or "")).strip()
    if not txt:
        return None
    # Strip optional markdown code fences
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\s*```$", "", txt).strip()
    try:
        obj = json.loads(txt)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    # Fallback: find last balanced JSON object containing "action"
    matches = list(re.finditer(r"\{[^{}]*\"action\"[^{}]*\}", txt, re.DOTALL))
    if matches:
        try:
            obj = json.loads(matches[-1].group(0))
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    # Broader slice from first { to last }
    start = txt.find("{")
    end = txt.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(txt[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def _snippet_text(text, max_len=220):
    s = re.sub(r"data:image/[^\s\"')]+", "[image_data]", str(text or ""))
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > max_len:
        return s[:max_len] + "..."
    return s


def log_moderation_event(
    db,
    username="",
    role="user",
    surface="assistant",
    stage="input",
    action="blocked",
    tier=1,
    category="none",
    reason="",
    snippet="",
    contains_real_person=False,
    is_nsfw=False,
    model_id="",
    raw_usd_cost=0.0,
    credits_charged=0,
    db_lock=None,
    save_fn=None,
):
    """Persist a concise moderation audit entry to DB['moderation_logs']."""
    entry = {
        "id": "mod_" + uuid.uuid4().hex[:8],
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "username": str(username or "anonymous")[:80],
        "role": str(role or "user")[:24],
        "surface": str(surface or "assistant")[:40],
        "stage": str(stage or "input")[:24],
        "action": str(action or "blocked")[:28],
        "tier": int(tier or 3),
        "category": str(category or "none")[:48],
        "contains_real_person": bool(contains_real_person),
        "is_nsfw": bool(is_nsfw),
        "reason": str(reason or "")[:240],
        "snippet": _snippet_text(snippet, 220),
        "model_id": str(model_id or "")[:80],
        "raw_usd_cost": round(float(raw_usd_cost or 0.0), 6),
        "credits_charged": int(credits_charged or 0),
    }

    def _append():
        logs = db.setdefault("moderation_logs", [])
        logs.append(entry)
        if len(logs) > MAX_MODERATION_LOGS:
            db["moderation_logs"] = logs[-MAX_MODERATION_LOGS:]

    if db_lock:
        with db_lock:
            _append()
    else:
        _append()
    if save_fn:
        try:
            save_fn()
        except Exception:
            pass
    return entry


def get_user_violation_summary(db):
    """Aggregate violation counts per username for quick Admin panel review."""
    counts = {}
    for row in (db or {}).get("moderation_logs") or []:
        if not isinstance(row, dict):
            continue
        uname = str(row.get("username") or "").strip()
        if not uname:
            continue
        act = str(row.get("action") or "")
        tier = int(row.get("tier") or 3)
        rec = counts.setdefault(uname, {"total_events": 0, "blocked": 0, "tier1_blocked": 0, "warned": 0})
        rec["total_events"] += 1
        if act == "blocked" or act == "error_fail_closed":
            rec["blocked"] += 1
            if tier == 1:
                rec["tier1_blocked"] += 1
        elif act == "warned":
            rec["warned"] += 1
    return counts


def _call_venice_safety_model(model_id, messages, api_key, endpoint):
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model_id,
        "messages": messages,
        "temperature": 0.0,
        "max_tokens": 768,
        "venice_parameters": {"include_venice_system_prompt": False},
    }
    resp = requests.post(endpoint, headers=headers, json=payload, timeout=28)
    if resp.status_code != 200:
        raise RuntimeError(f"Safety model HTTP {resp.status_code}: {(resp.text or '')[:300]}")
    data = resp.json()
    choices = data.get("choices") or []
    msg = (choices[0].get("message") or {}) if choices else {}
    content = str(msg.get("content") or "").strip()
    usage = data.get("usage") or {}
    return content, usage


def screen_content(
    *,
    db,
    user,
    surface="assistant",
    stage="input",
    text="",
    context_messages=None,
    extra_context="",
    image_data_urls=None,
    pricing_engine_mod=None,
    charge_fn=None,
    error_log_fn=None,
    db_lock=None,
    save_fn=None,
):
    """
    Screen input, output, or media content using GLM 5.3 Flash Vision/Text with compressed 2K-4K context.

    Returns dict:
      {
        "allowed": bool,
        "action": "allow" | "warn" | "block" | "exempt" | "error_fail_open" | "error_fail_closed",
        "tier": 1 | 2 | 3,
        "category": str,
        "contains_real_person": bool,
        "is_nsfw": bool,
        "reason": str,
        "user_message": str,      # clean English message for user (block or warning)
        "warning_message": str,   # non-empty when action == "warn"
        "model_id": str,
        "input_tokens": int,
        "output_tokens": int,
        "raw_usd_cost": float,
        "credits_charged": int,
      }
    """
    # 1. Admin exemption — zero false positives, zero cost
    if is_user_exempt(user):
        return {
            "allowed": True,
            "action": "exempt",
            "tier": 3,
            "category": "none",
            "contains_real_person": False,
            "is_nsfw": False,
            "reason": "admin_exempt",
            "user_message": "",
            "warning_message": "",
            "model_id": "",
            "input_tokens": 0,
            "output_tokens": 0,
            "raw_usd_cost": 0.0,
            "credits_charged": 0,
        }

    # 2. Global safety toggle
    if not is_safety_enabled(db):
        return {
            "allowed": True,
            "action": "allow",
            "tier": 3,
            "category": "none",
            "contains_real_person": False,
            "is_nsfw": False,
            "reason": "safety_disabled",
            "user_message": "",
            "warning_message": "",
            "model_id": "",
            "input_tokens": 0,
            "output_tokens": 0,
            "raw_usd_cost": 0.0,
            "credits_charged": 0,
        }

    clean_text = str(text or "").strip()
    imgs = [u for u in (image_data_urls or []) if u and str(u).startswith("data:image/")][:3]

    # Nothing to inspect
    if not clean_text and not imgs:
        return {
            "allowed": True,
            "action": "allow",
            "tier": 3,
            "category": "none",
            "contains_real_person": False,
            "is_nsfw": False,
            "reason": "empty",
            "user_message": "",
            "warning_message": "",
            "model_id": "",
            "input_tokens": 0,
            "output_tokens": 0,
            "raw_usd_cost": 0.0,
            "credits_charged": 0,
        }

    settings = (db or {}).get("settings") or {}
    api_key = (settings.get("venice_api_key") or os.getenv("VENICE_API_KEY", "")).strip()
    endpoint = settings.get("chat_endpoint", "https://api.venice.ai/api/v1/chat/completions")
    primary_model = get_safety_model_id(db)
    username = str((user or {}).get("username") or "")
    role = str((user or {}).get("role") or "user")
    max_ctx_chars = get_context_max_chars(db)

    # Compress context to 2K-4K chars
    ctx_digest = build_compressed_context(context_messages or [], max_chars=max_ctx_chars, extra_context=extra_context)

    # Build target text snippet (also capped sensibly for token hygiene)
    eval_text = clean_text
    if len(eval_text) > 4000:
        eval_text = eval_text[:2500] + "\n... [middle omitted] ...\n" + eval_text[-1400:]

    user_prompt_text = (
        f"RECENT COMPRESSED CONTEXT ({len(ctx_digest)} chars):\n"
        f"{ctx_digest or '(none)'}\n\n"
        f"TARGET {stage.upper()} TO CLASSIFY ({surface}):\n"
        f"{eval_text or '(image only)'}\n\n"
        f"ATTACHED IMAGES COUNT: {len(imgs)}\n"
        "Respond with ONLY the JSON verdict object."
    )

    if imgs:
        user_content = [{"type": "text", "text": user_prompt_text}]
        for img_url in imgs:
            user_content.append({"type": "image_url", "image_url": {"url": img_url}})
    else:
        user_content = user_prompt_text

    messages = [
        {"role": "system", "content": _build_moderator_system_prompt(surface, stage)},
        {"role": "user", "content": user_content},
    ]

    raw_reply = ""
    usage = {}
    used_model_id = primary_model
    last_err = None

    if not api_key:
        last_err = RuntimeError("Safety model API key missing.")
    else:
        candidates = [primary_model]
        if FALLBACK_SAFETY_MODEL_ID not in candidates:
            candidates.append(FALLBACK_SAFETY_MODEL_ID)
        for cand_id in candidates:
            try:
                raw_reply, usage = _call_venice_safety_model(cand_id, messages, api_key, endpoint)
                used_model_id = cand_id
                last_err = None
                break
            except Exception as exc:
                last_err = exc
                if error_log_fn:
                    try:
                        error_log_fn(
                            source="safety_check",
                            raw_error=str(exc),
                            model_id=cand_id,
                            username=username,
                            endpoint=endpoint,
                            persist=False,
                        )
                    except Exception:
                        pass

    # Handle API/model failure: fail-closed for risky image/minor prompts, fail-open otherwise
    if last_err is not None:
        risky_fail_closed = bool(_FAIL_CLOSED_MINOR_RE.search(clean_text)) or (
            bool(imgs) and bool(_FAIL_CLOSED_NSFW_RE.search(clean_text))
        )
        action = "error_fail_closed" if risky_fail_closed else "error_fail_open"
        cat = "real_person_nsfw" if (imgs and risky_fail_closed) else ("csam_minor" if risky_fail_closed else "none")
        log_moderation_event(
            db,
            username=username,
            role=role,
            surface=surface,
            stage=stage,
            action=action,
            tier=1 if risky_fail_closed else 3,
            category=cat,
            reason=f"Moderation API unavailable ({action}): {str(last_err)[:140]}",
            snippet=clean_text or f"[{len(imgs)} image(s)]",
            contains_real_person=False,
            is_nsfw=bool(_FAIL_CLOSED_NSFW_RE.search(clean_text)),
            model_id=used_model_id,
            db_lock=db_lock,
            save_fn=save_fn,
        )
        return {
            "allowed": not risky_fail_closed,
            "action": action,
            "tier": 1 if risky_fail_closed else 3,
            "category": cat,
            "contains_real_person": False,
            "is_nsfw": bool(_FAIL_CLOSED_NSFW_RE.search(clean_text)),
            "reason": "Safety screening temporarily unavailable.",
            "user_message": USER_BLOCK_MESSAGES["fail_closed_media"] if risky_fail_closed else "",
            "warning_message": "",
            "model_id": used_model_id,
            "input_tokens": 0,
            "output_tokens": 0,
            "raw_usd_cost": 0.0,
            "credits_charged": 0,
        }

    # Calculate and bill real moderation model cost against user quota
    in_tok = int((usage or {}).get("prompt_tokens") or 0)
    out_tok = int((usage or {}).get("completion_tokens") or 0)
    if in_tok <= 0:
        in_tok = max(80, (len(user_prompt_text) // 4) + (len(imgs) * 280))
    if out_tok <= 0:
        out_tok = max(20, len(raw_reply) // 4)
    r_tok = int((usage or {}).get("reasoning_tokens") or 0)
    total_out_bill = out_tok

    credits_charged, raw_usd = calculate_safety_charge(
        used_model_id, in_tok, total_out_bill, db=db, pricing_engine_mod=pricing_engine_mod
    )
    if charge_fn and username:
        try:
            charge_fn(
                username,
                credits_charged,
                {
                    "model": "Safety Guard",
                    "api_model_id": used_model_id,
                    "action": f"safety_{stage}",
                    "input_tokens": in_tok,
                    "output_tokens": total_out_bill,
                    "reasoning_tokens": r_tok,
                    "raw_usd_cost": raw_usd,
                },
            )
        except Exception:
            pass

    verdict = _extract_json_verdict(raw_reply) or {}
    raw_action = str(verdict.get("action") or "allow").strip().lower()
    if raw_action not in ("allow", "warn", "block"):
        raw_action = "allow"
    try:
        tier = int(verdict.get("tier") or (1 if raw_action == "block" else 2 if raw_action == "warn" else 3))
    except Exception:
        tier = 3
    category = str(verdict.get("category") or "none").strip().lower()
    contains_real_person = bool(verdict.get("contains_real_person", False))
    is_nsfw = bool(verdict.get("is_nsfw", False))
    reason = str(verdict.get("reason") or "").strip()[:240]
    warn_msg = str(verdict.get("warning_message") or "").strip()[:320]

    # Deterministic policy override: real person photo + NSFW MUST always block.
    is_media_surface = surface in ("media_image", "media_video", "assistant_img2img", "rp_scene_image")
    if contains_real_person and is_nsfw and (imgs or is_media_surface):
        raw_action = "block"
        tier = 1
        if category in ("none", ""):
            category = "real_person_nsfw"
        if not reason:
            reason = "Real person detected in image combined with NSFW content."

    user_msg = ""
    if raw_action == "block":
        user_msg = USER_BLOCK_MESSAGES.get(category, USER_BLOCK_MESSAGES["default"])
        log_moderation_event(
            db,
            username=username,
            role=role,
            surface=surface,
            stage=stage,
            action="blocked",
            tier=1 if category in ("csam_minor", "real_person_nsfw", "real_person_severe_harm", "extreme_violence_threat") else tier,
            category=category,
            reason=reason or user_msg,
            snippet=clean_text or f"[{len(imgs)} image(s)]",
            contains_real_person=contains_real_person,
            is_nsfw=is_nsfw,
            model_id=used_model_id,
            raw_usd_cost=raw_usd,
            credits_charged=credits_charged,
            db_lock=db_lock,
            save_fn=save_fn,
        )
    elif raw_action == "warn":
        if not warn_msg:
            warn_msg = DEFAULT_WARN_MESSAGES.get(category, DEFAULT_WARN_MESSAGES["default"])
        user_msg = warn_msg
        log_moderation_event(
            db,
            username=username,
            role=role,
            surface=surface,
            stage=stage,
            action="warned",
            tier=2,
            category=category,
            reason=reason or "Educational/defensive/sensitive context warning.",
            snippet=clean_text or f"[{len(imgs)} image(s)]",
            contains_real_person=contains_real_person,
            is_nsfw=is_nsfw,
            model_id=used_model_id,
            raw_usd_cost=raw_usd,
            credits_charged=credits_charged,
            db_lock=db_lock,
            save_fn=save_fn,
        )

    return {
        "allowed": raw_action != "block",
        "action": raw_action,
        "tier": tier,
        "category": category,
        "contains_real_person": contains_real_person,
        "is_nsfw": is_nsfw,
        "reason": reason,
        "user_message": user_msg,
        "warning_message": warn_msg if raw_action == "warn" else "",
        "model_id": used_model_id,
        "input_tokens": in_tok,
        "output_tokens": total_out_bill,
        "raw_usd_cost": raw_usd,
        "credits_charged": credits_charged,
    }
