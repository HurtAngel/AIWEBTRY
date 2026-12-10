import hashlib
import hmac
import json
import os
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone


DEFAULT_SUBSCRIPTION_PLANS = [
    {
        "id": "free",
        "name": "Aethel Free",
        "price": 0,
        "currency": "TRY",
        "billing_period": "monthly",
        "daily_limit_usd": 0.05,
        "weekly_limit_usd": 0.20,
        "monthly_budget_usd": 0.50,
        "max_reasoning_level": 2,
        "badge": "Free",
        "active": True,
        "sort_order": 1,
        "features": {
            "web_search": True,
            "audio_tts": True,
            "audio_stt": True,
            "audio_music": False,
            "voice_cloning": False,
            "voice_changer": False,
            "image_studio": True,
            "video_studio": False,
            "code_export": True,
            "priority_concurrency": False
        },
        "highlights": [
            "Daily & Weekly Free Quota",
            "Core Assistant & Roleplay",
            "Level 1-2 Reasoning",
            "Voice TTS & Web Search"
        ]
    },
    {
        "id": "plus",
        "name": "Aethel Plus",
        "price": 199,
        "currency": "TRY",
        "billing_period": "monthly",
        "daily_limit_usd": 0.35,
        "weekly_limit_usd": 1.50,
        "monthly_budget_usd": 4.00,
        "max_reasoning_level": 4,
        "badge": "Popular",
        "active": True,
        "sort_order": 2,
        "features": {
            "web_search": True,
            "audio_tts": True,
            "audio_stt": True,
            "audio_music": True,
            "voice_cloning": False,
            "voice_changer": False,
            "image_studio": True,
            "video_studio": False,
            "code_export": True,
            "priority_concurrency": False
        },
        "highlights": [
            "7x Higher Daily & Weekly Quota",
            "Level 1-4 Deep Reasoning",
            "Music & SFX + ZIP Project Export",
            "Advanced Web & Identity Research"
        ]
    },
    {
        "id": "pro",
        "name": "Aethel Pro",
        "price": 499,
        "currency": "TRY",
        "billing_period": "monthly",
        "daily_limit_usd": 1.00,
        "weekly_limit_usd": 4.50,
        "monthly_budget_usd": 12.00,
        "max_reasoning_level": 6,
        "badge": "Pro",
        "active": True,
        "sort_order": 3,
        "features": {
            "web_search": True,
            "audio_tts": True,
            "audio_stt": True,
            "audio_music": True,
            "voice_cloning": True,
            "voice_changer": True,
            "image_studio": True,
            "video_studio": True,
            "code_export": True,
            "priority_concurrency": True
        },
        "highlights": [
            "20x High Daily & Weekly Quota",
            "Level 1-6 Full Reasoning (Inferno)",
            "Voice Cloning, Voice Changer & Video",
            "Priority Multi-Chat Concurrency"
        ]
    },
    {
        "id": "ultra",
        "name": "Aethel Ultra",
        "price": 1199,
        "currency": "TRY",
        "billing_period": "monthly",
        "daily_limit_usd": 2.50,
        "weekly_limit_usd": 12.00,
        "monthly_budget_usd": 32.00,
        "max_reasoning_level": 6,
        "badge": "Ultra",
        "active": True,
        "sort_order": 4,
        "features": {
            "web_search": True,
            "audio_tts": True,
            "audio_stt": True,
            "audio_music": True,
            "voice_cloning": True,
            "voice_changer": True,
            "image_studio": True,
            "video_studio": True,
            "code_export": True,
            "priority_concurrency": True
        },
        "highlights": [
            "50x+ Maximum Daily & Weekly Quota",
            "All Active Models & Studios",
            "Level 6 Full-Capacity Research",
            "Priority Billing & Support"
        ]
    }
]


def _utc_now():
    return datetime.now(timezone.utc)


def _parse_iso(ts_str):
    if not ts_str or not isinstance(ts_str, str):
        return None
    try:
        clean = ts_str.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(clean)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def ensure_plans_and_bank_settings(db):
    """Seed default editable subscription plans & external bank webhook credentials."""
    if not isinstance(db.get("subscription_plans"), list) or len(db["subscription_plans"]) == 0:
        db["subscription_plans"] = json.loads(json.dumps(DEFAULT_SUBSCRIPTION_PLANS))
    else:
        def_map = {p["id"]: p for p in DEFAULT_SUBSCRIPTION_PLANS}
        for p in db["subscription_plans"]:
            if not isinstance(p, dict):
                continue
            d_ref = def_map.get(str(p.get("id", "")).lower(), {})
            p.setdefault("features", {})
            p.setdefault("highlights", [])
            p.setdefault("currency", "TRY")
            p.setdefault("billing_period", "monthly")
            p.setdefault("active", True)
            p.setdefault("max_reasoning_level", 2)
            monthly_val = float(p.get("monthly_budget_usd", d_ref.get("monthly_budget_usd", 0.50)) or 0.50)
            if p.get("daily_limit_usd") is None:
                p["daily_limit_usd"] = round(float(d_ref.get("daily_limit_usd", max(0.01, monthly_val / 15.0))), 6)
            if p.get("weekly_limit_usd") is None:
                p["weekly_limit_usd"] = round(float(d_ref.get("weekly_limit_usd", max(0.05, monthly_val / 3.5))), 6)

    if not isinstance(db.get("billing_sessions"), dict):
        db["billing_sessions"] = {}
    if not isinstance(db.get("billing_events"), list):
        db["billing_events"] = []

    settings = db.setdefault("settings", {})
    env_secret = os.getenv("BANK_WEBHOOK_SECRET", "").strip()
    env_api_key = os.getenv("BANK_API_KEY", "").strip()
    env_bank_url = os.getenv("BANK_SITE_URL", "").strip().rstrip("/")
    env_checkout_path = os.getenv("BANK_CHECKOUT_PATH", "").strip()

    if not str(settings.get("bank_webhook_secret") or "").strip():
        settings["bank_webhook_secret"] = env_secret or ("whsec_" + secrets.token_hex(24))
    if not str(settings.get("bank_api_key") or "").strip():
        settings["bank_api_key"] = env_api_key or ("bk_live_" + secrets.token_hex(24))
    if not str(settings.get("bank_site_url") or "").strip():
        settings["bank_site_url"] = env_bank_url
    if not str(settings.get("bank_checkout_path") or "").strip():
        settings["bank_checkout_path"] = env_checkout_path or "/checkout"


def sync_bank_settings_from_env(db):
    """Apply BANK_* environment variables when explicitly provided and not overridden in Admin UI."""
    ensure_plans_and_bank_settings(db)
    settings = db.setdefault("settings", {})
    env_secret = os.getenv("BANK_WEBHOOK_SECRET", "").strip()
    env_api_key = os.getenv("BANK_API_KEY", "").strip()
    env_bank_url = os.getenv("BANK_SITE_URL", "").strip().rstrip("/")
    env_checkout_path = os.getenv("BANK_CHECKOUT_PATH", "").strip()

    if env_bank_url and not settings.get("bank_config_manual"):
        settings["bank_site_url"] = env_bank_url
    if env_checkout_path and not settings.get("bank_config_manual"):
        settings["bank_checkout_path"] = env_checkout_path
    if env_secret and not settings.get("bank_secrets_rotated"):
        settings["bank_webhook_secret"] = env_secret
    if env_api_key and not settings.get("bank_secrets_rotated"):
        settings["bank_api_key"] = env_api_key


def get_plan_by_id(db, plan_id):
    plans = db.get("subscription_plans") or DEFAULT_SUBSCRIPTION_PLANS
    pid = str(plan_id or "free").strip().lower()
    found = next((p for p in plans if isinstance(p, dict) and str(p.get("id", "")).lower() == pid), None)
    if found:
        return found
    return plans[0] if plans else DEFAULT_SUBSCRIPTION_PLANS[0]


def get_public_plans(db):
    plans = [p for p in (db.get("subscription_plans") or DEFAULT_SUBSCRIPTION_PLANS) if isinstance(p, dict) and p.get("active", True)]
    plans.sort(key=lambda x: int(x.get("sort_order", 99)))
    out = []
    for p in plans:
        out.append({
            "id": p.get("id"),
            "name": p.get("name"),
            "price": float(p.get("price", 0)),
            "currency": p.get("currency", "TRY"),
            "billing_period": p.get("billing_period", "monthly"),
            "max_reasoning_level": int(p.get("max_reasoning_level", 2)),
            "badge": p.get("badge", ""),
            "features": dict(p.get("features") or {}),
            "highlights": list(p.get("highlights") or []),
            "active": bool(p.get("active", True))
        })
    return out


def ensure_user_subscription(user, db):
    """Initialize & roll over daily, weekly, and monthly billing cycles for a user cleanly."""
    if not isinstance(user, dict):
        return None
    ensure_plans_and_bank_settings(db)
    now = _utc_now()
    sub = user.get("subscription")
    if not isinstance(sub, dict):
        sub = {
            "plan_id": "free",
            "status": "active",
            "auto_renew": False,
            "period_start": now.isoformat(),
            "period_end": (now + timedelta(days=30)).isoformat(),
            "daily_reset_at": (now + timedelta(days=1)).isoformat(),
            "weekly_reset_at": (now + timedelta(days=7)).isoformat(),
            "daily_spent_usd": 0.0,
            "weekly_spent_usd": 0.0,
            "cycle_spent_usd": 0.0,
            "bonus_usd": 0.0,
            "legacy_migrated": True,
            "external_customer_id": "",
            "external_subscription_id": ""
        }
        user["subscription"] = sub

    # One-time gentle legacy credit bridge ONLY for non-free paid users (never inflate free users)
    if not sub.get("legacy_migrated"):
        sub["legacy_migrated"] = True
        try:
            old_credits = int(user.get("credits") or 0)
            rate = max(1, int(float(db.get("settings", {}).get("credit_per_usd", 100000) or 100000)))
            if old_credits > 50 and user.get("role") != "admin" and str(sub.get("plan_id", "free")).lower() != "free":
                bridge_usd = min(50.0, round(old_credits / float(rate), 4))
                if bridge_usd > 0:
                    sub["bonus_usd"] = round(float(sub.get("bonus_usd", 0.0)) + bridge_usd, 6)
        except Exception:
            pass

    sub.setdefault("plan_id", "free")
    sub.setdefault("status", "active")
    sub.setdefault("daily_spent_usd", 0.0)
    sub.setdefault("weekly_spent_usd", 0.0)
    sub.setdefault("cycle_spent_usd", 0.0)
    sub.setdefault("bonus_usd", 0.0)
    sub.setdefault("auto_renew", sub.get("plan_id") != "free")

    # Daily rolling reset
    d_reset = _parse_iso(sub.get("daily_reset_at"))
    if not d_reset:
        sub["daily_reset_at"] = (now + timedelta(days=1)).isoformat()
    elif now >= d_reset:
        sub["daily_spent_usd"] = 0.0
        sub["daily_reset_at"] = (now + timedelta(days=1)).isoformat()

    # Weekly rolling reset
    w_reset = _parse_iso(sub.get("weekly_reset_at"))
    if not w_reset:
        sub["weekly_reset_at"] = (now + timedelta(days=7)).isoformat()
    elif now >= w_reset:
        sub["weekly_spent_usd"] = 0.0
        sub["weekly_reset_at"] = (now + timedelta(days=7)).isoformat()

    # Monthly billing cycle reset
    p_end = _parse_iso(sub.get("period_end"))
    if not p_end:
        sub["period_start"] = now.isoformat()
        sub["period_end"] = (now + timedelta(days=30)).isoformat()
    elif now >= p_end:
        if sub.get("status") == "canceled" and sub.get("plan_id") != "free":
            sub["plan_id"] = "free"
            sub["status"] = "active"
            sub["auto_renew"] = False
        sub["cycle_spent_usd"] = 0.0
        sub["period_start"] = now.isoformat()
        sub["period_end"] = (now + timedelta(days=30)).isoformat()

    return sub


def get_user_quota_summary(user, db, include_internal=False):
    """
    Compute user's subscription tier & daily/weekly usage percentages.
    Weekly limit is a hard cap: if weekly quota is exhausted, daily quota does NOT renew until weekly reset.
    Regular users ONLY see remaining/used percentages (no raw tokens or USD amounts).
    """
    if not isinstance(user, dict):
        return {
            "plan_id": "free",
            "plan_name": "Aethel Free",
            "used_percent": 0.0,
            "remaining_percent": 100.0,
            "daily_remaining_percent": 100.0,
            "weekly_remaining_percent": 100.0,
            "weekly_exhausted": False,
            "max_reasoning_level": 2,
            "features": {}
        }

    is_admin = (user.get("role") == "admin")
    sub = ensure_user_subscription(user, db)
    if is_admin:
        all_true = {k: True for k in DEFAULT_SUBSCRIPTION_PLANS[2]["features"].keys()}
        out = {
            "is_admin": True,
            "plan_id": "admin",
            "plan_name": "Admin",
            "status": "active",
            "used_percent": 0.0,
            "remaining_percent": 100.0,
            "daily_remaining_percent": 100.0,
            "weekly_remaining_percent": 100.0,
            "weekly_exhausted": False,
            "max_reasoning_level": 6,
            "daily_reset_at": sub.get("daily_reset_at", ""),
            "weekly_reset_at": sub.get("weekly_reset_at", ""),
            "period_end": sub.get("period_end", ""),
            "features": all_true,
        }
        if include_internal:
            out["cycle_spent_usd"] = round(float(sub.get("cycle_spent_usd", 0.0)), 6)
            out["daily_spent_usd"] = round(float(sub.get("daily_spent_usd", 0.0)), 6)
            out["weekly_spent_usd"] = round(float(sub.get("weekly_spent_usd", 0.0)), 6)
            out["daily_limit_usd"] = 999999.0
            out["weekly_limit_usd"] = 999999.0
            out["total_budget_usd"] = 999999.0
        return out

    plan = get_plan_by_id(db, sub.get("plan_id", "free"))
    daily_limit = max(0.0001, float(plan.get("daily_limit_usd", 0.05) or 0.05))
    weekly_limit = max(daily_limit, float(plan.get("weekly_limit_usd", 0.20) or 0.20))
    base_budget = max(weekly_limit, float(plan.get("monthly_budget_usd", 0.50) or 0.50))
    bonus = max(0.0, float(sub.get("bonus_usd", 0.0) or 0.0))
    total_budget = base_budget + bonus

    daily_spent = max(0.0, float(sub.get("daily_spent_usd", 0.0) or 0.0))
    weekly_spent = max(0.0, float(sub.get("weekly_spent_usd", 0.0) or 0.0))
    cycle_spent = max(0.0, float(sub.get("cycle_spent_usd", 0.0) or 0.0))

    daily_rem_usd = max(0.0, daily_limit - daily_spent)
    weekly_rem_usd = max(0.0, weekly_limit - weekly_spent)
    weekly_exhausted = (weekly_rem_usd <= 1e-9)

    weekly_rem_pct = round(max(0.0, min(100.0, (weekly_rem_usd / weekly_limit) * 100.0)), 2)
    if weekly_exhausted:
        # Weekly cap exhausted -> daily does NOT renew/unlock until weekly reset
        daily_rem_pct = 0.0
    else:
        effective_daily_rem = min(daily_rem_usd, weekly_rem_usd)
        daily_rem_pct = round(max(0.0, min(100.0, (effective_daily_rem / daily_limit) * 100.0)), 2)

    rem_pct = round(min(daily_rem_pct, weekly_rem_pct), 2)
    used_pct = round(max(0.0, 100.0 - rem_pct), 2)

    out = {
        "is_admin": False,
        "plan_id": plan.get("id", "free"),
        "plan_name": plan.get("name", "Aethel Free"),
        "badge": plan.get("badge", ""),
        "status": sub.get("status", "active"),
        "used_percent": used_pct,
        "remaining_percent": rem_pct,
        "daily_remaining_percent": daily_rem_pct,
        "weekly_remaining_percent": weekly_rem_pct,
        "weekly_exhausted": weekly_exhausted,
        "max_reasoning_level": int(plan.get("max_reasoning_level", 2)),
        "daily_reset_at": sub.get("daily_reset_at", ""),
        "weekly_reset_at": sub.get("weekly_reset_at", ""),
        "period_start": sub.get("period_start", ""),
        "period_end": sub.get("period_end", ""),
        "features": dict(plan.get("features") or {}),
    }
    if include_internal:
        rate = max(1, int(float(db.get("settings", {}).get("credit_per_usd", 100000) or 100000)))
        out["daily_spent_usd"] = round(daily_spent, 6)
        out["weekly_spent_usd"] = round(weekly_spent, 6)
        out["cycle_spent_usd"] = round(cycle_spent, 6)
        out["daily_limit_usd"] = round(daily_limit, 6)
        out["weekly_limit_usd"] = round(weekly_limit, 6)
        out["daily_limit_credits"] = int(round(daily_limit * rate))
        out["weekly_limit_credits"] = int(round(weekly_limit * rate))
        out["monthly_budget_usd"] = round(base_budget, 6)
        out["bonus_usd"] = round(bonus, 6)
        out["total_budget_usd"] = round(total_budget, 6)
    return out


def clamp_reasoning_level(user, db, requested_level):
    """Clamp requested 1..6 reasoning level to the user's current plan limit."""
    try:
        lvl = int(requested_level or 1)
    except Exception:
        lvl = 1
    lvl = max(1, min(6, lvl))
    if user and user.get("role") == "admin":
        return lvl
    q = get_user_quota_summary(user, db, include_internal=False)
    max_lvl = max(1, min(6, int(q.get("max_reasoning_level", 2))))
    return min(lvl, max_lvl)


def preflight_check_quota(user, db, model_obj=None, feature_key=None, reasoning_level=None):
    """Verify model access, plan feature access, and positive daily & weekly remaining % quota."""
    if not user:
        return False, "User not found."
    if user.get("role") == "admin":
        return True, None

    if model_obj:
        allowed = user.get("allowed_models", ["*"])
        if "*" not in allowed and model_obj.get("id") not in allowed and model_obj.get("api_model_id") not in allowed:
            return False, db.get("settings", {}).get("unauthorized_model_warning", "You do not have access to this model.")

    quota = get_user_quota_summary(user, db, include_internal=False)
    if quota.get("weekly_exhausted") or quota.get("weekly_remaining_percent", 0.0) <= 0.0:
        return False, "Your weekly usage quota (100%) is exhausted. Daily quota will not renew until the weekly reset; you can upgrade your plan from Subscriptions."
    if quota.get("daily_remaining_percent", 0.0) <= 0.0 or quota.get("remaining_percent", 0.0) <= 0.0:
        return False, "Your daily usage quota (100%) is exhausted. It will reset tomorrow, or you can upgrade your plan from Subscriptions."

    if feature_key:
        feats = quota.get("features") or {}
        if feature_key in feats and not feats[feature_key]:
            return False, f"This feature ({feature_key}) is not included in your current '{quota.get('plan_name')}' plan."

    if reasoning_level is not None:
        try:
            lvl = int(reasoning_level)
        except Exception:
            lvl = 1
        max_lvl = int(quota.get("max_reasoning_level", 2))
        if lvl > max_lvl:
            return False, f"Level {lvl} Reasoning requires a higher subscription tier (Current limit: Level {max_lvl})."

    return True, None


def record_usage_usd(user, db, raw_usd, apply_margin=True):
    """Deduct hidden USD budget from daily, weekly, and monthly subscription counters (applies profit_margin multiplier)."""
    if not isinstance(user, dict):
        return 0.0
    sub = ensure_user_subscription(user, db)
    raw = max(0.0, float(raw_usd or 0.0))
    if raw <= 0.0:
        return 0.0
    margin = 1.0
    if apply_margin:
        try:
            margin = max(1.0, float(db.get("settings", {}).get("profit_margin", 1.25) or 1.25))
        except Exception:
            margin = 1.25
    effective = raw * margin
    if user.get("role") != "admin":
        sub["daily_spent_usd"] = round(float(sub.get("daily_spent_usd", 0.0)) + effective, 6)
        sub["weekly_spent_usd"] = round(float(sub.get("weekly_spent_usd", 0.0)) + effective, 6)
        sub["cycle_spent_usd"] = round(float(sub.get("cycle_spent_usd", 0.0)) + effective, 6)
    return round(effective, 6)


def create_checkout_intent(db, username, plan_id, return_url=""):
    """
    Create a signed checkout intent session for integration with the external Bank website.
    """
    ensure_plans_and_bank_settings(db)
    plan = get_plan_by_id(db, plan_id)
    if not plan:
        return None, "Seçilen plan bulunamadı."

    session_id = "chk_" + uuid.uuid4().hex[:16]
    created_at = _utc_now()
    expires_at = created_at + timedelta(hours=2)
    amount = float(plan.get("price", 0))
    currency = str(plan.get("currency", "TRY")).upper()
    secret = str(db.get("settings", {}).get("bank_webhook_secret") or "")

    sig_payload = f"{session_id}|{username}|{plan['id']}|{amount:.2f}|{currency}|{expires_at.isoformat()}"
    signature = hmac.new(secret.encode("utf-8"), sig_payload.encode("utf-8"), hashlib.sha256).hexdigest()

    intent = {
        "session_id": session_id,
        "username": username,
        "plan_id": plan["id"],
        "plan_name": plan.get("name"),
        "amount": amount,
        "currency": currency,
        "status": "pending",
        "signature": signature,
        "return_url": return_url,
        "created_at": created_at.isoformat(),
        "expires_at": expires_at.isoformat()
    }
    sessions = db.setdefault("billing_sessions", {})
    sessions[session_id] = intent
    # Keep newest 500 sessions
    if len(sessions) > 500:
        oldest_keys = list(sessions.keys())[:-500]
        for k in oldest_keys:
            sessions.pop(k, None)

    bank_url = str(db.get("settings", {}).get("bank_site_url") or "").strip().rstrip("/")
    checkout_path = "/" + str(db.get("settings", {}).get("bank_checkout_path") or "/checkout").strip().lstrip("/")
    checkout_url = ""
    if bank_url:
        from urllib.parse import urlencode
        qs = urlencode({
            "session_id": session_id,
            "plan_id": plan["id"],
            "plan_name": plan.get("name"),
            "amount": f"{amount:.2f}",
            "currency": currency,
            "username": username,
            "sig": signature,
            "expires_at": expires_at.isoformat(),
            "return_url": return_url
        })
        checkout_url = f"{bank_url}{checkout_path}?{qs}"

    return {
        "session_id": session_id,
        "plan_id": plan["id"],
        "plan_name": plan.get("name"),
        "amount": amount,
        "currency": currency,
        "status": "pending",
        "signature": signature,
        "expires_at": expires_at.isoformat(),
        "checkout_url": checkout_url
    }, None


def verify_webhook_signature(raw_body_bytes, signature_header, timestamp_header, secret):
    """
    Constant-time HMAC-SHA256 verification for incoming External Bank webhooks.
    Supports `X-Bank-Signature: <hex>` or `sha256=<hex>` over either `f"{ts}.{body}"` (if timestamp provided) or raw body.
    """
    if not secret or not signature_header:
        return False
    sig = str(signature_header).strip()
    if sig.lower().startswith("sha256="):
        sig = sig[7:].strip()
    if not sig:
        return False

    body_bytes = raw_body_bytes if isinstance(raw_body_bytes, (bytes, bytearray)) else str(raw_body_bytes or "").encode("utf-8")
    sec_bytes = str(secret).encode("utf-8")

    if timestamp_header:
        try:
            ts_int = int(float(str(timestamp_header).strip()))
            if abs(time.time() - ts_int) > 600:
                return False
        except Exception:
            return False
        signed_msg = f"{timestamp_header}.".encode("utf-8") + body_bytes
        expected_ts = hmac.new(sec_bytes, signed_msg, hashlib.sha256).hexdigest()
        if hmac.compare_digest(expected_ts, sig):
            return True

    expected_raw = hmac.new(sec_bytes, body_bytes, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected_raw, sig)


def process_bank_webhook_event(db, event_payload):
    """
    Idempotently apply external Bank billing events (`payment.succeeded`, `payment.failed`,
    `checkout.canceled`, `checkout.expired`, `subscription.activated`, `subscription.renewed`,
    `subscription.canceled`, `payment.refunded`, `topup.succeeded`).
    """
    if not isinstance(event_payload, dict):
        return False, "Invalid JSON payload."
    ensure_plans_and_bank_settings(db)

    event_id = str(event_payload.get("event_id") or "").strip()
    event_type = str(event_payload.get("event") or event_payload.get("type") or "").strip().lower()
    if not event_type:
        raw_status = str(event_payload.get("status") or "").strip().lower()
        status_map = {
            "completed": "payment.succeeded",
            "succeeded": "payment.succeeded",
            "failed": "payment.failed",
            "canceled": "checkout.canceled",
            "cancelled": "checkout.canceled",
            "expired": "checkout.expired",
        }
        event_type = status_map.get(raw_status, "")
    session_id = str(event_payload.get("session_id") or "").strip()

    if not event_type:
        return False, "Missing event type."

    events_log = db.setdefault("billing_events", [])
    if event_id and any(isinstance(e, dict) and e.get("event_id") == event_id for e in events_log):
        return True, {"idempotent": True, "event_id": event_id}

    session = db.get("billing_sessions", {}).get(session_id) if session_id else None
    username = str(event_payload.get("username") or (session.get("username") if session else "") or "").strip()
    plan_id = str(event_payload.get("plan_id") or (session.get("plan_id") if session else "") or "").strip()

    user = db.get("users", {}).get(username)
    if not user:
        return False, "Target user not found."

    sub = ensure_user_subscription(user, db)
    now = _utc_now()
    result_status = sub.get("status", "active")

    if event_type in ("payment.succeeded", "subscription.activated", "subscription.renewed"):
        if session and session.get("status") == "completed" and event_type == "payment.succeeded":
            return True, {
                "idempotent": True,
                "event_id": event_id,
                "session_id": session_id,
                "username": username,
                "plan_id": sub.get("plan_id"),
                "status": sub.get("status"),
            }
        if not plan_id:
            plan_id = sub.get("plan_id", "plus")
        plan = get_plan_by_id(db, plan_id)
        sub["plan_id"] = plan["id"]
        sub["status"] = "active"
        sub["auto_renew"] = bool(event_payload.get("auto_renew", True))
        sub["cycle_spent_usd"] = 0.0
        sub["period_start"] = now.isoformat()
        sub["period_end"] = (now + timedelta(days=30)).isoformat()
        if event_payload.get("external_customer_id"):
            sub["external_customer_id"] = str(event_payload["external_customer_id"])
        if event_payload.get("external_subscription_id"):
            sub["external_subscription_id"] = str(event_payload["external_subscription_id"])
        if session:
            session["status"] = "completed"
            session["completed_at"] = now.isoformat()
            if event_payload.get("dekont_no"):
                session["dekont_no"] = str(event_payload["dekont_no"])
        result_status = sub["status"]
    elif event_type == "topup.succeeded":
        add_usd = float(event_payload.get("bonus_usd") or 0.0)
        if add_usd > 0:
            sub["bonus_usd"] = round(float(sub.get("bonus_usd", 0.0)) + add_usd, 6)
        if session:
            session["status"] = "completed"
        result_status = sub.get("status", "active")
    elif event_type in ("payment.failed", "checkout.failed", "checkout.canceled", "checkout.expired"):
        target_status = "canceled" if event_type == "checkout.canceled" else ("expired" if event_type == "checkout.expired" else "failed")
        if session and session.get("status") not in ("completed", "refunded"):
            session["status"] = target_status
            session["failure_reason"] = str(event_payload.get("reason") or "")[:300]
            session["updated_at"] = now.isoformat()
        result_status = target_status
    elif event_type in ("subscription.canceled", "payment.refunded"):
        sub["auto_renew"] = False
        sub["status"] = "canceled"
        if event_type == "payment.refunded" or event_payload.get("immediate"):
            sub["plan_id"] = "free"
            sub["status"] = "active"
            sub["cycle_spent_usd"] = 0.0
        if session:
            session["status"] = "refunded" if event_type == "payment.refunded" else "canceled"
        result_status = sub["status"]
    else:
        return False, f"Unsupported event type: {event_type}"

    resolved_event_id = event_id or ("evt_" + uuid.uuid4().hex[:12])
    events_log.append({
        "event_id": resolved_event_id,
        "event_type": event_type,
        "username": username,
        "plan_id": sub.get("plan_id"),
        "session_id": session_id,
        "processed_at": now.isoformat()
    })
    if len(events_log) > 1000:
        db["billing_events"] = events_log[-1000:]

    return True, {
        "event_id": resolved_event_id,
        "username": username,
        "plan_id": sub.get("plan_id"),
        "status": result_status,
        "session_status": session.get("status") if session else result_status,
    }
