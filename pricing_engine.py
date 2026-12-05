import math
import re
import uuid
import requests
from datetime import datetime


DEFAULT_CREDIT_PER_USD = 100000
DEFAULT_PROFIT_MARGIN = 1.25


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
    if isinstance(obj, (int, float)) and obj > 0:
        return float(obj)
    if isinstance(obj, dict):
        if "usd" in obj and isinstance(obj["usd"], (int, float)) and obj["usd"] >= 0:
            return float(obj["usd"])
        for preferred in ("generation", "default", "standard", "medium", "1024x1024", "720p", "5s", "edit", "inpaint", "unit", "per_image", "per_second"):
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
    """Parse a single Venice /api/v1/models?type=all entry into normalized pricing metadata."""
    api_id = str(entry.get("id") or "").strip()
    if not api_id:
        return None
    raw_type = str(entry.get("type") or "text").strip().lower()
    if raw_type in ("text", "chat", "code"):
        mtype = "chat"
    elif raw_type in ("image", "inpaint", "upscale"):
        mtype = "image"
    elif raw_type == "video":
        mtype = "video"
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

    in_usd = None
    out_usd = None
    unit_usd = None
    edit_usd = None

    if mtype == "chat":
        in_usd = _find_first_usd(pricing.get("input"))
        out_usd = _find_first_usd(pricing.get("output"))
    elif mtype == "image":
        unit_usd = (
            _find_first_usd(pricing.get("generation"))
            or _find_first_usd(pricing.get("resolutions"))
            or _find_first_usd(pricing.get("quality"))
            or _find_first_usd(pricing.get("unit"))
            or _find_first_usd(pricing)
        )
        edit_usd = _find_first_usd(pricing.get("inpaint")) or _find_first_usd(pricing.get("edit")) or unit_usd
    elif mtype == "video":
        unit_usd = (
            _find_first_usd(pricing.get("generation"))
            or _find_first_usd(pricing.get("durations"))
            or _find_first_usd(pricing.get("resolutions"))
            or _find_first_usd(pricing.get("per_second"))
            or _find_first_usd(pricing)
        )

    return {
        "api_model_id": api_id,
        "venice_name": display_name,
        "type": mtype,
        "privacy": privacy,
        "offline": offline,
        "tags": tags,
        "supports_vision": bool(caps.get("supportsVision", False)),
        "supports_e2ee": bool(caps.get("supportsE2EE", False)),
        "context_tokens": int(spec.get("availableContextTokens") or 0),
        "input_usd_per_1m": round(float(in_usd), 6) if in_usd is not None else None,
        "output_usd_per_1m": round(float(out_usd), 6) if out_usd is not None else None,
        "unit_usd": round(float(unit_usd), 6) if unit_usd is not None else None,
        "edit_usd": round(float(edit_usd), 6) if edit_usd is not None else None,
    }


def compute_model_display_credits(model_obj, db):
    """
    Calculate user-facing integer credit cost dynamically from raw USD * credit_per_usd * profit_margin.
    - For chat models: estimated credits per 1,000 tokens (weighted 500 in + 500 out) & per 1K in / 1K out breakdown.
    - For image/video models: credits per unit generation (and per img2img edit).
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
            out_val = float(out_usd or in_val)
            # Credits per 1,000 tokens (input & output separately + typical 1K avg)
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


def refresh_all_model_costs(db):
    """Recalculate cached integer 'cost' on all models in DB from current USD + rate + margin."""
    for m in db.get("models", []):
        if not isinstance(m, dict):
            continue
        info = compute_model_display_credits(m, db)
        m["cost"] = info["cost"]
        if "edit_cost" in info:
            m["edit_cost"] = info["edit_cost"]


def sync_venice_pricing(db, api_key=None, add_missing=False):
    """
    Fetch active models & live USD prices from Venice AI (/api/v1/models?type=all).
    Updates all matching models in DB unless 'manual_override' is True.
    Optionally appends newly discovered models (inactive by default unless add_missing=True).
    """
    key = (api_key or db.get("settings", {}).get("venice_api_key") or "").strip()
    if not key:
        return {"success": False, "error": "Venice API key is not configured."}

    base_url = (db.get("settings", {}).get("api_base_url") or "https://api.venice.ai/api/v1").rstrip("/")
    url = f"{base_url}/models?type=all"
    headers = {"Authorization": f"Bearer {key}"}

    try:
        r = requests.get(url, headers=headers, timeout=20)
        if r.status_code != 200:
            return {"success": False, "error": f"Venice Models API HTTP {r.status_code}: {r.text[:200]}"}
        payload = r.json() or {}
        raw_models = payload.get("data") if isinstance(payload.get("data"), list) else []
    except Exception as e:
        return {"success": False, "error": f"Venice API connection error: {str(e)}"}

    parsed_by_id = {}
    for entry in raw_models:
        if not isinstance(entry, dict):
            continue
        parsed = parse_venice_model_entry(entry)
        if parsed and not parsed.get("offline"):
            parsed_by_id[parsed["api_model_id"]] = parsed

    updated_count = 0
    skipped_locked = 0
    added_count = 0
    existing_api_ids = set()

    for m in db.setdefault("models", []):
        if not isinstance(m, dict):
            continue
        aid = str(m.get("api_model_id") or "").strip()
        existing_api_ids.add(aid)
        remote = parsed_by_id.get(aid)
        if not remote:
            continue
        if m.get("manual_override"):
            skipped_locked += 1
            # Still update non-price metadata (tags, vision, context)
            m["tags"] = remote.get("tags", [])
            m["supports_vision"] = remote.get("supports_vision", False)
            m["supports_e2ee"] = remote.get("supports_e2ee", False)
            m["context_tokens"] = remote.get("context_tokens", 0)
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

        m["tags"] = remote.get("tags", [])
        m["supports_vision"] = remote.get("supports_vision", False)
        m["supports_e2ee"] = remote.get("supports_e2ee", False)
        m["context_tokens"] = remote.get("context_tokens", 0)
        m["pricing_synced_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        updated_count += 1

    if add_missing:
        for aid, remote in parsed_by_id.items():
            if aid in existing_api_ids:
                continue
            new_model = {
                "id": "mdl_" + uuid.uuid4().hex[:6],
                "name": remote["venice_name"],
                "api_model_id": aid,
                "type": remote["type"],
                "cost": 1,
                "endpoint_override": "",
                "active": False,
                "manual_override": False,
                "input_usd_per_1m": remote["input_usd_per_1m"],
                "output_usd_per_1m": remote["output_usd_per_1m"],
                "unit_usd": remote["unit_usd"],
                "edit_usd": remote["edit_usd"],
                "tags": remote.get("tags", []),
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

    # Fallback when model has no synced USD yet: scale linearly from model.cost per 1k tokens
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

def audit_venice_pricing(db, api_key=None, apply_fixes=False):
    """
    Compare all existing models in DB against live Venice AI (/api/v1/models?type=all) USD pricing.
    Returns a detailed diff report (match, mismatch, missing, locked) and optionally applies fixes.
    """
    key = (api_key or db.get("settings", {}).get("venice_api_key") or "").strip()
    if not key:
        return {"success": False, "error": "Venice API key is not configured."}

    base_url = (db.get("settings", {}).get("api_base_url") or "https://api.venice.ai/api/v1").rstrip("/")
    url = f"{base_url}/models?type=all"
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}

    try:
        r = requests.get(url, headers=headers, timeout=20)
        if r.status_code != 200:
            return {"success": False, "error": f"Venice Models API HTTP {r.status_code}: {r.text[:200]}"}
        payload = r.json() or {}
        raw_models = payload.get("data") if isinstance(payload.get("data"), list) else []
    except Exception as e:
        return {"success": False, "error": f"Venice API connection error: {str(e)}"}

    parsed_by_id = {}
    for entry in raw_models:
        if not isinstance(entry, dict):
            continue
        parsed = parse_venice_model_entry(entry)
        if parsed:
            parsed_by_id[parsed["api_model_id"]] = parsed

    report = []
    mismatches = 0
    fixed_count = 0

    for m in db.get("models", []):
        if not isinstance(m, dict):
            continue
        aid = str(m.get("api_model_id") or "").strip()
        remote = parsed_by_id.get(aid)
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
