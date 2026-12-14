import math
import re
import uuid
import requests
from datetime import datetime


DEFAULT_CREDIT_PER_USD = 100000
DEFAULT_PROFIT_MARGIN = 1.25

_PROPRIETARY_KEYWORDS = (
    "claude", "anthropic", "gpt-", "openai/", "o1", "o3", "o4",
    "gemini", "google/", "grok", "xai/", "elevenlabs", "minimax",
    "lyria", "veo", "sora", "kling", "seed-", "seedance", "ideogram",
    "recraft", "luma", "runway", "hailuo", "midjourney", "sonilo",
    "stable-audio"
)

_OPEN_WEIGHT_BRAND_MAP = [
    # Chat / Text Open-Weight & Private Venice Models
    (r"^venice-uncensored", "Aethel Uncensored", "Apache-2.0 / Open-Weight"),
    (r"deepseek-r1|deepseek.*reason", "Aethel Reasoner", "MIT Open-Weight"),
    (r"deepseek-v3|deepseek", "Aethel Core", "MIT Open-Weight"),
    (r"qwen.*coder|qwen3-coder", "Aethel Coder", "Apache-2.0"),
    (r"qwen.*235b|qwen.*max|qwen3-.*235", "Aethel Ultra", "Apache-2.0"),
    (r"qwen.*32b|qwen.*30b|qwen3-3", "Aethel Pro", "Apache-2.0"),
    (r"qwen.*vl|qwen.*vision", "Aethel Vision", "Apache-2.0"),
    (r"qwen", "Aethel Flash", "Apache-2.0"),
    (r"zai-org-glm|glm-4|glm-5|glm", "Aethel Nova", "MIT / Open-Weight"),
    (r"mistral|mixtral|pixtral|devstral", "Aethel Mistral", "Apache-2.0"),
    (r"llama-3\.[23].*vision|llama.*vision", "Aethel Vision L", "Built with Llama"),
    (r"llama-3|llama-4|llama", "Aethel Llama", "Built with Llama"),
    (r"kimi|moonshot", "Aethel Kimi", "Modified MIT"),
    (r"gemma", "Aethel Gemma", "Gemma Terms"),
    (r"hermes|dolphin|nous", "Aethel Hermes", "Apache-2.0"),
    # Audio / TTS / ASR / Music Open-Weight Models
    (r"tts-kokoro|kokoro", "Aethel Voice Lite", "Apache-2.0"),
    (r"tts-chatterbox|chatterbox", "Aethel Voice Clone HD", "MIT Open-Weight"),
    (r"tts-orpheus|orpheus", "Aethel Voice Expressive", "Apache-2.0"),
    (r"tts-qwen3-1-7b|tts-qwen.*1\.7", "Aethel Voice Pro", "Apache-2.0"),
    (r"tts-qwen3-0-6b|tts-qwen", "Aethel Voice Fast", "Apache-2.0"),
    (r"tts-xai", "Aethel Voice Natural", "Private Hosted"),
    (r"tts-gradium", "Aethel Voice Studio", "Private Hosted"),
    (r"whisper|parakeet|wizper", "Aethel Ear STT", "MIT / Apache-2.0"),
    (r"ace-step", "Aethel Beat Studio", "Apache-2.0"),
    (r"mmaudio", "Aethel SoundFX", "MIT Open-Weight"),
    # Image / Video Open-Weight Models
    (r"flux.*pro|flux.*2|flux-dev", "Aethel Imagine Pro", "Open-Weight"),
    (r"flux.*schnell|flux", "Aethel Imagine Fast", "Apache-2.0"),
    (r"lustify|pony|wai-nsfw|cyberrealistic|hidream", "Aethel Imagine Uncensored", "Open-Weight"),
    (r"z-image|qwen-image", "Aethel Imagine HD", "Apache-2.0"),
    (r"wan-2|wan2|ltx|cogvideo|hunyuan", "Aethel Motion", "Apache-2.0"),
]


def _normalize_slug(model_id):
    return re.sub(r"[^a-z0-9]+", "-", str(model_id or "").strip().lower()).strip("-")


def classify_model_branding(api_model_id, mtype="chat", privacy="", venice_name=""):
    """
    Determine legal white-label metadata:
    - Open-weight / private models (Apache 2.0 / MIT / Llama notice etc.) can be cleanly branded under Aethel.
    - Proprietary third-party models (Claude, GPT, Gemini, Grok, ElevenLabs, etc.) must NOT be falsely misrepresented
      as Aethel-built and stay flagged is_proprietary_external=True.
    """
    aid_low = str(api_model_id or "").strip().lower()
    priv_low = str(privacy or "").strip().lower()

    is_proprietary = any(k in aid_low for k in _PROPRIETARY_KEYWORDS)
    if is_proprietary:
        base_label = str(venice_name or api_model_id or "External Model").strip()
        return {
            "is_private_open_weight": False,
            "is_proprietary_external": True,
            "aethel_name": base_label,
            "license_notice": "Third-party proprietary model",
        }

    is_open = (
        priv_low in ("private", "e2ee")
        or any(re.search(pat, aid_low) for pat, _, _ in _OPEN_WEIGHT_BRAND_MAP)
    )
    aethel_name = str(venice_name or api_model_id).strip()
    license_notice = "Open-Weight"
    for pat, brand_name, lic in _OPEN_WEIGHT_BRAND_MAP:
        if re.search(pat, aid_low):
            suffix = ""
            if "e2ee" in aid_low and "E2EE" not in brand_name:
                suffix = " E2EE"
            elif "turbo" in aid_low and "Fast" not in brand_name:
                suffix = " Turbo"
            elif "mini" in aid_low and "Lite" not in brand_name:
                suffix = " Mini"
            aethel_name = f"{brand_name}{suffix}"
            license_notice = lic
            is_open = True
            break

    if is_open and not aethel_name.lower().startswith("aethel"):
        # Derive clean Aethel label from model id without exposing external vendor names
        clean = re.sub(r"[^a-zA-Z0-9\s.-]+", " ", str(venice_name or api_model_id)).strip()
        aethel_name = f"Aethel {clean}"[:48]

    return {
        "is_private_open_weight": bool(is_open),
        "is_proprietary_external": False,
        "aethel_name": aethel_name,
        "license_notice": license_notice,
    }


def get_pricing_config(db):
    settings = db.get("settings", {})
    try:
        credit_per_usd = int(float(settings.get("credit_per_usd", DEFAULT_CREDIT_PER_USD)))
        if credit_per_usd < 1:
            credit_per_usd = DEFAULT_CREDIT_PER_USD
    except Exception:
        credit_per_usd = DEFAULT_CREDIT_PER_USD
    try:
        profit_margin = float(settings.get("profit_margin", DEFAULT_PROFIT_MARGIN))
        if profit_margin < 0.1:
            profit_margin = DEFAULT_PROFIT_MARGIN
    except Exception:
        profit_margin = DEFAULT_PROFIT_MARGIN
    try:
        max_images = int(settings.get("max_images_per_turn", 4))
        max_images = max(1, min(8, max_images))
    except Exception:
        max_images = 4
    try:
        auto_sync_hours = int(float(settings.get("pricing_auto_sync_hours", 0)))
    except Exception:
        auto_sync_hours = 0
    try:
        agent_max_steps = int(float(settings.get("agent_max_steps", 10)))
        agent_max_steps = max(1, min(30, agent_max_steps))
    except Exception:
        agent_max_steps = 10
    raw_fb = settings.get("uncensored_fallback_models", "[]")
    fb_list = []
    if isinstance(raw_fb, list):
        fb_list = [str(x).strip() for x in raw_fb if str(x).strip()]
    elif isinstance(raw_fb, str) and raw_fb.strip():
        try:
            import json as _json
            parsed_fb = _json.loads(raw_fb)
            if isinstance(parsed_fb, list):
                fb_list = [str(x).strip() for x in parsed_fb if str(x).strip()]
        except Exception:
            fb_list = [x.strip() for x in raw_fb.split(",") if x.strip()]
    return {
        "credit_per_usd": credit_per_usd,
        "profit_margin": profit_margin,
        "max_images_per_turn": max_images,
        "pricing_auto_sync_hours": auto_sync_hours,
        "pricing_last_sync": settings.get("pricing_last_sync", ""),
        "assistant_image_model_id": settings.get("assistant_image_model_id", ""),
        "assistant_edit_model_id": settings.get("assistant_edit_model_id", ""),
        "assistant_video_model_id": settings.get("assistant_video_model_id", ""),
        "agent_max_steps": agent_max_steps,
        "refusal_judge_model_id": str(settings.get("refusal_judge_model_id", "") or "").strip(),
        "uncensored_fallback_models": fb_list
    }


def _find_first_usd(obj):
    """Recursively locate the first positive float 'usd' field inside nested Venice pricing structures."""
    if obj is None:
        return None
    if isinstance(obj, (int, float)) and obj >= 0:
        return float(obj)
    if isinstance(obj, dict):
        if "usd" in obj and isinstance(obj["usd"], (int, float)) and obj["usd"] >= 0:
            return float(obj["usd"])
        for preferred in (
            "usd", "default", "1K", "720p", "medium", "standard", "1024x1024",
            "5s", "60", "per_character", "per_second", "per_audio_second",
            "generation", "edit", "inpaint", "unit", "per_image", "input", "output"
        ):
            if preferred in obj:
                val = _find_first_usd(obj[preferred])
                if val is not None:
                    return val
        for v in obj.values():
            val = _find_first_usd(v)
            if val is not None:
                return val
    elif isinstance(obj, list):
        for item in obj:
            val = _find_first_usd(item)
            if val is not None:
                return val
    return None


def parse_venice_model_entry(entry):
    """Parse a single Venice /api/v1/models entry into normalized pricing + capability metadata."""
    api_id = str(entry.get("id") or "").strip()
    if not api_id:
        return None
    raw_type = str(entry.get("type") or "text").strip().lower()
    if raw_type in ("text", "chat", "code"):
        mtype = "chat"
    elif raw_type in ("upscale", "upscaler"):
        mtype = "upscaler"
    elif raw_type in ("image", "inpaint"):
        mtype = "image"
    elif raw_type == "video":
        mtype = "video"
    elif raw_type in ("tts", "asr", "music", "audio"):
        if raw_type == "audio":
            if "voice-changer" in api_id.lower() or "music" in api_id.lower() or "sound-effects" in api_id.lower():
                mtype = "music"
            elif "whisper" in api_id.lower() or "stt" in api_id.lower() or "scribe" in api_id.lower():
                mtype = "asr"
            else:
                mtype = "tts"
        else:
            mtype = raw_type
    else:
        return None

    spec = entry.get("model_spec") if isinstance(entry.get("model_spec"), dict) else {}
    pricing = spec.get("pricing") if isinstance(spec.get("pricing"), dict) else {}
    caps = spec.get("capabilities") if isinstance(spec.get("capabilities"), dict) else {}
    privacy = str(spec.get("privacy") or "").strip().lower()
    offline = bool(spec.get("offline", False))

    display_name = str(spec.get("name") or api_id).strip()
    traits = [str(t).lower() for t in (spec.get("traits") or [])] if isinstance(spec.get("traits"), list) else []
    tags = []
    if caps.get("supportsE2EE") or "e2ee" in api_id.lower():
        tags.append("E2EE")
    if (
        "uncensored" in api_id.lower()
        or "heretic" in api_id.lower()
        or any("uncensored" in t or "heretic" in t for t in traits)
    ):
        tags.append("Uncensored")
    if caps.get("supportsVision"):
        tags.append("Vision")
    if caps.get("supportsReasoning") or caps.get("supportsReasoningEffort"):
        tags.append("Reasoning")

    in_usd = None
    out_usd = None
    unit_usd = None
    edit_usd = None
    norm_caps = {}

    if mtype == "chat":
        in_usd = _find_first_usd(pricing.get("input"))
        out_usd = _find_first_usd(pricing.get("output"))
        if in_usd is None and pricing:
            in_usd = _find_first_usd(pricing)
        norm_caps = {
            "supportsReasoning": bool(caps.get("supportsReasoning", False)),
            "supportsReasoningEffort": bool(caps.get("supportsReasoningEffort", False)),
            "reasoningEffortOptions": [str(x).lower() for x in (caps.get("reasoningEffortOptions") or []) if x],
            "defaultReasoningEffort": str(caps.get("defaultReasoningEffort") or "").lower(),
            "supportsVision": bool(caps.get("supportsVision", False)),
            "supportsFunctionCalling": bool(caps.get("supportsFunctionCalling", False)),
            "supportsWebSearch": bool(caps.get("supportsWebSearch", False)),
            "supportsResponseSchema": bool(caps.get("supportsResponseSchema", False)),
            "availableContextTokens": int(spec.get("availableContextTokens") or 0),
            "privacy": privacy,
        }
    elif mtype == "image":
        unit_usd = (
            _find_first_usd(pricing.get("generation"))
            or _find_first_usd(pricing.get("resolutions"))
            or _find_first_usd(pricing.get("quality"))
            or _find_first_usd(pricing.get("unit"))
            or _find_first_usd(pricing)
        )
        edit_usd = _find_first_usd(pricing.get("inpaint")) or _find_first_usd(pricing.get("edit")) or unit_usd
        norm_caps = {
            "privacy": privacy,
            "resolutions": list((pricing.get("resolutions") or {}).keys()) if isinstance(pricing.get("resolutions"), dict) else [],
        }
    elif mtype == "upscaler":
        unit_usd = (
            _find_first_usd(pricing.get("upscale"))
            or _find_first_usd(pricing.get("2x"))
            or _find_first_usd(pricing.get("4x"))
            or _find_first_usd(pricing.get("generation"))
            or _find_first_usd(pricing.get("unit"))
            or _find_first_usd(pricing)
        )
        tags.append("Upscaler")
        norm_caps = {
            "privacy": privacy,
            "is_upscaler": True,
            "scales": [2, 4],
            "supports_enhance": True,
        }
    elif mtype == "video":
        unit_usd = (
            _find_first_usd(pricing.get("generation"))
            or _find_first_usd(pricing.get("durations"))
            or _find_first_usd(pricing.get("resolutions"))
            or _find_first_usd(pricing.get("per_second"))
            or _find_first_usd(pricing)
        )
        norm_caps = {
            "privacy": privacy,
            "durations": list((pricing.get("durations") or {}).keys()) if isinstance(pricing.get("durations"), dict) else [],
            "resolutions": list((pricing.get("resolutions") or {}).keys()) if isinstance(pricing.get("resolutions"), dict) else [],
        }
    elif mtype == "tts":
        # Venice reports TTS either as pricing.input.usd (per 1M chars) or pricing.per_character.usd
        per_char = _find_first_usd(pricing.get("per_character"))
        in_1m = _find_first_usd(pricing.get("input"))
        if in_1m is not None:
            in_usd = float(in_1m)
            unit_usd = float(in_1m) / 1000.0  # per 1K characters
        elif per_char is not None:
            in_usd = float(per_char) * 1_000_000.0
            unit_usd = float(per_char) * 1000.0
        else:
            unit_usd = _find_first_usd(pricing)
            if unit_usd is not None:
                in_usd = float(unit_usd)

        voices = spec.get("voices") if isinstance(spec.get("voices"), list) else []
        supp_formats = spec.get("supported_formats") or spec.get("supportedFormats")
        if not isinstance(supp_formats, list):
            supp_formats = ["mp3", "wav", "opus", "flac", "pcm"]
        voice_cloning = bool(
            spec.get("voice_cloning")
            or spec.get("voiceCloning")
            or caps.get("supportsVoiceCloning")
            or caps.get("voiceCloning")
            or "chatterbox" in api_id.lower()
        )
        queued_tts = bool(spec.get("queued") or api_id.lower().startswith("elevenlabs-tts-"))
        if voice_cloning:
            tags.append("VoiceClone")
        if privacy == "private":
            tags.append("Private")
        norm_caps = {
            "voices": [str(v) for v in voices if v],
            "default_format": str(spec.get("default_format") or spec.get("defaultFormat") or "mp3"),
            "supported_formats": [str(f) for f in supp_formats if f],
            "voice_cloning": voice_cloning,
            "queued": queued_tts,
            "privacy": privacy,
        }
    elif mtype == "asr":
        per_sec = (
            _find_first_usd(pricing.get("per_second"))
            or _find_first_usd(pricing.get("per_audio_second"))
            or _find_first_usd(pricing.get("input"))
            or _find_first_usd(pricing)
        )
        unit_usd = float(per_sec) * 60.0 if per_sec is not None else None  # per 1 minute baseline
        norm_caps = {
            "usd_per_second": round(float(per_sec), 8) if per_sec is not None else 0.0001,
            "timestamps": bool(caps.get("supportsTimestamps", True)),
            "timestamp_granularity": str(spec.get("timestamp_granularity") or ("word" if ("scribe" in api_id.lower() or "xai" in api_id.lower()) else "segment")),
            "privacy": privacy,
        }
    elif mtype == "music":
        is_vc = bool(spec.get("voice_changer") or spec.get("voiceChanger") or "voice-changer" in api_id.lower())
        is_sfx = bool("sound-effects" in api_id.lower() or "text-to-audio" in api_id.lower())
        dur_opts = spec.get("duration_options") or spec.get("durationOptions")
        if not isinstance(dur_opts, list):
            dur_opts = []
        min_dur = spec.get("min_duration") or spec.get("min_duration_seconds") or spec.get("minDuration")
        max_dur = spec.get("max_duration") or spec.get("max_duration_seconds") or spec.get("maxDuration")
        supp_force_inst = bool(
            spec.get("supports_force_instrumental")
            or spec.get("supportsForceInstrumental")
            or caps.get("supportsForceInstrumental", False)
        )
        lyrics_req = bool(spec.get("lyrics_required") or spec.get("lyricsRequired", False))
        voices = spec.get("voices") if isinstance(spec.get("voices"), list) else []

        per_sec = _find_first_usd(pricing.get("per_second")) or _find_first_usd(pricing.get("per_audio_second"))
        gen_usd = _find_first_usd(pricing.get("generation")) or _find_first_usd(pricing.get("durations")) or _find_first_usd(pricing)
        if gen_usd is not None:
            unit_usd = float(gen_usd)
        elif per_sec is not None:
            unit_usd = float(per_sec) * (5.0 if is_sfx else 30.0)

        if is_vc:
            tags.append("VoiceChanger")
        elif is_sfx:
            tags.append("SFX")
        else:
            tags.append("Music")

        norm_caps = {
            "voice_changer": is_vc,
            "is_sfx": is_sfx,
            "voices": [str(v) for v in voices if v],
            "duration_options": [int(d) for d in dur_opts if isinstance(d, (int, float))],
            "min_duration": int(min_dur) if isinstance(min_dur, (int, float)) else (1 if is_sfx else 10),
            "max_duration": int(max_dur) if isinstance(max_dur, (int, float)) else (22 if is_sfx else 210),
            "supports_force_instrumental": supp_force_inst,
            "lyrics_required": lyrics_req,
            "usd_per_second": round(float(per_sec), 8) if per_sec is not None else None,
            "privacy": privacy,
        }

    branding = classify_model_branding(api_id, mtype, privacy, display_name)

    return {
        "api_model_id": api_id,
        "venice_name": display_name,
        "aethel_name": branding["aethel_name"],
        "is_private_open_weight": branding["is_private_open_weight"],
        "is_proprietary_external": branding["is_proprietary_external"],
        "license_notice": branding["license_notice"],
        "type": mtype,
        "privacy": privacy,
        "offline": offline,
        "tags": tags,
        "capabilities": norm_caps,
        "supports_vision": bool(caps.get("supportsVision", False)),
        "supports_e2ee": bool(caps.get("supportsE2EE", False)),
        "context_tokens": int(spec.get("availableContextTokens") or 0),
        "input_usd_per_1m": round(float(in_usd), 6) if in_usd is not None else None,
        "output_usd_per_1m": round(float(out_usd), 6) if out_usd is not None else None,
        "unit_usd": round(float(unit_usd), 6) if unit_usd is not None else None,
        "edit_usd": round(float(edit_usd), 6) if edit_usd is not None else None,
    }


def fetch_venice_live_models(api_key, base_url="https://api.venice.ai/api/v1"):
    """
    Fetch live models across all Venice types (`type=all` plus missing `tts`/`asr`/`music` endpoints)
    along with `/models/compatibility_mapping` aliases.
    Returns `(raw_models_list, compat_map_dict, error_str_or_none)`.
    """
    key = str(api_key or "").strip()
    if not key:
        return [], {}, "Venice API key is not configured."
    base = str(base_url or "https://api.venice.ai/api/v1").rstrip("/")
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}

    by_id = {}
    seen_types = set()
    try:
        r = requests.get(f"{base}/models?type=all", headers=headers, timeout=20)
        if r.status_code != 200:
            return [], {}, f"Venice Models API HTTP {r.status_code}: {r.text[:200]}"
        payload = r.json() or {}
        for item in (payload.get("data") or []):
            if isinstance(item, dict) and item.get("id"):
                by_id[str(item["id"]).strip()] = item
                seen_types.add(str(item.get("type") or "").strip().lower())
    except Exception as e:
        return [], {}, f"Venice API connection error: {str(e)}"

    # Ensure TTS, ASR, Music are fetched even if type=all omits any subtype
    for extra_type in ("tts", "asr", "music"):
        if extra_type in seen_types:
            continue
        try:
            er = requests.get(f"{base}/models?type={extra_type}", headers=headers, timeout=15)
            if er.status_code == 200:
                ep = er.json() or {}
                for item in (ep.get("data") or []):
                    if isinstance(item, dict) and item.get("id"):
                        if not item.get("type"):
                            item["type"] = extra_type
                        by_id.setdefault(str(item["id"]).strip(), item)
        except Exception:
            pass

    compat_map = {}
    try:
        cr = requests.get(f"{base}/models/compatibility_mapping", headers=headers, timeout=12)
        if cr.status_code == 200:
            cp = cr.json() or {}
            raw_map = cp.get("data") if isinstance(cp.get("data"), dict) else cp
            if isinstance(raw_map, dict):
                for alias, target in raw_map.items():
                    if isinstance(alias, str) and isinstance(target, str) and alias.strip() and target.strip():
                        compat_map[alias.strip()] = target.strip()
                        compat_map[alias.strip().lower()] = target.strip()
    except Exception:
        pass

    return list(by_id.values()), compat_map, None


def build_live_lookup_index(parsed_by_id, compat_map=None):
    """Build multi-key matching index so legacy/dotted/aliased IDs never miss live Venice prices."""
    exact = dict(parsed_by_id or {})
    lower = {}
    slug = {}
    for mid, val in exact.items():
        lower[mid.lower()] = val
        s = _normalize_slug(mid)
        if s and s not in slug:
            slug[s] = val
    return {
        "exact": exact,
        "lower": lower,
        "slug": slug,
        "compat": dict(compat_map or {}),
    }


def resolve_remote_model(api_model_id, index):
    """Resolve a local DB model's api_model_id against live Venice catalog via 5 strategies."""
    aid = str(api_model_id or "").strip()
    if not aid or not isinstance(index, dict):
        return None
    exact = index.get("exact", {})
    lower = index.get("lower", {})
    slug = index.get("slug", {})
    compat = index.get("compat", {})

    # 1. Exact ID
    if aid in exact:
        return exact[aid]
    # 2. Lowercase ID
    low = aid.lower()
    if low in lower:
        return lower[low]
    # 3. Compatibility alias mapping
    mapped = compat.get(aid) or compat.get(low)
    if mapped:
        if mapped in exact:
            return exact[mapped]
        if mapped.lower() in lower:
            return lower[mapped.lower()]
        m_slug = _normalize_slug(mapped)
        if m_slug in slug:
            return slug[m_slug]
    # 4. Slug normalization (handles dots/underscores/hyphens, e.g. deepseek-v3.2 vs deepseek-v3-2)
    aid_slug = _normalize_slug(aid)
    if aid_slug in slug:
        return slug[aid_slug]
    # 5. Family prefix match (e.g. venice-uncensored -> venice-uncensored-1-2)
    if len(aid_slug) >= 6:
        candidates = [v for k, v in slug.items() if k.startswith(aid_slug + "-") or aid_slug.startswith(k + "-")]
        if candidates:
            # Prefer non-beta or shortest matching diff
            candidates.sort(key=lambda item: len(item.get("api_model_id", "")))
            return candidates[0]
    return None


def compute_model_display_credits(model_obj, db):
    """
    Calculate integer credit cost dynamically from raw USD * credit_per_usd * profit_margin.
    Maintains legacy fallback defaults only if USD pricing is completely absent.
    """
    cfg = get_pricing_config(db)
    rate = cfg["credit_per_usd"]
    margin = cfg["profit_margin"]
    mtype = model_obj.get("type", "chat")

    if mtype == "chat":
        in_usd = model_obj.get("input_usd_per_1m")
        out_usd = model_obj.get("output_usd_per_1m")
        if in_usd is not None or out_usd is not None:
            in_val = float(in_usd or 0.0)
            out_val = float(out_usd if out_usd is not None else in_val)
            in_per_1k = max(1, math.ceil((in_val / 1000.0) * rate * margin)) if in_val > 0 else 1
            out_per_1k = max(1, math.ceil((out_val / 1000.0) * rate * margin)) if out_val > 0 else 1
            est_per_1k = max(1, math.ceil((((in_val + out_val) / 2.0) / 1000.0) * rate * margin))
            return {
                "cost": est_per_1k,
                "credits_per_1k_input": in_per_1k,
                "credits_per_1k_output": out_per_1k,
                "est_credits_per_1k": est_per_1k,
                "pricing_mode": "token"
            }
        fallback = max(1, int(model_obj.get("cost") or 1))
        return {
            "cost": fallback,
            "credits_per_1k_input": fallback,
            "credits_per_1k_output": fallback,
            "est_credits_per_1k": fallback,
            "pricing_mode": "token"
        }

    unit_usd = model_obj.get("unit_usd")
    edit_usd = model_obj.get("edit_usd") if model_obj.get("edit_usd") is not None else unit_usd
    if unit_usd is not None and float(unit_usd) > 0:
        unit_credits = max(1, math.ceil(float(unit_usd) * rate * margin))
        edit_credits = max(1, math.ceil(float(edit_usd or unit_usd) * rate * margin))
        return {
            "cost": unit_credits,
            "edit_cost": edit_credits,
            "pricing_mode": "unit"
        }
    fallback = max(1, int(model_obj.get("cost") or 10))
    return {
        "cost": fallback,
        "edit_cost": fallback,
        "pricing_mode": "unit"
    }


def enrich_model_with_pricing(model_obj, db):
    """Return a copy of model_obj enriched with live computed credit fields."""
    m = dict(model_obj)
    info = compute_model_display_credits(m, db)
    m.update(info)
    return m


def _compute_tier_badge(model_obj):
    mtype = model_obj.get("type", "chat")
    caps = model_obj.get("capabilities") if isinstance(model_obj.get("capabilities"), dict) else {}
    if caps.get("supportsReasoning") or caps.get("supportsReasoningEffort"):
        return "Reasoning"
    if caps.get("voice_cloning"):
        return "Voice Cloning"
    if caps.get("voice_changer"):
        return "Voice Changer"
    if caps.get("is_sfx"):
        return "Sound Effects"
    if mtype == "upscaler" or caps.get("is_upscaler"):
        return "Upscaler"
    if mtype == "tts":
        return "Voice TTS"
    if mtype == "asr":
        return "Speech-to-Text"
    if mtype == "music":
        return "Music Gen"
    in_usd = float(model_obj.get("input_usd_per_1m") or 0)
    if mtype == "chat":
        if in_usd >= 2.0:
            return "Ultra"
        if in_usd >= 0.45:
            return "Pro"
        if in_usd > 0:
            return "Fast"
        return "Standard"
    return "Studio"


def _compute_power_score(model_obj):
    """Compute a normalized strength/power score (higher = stronger model) without exposing raw USD."""
    m = model_obj if isinstance(model_obj, dict) else {}
    caps = m.get("capabilities") if isinstance(m.get("capabilities"), dict) else {}
    in_usd = float(m.get("input_usd_per_1m") or 0.0)
    out_usd = float(m.get("output_usd_per_1m") or 0.0)
    score = (in_usd * 100.0) + (out_usd * 25.0)
    if caps.get("supportsReasoning") or caps.get("supportsReasoningEffort"):
        score += 40.0
    if m.get("supports_vision"):
        score += 10.0
    ctx = int(m.get("context_tokens") or 0)
    if ctx > 0:
        score += min(20.0, ctx / 16384.0)
    return round(score, 2)


def sanitize_model_for_client(model_obj, is_admin=False):
    """
    Return safe model dict for `/api/init`:
    - Admins get full enriched pricing, api_model_id, USD costs, etc.
    - Regular users NEVER see upstream `api_model_id`, Venice USD rates, or raw credit math.
    """
    if is_admin:
        out = dict(model_obj)
        out["power_score"] = _compute_power_score(model_obj)
        return out
    m = dict(model_obj)
    safe = {
        "id": m.get("id"),
        "name": m.get("aethel_name") or m.get("name") or "Aethel Model",
        "type": m.get("type", "chat"),
        "active": bool(m.get("active", True)),
        "tags": list(m.get("tags") or []),
        "capabilities": dict(m.get("capabilities") or {}),
        "supports_vision": bool(m.get("supports_vision", False)),
        "supports_e2ee": bool(m.get("supports_e2ee", False)),
        "context_tokens": int(m.get("context_tokens") or 0),
        "tier_badge": _compute_tier_badge(m),
        "power_score": _compute_power_score(m),
        "is_private_open_weight": bool(m.get("is_private_open_weight", False)),
        "license_notice": m.get("license_notice", "") if m.get("is_private_open_weight") else "",
        "short_desc": str(m.get("short_desc") or "").strip(),
        "is_legacy": bool(m.get("is_legacy", False)),
        "sort_order": int(m.get("sort_order", 100) or 100),
    }
    return safe


def refresh_all_model_costs(db):
    """Recalculate cached integer 'cost' and metadata on all models in DB from current USD + rate + margin."""
    for m in db.get("models", []):
        if not isinstance(m, dict):
            continue
        info = compute_model_display_credits(m, db)
        m["cost"] = info["cost"]
        if "edit_cost" in info:
            m["edit_cost"] = info["edit_cost"]
        if "capabilities" not in m or not isinstance(m["capabilities"], dict):
            m["capabilities"] = {}


def bulk_set_models_active(db, active=False, model_ids=None, mtype=None):
    """Enable/disable models in bulk (defaults all if model_ids is None)."""
    target_set = set(model_ids) if isinstance(model_ids, (list, set, tuple)) else None
    changed = 0
    for m in db.get("models", []):
        if not isinstance(m, dict):
            continue
        if target_set is not None and m.get("id") not in target_set:
            continue
        if mtype and m.get("type") != mtype:
            continue
        m["active"] = bool(active)
        changed += 1
    return changed


def apply_whitelabel_to_db_models(db):
    """
    Apply legal Aethel white-label names to private open-weight models in DB["models"].
    Proprietary external models retain accurate non-deceptive labels and default inactive.
    """
    renamed = 0
    for m in db.get("models", []):
        if not isinstance(m, dict):
            continue
        aid = m.get("api_model_id", "")
        b = classify_model_branding(aid, m.get("type", "chat"), m.get("privacy", ""), m.get("name", ""))
        m["is_private_open_weight"] = b["is_private_open_weight"]
        m["is_proprietary_external"] = b["is_proprietary_external"]
        m["license_notice"] = b["license_notice"]
        if b["is_private_open_weight"] and b["aethel_name"]:
            if m.get("name") != b["aethel_name"]:
                m["name"] = b["aethel_name"]
                renamed += 1
            m["aethel_name"] = b["aethel_name"]
    return renamed


def sync_venice_pricing(db, api_key=None, add_missing=False):
    """
    Fetch active models & live USD prices across all Venice types (`all`, `tts`, `asr`, `music`)
    plus compatibility mappings. Matches legacy/dotted/aliased IDs cleanly so prices don't get stuck at 1 kr.
    Newly discovered bulk models are always added with `active: False` by default.
    """
    key = (api_key or db.get("settings", {}).get("venice_api_key") or "").strip()
    base_url = (db.get("settings", {}).get("api_base_url") or "https://api.venice.ai/api/v1").rstrip("/")
    raw_models, compat_map, err = fetch_venice_live_models(key, base_url=base_url)
    if err:
        return {"success": False, "error": err}

    parsed_by_id = {}
    for entry in raw_models:
        if not isinstance(entry, dict):
            continue
        parsed = parse_venice_model_entry(entry)
        if parsed and not parsed.get("offline"):
            parsed_by_id[parsed["api_model_id"]] = parsed

    index = build_live_lookup_index(parsed_by_id, compat_map)

    updated_count = 0
    skipped_locked = 0
    added_count = 0
    matched_live_ids = set()

    for m in db.setdefault("models", []):
        if not isinstance(m, dict):
            continue
        aid = str(m.get("api_model_id") or "").strip()
        remote = resolve_remote_model(aid, index)
        if not remote:
            continue
        matched_live_ids.add(remote["api_model_id"])

        # Always refresh non-price capabilities & legal branding classification
        m["tags"] = remote.get("tags", [])
        m["capabilities"] = remote.get("capabilities", {})
        m["supports_vision"] = remote.get("supports_vision", False)
        m["supports_e2ee"] = remote.get("supports_e2ee", False)
        m["context_tokens"] = remote.get("context_tokens", 0)
        m["privacy"] = remote.get("privacy", "")
        m["is_private_open_weight"] = remote.get("is_private_open_weight", False)
        m["is_proprietary_external"] = remote.get("is_proprietary_external", False)
        m["license_notice"] = remote.get("license_notice", "")

        if m.get("manual_override"):
            skipped_locked += 1
            continue

        if remote["type"] == "chat":
            if remote["input_usd_per_1m"] is not None:
                m["input_usd_per_1m"] = remote["input_usd_per_1m"]
            if remote["output_usd_per_1m"] is not None:
                m["output_usd_per_1m"] = remote["output_usd_per_1m"]
        else:
            if remote["unit_usd"] is not None:
                m["unit_usd"] = remote["unit_usd"]
            if remote["edit_usd"] is not None:
                m["edit_usd"] = remote["edit_usd"]
            if remote["input_usd_per_1m"] is not None:
                m["input_usd_per_1m"] = remote["input_usd_per_1m"]

        m["pricing_synced_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        updated_count += 1

    existing_api_ids = {str(m.get("api_model_id") or "").strip() for m in db.get("models", []) if isinstance(m, dict)}
    if add_missing:
        for aid, remote in parsed_by_id.items():
            if aid in existing_api_ids or aid in matched_live_ids:
                continue
            display = remote["aethel_name"] if remote.get("is_private_open_weight") else remote["venice_name"]
            new_model = {
                "id": "mdl_" + uuid.uuid4().hex[:6],
                "name": display,
                "aethel_name": remote["aethel_name"],
                "api_model_id": aid,
                "type": remote["type"],
                "cost": 1,
                "endpoint_override": "",
                "active": False,  # Bulk-added models ALWAYS default disabled
                "manual_override": False,
                "input_usd_per_1m": remote["input_usd_per_1m"],
                "output_usd_per_1m": remote["output_usd_per_1m"],
                "unit_usd": remote["unit_usd"],
                "edit_usd": remote["edit_usd"],
                "tags": remote.get("tags", []),
                "capabilities": remote.get("capabilities", {}),
                "privacy": remote.get("privacy", ""),
                "is_private_open_weight": remote.get("is_private_open_weight", False),
                "is_proprietary_external": remote.get("is_proprietary_external", False),
                "license_notice": remote.get("license_notice", ""),
                "supports_vision": remote.get("supports_vision", False),
                "supports_e2ee": remote.get("supports_e2ee", False),
                "context_tokens": remote.get("context_tokens", 0),
                "pricing_synced_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            db["models"].append(new_model)
            added_count += 1

    refresh_all_model_costs(db)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.setdefault("settings", {})["pricing_last_sync"] = now_str

    return {
        "success": True,
        "fetched_total": len(parsed_by_id),
        "updated": updated_count,
        "skipped_locked": skipped_locked,
        "added": added_count,
        "synced_at": now_str,
        "catalog_preview": list(parsed_by_id.values())
    }


def estimate_tokens(text_or_messages):
    """Fallback token estimator (~4 chars per token) if API omits usage."""
    if isinstance(text_or_messages, str):
        return max(1, math.ceil(len(text_or_messages) / 4.0))
    total_chars = 0
    if isinstance(text_or_messages, list):
        for m in text_or_messages:
            if not isinstance(m, dict):
                continue
            c = m.get("content", "")
            if isinstance(c, str):
                total_chars += len(c)
            elif isinstance(c, list):
                for part in c:
                    if isinstance(part, dict):
                        if part.get("type") == "text":
                            total_chars += len(str(part.get("text", "")))
                        elif part.get("type") == "image_url":
                            total_chars += 1200  # ~300 tokens per image
                        elif part.get("type") == "file":
                            total_chars += 2000
    return max(1, math.ceil(total_chars / 4.0))


def calculate_token_charge(model_obj, prompt_tokens, completion_tokens, db):
    """
    Compute real token-based cost:
    raw_usd = (prompt_tokens / 1e6) * input_usd + (completion_tokens / 1e6) * output_usd
    credits = max(1, ceil(raw_usd * credit_per_usd * profit_margin))
    """
    cfg = get_pricing_config(db)
    rate = cfg["credit_per_usd"]
    margin = cfg["profit_margin"]
    in_tok = max(0, int(prompt_tokens or 0))
    out_tok = max(0, int(completion_tokens or 0))

    in_usd = model_obj.get("input_usd_per_1m")
    out_usd = model_obj.get("output_usd_per_1m")
    if in_usd is not None or out_usd is not None:
        in_rate = float(in_usd or 0.0)
        out_rate = float(out_usd if out_usd is not None else in_rate)
        raw_usd = (in_tok / 1_000_000.0) * in_rate + (out_tok / 1_000_000.0) * out_rate
        credits = max(1, math.ceil(raw_usd * rate * margin))
        return credits, round(raw_usd, 6)

    base_per_1k = max(1, int(model_obj.get("cost") or 1))
    total_tok = max(1, in_tok + out_tok)
    credits = max(1, math.ceil((total_tok / 1000.0) * base_per_1k))
    raw_usd = round(credits / (rate * margin), 6)
    return credits, raw_usd


def calculate_media_charge(model_obj, count, db, is_edit=False, extra_credits=0):
    """Calculate dynamic unit-based credit cost for image / img2img / video generation."""
    cfg = get_pricing_config(db)
    rate = cfg["credit_per_usd"]
    margin = cfg["profit_margin"]
    qty = max(1, int(count or 1))
    unit_usd = model_obj.get("edit_usd") if (is_edit and model_obj.get("edit_usd") is not None) else model_obj.get("unit_usd")

    if unit_usd is not None and float(unit_usd) > 0:
        per_unit = max(1, math.ceil(float(unit_usd) * rate * margin))
        raw_usd = round(float(unit_usd) * qty, 6)
        return (per_unit * qty) + int(extra_credits or 0), raw_usd

    per_unit = max(1, int(model_obj.get("edit_cost") if is_edit and model_obj.get("edit_cost") else model_obj.get("cost") or 10))
    total_credits = (per_unit * qty) + int(extra_credits or 0)
    raw_usd = round(total_credits / (rate * margin), 6)
    return total_credits, raw_usd


def calculate_audio_charge(model_obj, db, chars=0, duration_seconds=0, units=1):
    """Calculate exact cost & credits for TTS (by chars), ASR (by seconds), Music/SFX & Voice Changer."""
    cfg = get_pricing_config(db)
    rate = cfg["credit_per_usd"]
    margin = cfg["profit_margin"]
    mtype = model_obj.get("type", "tts")
    caps = model_obj.get("capabilities") if isinstance(model_obj.get("capabilities"), dict) else {}

    raw_usd = 0.0
    if mtype == "tts":
        per_1m = model_obj.get("input_usd_per_1m")
        if per_1m is None and model_obj.get("unit_usd") is not None:
            per_1m = float(model_obj["unit_usd"]) * 1000.0
        if per_1m is not None and float(per_1m) > 0:
            raw_usd = (max(1, int(chars or 1)) / 1_000_000.0) * float(per_1m)
        else:
            raw_usd = (max(1, int(chars or 1)) / 1000.0) * 0.005
    elif mtype == "asr":
        per_sec = caps.get("usd_per_second")
        if per_sec is None and model_obj.get("unit_usd") is not None:
            per_sec = float(model_obj["unit_usd"]) / 60.0
        per_sec = float(per_sec or 0.0001)
        secs = max(1.0, float(duration_seconds or 10.0))
        raw_usd = secs * per_sec
    else:  # music / sfx / voice_changer
        per_sec = caps.get("usd_per_second")
        if per_sec is not None and float(per_sec) > 0 and duration_seconds:
            raw_usd = float(per_sec) * max(1.0, float(duration_seconds))
        elif model_obj.get("unit_usd") is not None and float(model_obj["unit_usd"]) > 0:
            raw_usd = float(model_obj["unit_usd"]) * max(1, int(units or 1))
        else:
            raw_usd = 0.05 * max(1, int(units or 1))

    credits = max(1, math.ceil(raw_usd * rate * margin))
    return credits, round(raw_usd, 6)


def audit_venice_pricing(db, api_key=None, apply_fixes=False):
    """
    Compare all existing models in DB against live Venice AI catalog USD pricing.
    Uses the same 5-tier alias/normalization index so all matched models stay accurate.
    """
    key = (api_key or db.get("settings", {}).get("venice_api_key") or "").strip()
    base_url = (db.get("settings", {}).get("api_base_url") or "https://api.venice.ai/api/v1").rstrip("/")
    raw_models, compat_map, err = fetch_venice_live_models(key, base_url=base_url)
    if err:
        return {"success": False, "error": err}

    parsed_by_id = {}
    for entry in raw_models:
        if not isinstance(entry, dict):
            continue
        parsed = parse_venice_model_entry(entry)
        if parsed:
            parsed_by_id[parsed["api_model_id"]] = parsed

    index = build_live_lookup_index(parsed_by_id, compat_map)

    report = []
    mismatches = 0
    fixed_count = 0

    for m in db.get("models", []):
        if not isinstance(m, dict):
            continue
        aid = str(m.get("api_model_id") or "").strip()
        remote = resolve_remote_model(aid, index)
        if not remote:
            report.append({
                "id": m.get("id"), "name": m.get("name"), "api_model_id": aid, "type": m.get("type"),
                "status": "missing_on_venice", "current": "-", "live": "-", "locked": bool(m.get("manual_override"))
            })
            continue

        if m.get("type") == "chat":
            cur_in = m.get("input_usd_per_1m")
            cur_out = m.get("output_usd_per_1m")
            live_in = remote.get("input_usd_per_1m")
            live_out = remote.get("output_usd_per_1m")
            is_diff = (cur_in != live_in) or (cur_out != live_out)
            cur_str = f"${cur_in or 0:.4f} / ${cur_out or 0:.4f}"
            live_str = f"${live_in or 0:.4f} / ${live_out or 0:.4f}"
            if apply_fixes and is_diff and not m.get("manual_override"):
                if live_in is not None:
                    m["input_usd_per_1m"] = live_in
                if live_out is not None:
                    m["output_usd_per_1m"] = live_out
                fixed_count += 1
        else:
            cur_u = m.get("unit_usd")
            live_u = remote.get("unit_usd")
            is_diff = (live_u is not None and cur_u != live_u)
            cur_str = f"${cur_u or 0:.4f}"
            live_str = f"${live_u or 0:.4f}" if live_u is not None else "N/A"
            if apply_fixes and is_diff and not m.get("manual_override"):
                m["unit_usd"] = live_u
                if remote.get("edit_usd") is not None:
                    m["edit_usd"] = remote["edit_usd"]
                fixed_count += 1

        if is_diff:
            mismatches += 1
        status = "locked" if m.get("manual_override") else ("mismatch" if is_diff else "match")
        if apply_fixes and is_diff and not m.get("manual_override"):
            status = "fixed"

        report.append({
            "id": m.get("id"), "name": m.get("name"), "api_model_id": aid, "type": m.get("type"),
            "status": status, "current": cur_str, "live": live_str, "locked": bool(m.get("manual_override"))
        })

    if apply_fixes and fixed_count > 0:
        refresh_all_model_costs(db)
        db.setdefault("settings", {})["pricing_last_sync"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return {
        "success": True,
        "total": len(report),
        "mismatches": mismatches,
        "fixed": fixed_count,
        "report": report
    }
