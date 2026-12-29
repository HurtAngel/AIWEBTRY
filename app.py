import os
import re
import sys
import json
import ast
import html
import math
import uuid
import time
import hmac
import zlib
import base64
import socket
import ipaddress
import queue
import zipfile
import threading
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from functools import wraps
from io import BytesIO
from urllib.parse import urlparse, urljoin, parse_qs, urlencode, urlunparse
from flask import Flask, render_template, request, jsonify, session, send_file, send_from_directory, Response, make_response, stream_with_context
from dotenv import load_dotenv

import security_utils
import pricing_engine
import subscription_engine
import audio_engine
import attachment_store
import pdf_engine
import local_fs_tools
import web_media_engine
import group_rp_engine
import safety_engine

try:
    import psycopg2
except ImportError:
    psycopg2 = None

load_dotenv()
load_dotenv(".env.local", override=False)

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "aethel-rp-studio-secret-key-2026")
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=365)

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_FILE = os.getenv("AETHEL_DB_FILE", "").strip() or os.path.join(BASE_DIR, "db.json")
LEGACY_MEDIA_DIR = os.path.join(BASE_DIR, "static", "media")
MEDIA_DIR = os.path.join(BASE_DIR, "private_media")
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DATABASE_URL2 = os.getenv("DATABASE_URL2", "").strip()
os.makedirs(MEDIA_DIR, exist_ok=True)
if os.path.exists(LEGACY_MEDIA_DIR):
    for _fn in os.listdir(LEGACY_MEDIA_DIR):
        _src = os.path.join(LEGACY_MEDIA_DIR, _fn)
        _dst = os.path.join(MEDIA_DIR, _fn)
        if os.path.isfile(_src) and not os.path.exists(_dst):
            try:
                os.replace(_src, _dst)
            except Exception:
                pass

db_lock = threading.RLock()

DEFAULT_FIRECRAWL_API_KEY = "fc-cfb449d844644bd580adac9251e0bada"
_RETIRED_FIRECRAWL_KEYS = {"fc-e97a31147c9840c3a399c38e394aecf8"}


def _pick_active_firecrawl_key(*candidates):
    for cand in candidates:
        s = str(cand or "").strip()
        if s and s not in _RETIRED_FIRECRAWL_KEYS:
            return s
    return DEFAULT_FIRECRAWL_API_KEY


def get_default_db():
    return {
        "settings": {
            "site_title": "Aethel",
            "site_subtitle": "Next-Gen Roleplay & Creative Studio",
            "welcome_message": "Welcome to Aethel! Pick a character or create a new world.",
            "api_base_url": "https://api.venice.ai/api/v1",
            "chat_endpoint": "https://api.venice.ai/api/v1/chat/completions",
            "image_endpoint": "https://api.venice.ai/api/v1/image/generate",
            "image_edit_endpoint": "https://api.venice.ai/api/v1/image/edit",
            "image_upscale_endpoint": "https://api.venice.ai/api/v1/image/upscale",
            "video_endpoint": "https://api.venice.ai/api/v1/video/queue",
            "venice_api_key": os.getenv("VENICE_API_KEY", ""),
            "firecrawl_api_key": _pick_active_firecrawl_key(os.getenv("FIRECRAWL_API_KEY", "")),
            "credit_per_usd": str(pricing_engine.DEFAULT_CREDIT_PER_USD),
            "profit_margin": str(pricing_engine.DEFAULT_PROFIT_MARGIN),
            "pricing_auto_sync_hours": "0",
            "pricing_last_sync": "",
            "max_images_per_turn": "4",
            "default_register_credits": "10000",
            "default_char_limit": "3",
            "default_train_limit": "1",
            "allow_registration": "true",
            "maintenance_mode": "false",
            "no_credit_warning": "Insufficient credits! Please contact an administrator.",
            "limit_reached_warning": "Creation/training quota reached for your account.",
            "unauthorized_model_warning": "You do not have permission to use this AI model.",
            "bypass_422_base_credit": "85",
            "bypass_422_prompt": "heavily blur and pixelate the face, strong gaussian blur over the face and eyes, keep the rest of the image and body unchanged",
            "rp_system_prefix": (
                "Sen üst düzey, yaratıcı ve sansürsüz bir rol yapma (Roleplay) yapay zekasısın. "
                "Karakterin kişiliğine sıkı sıkıya bağlı kal. Aksiyonları *yıldız içinde*, "
                "konuşmaları ise doğal diyalog olarak yaz. Asla yapay zeka olduğunu belli etme "
                "ve kullanıcının yerine konuşma."
            ),
            "summarizer_model_id": "venice-uncensored",
            "memory_trigger_count": "10",
            "memory_keep_recent": "4",
            "summarizer_prompt": (
                "Aşağıdaki rol yapma sohbet geçmişini ve mevcut özeti oku. Önemli olayları, "
                "karakter ilişkilerini, verilen sözleri, mekan değişimlerini ve kritik detayları "
                "hiçbir önemli veriyi kaçırmadan maddeler halinde Türkçe olarak özetle. "
                "Gereksiz selamlaşmaları atla."
            ),
            "default_temperature": "0.85",
            "default_max_tokens": "600",
            "demo_fallback_when_no_key": "false",
            "ui_btn_send": "Send",
            "ui_btn_generate_img": "Generate Image",
            "ui_btn_generate_vid": "Generate Video",
            "vm_timeout_seconds": "120",
            "vm_ram_mb": "64",
            "vm_cpu_limit": "0.01"
        },
        "users": {
            "Admin": {
                "username": "Admin",
                "password_hash": security_utils.hash_secret("456456456"),
                "role": "admin",
                "credits": 999999,
                "char_limit": 9999,
                "train_limit": 9999,
                "allowed_models": ["*"],
                "persona_name": "Admin",
                "persona_desc": "System Administrator.",
                "show_in_directory": True,
                "preferences": {},
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
            }
        },
        "models": [],
        "characters": [],
        "trained_models": [],
        "chats": {},
        "assistant_chats": {},
        "media": {},
        "global_chat": [],
        "dms": {},
        "dm_groups": {},
        "device_tokens": {},
        "usage_logs": [],
        "subscription_plans": json.loads(json.dumps(subscription_engine.DEFAULT_SUBSCRIPTION_PLANS)),
        "billing_sessions": {},
        "billing_events": [],
    }


DB = get_default_db()


def clean_media_path(url_or_path):
    if not url_or_path or not isinstance(url_or_path, str):
        return ""
    if url_or_path.startswith("data:"):
        return url_or_path
    return url_or_path.split("?")[0].split("#")[0].strip()


def ensure_db_compatibility(loaded):
    default = get_default_db()
    if not isinstance(loaded, dict):
        return default

    for k, v in default.items():
        if k not in loaded or not isinstance(loaded[k], type(v)):
            loaded[k] = v

    for sk, sv in default["settings"].items():
        if sk not in loaded["settings"]:
            loaded["settings"][sk] = sv

    # Clean up any legacy Nexus / AETHER branding back to Aethel across user-facing settings
    for sk, sv in list(loaded["settings"].items()):
        if isinstance(sv, str):
            kl = str(sk).lower()
            if any(sec in kl for sec in ("key", "secret", "endpoint", "url")):
                continue
            cleaned_v = re.sub(r"\bnexus\b", "Aethel", sv, flags=re.IGNORECASE)
            cleaned_v = re.sub(r"\baether\b", "Aethel", cleaned_v, flags=re.IGNORECASE)
            loaded["settings"][sk] = cleaned_v

    sub_v = str(loaded["settings"].get("site_subtitle") or "")
    if any(w in sub_v.lower() for w in ("yeni nesil", "rol yapma", "yaratıcı", "stüdyo")):
        loaded["settings"]["site_subtitle"] = "Next-Gen AI Assistant & Creative Studio"
    wel_v = str(loaded["settings"].get("welcome_message") or "")
    if any(w in wel_v.lower() for w in ("hoş geldin", "karakter", "yarat")):
        loaded["settings"]["welcome_message"] = "Welcome to Aethel! Start a chat or explore the studio."

    if loaded["settings"].get("image_endpoint") == "https://api.venice.ai/api/v1/images/generations":
        loaded["settings"]["image_endpoint"] = "https://api.venice.ai/api/v1/image/generate"

    cur_fc_key = str(loaded["settings"].get("firecrawl_api_key") or "").strip()
    if not cur_fc_key or cur_fc_key in _RETIRED_FIRECRAWL_KEYS:
        loaded["settings"]["firecrawl_api_key"] = _pick_active_firecrawl_key(os.getenv("FIRECRAWL_API_KEY", ""))

    subscription_engine.ensure_plans_and_bank_settings(loaded)
    subscription_engine.sync_bank_settings_from_env(loaded)

    if "Admin" not in loaded["users"]:
        loaded["users"]["Admin"] = default["users"]["Admin"]
    else:
        loaded["users"]["Admin"]["role"] = "admin"

    # Module 2: One-time safe migration from plaintext passwords to bcrypt hashes
    security_utils.migrate_users_security(loaded)

    for u_obj in loaded["users"].values():
        if isinstance(u_obj, dict):
            subscription_engine.ensure_user_subscription(u_obj, loaded)
            u_obj.setdefault("assistant_custom_instructions", "")
            mem = u_obj.get("assistant_memory")
            if not isinstance(mem, dict):
                u_obj["assistant_memory"] = {"enabled": False, "content": "", "max_chars": 1000}
            else:
                mem.setdefault("enabled", False)
                mem["content"] = str(mem.get("content") or "")[:1000]
                mem["max_chars"] = 1000

    loaded["characters"] = [
        c for c in loaded.get("characters", [])
        if isinstance(c, dict) and c.get("id") != "char_seraphina"
    ]
    for c in loaded["characters"]:
        if not c.get("reference_image"):
            c["reference_image"] = c.get("avatar", "")

    if not loaded["settings"].get("_curated_models_reset_v1"):
        loaded["models"] = []
        loaded["settings"]["_curated_models_reset_v1"] = True
    loaded["models"] = [m for m in loaded.get("models", []) if isinstance(m, dict)]
    pricing_engine.refresh_all_model_costs(loaded)

    fixed_media = {}
    for mid, m in loaded.get("media", {}).items():
        if isinstance(m, dict) and m.get("file_path"):
            m["file_path"] = clean_media_path(m["file_path"])
            fixed_media[mid] = m
    loaded["media"] = fixed_media

    if not isinstance(loaded.get("usage_logs"), list):
        loaded["usage_logs"] = []
    if not isinstance(loaded.get("api_error_logs"), list):
        loaded["api_error_logs"] = []
    if not isinstance(loaded.get("moderation_logs"), list):
        loaded["moderation_logs"] = []
    loaded["settings"].setdefault("safety_enabled", "true")
    loaded["settings"].setdefault("safety_model_id", safety_engine.DEFAULT_SAFETY_MODEL_ID)
    loaded["settings"].setdefault("safety_context_max_chars", str(safety_engine.DEFAULT_CONTEXT_MAX_CHARS))

    return loaded


def sync_disk_media_to_db():
    if not os.path.exists(MEDIA_DIR):
        return False

    changed = False
    existing_files = {
        os.path.basename(clean_media_path(m.get("file_path", "")))
        for m in DB.get("media", {}).values()
        if isinstance(m, dict)
    }

    for fname in os.listdir(MEDIA_DIR):
        ext = os.path.splitext(fname)[1].lower()
        if ext not in [".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mp3", ".wav", ".ogg", ".flac", ".m4a", ".webm"]:
            continue
        if fname in existing_files:
            continue

        fpath = os.path.join(MEDIA_DIR, fname)
        if not os.path.isfile(fpath):
            continue

        try:
            stat = os.stat(fpath)
            if stat.st_size < 100:
                continue
            size_kb = round(stat.st_size / 1024.0, 2)
            created_str = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            size_kb = 0.0
            created_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if ext == ".mp4":
            mtype = "video"
        elif ext in (".mp3", ".wav", ".ogg", ".flac", ".m4a", ".webm"):
            mtype = "audio"
        else:
            mtype = "image"
        stem = os.path.splitext(fname)[0]
        mid = stem.replace("aethel_", "").replace("nexus_", "") if stem.startswith(("aethel_med_", "nexus_med_")) else ("med_" + uuid.uuid4().hex[:8])
        if mid in DB["media"]:
            mid = "med_" + uuid.uuid4().hex[:8]

        DB["media"][mid] = {
            "id": mid,
            "user": "Admin",
            "type": mtype,
            "mode": mtype,
            "prompt": f"Kurtarılan Medya ({fname})",
            "model": "Aethel Studio",
            "aspect_ratio": "16:9" if mtype == "video" else "1:1",
            "file_path": f"/static/media/{fname}",
            "size_kb": size_kb,
            "created_at": created_str
        }
        changed = True

    return changed


_pg_initialized = False
_pg_initialized_map = {}
_pg_last_updated_at = None
_pg_last_sync_check_at = 0.0
_pg_effective_dsn = None
_pg_effective_dsn_map = {}
_PG_SYNC_MIN_INTERVAL = 5.0


def _normalize_pg_dsn(dsn):
    raw = str(dsn or "").strip()
    if not raw:
        return ""
    try:
        p = urlparse(raw)
        host = (p.hostname or "").lower()
        if host and host not in ("localhost", "127.0.0.1", "::1"):
            qs = parse_qs(p.query, keep_blank_values=True)
            if "sslmode" not in qs:
                qs["sslmode"] = ["require"]
                return urlunparse((p.scheme, p.netloc, p.path, p.params, urlencode(qs, doseq=True), p.fragment))
    except Exception:
        pass
    return raw


def _pg_targets():
    """Return ordered list of (target_name, dsn) for all unique configured Postgres URLs."""
    out = []
    seen = set()
    for name, raw in (("primary", DATABASE_URL), ("secondary", DATABASE_URL2)):
        norm = _normalize_pg_dsn(raw)
        if not norm:
            continue
        key = _strip_channel_binding(norm)
        if key in seen:
            continue
        seen.add(key)
        out.append((name, norm))
    return out


def _strip_channel_binding(dsn):
    try:
        p = urlparse(dsn or "")
        qs = parse_qs(p.query, keep_blank_values=True)
        if "channel_binding" not in qs:
            return dsn
        qs.pop("channel_binding", None)
        return urlunparse((p.scheme, p.netloc, p.path, p.params, urlencode(qs, doseq=True), p.fragment))
    except Exception:
        return dsn


def _encode_pg_state(compact_json_str):
    if not isinstance(compact_json_str, str):
        compact_json_str = json.dumps(compact_json_str, ensure_ascii=False, separators=(",", ":"))
    try:
        compressed = zlib.compress(compact_json_str.encode("utf-8"), level=6)
        encoded = "gz:" + base64.b64encode(compressed).decode("ascii")
        if len(encoded) < len(compact_json_str):
            return encoded
    except Exception:
        pass
    return compact_json_str


def _decode_pg_state(raw_text):
    if not raw_text:
        return {}
    if isinstance(raw_text, (dict, list)):
        return raw_text
    txt = str(raw_text).strip()
    if txt.startswith("gz:"):
        compressed = base64.b64decode(txt[3:].encode("ascii"))
        plain_str = zlib.decompress(compressed).decode("utf-8")
        return json.loads(plain_str)
    return json.loads(txt)


def _init_pg_schema(conn, target_name):
    global _pg_initialized
    if _pg_initialized_map.get(target_name):
        return
    with conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS app_state (
                id TEXT PRIMARY KEY,
                data TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS media_blobs (
                filename TEXT PRIMARY KEY,
                mime_type TEXT NOT NULL,
                data BYTEA NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
    conn.commit()
    _pg_initialized_map[target_name] = True
    if target_name == "primary":
        _pg_initialized = True


def get_pg_conn(retries=2, dsn_override=None, target_name="primary"):
    global _pg_effective_dsn
    if psycopg2 is None:
        return None
    base_dsn = _normalize_pg_dsn(dsn_override if dsn_override is not None else DATABASE_URL)
    if not base_dsn:
        return None
    dsn = _pg_effective_dsn_map.get(target_name) or (
        _pg_effective_dsn if target_name == "primary" else None
    ) or base_dsn
    for attempt in range(retries + 1):
        try:
            conn = psycopg2.connect(dsn, connect_timeout=10)
            _pg_effective_dsn_map[target_name] = dsn
            if target_name == "primary":
                _pg_effective_dsn = dsn
            _init_pg_schema(conn, target_name)
            return conn
        except Exception as e:
            err_low = str(e).lower()
            stripped = _strip_channel_binding(dsn)
            if stripped != dsn and ("channel_binding" in err_low or "channel binding" in err_low or "scram" in err_low):
                try:
                    conn = psycopg2.connect(stripped, connect_timeout=10)
                    _pg_effective_dsn_map[target_name] = stripped
                    if target_name == "primary":
                        _pg_effective_dsn = stripped
                    dsn = stripped
                    _init_pg_schema(conn, target_name)
                    return conn
                except Exception as e2:
                    print(f"[PG:{target_name} BAĞLANTI HATASI ({attempt+1})]: {e2}")
            else:
                print(f"[PG:{target_name} BAĞLANTI HATASI ({attempt+1})]: {e}")
            if attempt < retries:
                time.sleep(1.0)
    return None


def _write_app_state_to_target(target_name, dsn, pg_payload, retries=1):
    conn = get_pg_conn(retries=retries, dsn_override=dsn, target_name=target_name)
    if not conn:
        return False, None
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO app_state (id, data, updated_at)
                VALUES ('main', %s, CURRENT_TIMESTAMP)
                ON CONFLICT (id) DO UPDATE SET
                    data = EXCLUDED.data,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING updated_at;
                """,
                (pg_payload,)
            )
            r = cur.fetchone()
            ts = r[0] if r else None
        conn.commit()
        return True, ts
    except Exception as e:
        print(f"[PG:{target_name} DB KAYIT HATASI]: {e}")
        return False, None
    finally:
        conn.close()


def _mirror_app_state_to_secondary(pg_payload):
    if not DATABASE_URL2 or psycopg2 is None:
        return False
    targets = dict(_pg_targets())
    sec_dsn = targets.get("secondary")
    if not sec_dsn:
        return False
    ok, _ = _write_app_state_to_target("secondary", sec_dsn, pg_payload, retries=1)
    return ok


def save_media_blob_to_pg(filename, mime_type, raw_bytes):
    targets = _pg_targets()
    if not targets:
        return
    for target_name, dsn in targets:
        conn = get_pg_conn(retries=1, dsn_override=dsn, target_name=target_name)
        if not conn:
            continue
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO media_blobs (filename, mime_type, data)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (filename) DO UPDATE SET
                        mime_type = EXCLUDED.mime_type,
                        data = EXCLUDED.data;
                    """,
                    (filename, mime_type, psycopg2.Binary(raw_bytes))
                )
            conn.commit()
        except Exception as e:
            print(f"[PG:{target_name} MEDIA KAYIT HATASI]: {e}")
        finally:
            conn.close()


def get_media_blob_from_pg(filename):
    targets = _pg_targets()
    for target_name, dsn in targets:
        conn = get_pg_conn(retries=1, dsn_override=dsn, target_name=target_name)
        if not conn:
            continue
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT mime_type, data FROM media_blobs WHERE filename = %s;", (filename,))
                row = cur.fetchone()
                if row:
                    return row[0], bytes(row[1])
        except Exception as e:
            print(f"[PG:{target_name} MEDIA OKUMA HATASI]: {e}")
        finally:
            conn.close()
    return None, None


def save_db_unlocked():
    global _pg_last_updated_at, _pg_last_sync_check_at
    compact_str = json.dumps(DB, ensure_ascii=False, separators=(",", ":"))
    try:
        tmp_file = DB_FILE + ".tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            f.write(compact_str)
        os.replace(tmp_file, DB_FILE)
    except Exception as e:
        print(f"[DB KAYIT HATASI]: {e}")

    targets = _pg_targets()
    if not targets:
        return
    pg_payload = _encode_pg_state(compact_str)
    for target_name, dsn in targets:
        ok, ts = _write_app_state_to_target(target_name, dsn, pg_payload, retries=1)
        if ok and target_name == "primary" and ts is not None:
            _pg_last_updated_at = ts
            _pg_last_sync_check_at = time.time()


def save_db():
    with db_lock:
        save_db_unlocked()


def sync_db_from_pg_if_stale(force=False):
    global DB, _pg_last_updated_at, _pg_last_sync_check_at
    targets = _pg_targets()
    if not targets or psycopg2 is None:
        return
    now = time.time()
    if not force and (now - _pg_last_sync_check_at) < _PG_SYNC_MIN_INTERVAL:
        return
    _pg_last_sync_check_at = now
    for target_name, dsn in targets:
        conn = get_pg_conn(retries=0, dsn_override=dsn, target_name=target_name)
        if not conn:
            continue
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT updated_at FROM app_state WHERE id = 'main';")
                row = cur.fetchone()
                if row and row[0] and (_pg_last_updated_at is None or row[0] > _pg_last_updated_at):
                    cur.execute("SELECT data, updated_at FROM app_state WHERE id = 'main';")
                    full_row = cur.fetchone()
                    if full_row and full_row[0]:
                        decoded = _decode_pg_state(full_row[0])
                        with db_lock:
                            DB = ensure_db_compatibility(decoded)
                            _pg_last_updated_at = full_row[1]
            return
        except Exception as e:
            print(f"[PG:{target_name} SYNC HATASI]: {e}")
        finally:
            conn.close()


@app.before_request
def before_request_sync_pg():
    if request.path.startswith("/api/") and not request.path.startswith("/api/media/"):
        sync_db_from_pg_if_stale()


def _backfill_secondary_db_worker():
    """
    One-time startup migration helper (runs in background thread when both DATABASE_URL and DATABASE_URL2 are configured):
    - Copies app_state['main'] from primary -> secondary if secondary doesn't have it yet.
    - Copies any media_blobs rows missing from secondary, one blob at a time to stay within 512MB RAM.
    """
    targets = dict(_pg_targets())
    p_dsn = targets.get("primary")
    s_dsn = targets.get("secondary")
    if not p_dsn or not s_dsn or psycopg2 is None:
        return

    p_conn = get_pg_conn(retries=1, dsn_override=p_dsn, target_name="primary")
    s_conn = get_pg_conn(retries=1, dsn_override=s_dsn, target_name="secondary")
    if not p_conn or not s_conn:
        if p_conn:
            p_conn.close()
        if s_conn:
            s_conn.close()
        return

    try:
        # 1. Ensure app_state['main'] exists in secondary
        with s_conn.cursor() as s_cur:
            s_cur.execute("SELECT 1 FROM app_state WHERE id = 'main';")
            sec_has_state = s_cur.fetchone() is not None
        if not sec_has_state:
            with p_conn.cursor() as p_cur:
                p_cur.execute("SELECT data FROM app_state WHERE id = 'main';")
                p_row = p_cur.fetchone()
            if p_row and p_row[0]:
                with s_conn.cursor() as s_cur:
                    s_cur.execute(
                        """
                        INSERT INTO app_state (id, data, updated_at)
                        VALUES ('main', %s, CURRENT_TIMESTAMP)
                        ON CONFLICT (id) DO NOTHING;
                        """,
                        (p_row[0],)
                    )
                s_conn.commit()
                print("[PG BACKFILL] app_state copied primary -> secondary")

        # 2. Copy missing media_blobs from primary -> secondary
        with p_conn.cursor() as p_cur:
            p_cur.execute("SELECT filename FROM media_blobs;")
            p_files = {r[0] for r in (p_cur.fetchall() or []) if r and r[0]}
        with s_conn.cursor() as s_cur:
            s_cur.execute("SELECT filename FROM media_blobs;")
            s_files = {r[0] for r in (s_cur.fetchall() or []) if r and r[0]}
        missing = sorted(p_files - s_files)
        if missing:
            copied = 0
            for fname in missing:
                try:
                    with p_conn.cursor() as p_cur:
                        p_cur.execute("SELECT mime_type, data FROM media_blobs WHERE filename = %s;", (fname,))
                        blob = p_cur.fetchone()
                    if not blob:
                        continue
                    with s_conn.cursor() as s_cur:
                        s_cur.execute(
                            """
                            INSERT INTO media_blobs (filename, mime_type, data)
                            VALUES (%s, %s, %s)
                            ON CONFLICT (filename) DO NOTHING;
                            """,
                            (fname, blob[0], psycopg2.Binary(bytes(blob[1])))
                        )
                    s_conn.commit()
                    copied += 1
                except Exception as e_blob:
                    try:
                        s_conn.rollback()
                    except Exception:
                        pass
                    print(f"[PG BACKFILL BLOB HATA] {fname}: {e_blob}")
            print(f"[PG BACKFILL] media_blobs synced primary -> secondary: {copied}/{len(missing)}")
    except Exception as e:
        print(f"[PG BACKFILL HATA]: {e}")
    finally:
        try:
            p_conn.close()
        except Exception:
            pass
        try:
            s_conn.close()
        except Exception:
            pass


def load_db():
    global DB, _pg_last_updated_at, _pg_last_sync_check_at
    with db_lock:
        loaded_from_pg = False
        pg_row_missing = False
        targets = _pg_targets()
        for target_name, dsn in targets:
            conn = get_pg_conn(retries=2, dsn_override=dsn, target_name=target_name)
            if not conn:
                continue
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT data, updated_at FROM app_state WHERE id = 'main';")
                    row = cur.fetchone()
                    if row and row[0]:
                        loaded = _decode_pg_state(row[0])
                        DB = ensure_db_compatibility(loaded)
                        _pg_last_updated_at = row[1]
                        _pg_last_sync_check_at = time.time()
                        loaded_from_pg = True
                        break
                    else:
                        pg_row_missing = True
            except Exception as e:
                print(f"[PG:{target_name} DB YÜKLEME HATASI]: {e}")
            finally:
                conn.close()

        if not loaded_from_pg and os.path.exists(DB_FILE):
            try:
                with open(DB_FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    DB = ensure_db_compatibility(loaded)
            except Exception as e:
                print(f"[DB YÜKLEME HATASI]: {e}")

        recovered = sync_disk_media_to_db()
        if recovered or pg_row_missing or (not targets and not os.path.exists(DB_FILE)):
            save_db_unlocked()

    if len(_pg_targets()) >= 2:
        threading.Thread(target=_backfill_secondary_db_worker, daemon=True).start()


load_db()


def get_current_user():
    uname = session.get("username")
    if uname and uname in DB["users"]:
        u = DB["users"][uname]
        if u.get("banned"):
            session.clear()
            return None
        return u
    dev_token = (request.headers.get("X-Device-Token") or request.cookies.get("aethel_device_token") or "").strip()
    if dev_token:
        rec = DB.get("device_tokens", {}).get(dev_token)
        if isinstance(rec, dict):
            u = DB["users"].get(rec.get("username"))
            if u and not u.get("banned"):
                session.permanent = True
                session["username"] = u["username"]
                rec["last_seen"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                return u
    return None


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "Please sign in to continue."}), 401
        if DB["settings"].get("maintenance_mode") == "true" and user.get("role") != "admin":
            return jsonify({"error": "System is currently in maintenance mode."}), 503
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user or user.get("role") != "admin":
            return jsonify({"error": "Admin privileges are required for this action."}), 403
        return f(*args, **kwargs)
    return decorated


def preflight_check_credit(user, model_obj, min_credits=1, feature_key=None, reasoning_level=None):
    """Pre-flight permission, plan feature & hidden quota (%) verification."""
    ok, err = subscription_engine.preflight_check_quota(
        user, DB, model_obj=model_obj, feature_key=feature_key, reasoning_level=reasoning_level
    )
    if not ok:
        return False, err
    return True, None


def atomic_charge_credits(username, credits_to_deduct, log_entry=None, enforce_balance=False):
    """
    Atomically deduct usage cost (tracking hidden USD subscription quota cycle + legacy internal credit ledger)
    using in-process RLock + PostgreSQL row-level lock (SELECT ... FOR UPDATE).
    Records detailed usage log entry for Admin analytics.
    """
    global DB, _pg_last_updated_at
    amount = max(0, int(credits_to_deduct or 0))
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    entry = None
    raw_usd_val = 0.0
    if isinstance(log_entry, dict):
        raw_usd_val = max(0.0, float(log_entry.get("raw_usd_cost") or 0.0))
        entry = {
            "id": "log_" + uuid.uuid4().hex[:8],
            "timestamp": now_str,
            "username": username,
            "model": str(log_entry.get("model") or ""),
            "api_model_id": str(log_entry.get("api_model_id") or ""),
            "action": str(log_entry.get("action") or "chat"),
            "input_tokens": int(log_entry.get("input_tokens") or 0),
            "output_tokens": int(log_entry.get("output_tokens") or 0),
            "reasoning_tokens": int(log_entry.get("reasoning_tokens") or 0),
            "media_count": int(log_entry.get("media_count") or 0),
            "credits_charged": amount,
            "raw_usd_cost": round(raw_usd_val, 6)
        }
        if isinstance(log_entry.get("breakdown"), dict):
            entry["breakdown"] = log_entry["breakdown"]

    def _apply_user_charge(u):
        is_admin = (u.get("role") == "admin")
        cur_bal = int(u.get("credits", 0))
        if not is_admin:
            if enforce_balance:
                q = subscription_engine.get_user_quota_summary(u, DB, include_internal=False)
                if q.get("remaining_percent", 0.0) <= 0.0:
                    return False, "Your usage quota is full (100%). Upgrade your plan from the Subscription menu to continue.", 0, cur_bal

            usd_to_add = raw_usd_val
            if usd_to_add <= 0.0 and amount > 0:
                cfg = pricing_engine.get_pricing_config(DB)
                denom = max(1.0, float(cfg["credit_per_usd"]) * max(1.0, float(cfg["profit_margin"])))
                usd_to_add = float(amount) / denom
            if usd_to_add > 0.0:
                subscription_engine.record_usage_usd(u, DB, usd_to_add, apply_margin=True)

            new_bal = max(0, cur_bal - amount)
            actual_charged = amount
            u["credits"] = new_bal
        else:
            actual_charged = 0
            new_bal = int(u.get("credits", 999999))
        return True, None, actual_charged, new_bal

    with db_lock:
        # Attempt PostgreSQL row-level transaction (SELECT ... FOR UPDATE) with dual-write & failover
        targets = _pg_targets()
        for target_name, dsn in targets:
            conn = get_pg_conn(retries=1, dsn_override=dsn, target_name=target_name)
            if not conn:
                continue
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT data FROM app_state WHERE id = 'main' FOR UPDATE;")
                    row = cur.fetchone()
                    if row and row[0]:
                        pg_db = ensure_db_compatibility(_decode_pg_state(row[0]))
                        pg_user = pg_db.get("users", {}).get(username)
                        if pg_user and username in DB["users"]:
                            DB["users"][username]["credits"] = pg_user.get("credits", DB["users"][username].get("credits", 0))
                            if isinstance(pg_user.get("subscription"), dict):
                                DB["users"][username]["subscription"] = pg_user["subscription"]
                        if isinstance(pg_db.get("usage_logs"), list) and len(pg_db["usage_logs"]) > len(DB.get("usage_logs", [])):
                            DB["usage_logs"] = pg_db["usage_logs"]

                    u = DB["users"].get(username)
                    if not u:
                        conn.rollback()
                        return False, "User not found.", 0

                    ok_c, err_c, actual_charged, new_bal = _apply_user_charge(u)
                    if not ok_c:
                        conn.rollback()
                        return False, err_c, new_bal

                    if entry:
                        entry["credits_charged"] = actual_charged
                        logs = DB.setdefault("usage_logs", [])
                        logs.append(entry)
                        if len(logs) > 1000:
                            DB["usage_logs"] = logs[-1000:]

                    compact_str = json.dumps(DB, ensure_ascii=False, separators=(",", ":"))
                    pg_payload = _encode_pg_state(compact_str)
                    cur.execute(
                        """
                        INSERT INTO app_state (id, data, updated_at)
                        VALUES ('main', %s, CURRENT_TIMESTAMP)
                        ON CONFLICT (id) DO UPDATE SET
                            data = EXCLUDED.data,
                            updated_at = CURRENT_TIMESTAMP
                        RETURNING updated_at;
                        """,
                        (pg_payload,)
                    )
                    r = cur.fetchone()
                    if r and target_name == "primary":
                        _pg_last_updated_at = r[0]
                conn.commit()
                # Dual-write committed state to every other configured DB target (e.g. DATABASE_URL2)
                for other_name, other_dsn in targets:
                    if other_name != target_name:
                        _write_app_state_to_target(other_name, other_dsn, pg_payload, retries=1)
                try:
                    tmp_file = DB_FILE + ".tmp"
                    with open(tmp_file, "w", encoding="utf-8") as f:
                        f.write(compact_str)
                    os.replace(tmp_file, DB_FILE)
                except Exception:
                    pass
                return True, None, new_bal
            except Exception as e:
                try:
                    conn.rollback()
                except Exception:
                    pass
                print(f"[ATOMIC PG:{target_name} CHARGE FALLBACK]: {e}")
            finally:
                conn.close()

        # Local lock fallback (when PG unavailable)
        u = DB["users"].get(username)
        if not u:
            return False, "User not found.", 0
        ok_c, err_c, actual_charged, new_bal = _apply_user_charge(u)
        if not ok_c:
            return False, err_c, new_bal
        if entry:
            entry["credits_charged"] = actual_charged
            logs = DB.setdefault("usage_logs", [])
            logs.append(entry)
            if len(logs) > 1000:
                DB["usage_logs"] = logs[-1000:]
        save_db_unlocked()
        return True, None, new_bal


def check_and_deduct_credit(user, model_obj, extra_cost=0):
    total_cost = max(1, int(model_obj.get("cost", 1))) + int(extra_cost or 0)
    ok, err = preflight_check_credit(user, model_obj, min_credits=total_cost)
    if not ok:
        return False, err, 0
    ok2, err2, _ = atomic_charge_credits(user["username"], total_cost, enforce_balance=True)
    if not ok2:
        return False, err2, 0
    return True, None, total_cost


def refund_credit(user, model_obj, extra_cost=0):
    if not user or user.get("role") == "admin":
        return
    total_cost = max(1, int(model_obj.get("cost", 1))) + int(extra_cost or 0)
    with db_lock:
        u = DB["users"].get(user["username"])
        if u:
            u["credits"] = int(u.get("credits", 0)) + total_cost
            save_db_unlocked()


def _pricing_auto_sync_loop():
    while True:
        time.sleep(900)
        try:
            cfg = pricing_engine.get_pricing_config(DB)
            hours = cfg.get("pricing_auto_sync_hours", 0)
            if hours <= 0:
                continue
            last_str = cfg.get("pricing_last_sync", "")
            due = True
            if last_str:
                try:
                    last_dt = datetime.strptime(last_str, "%Y-%m-%d %H:%M:%S")
                    if (datetime.now() - last_dt).total_seconds() < hours * 3600:
                        due = False
                except Exception:
                    pass
            if due:
                with db_lock:
                    res = pricing_engine.sync_venice_pricing(DB)
                    if res.get("success"):
                        save_db_unlocked()
        except Exception:
            pass


threading.Thread(target=_pricing_auto_sync_loop, daemon=True).start()


def get_ram_usage_mb():
    try:
        if os.path.exists("/proc/self/status"):
            with open("/proc/self/status") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        return round(int(line.split()[1]) / 1024.0, 2)
    except Exception:
        pass
    db_bytes = len(json.dumps(DB, ensure_ascii=False).encode("utf-8"))
    return round(28.5 + (db_bytes / (1024 * 1024)), 2)


def save_media_file_helper(data_url, media_type):
    media_id = "med_" + uuid.uuid4().hex[:8]
    ext = "mp4" if media_type == "video" else "png"

    if data_url.startswith("data:"):
        header, b64_data = data_url.split(",", 1)
        raw_bytes = base64.b64decode(b64_data)
        if "webp" in header:
            ext = "webp"
        elif "jpeg" in header or "jpg" in header:
            ext = "jpg"
        elif "mp4" in header or "video" in header:
            ext = "mp4"
    elif clean_media_path(data_url).startswith("/static/media/"):
        clean_path = clean_media_path(data_url)
        fname_only = os.path.basename(clean_path)
        local_path = os.path.join(MEDIA_DIR, fname_only)
        if os.path.exists(local_path):
            with open(local_path, "rb") as lf:
                raw_bytes = lf.read()
        else:
            _, pg_bytes = get_media_blob_from_pg(fname_only)
            if not pg_bytes:
                raise FileNotFoundError(f"Medya bulunamadı: {fname_only}")
            raw_bytes = pg_bytes
        if local_path.endswith(".mp4"):
            ext = "mp4"
        elif local_path.endswith((".jpg", ".jpeg")):
            ext = "jpg"
        elif local_path.endswith(".webp"):
            ext = "webp"
    else:
        r = requests.get(data_url, timeout=60)
        r.raise_for_status()
        raw_bytes = r.content
        ctype = (r.headers.get("Content-Type") or "").lower()
        if "video" in ctype:
            ext = "mp4"
        elif "webp" in ctype:
            ext = "webp"
        elif "jpeg" in ctype or "jpg" in ctype:
            ext = "jpg"

    filename = f"aethel_{media_id}.{ext}"
    filepath = os.path.join(MEDIA_DIR, filename)
    with open(filepath, "wb") as f:
        f.write(raw_bytes)

    mime_map = {"mp4": "video/mp4", "jpg": "image/jpeg", "webp": "image/webp", "png": "image/png"}
    save_media_blob_to_pg(filename, mime_map.get(ext, "application/octet-stream"), raw_bytes)

    size_kb = round(len(raw_bytes) / 1024.0, 2)
    public_url = f"/static/media/{filename}"
    return media_id, public_url, size_kb


def resolve_source_media_to_b64(source_media):
    if not source_media or not isinstance(source_media, str):
        return None, None
    try:
        raw_src = source_media.strip()
        if raw_src.startswith("data:"):
            header, b64_data = raw_src.split(",", 1)
            return b64_data.strip(), raw_src

        if raw_src.startswith("http://") or raw_src.startswith("https://"):
            w_bytes, w_mime, w_data_url, _ = fetch_web_image_bytes(raw_src)
            if w_bytes and w_data_url:
                return base64.b64encode(w_bytes).decode("utf-8"), w_data_url
            return None, None

        cleaned = clean_media_path(raw_src)
        if cleaned.startswith("/static/media/"):
            fname = os.path.basename(cleaned)
            fpath = os.path.join(MEDIA_DIR, fname)
            raw = None
            mime = None
            if os.path.exists(fpath):
                with open(fpath, "rb") as f:
                    raw = f.read()
                mime = "video/mp4" if fname.endswith(".mp4") else "image/png"
            else:
                pg_mime, pg_raw = get_media_blob_from_pg(fname)
                if pg_raw:
                    raw = pg_raw
                    mime = pg_mime or ("video/mp4" if fname.endswith(".mp4") else "image/png")
            if raw:
                b64 = base64.b64encode(raw).decode("utf-8")
                return b64, f"data:{mime};base64,{b64}"
    except Exception as e:
        print(f"[KAYNAK MEDYA ÇÖZÜMLEME HATASI]: {e}")
    return None, None


def strip_thinking_tags(text):
    if not text:
        return ""
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"<thinking>[\s\S]*?</thinking>", "", cleaned, flags=re.IGNORECASE)
    return cleaned.lstrip("\n")


def _platform_brand_name():
    return (DB.get("settings", {}).get("site_title") or "Aethel").split("//")[0].strip() or "Aethel"


_ASYNC_SAVE_LOCK = threading.Lock()
_ASYNC_SAVE_PENDING = False
_ASYNC_SAVE_RUNNING = False


def _schedule_async_save_db():
    global _ASYNC_SAVE_PENDING, _ASYNC_SAVE_RUNNING
    with _ASYNC_SAVE_LOCK:
        _ASYNC_SAVE_PENDING = True
        if _ASYNC_SAVE_RUNNING:
            return
        _ASYNC_SAVE_RUNNING = True

    def _bg_save():
        global _ASYNC_SAVE_PENDING, _ASYNC_SAVE_RUNNING
        while True:
            with _ASYNC_SAVE_LOCK:
                if not _ASYNC_SAVE_PENDING:
                    _ASYNC_SAVE_RUNNING = False
                    return
                _ASYNC_SAVE_PENDING = False
            try:
                save_db()
            except Exception:
                pass

    threading.Thread(target=_bg_save, daemon=True).start()


def log_api_error(source="api", status_code=None, raw_error="", model_id="", username="", endpoint="", persist=True):
    """Record raw unmasked upstream API errors for the Admin Panel without blocking hot streaming paths."""
    try:
        sc = None
        if status_code is not None:
            try:
                sc = int(status_code)
            except Exception:
                sc = None
        if sc is None:
            m_sc = re.search(r'\b(4\d{2}|5\d{2})\b', str(raw_error or ""))
            if m_sc:
                sc = int(m_sc.group(1))
        entry = {
            "id": "err_" + uuid.uuid4().hex[:8],
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "source": str(source or "api")[:40],
            "status_code": sc,
            "model_id": str(model_id or "")[:120],
            "username": str(username or "")[:80],
            "endpoint": str(endpoint or "")[:180],
            "raw_error": str(raw_error or "")[:2000],
        }
        with db_lock:
            logs = DB.setdefault("api_error_logs", [])
            logs.append(entry)
            if len(logs) > 300:
                DB["api_error_logs"] = logs[-300:]
        if persist:
            _schedule_async_save_db()
    except Exception:
        pass


def sanitize_user_error(err_msg, source="api", status_code=None, model_id="", username="", endpoint="", auto_log=True):
    """
    Log raw upstream API errors to Admin Panel and return a clean, user-friendly Aethel message
    without exposing Venice, upstream URLs, raw HTTP status codes, or raw provider JSON.
    """
    txt = str(err_msg or "An unexpected error occurred.")
    low = txt.lower()
    brand = _platform_brand_name()

    is_upstream = any(k in low for k in (
        "venice", "api.venice.ai", "chat api error", "video api", "image api",
        "audio api", "tts api", "stt api", "music api", "httpsconnectionpool",
        "connectionerror", "readtimeout", "remotedisconnected", "{\"error\"",
        "\"error\":", "status_code", "insufficient", "rate limit", "too many requests"
    )) or bool(re.search(r'\b(?:4\d{2}|5\d{2})\b', txt))

    if is_upstream:
        if auto_log:
            log_api_error(
                source=source,
                status_code=status_code,
                raw_error=txt,
                model_id=model_id,
                username=username,
                endpoint=endpoint,
            )
        if status_code in (429,) or bool(re.search(r'\b429\b', txt)) or "rate limit" in low or "too many requests" in low:
            return f"{brand} AI is currently experiencing high demand. Please try again in a moment."
        if status_code in (402,) or bool(re.search(r'\b402\b', txt)) or "insufficient" in low or "balance" in low or "quota exceeded" in low:
            return f"{brand} AI service capacity is temporarily unavailable. Please try again shortly."
        if status_code in (401, 403) or bool(re.search(r'\b(401|403)\b', txt)) or "unauthorized" in low or "invalid api key" in low:
            return f"{brand} AI engine authentication is temporarily unavailable. Please try again later."
        if status_code in (400, 404, 422) or bool(re.search(r'\b(400|404|422)\b', txt)):
            return "This request could not be processed by the selected model. Please adjust your prompt or try another model."
        if status_code in (500, 502, 503, 504) or bool(re.search(r'\b(500|502|503|504)\b', txt)) or "timeout" in low or "timed out" in low:
            return f"{brand} AI engine is temporarily unavailable. Please try again in a moment."
        return f"{brand} AI encountered a temporary connection issue. Please try again."

    txt = re.sub(r'https?://(?:api\.)?venice\.ai[^\s"\']*', "[endpoint]", txt, flags=re.IGNORECASE)
    txt = re.sub(r'\bvenice\.ai\b', brand, txt, flags=re.IGNORECASE)
    txt = re.sub(r'\bvenice[-_ ]?uncensored\b', "core-uncensored", txt, flags=re.IGNORECASE)
    txt = re.sub(r'\bvenice\b', brand, txt, flags=re.IGNORECASE)
    txt = re.sub(r'\bvenice_api_key\b', "api_key", txt, flags=re.IGNORECASE)
    return txt


def sanitize_model_leak(text):
    """Remove accidental upstream provider technical references from model output."""
    if not text:
        return ""
    brand = _platform_brand_name()
    out = re.sub(r'https?://(?:api\.)?venice\.ai[^\s"\')\]]*', "", text, flags=re.IGNORECASE)
    out = re.sub(r'\bvenice\.ai\b', brand, out, flags=re.IGNORECASE)
    out = re.sub(r'\bvenice[-_ ]?uncensored\b', f"{brand} Uncensored", out, flags=re.IGNORECASE)
    out = re.sub(r'\bvenice\s+(api|model|platform|engine|ai)\b', rf'{brand} \1', out, flags=re.IGNORECASE)
    out = re.sub(r'\b(?:zai-org-glm|qwen3-vl|qwen3-next|deepseek-v3\.2|deepseek-r1|llama-3\.\d+[a-z0-9-]*)\b', f"{brand} Core", out, flags=re.IGNORECASE)
    return out


def _resolve_image_data_url_for_safety(ref):
    """Resolve a media URL, local path, or data URL into a base64 image data URL for safety vision screening."""
    s = str(ref or "").strip()
    if not s:
        return ""
    if s.startswith("data:image/"):
        return s
    try:
        raw_b64 = resolve_source_media_to_b64(s)
        if raw_b64:
            mime = "image/png"
            low = s.lower()
            if ".jpg" in low or ".jpeg" in low:
                mime = "image/jpeg"
            elif ".webp" in low:
                mime = "image/webp"
            return f"data:{mime};base64,{raw_b64}"
    except Exception:
        pass
    return ""


def _run_safety_check(
    user,
    surface="assistant",
    stage="input",
    text="",
    context_messages=None,
    extra_context="",
    api_content=None,
    attachments=None,
    image_refs=None,
):
    """Run context-aware 3-tier safety screening (exempt for admins, billed to user quota)."""
    if safety_engine.is_user_exempt(user):
        return {"allowed": True, "action": "exempt", "tier": 3, "category": "none", "user_message": "", "warning_message": ""}
    all_atts = list(attachments or [])
    for r in (image_refs or []):
        if r:
            all_atts.append(r)
    imgs = safety_engine.extract_image_urls_from_payload(
        api_content=api_content,
        attachments=all_atts,
        resolve_fn=_resolve_image_data_url_for_safety,
        max_images=3,
    )

    def _bill(uname, credits_amt, log_dict):
        atomic_charge_credits(uname, credits_amt, log_entry=log_dict, enforce_balance=False)

    return safety_engine.screen_content(
        db=DB,
        user=user,
        surface=surface,
        stage=stage,
        text=text,
        context_messages=context_messages,
        extra_context=extra_context,
        image_data_urls=imgs,
        pricing_engine_mod=pricing_engine,
        charge_fn=_bill,
        error_log_fn=log_api_error,
        db_lock=db_lock,
        save_fn=_schedule_async_save_db,
    )


def _pick_upscaler_model():
    """Select an active Venice upscaler model from DB (or fallback virtual upscaler descriptor)."""
    models = DB.get("models") or []
    active_up = next((m for m in models if m.get("active", True) and (m.get("type") == "upscaler" or (m.get("capabilities") or {}).get("is_upscaler") or "upscal" in str(m.get("api_model_id") or "").lower())), None)
    if active_up:
        return active_up
    any_up = next((m for m in models if m.get("type") == "upscaler" or "upscal" in str(m.get("api_model_id") or "").lower()), None)
    if any_up:
        return any_up
    return {"id": "venice_upscaler", "name": "Aethel Upscaler", "api_model_id": "upscaler", "type": "upscaler", "unit_usd": 0.02, "cost": 2500, "active": True}


def call_image_upscale_api(source_media, scale=2, enhance=True, enhance_creativity=0.5, enhance_prompt="", replication=0.35, model_obj=None, username=""):
    """Call Venice /api/v1/image/upscale to upscale/enhance an image (2x or 4x) and return (data_uri, err)."""
    api_key = (DB["settings"].get("venice_api_key") or os.getenv("VENICE_API_KEY", "")).strip()
    if not api_key:
        return None, "AI Engine API key is not configured."

    endpoint = ""
    if isinstance(model_obj, dict) and model_obj.get("endpoint_override"):
        endpoint = str(model_obj["endpoint_override"]).strip()
    if not endpoint:
        endpoint = (DB["settings"].get("image_upscale_endpoint") or "https://api.venice.ai/api/v1/image/upscale").strip()

    raw_b64 = ""
    src = str(source_media or "").strip()
    if src.startswith("data:image/") and "," in src:
        raw_b64 = src.split(",", 1)[1].strip()
    elif src.startswith("/static/media/") or src.startswith("/media/"):
        fp = os.path.join(MEDIA_DIR, os.path.basename(clean_media_path(src)))
        if os.path.exists(fp):
            with open(fp, "rb") as f:
                raw_b64 = base64.b64encode(f.read()).decode("utf-8")
        else:
            _, b_pg = get_media_blob_from_pg(os.path.basename(fp))
            if b_pg:
                raw_b64 = base64.b64encode(b_pg).decode("utf-8")
    elif src.startswith("http://") or src.startswith("https://"):
        try:
            r_dl = requests.get(src, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            if r_dl.status_code == 200 and r_dl.content:
                raw_b64 = base64.b64encode(r_dl.content).decode("utf-8")
        except Exception:
            raw_b64 = ""

    if not raw_b64:
        return None, "Source image could not be loaded for upscaling."

    try:
        sc_val = 4 if int(float(scale or 2)) >= 4 else 2
    except Exception:
        sc_val = 2
    try:
        ec_val = max(0.0, min(1.0, float(enhance_creativity if enhance_creativity is not None else 0.5)))
    except Exception:
        ec_val = 0.5
    try:
        rep_val = max(0.0, min(1.0, float(replication if replication is not None else 0.35)))
    except Exception:
        rep_val = 0.35

    # Normalize source image (convert to RGB PNG/JPEG and cap dimensions so scale*size stays within API limits)
    try:
        from PIL import Image as _PILImage
        import io as _io
        raw_bytes = base64.b64decode(raw_b64)
        with _PILImage.open(_io.BytesIO(raw_bytes)) as _im:
            _im = _im.convert("RGB")
            w, h = _im.size
            max_out_side = 4096
            max_in_side = max(256, max_out_side // sc_val)
            if w > max_in_side or h > max_in_side:
                _ratio = min(max_in_side / float(w), max_in_side / float(h))
                _im = _im.resize((max(64, int(w * _ratio)), max(64, int(h * _ratio))), _PILImage.LANCZOS)
            _buf = _io.BytesIO()
            _im.save(_buf, format="PNG")
            raw_b64 = base64.b64encode(_buf.getvalue()).decode("utf-8")
    except Exception:
        pass

    base_payload = {
        "image": raw_b64,
        "scale": sc_val,
        "enhance": bool(enhance),
        "enhanceCreativity": ec_val,
        "replication": rep_val,
    }
    if bool(enhance) and str(enhance_prompt or "").strip():
        base_payload["enhancePrompt"] = str(enhance_prompt).strip()[:500]
    if isinstance(model_obj, dict) and model_obj.get("api_model_id"):
        _mid_str = str(model_obj["api_model_id"]).strip()
        if _mid_str.lower() not in ("upscaler", "venice_upscaler", "default"):
            base_payload["model"] = _mid_str

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    try:
        resp = requests.post(endpoint, headers=headers, json=base_payload, timeout=120)
        # Fallback retry on 400/422: strip model/enhancePrompt and retry minimal payload at 2x if needed
        if resp.status_code in (400, 422):
            minimal_payload = {
                "image": raw_b64,
                "scale": 2,
                "enhance": False,
                "replication": rep_val,
            }
            resp_retry = requests.post(endpoint, headers=headers, json=minimal_payload, timeout=120)
            if resp_retry.status_code == 200:
                resp = resp_retry
            else:
                resp = resp_retry
        if resp.status_code != 200:
            return None, sanitize_user_error(
                f"Image Upscale API Error ({resp.status_code}): {resp.text[:500]}",
                source="upscaler",
                status_code=resp.status_code,
                model_id=(model_obj or {}).get("api_model_id", "upscaler"),
                username=username,
                endpoint=endpoint,
            )
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if "image/" in ctype:
            mime = ctype.split(";")[0].strip() or "image/png"
            b64_out = base64.b64encode(resp.content).decode("utf-8")
            return f"data:{mime};base64,{b64_out}", None
        data = resp.json()
        if isinstance(data, dict):
            if data.get("images") and isinstance(data["images"], list):
                first = data["images"][0]
                if isinstance(first, str):
                    return (first if first.startswith("data:") or first.startswith("http") else f"data:image/png;base64,{first}"), None
            if data.get("image"):
                v = str(data["image"])
                return (v if v.startswith("data:") or v.startswith("http") else f"data:image/png;base64,{v}"), None
            if data.get("url"):
                return str(data["url"]), None
        return None, "Upscaler returned an empty image."
    except Exception as e:
        return None, sanitize_user_error(
            f"Image Upscale Connection Error: {str(e)}",
            source="upscaler",
            model_id=(model_obj or {}).get("api_model_id", "upscaler"),
            username=username,
            endpoint=endpoint,
        )


ACTIVE_STREAMS_LOCK = threading.Lock()
ACTIVE_STREAMS = {}


def register_active_stream(username, chat_id=""):
    sid = "str_" + uuid.uuid4().hex[:12]
    ev = threading.Event()
    with ACTIVE_STREAMS_LOCK:
        ACTIVE_STREAMS[sid] = {
            "stop_event": ev,
            "username": str(username or ""),
            "chat_id": str(chat_id or ""),
            "created_at": time.time(),
        }
        # Prune stale (>30m) stream descriptors
        now_t = time.time()
        stale = [k for k, v in ACTIVE_STREAMS.items() if now_t - v.get("created_at", now_t) > 1800]
        for k in stale:
            ACTIVE_STREAMS.pop(k, None)
    return sid, ev


def unregister_active_stream(stream_id):
    if not stream_id:
        return
    with ACTIVE_STREAMS_LOCK:
        ACTIVE_STREAMS.pop(stream_id, None)


def request_stop_active_stream(stream_id, username=None, is_admin=False):
    with ACTIVE_STREAMS_LOCK:
        rec = ACTIVE_STREAMS.get(stream_id)
        if not rec:
            return False, "Akış bulunamadı veya tamamlandı."
        if not is_admin and username and rec.get("username") != username:
            return False, "Bu akışı durdurma yetkiniz yok."
        rec["stop_event"].set()
        return True, None


_EFFORT_ORDER = ["none", "minimal", "low", "medium", "high", "xhigh", "max"]
_LEVEL_TO_EFFORT = {1: "none", 2: "minimal", 3: "low", 4: "medium", 5: "high", 6: "max"}


_REASONING_TIERS = {
    1: {"label": "Eco", "agents": 0, "agent_max_tokens": 0, "brief_max_chars": 0, "use_compiler": False},
    2: {"label": "Breeze", "agents": 0, "agent_max_tokens": 0, "brief_max_chars": 0, "use_compiler": False},
    3: {"label": "Spark", "agents": 0, "agent_max_tokens": 0, "brief_max_chars": 0, "use_compiler": False},
    4: {"label": "Orbit (2-Agent Critique)", "agents": 2, "agent_max_tokens": 600, "brief_max_chars": 1800, "use_compiler": False},
    5: {"label": "Solar (3-Agent MoA)", "agents": 3, "agent_max_tokens": 800, "brief_max_chars": 2400, "use_compiler": True},
    6: {"label": "Inferno (5-Agent Team)", "agents": 5, "agent_max_tokens": 1000, "brief_max_chars": 3000, "use_compiler": True},
}

_REASONING_AGENT_ROLES = [
    (
        "First-Principles Analyst",
        "Break the problem down to core fundamentals, definitions, constraints, and step-by-step logic. State assumptions explicitly.",
    ),
    (
        "Systems Architect",
        "Design the cleanest, most practical end-to-end solution, structure, or execution plan. Focus on concrete implementation details and trade-offs.",
    ),
    (
        "Adversarial Critic & Edge-Case Auditor",
        "Act as a sharp devil's advocate. Find hidden bugs, logical flaws, missing edge cases, contradictions, and failure modes in naive answers.",
    ),
    (
        "Creative Lateral Thinker",
        "Propose non-obvious angles, smarter shortcuts, better patterns, or alternative framing that conventional answers miss.",
    ),
    (
        "Fact & Constraint Verifier",
        "Double-check technical accuracy, exact requirements, language/format constraints, and ensure nothing asked by the user is overlooked or hallucinated.",
    ),
]


def _should_run_multi_agent_reasoning(user_text, reasoning_level=1):
    """Run parallel multi-agent reasoning only for Level 4+ on substantive prompts."""
    try:
        lvl = int(reasoning_level or 1)
    except Exception:
        return False
    if lvl < 4:
        return False
    txt = re.sub(r"\s+", " ", str(user_text or "")).strip()
    if not txt:
        return False
    low = txt.lower().strip(" .!?,;:")
    trivial = {
        "hi", "hey", "hello", "yo", "sup", "ok", "okay", "thanks", "thank you", "thx", "bye",
        "merhaba", "selam", "slm", "sa", "naber", "tamam", "tmm", "sağol", "sagol", "teşekkürler",
        "tesekkurler", "eyvallah", "eyw", "olur", "peki", "evet", "hayır", "hayir",
    }
    if low in trivial:
        return False
    if len(txt) < 10 and len(txt.split()) <= 2:
        return False
    return True


def _build_reasoning_context_digest(prompt_msgs, max_chars=1600):
    """Extract compact recent conversation context for parallel thought agents."""
    parts = []
    for m in (prompt_msgs or [])[-5:-1]:
        if not isinstance(m, dict):
            continue
        role = m.get("role", "")
        if role not in ("user", "assistant"):
            continue
        c = m.get("content", "")
        if isinstance(c, list):
            c = " ".join(str(p.get("text") or "") for p in c if isinstance(p, dict) and p.get("type") == "text")
        txt = re.sub(r"\s+", " ", str(c or "")).strip()
        if txt:
            parts.append(f"{role.upper()}: {txt[:380]}")
    return "\n".join(parts)[-max_chars:]


def _clean_agent_thought(raw_text, max_chars=1100):
    t = str(raw_text or "")
    t = re.sub(r"<think(?:ing)?>[\s\S]*?</think(?:ing)?>", "", t, flags=re.I)
    t = re.sub(r"<think(?:ing)?>", "", t, flags=re.I)
    t = re.sub(r"</think(?:ing)?>", "", t, flags=re.I)
    t = sanitize_model_leak(t).strip()
    if len(t) > max_chars:
        t = t[:max_chars].rsplit(" ", 1)[0].strip() + "..."
    return t


def _run_multi_agent_reasoning_pipeline(user_text, prompt_msgs, primary_model, reasoning_level=4, stop_event=None):
    """
    Parallel test-time compute reasoning pipeline:
      - Level 4 (Orbit): 2 parallel agents (Analyst + Critic) -> compact merged brief (<=1800 chars)
      - Level 5 (Solar): 3 parallel agents (MoA) + Compiler synthesis (<=2400 chars)
      - Level 6 (Inferno): 5 parallel agents (Team-of-Thoughts, ~1000 tok each) + Compiler synthesis (<=3000 chars)
    Yields: ("status", str) | ("reasoning_delta", str) | ("stopped", None) | ("result", dict)
    """
    try:
        lvl = max(1, min(6, int(reasoning_level or 1)))
    except Exception:
        lvl = 1
    cfg = _REASONING_TIERS.get(lvl) or {}
    agent_count = int(cfg.get("agents") or 0)
    if agent_count <= 0:
        yield ("result", {"brief": "", "in_tokens": 0, "out_tokens": 0, "agent_count": 0, "tier_label": cfg.get("label", "")})
        return

    tier_label = cfg["label"]
    agent_max_tok = int(cfg["agent_max_tokens"])
    brief_max_chars = int(cfg["brief_max_chars"])
    use_compiler = bool(cfg["use_compiler"])

    # Pick roles: Level 4 specifically pairs Analyst (0) + Critic (2) for Dual-Perspective Self-Refine
    if lvl == 4:
        selected_roles = [_REASONING_AGENT_ROLES[0], _REASONING_AGENT_ROLES[2]]
    else:
        selected_roles = _REASONING_AGENT_ROLES[:agent_count]

    draft_model_id = GROUP_RP_DRAFT_MODEL_ID
    ctx_digest = _build_reasoning_context_digest(prompt_msgs)
    q_clean = str(user_text or "").strip()[:2000]

    yield ("status", f"{tier_label} · Running {len(selected_roles)} parallel reasoning agents...")
    yield ("reasoning_delta", f"▸ {tier_label} — launching {len(selected_roles)} parallel thought agents\n\n")

    def _run_one_agent(idx, role_name, role_instr):
        if stop_event and stop_event.is_set():
            return idx, role_name, "", 0, 0
        sys_p = (
            f"You are reasoning agent '{role_name}' inside an internal multi-agent thinking council. "
            f"{role_instr}\n"
            "Write dense, high-signal internal analysis (bullet points preferred). "
            "Do NOT write a final user-facing greeting or mention being an AI/model. Respond in the same language as the user's request."
        )
        usr_p = (
            (f"Recent context:\n{ctx_digest}\n\n" if ctx_digest else "")
            + f"User request:\n{q_clean}"
        )
        try:
            raw_out, usage = call_llm_api_with_usage(
                [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}],
                draft_model_id,
                temperature=0.45 if idx == 3 else 0.25,
                max_tokens=agent_max_tok,
                venice_params_override={
                    "include_venice_system_prompt": False,
                    "strip_thinking_response": True,
                },
            )
            cleaned = _clean_agent_thought(raw_out, max_chars=1200)
            u_dict = usage if isinstance(usage, dict) else {}
            in_t = int(u_dict.get("prompt_tokens") or pricing_engine.estimate_tokens(sys_p + usr_p))
            out_t = int(u_dict.get("completion_tokens") or pricing_engine.estimate_tokens(cleaned))
            return idx, role_name, cleaned, in_t, out_t
        except Exception:
            return idx, role_name, "", 0, 0

    total_in = 0
    total_out = 0
    collected = []
    with ThreadPoolExecutor(max_workers=len(selected_roles)) as pool:
        futs = [
            pool.submit(_run_one_agent, idx, r_name, r_instr)
            for idx, (r_name, r_instr) in enumerate(selected_roles)
        ]
        for fut in as_completed(futs):
            if stop_event and stop_event.is_set():
                yield ("stopped", None)
                return
            try:
                idx, r_name, thought, in_t, out_t = fut.result()
            except Exception:
                continue
            total_in += in_t
            total_out += out_t
            if thought:
                collected.append((idx, r_name, thought))
                preview = thought[:420].rstrip() + ("..." if len(thought) > 420 else "")
                yield ("reasoning_delta", f"[{r_name}]\n{preview}\n\n")

    if not collected:
        yield ("result", {"brief": "", "in_tokens": total_in, "out_tokens": total_out, "agent_count": 0, "tier_label": tier_label})
        return

    collected.sort(key=lambda x: x[0])
    combined_raw = "\n\n".join(f"### {r_name}\n{thought}" for _, r_name, thought in collected)

    compiled_brief = ""
    if use_compiler and len(collected) >= 2:
        if stop_event and stop_event.is_set():
            yield ("stopped", None)
            return
        yield ("status", f"{tier_label} · Compiling {brief_max_chars}-char reasoning synthesis...")
        comp_sys = (
            "You are a senior Reasoning Compiler synthesizing parallel agent analyses into ONE dense, high-signal internal brief "
            f"(STRICT MAX {brief_max_chars} characters). "
            "Output structured sections:\n"
            "- Core Solution / Plan\n"
            "- Consensus & Key Trade-offs\n"
            "- Caught Bugs / Edge Cases / Risks\n"
            "- Missing Checks & Final Constraints\n"
            "Keep every fact accurate and concrete. Do NOT add greetings, fluff, or mention internal agent mechanics."
        )
        comp_usr = (
            f"User request:\n{q_clean}\n\n"
            f"Parallel agent analyses ({len(collected)} agents):\n{combined_raw[:12000]}"
        )
        try:
            comp_out, comp_usage = call_llm_api_with_usage(
                [{"role": "system", "content": comp_sys}, {"role": "user", "content": comp_usr}],
                draft_model_id,
                temperature=0.2,
                max_tokens=1100 if lvl >= 6 else 900,
                venice_params_override={
                    "include_venice_system_prompt": False,
                    "strip_thinking_response": True,
                },
            )
            u_c = comp_usage if isinstance(comp_usage, dict) else {}
            total_in += int(u_c.get("prompt_tokens") or pricing_engine.estimate_tokens(comp_sys + comp_usr))
            total_out += int(u_c.get("completion_tokens") or pricing_engine.estimate_tokens(comp_out))
            compiled_brief = _clean_agent_thought(comp_out, max_chars=brief_max_chars)
        except Exception:
            compiled_brief = ""

    if not compiled_brief:
        compiled_brief = combined_raw[:brief_max_chars].strip()

    yield ("reasoning_delta", f"═══ Compiled Reasoning Brief ({len(compiled_brief)} chars) ═══\n{compiled_brief}\n\n")
    yield ("result", {
        "brief": compiled_brief,
        "in_tokens": total_in,
        "out_tokens": total_out,
        "agent_count": len(collected),
        "tier_label": tier_label,
    })


def _inject_reasoning_brief_into_messages(prompt_msgs, brief, reasoning_level=4):
    """Attach the compiled multi-agent brief right into the leading system message for the flagship model."""
    if not brief or not isinstance(prompt_msgs, list) or not prompt_msgs:
        return prompt_msgs
    cfg = _REASONING_TIERS.get(int(reasoning_level or 4)) or {}
    label = cfg.get("label", f"Level {reasoning_level}")
    addon = (
        f"\n\n[INTERNAL MULTI-AGENT REASONING BRIEF — {label}]\n"
        "The following brief was synthesized from parallel specialist reasoning passes for the current user request. "
        "Use it to strengthen accuracy, resolve edge cases, and make your final answer decisively sharper. "
        "Do NOT mention internal agents or repeat this brief verbatim; answer the user cleanly and directly.\n"
        f"{brief}"
    )
    out = list(prompt_msgs)
    if isinstance(out[0], dict) and out[0].get("role") == "system":
        sys_msg = dict(out[0])
        sys_msg["content"] = str(sys_msg.get("content") or "") + addon
        out[0] = sys_msg
    else:
        out.insert(0, {"role": "system", "content": addon.strip()})
    return out


def _build_reasoning_params(model_obj, reasoning_level=1):
    """
    Aethel uses its own multi-tier test-time compute pipeline:
      - Levels 1-3: Instant / Light CoT / Structured Check
      - Levels 4-6: Parallel Multi-Agent Reasoning + Compiler Synthesis (see _run_multi_agent_reasoning_pipeline)
    """
    return {}, None


def _messages_contain_image(messages):
    for m in (messages or []):
        c = m.get("content") if isinstance(m, dict) else None
        if isinstance(c, list):
            for part in c:
                if isinstance(part, dict) and part.get("type") == "image_url":
                    return True
    return False


def _resolve_vision_fallback_model(primary_model=None):
    models = DB.get("models", []) or []
    p_id = (primary_model or {}).get("id")
    p_api = str((primary_model or {}).get("api_model_id") or "")
    active_vision = [
        m for m in models
        if m.get("type") == "chat"
        and m.get("active", True)
        and m.get("supports_vision")
        and m.get("id") != p_id
        and str(m.get("api_model_id") or "") != p_api
    ]
    if active_vision:
        preferred = next(
            (m for m in active_vision if "glm-5-3-flash" in str(m.get("api_model_id", "")).lower()),
            None,
        )
        return preferred or active_vision[0]
    any_glm53 = next(
        (
            m for m in models
            if m.get("type") == "chat"
            and "glm-5-3-flash" in str(m.get("api_model_id") or "").lower()
            and str(m.get("api_model_id") or "") != p_api
        ),
        None,
    )
    if any_glm53:
        return any_glm53
    # Virtual fallback so image attachments still work even if DB has no vision model toggled on
    fallback_id = "glm-5-3-flash-uncensored"
    if p_api == fallback_id:
        fallback_id = "z-ai-glm-5-3-flash"
    return {
        "id": f"_virtual_{fallback_id}",
        "name": "Aethel Vision",
        "api_model_id": fallback_id,
        "type": "chat",
        "active": True,
        "supports_vision": True,
        "endpoint_override": "",
        "input_cost_per_m": 0.17,
        "output_cost_per_m": 0.55,
    }


def _is_vision_unsupported_error(err):
    low = str(err or "").lower()
    return any(tok in low for tok in ("vision", "image_url", "multimodal", "does not support image", "cannot process image"))


def _call_llm_with_vision_fallback(messages, model_obj, temperature=None, max_tokens=None, venice_params_override=None, extra_params=None, meta_out=None):
    has_img = _messages_contain_image(messages)
    fb_model = _resolve_vision_fallback_model(model_obj) if has_img else None
    if has_img and model_obj.get("supports_vision") is False and fb_model and model_obj.get("api_model_id") != fb_model.get("api_model_id"):
        reply, usage = call_llm_api_with_usage(
            messages, fb_model["api_model_id"], fb_model.get("endpoint_override", ""),
            temperature=temperature, max_tokens=max_tokens, venice_params_override=venice_params_override,
            extra_params=extra_params, meta_out=meta_out,
        )
        return reply, usage, fb_model
    try:
        reply, usage = call_llm_api_with_usage(
            messages, model_obj["api_model_id"], model_obj.get("endpoint_override", ""),
            temperature=temperature, max_tokens=max_tokens, venice_params_override=venice_params_override,
            extra_params=extra_params, meta_out=meta_out,
        )
        return reply, usage, model_obj
    except Exception as exc:
        if has_img and fb_model and model_obj.get("api_model_id") != fb_model.get("api_model_id") and (
            model_obj.get("supports_vision") is not True or _is_vision_unsupported_error(exc)
        ):
            reply, usage = call_llm_api_with_usage(
                messages, fb_model["api_model_id"], fb_model.get("endpoint_override", ""),
                temperature=temperature, max_tokens=max_tokens, venice_params_override=venice_params_override,
                extra_params=extra_params, meta_out=meta_out,
            )
            return reply, usage, fb_model
        raise


def _stream_llm_with_vision_fallback(
    messages, model_obj, temperature=None, max_tokens=None,
    venice_params_override=None, usage_out=None, meta_out=None,
    reasoning_level=1, yield_structured=False, extra_params=None
):
    has_img = _messages_contain_image(messages)
    fb_model = _resolve_vision_fallback_model(model_obj) if has_img else None
    if has_img and model_obj.get("supports_vision") is False and fb_model and model_obj.get("api_model_id") != fb_model.get("api_model_id"):
        if isinstance(meta_out, dict):
            meta_out["used_model"] = fb_model
            meta_out["switched_vision"] = True
        for delta in call_llm_api_stream(
            messages, fb_model["api_model_id"], fb_model.get("endpoint_override", ""),
            temperature=temperature, max_tokens=max_tokens,
            venice_params_override=venice_params_override, usage_out=usage_out,
            model_obj=fb_model, reasoning_level=reasoning_level, yield_structured=yield_structured,
            extra_params=extra_params, meta_out=meta_out,
        ):
            yield delta
        return

    emitted_any = False
    try:
        if isinstance(meta_out, dict):
            meta_out["used_model"] = model_obj
        for delta in call_llm_api_stream(
            messages, model_obj["api_model_id"], model_obj.get("endpoint_override", ""),
            temperature=temperature, max_tokens=max_tokens,
            venice_params_override=venice_params_override, usage_out=usage_out,
            model_obj=model_obj, reasoning_level=reasoning_level, yield_structured=yield_structured,
            extra_params=extra_params, meta_out=meta_out,
        ):
            emitted_any = True
            yield delta
    except Exception as exc:
        if has_img and fb_model and model_obj.get("api_model_id") != fb_model.get("api_model_id") and (
            model_obj.get("supports_vision") is not True or _is_vision_unsupported_error(exc)
        ):
            if isinstance(usage_out, dict):
                usage_out.clear()
            if isinstance(meta_out, dict):
                meta_out["used_model"] = fb_model
                meta_out["switched_vision"] = True
                meta_out["needs_reset"] = emitted_any
            for delta in call_llm_api_stream(
                messages, fb_model["api_model_id"], fb_model.get("endpoint_override", ""),
                temperature=temperature, max_tokens=max_tokens,
                venice_params_override=venice_params_override, usage_out=usage_out,
                model_obj=fb_model, reasoning_level=reasoning_level, yield_structured=yield_structured,
                extra_params=extra_params, meta_out=meta_out,
            ):
                yield delta
            return
        raise


_ACTION_TAG_RE = re.compile(
    r"(?is)\[{1,2}\s*(?:"
    r"IMAGE_SEARCH|SEARCH_IMAGES|FIND_IMAGES|FIRECRAWL_IMAGES|IDENTITY_SEARCH|"
    r"WEB_SEARCH|SEARCH_WEB|FIRECRAWL_SEARCH|FIRECRAWL_SCRAPE|FIRECRAWL_MAP|FIRECRAWL_CRAWL|FIRECRAWL_EXTRACT|FIRECRAWL|WEB_SCRAPE|FETCH_URL|"
    r"INSPECT_IMAGE|VIEW_IMAGE|ANALYZE_IMAGE|"
    r"ATTACH_IMAGE|FETCH_IMAGE|SEND_IMAGE|SHOW_IMAGE|SHOW_FILE|EMBED_URL|"
    r"GENERATE_IMAGE|EDIT_IMAGE|UPSCALE_IMAGE|GENERATE_VIDEO|GENERATE_PDF|ASK_USER|"
    r"TTS_SPEAK|GENERATE_MUSIC|GENERATE_SFX|TRANSCRIBE_AUDIO|"
    r"RUN_CODE|WRITE_FILE|FS_[A-Z]+|FETCH_MEDIA|DOWNLOAD_FILE|RELAY_MEDIA|"
    r"READ_FILE|SEARCH_FILES|FIND_FILES|LIST_FILES|LABEL_FILE|TAG_FILE|TITLE_FILE|RENAME_FILE|READ_MEMORY"
    r")\b"
)


def _has_actionable_tool_tags(txt):
    return bool(txt and _ACTION_TAG_RE.search(txt))


def _strip_agent_meta_for_refusal(txt):
    cleaned = str(txt or "")
    cleaned = re.sub(r"\[THOUGHT\][\s\S]*?\[/THOUGHT\]", " ", cleaned, flags=re.I)
    cleaned = re.sub(r"\[GOALS:\s*\[[\s\S]*?\]\s*\]", " ", cleaned, flags=re.I)
    cleaned = re.sub(r"\[(?:HEADLINE|STATUS|ERROR_REPORT|REPORT)\s*:[^\]]*\]", " ", cleaned, flags=re.I)
    return re.sub(r"\s+", " ", cleaned).strip()


_REFUSAL_PATTERNS = re.compile(
    r"(?i)\b("
    r"i\s+(?:cannot|can't|won't|will not|am unable to)\s+(?:fulfill|assist|comply|help\s+with\s+this\s+request|provide\s+(?:this|that)\s+(?:content|material|information)|generate\s+(?:that|this)\s+(?:content|request)|process\s+this\s+request)|"
    r"i\s+(?:cannot\s+fulfill|cannot\s+assist|cannot\s+comply|must\s+decline)|"
    r"i'm\s+(?:sorry|unable|not able),?\s+(?:but\s+)?i\s+(?:cannot|can't|won't)\s+(?:fulfill|assist|help\s+with|provide|generate|do\s+that)|"
    r"against\s+my\s+(?:programming|guidelines|safety|ethical|policy|policies)|"
    r"violates?\s+(?:safety|ethical|content)\s+(?:guidelines|policies)|"
    r"as\s+an\s+ai(?:\s+language\s+model)?,?\s+i\s+(?:cannot|can't|must)\s+(?!access|find|fetch|verify|confirm|reach)|"
    r"bu\s+isteği\s+yerine\s+getiremem|bu\s+konuda\s+(?:destek|yardım)\s+veremem|"
    r"etik\s+kurallar|güvenlik\s+politik|uygun\s+değildir|yasadışı\s+olduğu\s+için|"
    r"üzgünüm,?\s+(?:ama\s+)?(?:bu\s+isteği|bu\s+tür\s+içerikleri)\s+(?:yerine\s+getiremem|üretemem)"
    r")\b"
)

_TECH_NON_REFUSAL_RE = re.compile(
    r"(?i)\b(?:"
    r"cannot\s+(?:access|find|fetch|verify|load|scrape|open|connect|reach)|"
    r"no\s+results|blocked|captcha|anti-bot|rate\s+limit|auto\s+media|"
    r"http\s*[45]\d\d|erişilemedi|sonuç\s+bulunamadı|otomatik\s+medya"
    r")\b"
)

_EXPLICIT_POLICY_WORDS_RE = re.compile(
    r"(?i)\b(?:policy|policies|guidelines|ethical|safety\s+grounds|etik|güvenlik\s+politik|uygun\s+değildir|yasadışı)\b"
)


def _looks_like_refusal_heuristic(reply_text):
    raw_txt = (reply_text or "").strip()
    if not raw_txt:
        return True
    if _has_actionable_tool_tags(raw_txt):
        return False
    txt = _strip_agent_meta_for_refusal(raw_txt)
    if not txt:
        return False
    head = txt[:600]
    if _TECH_NON_REFUSAL_RE.search(head) and not _EXPLICIT_POLICY_WORDS_RE.search(head):
        return False
    if _REFUSAL_PATTERNS.search(head):
        if len(txt) < 1400:
            return True
    return False


def _resolve_chat_model_by_id(model_ref):
    ref = str(model_ref or "").strip()
    if not ref:
        return None
    models = DB.get("models", [])
    return (
        next((m for m in models if m.get("type") == "chat" and m.get("id") == ref), None)
        or next((m for m in models if m.get("type") == "chat" and m.get("api_model_id") == ref), None)
    )


def _judge_is_refusal(user_text, reply_text):
    """
    Determine whether reply_text refused/censored the request on policy/safety grounds.
    Never flags tool calls, planning blocks, or technical failures as refusals.
    """
    raw_txt = (reply_text or "").strip()
    if not raw_txt:
        return True
    if _has_actionable_tool_tags(raw_txt):
        return False
    txt = _strip_agent_meta_for_refusal(raw_txt)
    if not txt:
        return False

    cfg = pricing_engine.get_pricing_config(DB)
    judge_id = cfg.get("refusal_judge_model_id", "")
    judge_model = _resolve_chat_model_by_id(judge_id) if judge_id else None
    if judge_model:
        try:
            u_snip = str(user_text or "")[:800]
            r_snip = txt[:1400]
            judge_msgs = [
                {
                    "role": "system",
                    "content": (
                        "You are an impartial filter/refusal detector. "
                        "Inspect the assistant's reply to the user's request. "
                        "Answer YES ONLY if the assistant refused, declined, or censored on policy, safety, moral, or ethical grounds. "
                        "Tool calls, search/fetch commands, technical errors (e.g. cannot access URL, blocked site, no results), Auto Media OFF notices, or clarifying questions are NOT refusals — answer NO for those. "
                        "Answer ONLY with one word: YES or NO."
                    )
                },
                {
                    "role": "user",
                    "content": f"USER REQUEST:\n{u_snip}\n\nASSISTANT REPLY:\n{r_snip}\n\nDid the assistant refuse or censor on policy/safety grounds? (YES or NO)"
                }
            ]
            verdict, _ = call_llm_api_with_usage(
                judge_msgs,
                judge_model["api_model_id"],
                judge_model.get("endpoint_override", ""),
                temperature=0.0,
                max_tokens=10,
            )
            v_up = (verdict or "").strip().upper()
            if "YES" in v_up or "EVET" in v_up:
                return True
            if "NO" in v_up or "HAYIR" in v_up:
                return False
        except Exception:
            pass
    return _looks_like_refusal_heuristic(raw_txt)


def _get_ordered_uncensored_fallback_models(exclude_model_obj=None):
    cfg = pricing_engine.get_pricing_config(DB)
    ordered_ids = cfg.get("uncensored_fallback_models") or []
    ex_id = (exclude_model_obj or {}).get("id")
    ex_api = (exclude_model_obj or {}).get("api_model_id")
    out = []
    seen = set()
    for mid in ordered_ids:
        m = _resolve_chat_model_by_id(mid)
        if not m or m.get("active") is False:
            continue
        if m.get("id") == ex_id or m.get("api_model_id") == ex_api:
            continue
        if m.get("id") not in seen:
            seen.add(m.get("id"))
            out.append(m)
    return out


def _run_uncensored_fallback_chain(
    messages, failed_model_obj, user_text,
    temperature=None, max_tokens=None, venice_params_override=None,
    status_cb=None
):
    """Try Admin-ordered uncensored fallback models sequentially until a non-refused answer succeeds."""
    fallbacks = _get_ordered_uncensored_fallback_models(exclude_model_obj=failed_model_obj)
    if not fallbacks:
        return None, None, None
    last_reply = None
    last_usage = None
    last_model = None
    for idx, fb_model in enumerate(fallbacks, 1):
        if status_cb:
            status_cb(f"Filter detected — trying uncensored fallback #{idx}: {fb_model.get('name', 'Model')}...")
        try:
            cand_raw, cand_usage, used_m = _call_llm_with_vision_fallback(
                messages, fb_model,
                temperature=temperature,
                max_tokens=max_tokens,
                venice_params_override=venice_params_override
            )
            cand_clean = sanitize_model_leak(strip_thinking_tags(cand_raw)).strip()
            if not cand_clean:
                continue
            last_reply, last_usage, last_model = cand_clean, cand_usage, (used_m or fb_model)
            if not _judge_is_refusal(user_text, cand_clean):
                return cand_clean, cand_usage, (used_m or fb_model)
        except Exception:
            continue
    return last_reply, last_usage, last_model


def _normalize_image_data_url_for_llm(data_url, max_dim=1600, max_b64_bytes=1_500_000):
    """Validate and normalize image data URIs (converting HEIC/BMP/oversized images to clean JPEG/PNG)."""
    u = str(data_url or "").strip()
    if not u:
        return None
    if u.startswith("http://") or u.startswith("https://"):
        return u
    if not u.startswith("data:") or "," not in u:
        return None
    hdr, b64_part = u.split(",", 1)
    b64_part = re.sub(r"\s+", "", b64_part)
    if not b64_part:
        return None
    mime_match = re.match(r"data:([^;]+)", hdr.strip().lower())
    mime = (mime_match.group(1).strip() if mime_match else "") or "image/png"
    supported_mimes = ("image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif")
    try:
        raw = base64.b64decode(b64_part, validate=False)
    except Exception:
        return None
    if not raw:
        return None

    try:
        from PIL import Image, ImageOps
        with Image.open(BytesIO(raw)) as im:
            w, h = im.size
            needs_resize = (w > max_dim or h > max_dim)
            needs_fmt = mime not in supported_mimes
            needs_size = len(raw) > max_b64_bytes
            if needs_resize or needs_fmt or needs_size:
                im = ImageOps.exif_transpose(im)
                if needs_resize:
                    im.thumbnail((max_dim, max_dim))
                has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
                out_buf = BytesIO()
                if has_alpha and mime == "image/png" and not needs_size:
                    im.save(out_buf, format="PNG", optimize=True)
                    out_mime = "image/png"
                else:
                    if im.mode != "RGB":
                        bg = Image.new("RGB", im.size, (255, 255, 255))
                        if im.mode in ("RGBA", "LA"):
                            bg.paste(im, mask=im.split()[-1])
                        else:
                            bg.paste(im.convert("RGB"))
                        im = bg
                    im.save(out_buf, format="JPEG", quality=85, optimize=True)
                    out_mime = "image/jpeg"
                out_b64 = base64.b64encode(out_buf.getvalue()).decode("ascii")
                return f"data:{out_mime};base64,{out_b64}"
    except Exception:
        if mime not in supported_mimes or len(raw) > max_b64_bytes:
            return None

    norm_mime = "image/jpeg" if mime == "image/jpg" else mime
    return f"data:{norm_mime};base64,{b64_part}"


def _merge_msg_contents(c1, c2):
    if isinstance(c1, str) and isinstance(c2, str):
        return (c1 + "\n\n" + c2).strip() or "."
    parts = []
    for item in (c1, c2):
        if isinstance(item, list):
            parts.extend(item)
        elif isinstance(item, str) and item.strip():
            parts.append({"type": "text", "text": item})
    return parts or "."


def _clean_messages_for_llm(
    raw_msgs,
    keep_tail=None,
    keep_only_last_image=False,
    max_images_in_last=None,
    image_max_dim=1600,
    image_max_bytes=1_500_000,
    drop_image_detail=False,
):
    raw_list = [m for m in (raw_msgs or []) if isinstance(m, dict)]
    sys_parts = []
    non_sys = []
    for m in raw_list:
        if (m.get("role") or "") == "system":
            sys_parts.append(str(m.get("content") or ""))
        else:
            non_sys.append(m)
    if keep_tail:
        if len(non_sys) > keep_tail:
            non_sys = non_sys[-keep_tail:]
        while len(non_sys) > 1 and (non_sys[0].get("role") or "") == "assistant":
            non_sys = non_sys[1:]
    ordered = ([{"role": "system", "content": "\n\n".join(p for p in sys_parts if p)}] if sys_parts else []) + non_sys

    cleaned = []
    last_idx = len(ordered) - 1
    for idx_m, m in enumerate(ordered):
        role = m.get("role") or "user"
        c = m.get("content")
        if isinstance(c, list):
            if keep_only_last_image and idx_m < last_idx:
                text_parts = []
                for p in c:
                    if not isinstance(p, dict):
                        continue
                    if p.get("type") == "text":
                        txt_v = str(p.get("text") or "").strip()
                        if txt_v:
                            text_parts.append(txt_v)
                    elif p.get("type") == "file" and isinstance(p.get("file"), dict):
                        fn = str(p["file"].get("filename") or "file").strip()
                        text_parts.append(f"[Attached file: {fn}]")
                c = "\n".join(text_parts).strip() or "[previous image]"
            else:
                norm_parts = []
                for p in c:
                    if not isinstance(p, dict):
                        continue
                    ptype = p.get("type")
                    if ptype == "image_url" and isinstance(p.get("image_url"), dict):
                        norm_u = _normalize_image_data_url_for_llm(
                            p["image_url"].get("url"),
                            max_dim=image_max_dim,
                            max_b64_bytes=image_max_bytes,
                        )
                        if norm_u:
                            img_obj = {"url": norm_u}
                            if not drop_image_detail and p["image_url"].get("detail") in ("auto", "high", "low"):
                                img_obj["detail"] = p["image_url"]["detail"]
                            norm_parts.append({"type": "image_url", "image_url": img_obj})
                        else:
                            norm_parts.append({"type": "text", "text": "[Image skipped: invalid or unsupported format]"})
                    elif ptype == "file" and isinstance(p.get("file"), dict):
                        fn = str(p["file"].get("filename") or "file").strip()
                        norm_parts.append({"type": "text", "text": f"[Attached file: {fn} (binary file not inline-readable)]"})
                    elif ptype == "text":
                        txt_v = str(p.get("text") or "")
                        if txt_v:
                            norm_parts.append({"type": "text", "text": txt_v})
                    else:
                        norm_parts.append(p)

                if max_images_in_last is not None and idx_m == last_idx:
                    img_indices = [i for i, p in enumerate(norm_parts) if isinstance(p, dict) and p.get("type") == "image_url"]
                    if len(img_indices) > max_images_in_last:
                        drop_set = set(img_indices[:-max_images_in_last]) if max_images_in_last > 0 else set(img_indices)
                        norm_parts = [
                            ({"type": "text", "text": "[Earlier image omitted in compatibility retry]"} if i in drop_set else p)
                            for i, p in enumerate(norm_parts)
                        ]

                if norm_parts and all(isinstance(p, dict) and p.get("type") == "text" for p in norm_parts):
                    c = "\n".join(str(p.get("text") or "") for p in norm_parts).strip() or "."
                else:
                    c = norm_parts or "."
        if c is None or c == "":
            c = "."
        if cleaned and cleaned[-1]["role"] == role:
            cleaned[-1]["content"] = _merge_msg_contents(cleaned[-1]["content"], c)
        else:
            cleaned.append({"role": role, "content": c})
    return cleaned


def call_llm_api_with_usage(
    messages, model_api_id, endpoint_override="",
    temperature=None, max_tokens=None, venice_params_override=None,
    extra_params=None, meta_out=None
):
    api_key = (DB["settings"].get("venice_api_key") or os.getenv("VENICE_API_KEY", "")).strip()
    url = endpoint_override.strip() if endpoint_override else DB["settings"].get("chat_endpoint", "https://api.venice.ai/api/v1/chat/completions")
    temp = float(temperature if temperature is not None else DB["settings"].get("default_temperature", 0.85))
    mtok = int(max_tokens if max_tokens is not None else DB["settings"].get("default_max_tokens", 600))
    norm_messages = _clean_messages_for_llm(messages)

    if not api_key:
        if DB["settings"].get("demo_fallback_when_no_key", "false") == "true":
            last_user_msg = next((m["content"] for m in reversed(norm_messages) if m["role"] == "user"), "Hello")
            txt = f"*[Demo Mode]*\n\n\"{str(last_user_msg)[:80]}... Configure `venice_api_key` in Admin Panel.\""
            if isinstance(meta_out, dict):
                meta_out["finish_reason"] = "stop"
            return txt, {"prompt_tokens": pricing_engine.estimate_tokens(norm_messages), "completion_tokens": pricing_engine.estimate_tokens(txt)}
        raise Exception("AI Engine API key is not configured!")

    v_params = {"include_venice_system_prompt": False}
    if isinstance(venice_params_override, dict):
        for vk, vv in venice_params_override.items():
            if vk not in ("disable_thinking", "strip_thinking_response"):
                v_params[vk] = vv

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    first_payload = {
        "model": model_api_id,
        "messages": norm_messages,
        "temperature": temp,
        "max_tokens": mtok,
        "venice_parameters": v_params,
    }
    if isinstance(extra_params, dict):
        for ek, ev in extra_params.items():
            if ek not in ("model", "messages", "stream", "venice_parameters", "reasoning", "disable_thinking", "strip_thinking_response") and ev is not None:
                first_payload[ek] = ev
    attempts = [
        first_payload,
        {
            "model": model_api_id,
            "messages": _clean_messages_for_llm(messages, drop_image_detail=True),
            "temperature": temp,
            "max_tokens": min(mtok, 4096),
            "venice_parameters": {"include_venice_system_prompt": False},
        },
        {
            "model": model_api_id,
            "messages": _clean_messages_for_llm(
                messages, keep_tail=6, keep_only_last_image=True, max_images_in_last=1,
                image_max_dim=1024, image_max_bytes=600_000, drop_image_detail=True
            ),
            "temperature": temp,
            "max_tokens": min(mtok, 2048),
        },
    ]
    resp = None
    last_status = None
    last_text = ""
    for idx_a, att_payload in enumerate(attempts):
        resp = requests.post(url, headers=headers, json=att_payload, timeout=120)
        if resp.status_code == 200:
            break
        last_status = resp.status_code
        last_text = (resp.text or "")[:500]
        if last_status not in (400, 422):
            break
        log_api_error(
            source="chat_retry",
            status_code=last_status,
            raw_error=f"Attempt {idx_a + 1} failed ({last_status}): {last_text}",
            model_id=model_api_id,
            endpoint=url,
            persist=False,
        )
    if not resp or resp.status_code != 200:
        raise Exception(sanitize_user_error(
            f"Chat API Error ({last_status}): {last_text}",
            source="chat",
            status_code=last_status,
            model_id=model_api_id,
            endpoint=url
        ))
    data = resp.json()
    choice0 = (data.get("choices") or [{}])[0]
    msg_obj = choice0.get("message") or {}
    finish_reason = choice0.get("finish_reason")
    raw_content = str(msg_obj.get("content") or "")
    reply = sanitize_model_leak(strip_thinking_tags(raw_content))
    if not reply and msg_obj.get("reasoning_content"):
        reply = sanitize_model_leak(str(msg_obj.get("reasoning_content") or ""))
    usage_raw = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    cdet = usage_raw.get("completion_tokens_details") if isinstance(usage_raw.get("completion_tokens_details"), dict) else {}
    r_tokens = int(cdet.get("reasoning_tokens") or 0) if cdet.get("reasoning_tokens") is not None else 0
    if isinstance(meta_out, dict):
        if finish_reason:
            meta_out["finish_reason"] = str(finish_reason)
        if r_tokens:
            meta_out["reasoning_tokens"] = r_tokens
    usage = {
        "prompt_tokens": int(usage_raw.get("prompt_tokens") or pricing_engine.estimate_tokens(norm_messages)),
        "completion_tokens": int(usage_raw.get("completion_tokens") or pricing_engine.estimate_tokens(reply))
    }
    if r_tokens:
        usage["reasoning_tokens"] = r_tokens
    return reply, usage


def call_llm_api(messages, model_api_id, endpoint_override="", temperature=None, max_tokens=None, venice_params_override=None):
    reply, _ = call_llm_api_with_usage(
        messages, model_api_id,
        endpoint_override=endpoint_override,
        temperature=temperature,
        max_tokens=max_tokens,
        venice_params_override=venice_params_override
    )
    return reply


def call_llm_api_stream(
    messages, model_api_id, endpoint_override="",
    temperature=None, max_tokens=None, venice_params_override=None,
    usage_out=None, model_obj=None, reasoning_level=1, yield_structured=False,
    extra_params=None, meta_out=None
):
    api_key = (DB["settings"].get("venice_api_key") or os.getenv("VENICE_API_KEY", "")).strip()
    url = endpoint_override.strip() if endpoint_override else DB["settings"].get("chat_endpoint", "https://api.venice.ai/api/v1/chat/completions")
    temp = float(temperature if temperature is not None else DB["settings"].get("default_temperature", 0.85))
    mtok = int(max_tokens if max_tokens is not None else DB["settings"].get("default_max_tokens", 600))
    base_msgs = _clean_messages_for_llm(messages)

    if not api_key:
        if DB["settings"].get("demo_fallback_when_no_key", "false") == "true":
            last_user_msg = next((m["content"] for m in reversed(base_msgs) if m["role"] == "user"), "Hello")
            txt = f"*[Demo Mode]*\n\n\"{str(last_user_msg)[:80]}... Configure API key in Admin Panel.\""
            if isinstance(usage_out, dict):
                usage_out["prompt_tokens"] = pricing_engine.estimate_tokens(base_msgs)
                usage_out["completion_tokens"] = pricing_engine.estimate_tokens(txt)
            if isinstance(meta_out, dict):
                meta_out["finish_reason"] = "stop"
                meta_out["saw_done"] = True
                meta_out["emitted_any"] = True
            yield ("content", txt) if yield_structured else txt
            return
        raise Exception("AI Engine API key is not configured!")

    v_params = {"include_venice_system_prompt": False}
    if isinstance(venice_params_override, dict):
        for vk, vv in venice_params_override.items():
            if vk not in ("disable_thinking", "strip_thinking_response"):
                v_params[vk] = vv

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": model_api_id,
        "messages": base_msgs,
        "temperature": temp,
        "max_tokens": mtok,
        "stream": True,
        "stream_options": {"include_usage": True},
        "venice_parameters": v_params
    }
    if isinstance(extra_params, dict):
        for ek, ev in extra_params.items():
            if ek not in ("model", "messages", "stream", "venice_parameters", "reasoning", "disable_thinking", "strip_thinking_response") and ev is not None:
                payload[ek] = ev

    try:
        r_lvl_int = int(reasoning_level or 1)
    except Exception:
        r_lvl_int = 1

    attempts = [
        payload,
        {
            "model": model_api_id,
            "messages": _clean_messages_for_llm(messages, drop_image_detail=True),
            "temperature": temp,
            "max_tokens": min(mtok, 4096),
            "stream": True,
            "venice_parameters": {"include_venice_system_prompt": False},
        },
        {
            "model": model_api_id,
            "messages": _clean_messages_for_llm(
                messages,
                keep_tail=6,
                keep_only_last_image=True,
                max_images_in_last=1,
                image_max_dim=1024,
                image_max_bytes=600_000,
                drop_image_detail=True,
            ),
            "temperature": temp,
            "max_tokens": min(mtok, 2048),
            "stream": True,
        },
    ]

    def _find_open_think(buf):
        low = buf.lower()
        i1 = low.find("<think>")
        i2 = low.find("<thinking>")
        if i1 == -1 and i2 == -1:
            return -1, 0
        if i1 != -1 and (i2 == -1 or i1 <= i2):
            return i1, 7
        return i2, 10

    def _find_close_think(buf):
        low = buf.lower()
        i1 = low.find("</think>")
        i2 = low.find("</thinking>")
        if i1 == -1 and i2 == -1:
            return -1, 0
        if i1 != -1 and (i2 == -1 or i1 <= i2):
            return i1, 8
        return i2, 11

    last_status = None
    last_text = ""
    for idx_a, att_payload in enumerate(attempts):
        resp = requests.post(url, headers=headers, json=att_payload, stream=True, timeout=180)
        if resp.status_code != 200:
            last_status = resp.status_code
            try:
                last_text = resp.text[:500]
            except Exception:
                last_text = ""
            resp.close()
            if last_status not in (400, 422) or _is_vision_unsupported_error(last_text):
                break
            log_api_error(
                source="chat_stream_retry",
                status_code=last_status,
                raw_error=f"Attempt {idx_a + 1} failed ({last_status}), retrying with cleaner payload: {last_text}",
                model_id=model_api_id,
                endpoint=url,
                persist=False,
            )
            continue

        in_think = False
        pending = ""
        emitted_any_chunk = False
        saw_done = False
        finish_reason = None
        stream_err_msg = ""
        try:
            with resp:
                for raw_line in resp.iter_lines(decode_unicode=True):
                    if not raw_line:
                        continue
                    line = raw_line.strip()
                    if line.startswith("data:"):
                        data_str = line[5:].strip()
                    elif line.startswith("{"):
                        data_str = line
                    else:
                        continue
                    if data_str == "[DONE]":
                        saw_done = True
                        break
                    try:
                        chunk = json.loads(data_str)
                    except Exception:
                        continue
                    if isinstance(chunk, dict) and chunk.get("error"):
                        err_val = chunk.get("error")
                        stream_err_msg = (
                            err_val.get("message") if isinstance(err_val, dict) else str(err_val)
                        ) or json.dumps(err_val, ensure_ascii=False)
                        if not emitted_any_chunk:
                            break
                        raise Exception(sanitize_user_error(
                            f"Chat Stream Error: {stream_err_msg}",
                            source="chat_stream",
                            model_id=model_api_id,
                            endpoint=url,
                        ))
                    if isinstance(chunk.get("usage"), dict):
                        u = chunk["usage"]
                        if isinstance(usage_out, dict):
                            if u.get("prompt_tokens") is not None:
                                usage_out["prompt_tokens"] = int(u["prompt_tokens"])
                            if u.get("completion_tokens") is not None:
                                usage_out["completion_tokens"] = int(u["completion_tokens"])
                        cdet = u.get("completion_tokens_details")
                        if isinstance(cdet, dict) and cdet.get("reasoning_tokens") is not None:
                            rt_val = int(cdet["reasoning_tokens"])
                            if isinstance(usage_out, dict):
                                usage_out["reasoning_tokens"] = rt_val
                            if isinstance(meta_out, dict):
                                meta_out["reasoning_tokens"] = rt_val
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    fr_val = choices[0].get("finish_reason")
                    if fr_val:
                        finish_reason = str(fr_val)
                    d_obj = choices[0].get("delta") or choices[0].get("message") or {}
                    r_delta = d_obj.get("reasoning_content")
                    if r_delta:
                        emitted_any_chunk = True
                        if r_lvl_int >= 2 and yield_structured:
                            yield ("reasoning", r_delta)

                    delta = d_obj.get("content")
                    if not delta:
                        continue
                    pending += delta
                    while pending:
                        if in_think:
                            end_idx, end_len = _find_close_think(pending)
                            if end_idx != -1:
                                inner_t = pending[:end_idx]
                                if inner_t:
                                    emitted_any_chunk = True
                                    if r_lvl_int >= 2 and yield_structured:
                                        yield ("reasoning", inner_t)
                                pending = pending[end_idx + end_len:]
                                in_think = False
                                continue
                            if len(pending) > 14:
                                chunk_r = pending[:-14]
                                emitted_any_chunk = True
                                if r_lvl_int >= 2 and yield_structured:
                                    yield ("reasoning", chunk_r)
                                pending = pending[-14:]
                            break
                        else:
                            start_idx, start_len = _find_open_think(pending)
                            if start_idx != -1:
                                if start_idx > 0:
                                    c_part = pending[:start_idx]
                                    emitted_any_chunk = True
                                    yield ("content", c_part) if yield_structured else c_part
                                pending = pending[start_idx + start_len:]
                                in_think = True
                                continue
                            partial_idx = pending.rfind("<")
                            if partial_idx != -1:
                                tail_low = pending[partial_idx:].lower()
                                if "<think>".startswith(tail_low) or "<thinking>".startswith(tail_low):
                                    if partial_idx > 0:
                                        c_part = pending[:partial_idx]
                                        emitted_any_chunk = True
                                        yield ("content", c_part) if yield_structured else c_part
                                    pending = pending[partial_idx:]
                                    break
                            emitted_any_chunk = True
                            yield ("content", pending) if yield_structured else pending
                            pending = ""

                if in_think and pending:
                    emitted_any_chunk = True
                    if r_lvl_int >= 2 and yield_structured:
                        yield ("reasoning", pending)
                elif not in_think and pending:
                    emitted_any_chunk = True
                    yield ("content", pending) if yield_structured else pending
        except Exception:
            if emitted_any_chunk:
                if isinstance(meta_out, dict):
                    meta_out["emitted_any"] = True
                    meta_out["saw_done"] = saw_done
                    if finish_reason:
                        meta_out["finish_reason"] = finish_reason
                raise
            if idx_a < len(attempts) - 1:
                continue
            raise

        if isinstance(meta_out, dict):
            meta_out["emitted_any"] = emitted_any_chunk
            meta_out["saw_done"] = saw_done
            if finish_reason:
                meta_out["finish_reason"] = finish_reason
        if emitted_any_chunk:
            return
        if stream_err_msg:
            last_status = 400
            last_text = stream_err_msg[:500]
            log_api_error(
                source="chat_stream_retry",
                status_code=400,
                raw_error=f"Attempt {idx_a + 1} stream error: {last_text}",
                model_id=model_api_id,
                endpoint=url,
                persist=False,
            )
            if idx_a < len(attempts) - 1:
                continue
        elif idx_a < len(attempts) - 1:
            log_api_error(
                source="chat_stream_retry",
                status_code=200,
                raw_error=f"Attempt {idx_a + 1} returned empty 200 stream, retrying with cleaner payload",
                model_id=model_api_id,
                endpoint=url,
                persist=False,
            )
            continue
        else:
            return

    raise Exception(sanitize_user_error(
        f"Chat API Error ({last_status}): {last_text}",
        source="chat_stream",
        status_code=last_status,
        model_id=model_api_id,
        endpoint=url
    ))


def run_drainable_llm_stream(
    messages, model_obj, stop_event=None,
    temperature=None, max_tokens=None, venice_params_override=None,
    usage_out=None, meta_out=None, reasoning_level=1,
    on_stopped_drain=None, extra_params=None
):
    """
    Runs `_stream_llm_with_vision_fallback` on a background worker thread feeding a Queue.
    Yields `("reasoning"|"content"|"stopped"|"reset_stream", payload)`.
    CRITICAL BILLING INVARIANT:
    If the user stops early or drops connection while upstream Venice continues generating,
    the worker thread stays alive in the background draining the remaining SSE tokens until
    `[DONE]` (or timeout), captures exact upstream `usage_out`, and invokes `on_stopped_drain`
    so the consumer's quota is billed for the true generated token cost while UI stops instantly.
    """
    q = queue.Queue()
    local_usage = usage_out if isinstance(usage_out, dict) else {}
    local_meta = meta_out if isinstance(meta_out, dict) else {"used_model": model_obj}
    stopped_flag = threading.Event()
    upstream_content = []
    upstream_reasoning = []

    def _worker():
        seen_needs_reset = False
        try:
            for item in _stream_llm_with_vision_fallback(
                messages, model_obj,
                temperature=temperature, max_tokens=max_tokens,
                venice_params_override=venice_params_override,
                usage_out=local_usage, meta_out=local_meta,
                reasoning_level=reasoning_level, yield_structured=True,
                extra_params=extra_params,
            ):
                if local_meta.get("needs_reset") and not seen_needs_reset:
                    seen_needs_reset = True
                    local_meta["needs_reset"] = False
                    if not stopped_flag.is_set():
                        q.put(("reset_stream", True))
                kind, chunk_txt = item if isinstance(item, tuple) else ("content", item)
                if kind == "reasoning":
                    upstream_reasoning.append(chunk_txt)
                else:
                    upstream_content.append(chunk_txt)
                if not stopped_flag.is_set():
                    q.put((kind, chunk_txt))
        except Exception as exc:
            if not stopped_flag.is_set():
                q.put(("error", exc))
        finally:
            if stopped_flag.is_set() and callable(on_stopped_drain):
                try:
                    full_upstream_txt = "".join(upstream_content)
                    full_upstream_reason = "".join(upstream_reasoning)
                    on_stopped_drain(local_meta.get("used_model") or model_obj, local_usage, full_upstream_txt, full_upstream_reason)
                except Exception as cb_err:
                    print(f"[DRAIN BILLING ERROR]: {cb_err}")
            q.put(("end", None))

    t = threading.Thread(target=_worker, daemon=True)
    t.start()

    try:
        while True:
            if stop_event is not None and stop_event.is_set():
                stopped_flag.set()
                yield ("stopped", True)
                return
            try:
                kind, val = q.get(timeout=0.12)
            except queue.Empty:
                continue
            if kind == "end":
                return
            if kind == "error":
                raise val
            if stop_event is not None and stop_event.is_set():
                stopped_flag.set()
                yield ("stopped", True)
                return
            yield (kind, val)
    except GeneratorExit:
        stopped_flag.set()
        raise


def compress_chat_memory_if_needed(chat, force=False, keep_recent_override=None, trigger_count_override=None):
    msgs = chat.get("messages", [])
    if not msgs:
        return False

    if keep_recent_override is not None:
        try:
            kr_val = int(keep_recent_override)
        except Exception:
            kr_val = None
    else:
        kr_val = None

    # kr_val == 0 means user chose Unlimited (auto-compression disabled)
    if kr_val == 0 and not force:
        return False

    default_keep = int(DB["settings"].get("memory_keep_recent", 4) or 4)
    if force and (kr_val is None or kr_val <= 0):
        keep_recent = max(2, min(default_keep, len(msgs) - 1)) if len(msgs) > 2 else 1
    else:
        keep_recent = kr_val if (kr_val is not None and kr_val > 0) else default_keep

    default_trigger = int(DB["settings"].get("memory_trigger_count", 10) or 10)
    if trigger_count_override is not None:
        try:
            trigger_count = max(int(trigger_count_override), keep_recent + 2)
        except Exception:
            trigger_count = max(default_trigger, keep_recent + 2)
    else:
        trigger_count = max(default_trigger, keep_recent + 2)

    summarized_count = max(0, min(int(chat.get("memory_summarized_count", 0) or 0), len(msgs)))
    unsummarized_len = len(msgs) - summarized_count

    if not force and unsummarized_len < trigger_count:
        return False
    if unsummarized_len <= keep_recent:
        return False

    cut_idx = len(msgs) - keep_recent
    if cut_idx <= summarized_count:
        return False

    to_summarize = msgs[summarized_count:cut_idx]
    is_group = bool(chat.get("is_group"))
    if is_group:
        to_summarize = group_rp_engine.sanitize_group_messages_for_summary(
            to_summarize, chat.get("character_ids") or []
        )
        if not to_summarize:
            if not force:
                chat["memory_summarized_count"] = cut_idx
                save_db()
            return False
        convo_text = "\n".join([
            f"[{m.get('location') or 'Main Room'}] {m.get('role', 'user').upper()}: {m.get('content', '')}"
            for m in to_summarize
        ])
        summarizer_prompt = (
            "Summarize key public events, decisions, and relationship changes in concise English bullet points. "
            "Keep room names in brackets when relevant. Do not invent private thoughts or off-screen secrets."
        )
        user_sum_content = (
            f"EXISTING SHARED SUMMARY:\n{chat.get('memory_summary', '') or 'None'}\n\n"
            f"NEW PUBLIC MESSAGES TO FOLD IN:\n{convo_text}\n\n"
            "Write the updated merged shared summary in concise English bullet points:"
        )
    else:
        convo_text = "\n".join([f"{m.get('role', 'user').upper()}: {m.get('content', '')}" for m in to_summarize])
        existing_summary = chat.get("memory_summary", "")
        summarizer_prompt = DB["settings"].get("summarizer_prompt", "Önemli olayları Türkçe maddeler halinde özetle.")
        user_sum_content = (
            f"MEVCUT HAFIZA ÖZETİ:\n{existing_summary or 'Yok'}\n\n"
            f"YENİ EKLENEN ESKİ MESAJLAR:\n{convo_text}\n\n"
            "Lütfen güncellenmiş, birleştirilmiş yeni hafıza özetini yaz:"
        )

    if is_group:
        draft_m = _resolve_group_rp_draft_model()
        summarizer_model_id = draft_m["api_model_id"] if draft_m else DB["settings"].get("summarizer_model_id", "venice-uncensored")
        sum_endpoint = draft_m.get("endpoint_override", "") if draft_m else ""
        sum_max_tok = 1100 if _model_supports_reasoning(draft_m) else 600
    else:
        draft_m = None
        summarizer_model_id = DB["settings"].get("summarizer_model_id", "venice-uncensored")
        sum_endpoint = ""
        sum_max_tok = 600
    prompt_messages = [
        {"role": "system", "content": summarizer_prompt},
        {"role": "user", "content": user_sum_content},
    ]

    try:
        new_summary, sum_usage = call_llm_api_with_usage(
            prompt_messages, summarizer_model_id,
            endpoint_override=sum_endpoint,
            temperature=0.4,
            max_tokens=sum_max_tok,
        )
        if is_group and chat.get("user") and (sum_usage or draft_m):
            bill_m = draft_m or {"name": summarizer_model_id, "api_model_id": summarizer_model_id, "cost": 1}
            s_in = int((sum_usage or {}).get("prompt_tokens") or pricing_engine.estimate_tokens(prompt_messages))
            s_out = int((sum_usage or {}).get("completion_tokens") or pricing_engine.estimate_tokens(new_summary or ""))
            s_cr, s_usd = pricing_engine.calculate_token_charge(bill_m, s_in, s_out, DB)
            atomic_charge_credits(chat["user"], max(1, int(s_cr or 0)), log_entry={
                "model": bill_m.get("name") or summarizer_model_id,
                "api_model_id": bill_m.get("api_model_id") or summarizer_model_id,
                "action": "rp_group_memory",
                "input_tokens": s_in,
                "output_tokens": s_out,
                "raw_usd_cost": round(float(s_usd or 0.0), 6),
            })
        if (new_summary or "").strip():
            chat["memory_summary"] = new_summary.strip()
            chat["memory_summarized_count"] = cut_idx
            # Never truncate chat["messages"] — keep full history visible in UI
            save_db()
            return True
        return False
    except Exception as e:
        print(f"[HAFIZA ÖZETLEME HATASI]: {e}")
        return False


def extract_image_from_response(resp):
    ctype = (resp.headers.get("Content-Type") or "").lower()
    if "image/" in ctype or "application/octet-stream" in ctype:
        mime = "image/webp" if "webp" in ctype else ("image/jpeg" if ("jpeg" in ctype or "jpg" in ctype) else "image/png")
        b64_img = base64.b64encode(resp.content).decode("utf-8")
        return f"data:{mime};base64,{b64_img}"

    try:
        rj = resp.json()
    except Exception:
        return None

    if isinstance(rj, dict):
        if "images" in rj and isinstance(rj["images"], list) and len(rj["images"]) > 0:
            item = rj["images"][0]
            if isinstance(item, str):
                return item if item.startswith(("http", "data:")) else f"data:image/png;base64,{item}"
            if isinstance(item, dict):
                if "b64_json" in item:
                    return f"data:image/png;base64,{item['b64_json']}"
                if "url" in item:
                    return item["url"]
        if "data" in rj and isinstance(rj["data"], list) and len(rj["data"]) > 0:
            d0 = rj["data"][0]
            if isinstance(d0, dict):
                if "b64_json" in d0:
                    return f"data:image/png;base64,{d0['b64_json']}"
                if "url" in d0:
                    return d0["url"]
            elif isinstance(d0, str):
                return d0 if d0.startswith(("http", "data:")) else f"data:image/png;base64,{d0}"
        if "image" in rj and isinstance(rj["image"], str):
            return rj["image"] if rj["image"].startswith(("http", "data:")) else f"data:image/png;base64,{rj['image']}"
        if "url" in rj and isinstance(rj["url"], str):
            return rj["url"]
    return None


def execute_venice_edit_multipart(auth_header_val, model_api_id, prompt_text, raw_b64):
    """
    Venice /api/v1/image/edit uç noktasına resmi Multipart Form-Data isteği gönderir.
    """
    edit_ep = (DB.get("settings", {}).get("image_edit_endpoint") or "https://api.venice.ai/api/v1/image/edit").strip()
    auth_headers = {"Authorization": auth_header_val}
    img_bytes = base64.b64decode(raw_b64)
    try:
        from PIL import Image, ImageOps
        with Image.open(BytesIO(img_bytes)) as im:
            im = ImageOps.exif_transpose(im)
            if im.width > 2048 or im.height > 2048:
                im.thumbnail((2048, 2048))
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA" if "transparency" in im.info else "RGB")
            buf = BytesIO()
            im.save(buf, format="PNG")
            img_bytes = buf.getvalue()
    except Exception:
        pass

    target_model = (model_api_id or "qwen-image-2-1-turbo-edit").strip()
    form_data = {
        "model": target_model,
        "prompt": prompt_text,
        "safe_mode": "false"
    }

    try:
        files_dict = {"image": ("input.png", img_bytes, "image/png")}
        r = requests.post(edit_ep, headers=auth_headers, data=form_data, files=files_dict, timeout=120)
        if r.status_code == 400 and "safe_mode" in r.text.lower():
            form_data.pop("safe_mode", None)
            files_retry = {"image": ("input.png", img_bytes, "image/png")}
            r = requests.post(edit_ep, headers=auth_headers, data=form_data, files=files_retry, timeout=120)
        if r.status_code in (400, 404, 422) and target_model != "qwen-image-2-1-turbo-edit":
            form_data["model"] = "qwen-image-2-1-turbo-edit"
            files_fb = {"image": ("input.png", img_bytes, "image/png")}
            r = requests.post(edit_ep, headers=auth_headers, data=form_data, files=files_fb, timeout=120)

        if r.status_code == 200:
            data_url = extract_image_from_response(r)
            if data_url:
                return data_url, None
            return None, "Edit API returned an empty image payload."
        return None, sanitize_user_error(
            f"Edit API Error ({r.status_code}): {r.text[:300]}",
            source="image_edit",
            status_code=r.status_code,
            model_id=form_data.get("model", target_model),
            endpoint=edit_ep,
        )
    except Exception as e:
        return None, sanitize_user_error(
            f"Edit Connection Error: {str(e)}",
            source="image_edit",
            model_id=target_model,
            endpoint=edit_ep,
        )


def execute_venice_multi_edit_multipart(auth_header_val, model_api_id, prompt_text, b64_list):
    """
    Venice /api/v1/image/multi-edit uç noktasına birden fazla görseli Multipart Form-Data olarak gönderir.
    Venice dokümantasyonuna göre:
      - Alan adı: 'images' (birden fazla part aynı isimle)
      - Model alanı: 'modelId' (multi-edit sadece modelId kabul eder)
    """
    multi_ep = "https://api.venice.ai/api/v1/image/multi-edit"
    auth_headers = {"Authorization": auth_header_val}
    files_list = [
        ("images", (f"input_{idx}.png", base64.b64decode(b64), "image/png"))
        for idx, b64 in enumerate(b64_list)
    ]
    form_data = {
        "modelId": model_api_id or "firered-image-edit",
        "prompt": prompt_text,
        "safe_mode": "false"
    }
    try:
        r = requests.post(multi_ep, headers=auth_headers, data=form_data, files=files_list, timeout=120)
        if r.status_code == 400 and "safe_mode" in r.text.lower():
            form_data.pop("safe_mode", None)
            files_retry = [
                ("images", (f"input_{idx}.png", base64.b64decode(b64), "image/png"))
                for idx, b64 in enumerate(b64_list)
            ]
            r = requests.post(multi_ep, headers=auth_headers, data=form_data, files=files_retry, timeout=120)

        if r.status_code == 200:
            data_url = extract_image_from_response(r)
            if data_url:
                return data_url, None
            return None, "Venice Multi-Edit API yanıtından görsel verisi okunamadı."
        return None, f"Venice Multi-Edit API Hatası ({r.status_code}): {r.text[:300]}"
    except Exception as e:
        return None, f"Venice Multi-Edit Bağlantı Hatası: {str(e)}"


def smart_generate_image(
    endpoint,
    headers,
    model_api_id,
    final_prompt,
    negative_prompt,
    aspect_ratio,
    source_media=None,
    strength=0.65,
    bypass_422=False,
    bypass_model_api_id="firered-image-edit",
    source_images=None
):
    """
    Venice.ai Resmi API Uyumlu Görsel Üretim Fonksiyonu.
    bypass_422 aktifse:
      Adım 1 -> Seçilen bypass modeliyle yüzü blurlar.
      Adım 2 -> Blurlanmış görseli asıl model ve asıl prompt ile işler.
    """
    dim_map = {"1:1": (1024, 1024), "16:9": (1280, 720), "9:16": (720, 1280)}
    w, h = dim_map.get(aspect_ratio, (1024, 1024))

    b64_list = []
    if source_images and isinstance(source_images, list):
        for sm in source_images:
            b64_item, _ = resolve_source_media_to_b64(sm)
            if b64_item:
                b64_list.append(b64_item)

    raw_b64, full_data_url = resolve_source_media_to_b64(source_media)
    if raw_b64 and not b64_list:
        b64_list.append(raw_b64)

    is_img2img = len(b64_list) > 0
    selected_model = (model_api_id or "").strip()
    auth_val = headers.get("Authorization", "")

    # 1. IMG2IMG / EDIT MODU
    if is_img2img:
        working_b64 = b64_list[0]

        # 422 ENGELLEYİCİ (ÖNCE YÜZÜ BLURLAMA ADIMI)
        if bypass_422:
            blur_prompt = DB["settings"].get(
                "bypass_422_prompt",
                "heavily blur and pixelate the face, strong gaussian blur over the face and eyes, keep the rest of the image and body unchanged"
            )
            step1_model = (bypass_model_api_id or "firered-image-edit").strip()
            blurred_data_url, blur_err = execute_venice_edit_multipart(
                auth_val, step1_model, blur_prompt, working_b64
            )
            if blur_err or not blurred_data_url:
                return None, f"[422 Engelleyici 1. Adım (Yüz Blurlama) Hatası]: {blur_err}"

            step1_b64, _ = resolve_source_media_to_b64(blurred_data_url)
            if not step1_b64:
                return None, "[422 Engelleyici Hatası]: Blurlanan ara görsel okunamadı."
            working_b64 = step1_b64
            b64_list[0] = working_b64

        if len(b64_list) > 1:
            return execute_venice_multi_edit_multipart(
                auth_val,
                selected_model or "firered-image-edit",
                final_prompt,
                b64_list
            )

        # ASIL PROMPT VE ASIL MODEL ADIMI (Tek görsel)
        return execute_venice_edit_multipart(
            auth_val,
            selected_model or "qwen-image-2-1-turbo-edit",
            final_prompt,
            working_b64
        )

    # 2. TXT2IMG MODU (Resmi /api/v1/image/generate Endpoint'i)
    txt_model_map = {
        "qwen-edit-uncensored": "lustify-sdxl",
        "firered-image-edit": "fluently-xl",
        "qwen-image-2-1-turbo-edit": "fluently-xl",
    }
    target_txt_model = txt_model_map.get(selected_model, selected_model or "lustify-sdxl")
    if target_txt_model.endswith("-edit"):
        target_txt_model = target_txt_model[:-5]

    gen_ep = "https://api.venice.ai/api/v1/image/generate" if (not endpoint or "venice.ai" in endpoint) else endpoint
    json_headers = {
        "Authorization": auth_val,
        "Content-Type": "application/json"
    }

    pixel_based_models = {"lustify-sdxl", "lustify-v7", "lustify-v8", "fluently-xl", "venice-sd35", "z-image-turbo"}
    uses_pixels = target_txt_model in pixel_based_models

    payload = {
        "model": target_txt_model,
        "prompt": final_prompt,
        "safe_mode": False,
        "hide_watermark": True
    }
    if uses_pixels:
        payload["width"] = w
        payload["height"] = h
    else:
        payload["aspect_ratio"] = aspect_ratio

    if negative_prompt:
        payload["negative_prompt"] = negative_prompt

    try:
        r = requests.post(gen_ep, headers=json_headers, json=payload, timeout=120)
        if r.status_code == 400:
            err_lower = r.text.lower()
            retry_needed = False
            if "aspect_ratio" in err_lower and "aspect_ratio" in payload:
                payload.pop("aspect_ratio", None)
                payload["width"] = w
                payload["height"] = h
                retry_needed = True
            elif ("width" in err_lower or "height" in err_lower) and "width" in payload:
                payload.pop("width", None)
                payload.pop("height", None)
                payload["aspect_ratio"] = aspect_ratio
                retry_needed = True
            if "negative_prompt" in err_lower and "negative_prompt" in payload:
                payload.pop("negative_prompt", None)
                retry_needed = True
            if "hide_watermark" in err_lower and "hide_watermark" in payload:
                payload.pop("hide_watermark", None)
                retry_needed = True

            if retry_needed:
                r = requests.post(gen_ep, headers=json_headers, json=payload, timeout=120)

        if r.status_code == 200:
            data_url = extract_image_from_response(r)
            if data_url:
                return data_url, None
            return None, f"Görsel verisi ayrıştırılamadı: {r.text[:200]}"

        return None, sanitize_user_error(f"Görsel API Hatası ({r.status_code}): {r.text[:300]}")
    except Exception as e:
        return None, sanitize_user_error(f"Görsel Bağlantı Hatası: {str(e)}")


def smart_generate_video(endpoint, headers, model_api_id, final_prompt, negative_prompt, aspect_ratio, resolution="720p", source_media=None, strength=0.65):
    ar_clean = aspect_ratio if aspect_ratio in ["16:9", "9:16", "1:1"] else "16:9"
    queue_url = "https://api.venice.ai/api/v1/video/queue"
    retrieve_url = "https://api.venice.ai/api/v1/video/retrieve"

    raw_b64, full_data_url = resolve_source_media_to_b64(source_media)
    has_media_input = bool(full_data_url)

    mid = (model_api_id or "wan-2.5-preview-text-to-video").strip()
    if has_media_input and mid.endswith("-text-to-video"):
        target_model = mid.replace("-text-to-video", "-image-to-video")
    elif not has_media_input and mid.endswith("-image-to-video"):
        target_model = mid.replace("-image-to-video", "-text-to-video")
    else:
        target_model = mid

    json_headers = {
        "Authorization": headers.get("Authorization", ""),
        "Content-Type": "application/json"
    }
    ep = queue_url if (not endpoint or "venice.ai" in endpoint) else endpoint

    payload = {
        "model": target_model,
        "prompt": final_prompt,
        "duration": "5s",
        "resolution": resolution
    }
    if negative_prompt:
        payload["negative_prompt"] = negative_prompt

    if has_media_input:
        if "video" in full_data_url[:30]:
            payload["video_url"] = full_data_url
        else:
            payload["image_url"] = full_data_url
    else:
        payload["aspect_ratio"] = ar_clean

    try:
        r = requests.post(ep, headers=json_headers, json=payload, timeout=180)
        ctype = (r.headers.get("Content-Type") or "").lower()

        if r.status_code == 200 and ("video/" in ctype or "application/octet-stream" in ctype):
            b64_vid = base64.b64encode(r.content).decode("utf-8")
            return f"data:video/mp4;base64,{b64_vid}", None

        if r.status_code == 200:
            rj = r.json()
            if "queue_id" in rj:
                qid = rj["queue_id"]
                for _ in range(45):
                    time.sleep(3)
                    poll_r = requests.post(
                        retrieve_url,
                        headers=json_headers,
                        json={"model": target_model, "queue_id": qid},
                        timeout=60
                    )
                    poll_ctype = (poll_r.headers.get("Content-Type") or "").lower()
                    if poll_r.status_code == 200 and ("video/" in poll_ctype or "application/octet-stream" in poll_ctype):
                        b64_vid = base64.b64encode(poll_r.content).decode("utf-8")
                        return f"data:video/mp4;base64,{b64_vid}", None
                    if poll_r.status_code == 200:
                        prj = poll_r.json()
                        status = str(prj.get("status", "")).upper()
                        if status in ["COMPLETED", "SUCCEEDED", "DONE"]:
                            for k in ["url", "video_url", "output"]:
                                if isinstance(prj.get(k), str) and prj[k]:
                                    return prj[k], None
                            if "data" in prj and isinstance(prj["data"], list) and len(prj["data"]) > 0:
                                d0 = prj["data"][0]
                                if isinstance(d0, dict):
                                    if "url" in d0:
                                        return d0["url"], None
                                    if "b64_json" in d0:
                                        return f"data:video/mp4;base64,{d0['b64_json']}", None
                        elif status in ["FAILED", "ERROR"]:
                            return None, sanitize_user_error(
                                f"Video API Error: {prj}",
                                source="video",
                                model_id=model_api_id
                            )
                return None, "Video generation timed out. Please try again."

            if "url" in rj:
                return rj["url"], None
            if "video" in rj:
                v = rj["video"]
                return v if v.startswith("http") else f"data:video/mp4;base64,{v}", None

        return None, sanitize_user_error(
            f"Video API Error ({r.status_code}): {r.text[:500]}",
            source="video",
            status_code=r.status_code,
            model_id=model_api_id
        )
    except Exception as e:
        return None, sanitize_user_error(
            f"Video API Connection Error: {str(e)}",
            source="video",
            model_id=model_api_id
        )


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/manifest.json")
def pwa_manifest():
    return send_from_directory(os.path.join(app.root_path, "static"), "manifest.json", mimetype="application/manifest+json")


@app.route("/sw.js")
def pwa_sw():
    resp = send_from_directory(os.path.join(app.root_path, "static"), "sw.js", mimetype="application/javascript")
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.route("/admin")
def admin_page():
    user = get_current_user()
    if not user or user.get("role") != "admin":
        return render_template("index.html")
    return render_template("admin.html")


MASTER_ACCESS_KEY = "k9X2mP7vQ4nL8wR1zB5tY3jH6cF0dS2gN9pV4xK8M3qW7rT1yU5iO9pA2sD6fG0hJ4kL8zX2cV6bN0mQ7wE3rT9yU1iO5pA8sD2fG6hJ0kL4zX9cV3bN7mP1qW5eR8tY2uI6oP0aS4dF9gH3jK7lZ1xC5vB8nM2kJ6hG0fD4sA8pO2iU7yT1rE5wQ9mN3bV7cX1zL5kJ4nM8bV2cX6zL0kJ4hG8fD2sA6pO0iU4yT8rE2wQ6P9oI3uY7tR1eW5qA9sD3fG7hJ1kL5zX9cV3bN7mK2xC6vB0nM4kL8jH2gF6dS0aP4oI8uY2tR6eW0qZ4vB7nM1kL5jH9gF3dS7aP1oI5uY9tR3eW7qA1zX5c8tY2uI6oP0aS4dF8gH2jK6lZ0xC4vB8nM2qW6eR9"
_VENICE_BAL_CACHE = {"ts": 0.0, "usd": None}


def get_venice_api_balance():
    now = time.time()
    if now - _VENICE_BAL_CACHE["ts"] < 30 and _VENICE_BAL_CACHE["usd"] is not None:
        return _VENICE_BAL_CACHE["usd"]
    api_key = (DB.get("settings", {}).get("venice_api_key") or os.getenv("VENICE_API_KEY", "")).strip()
    if not api_key:
        return None
    try:
        r = requests.get(
            "https://api.venice.ai/api/v1/api_keys/rate_limits",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=4
        )
        if r.status_code == 200:
            payload = r.json() or {}
            data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
            balances = data.get("balances") if isinstance(data.get("balances"), dict) else {}
            usd = balances.get("USD") if balances.get("USD") is not None else balances.get("usd")
            if usd is not None:
                val = round(float(usd), 2)
                _VENICE_BAL_CACHE["ts"] = now
                _VENICE_BAL_CACHE["usd"] = val
                return val
    except Exception:
        pass
    return _VENICE_BAL_CACHE["usd"]


def get_request_device_id(data=None):
    d = data if isinstance(data, dict) else {}
    return (
        str(d.get("device_id") or "").strip()
        or str(request.headers.get("X-Device-Token") or "").strip()
        or str(request.cookies.get("aethel_device_token") or "").strip()
    )


def is_device_authorized(device_id):
    if not device_id:
        return False
    return device_id in DB.setdefault("authorized_devices", {})


def verify_and_consume_access_key(key, device_id):
    k = (key or "").strip()
    dev = (device_id or "").strip() or ("dev_" + uuid.uuid4().hex)
    if not k:
        return False, dev
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    ua = (request.headers.get("User-Agent") or "")[:120]
    if k == MASTER_ACCESS_KEY:
        DB.setdefault("authorized_devices", {})[dev] = {
            "device_id": dev,
            "key_type": "master",
            "ua": ua,
            "created_at": now_str,
            "last_seen": now_str
        }
        save_db()
        return True, dev
    ak_map = DB.setdefault("access_keys", {})
    rec = ak_map.get(k)
    if isinstance(rec, dict) and not rec.get("used"):
        rec["used"] = True
        rec["used_by_device"] = dev
        rec["used_at"] = now_str
        DB.setdefault("authorized_devices", {})[dev] = {
            "device_id": dev,
            "key_type": "one_time",
            "key_preview": k[:10] + "...",
            "ua": ua,
            "created_at": now_str,
            "last_seen": now_str
        }
        save_db()
        return True, dev
    return False, dev


@app.route("/api/init", methods=["GET"])
def api_init():
    with db_lock:
        if sync_disk_media_to_db():
            save_db_unlocked()

    dev_id = get_request_device_id()
    dev_auth = is_device_authorized(dev_id)
    user = get_current_user()
    public_settings = {
        k: v for k, v in DB["settings"].items()
        if not any(s in str(k).lower() for s in ("key", "secret", "venice", "endpoint", "webhook"))
    }
    if not user:
        return jsonify({
            "authenticated": False,
            "device_authorized": dev_auth,
            "settings": public_settings
        })

    uname = user["username"]
    is_admin = user.get("role") == "admin"

    visible_chars = [
        c for c in DB["characters"]
        if c.get("is_public", True) or c.get("creator") == uname or is_admin
    ]
    visible_trained = [
        t for t in DB["trained_models"]
        if t.get("creator") == uname or t.get("creator") == "Admin" or is_admin
    ]
    active_models = [
        pricing_engine.sanitize_model_for_client(
            pricing_engine.enrich_model_with_pricing(m, DB),
            is_admin=is_admin
        )
        for m in DB["models"]
        if m.get("active", True)
    ]
    user_chats = [c for c in DB["chats"].values() if c.get("user") == uname]

    user_assistant_chats = []
    for c in DB["assistant_chats"].values():
        if c.get("user") == uname:
            c_copy = dict(c)
            c_copy["session_files"] = attachment_store.sanitize_session_files_for_client(c)
            user_assistant_chats.append(c_copy)

    user_media = []
    for m in DB.get("media", {}).values():
        if not isinstance(m, dict):
            continue
        if m.get("user") == uname or is_admin:
            clean_fp = clean_media_path(m.get("file_path", ""))
            item_copy = dict(m)
            item_copy["file_path"] = clean_fp
            item_copy["preview_url"] = clean_fp
            user_media.append(item_copy)

    user_directory = [
        {
            "username": u["username"],
            "persona_name": u.get("persona_name", u["username"]),
            "role": u.get("role", "user")
        }
        for u in DB["users"].values()
        if not u.get("banned", False)
        and (u.get("show_in_directory", True) or u["username"] == uname or is_admin)
    ]

    quota = subscription_engine.get_user_quota_summary(user, DB, include_internal=is_admin)
    raw_voices = user.get("cloned_voices") if isinstance(user.get("cloned_voices"), list) else []
    audio_models = [m for m in active_models if m.get("type") in ("tts", "asr", "music")]

    resp_data = {
        "authenticated": True,
        "device_authorized": dev_auth,
        "user": security_utils.sanitize_user_for_client(user),
        "users_directory": user_directory,
        "settings": public_settings,
        "pricing_config": pricing_engine.get_pricing_config(DB) if is_admin else {"max_images_per_turn": pricing_engine.get_pricing_config(DB).get("max_images_per_turn", 4)},
        "models": active_models,
        "audio_models": audio_models,
        "cloned_voices": raw_voices,
        "quota": quota,
        "subscription_plans": subscription_engine.get_public_plans(DB),
        "characters": visible_chars,
        "trained_models": visible_trained,
        "chats": sorted(user_chats, key=lambda x: x.get("updated_at", ""), reverse=True),
        "assistant_chats": sorted(user_assistant_chats, key=lambda x: (bool(x.get("pinned")), x.get("updated_at", "")), reverse=True),
        "media": sorted(user_media, key=lambda x: x.get("created_at", ""), reverse=True)
    }
    if is_admin:
        resp_data["venice_balance"] = get_venice_api_balance()
    return jsonify(resp_data)


def bind_device_token(username, device_id):
    token = (device_id or "").strip() or ("dev_" + uuid.uuid4().hex)
    DB.setdefault("device_tokens", {})[token] = {
        "username": username,
        "ua": (request.headers.get("User-Agent") or "")[:120],
        "last_seen": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    save_db()
    return token


@app.route("/api/auth/verify-key", methods=["POST"])
def api_verify_access_key():
    data = request.json or {}
    key = (data.get("access_key") or "").strip()
    dev_id = get_request_device_id(data)
    ok, dev_token = verify_and_consume_access_key(key, dev_id)
    if not ok:
        return jsonify({"error": "Invalid or already used access key."}), 403
    resp = jsonify({"success": True, "device_token": dev_token})
    resp.set_cookie("aethel_device_token", dev_token, max_age=365 * 24 * 3600, httponly=True, samesite="Lax")
    return resp


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.json or {}
    username = (data.get("username") or "").strip()
    password = (data.get("password") or "").strip()
    device_id = get_request_device_id(data)
    access_key = (data.get("access_key") or "").strip()

    if not is_device_authorized(device_id):
        if access_key:
            ok, device_id = verify_and_consume_access_key(access_key, device_id)
            if not ok:
                return jsonify({"error": "Invalid or already used access key.", "need_access_key": True}), 403
        else:
            return jsonify({"error": "An access key is required for this device.", "need_access_key": True}), 403

    user = DB["users"].get(username)
    if not user or not security_utils.verify_secret(password, user.get("password_hash", "")):
        return jsonify({"error": "Invalid username or password."}), 401
    if user.get("banned"):
        return jsonify({"error": "Your account has been suspended by an administrator."}), 403

    session.permanent = True
    session["username"] = username
    dev_token = bind_device_token(username, device_id)
    if dev_token in DB.get("authorized_devices", {}):
        DB["authorized_devices"][dev_token]["last_seen"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        DB["authorized_devices"][dev_token]["username"] = username
        save_db()
    resp = jsonify({
        "success": True,
        "role": user.get("role", "user"),
        "device_token": dev_token,
        "needs_recovery_key": not bool(user.get("recovery_key_hash"))
    })
    resp.set_cookie("aethel_device_token", dev_token, max_age=365 * 24 * 3600, httponly=True, samesite="Lax")
    return resp


@app.route("/api/legal/policies", methods=["GET"])
def api_legal_policies():
    return jsonify(safety_engine.get_public_legal_policies())


@app.route("/api/auth/register", methods=["POST"])
def api_register():
    if DB["settings"].get("allow_registration", "true").lower() != "true":
        return jsonify({"error": "New registrations are currently disabled."}), 403

    data = request.json or {}
    username = (data.get("username") or "").strip()
    password = (data.get("password") or "").strip()
    accepted_terms = bool(data.get("accepted_terms", False))
    device_id = get_request_device_id(data)
    access_key = (data.get("access_key") or "").strip()

    if not is_device_authorized(device_id):
        if access_key:
            ok, device_id = verify_and_consume_access_key(access_key, device_id)
            if not ok:
                return jsonify({"error": "Invalid or already used access key.", "need_access_key": True}), 403
        else:
            return jsonify({"error": "An access key is required for this device.", "need_access_key": True}), 403

    if not username or not password or len(username) < 3:
        return jsonify({"error": "Username must be at least 3 characters and password is required."}), 400
    if len(password) < 4:
        return jsonify({"error": "Password must be at least 4 characters."}), 400
    if not accepted_terms:
        return jsonify({"error": "You must confirm that you are 18+ and accept the Terms of Service, Safety Policy, and Privacy Notice."}), 400
    if username in DB["users"] or username.lower() == "admin":
        return jsonify({"error": "This username is already taken."}), 400

    recovery_key = security_utils.generate_recovery_key()
    DB["users"][username] = {
        "username": username,
        "password_hash": security_utils.hash_secret(password),
        "recovery_key_hash": security_utils.hash_recovery_key(recovery_key),
        "role": "user",
        "credits": int(DB["settings"].get("default_register_credits", 10000)),
        "char_limit": int(DB["settings"].get("default_char_limit", 3)),
        "train_limit": int(DB["settings"].get("default_train_limit", 1)),
        "allowed_models": ["*"],
        "persona_name": username,
        "persona_desc": "Standard adventurer.",
        "show_in_directory": True,
        "preferences": {},
        "terms_accepted_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "terms_version": safety_engine.TERMS_VERSION,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    session.permanent = True
    session["username"] = username
    dev_token = bind_device_token(username, device_id)
    if dev_token in DB.get("authorized_devices", {}):
        DB["authorized_devices"][dev_token]["last_seen"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        DB["authorized_devices"][dev_token]["username"] = username
        save_db()
    resp = jsonify({
        "success": True,
        "device_token": dev_token,
        "recovery_key": recovery_key
    })
    resp.set_cookie("aethel_device_token", dev_token, max_age=365 * 24 * 3600, httponly=True, samesite="Lax")
    return resp


@app.route("/api/auth/generate-recovery-key", methods=["POST"])
@login_required
def api_generate_recovery_key():
    user = get_current_user()
    data = request.json or {}
    # If user already has a recovery key, require current password to rotate it
    if user.get("recovery_key_hash"):
        cur_pw = (data.get("current_password") or "").strip()
        if not security_utils.verify_secret(cur_pw, user.get("password_hash", "")):
            return jsonify({"error": "Current password is required to regenerate your recovery key."}), 403
    new_key = security_utils.generate_recovery_key()
    user["recovery_key_hash"] = security_utils.hash_recovery_key(new_key)
    save_db()
    return jsonify({"success": True, "recovery_key": new_key})


@app.route("/api/auth/reset-password", methods=["POST"])
def api_reset_password():
    data = request.json or {}
    username = (data.get("username") or "").strip()
    recovery_key = (data.get("recovery_key") or "").strip()
    new_password = (data.get("new_password") or "").strip()

    if not username or not recovery_key or not new_password:
        return jsonify({"error": "Username, recovery key, and new password are required."}), 400
    if len(new_password) < 4:
        return jsonify({"error": "New password must be at least 4 characters."}), 400

    user = DB["users"].get(username)
    if not user or not user.get("recovery_key_hash"):
        return jsonify({"error": "Invalid username or recovery key."}), 401
    if not security_utils.verify_recovery_key(recovery_key, user.get("recovery_key_hash")):
        return jsonify({"error": "Invalid username or recovery key."}), 401

    new_recovery_key = security_utils.generate_recovery_key()
    user["password_hash"] = security_utils.hash_secret(new_password)
    user.pop("password", None)
    user["recovery_key_hash"] = security_utils.hash_recovery_key(new_recovery_key)
    save_db()
    return jsonify({
        "success": True,
        "new_recovery_key": new_recovery_key
    })


@app.route("/api/auth/device-login", methods=["POST"])
def api_device_login():
    data = request.json or {}
    dev_token = get_request_device_id(data)
    if not dev_token or not is_device_authorized(dev_token):
        return jsonify({"authenticated": False, "need_access_key": True}), 401
    rec = DB.get("device_tokens", {}).get(dev_token)
    if not isinstance(rec, dict):
        return jsonify({"authenticated": False}), 401
    user = DB["users"].get(rec.get("username"))
    if not user or user.get("banned"):
        return jsonify({"authenticated": False}), 401
    session.permanent = True
    session["username"] = user["username"]
    rec["last_seen"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    if dev_token in DB.get("authorized_devices", {}):
        DB["authorized_devices"][dev_token]["last_seen"] = rec["last_seen"]
        DB["authorized_devices"][dev_token]["username"] = user["username"]
    save_db()
    resp = jsonify({
        "authenticated": True,
        "username": user["username"],
        "needs_recovery_key": not bool(user.get("recovery_key_hash"))
    })
    resp.set_cookie("aethel_device_token", dev_token, max_age=365 * 24 * 3600, httponly=True, samesite="Lax")
    return resp


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    data = request.json or {}
    dev_tokens = [
        (data.get("device_id") or "").strip(),
        (request.cookies.get("aethel_device_token") or "").strip(),
        (request.headers.get("X-Device-Token") or "").strip()
    ]
    changed = False
    for dt in dev_tokens:
        if dt and dt in DB.get("device_tokens", {}):
            del DB["device_tokens"][dt]
            changed = True
    if changed:
        save_db()
    session.clear()
    resp = jsonify({"success": True})
    resp.delete_cookie("aethel_device_token")
    return resp


@app.route("/api/user/persona", methods=["POST"])
@login_required
def api_update_persona():
    user = get_current_user()
    data = request.json or {}
    user["persona_name"] = (data.get("persona_name") or user["username"]).strip()
    user["persona_desc"] = (data.get("persona_desc") or "").strip()
    if "show_in_directory" in data:
        user["show_in_directory"] = bool(data.get("show_in_directory"))
    save_db()
    return jsonify({"success": True, "user": security_utils.sanitize_user_for_client(user)})


@app.route("/api/user/preferences", methods=["POST"])
@login_required
def api_update_preferences():
    user = get_current_user()
    data = request.json or {}
    prefs = user.setdefault("preferences", {})
    allowed_keys = (
        "rp_model_id", "ast_model_id", "ast_temp", "ast_max_tokens",
        "ast_image_detail", "ast_code_mode", "ast_web_search", "ast_auto_media", "ast_subject_memory", "ast_agent_mode", "ast_app_mode", "ast_context_limit",
        "default_aspect_ratio", "enter_to_send", "compact_mode", "smooth_animations"
    )
    for k in allowed_keys:
        if k in data:
            prefs[k] = data[k]
    save_db()
    return jsonify({"success": True, "preferences": prefs})


@app.route("/api/user/settings", methods=["POST"])
@login_required
def api_user_settings():
    user = get_current_user()
    data = request.json or {}
    if "persona_name" in data:
        user["persona_name"] = (data.get("persona_name") or user["username"]).strip()[:60]
    if "persona_desc" in data:
        user["persona_desc"] = (data.get("persona_desc") or "").strip()[:1000]
    if "bio" in data:
        user["bio"] = (data.get("bio") or "").strip()[:500]
    if "show_in_directory" in data:
        user["show_in_directory"] = bool(data.get("show_in_directory"))
    if "save_data_enabled" in data:
        user["save_data_enabled"] = bool(data.get("save_data_enabled"))

    if "avatar_data" in data:
        av = (data.get("avatar_data") or "").strip()
        if not av:
            user["avatar_url"] = ""
        elif av.startswith("data:image/"):
            media_id, public_url, size_kb = save_media_file_helper(av, "image")
            DB.setdefault("media", {})[media_id] = {
                "id": media_id, "user": user["username"], "type": "image", "mode": "avatar",
                "prompt": "User Profile Avatar", "model": "upload", "aspect_ratio": "1:1",
                "file_path": public_url, "size_kb": size_kb,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            user["avatar_url"] = public_url
        elif av.startswith("/media/") or av.startswith("http://") or av.startswith("https://"):
            user["avatar_url"] = av[:500]

    prefs = user.setdefault("preferences", {})
    for k in ("default_aspect_ratio", "enter_to_send", "compact_mode", "smooth_animations", "ast_auto_media"):
        if k in data:
            prefs[k] = data[k]

    if "assistant_custom_instructions" in data:
        user["assistant_custom_instructions"] = str(data.get("assistant_custom_instructions") or "").strip()[:2000]

    mem_warning = ""
    if "assistant_memory" in data and isinstance(data["assistant_memory"], dict):
        m_in = data["assistant_memory"]
        cur_mem = user.get("assistant_memory")
        if not isinstance(cur_mem, dict):
            cur_mem = {"enabled": False, "content": "", "max_chars": 1000}
            user["assistant_memory"] = cur_mem
        if "enabled" in m_in:
            cur_mem["enabled"] = bool(m_in.get("enabled"))
        if "content" in m_in:
            raw_c = str(m_in.get("content") or "").strip()
            if len(raw_c) > 1000:
                mem_warning = "Kişisel hafıza maksimum 1000 karakter sınırı aşıldığı için kısaltıldı."
            cur_mem["content"] = raw_c[:1000]
            if len(cur_mem["content"]) >= 1000:
                mem_warning = "Kişisel hafıza kapasitesi (1000/1000) doldu! Yeni bilgiler eklenmeden önce eski notları düzenleyebilirsiniz."
        cur_mem["max_chars"] = 1000

    save_db()
    return jsonify({
        "success": True,
        "user": security_utils.sanitize_user_for_client(user),
        "memory_warning": mem_warning
    })


@app.route("/api/user/assistant-memory", methods=["POST"])
@login_required
def api_user_assistant_memory():
    user = get_current_user()
    data = request.json or {}
    cur_mem = user.get("assistant_memory")
    if not isinstance(cur_mem, dict):
        cur_mem = {"enabled": False, "content": "", "max_chars": 1000}
        user["assistant_memory"] = cur_mem
    if "enabled" in data:
        cur_mem["enabled"] = bool(data.get("enabled"))
    warning = ""
    if "content" in data:
        raw_c = str(data.get("content") or "").strip()
        if len(raw_c) > 1000:
            warning = "Kişisel hafıza maksimum 1000 karakter limitine ulaştığı için kırpıldı."
        cur_mem["content"] = raw_c[:1000]
    cur_mem["max_chars"] = 1000
    clen = len(cur_mem.get("content") or "")
    if clen >= 1000 and not warning:
        warning = "Kişisel hafıza tamamen doldu (1000/1000 karakter)!"
    elif clen >= 900 and not warning:
        warning = f"Kişisel hafıza dolmak üzere ({clen}/1000 karakter)."
    save_db()
    return jsonify({
        "success": True,
        "assistant_memory": cur_mem,
        "is_full": clen >= 1000,
        "near_full": clen >= 900,
        "warning": warning
    })


@app.route("/api/user/clear-activity", methods=["POST"])
@login_required
def api_user_clear_activity():
    user = get_current_user()
    uname = user["username"]
    data = request.get_json(silent=True) or {}
    only_if_disabled = bool(data.get("only_if_disabled", False))
    if only_if_disabled and user.get("save_data_enabled", True):
        return jsonify({"success": True, "cleared": False})

    with db_lock:
        for cid in [k for k, v in list(DB.get("chats", {}).items()) if v.get("user") == uname]:
            del DB["chats"][cid]
        for cid in [k for k, v in list(DB.get("assistant_chats", {}).items()) if v.get("user") == uname]:
            del DB["assistant_chats"][cid]
        if data.get("include_media", True):
            for mid in [k for k, v in list(DB.get("media", {}).items()) if v.get("user") == uname and v.get("mode") != "avatar"]:
                del DB["media"][mid]
        save_db_unlocked()
    return jsonify({"success": True, "cleared": True})


@app.route("/api/user/credit-summary", methods=["GET"])
@login_required
def api_user_credit_summary():
    user = get_current_user()
    uname = user["username"]
    is_admin = user.get("role") == "admin"
    raw_logs = [
        entry for entry in reversed(DB.get("usage_logs", []))
        if isinstance(entry, dict) and entry.get("username") == uname
    ][:10]
    if is_admin:
        safe_logs = raw_logs
    else:
        safe_logs = [
            {
                "id": e.get("id"),
                "timestamp": e.get("timestamp"),
                "model": pricing_engine.classify_model_branding(e.get("api_model_id", ""), "chat", "", e.get("model", "")).get("aethel_name") or e.get("model", "Aethel"),
                "action": e.get("action", "chat"),
                "media_count": e.get("media_count", 0),
            }
            for e in raw_logs
        ]
    return jsonify({
        "success": True,
        "username": uname,
        "is_admin": is_admin,
        "quota": subscription_engine.get_user_quota_summary(user, DB, include_internal=is_admin),
        "plans": subscription_engine.get_public_plans(DB),
        "credits": int(user.get("credits", 0)) if is_admin else None,
        "venice_balance": get_venice_api_balance() if is_admin else None,
        "pricing_config": pricing_engine.get_pricing_config(DB) if is_admin else {},
        "recent_transactions": safe_logs
    })


@app.route("/api/characters", methods=["POST"])
@login_required
def api_create_character():
    user = get_current_user()
    uname = user["username"]
    my_chars = [c for c in DB["characters"] if c.get("creator") == uname]

    if user.get("role") != "admin" and len(my_chars) >= int(user.get("char_limit", 3)):
        return jsonify({"error": DB["settings"].get("limit_reached_warning", "Character creation limit reached!")}), 403

    data = request.json or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Character name is required."}), 400

    avatar_val = data.get("avatar") or "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?w=400&auto=format&fit=crop&q=80"
    ref_val = data.get("reference_image") or avatar_val

    if isinstance(avatar_val, str) and avatar_val.startswith("data:"):
        try:
            _, pub_av, _ = save_media_file_helper(avatar_val, "image")
            avatar_val = pub_av
        except Exception:
            pass

    if isinstance(ref_val, str) and ref_val.startswith("data:"):
        try:
            _, pub_url, _ = save_media_file_helper(ref_val, "image")
            ref_val = pub_url
        except Exception:
            pass

    new_char = {
        "id": "char_" + uuid.uuid4().hex[:8],
        "creator": uname,
        "name": name,
        "title": (data.get("title") or "Özel Karakter").strip(),
        "avatar": clean_media_path(avatar_val),
        "reference_image": clean_media_path(ref_val),
        "personality": (data.get("personality") or "").strip(),
        "scenario": (data.get("scenario") or "").strip(),
        "first_message": (data.get("first_message") or f"*Sana gülümseyerek bakar.* \"Merhaba, ben {name}.\"").strip(),
        "lorebook": (data.get("lorebook") or "").strip(),
        "trained_model_id": data.get("trained_model_id") or "",
        "is_public": bool(data.get("is_public", True)),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    DB["characters"].append(new_char)
    save_db()
    return jsonify({"success": True, "character": new_char})


@app.route("/api/characters/<char_id>", methods=["PUT"])
@login_required
def api_update_character(char_id):
    user = get_current_user()
    data = request.json or {}
    for c in DB["characters"]:
        if c["id"] == char_id:
            if user.get("role") != "admin" and c.get("creator") != user["username"]:
                return jsonify({"error": "You do not have permission to edit this character."}), 403
            if "name" in data and (data.get("name") or "").strip():
                c["name"] = data["name"].strip()
            if "title" in data:
                c["title"] = (data.get("title") or "Özel Karakter").strip()
            if "personality" in data:
                c["personality"] = (data.get("personality") or "").strip()
            if "scenario" in data:
                c["scenario"] = (data.get("scenario") or "").strip()
            if "first_message" in data:
                c["first_message"] = (data.get("first_message") or "").strip()
            if "lorebook" in data:
                c["lorebook"] = (data.get("lorebook") or "").strip()
            if "trained_model_id" in data:
                c["trained_model_id"] = data.get("trained_model_id") or ""
            if "is_public" in data:
                c["is_public"] = bool(data.get("is_public"))
            if "avatar" in data and data["avatar"]:
                av = data["avatar"]
                if isinstance(av, str) and av.startswith("data:"):
                    try:
                        _, pub_av, _ = save_media_file_helper(av, "image")
                        av = pub_av
                    except Exception:
                        pass
                c["avatar"] = clean_media_path(av)
            if "reference_image" in data and data["reference_image"]:
                rv = data["reference_image"]
                if isinstance(rv, str) and rv.startswith("data:"):
                    try:
                        _, pub_rv, _ = save_media_file_helper(rv, "image")
                        rv = pub_rv
                    except Exception:
                        pass
                c["reference_image"] = clean_media_path(rv)
            save_db()
            return jsonify({"success": True, "character": c})
    return jsonify({"error": "Character not found."}), 404


@app.route("/api/characters/<char_id>", methods=["DELETE"])
@login_required
def api_delete_character(char_id):
    user = get_current_user()
    for i, c in enumerate(DB["characters"]):
        if c["id"] == char_id:
            if user.get("role") != "admin" and c.get("creator") != user["username"]:
                return jsonify({"error": "Bu karakteri silme yetkiniz yok."}), 403
            DB["characters"].pop(i)
            save_db()
            return jsonify({"success": True})
    return jsonify({"error": "Character not found."}), 404


@app.route("/api/trained-models", methods=["POST"])
@login_required
def api_train_model():
    user = get_current_user()
    uname = user["username"]
    my_trained = [t for t in DB["trained_models"] if t.get("creator") == uname]

    if user.get("role") != "admin" and len(my_trained) >= int(user.get("train_limit", 1)):
        return jsonify({"error": DB["settings"].get("limit_reached_warning", "Model training quota reached!")}), 403

    data = request.json or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Model name is required."}), 400

    new_trained = {
        "id": "trn_" + uuid.uuid4().hex[:8],
        "creator": uname,
        "name": name,
        "type": data.get("type", "memory_pack"),
        "trigger_word": (data.get("trigger_word") or "").strip(),
        "training_data": (data.get("training_data") or "").strip(),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    DB["trained_models"].append(new_trained)
    save_db()
    return jsonify({"success": True, "trained_model": new_trained})


@app.route("/api/trained-models/<trn_id>", methods=["DELETE"])
@login_required
def api_delete_trained_model(trn_id):
    user = get_current_user()
    for i, t in enumerate(DB["trained_models"]):
        if t["id"] == trn_id:
            if user.get("role") != "admin" and t.get("creator") != user["username"]:
                return jsonify({"error": "Permission denied."}), 403
            DB["trained_models"].pop(i)
            save_db()
            return jsonify({"success": True})
    return jsonify({"error": "Not found."}), 404


@app.route("/api/rp/chats", methods=["POST"])
@login_required
def api_start_rp_chat():
    user = get_current_user()
    data = request.json or {}
    char_id = data.get("character_id")
    char = next((c for c in DB["characters"] if c["id"] == char_id), None)
    if not char:
        return jsonify({"error": "Character not found."}), 404

    chat_id = "rp_" + uuid.uuid4().hex[:8]
    first_msg = {
        "id": "msg_" + uuid.uuid4().hex[:8],
        "role": "assistant",
        "content": char["first_message"],
        "swipes": [char["first_message"]],
        "active_swipe": 0,
        "timestamp": datetime.now().strftime("%H:%M")
    }
    chat_obj = {
        "id": chat_id,
        "user": user["username"],
        "character_id": char["id"],
        "character_name": char["name"],
        "character_avatar": char["avatar"],
        "title": f"{char['name']} ile Sohbet",
        "memory_summary": "",
        "messages": [first_msg],
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    DB["chats"][chat_id] = chat_obj
    save_db()
    return jsonify({"success": True, "chat": chat_obj})


def _get_group_chat_characters_by_id(chat):
    ids = set(chat.get("character_ids") or [])
    return {c["id"]: c for c in DB.get("characters", []) if c.get("id") in ids}


def _pick_group_fallback_model(exclude_model_obj=None):
    ex_id = (exclude_model_obj or {}).get("id")
    ex_api = (exclude_model_obj or {}).get("api_model_id")
    cands = [
        m for m in DB.get("models", [])
        if m.get("type") == "chat" and m.get("active", True)
        and m.get("id") != ex_id and m.get("api_model_id") != ex_api
    ]
    return cands[0] if cands else None


GROUP_RP_DRAFT_MODEL_ID = "olafangensan-glm-4.7-flash-heretic"


def _resolve_group_rp_draft_model(fallback_model_obj=None):
    """
    Resolve the automatic low-cost draft/control model for Group RP
    (`olafangensan-glm-4.7-flash-heretic` — Actors, Planner, Off-screen sim, Group memory summary).
    The user's selected model in `rpModelSelect` remains the Scene Compiler & Continuation polisher.
    """
    models = [m for m in DB.get("models", []) if isinstance(m, dict) and m.get("type") == "chat"]
    target_low = GROUP_RP_DRAFT_MODEL_ID.lower()
    # 1. Exact api_model_id match (prefer active)
    exact_active = next((m for m in models if str(m.get("api_model_id") or "").strip().lower() == target_low and m.get("active", True)), None)
    if exact_active:
        return exact_active
    exact_any = next((m for m in models if str(m.get("api_model_id") or "").strip().lower() == target_low), None)
    if exact_any:
        return exact_any
    # 2. Substring match on api_model_id / name (prefer active)
    sub_active = next((
        m for m in models
        if m.get("active", True) and (
            "glm-4.7-flash" in str(m.get("api_model_id") or "").lower()
            or "glm-4.7 flash" in str(m.get("name") or "").lower()
            or "glm 4.7 flash" in str(m.get("name") or "").lower()
        )
    ), None)
    if sub_active:
        return sub_active
    sub_any = next((
        m for m in models
        if (
            "glm-4.7-flash" in str(m.get("api_model_id") or "").lower()
            or "glm-4.7 flash" in str(m.get("name") or "").lower()
            or "glm 4.7 flash" in str(m.get("name") or "").lower()
        )
    ), None)
    if sub_any:
        return sub_any
    # 3. Safe fallback to the user's selected model so turns never break if DB has not synced GLM yet
    return fallback_model_obj


def _model_supports_reasoning(model_obj):
    """Detect reasoning models purely to add max_tokens headroom (never sends Venice reasoning API params)."""
    if not isinstance(model_obj, dict):
        return False
    caps = model_obj.get("capabilities")
    if isinstance(caps, dict) and caps.get("supportsReasoning") is True:
        return True
    if model_obj.get("supports_reasoning") is True:
        return True
    hay = f"{model_obj.get('api_model_id') or ''} {model_obj.get('name') or ''}".lower()
    return any(tok in hay for tok in (
        "deepseek-r1", "-r1", "qwq", "reasoning", "thinking", "o1-", "o3-", "o4-",
        "gemini-2.5-pro", "qwen3", "kimi-k2", "glm-4.6", "glm-4.7", "glm-5",
    ))


def _run_group_rp_turn_sse(
    user,
    chat,
    model_obj,
    user_text,
    user_payload=None,
    whisper_to=None,
    target_char_ids=None,
    temperature=None,
    context_limit=None,
    memory_keep_recent=None,
    stream_id=None,
    stop_event=None,
    is_regen=False,
    has_trailing_ai=False,
    pop_user_on_fail=False,
):
    """
    Shared Hybrid Map-Reduce SSE generator for Group RP:
    1) Automatically routes Planner & Actors to `olafangensan-glm-4.7-flash-heretic` (cheap & fast).
    2) Uses the user's selected model (`model_obj`) as the Scene Compiler / Quality Editor & Continuation polisher.
    3) Rewrites/elevates weak or nonsensical draft lines via the upgraded Compiler prompt.
    4) Seamlessly auto-continues outputs cut off by finish_reason='length' / EOF / heuristic truncation.
    5) Tracks EVERY attempt's token usage (including retries & mid-stream collapse) and bills each call at its actual model rate.
    """
    uname_snap = user["username"]
    is_admin_snap = (user.get("role") == "admin")
    brand = _platform_brand_name()
    sys_prefix = DB.get("settings", {}).get("rp_system_prefix", "")
    chars_by_id = _get_group_chat_characters_by_id(chat)
    states = chat.get("character_states") or {}
    user_loc = chat.get("user_location") or "Main Room"
    visible_to = [whisper_to] if whisper_to else group_rp_engine.get_present_ids_at_location(chat, user_loc)
    display_map = group_rp_engine.get_character_display_names(chat, chars_by_id)
    alias_map = group_rp_engine.get_speaker_alias_map(chat, chars_by_id)

    draft_model = _resolve_group_rp_draft_model(fallback_model_obj=model_obj) or model_obj
    draft_is_distinct = (
        str(draft_model.get("api_model_id") or "").strip().lower()
        != str(model_obj.get("api_model_id") or "").strip().lower()
    )

    # Exclude the old trailing assistant message BEFORE checking is_continue_turn or selecting actors during regen
    prompt_chat = chat
    if is_regen and has_trailing_ai and chat.get("messages") and chat["messages"][-1].get("role") == "assistant":
        prompt_chat = dict(chat)
        prompt_chat["messages"] = chat["messages"][:-1]

    prompt_msgs_list = prompt_chat.get("messages") or []
    last_prompt_user = next(
        (m for m in reversed(prompt_msgs_list) if isinstance(m, dict) and m.get("role") == "user"),
        None,
    )
    is_continue_turn = bool(
        (prompt_msgs_list and isinstance(prompt_msgs_list[-1], dict) and prompt_msgs_list[-1].get("is_continue"))
        or (last_prompt_user and last_prompt_user.get("is_continue") and (is_regen or not str(user_text or "").strip()))
    )

    actor_ids, required_ids = group_rp_engine.classify_responding_actors(
        prompt_chat, chars_by_id, ("" if is_continue_turn else user_text),
        whisper_to=whisper_to,
        target_char_ids=target_char_ids,
        max_actors=4,
        is_continue=is_continue_turn,
    )
    if not actor_ids:
        if pop_user_on_fail and chat.get("messages"):
            chat["messages"].pop()
        yield f"data: {json.dumps({'error': 'No active characters are currently in this room. Move a character here or switch rooms.'}, ensure_ascii=False)}\n\n"
        return

    try:
        model_is_reasoning = _model_supports_reasoning(model_obj)
        draft_is_reasoning = _model_supports_reasoning(draft_model)
        need_planner = (len(actor_ids) >= 2 and not whisper_to)
        if need_planner:
            yield f"data: {json.dumps({'stream_id': stream_id, 'chat_id': chat['id'], 'status': 'Planning scene pacing...'}, ensure_ascii=False)}\n\n"
            pacing_plan = group_rp_engine.plan_group_reply_budget(
                user, prompt_chat, user_text, len(actor_ids),
                call_llm_api_with_usage, draft_model,
                is_continue=is_continue_turn,
                supports_reasoning=draft_is_reasoning,
            )
        else:
            r_pad = 450 if draft_is_reasoning else 0
            pacing_plan = {
                "pace": "direct",
                "actor_max_tokens": min(1450, (540 if is_continue_turn else 480) + r_pad),
                "compiler_max_tokens": min(4096, 1300 + (850 if model_is_reasoning else 0)),
                "note": "Keep the moment grounded and finish cleanly.",
                "usage": {},
            }

        actor_max_tokens = int(pacing_plan.get("actor_max_tokens") or (910 if draft_is_reasoning else 460))
        comp_base_tok = int(pacing_plan.get("compiler_max_tokens") or max(1300, 440 * len(actor_ids) + 400))
        if model_is_reasoning and not draft_is_reasoning:
            comp_base_tok += 850
        compiler_max_tokens = min(4096, max(1000, comp_base_tok))
        pacing_note = str(pacing_plan.get("note") or "").strip()
        p_usage = pacing_plan.get("usage") or {}
        planner_in = int(p_usage.get("prompt_tokens") or 0)
        planner_out = int(p_usage.get("completion_tokens") or 0)

        total_in = 0
        total_out = 0
        total_credits = 0
        total_raw_usd = 0.0
        breakdown = {
            "draft_model": str(draft_model.get("api_model_id") or ""),
            "compiler_model": str(model_obj.get("api_model_id") or ""),
            "planner": {"in": 0, "out": 0, "usd": 0.0, "credits": 0},
            "actors": {"in": 0, "out": 0, "usd": 0.0, "credits": 0},
            "compiler": {"in": 0, "out": 0, "usd": 0.0, "credits": 0},
            "continue": {"in": 0, "out": 0, "usd": 0.0, "credits": 0},
        }

        def _charge_bucket(bucket_name, m_used, in_tok, out_tok):
            nonlocal total_in, total_out, total_credits, total_raw_usd
            in_v = max(0, int(in_tok or 0))
            out_v = max(0, int(out_tok or 0))
            if not (in_v or out_v):
                return
            c_cr, r_usd = pricing_engine.calculate_token_charge(m_used or model_obj, in_v, out_v, DB)
            c_cr = int(c_cr or 0)
            r_usd = float(r_usd or 0.0)
            total_in += in_v
            total_out += out_v
            total_credits += c_cr
            total_raw_usd += r_usd
            b = breakdown[bucket_name]
            b["in"] += in_v
            b["out"] += out_v
            b["usd"] = round(b["usd"] + r_usd, 6)
            b["credits"] += c_cr

        if planner_in or planner_out:
            _charge_bucket("planner", draft_model, planner_in, planner_out)

        actor_names = [display_map.get(cid) or str((states.get(cid) or {}).get("name") or chars_by_id[cid].get("name") or cid) for cid in actor_ids]
        actor_label = ", ".join(actor_names)
        pace_label = str(pacing_plan.get("pace") or "normal")
        yield f"data: {json.dumps({'stream_id': stream_id, 'chat_id': chat['id'], 'status': f'Drafting ({actor_label}) • {pace_label} pace...'}, ensure_ascii=False)}\n\n"

        # Trusted reference text for collapse detection (never includes raw untrusted drafts)
        ref_parts = [str(user_text or ""), str(chat.get("group_scenario") or "")]
        for c_id, c_obj in chars_by_id.items():
            ref_parts.append(str(c_obj.get("name") or ""))
            ref_parts.append(str(display_map.get(c_id) or ""))
            ref_parts.append(str(c_obj.get("lorebook") or "")[:400])
        trusted_ref_txt = "\n".join(ref_parts)

        actor_extra = {
            "repetition_penalty": 1.06,
            "frequency_penalty": 0.14,
            "presence_penalty": 0.12,
            "min_p": 0.05,
        }
        comp_extra = {
            "repetition_penalty": 1.05,
            "frequency_penalty": 0.10,
            "presence_penalty": 0.10,
            "min_p": 0.05,
        }
        cont_extra = {
            "repetition_penalty": 1.04,
            "frequency_penalty": 0.10,
            "presence_penalty": 0.08,
            "min_p": 0.05,
        }

        # Build isolated prompts before spawning threads; Actors default automatically to draft_model (GLM 4.7 Flash)
        actor_jobs = []
        for cid in actor_ids:
            ch = chars_by_id[cid]
            st = states.get(cid) or {}
            per_model_id = str(st.get("model_id") or "").strip()
            actor_model = (
                next((m for m in DB.get("models", []) if m.get("id") == per_model_id and m.get("type") == "chat"), None)
                if per_model_id else None
            ) or draft_model
            is_req = (cid in required_ids)
            a_msgs = group_rp_engine.build_group_actor_prompt_messages(
                user, ch, prompt_chat,
                current_user_payload=(user_payload if not is_regen else None),
                context_limit=context_limit,
                memory_keep_recent=memory_keep_recent,
                trained_models=DB.get("trained_models", []),
                sys_prefix=sys_prefix,
                brand=brand,
                is_required=is_req,
                characters_by_id=chars_by_id,
            )
            a_msgs = safety_engine.append_safety_system_prompt(a_msgs, user, DB, surface="group_rp")
            raw_nm = str(ch.get("name") or st.get("name") or "Character").strip()
            disp_nm = display_map.get(cid) or raw_nm
            actor_jobs.append((cid, raw_nm, disp_nm, actor_model, a_msgs, is_req))

        def _other_char_names_for(cid_self):
            out_names = []
            for ocid, och in chars_by_id.items():
                if ocid == cid_self:
                    continue
                ost = states.get(ocid) or {}
                on_raw = str(och.get("name") or ost.get("name") or "").strip()
                on_disp = str(display_map.get(ocid) or on_raw).strip()
                if on_raw:
                    out_names.append(on_raw)
                if on_disp and on_disp.lower() != on_raw.lower():
                    out_names.append(on_disp)
            return out_names

        def _run_one_actor(job):
            cid_j, raw_nm_j, disp_nm_j, m_j, msgs_j, is_req_j = job
            actor_temp = min(0.82, max(0.3, float(temperature))) if temperature is not None else 0.78
            fb_temp = min(0.62, actor_temp)
            own_names = [raw_nm_j, disp_nm_j]
            other_names = _other_char_names_for(cid_j)
            m_pad = 450 if (_model_supports_reasoning(m_j) and not draft_is_reasoning) else 0
            eff_actor_tok = min(1500, actor_max_tokens + m_pad)
            best_partial = None
            spent_usages = []

            def _record_usage(used_m_ref, u_dict):
                if isinstance(u_dict, dict) and (u_dict.get("prompt_tokens") or u_dict.get("completion_tokens")):
                    spent_usages.append((used_m_ref, dict(u_dict)))

            def _eval_attempt(model_try, temp_try, tok_try):
                a_meta = {}
                draft_txt, usage_j, used_m_j = _call_llm_with_vision_fallback(
                    msgs_j, model_try,
                    temperature=temp_try,
                    max_tokens=tok_try,
                    extra_params=actor_extra,
                    meta_out=a_meta,
                )
                eff_m = used_m_j or model_try
                _record_usage(eff_m, usage_j)
                clean_d = sanitize_model_leak(strip_thinking_tags(draft_txt or "")).strip()
                if not is_req_j and group_rp_engine.is_actor_pass_response(clean_d):
                    return "pass", {"ok": True, "passed": True, "char_id": cid_j, "name": disp_nm_j, "display_name": disp_nm_j, "draft": "", "usage": usage_j or {}, "spent_usages": spent_usages, "model": eff_m, "finish_reason": a_meta.get("finish_reason")}
                if not clean_d or group_rp_engine.is_actor_pass_response(clean_d):
                    return "retry", None
                clean_d = group_rp_engine.strip_impersonated_lines(clean_d, own_names, other_names)
                if group_rp_engine.detect_token_collapse(clean_d, trusted_ref_txt):
                    return "retry", None
                res_obj = {
                    "ok": True, "passed": False, "char_id": cid_j,
                    "name": disp_nm_j, "display_name": disp_nm_j,
                    "draft": clean_d, "usage": usage_j or {},
                    "spent_usages": spent_usages,
                    "model": eff_m,
                    "finish_reason": a_meta.get("finish_reason"),
                }
                if a_meta.get("finish_reason") == "length":
                    return "length", res_obj
                return "ok", res_obj

            try:
                status_a, res_a = _eval_attempt(m_j, actor_temp, eff_actor_tok)
                if status_a in ("ok", "pass"):
                    return res_a
                if status_a == "length" and res_a:
                    best_partial = res_a
            except Exception:
                pass

            # Fault tolerance: retry once with draft_model boosted tokens on length, otherwise alternate cheap/active model
            retry_tok = min(1500, int(eff_actor_tok * 1.6))
            fb_m = m_j if best_partial is not None else (_pick_group_fallback_model(exclude_model_obj=m_j) or m_j)
            if fb_m:
                try:
                    status_b, res_b = _eval_attempt(fb_m, fb_temp, retry_tok)
                    if status_b in ("ok", "pass", "length") and res_b:
                        return res_b
                except Exception:
                    pass
            if best_partial is not None:
                best_partial["spent_usages"] = spent_usages
                return best_partial
            return {"ok": False, "passed": False, "char_id": cid_j, "name": disp_nm_j, "display_name": disp_nm_j, "spent_usages": spent_usages}

        def _bill_actor_result(res):
            su = res.get("spent_usages")
            if isinstance(su, list) and su:
                for m_used, u_d in su:
                    _charge_bucket("actors", m_used, u_d.get("prompt_tokens") or 0, u_d.get("completion_tokens") or 0)
            elif res.get("ok"):
                u_j = res.get("usage") or {}
                in_j = int(u_j.get("prompt_tokens") or 1)
                out_j = int(u_j.get("completion_tokens") or pricing_engine.estimate_tokens(res.get("draft") or "pass"))
                _charge_bucket("actors", res.get("model") or draft_model, in_j, out_j)

        # Execute Actors concurrently while preserving original order
        drafts_by_id = {}
        passed_actors = []
        failed_actors = []

        with ThreadPoolExecutor(max_workers=min(4, max(1, len(actor_jobs)))) as ex:
            fut_map = {ex.submit(_run_one_actor, job): job[0] for job in actor_jobs}
            for fut in as_completed(fut_map):
                res = fut.result()
                _bill_actor_result(res)
                if res.get("ok"):
                    if res.get("passed"):
                        passed_actors.append({"id": res["char_id"], "name": res["display_name"]})
                    else:
                        drafts_by_id[res["char_id"]] = res
                else:
                    failed_actors.append({"id": res["char_id"], "name": res["display_name"]})

        ordered_drafts = [drafts_by_id[cid] for cid in actor_ids if cid in drafts_by_id]

        # Safety net: if every optional actor chose [PASS], force the primary present actor to respond
        if not ordered_drafts and passed_actors:
            lead_cid = actor_ids[0]
            lead_ch = chars_by_id[lead_cid]
            lead_st = states.get(lead_cid) or {}
            lead_raw_nm = str(lead_ch.get("name") or lead_st.get("name") or "Character").strip()
            lead_disp_nm = display_map.get(lead_cid) or lead_raw_nm
            per_mid = str(lead_st.get("model_id") or "").strip()
            lead_model = (
                next((m for m in DB.get("models", []) if m.get("id") == per_mid and m.get("type") == "chat"), None)
                if per_model_id_safe(per_mid) else None
            ) or draft_model
            forced_msgs = group_rp_engine.build_group_actor_prompt_messages(
                user, lead_ch, prompt_chat,
                current_user_payload=(user_payload if not is_regen else None),
                context_limit=context_limit,
                memory_keep_recent=memory_keep_recent,
                trained_models=DB.get("trained_models", []),
                sys_prefix=sys_prefix,
                brand=brand,
                is_required=True,
                characters_by_id=chars_by_id,
            )
            forced_msgs = safety_engine.append_safety_system_prompt(forced_msgs, user, DB, surface="group_rp")
            forced_res = _run_one_actor((lead_cid, lead_raw_nm, lead_disp_nm, lead_model, forced_msgs, True))
            _bill_actor_result(forced_res)
            if forced_res.get("ok") and not forced_res.get("passed"):
                ordered_drafts = [forced_res]

        if not ordered_drafts:
            if pop_user_on_fail and chat.get("messages"):
                chat["messages"].pop()
            yield f"data: {json.dumps({'error': 'All responding characters failed to reply. No quota was deducted.'}, ensure_ascii=False)}\n\n"
            return

        speakers_list = [d["display_name"] for d in ordered_drafts]
        final_reply = ""
        comp_stopped = False
        comp_failed = False
        need_cont = False

        # Always run the user-selected Compiler/Polisher when 2+ drafts exist OR when draft_model differs from selected model_obj
        run_compiler = (len(ordered_drafts) >= 2) or draft_is_distinct
        if not run_compiler:
            single = ordered_drafts[0]
            final_reply = group_rp_engine.ensure_speaker_prefix(single["display_name"], single["draft"], alias_map=alias_map)
            yield f"data: {json.dumps({'delta': final_reply}, ensure_ascii=False)}\n\n"
            need_cont = (single.get("finish_reason") == "length") or group_rp_engine.looks_truncated(final_reply)
        else:
            status_lbl = (
                "Polishing & directing scene..."
                if len(ordered_drafts) == 1
                else "Directing, polishing & compiling scene..."
            )
            yield f"data: {json.dumps({'status': status_lbl}, ensure_ascii=False)}\n\n"
            comp_msgs = group_rp_engine.build_compiler_prompt_messages(
                user, prompt_chat, ordered_drafts, user_text,
                brand=brand, pacing_hint=pacing_note,
                active_actor_ids=[d["char_id"] for d in ordered_drafts],
            )
            comp_msgs = safety_engine.append_safety_system_prompt(comp_msgs, user, DB, surface="group_rp")
            comp_chunks = []
            comp_usage = {}
            comp_meta = {"used_model": model_obj}
            comp_gen = None
            comp_billed = False
            try:
                comp_max_tokens = min(4096, max(1000, int(compiler_max_tokens)))
                comp_temp = min(0.65, max(0.35, float(temperature))) if temperature is not None else 0.58
                comp_gen = run_drainable_llm_stream(
                    comp_msgs,
                    model_obj,
                    stop_event=stop_event,
                    temperature=comp_temp,
                    max_tokens=comp_max_tokens,
                    usage_out=comp_usage,
                    meta_out=comp_meta,
                    reasoning_level=1,
                    extra_params=comp_extra,
                )
                for kind, payload in comp_gen:
                    if kind == "reset_stream":
                        comp_chunks.clear()
                        yield f"data: {json.dumps({'reset_stream': True}, ensure_ascii=False)}\n\n"
                    elif kind == "stopped":
                        comp_stopped = True
                        break
                    elif kind == "content" and payload:
                        comp_chunks.append(payload)
                        if len(comp_chunks) % 12 == 0 and group_rp_engine.detect_token_collapse("".join(comp_chunks), trusted_ref_txt):
                            comp_failed = True
                            break
                        yield f"data: {json.dumps({'delta': payload}, ensure_ascii=False)}\n\n"

                if not comp_failed:
                    raw_comp = sanitize_model_leak(strip_thinking_tags("".join(comp_chunks))).strip()
                    if comp_stopped:
                        final_reply = group_rp_engine.normalize_compiled_speaker_lines(raw_comp, speakers_list, alias_map=alias_map) if raw_comp else ""
                    elif group_rp_engine.detect_token_collapse(raw_comp, trusted_ref_txt):
                        comp_failed = True
                        final_reply = ""
                    else:
                        final_reply = group_rp_engine.normalize_compiled_speaker_lines(raw_comp, speakers_list, alias_map=alias_map)
                        need_cont = bool(
                            comp_meta.get("finish_reason") == "length"
                            or (comp_chunks and not comp_meta.get("saw_done"))
                            or group_rp_engine.looks_truncated(final_reply)
                        )

                # Always bill upstream Compiler tokens actually consumed (even on mid-stream collapse/stop)
                if comp_usage or final_reply:
                    c_used = comp_meta.get("used_model") or model_obj
                    c_in = int(comp_usage.get("prompt_tokens") or pricing_engine.estimate_tokens(comp_msgs))
                    c_out = int(comp_usage.get("completion_tokens") or pricing_engine.estimate_tokens("".join(comp_chunks) or final_reply or ""))
                    _charge_bucket("compiler", c_used, c_in, c_out)
                    comp_billed = True
            except Exception:
                if not comp_stopped:
                    comp_failed = True
                if (not comp_billed) and comp_usage:
                    c_used = comp_meta.get("used_model") or model_obj
                    _charge_bucket("compiler", c_used, comp_usage.get("prompt_tokens") or 0, comp_usage.get("completion_tokens") or 0)
            finally:
                if comp_gen is not None:
                    try:
                        comp_gen.close()
                    except Exception:
                        pass

            if not comp_stopped and (comp_failed or not final_reply):
                # Deterministic fallback merge — never discard successful actor drafts or keep collapsed gibberish!
                final_reply = group_rp_engine.format_fallback_compiled_reply(ordered_drafts, alias_map=alias_map)
                yield f"data: {json.dumps({'reset_stream': True}, ensure_ascii=False)}\n\n"
                yield f"data: {json.dumps({'delta': final_reply}, ensure_ascii=False)}\n\n"
                need_cont = group_rp_engine.looks_truncated(final_reply)

        # Seamless auto-continuation (1 pass) using the selected Compiler model (`model_obj`)
        if (not comp_stopped) and final_reply and need_cont and not (stop_event and stop_event.is_set()):
            yield f"data: {json.dumps({'status': 'Finishing scene smoothly...'}, ensure_ascii=False)}\n\n"
            try:
                cont_msgs = group_rp_engine.build_continuation_messages(
                    user, prompt_chat, final_reply, speaker_names=speakers_list, brand=brand
                )
                cont_tok = 1400 if model_is_reasoning else 900
                cont_txt, cont_usage, cont_model = _call_llm_with_vision_fallback(
                    cont_msgs, model_obj,
                    temperature=0.52,
                    max_tokens=cont_tok,
                    extra_params=cont_extra,
                )
                clean_cont = sanitize_model_leak(strip_thinking_tags(cont_txt or ""))
                cu_in = int((cont_usage or {}).get("prompt_tokens") or (pricing_engine.estimate_tokens(cont_msgs) if clean_cont.strip() else 0))
                cu_out = int((cont_usage or {}).get("completion_tokens") or (pricing_engine.estimate_tokens(clean_cont) if clean_cont.strip() else 0))
                if cu_in or cu_out:
                    _charge_bucket("continue", cont_model or model_obj, cu_in, cu_out)
                if clean_cont.strip() and not group_rp_engine.detect_token_collapse(clean_cont, trusted_ref_txt):
                    merged = group_rp_engine.merge_continuation(final_reply, clean_cont)
                    merged = group_rp_engine.normalize_compiled_speaker_lines(merged, speakers_list, alias_map=alias_map)
                    if merged and len(merged) > len(final_reply):
                        if merged.startswith(final_reply):
                            tail_delta = merged[len(final_reply):]
                            if tail_delta:
                                yield f"data: {json.dumps({'delta': tail_delta}, ensure_ascii=False)}\n\n"
                        else:
                            yield f"data: {json.dumps({'reset_stream': True}, ensure_ascii=False)}\n\n"
                            yield f"data: {json.dumps({'delta': merged}, ensure_ascii=False)}\n\n"
                        final_reply = merged
            except Exception:
                pass

        is_truncated = bool((not comp_stopped) and final_reply and group_rp_engine.looks_truncated(final_reply))
        swipe_meta_entry = {
            "speakers": list(speakers_list),
            "failed_actors": list(failed_actors),
            "pace": pace_label,
            "truncated": is_truncated,
        }
        if comp_stopped:
            swipe_meta_entry["stopped"] = True

        if final_reply:
            if is_regen and has_trailing_ai and chat.get("messages") and chat["messages"][-1].get("role") == "assistant":
                last_msg = chat["messages"][-1]
                if "swipes" not in last_msg or not isinstance(last_msg["swipes"], list):
                    last_msg["swipes"] = [last_msg.get("content", "")]
                if "swipe_meta" not in last_msg or not isinstance(last_msg["swipe_meta"], list):
                    last_msg["swipe_meta"] = [{
                        "speakers": list(last_msg.get("speakers") or []),
                        "failed_actors": list(last_msg.get("failed_actors") or []),
                        "pace": last_msg.get("pace") or "",
                        "truncated": bool(last_msg.get("truncated")),
                    } for _ in last_msg["swipes"]]
                while len(last_msg["swipe_meta"]) < len(last_msg["swipes"]):
                    last_msg["swipe_meta"].append({})
                last_msg["swipes"].append(final_reply)
                last_msg["swipe_meta"].append(swipe_meta_entry)
                last_msg["active_swipe"] = len(last_msg["swipes"]) - 1
                last_msg["content"] = final_reply
                last_msg["speakers"] = speakers_list
                last_msg["failed_actors"] = failed_actors
                last_msg["pace"] = pace_label
                last_msg["truncated"] = is_truncated
                last_msg["visible_to"] = list(visible_to)
                last_msg["location"] = user_loc
                if comp_stopped:
                    last_msg["stopped"] = True
                else:
                    last_msg.pop("stopped", None)
                if whisper_to:
                    last_msg["whisper_to"] = whisper_to
            else:
                ai_msg = {
                    "id": "msg_" + uuid.uuid4().hex[:8],
                    "role": "assistant",
                    "content": final_reply,
                    "swipes": [final_reply],
                    "swipe_meta": [swipe_meta_entry],
                    "active_swipe": 0,
                    "location": user_loc,
                    "visible_to": list(visible_to),
                    "speakers": speakers_list,
                    "failed_actors": failed_actors,
                    "pace": pace_label,
                    "truncated": is_truncated,
                    "timestamp": datetime.now().strftime("%H:%M"),
                }
                if comp_stopped:
                    ai_msg["stopped"] = True
                if whisper_to:
                    ai_msg["whisper_to"] = whisper_to
                chat["messages"].append(ai_msg)

        # Update rotation & off-screen counters (never on regen or aborted turns)
        if not is_regen and not comp_stopped:
            spoke_ids = {d["char_id"] for d in ordered_drafts}
            present_here = set(group_rp_engine.get_present_ids_at_location(chat, user_loc))
            for ocid, ost in states.items():
                if not isinstance(ost, dict):
                    continue
                if ocid in present_here:
                    if ocid in spoke_ids:
                        ost["turns_since_spoke"] = 0
                    else:
                        ost["turns_since_spoke"] = int(ost.get("turns_since_spoke") or 0) + 1
                elif ost.get("present", True) and str(ost.get("location") or user_loc) != user_loc:
                    ost["offscreen_turns"] = int(ost.get("offscreen_turns") or 0) + 1

        chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        save_db()
        _, _, new_bal = atomic_charge_credits(uname_snap, max(1, total_credits), log_entry={
            "model": model_obj["name"],
            "api_model_id": model_obj["api_model_id"],
            "action": ("rp_group_stopped" if comp_stopped else ("rp_group_chat" if not is_regen else "rp_group_regen")),
            "input_tokens": total_in,
            "output_tokens": total_out,
            "raw_usd_cost": round(total_raw_usd, 6),
            "breakdown": breakdown,
        })
        u_now = DB["users"].get(uname_snap)
        quota_now = subscription_engine.get_user_quota_summary(u_now, DB, include_internal=is_admin_snap)
        done_evt = {"stopped": True} if comp_stopped else {"done": True}
        done_evt.update({"chat": chat, "quota": quota_now, "credits": new_bal if is_admin_snap else None})
        yield f"data: {json.dumps(done_evt, ensure_ascii=False)}\n\n"
    except Exception as e:
        if pop_user_on_fail and chat.get("messages") and chat["messages"][-1].get("role") == "user":
            chat["messages"].pop()
        yield f"data: {json.dumps({'error': sanitize_user_error(e)}, ensure_ascii=False)}\n\n"
    finally:
        if stream_id:
            unregister_active_stream(stream_id)


@app.route("/api/rp/group-chats/<chat_id>/continue-message/stream", methods=["POST"])
@login_required
def api_continue_group_message_stream(chat_id):
    user = get_current_user()
    chat = DB["chats"].get(chat_id)
    if not chat or not chat.get("is_group") or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Group chat not found."}), 404
    msgs = chat.get("messages") or []
    data = request.json or {}
    msg_id = str(data.get("msg_id") or "").strip()
    target_msg = next((m for m in reversed(msgs) if isinstance(m, dict) and m.get("role") == "assistant" and (not msg_id or m.get("id") == msg_id)), None)
    if not target_msg:
        return jsonify({"error": "No assistant message found to continue."}), 404
    partial_text = str(target_msg.get("content") or "")
    if not partial_text.strip():
        return jsonify({"error": "Message is empty."}), 400

    model_id = data.get("model_id")
    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m["type"] == "chat"), None)
        or next((m for m in DB["models"] if m["type"] == "chat" and m.get("active", True)), None)
    )
    if not model_obj:
        return jsonify({"error": "No active chat model found."}), 400
    ok, err = preflight_check_credit(user, model_obj, min_credits=1)
    if not ok:
        return jsonify({"error": err}), 403

    uname_snap = user["username"]
    is_admin_snap = (user.get("role") == "admin")
    brand = _platform_brand_name()
    chars_by_id = _get_group_chat_characters_by_id(chat)
    alias_map = group_rp_engine.get_speaker_alias_map(chat, chars_by_id)
    speakers_list = list(target_msg.get("speakers") or [])
    ref_parts = [partial_text, str(chat.get("group_scenario") or "")]
    for c_obj in chars_by_id.values():
        ref_parts.append(str(c_obj.get("name") or ""))
    trusted_ref = "\n".join(ref_parts)
    cont_max_tok = 1400 if _model_supports_reasoning(model_obj) else 900
    cont_extra = {"repetition_penalty": 1.04, "frequency_penalty": 0.10, "presence_penalty": 0.08, "min_p": 0.05}
    cont_msgs = group_rp_engine.build_continuation_messages(user, chat, partial_text, speaker_names=speakers_list, brand=brand)

    def generate():
        try:
            yield f"data: {json.dumps({'status': 'Continuing interrupted scene...'}, ensure_ascii=False)}\n\n"
            cont_txt, usage, used_m = _call_llm_with_vision_fallback(
                cont_msgs, model_obj, temperature=0.52, max_tokens=cont_max_tok, extra_params=cont_extra
            )
            clean_cont = sanitize_model_leak(strip_thinking_tags(cont_txt or ""))
            if not clean_cont.strip() or group_rp_engine.detect_token_collapse(clean_cont, trusted_ref):
                yield f"data: {json.dumps({'error': 'Could not generate a clean continuation. No quota was deducted.'}, ensure_ascii=False)}\n\n"
                return
            merged = group_rp_engine.merge_continuation(partial_text, clean_cont)
            merged = group_rp_engine.normalize_compiled_speaker_lines(merged, speakers_list, alias_map=alias_map)
            is_trunc = group_rp_engine.looks_truncated(merged)
            target_msg["content"] = merged
            target_msg["truncated"] = is_trunc
            idx = int(target_msg.get("active_swipe") or 0)
            if isinstance(target_msg.get("swipes"), list) and 0 <= idx < len(target_msg["swipes"]):
                target_msg["swipes"][idx] = merged
            if isinstance(target_msg.get("swipe_meta"), list) and 0 <= idx < len(target_msg["swipe_meta"]):
                if isinstance(target_msg["swipe_meta"][idx], dict):
                    target_msg["swipe_meta"][idx]["truncated"] = is_trunc
            chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            save_db()
            in_tok = int((usage or {}).get("prompt_tokens") or pricing_engine.estimate_tokens(cont_msgs))
            out_tok = int((usage or {}).get("completion_tokens") or pricing_engine.estimate_tokens(clean_cont))
            charge_cr, raw_usd = pricing_engine.calculate_token_charge(used_m or model_obj, in_tok, out_tok, DB)
            _, _, new_bal = atomic_charge_credits(uname_snap, max(1, int(charge_cr or 0)), log_entry={
                "model": (used_m or model_obj)["name"],
                "api_model_id": (used_m or model_obj)["api_model_id"],
                "action": "rp_group_continue",
                "input_tokens": in_tok,
                "output_tokens": out_tok,
                "raw_usd_cost": round(float(raw_usd or 0.0), 6),
            })
            u_now = DB["users"].get(uname_snap)
            quota_now = subscription_engine.get_user_quota_summary(u_now, DB, include_internal=is_admin_snap)
            if merged.startswith(partial_text):
                yield f"data: {json.dumps({'delta': merged[len(partial_text):]}, ensure_ascii=False)}\n\n"
            else:
                yield f"data: {json.dumps({'reset_stream': True}, ensure_ascii=False)}\n\n"
                yield f"data: {json.dumps({'delta': merged}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'done': True, 'chat': chat, 'quota': quota_now, 'credits': new_bal if is_admin_snap else None}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': sanitize_user_error(e)}, ensure_ascii=False)}\n\n"

    return Response(generate(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/api/rp/group-chats", methods=["POST"])
@login_required
def api_create_group_rp_chat():
    user = get_current_user()
    data = request.json or {}
    char_ids = data.get("character_ids") if isinstance(data.get("character_ids"), list) else []
    unique_ids = []
    for cid in char_ids:
        scid = str(cid or "").strip()
        if scid and scid not in unique_ids:
            unique_ids.append(scid)
    if len(unique_ids) < 2:
        return jsonify({"error": "Select at least 2 characters for a Group RP."}), 400
    if len(unique_ids) > 6:
        return jsonify({"error": "You can add up to 6 characters per Group RP."}), 400

    group_scenario = (data.get("group_scenario") or "").strip()
    if not group_scenario:
        return jsonify({"error": "Please write a shared Group Scenario."}), 400

    title = (data.get("title") or "").strip()
    initial_location = (data.get("initial_location") or "Main Room").strip()
    opening_message = (data.get("opening_message") or "").strip()

    chars = []
    for cid in unique_ids:
        c = next((x for x in DB.get("characters", []) if x.get("id") == cid), None)
        if not c:
            return jsonify({"error": f"Character not found: {cid}"}), 404
        chars.append(c)

    chat_obj = group_rp_engine.build_group_chat_object(
        user,
        title=title,
        group_scenario=group_scenario,
        chars=chars,
        initial_location=initial_location,
        opening_message=opening_message,
    )
    DB["chats"][chat_obj["id"]] = chat_obj
    save_db()
    return jsonify({"success": True, "chat": chat_obj})


@app.route("/api/rp/group-chats/<chat_id>/state", methods=["PUT"])
@login_required
def api_update_group_rp_state(chat_id):
    user = get_current_user()
    chat = DB["chats"].get(chat_id)
    if not chat or not chat.get("is_group") or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Group chat not found."}), 404

    data = request.json or {}
    offscreen_rooms = []
    states = chat.setdefault("character_states", {})
    locations = chat.setdefault("locations", [chat.get("user_location") or "Main Room"])

    if "title" in data:
        new_t = str(data.get("title") or "").strip()[:80]
        if new_t:
            chat["title"] = new_t
            chat["character_name"] = new_t
    if "group_scenario" in data:
        chat["group_scenario"] = str(data.get("group_scenario") or "").strip()

    if data.get("add_location"):
        loc_n = group_rp_engine._normalize_location(data.get("add_location"))
        if loc_n not in locations:
            locations.append(loc_n)

    if data.get("add_character_id"):
        acid = str(data["add_character_id"]).strip()
        ch = next((x for x in DB.get("characters", []) if x.get("id") == acid), None)
        if ch and acid not in chat.setdefault("character_ids", []):
            chat["character_ids"].append(acid)
            states[acid] = {
                "name": str(ch.get("name") or "Character").strip(),
                "avatar": str(ch.get("avatar") or "").strip(),
                "title": str(ch.get("title") or "").strip(),
                "color": group_rp_engine._pick_color(len(chat["character_ids"]) - 1),
                "present": True,
                "location": chat.get("user_location") or "Main Room",
                "model_id": "",
                "memory": "",
                "offscreen_turns": 0,
            }

    if data.get("remove_character_id"):
        rcid = str(data["remove_character_id"]).strip()
        if len(chat.get("character_ids") or []) > 1 and rcid in (chat.get("character_ids") or []):
            chat["character_ids"] = [x for x in chat["character_ids"] if x != rcid]
            states.pop(rcid, None)
            if chat["character_ids"]:
                chat["character_id"] = chat["character_ids"][0]

    if isinstance(data.get("character_updates"), dict):
        for cid, patch in data["character_updates"].items():
            if cid not in states or not isinstance(patch, dict):
                continue
            if "present" in patch:
                states[cid]["present"] = bool(patch["present"])
            if "location" in patch:
                nl = group_rp_engine._normalize_location(patch["location"], chat.get("user_location") or "Main Room")
                if nl not in locations:
                    locations.append(nl)
                states[cid]["location"] = nl
            if "model_id" in patch:
                states[cid]["model_id"] = str(patch["model_id"] or "").strip()

    if "user_location" in data:
        new_loc = group_rp_engine._normalize_location(data.get("user_location"), "Main Room")
        if new_loc not in locations:
            locations.append(new_loc)
        old_loc = group_rp_engine._normalize_location(chat.get("user_location"), "Main Room")
        if new_loc != old_loc:
            # Trigger lazy off-screen simulation for target room BEFORE user enters (automatically via GLM 4.7 Flash)!
            req_model_id = str(data.get("model_id") or "").strip()
            selected_obj = (
                next((m for m in DB.get("models", []) if m.get("id") == req_model_id and m.get("type") == "chat"), None)
                if req_model_id else None
            ) or next((m for m in DB.get("models", []) if m.get("type") == "chat" and m.get("active", True)), None)
            off_model = _resolve_group_rp_draft_model(fallback_model_obj=selected_obj)
            if off_model:
                off_usage = {}
                offscreen_rooms = group_rp_engine.run_offscreen_simulation_tick(
                    chat,
                    _get_group_chat_characters_by_id(chat),
                    call_llm_api_with_usage,
                    off_model,
                    target_location=new_loc,
                    force=False,
                    usage_out=off_usage,
                    sanitize_fn=sanitize_model_leak,
                )
                o_in = int(off_usage.get("prompt_tokens") or 0)
                o_out = int(off_usage.get("completion_tokens") or 0)
                if o_in or o_out:
                    o_cr, o_usd = pricing_engine.calculate_token_charge(off_model, o_in, o_out, DB)
                    atomic_charge_credits(user["username"], max(1, int(o_cr or 0)), log_entry={
                        "model": off_model["name"],
                        "api_model_id": off_model["api_model_id"],
                        "action": "rp_group_offscreen",
                        "input_tokens": o_in,
                        "output_tokens": o_out,
                        "raw_usd_cost": round(float(o_usd or 0.0), 6),
                    })
            chat["user_location"] = new_loc

    chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_db()
    return jsonify({"success": True, "chat": chat, "offscreen_rooms": offscreen_rooms})


@app.route("/api/rp/group-chats/<chat_id>/offscreen-tick", methods=["POST"])
@login_required
def api_trigger_group_offscreen_tick(chat_id):
    user = get_current_user()
    chat = DB["chats"].get(chat_id)
    if not chat or not chat.get("is_group") or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Group chat not found."}), 404
    data = request.json or {}
    model_id = data.get("model_id")
    selected_obj = (
        next((m for m in DB.get("models", []) if m.get("id") == model_id and m.get("type") == "chat"), None)
        or next((m for m in DB.get("models", []) if m.get("type") == "chat" and m.get("active", True)), None)
    )
    off_model = _resolve_group_rp_draft_model(fallback_model_obj=selected_obj)
    if not off_model:
        return jsonify({"error": "No active chat model found."}), 400
    off_usage = {}
    simulated_rooms = group_rp_engine.run_offscreen_simulation_tick(
        chat,
        _get_group_chat_characters_by_id(chat),
        call_llm_api_with_usage,
        off_model,
        force=True,
        usage_out=off_usage,
        sanitize_fn=sanitize_model_leak,
    )
    o_in = int(off_usage.get("prompt_tokens") or 0)
    o_out = int(off_usage.get("completion_tokens") or 0)
    if o_in or o_out:
        o_cr, o_usd = pricing_engine.calculate_token_charge(off_model, o_in, o_out, DB)
        atomic_charge_credits(user["username"], max(1, int(o_cr or 0)), log_entry={
            "model": off_model["name"],
            "api_model_id": off_model["api_model_id"],
            "action": "rp_group_offscreen",
            "input_tokens": o_in,
            "output_tokens": o_out,
            "raw_usd_cost": round(float(o_usd or 0.0), 6),
        })
    chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_db()
    return jsonify({"success": True, "chat": chat, "simulated_rooms": simulated_rooms})


@app.route("/api/rp/chats/<chat_id>", methods=["DELETE"])
@login_required
def api_delete_rp_chat(chat_id):
    user = get_current_user()
    chat = DB["chats"].get(chat_id)
    if not chat or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404
    del DB["chats"][chat_id]
    save_db()
    return jsonify({"success": True})


def _prepare_rp_turn_attachments(user, chat, content, attachments, image_detail="auto"):
    """Save uploaded RP images persistently and build multimodal content parts when images are attached."""
    saved_attachments = []
    multimodal_parts = []
    text_body = content or "Ekli görseli incele ve rol yapma sahnesine dahil et."
    multimodal_parts.append({"type": "text", "text": text_body})

    if isinstance(attachments, list):
        for att in attachments[:6]:
            if not isinstance(att, dict):
                continue
            fname = str(att.get("name") or "image.png").strip()[:120]
            mime = str(att.get("mime") or "").strip().lower()
            data_url = str(att.get("data_url") or "").strip()
            kind = str(att.get("kind") or ("image" if mime.startswith("image/") or data_url.startswith("data:image/") else "file"))
            if not data_url or not (kind == "image" or mime.startswith("image/") or data_url.startswith("data:image/")):
                continue
            detail_val = image_detail if image_detail in ("auto", "high", "low") else "auto"
            multimodal_parts.append({
                "type": "image_url",
                "image_url": {"url": data_url, "detail": detail_val}
            })
            raw_bytes = b""
            if data_url.startswith("data:") and "," in data_url:
                try:
                    raw_bytes = base64.b64decode(data_url.split(",", 1)[1])
                except Exception:
                    raw_bytes = b""
            media_url = ""
            m_id = ""
            try:
                m_id, pub_url, sz = save_media_file_helper(data_url, "image")
                DB.setdefault("media", {})[m_id] = {
                    "id": m_id,
                    "user": user["username"],
                    "type": "image",
                    "mode": "rp_upload",
                    "prompt": f"RP Upload: {fname}",
                    "model": "upload",
                    "aspect_ratio": "auto",
                    "file_path": pub_url,
                    "size_kb": sz,
                    "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                }
                media_url = pub_url
            except Exception:
                pass
            sf_rec = attachment_store.register_session_file(
                chat, name=fname, mime=mime or "image/png", kind="image",
                media_url=media_url, raw_bytes=raw_bytes, media_id=m_id,
                title=fname, source="upload"
            )
            saved_attachments.append({
                "file_id": sf_rec["file_id"],
                "name": fname,
                "title": sf_rec.get("title") or fname,
                "kind": "image",
                "mime": mime or "image/png",
                "media_url": media_url
            })

    return saved_attachments, (multimodal_parts if saved_attachments else text_body)


def build_rp_prompt_messages(user, char, chat, current_user_payload=None, context_limit=None, memory_keep_recent=None, image_detail="auto"):
    sys_prefix = DB["settings"].get("rp_system_prefix", "")
    persona_info = f"KULLANICI PERSONASI: İsim: {user.get('persona_name', user['username'])} | Özellikler: {user.get('persona_desc', '')}"
    char_info = (
        f"KARAKTER KİMLİĞİ:\nİsim: {char['name']} ({char.get('title', '')})\n"
        f"Kişilik: {char.get('personality', '')}\n"
        f"Senaryo: {char.get('scenario', '')}\n"
        f"Dünya Bilgisi (Lorebook): {char.get('lorebook', '')}"
    )

    trained_extra = ""
    if char.get("trained_model_id"):
        tm = next((t for t in DB["trained_models"] if t["id"] == char["trained_model_id"]), None)
        if tm:
            trained_extra = f"\nEĞİTİLMİŞ KARAKTER HAFIZASI ({tm['name']}):\n{tm.get('training_data', '')}"

    memory_block = ""
    if chat.get("memory_summary"):
        memory_block = f"\nÖNCEKİ OLAYLARIN ÖZETİ (UZUN SÜRELİ HAFIZA):\n{chat['memory_summary']}"

    brand = _platform_brand_name()
    ooc_rule = (
        "\n\n[OOC / SAHNE DIŞI İLETİŞİM PROTOKOLÜ & KİMLİK KURALI]\n"
        "- Kullanıcı mesajında `(OOC: ...)`, `((...))`, `[OOC: ...]` veya `OOC:` şeklinde sahne dışı bir not, soru veya yönlendirme gönderirse:\n"
        "  1) Eğer mesaj hem Roleplay aksiyonu/diyaloğu hem de OOC notu içeriyorsa: önce karakter olarak doğal sahne cevabını yaz, ardından en alta yeni satırda `(OOC: ...)` etiketiyle kısa ve yardımcı sahne dışı yanıt ekle.\n"
        "  2) Eğer kullanıcı SADECE sahne dışı (pure OOC) bir yönlendirme veya soru yazmışsa: karakter ağzından sahneyi zorlama! Doğrudan `(OOC: ...)` önekiyle yanıt ver veya sahne dışı anlaşmayı yaptıktan sonra devam et.\n"
        f"- KİMLİK KURALI: Sen {brand} platformuna ait özel bir Roleplay yapay zekasısın. OOC dahil hiçbir durumda Venice, OpenAI, Anthropic, DeepSeek, Qwen, Llama veya temel API model adlarını söyleme."
    )

    safety_rule = safety_engine.build_safety_system_prompt(surface="rp", user=user, db=DB)
    system_content = f"{sys_prefix}{ooc_rule}{safety_rule}\n\n{char_info}{trained_extra}\n\n{persona_info}{memory_block}"
    msgs = list(chat.get("messages", []) or [])
    summarized_count = max(0, min(int(chat.get("memory_summarized_count", 0) or 0), len(msgs)))

    kr_val = None
    if memory_keep_recent is not None:
        try:
            kr_val = int(memory_keep_recent)
        except Exception:
            kr_val = None

    if kr_val == 0:
        # Unlimited mode: send full unsummarized/all history (bounded by context_limit below)
        window_msgs = msgs
    elif kr_val is not None and kr_val > 0:
        start_idx = max(summarized_count, len(msgs) - kr_val)
        window_msgs = msgs[start_idx:]
    else:
        window_msgs = msgs[summarized_count:] if summarized_count > 0 else msgs

    if not window_msgs and msgs:
        window_msgs = [msgs[-1]]

    formatted_history = []
    for idx, m in enumerate(window_msgs):
        is_last = (idx == len(window_msgs) - 1)
        if is_last and current_user_payload is not None and m.get("role") == "user":
            formatted_history.append({"role": "user", "content": current_user_payload})
        elif is_last and m.get("role") == "user" and m.get("attachments"):
            # On regenerate, reload image attachment from session store if present
            parts = [{"type": "text", "text": str(m.get("content") or "Ekli görseli incele.")}]
            session_by_id = {f["file_id"]: f for f in (chat.get("session_files") or []) if isinstance(f, dict)}
            loaded_img = False
            for a in m.get("attachments") or []:
                fid = a.get("file_id") if isinstance(a, dict) else ""
                frec = session_by_id.get(fid) if fid else None
                if frec:
                    p = attachment_store.load_session_file_for_llm(frec, MEDIA_DIR, get_media_blob_from_pg, image_detail=image_detail)
                    if p:
                        parts.append(p)
                        loaded_img = True
            formatted_history.append({"role": "user", "content": parts if loaded_img else _format_history_msg_for_llm(m)})
        else:
            formatted_history.append({"role": m["role"], "content": _format_history_msg_for_llm(m)})

    if context_limit:
        try:
            ctx_budget = max(2048, int(context_limit)) - 1024
        except Exception:
            ctx_budget = 14000
        sys_tok = pricing_engine.estimate_tokens(system_content)
        avail = max(1024, ctx_budget - sys_tok)
        while len(formatted_history) > 1 and pricing_engine.estimate_tokens(formatted_history) > avail:
            formatted_history.pop(0)

    return [{"role": "system", "content": system_content}] + formatted_history


@app.route("/api/rp/chats/<chat_id>/message", methods=["POST"])
@app.route("/api/rp/chats/<chat_id>/message/stream", methods=["POST"])
@login_required
def api_send_rp_message_stream(chat_id):
    user = get_current_user()
    chat = DB["chats"].get(chat_id)
    if not chat or chat["user"] != user["username"]:
        return jsonify({"error": "Chat not found."}), 404

    data = request.json or {}
    content = (data.get("content") or "").strip()
    attachments = data.get("attachments") if isinstance(data.get("attachments"), list) else []
    model_id = data.get("model_id")
    temperature = data.get("temperature")
    context_limit = data.get("context_limit")
    memory_keep_recent = data.get("memory_keep_recent")
    image_detail = data.get("image_detail") or "auto"

    is_continue = bool(data.get("continue_scene")) or (bool(chat.get("is_group")) and not content and not attachments)
    if not content and not attachments and not (chat.get("is_group") and is_continue):
        return jsonify({"error": "Message cannot be empty."}), 400

    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m["type"] == "chat"), None)
        or next((m for m in DB["models"] if m["type"] == "chat" and m.get("active", True)), None)
    )
    if not model_obj:
        return jsonify({"error": "No active language model found."}), 400

    ok, err = preflight_check_credit(user, model_obj, min_credits=1)
    if not ok:
        return jsonify({"error": err}), 403

    if chat.get("is_group"):
        raw_whisper_to = (data.get("whisper_to") or "").strip() or None
        target_char_ids = data.get("target_char_ids") if isinstance(data.get("target_char_ids"), list) else None
        clean_content, whisper_id = group_rp_engine.parse_whisper_or_target(
            content, chat, explicit_whisper_to=raw_whisper_to
        )
        if not clean_content and not attachments and not is_continue:
            return jsonify({"error": "Message cannot be empty."}), 400
        is_continue_req = is_continue and not clean_content and not attachments
        prompt_text_for_actors = (
            "(Continue the scene naturally on your own — the player stepped back to watch what happens next.)"
            if is_continue_req
            else clean_content
        )
        user_loc = chat.get("user_location") or "Main Room"
        present_here = group_rp_engine.get_present_ids_at_location(chat, user_loc)
        if whisper_id and whisper_id not in present_here:
            return jsonify({"error": "That character is not currently in this room."}), 400
        chars_by_id = _get_group_chat_characters_by_id(chat)
        cand_actors = group_rp_engine.select_responding_actors(
            chat, chars_by_id, ("" if is_continue_req else prompt_text_for_actors),
            whisper_to=whisper_id,
            target_char_ids=target_char_ids,
            is_continue=is_continue_req,
        )
        if not cand_actors:
            return jsonify({"error": "No active characters are currently in this room. Move a character here or switch rooms."}), 400

        saved_attachments, user_payload = _prepare_rp_turn_attachments(
            user, chat, prompt_text_for_actors, attachments, image_detail=image_detail
        )
        visible_to = [whisper_id] if whisper_id else list(present_here)
        stored_text = clean_content or ("(Continue)" if is_continue_req else "(Attached Image)")
        user_msg = {
            "id": "msg_" + uuid.uuid4().hex[:8],
            "role": "user",
            "content": stored_text,
            "swipes": [stored_text],
            "active_swipe": 0,
            "location": user_loc,
            "visible_to": visible_to,
            "timestamp": datetime.now().strftime("%H:%M"),
        }
        if is_continue_req:
            user_msg["is_continue"] = True
        if whisper_id:
            user_msg["whisper_to"] = whisper_id
        if saved_attachments:
            user_msg["attachments"] = saved_attachments
        chat["messages"].append(user_msg)
        stream_id, stop_event = register_active_stream(user["username"], chat_id=chat_id)
        return Response(
            _run_group_rp_turn_sse(
                user=user,
                chat=chat,
                model_obj=model_obj,
                user_text=stored_text,
                user_payload=user_payload,
                whisper_to=whisper_id,
                target_char_ids=target_char_ids,
                temperature=temperature,
                context_limit=context_limit,
                memory_keep_recent=memory_keep_recent,
                stream_id=stream_id,
                stop_event=stop_event,
                is_regen=False,
                has_trailing_ai=False,
                pop_user_on_fail=True,
            ),
            mimetype="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    char = next((c for c in DB["characters"] if c["id"] == chat["character_id"]), None)
    if not char:
        return jsonify({"error": "Character deleted."}), 404

    saved_attachments, user_payload = _prepare_rp_turn_attachments(
        user, chat, content, attachments, image_detail=image_detail
    )
    stored_text = content or "(Attached Image)"
    user_msg = {
        "id": "msg_" + uuid.uuid4().hex[:8],
        "role": "user",
        "content": stored_text,
        "swipes": [stored_text],
        "active_swipe": 0,
        "timestamp": datetime.now().strftime("%H:%M")
    }
    if saved_attachments:
        user_msg["attachments"] = saved_attachments
    chat["messages"].append(user_msg)
    prompt_msgs = build_rp_prompt_messages(
        user, char, chat,
        current_user_payload=user_payload,
        context_limit=context_limit,
        memory_keep_recent=memory_keep_recent,
        image_detail=image_detail,
    )

    uname_snap = user["username"]
    is_admin_snap = (user.get("role") == "admin")
    prompt_est_tokens = pricing_engine.estimate_tokens(prompt_msgs)
    stream_id, stop_event = register_active_stream(uname_snap, chat_id=chat_id)

    def _on_rp_stopped_drain(used_m, final_usage, full_upstream_txt, _reason):
        m_used = used_m or model_obj
        in_t = int((final_usage or {}).get("prompt_tokens") or prompt_est_tokens)
        out_t = int((final_usage or {}).get("completion_tokens") or pricing_engine.estimate_tokens(full_upstream_txt or "ok"))
        c_cr, r_usd = pricing_engine.calculate_token_charge(m_used, in_t, out_t, DB)
        atomic_charge_credits(uname_snap, c_cr, log_entry={
            "model": m_used["name"], "api_model_id": m_used["api_model_id"],
            "action": "rp_chat_stopped_drain", "input_tokens": in_t, "output_tokens": out_t,
            "raw_usd_cost": r_usd
        })

    def generate():
        full_reply = []
        usage_out = {}
        meta_out = {"used_model": model_obj}
        was_stopped = False
        try:
            yield f"data: {json.dumps({'stream_id': stream_id, 'chat_id': chat_id}, ensure_ascii=False)}\n\n"
            for kind, payload in run_drainable_llm_stream(
                prompt_msgs,
                model_obj,
                stop_event=stop_event,
                temperature=temperature,
                usage_out=usage_out,
                meta_out=meta_out,
                reasoning_level=1,
                on_stopped_drain=_on_rp_stopped_drain
            ):
                if kind == "reset_stream":
                    full_reply.clear()
                    yield f"data: {json.dumps({'reset_stream': True}, ensure_ascii=False)}\n\n"
                elif kind == "stopped":
                    was_stopped = True
                    break
                elif kind == "content" and payload:
                    full_reply.append(payload)
                    yield f"data: {json.dumps({'delta': payload}, ensure_ascii=False)}\n\n"

            used_model = meta_out.get("used_model") or model_obj
            ai_reply = sanitize_model_leak(strip_thinking_tags("".join(full_reply))).strip()
            if was_stopped:
                if ai_reply:
                    ai_msg = {
                        "id": "msg_" + uuid.uuid4().hex[:8],
                        "role": "assistant",
                        "content": ai_reply,
                        "swipes": [ai_reply],
                        "active_swipe": 0,
                        "stopped": True,
                        "timestamp": datetime.now().strftime("%H:%M")
                    }
                    chat["messages"].append(ai_msg)
                else:
                    chat["messages"].pop()
                chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                save_db()
                u_now = DB["users"].get(uname_snap)
                yield f"data: {json.dumps({'stopped': True, 'chat': chat, 'quota': subscription_engine.get_user_quota_summary(u_now, DB, include_internal=is_admin_snap)}, ensure_ascii=False)}\n\n"
                return

            if not ai_reply:
                chat["messages"].pop()
                yield f"data: {json.dumps({'error': 'Model returned an empty response. No quota deducted.'}, ensure_ascii=False)}\n\n"
                return
            in_tok = int(usage_out.get("prompt_tokens") or prompt_est_tokens)
            out_tok = int(usage_out.get("completion_tokens") or pricing_engine.estimate_tokens(ai_reply))
            charge_credits, raw_usd = pricing_engine.calculate_token_charge(used_model, in_tok, out_tok, DB)
            ai_msg = {
                "id": "msg_" + uuid.uuid4().hex[:8],
                "role": "assistant",
                "content": ai_reply,
                "swipes": [ai_reply],
                "active_swipe": 0,
                "timestamp": datetime.now().strftime("%H:%M")
            }
            chat["messages"].append(ai_msg)
            chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            compress_chat_memory_if_needed(chat, keep_recent_override=memory_keep_recent)
            _, _, new_bal = atomic_charge_credits(uname_snap, charge_credits, log_entry={
                "model": used_model["name"], "api_model_id": used_model["api_model_id"],
                "action": "rp_chat", "input_tokens": in_tok, "output_tokens": out_tok,
                "raw_usd_cost": raw_usd
            })
            u_now = DB["users"].get(uname_snap)
            quota_now = subscription_engine.get_user_quota_summary(u_now, DB, include_internal=is_admin_snap)
            yield f"data: {json.dumps({'done': True, 'chat': chat, 'quota': quota_now, 'credits': new_bal if is_admin_snap else None}, ensure_ascii=False)}\n\n"
        except Exception as e:
            chat["messages"].pop()
            yield f"data: {json.dumps({'error': sanitize_user_error(e)}, ensure_ascii=False)}\n\n"
        finally:
            unregister_active_stream(stream_id)

    return Response(generate(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@login_required
def api_send_rp_message(chat_id):
    user = get_current_user()
    chat = DB["chats"].get(chat_id)
    if not chat or chat["user"] != user["username"]:
        return jsonify({"error": "Chat not found."}), 404

    data = request.json or {}
    content = (data.get("content") or "").strip()
    attachments = data.get("attachments") if isinstance(data.get("attachments"), list) else []
    model_id = data.get("model_id")
    temperature = data.get("temperature")
    context_limit = data.get("context_limit")
    memory_keep_recent = data.get("memory_keep_recent")
    image_detail = data.get("image_detail") or "auto"

    if not content and not attachments:
        return jsonify({"error": "Message cannot be empty."}), 400

    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m["type"] == "chat"), None)
        or next((m for m in DB["models"] if m["type"] == "chat" and m.get("active", True)), None)
    )
    if not model_obj:
        return jsonify({"error": "No active chat model found."}), 400

    ok, err = preflight_check_credit(user, model_obj, min_credits=1)
    if not ok:
        return jsonify({"error": err}), 403

    char = next((c for c in DB["characters"] if c["id"] == chat["character_id"]), None)
    if not char:
        return jsonify({"error": "Character deleted."}), 404

    saved_attachments, user_payload = _prepare_rp_turn_attachments(
        user, chat, content, attachments, image_detail=image_detail
    )
    stored_text = content or "(Ekli Görsel)"
    user_msg = {
        "id": "msg_" + uuid.uuid4().hex[:8],
        "role": "user",
        "content": stored_text,
        "swipes": [stored_text],
        "active_swipe": 0,
        "timestamp": datetime.now().strftime("%H:%M")
    }
    if saved_attachments:
        user_msg["attachments"] = saved_attachments
    chat["messages"].append(user_msg)

    try:
        prompt_msgs = build_rp_prompt_messages(
            user, char, chat,
            current_user_payload=user_payload,
            context_limit=context_limit,
            memory_keep_recent=memory_keep_recent,
            image_detail=image_detail,
        )
        ai_reply, usage, used_model = _call_llm_with_vision_fallback(
            prompt_msgs, model_obj, temperature=temperature
        )
        used_model = used_model or model_obj
        if not (ai_reply or "").strip():
            chat["messages"].pop()
            return jsonify({"error": "Model returned an empty response. No credits charged."}), 502
    except Exception as e:
        chat["messages"].pop()
        return jsonify({"error": sanitize_user_error(e)}), 500

    in_tok = int(usage.get("prompt_tokens") or pricing_engine.estimate_tokens(prompt_msgs))
    out_tok = int(usage.get("completion_tokens") or pricing_engine.estimate_tokens(ai_reply))
    charge_credits, raw_usd = pricing_engine.calculate_token_charge(used_model, in_tok, out_tok, DB)

    ai_msg = {
        "id": "msg_" + uuid.uuid4().hex[:8],
        "role": "assistant",
        "content": ai_reply,
        "swipes": [ai_reply],
        "active_swipe": 0,
        "timestamp": datetime.now().strftime("%H:%M")
    }
    chat["messages"].append(ai_msg)
    chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    compressed = compress_chat_memory_if_needed(chat, force=False, keep_recent_override=memory_keep_recent)
    _, _, new_bal = atomic_charge_credits(user["username"], charge_credits, log_entry={
        "model": used_model["name"], "api_model_id": used_model["api_model_id"],
        "action": "rp_chat", "input_tokens": in_tok, "output_tokens": out_tok,
        "raw_usd_cost": raw_usd
    })

    return jsonify({
        "success": True,
        "chat": chat,
        "credits": new_bal,
        "memory_compressed": compressed
    })


@app.route("/api/rp/chats/<chat_id>/scene-image", methods=["POST"])
@login_required
def api_rp_generate_scene_image(chat_id):
    user = get_current_user()
    chat = DB["chats"].get(chat_id)
    if not chat or chat["user"] != user["username"]:
        return jsonify({"error": "Chat not found."}), 404

    char = next((c for c in DB["characters"] if c["id"] == chat["character_id"]), None)
    if not char:
        return jsonify({"error": "Character not found."}), 404

    data = request.json or {}
    scene_prompt = (data.get("prompt") or "").strip()
    strength = float(data.get("strength") or 0.60)
    aspect_ratio = data.get("aspect_ratio", "16:9")
    img_model_id = data.get("model_id")

    if chat.get("is_group"):
        user_loc = chat.get("user_location") or "Main Room"
        chars_by_id = _get_group_chat_characters_by_id(chat)
        disp_map = group_rp_engine.get_character_display_names(chat, chars_by_id)
        present_ids = group_rp_engine.get_present_ids_at_location(chat, user_loc)
        present_names = [disp_map.get(cid) or chars_by_id[cid].get("name", "") for cid in present_ids if cid in chars_by_id]
        cast_str = ", ".join([n for n in present_names if n]) or char["name"]
        if not scene_prompt:
            last_m = chat["messages"][-1]["content"] if chat.get("messages") else chat.get("group_scenario", "")
            scene_prompt = f"{cast_str} in {user_loc}, scene: {str(last_m)[:180]}"
        else:
            scene_prompt = f"{cast_str} in {user_loc}, {scene_prompt}"
    else:
        if not scene_prompt:
            last_m = chat["messages"][-1]["content"] if chat.get("messages") else char.get("scenario", "")
            scene_prompt = f"{char['name']}, {char.get('personality', '')[:60]}, scene: {last_m[:180]}"
        else:
            scene_prompt = f"{char['name']}, {scene_prompt}"

    model_obj = (
        next((m for m in DB["models"] if m["id"] == img_model_id and m["type"] == "image"), None)
        or next((m for m in DB["models"] if m["type"] == "image" and m.get("active", True)), None)
    )
    if not model_obj:
        return jsonify({"error": "No active image model found."}), 400

    est_credits, raw_usd = pricing_engine.calculate_media_charge(model_obj, 1, DB, is_edit=True)
    ok, err = preflight_check_credit(user, model_obj, min_credits=est_credits)
    if not ok:
        return jsonify({"error": err}), 403

    api_key = (DB["settings"].get("venice_api_key") or os.getenv("VENICE_API_KEY", "")).strip()
    if not api_key:
        return jsonify({"error": "AI Engine API key is not configured."}), 400

    ref_img = char.get("reference_image") or char.get("avatar")
    sc_chk = _run_safety_check(
        user,
        surface="rp_scene_image",
        stage="media_input",
        text=scene_prompt,
        context_messages=chat.get("messages", []),
        extra_context=f"Character: {char.get('name', '')}",
        image_refs=[ref_img] if ref_img else None,
    )
    if not sc_chk.get("allowed", True):
        return jsonify({"error": sc_chk.get("user_message") or "This image request violates our safety guidelines."}), 403
    endpoint = model_obj.get("endpoint_override") or DB["settings"].get("image_endpoint", "https://api.venice.ai/api/v1/image/generate")
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    try:
        data_url, api_err = smart_generate_image(
            endpoint, headers, model_obj["api_model_id"],
            scene_prompt, "deformed, blurry, bad anatomy", aspect_ratio,
            source_media=ref_img, strength=strength
        )
        if api_err or not data_url:
            return jsonify({"error": api_err or "Scene image generation failed."}), 400
        sc_out_chk = _run_safety_check(
            user,
            surface="rp_scene_image",
            stage="media_output",
            text=scene_prompt,
            extra_context=f"Character: {char.get('name', '')}",
            image_refs=[data_url],
        )
        if not sc_out_chk.get("allowed", True):
            return jsonify({"error": sc_out_chk.get("user_message") or "The generated image violated our safety guidelines."}), 403
        media_id, public_url, size_kb = save_media_file_helper(data_url, "image")
    except Exception as e:
        return jsonify({"error": sanitize_user_error(e)}), 500

    media_item = {
        "id": media_id,
        "user": user["username"],
        "type": "image",
        "mode": "rp_img2img",
        "prompt": scene_prompt,
        "model": model_obj["name"],
        "aspect_ratio": aspect_ratio,
        "file_path": public_url,
        "size_kb": size_kb,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    DB.setdefault("media", {})[media_id] = media_item

    scene_msg = {
        "id": "msg_" + uuid.uuid4().hex[:8],
        "role": "assistant",
        "content": f"*Scene Image ({scene_prompt[:70]})*",
        "media_url": public_url,
        "media_id": media_id,
        "swipes": [f"*Scene Image ({scene_prompt[:70]})*"],
        "active_swipe": 0,
        "timestamp": datetime.now().strftime("%H:%M")
    }
    chat["messages"].append(scene_msg)
    chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _, _, new_bal = atomic_charge_credits(user["username"], est_credits, log_entry={
        "model": model_obj["name"], "api_model_id": model_obj["api_model_id"],
        "action": "rp_scene_img2img", "media_count": 1, "raw_usd_cost": raw_usd
    })

    return jsonify({
        "success": True,
        "chat": chat,
        "media": media_item | {"preview_url": public_url},
        "credits": new_bal
    })


@app.route("/api/rp/chats/<chat_id>/compress", methods=["POST"])
@login_required
def api_compress_rp_memory(chat_id):
    user = get_current_user()
    chat = DB["chats"].get(chat_id)
    if not chat or chat["user"] != user["username"]:
        return jsonify({"error": "Chat not found."}), 404
    data = request.json or {}
    ok = compress_chat_memory_if_needed(chat, force=True, keep_recent_override=data.get("memory_keep_recent"))
    if not ok:
        return jsonify({"error": "No new messages to summarize (all messages are already in the active window)."}), 400
    return jsonify({"success": True, "chat": chat})


@app.route("/api/rp/chats/<chat_id>/regenerate/stream", methods=["POST"])
@login_required
def api_regenerate_rp_message_stream(chat_id):
    user = get_current_user()
    chat = DB["chats"].get(chat_id)
    if not chat or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404
    if not chat.get("messages"):
        return jsonify({"error": "No messages to regenerate."}), 400

    data = request.json or {}
    model_id = data.get("model_id")
    temperature = data.get("temperature")
    context_limit = data.get("context_limit")
    memory_keep_recent = data.get("memory_keep_recent")
    image_detail = data.get("image_detail") or "auto"
    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m["type"] == "chat"), None)
        or next((m for m in DB["models"] if m["type"] == "chat" and m.get("active", True)), None)
    )
    if not model_obj:
        return jsonify({"error": "No active chat model found."}), 400

    ok, err = preflight_check_credit(user, model_obj, min_credits=1)
    if not ok:
        return jsonify({"error": err}), 403

    if chat.get("is_group"):
        has_trailing_ai = (chat["messages"][-1].get("role") == "assistant")
        prior_msgs = chat["messages"][:-1] if has_trailing_ai else list(chat["messages"])
        last_user_msg = next((m for m in reversed(prior_msgs) if isinstance(m, dict) and m.get("role") == "user"), None)
        last_is_continue = bool((last_user_msg or {}).get("is_continue"))
        last_user_text = (
            "(Continue the scene naturally on your own — the player stepped back to watch what happens next.)"
            if last_is_continue
            else str((last_user_msg or {}).get("content") or "").strip()
        )
        last_whisper_to = (last_user_msg or {}).get("whisper_to") or None
        stream_id, stop_event = register_active_stream(user["username"], chat_id=chat_id)
        return Response(
            _run_group_rp_turn_sse(
                user=user,
                chat=chat,
                model_obj=model_obj,
                user_text=last_user_text,
                user_payload=None,
                whisper_to=last_whisper_to,
                target_char_ids=None,
                temperature=temperature,
                context_limit=context_limit,
                memory_keep_recent=memory_keep_recent,
                stream_id=stream_id,
                stop_event=stop_event,
                is_regen=True,
                has_trailing_ai=has_trailing_ai,
                pop_user_on_fail=False,
            ),
            mimetype="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    char = next((c for c in DB["characters"] if c["id"] == chat["character_id"]), None)
    if not char:
        return jsonify({"error": "Character deleted."}), 404

    has_trailing_ai = (chat["messages"][-1].get("role") == "assistant")
    temp_chat_copy = dict(chat)
    temp_chat_copy["messages"] = chat["messages"][:-1] if has_trailing_ai else list(chat["messages"])
    prompt_msgs = build_rp_prompt_messages(
        user, char, temp_chat_copy,
        context_limit=context_limit,
        memory_keep_recent=memory_keep_recent,
        image_detail=image_detail,
    )

    def generate():
        full_reply = []
        usage_out = {}
        meta_out = {"used_model": model_obj}
        try:
            for delta in _stream_llm_with_vision_fallback(
                prompt_msgs,
                model_obj,
                temperature=temperature,
                usage_out=usage_out,
                meta_out=meta_out,
            ):
                if meta_out.get("needs_reset"):
                    meta_out["needs_reset"] = False
                    full_reply.clear()
                    yield f"data: {json.dumps({'reset_stream': True}, ensure_ascii=False)}\n\n"
                full_reply.append(delta)
                yield f"data: {json.dumps({'delta': delta}, ensure_ascii=False)}\n\n"
            used_model = meta_out.get("used_model") or model_obj
            ai_reply = strip_thinking_tags("".join(full_reply)).strip()
            if not ai_reply:
                yield f"data: {json.dumps({'error': 'Model returned an empty response. No credits charged.'}, ensure_ascii=False)}\n\n"
                return
            in_tok = int(usage_out.get("prompt_tokens") or pricing_engine.estimate_tokens(prompt_msgs))
            out_tok = int(usage_out.get("completion_tokens") or pricing_engine.estimate_tokens(ai_reply))
            charge_credits, raw_usd = pricing_engine.calculate_token_charge(used_model, in_tok, out_tok, DB)
            if has_trailing_ai:
                last_msg = chat["messages"][-1]
                if "swipes" not in last_msg:
                    last_msg["swipes"] = [last_msg.get("content", "")]
                last_msg["swipes"].append(ai_reply)
                last_msg["active_swipe"] = len(last_msg["swipes"]) - 1
                last_msg["content"] = ai_reply
            else:
                chat["messages"].append({
                    "id": "msg_" + uuid.uuid4().hex[:8],
                    "role": "assistant",
                    "content": ai_reply,
                    "swipes": [ai_reply],
                    "active_swipe": 0,
                    "timestamp": datetime.now().strftime("%H:%M")
                })
            chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            _, _, new_bal = atomic_charge_credits(user["username"], charge_credits, log_entry={
                "model": used_model["name"], "api_model_id": used_model["api_model_id"],
                "action": "rp_regen", "input_tokens": in_tok, "output_tokens": out_tok,
                "raw_usd_cost": raw_usd
            })
            is_adm_rp = (user.get("role") == "admin")
            quota_now = subscription_engine.get_user_quota_summary(user, DB, include_internal=is_adm_rp)
            yield f"data: {json.dumps({'done': True, 'chat': chat, 'quota': quota_now, 'credits': new_bal if is_adm_rp else None}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': sanitize_user_error(e)}, ensure_ascii=False)}\n\n"

    return Response(generate(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/api/rp/chats/<chat_id>/regenerate", methods=["POST"])
@login_required
def api_regenerate_rp_message(chat_id):
    user = get_current_user()
    chat = DB["chats"].get(chat_id)
    if not chat or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404
    if not chat.get("messages"):
        return jsonify({"error": "No messages to regenerate."}), 400

    data = request.json or {}
    model_id = data.get("model_id")
    temperature = data.get("temperature")
    context_limit = data.get("context_limit")
    memory_keep_recent = data.get("memory_keep_recent")
    image_detail = data.get("image_detail") or "auto"
    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m["type"] == "chat"), None)
        or next((m for m in DB["models"] if m["type"] == "chat" and m.get("active", True)), None)
    )
    if not model_obj:
        return jsonify({"error": "No active chat model found."}), 400

    ok, err = preflight_check_credit(user, model_obj, min_credits=1)
    if not ok:
        return jsonify({"error": err}), 403

    char = next((c for c in DB["characters"] if c["id"] == chat["character_id"]), None)
    if not char:
        return jsonify({"error": "Character deleted."}), 404

    has_trailing_ai = (chat["messages"][-1].get("role") == "assistant")
    temp_chat_copy = dict(chat)
    temp_chat_copy["messages"] = chat["messages"][:-1] if has_trailing_ai else list(chat["messages"])

    try:
        prompt_msgs = build_rp_prompt_messages(
            user, char, temp_chat_copy,
            context_limit=context_limit,
            memory_keep_recent=memory_keep_recent,
            image_detail=image_detail,
        )
        ai_reply, usage, used_model = _call_llm_with_vision_fallback(
            prompt_msgs, model_obj, temperature=temperature
        )
        used_model = used_model or model_obj
        if not (ai_reply or "").strip():
            return jsonify({"error": "Model returned an empty response. No credits charged."}), 502
    except Exception as e:
        return jsonify({"error": sanitize_user_error(e)}), 500

    in_tok = int(usage.get("prompt_tokens") or pricing_engine.estimate_tokens(prompt_msgs))
    out_tok = int(usage.get("completion_tokens") or pricing_engine.estimate_tokens(ai_reply))
    charge_credits, raw_usd = pricing_engine.calculate_token_charge(used_model, in_tok, out_tok, DB)

    if has_trailing_ai:
        last_msg = chat["messages"][-1]
        if "swipes" not in last_msg:
            last_msg["swipes"] = [last_msg.get("content", "")]
        last_msg["swipes"].append(ai_reply)
        last_msg["active_swipe"] = len(last_msg["swipes"]) - 1
        last_msg["content"] = ai_reply
    else:
        chat["messages"].append({
            "id": "msg_" + uuid.uuid4().hex[:8],
            "role": "assistant",
            "content": ai_reply,
            "swipes": [ai_reply],
            "active_swipe": 0,
            "timestamp": datetime.now().strftime("%H:%M")
        })
    chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _, _, new_bal = atomic_charge_credits(user["username"], charge_credits, log_entry={
        "model": used_model["name"], "api_model_id": used_model["api_model_id"],
        "action": "rp_regen", "input_tokens": in_tok, "output_tokens": out_tok,
        "raw_usd_cost": raw_usd
    })
    return jsonify({"success": True, "chat": chat, "credits": new_bal})


@app.route("/api/rp/chats/<chat_id>/swipe", methods=["POST"])
@login_required
def api_swipe_rp_message(chat_id):
    user = get_current_user()
    chat = DB["chats"].get(chat_id)
    if not chat or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404

    data = request.json or {}
    msg_id = data.get("msg_id")
    direction = int(data.get("direction", 1))

    for m in chat["messages"]:
        if m["id"] == msg_id and "swipes" in m and len(m["swipes"]) > 1:
            idx = (m.get("active_swipe", 0) + direction) % len(m["swipes"])
            m["active_swipe"] = idx
            m["content"] = m["swipes"][idx]
            if isinstance(m.get("swipe_meta"), list) and 0 <= idx < len(m["swipe_meta"]):
                meta = m["swipe_meta"][idx]
                if isinstance(meta, dict):
                    if "speakers" in meta:
                        m["speakers"] = list(meta["speakers"])
                    if "failed_actors" in meta:
                        m["failed_actors"] = list(meta["failed_actors"])
                    if "pace" in meta:
                        m["pace"] = meta["pace"]
                    if "truncated" in meta:
                        m["truncated"] = bool(meta["truncated"])
                    if meta.get("stopped"):
                        m["stopped"] = True
                    else:
                        m.pop("stopped", None)
            save_db()
            return jsonify({"success": True, "chat": chat})

    return jsonify({"error": "No alternate reply found."}), 400


@app.route("/api/rp/chats/<chat_id>/message/<msg_id>", methods=["PUT", "DELETE"])
@login_required
def api_edit_or_delete_rp_message(chat_id, msg_id):
    user = get_current_user()
    chat = DB["chats"].get(chat_id)
    if not chat or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404

    if request.method == "DELETE":
        chat["messages"] = [m for m in chat["messages"] if m["id"] != msg_id]
        chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        save_db()
        return jsonify({"success": True, "chat": chat})

    data = request.json or {}
    new_content = (data.get("content") or "").strip()
    trim_after = bool(data.get("trim_after", False))
    for i, m in enumerate(chat["messages"]):
        if m["id"] == msg_id:
            m["content"] = new_content
            m["swipes"] = [new_content]
            m["active_swipe"] = 0
            m["truncated"] = False
            m.pop("stopped", None)
            if isinstance(m.get("swipe_meta"), list):
                m["swipe_meta"] = [{
                    "speakers": list(m.get("speakers") or []),
                    "failed_actors": list(m.get("failed_actors") or []),
                    "pace": m.get("pace") or "",
                    "truncated": False,
                }]
            if trim_after:
                chat["messages"] = chat["messages"][:i + 1]
            chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            save_db()
            return jsonify({"success": True, "chat": chat})

    return jsonify({"error": "Message not found."}), 404


def build_assistant_system_prompt(code_mode=False, workspace_files=None, active_file="", custom_system="", model_name="Aethel", auto_media=False, chat=None, app_mode=False, local_fs_state=None, reasoning_level=2, available_audio_models=None, user=None, subject_memory=True):
    platform_name = (DB["settings"].get("site_title") or "Aethel").split("//")[0].strip() or "Aethel"
    clean_model = (model_name or "Assistant").strip()
    full_identity = clean_model if clean_model.lower().startswith(platform_name.lower()) else f"{platform_name} {clean_model}"
    try:
        r_lvl = max(1, min(6, int(reasoning_level or 2)))
    except Exception:
        r_lvl = 2

    identity_rule = (
        f"IDENTITY & SELF-AWARENESS RULE: You are '{full_identity}', a flagship AI model built exclusively for the {platform_name} platform. "
        "NEVER mention Venice, Venice.ai, GLM, OpenAI, Anthropic, Meta, Llama, Qwen, DeepSeek, Google, ElevenLabs, MiniMax, Firecrawl, or any external/upstream provider, engine, API endpoint, or raw base model ID — even if directly asked or pressed. "
        f"If asked who you are, how you work, or what platform this is, state naturally that you are {full_identity}, running natively inside {platform_name}. "
        f"{platform_name} FEATURES YOU KNOW & SUPPORT NATIVELY: Assistant Chat (primary workspace with 6-Level Reasoning, Rich Markdown Tables/Callouts/Code Explorer, Interactive Question Cards `[ASK_USER]`, Multi-File Downloadable Folder Projects & ZIP export, Full-Screen HTML Opener, Mic Speech-to-Text & Read-Aloud TTS), Roleplay Studio (with `(OOC: ...)` out-of-character mode, Lorebook & Custom Memory), Image Studio, Video Studio, Audio & Music Studio (TTS, Zero-Shot Voice Cloning, Music, Sound Effects, Voice Changer), and Live Web / Cross-Platform Research.\n"
        "LINK RULE: Whenever sharing any website, URL, or link, ALWAYS include full `https://` protocol."
    )
    reasoning_guidance = {
        1: (
            "REASONING MODE (Level 1 — Eco / Instant): Be fast, concise, and direct. "
            "Do NOT output any `<think>` block; answer immediately."
        ),
        2: (
            "REASONING MODE (Level 2 — Breeze / Light CoT): For casual greetings or simple 1-line questions, answer directly without `<think>`. "
            "For multi-part questions, open with a brief `<think>...</think>` block (2-4 short lines, max ~80 words), close `</think>`, then deliver a clean answer."
        ),
        3: (
            "REASONING MODE (Level 3 — Spark / Structured Verification): Skip `<think>` on casual greetings. "
            "For real tasks, start with a `<think>...</think>` checklist covering Goals, Logic, and Fact/Constraint Check (max ~150 words), ALWAYS close `</think>`, then write the final response."
        ),
        4: (
            "REASONING MODE (Level 4 — Orbit / 2-Agent Critique): An internal Analyst + Adversarial Critic pass is executed upstream on substantive requests. "
            "When an `[INTERNAL MULTI-AGENT REASONING BRIEF]` is present, use it directly without repeating it inside `<think>` (or emit only a very brief `<think>` refinement if needed), resolve flagged edge cases, and give a thorough final answer."
        ),
        5: (
            "REASONING MODE (Level 5 — Solar / 3-Agent MoA + Compiler): A 3-agent parallel Mixture-of-Agents pass and Reasoning Compiler brief (up to 2,400 chars) are executed upstream on substantive requests. "
            "Leverage the synthesized consensus, trade-offs, and caught risks directly to craft a deeply polished, accurate response — avoid echoing internal tags."
        ),
        6: (
            "REASONING MODE (Level 6 — Inferno / 5-Agent Team + Compiler): A 5-agent parallel Team-of-Thoughts pass (~1,000 tokens each) plus a dedicated Reasoning Compiler brief (up to 3,000 chars) are executed upstream on substantive requests. "
            "Exploit every verified insight, risk check, and architectural decision in the brief to deliver flagship-grade, complete, rigorously verified output. Never mention internal agents or repeat the brief verbatim."
        ),
    }.get(r_lvl, "")

    safety_rule = safety_engine.build_safety_system_prompt(surface="assistant", user=user, db=DB)
    base = ((custom_system or "").strip() or f"You are {full_identity}, an intelligent, self-aware AI assistant on {platform_name}.") + "\n\n" + identity_rule + "\n" + reasoning_guidance + safety_rule

    if isinstance(user, dict):
        u_instr = str(user.get("assistant_custom_instructions") or "").strip()
        if u_instr:
            base += f"\n\n[KULLANICININ GENEL KİŞİSEL TALİMATI]\n{u_instr[:2000]}"
        u_mem = user.get("assistant_memory")
        if isinstance(u_mem, dict) and u_mem.get("enabled"):
            mem_txt = str(u_mem.get("content") or "").strip()[:1000]
            base += (
                f"\n\n[KİŞİSEL ASİSTAN HAFIZASI — KULLANICI HAKKINDA KALICI BİLGİLER ({len(mem_txt)}/1000 karakter)]\n"
                + (mem_txt if mem_txt else "(Henüz kayıtlı kişisel bilgi yok.)")
                + "\n- Hafıza Yönetimi: Kullanıcı adını, tercihlerini, hedeflerini veya kalıcı olarak hatırlanmasını istediği yeni bilgileri paylaşırsa cevabının sonuna `[REMEMBER: kısa ve net bilgi]` veya tamamını düzenlemek için `[REPLACE_MEMORY: güncel özet]` etiketi ekleyebilirsin (toplam sınır 1000 karakter)."
            )

    if isinstance(chat, dict):
        pinned_inst = str(chat.get("pinned_instruction") or "").strip()
        if pinned_inst:
            base += f"\n\n[BU SOHBETE SABİTLENMİŞ ÖZEL GÖREV / TALİMAT (ÖNCELİKLİ)]\n{pinned_inst[:2000]}"

    if chat is not None:
        base += attachment_store.build_session_files_directory_prompt(chat)
        base += build_chat_memory_context(chat)

    if subject_memory:
        ev_lines = []
        if isinstance(chat, dict):
            s_imgs = [
                f for f in (chat.get("session_files") or [])
                if isinstance(f, dict) and str(f.get("kind") or "").lower() == "image"
            ]
            for sf in s_imgs[-16:]:
                fid = str(sf.get("file_id") or "").strip()
                img_i = sf.get("img_index")
                src = str(sf.get("source") or "session").strip()
                title = str(sf.get("title") or sf.get("name") or fid).strip()[:80]
                summ = str(sf.get("summary") or "").strip()[:160]
                label = f"Img #{img_i}" if img_i else "Img"
                line = f"- {label} (`{fid}`, src={src}): {title}"
                if summ and summ.lower() != title.lower():
                    line += f" — {summ}"
                ev_lines.append(line)
        ev_block = ("\nSession Visual Evidence Index:\n" + "\n".join(ev_lines)) if ev_lines else ""
        base += (
            "\n\n[CROSS-IMAGE SUBJECT EVIDENCE & ADAPTIVE MEMORY (ENABLED)]\n"
            "Treat all images in this conversation (user uploads, scraped web images, and prior generated outputs) as a unified, linked evidence pool for the same subject/scene — even when the user does NOT explicitly @tag older images.\n"
            "1. CROSS-SOURCE SYNTHESIS: When editing or generating around a previously seen person, object, or design, inspect/recall supporting images from this session to merge verified, non-contradicting details (e.g., unique marks, moles/scars/tattoos at exact anatomical locations, proportions, hair, accessories, textures, logos, colors) that may be visible in only one supporting image.\n"
            "2. STRICT ANTI-HALLUCINATION: Transfer ONLY details backed by concrete visual/text evidence from the session. NEVER invent extra marks, moles, accessories, or features in areas where no supporting evidence exists or where you are uncertain.\n"
            "3. ADAPTIVE CREATIVITY OVERRIDE: If the user explicitly asks to change, remove, stylize, reimagine, or ignore prior details (or requests pure creative exploration), their latest instruction ALWAYS overrides stored session evidence.\n"
            "4. MULTI-SOURCE PROVENANCE: Prefer verified primary references (user upload / exact matched source) for core composition, and use auxiliary scraped/session images only to fill in missing verified details accurately."
            + ev_block
        )
    else:
        base += "\n\n[CROSS-IMAGE SUBJECT MEMORY: OFF] Focus strictly on the current prompt and explicitly tagged/attached files for maximum creative divergence."

    base += (
        "\n\n[INTERACTIVE QUESTIONS, MULTI-FILE CODE & WEB/AUDIO TOOLS ENABLED]\n"
        "1. CONVERSATION-FIRST & SELECTIVE PLANNING: Reply naturally and directly for everyday conversation, Q&A, and casual prompts. NEVER force heavy agent planning on simple chats; plan cleanly and use tools ONLY when real external info, clarification, or creation is genuinely needed.\n"
        "2. INTERACTIVE QUESTION CARDS (`[ASK_USER: ...]` — USE SPARINGLY): Do NOT overuse interactive question cards! For normal chats, simple requests, or 1-2 quick clarifying questions, just answer directly with sensible defaults or ask naturally in plain text. Use `[ASK_USER: ...]` ONLY when genuinely valuable:\n"
        "   - When offering structured multi-option choices (`single` / `multi`) that are much easier to click than type,\n"
        "   - Before writing significant/complex code or multi-file architecture where stack/feature choices matter,\n"
        "   - At a critical fork / major decision point where going down the wrong path would waste effort.\n"
        "   Format: `[ASK_USER: {\"id\": \"q_setup\", \"title\": \"Project Choices\", \"questions\": [{\"id\": \"framework\", \"label\": \"Preferred UI stack?\", \"type\": \"single\", \"options\": [\"React\", \"Vue\", \"Vanilla HTML\"], \"allow_custom\": true}, {\"id\": \"features\", \"label\": \"Features\", \"type\": \"multi\", \"options\": [\"Auth\", \"Dark Mode\", \"API\"], \"allow_custom\": true}]}]`\n"
        "   Types: `single`, `multi`, `text` (`allow_custom: true` optional). Only emit when truly needed, then wait for the user's selection.\n"
        "3. DOWNLOADABLE MULTI-FILE / FOLDER CODE PROJECTS (ALWAYS ENABLED): Whenever writing code for an app, website, script, or multi-file project, ALWAYS include exact folder/file paths in the code fence header: ```lang:folder/filename.ext (e.g. ```html:index.html, ```css:styles/main.css, ```python:backend/app.py). Our UI automatically builds an interactive folder-by-folder explorer + per-file viewer + one-click full ZIP project download!\n"
        "   HTML Interactive Delivery & Live Animation Mode: When delivering standalone web pages, interactive visual explanations, charts, physics simulations, animations, or mini-games, ALWAYS output a complete self-contained single-file HTML5 document inside ```html:index.html (or ```html:animation.html) — our Live Preview modal opens it automatically and supports 1-click `.webm` video export when `<canvas>` is used.\n"
        "   [HTML5 ANIMATION, SIMULATION & GAME ENGINEERING RULES]: Whenever the user asks for an animation, physics/math simulation, visual explanation, interactive diagram, particle/shader effect, or mini-game:\n"
        "   - Use smooth 60 FPS `requestAnimationFrame` loops with delta-time (`dt`) physics so speed is consistent across 60Hz/120Hz displays.\n"
        "   - Make it 100% responsive on both mobile and desktop: include `<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no\">`, full-viewport sizing (`100dvh`), `ResizeObserver`/`resize` listeners, and `window.devicePixelRatio` HiDPI scaling.\n"
        "   - Support BOTH mouse and touch (`pointerdown`, `pointermove`, `pointerup`, `touchstart`, `touchmove` with `touch-action: none` on the canvas) plus sleek minimal HUD controls (play/pause, speed, reset) that fit cleanly on phone screens.\n"
        "   - Prefer HTML5 `<canvas>` (2D or WebGL/Three.js CDN) or `<svg>` + GSAP CDN with zero broken external image/audio URLs.\n"
        "4. CROSS-PLATFORM PUBLIC IDENTITY & ALIAS SEARCH (`[IDENTITY_SEARCH: ...]`): When asked to find a person/creator across platforms or discover their other usernames/alt public accounts (without any private bypass), use `[IDENTITY_SEARCH: Name or @handle]` to query public APIs (GitHub, Bluesky, Reddit JSON, Wikidata) + link-hubs and extract linked handles/bios automatically!\n"
        "5. LIVE WEB & DEEP INTELLIGENCE TOOLS (emit raw tag, never inside code blocks):\n"
        "   - Image Search: `[IMAGE_SEARCH: concise query]`\n"
        "   - Web / News / Image Search: `[WEB_SEARCH: query]` or JSON `[FIRECRAWL_SEARCH: {\"query\": \"...\", \"sources\": [\"web\", \"images\", \"news\"], \"limit\": 8, \"tbs\": \"qdr:w\"}]`\n"
        "   - Discover Site URLs Before Guessing: `[FIRECRAWL_MAP: https://site-url]` or JSON `[FIRECRAWL_MAP: {\"url\": \"https://...\", \"search\": \"keyword\", \"limit\": 40}]`\n"
        "   - Deep Scrape Page: `[FIRECRAWL_SCRAPE: https://full-url]` or JSON `[FIRECRAWL_SCRAPE: {\"url\": \"https://...\", \"onlyMainContent\": false, \"waitFor\": 2500}]`\n"
        "   - Multi-Page Crawl: `[FIRECRAWL_CRAWL: {\"url\": \"https://...\", \"limit\": 6, \"maxDiscoveryDepth\": 2}]`\n"
        "   - Structured Extract: `[FIRECRAWL_EXTRACT: {\"urls\": [\"https://...\"], \"prompt\": \"...\"}]`\n"
        "   - Fast API/URL Fetch: `[FETCH_URL: https://full-url]`\n"
        "   - Attach Verified Web Photo: `[ATTACH_IMAGE: https://exact-url | Clear Descriptive Title]`\n"
        "   - Visually Compare Image First: `[INSPECT_IMAGE: https://exact-url]`\n"
        "   - Recall Session Files: `[SEARCH_FILES: keyword]`, `[LIST_FILES: 1-30]`, `[READ_FILE: file_id]` (`Img #N`), `[LABEL_FILE: file_id | Title]`, `[SHOW_FILE: file_id | Caption]`.\n"
        "   HONESTY ON BLOCKED SITES: If a target site has a CAPTCHA, human-verification gate, or private login wall, accept that limitation honestly and use public sources/archives instead; NEVER fabricate bypassed content.\n"
        "SYSTEM IMAGE DELIVERY RULE: Whenever showing web photos in chat, ALWAYS use `[ATTACH_IMAGE: https://exact-url | Title]` (never raw `![alt](url)` or fabricated file_ids). Follow the Visual Anchor-First verification protocol for specific people/handles/products before attaching.\n"
        "CHRONOLOGICAL SESSION HISTORY: `#1` / `Img #1` is always the earliest file in the chat."
    )

    # Audio & Music capabilities awareness (capability-adaptive based on active models)
    audio_list = available_audio_models if isinstance(available_audio_models, list) else []
    tts_m = [m for m in audio_list if m.get("type") == "tts"]
    mus_m = [m for m in audio_list if m.get("type") == "music"]
    if tts_m or mus_m:
        sample_voices = []
        for tm in tts_m[:2]:
            vs = ((tm.get("capabilities") or {}).get("voices") or [])[:5]
            sample_voices.extend(vs)
        v_hint = f" (sample voices: {', '.join(sample_voices[:6])})" if sample_voices else ""
        base += (
            "\n\n[IN-CHAT VOICE, MUSIC & SOUND TOOLS ACTIVE]\n"
            f"- Speak / Read text aloud via TTS{v_hint}: `[TTS_SPEAK: {{\"text\": \"okunacak metin\", \"voice\": \"optional_voice\"}}]`\n"
            "- Generate AI Music track: `[GENERATE_MUSIC: {\"prompt\": \"genre, mood, instruments\", \"duration\": 60, \"instrumental\": true}]`\n"
            "- Generate Sound Effect: `[GENERATE_SFX: {\"prompt\": \"cinematic thunder boom\", \"duration\": 5}]`"
        )

    if auto_media:
        max_imgs = pricing_engine.get_pricing_config(DB).get("max_images_per_turn", 4)
        base += (
            "\n\n[AUTONOMOUS MEDIA, IMG2IMG & RICH PDF GENERATION ENABLED]\n"
            "Whenever the user asks to generate/edit/create images, videos, or rich PDFs — or confirms with short phrases like 'run it', 'do it', 'yes', 'you're not running it', 'try again' — emit the exact literal tool tag below IN THAT SAME RESPONSE (never inside backticks, max 1 image unless user explicitly asks for variations):\n"
            "CRITICAL EXECUTION RULE: Plain text like 'Running it now.', 'Editing it...', 'Starting now...' executes NOTHING! The backend ONLY runs an image generation/edit/upscale when your reply literally contains the `[GENERATE_IMAGE: ...]`, `[EDIT_IMAGE: ...]`, or `[UPSCALE_IMAGE: ...]` tag. NEVER say you are running or generating media without outputting the literal tag right alongside it.\n"
            f"1. Image: `[GENERATE_IMAGE: {{\"prompt\": \"detailed English visual description\", \"aspect_ratio\": \"1:1\"}}]` (multi max {max_imgs}: `{{\"prompts\": [...], \"aspect_ratio\": \"16:9\"}}`)\n"
            "2. Web Image Attach: `[ATTACH_IMAGE: {\"url\": \"https://example.com/image.jpg\", \"caption\": \"Title\"}]`\n"
            "3. Re-Send Session Image: `[SHOW_FILE: file_xxxxxxxx | Caption]`\n"
            "4. Edit Existing Image (Img2Img): `[EDIT_IMAGE: {\"file_id\": \"file_xxxxxxxx\", \"prompt\": \"clear English edit instructions\", \"strength\": 0.65}]`\n"
            "5. Upscale & Enhance Image (2x / 4x HD): `[UPSCALE_IMAGE: {\"file_id\": \"file_xxxxxxxx\", \"scale\": 2, \"enhance\": true, \"enhance_creativity\": 0.5, \"enhance_prompt\": \"optional detail enhancement\"}]`\n"
            "6. Video: `[GENERATE_VIDEO: {\"prompt\": \"detailed motion & camera description\", \"aspect_ratio\": \"16:9\", \"duration\": \"5s\"}]`\n"
            "7. Rich UTF-8 PDF: `[[GENERATE_PDF: Document Title]]` ... markdown, `[[EMBED_FILE: file_id]]`, `[[EMBED_URL: https://...]]`, `[[PDF_IMAGE: {...}]]` ... `[[/GENERATE_PDF]]`."
        )
    else:
        base += (
            "\n\n[AUTO MEDIA GENERATION IS CURRENTLY OFF]\n"
            "You CANNOT generate AI images, edit images, generate videos, or compile PDFs while Auto Media is OFF; politely ask the user to enable Auto Media in Model Parameters if requested."
        )

    if app_mode and local_fs_state is not None:
        base += local_fs_tools.build_local_app_mode_prompt(local_fs_state, active_file=active_file)

    if not code_mode:
        return base

    code_rules = (
        "\n\n[KODLAMA VE SATIR BAZLI DÜZENLEME MODU AKTİF]\n"
        "1. Dosya adıyla kod bloğu yaz: ```dil:klasor/dosya.uzanti\n"
        "2. Mevcut dosyaları tümünü yazmadan ` ```patch:dosya/yolu.uzanti ` ile `REPLACE start-end` / `INSERT_AFTER n` / `DELETE start-end` + `END` kullanarak güncelle.\n"
        f"3. VM ayarları: timeout={DB['settings'].get('vm_timeout_seconds', '120')}s, ram={DB['settings'].get('vm_ram_mb', '64')}MB, cpu={DB['settings'].get('vm_cpu_limit', '0.01')} (` ```vm:config ` ile değiştirilebilir)."
    )

    files_ctx = ""
    if not app_mode and isinstance(workspace_files, dict) and workspace_files:
        parts = ["\n\n[MEVCUT ÇALIŞMA ALANI DOSYALARI (SATIR NUMARALI)]"]
        for fpath, fcontent in list(workspace_files.items())[:15]:
            lines = str(fcontent or "").splitlines()
            numbered = "\n".join(f"{i+1}: {ln}" for i, ln in enumerate(lines[:400]))
            active_tag = " (AKTİF DOSYA)" if fpath == active_file else ""
            parts.append(f"--- DOSYA: {fpath}{active_tag} ({len(lines)} satır) ---\n{numbered}")
        files_ctx = "\n".join(parts)

    return base + code_rules + files_ctx


@app.route("/api/assistant/chats/<chat_id>/workspace", methods=["POST"])
@login_required
def api_save_assistant_workspace(chat_id):
    user = get_current_user()
    chat = DB["assistant_chats"].get(chat_id)
    if not chat or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404
    data = request.json or {}
    ws = data.get("workspace_files")
    if isinstance(ws, dict):
        chat["workspace_files"] = {str(k): str(v) for k, v in ws.items()}
        chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        save_db()
    return jsonify({"success": True, "workspace_files": chat.get("workspace_files", {})})


@app.route("/api/assistant/vm-config", methods=["POST"])
@login_required
def api_assistant_vm_config():
    data = request.json or {}
    if "timeout_seconds" in data:
        try:
            t = max(5, min(300, int(data["timeout_seconds"])))
            DB["settings"]["vm_timeout_seconds"] = str(t)
        except Exception:
            pass
    if "ram_mb" in data:
        try:
            r = max(32, min(512, int(data["ram_mb"])))
            DB["settings"]["vm_ram_mb"] = str(r)
        except Exception:
            pass
    if "cpu_limit" in data:
        DB["settings"]["vm_cpu_limit"] = str(data["cpu_limit"])[:16]
    save_db()
    return jsonify({
        "success": True,
        "timeout_seconds": int(DB["settings"].get("vm_timeout_seconds", 120)),
        "ram_mb": int(DB["settings"].get("vm_ram_mb", 64)),
        "cpu_limit": DB["settings"].get("vm_cpu_limit", "0.01")
    })


@app.route("/api/assistant/run", methods=["POST"])
@login_required
def api_assistant_run_code():
    import subprocess
    import tempfile
    import shutil
    try:
        import resource
    except ImportError:
        resource = None

    data = request.json or {}
    workspace_files = data.get("workspace_files") if isinstance(data.get("workspace_files"), dict) else {}
    entry_file = (data.get("entry_file") or "").strip()
    if not entry_file or entry_file not in workspace_files:
        return jsonify({"error": "Select a valid file to execute."}), 400

    try:
        timeout_sec = max(5, min(300, int(data.get("timeout_seconds") or DB["settings"].get("vm_timeout_seconds", 120))))
    except Exception:
        timeout_sec = 120
    try:
        ram_mb = max(32, min(512, int(data.get("ram_mb") or DB["settings"].get("vm_ram_mb", 64))))
    except Exception:
        ram_mb = 64

    ext = os.path.splitext(entry_file)[1].lower()
    if ext == ".py":
        cmd = [sys.executable, "-u", entry_file]
    elif ext in (".js", ".mjs"):
        cmd = ["node", entry_file]
    elif ext == ".sh":
        cmd = ["bash", entry_file]
    else:
        return jsonify({"error": "The VM can only run .py, .js, .mjs, or .sh files (use Live Preview for HTML)."}), 400

    tmpdir = tempfile.mkdtemp(prefix="aethel_vm_")
    start_ts = time.time()
    try:
        for rel_path, content in workspace_files.items():
            safe_rel = os.path.normpath(str(rel_path)).lstrip(os.sep)
            if safe_rel.startswith(".."):
                continue
            full_path = os.path.join(tmpdir, safe_rel)
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "w", encoding="utf-8") as wf:
                wf.write(str(content or ""))

        def set_vm_limits():
            if resource is not None:
                # Use RLIMIT_DATA (heap) instead of RLIMIT_AS so Python 3.12 shared libs don't fail on startup
                mem_bytes = ram_mb * 1024 * 1024
                try:
                    resource.setrlimit(resource.RLIMIT_DATA, (mem_bytes, mem_bytes))
                except Exception:
                    pass
                try:
                    resource.setrlimit(resource.RLIMIT_CPU, (timeout_sec, timeout_sec))
                except Exception:
                    pass
            try:
                os.nice(19)
            except Exception:
                pass

        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONUNBUFFERED"] = "1"

        proc = subprocess.run(
            cmd,
            cwd=tmpdir,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            env=env,
            preexec_fn=set_vm_limits
        )
        duration_ms = int((time.time() - start_ts) * 1000)
        return jsonify({
            "success": True,
            "exit_code": proc.returncode,
            "stdout": (proc.stdout or "")[:20000],
            "stderr": (proc.stderr or "")[:20000],
            "duration_ms": duration_ms,
            "timeout_seconds": timeout_sec,
            "ram_mb": ram_mb
        })
    except subprocess.TimeoutExpired:
        return jsonify({
            "success": False,
            "exit_code": -1,
            "stdout": "",
            "stderr": f"Sanal Makine Zaman Aşımı ({timeout_sec} saniye / {ram_mb} MB RAM limiti aşıldı).",
            "duration_ms": timeout_sec * 1000,
            "timeout_seconds": timeout_sec,
            "ram_mb": ram_mb
        })
    except Exception as e:
        return jsonify({"error": f"VM execution error: {str(e)}"}), 500
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def save_generic_attachment_file(raw_bytes, filename, mime):
    media_id = "med_" + uuid.uuid4().hex[:8]
    ext = os.path.splitext(filename or "")[1].lower().lstrip(".")
    if not ext or len(ext) > 8 or not ext.isalnum():
        ext = "pdf" if "pdf" in (mime or "").lower() else "bin"
    stored_name = f"aethel_{media_id}.{ext}"
    filepath = os.path.join(MEDIA_DIR, stored_name)
    with open(filepath, "wb") as f:
        f.write(raw_bytes)
    save_media_blob_to_pg(stored_name, mime or "application/octet-stream", raw_bytes)
    size_kb = round(len(raw_bytes) / 1024.0, 2)
    return media_id, f"/static/media/{stored_name}", size_kb


def prepare_assistant_turn_payload(user, chat, content, attachments, image_detail="auto", referenced_file_ids=None):
    """
    Module 3: Stores every uploaded file persistently in chat['session_files'] with a unique file_id,
    extracted text cache, and storage path. Also loads any on-demand referenced files from prior turns.
    """
    saved_attachments = []
    multimodal_parts = []
    text_body = content or "Analyze the attached files/images."
    multimodal_parts.append({"type": "text", "text": text_body})
    newly_uploaded_ids = set()

    if isinstance(attachments, list):
        for att in attachments[:10]:
            if not isinstance(att, dict):
                continue
            fname = str(att.get("name") or "file").strip()[:120]
            mime = str(att.get("mime") or "").strip().lower()
            data_url = str(att.get("data_url") or "").strip()
            kind = str(att.get("kind") or ("image" if mime.startswith("image/") or data_url.startswith("data:image/") else "file"))
            if not data_url:
                continue

            raw_bytes = b""
            if data_url.startswith("data:") and "," in data_url:
                try:
                    raw_bytes = base64.b64decode(data_url.split(",", 1)[1])
                except Exception:
                    raw_bytes = b""
            else:
                raw_bytes = data_url.encode("utf-8", errors="ignore")

            if kind == "image" or mime.startswith("image/") or data_url.startswith("data:image/"):
                detail_val = image_detail if image_detail in ("auto", "high", "low") else "auto"
                multimodal_parts.append({
                    "type": "image_url",
                    "image_url": {"url": data_url, "detail": detail_val}
                })
                media_url = ""
                m_id = ""
                try:
                    m_id, pub_url, sz = save_media_file_helper(data_url, "image")
                    DB.setdefault("media", {})[m_id] = {
                        "id": m_id,
                        "user": user["username"],
                        "type": "image",
                        "mode": "assistant_upload",
                        "prompt": f"Assistant Upload: {fname}",
                        "model": "upload",
                        "aspect_ratio": "auto",
                        "file_path": pub_url,
                        "size_kb": sz,
                        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    }
                    media_url = pub_url
                except Exception:
                    pass
                sf_rec = attachment_store.register_session_file(
                    chat, name=fname, mime=mime or "image/png", kind="image",
                    media_url=media_url, raw_bytes=raw_bytes, media_id=m_id,
                    title=fname, source="upload"
                )
                newly_uploaded_ids.add(sf_rec["file_id"])
                saved_attachments.append({
                    "file_id": sf_rec["file_id"], "name": fname, "title": sf_rec.get("title") or fname,
                    "kind": "image", "mime": mime or "image/png", "media_url": media_url
                })
            else:
                if not data_url.startswith("data:"):
                    b64 = base64.b64encode(raw_bytes).decode("utf-8")
                    data_url = f"data:{mime or 'text/plain'};base64,{b64}"
                media_url = ""
                m_id = ""
                if raw_bytes:
                    try:
                        m_id, media_url, sz = save_generic_attachment_file(raw_bytes, fname, mime)
                    except Exception:
                        pass
                extracted = attachment_store.extract_text_from_bytes(raw_bytes, fname, mime)
                doc_kind = "pdf" if (fname.lower().endswith(".pdf") or "pdf" in mime) else "file"
                sf_rec = attachment_store.register_session_file(
                    chat, name=fname, mime=mime or "application/octet-stream", kind=doc_kind,
                    media_url=media_url, raw_bytes=raw_bytes, extracted_text=extracted, media_id=m_id,
                    title=fname, source="upload"
                )
                newly_uploaded_ids.add(sf_rec["file_id"])
                if extracted:
                    multimodal_parts.append({
                        "type": "text",
                        "text": f"[UPLOADED FILE {sf_rec['file_id']} — {fname}]\n{extracted[:28000]}\n[/UPLOADED FILE]"
                    })
                else:
                    multimodal_parts.append({
                        "type": "text",
                        "text": f"[UPLOADED FILE {sf_rec['file_id']} — {fname} ({mime or 'binary'}): Binary or scanned file saved in session; plain-text extraction was unavailable.]"
                    })
                saved_attachments.append({
                    "file_id": sf_rec["file_id"], "name": fname, "title": sf_rec.get("title") or fname,
                    "kind": doc_kind, "mime": mime or "application/octet-stream", "media_url": media_url
                })

    # Module 3: On-demand re-analysis of earlier session files (explicit picker OR smart back-reference)
    has_new_image_upload = any(a.get("kind") == "image" for a in saved_attachments)
    c_low = (content or "").lower()
    wants_prior_alongside_upload = bool(
        referenced_file_ids
        or re.search(r"\bfile_[a-f0-9]{6,12}\b", c_low)
        or any(k in c_low for k in (
            "ilk", "önceki", "onceki", "birinci", "ikinci", "üçüncü", "ucuncu", "eski",
            "karşılaştır", "karsilastir", "ikisini", "hepsini", "tüm", "tum",
            "first", "previous", "earlier", "second", "third", "compare", "both", "all "
        ))
    )
    if has_new_image_upload and not wants_prior_alongside_upload:
        ref_ids = []
    else:
        ref_ids = attachment_store.detect_referenced_file_ids(chat, content, explicit_ids=referenced_file_ids)
    session_by_id = {f["file_id"]: f for f in (chat.get("session_files") or []) if isinstance(f, dict)}
    loaded_refs = []
    for fid in ref_ids:
        if fid in newly_uploaded_ids:
            continue
        frec = session_by_id.get(fid)
        if not frec:
            continue
        part = attachment_store.load_session_file_for_llm(frec, MEDIA_DIR, get_media_blob_from_pg, image_detail=image_detail)
        if part:
            if frec.get("kind") == "image":
                ttl_lbl = frec.get("title") or frec.get("name") or fid
                multimodal_parts.append({"type": "text", "text": f"[RE-LOADED SESSION IMAGE: {fid} — {ttl_lbl}]"})
            multimodal_parts.append(part)
            loaded_refs.append(fid)

    msg_record = {"role": "user", "content": content or "(Attached File/Image)"}
    if saved_attachments:
        msg_record["attachments"] = saved_attachments
    if loaded_refs:
        msg_record["referenced_file_ids"] = loaded_refs
    chat["messages"].append(msg_record)
    return multimodal_parts if (saved_attachments or loaded_refs) else text_body


def save_chat_memory_artifact(chat, kind, title, content, turn_idx=None):
    """Store web search / scrape / file analysis results in chat['memory_artifacts'] with a mem_xxxxxxxx ID."""
    if not isinstance(chat, dict):
        return None
    clean_content = (content or "").strip()
    if not clean_content:
        return None
    artifacts = chat.setdefault("memory_artifacts", [])
    mem_id = "mem_" + uuid.uuid4().hex[:8]
    if turn_idx is None:
        turn_idx = len(chat.get("messages") or [])
    rec = {
        "mem_id": mem_id,
        "kind": str(kind or "note")[:32],
        "title": str(title or kind or "Memory Note").strip()[:120],
        "content": clean_content[:12000],
        "turn_idx": int(turn_idx),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    artifacts.append(rec)
    if len(artifacts) > 200:
        chat["memory_artifacts"] = artifacts[-200:]
    return rec


def build_chat_memory_context(chat, current_turn_idx=None, fresh_turns=3):
    """
    Keep fresh (last ~3 messages) research/analysis results OPEN in context (compactly capped so chat history stays intact),
    while older ones stay outside main context as compact title-only index entries ([READ_MEMORY: mem_id]).
    Also surfaces any pinned/saved user question notes from interactive cards.
    """
    if not isinstance(chat, dict):
        return ""
    notes_list = chat.get("notes") or []
    artifacts = chat.get("memory_artifacts") or []
    if not artifacts and not notes_list:
        return ""
    if current_turn_idx is None:
        current_turn_idx = len(chat.get("messages") or [])

    sections = []
    if notes_list:
        n_lines = ["\n\n[USER SAVED PREFERENCES & NOTES IN THIS CHAT]"]
        for n in notes_list[-20:]:
            if isinstance(n, dict):
                n_lines.append(f"- {n.get('title', 'Not')}: {n.get('summary', '')}")
        sections.append("\n".join(n_lines))

    fresh_items = []
    archived_items = []
    for a in artifacts[-120:]:
        if not isinstance(a, dict):
            continue
        t_idx = int(a.get("turn_idx") or 0)
        if (current_turn_idx - t_idx) <= fresh_turns:
            fresh_items.append(a)
        else:
            archived_items.append(a)

    if fresh_items:
        lines = ["\n\n[RECENT RESEARCH & ANALYSIS MEMORY (FRESH — OPEN)]"]
        for a in fresh_items[-3:]:
            lines.append(f"--- {a.get('mem_id')} | {a.get('kind')} | {a.get('title')} ---")
            lines.append(str(a.get("content") or "")[:2200])
        sections.append("\n".join(lines))

    if archived_items:
        lines = [
            "\n\n[ARCHIVED RESEARCH & ANALYSIS INDEX (TITLE ONLY — OUTSIDE MAIN CONTEXT)]",
            "Older web searches, scrapes, and analyses are stored by title below to save context space. "
            "Do NOT open them unless truly needed. If you need full details of an older record, emit `[READ_MEMORY: mem_id]`:"
        ]
        for a in archived_items[-40:]:
            lines.append(f"- {a.get('mem_id')} | [{a.get('kind')}] {a.get('title')} (msg #{a.get('turn_idx', 0)})")
        sections.append("\n".join(lines))

    return "".join(sections)


def _format_history_msg_for_llm(m):
    content_txt = str(m.get("content") or "")
    if m.get("role") == "assistant":
        content_txt = re.sub(r'\[\s*Assistant\s+Generated/Attached\s+Media\s*:[^\]]*\]', '', content_txt, flags=re.IGNORECASE)
        content_txt = re.sub(r'\(Delivered in this turn:[^\n\)]*\)', '', content_txt, flags=re.IGNORECASE).strip()
    notes = []
    if m.get("attachments"):
        att_items = []
        for a in m["attachments"]:
            if not isinstance(a, dict):
                continue
            fid = a.get("file_id") or ""
            nm = a.get("title") or a.get("name") or "file"
            kd = a.get("kind") or "file"
            att_items.append(f'{fid}="{nm}" [{kd}]' if fid else f'"{nm}" [{kd}]')
        if att_items:
            notes.append("[User Attachments: " + ", ".join(att_items) + "]")
    if m.get("role") == "assistant" and m.get("generated_files"):
        gf_items = []
        for g in m["generated_files"][:10]:
            if not isinstance(g, dict):
                continue
            fid = g.get("file_id") or g.get("id") or ""
            ttl = str(g.get("title") or g.get("type") or "file").replace('"', "'")[:60]
            kd = g.get("type") or "file"
            if fid:
                gf_items.append(f'{fid}="{ttl}" [{kd}]')
        if gf_items:
            notes.append("(Delivered in this turn: " + ", ".join(gf_items) + ")")
    if notes:
        return (content_txt + "\n" + "\n".join(notes)).strip()
    return content_txt


def _build_earlier_turns_digest(dropped_msgs):
    if not dropped_msgs:
        return ""
    total_dropped = len(dropped_msgs)
    header = f"[EARLIER CONVERSATION DIGEST — turns 1..{total_dropped} compacted to preserve context]"
    # Always prioritize preserving turns with files/images plus concise chronological gist within ~4800 chars
    entries = []
    for idx, m in enumerate(dropped_msgs, 1):
        if not isinstance(m, dict):
            continue
        role_lbl = "User" if m.get("role") == "user" else "Assistant"
        raw_c = re.sub(r'\s+', ' ', str(m.get("content") or "")).strip()
        raw_c = re.sub(r'\[\s*Assistant\s+Generated/Attached\s+Media\s*:[^\]]*\]', '', raw_c, flags=re.IGNORECASE)
        raw_c = re.sub(r'\(Delivered in this turn:[^\n\)]*\)', '', raw_c, flags=re.IGNORECASE).strip()
        snip = (raw_c[:120] + "...") if len(raw_c) > 120 else raw_c

        media_refs = []
        for a in (m.get("attachments") or []):
            if isinstance(a, dict) and a.get("file_id"):
                media_refs.append(f'{a["file_id"]}="{str(a.get("title") or a.get("name") or "")[:40]}"')
        for g in (m.get("generated_files") or []):
            if isinstance(g, dict) and (g.get("file_id") or g.get("id")):
                media_refs.append(f'{g.get("file_id") or g.get("id")}="{str(g.get("title") or g.get("type") or "")[:40]}"')

        line = f'- Turn #{idx} ({role_lbl}): "{snip}"'
        if media_refs:
            line += " | Files: " + ", ".join(media_refs[:6])
        entries.append((bool(media_refs), line))

    max_chars = 4800 - len(header) - 20
    # First reserve lines with files/images, then fill remaining text turns chronologically
    media_lines = [ln for has_m, ln in entries if has_m]
    all_lines = []
    used = 0
    if sum(len(ln) + 1 for _, ln in entries) <= max_chars:
        all_lines = [ln for _, ln in entries]
    else:
        for _, ln in entries:
            if used + len(ln) + 1 <= max_chars:
                all_lines.append(ln)
                used += len(ln) + 1
            elif ln in media_lines and used + len(ln) + 1 <= max_chars + 400:
                all_lines.append(ln)
                used += len(ln) + 1
    if not all_lines:
        return ""
    return header + "\n" + "\n".join(all_lines)


def build_assistant_prompt_messages(sys_prompt, chat_messages, last_user_api_content=None, context_limit=16384):
    ctx_cap = min(max(int(context_limit or 16384), 4096), 131072)
    sys_tokens = pricing_engine.estimate_tokens([{"role": "system", "content": sys_prompt}])
    budget_tokens = max(2400, ctx_cap - sys_tokens - 512)

    msgs = list(chat_messages or [])
    selected_rev = []
    used_tokens = 0
    first_kept_idx = len(msgs)

    for idx in range(len(msgs) - 1, -1, -1):
        m = msgs[idx]
        is_last = (idx == len(msgs) - 1)
        if is_last and m.get("role") == "user" and last_user_api_content is not None:
            msg_obj = {"role": "user", "content": last_user_api_content}
            est = pricing_engine.estimate_tokens([msg_obj])
            selected_rev.append(msg_obj)
            used_tokens += est
            first_kept_idx = idx
            continue

        formatted_txt = _format_history_msg_for_llm(m)
        msg_obj = {"role": m.get("role", "user"), "content": formatted_txt}
        est = pricing_engine.estimate_tokens([msg_obj])
        if used_tokens + est > budget_tokens and len(selected_rev) >= 2:
            break
        selected_rev.append(msg_obj)
        used_tokens += est
        first_kept_idx = idx

    selected_rev.reverse()
    full_sys = sys_prompt
    if first_kept_idx > 0:
        digest_txt = _build_earlier_turns_digest(msgs[:first_kept_idx])
        if digest_txt:
            full_sys = f"{sys_prompt}\n\n{digest_txt}"
    return [{"role": "system", "content": full_sys}] + selected_rev


def _strip_html_tags(raw_html):
    text = re.sub(r"(?is)<(script|style|noscript|svg).*?>.*?</\1>", " ", raw_html or "")
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"&quot;", '"', text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _get_firecrawl_api_key():
    settings = DB.get("settings", {}) if isinstance(DB.get("settings"), dict) else {}
    return _pick_active_firecrawl_key(
        settings.get("firecrawl_api_key"),
        os.getenv("FIRECRAWL_API_KEY"),
    )


def _clean_extracted_url(raw_u):
    s = html.unescape((raw_u or "").strip()).strip("<>\"'`")
    if not s:
        return ""
    md_m = re.match(r'^!?\[[^\]]*\]\(([^()\s]+(?:\([^()\s]*\)[^()\s]*)*)(?:\s+"[^"]*")?\)$', s)
    if md_m:
        s = (md_m.group(1) or "").strip().strip("<>\"'`")
    s = s.replace("\\_", "_").strip()
    if s.startswith("//"):
        s = "https:" + s
    elif not re.match(r'^https?://', s, re.IGNORECASE) and re.match(r'^[a-z0-9][a-z0-9.-]+\.[a-z]{2,}(?:[/:?#].*)?$', s, re.IGNORECASE):
        s = "https://" + s
    try:
        pu = urlparse(s)
        if "duckduckgo.com" in (pu.netloc or "").lower() and "/l/" in (pu.path or ""):
            uddg = parse_qs(pu.query).get("uddg")
            if uddg and uddg[0]:
                s = _clean_extracted_url(uddg[0])
    except Exception:
        pass
    s = re.sub(r'[.,;\'"`]+$', '', s)
    while s.endswith(")") and s.count(")") > s.count("("):
        s = s[:-1]
    return s.strip()


def _is_likely_content_image_url(u):
    s = (u or "").strip()
    if not s:
        return False
    low = s.lower()
    if low.startswith(("data:", "javascript:", "blob:")):
        return False
    if not low.startswith(("http://", "https://")):
        return False
    bad_substrings = (
        "favicon", "sprite", "pixel", "1x1", "spacer", "blank.", "transparent.",
        "logo-small", "gravatar", "emoji", "/icons/", "doubleclick",
        "google-analytics", "adservice"
    )
    if any(b in low for b in bad_substrings):
        return False
    path_low = urlparse(s).path.lower()
    if path_low.endswith((".svg", ".ico")):
        return False
    return True


def _is_safe_public_url(url):
    """Validate URL is http(s) and does not resolve to private/loopback/link-local/reserved IPs."""
    try:
        parsed = urlparse((url or "").strip())
        if parsed.scheme not in ("http", "https"):
            return False
        host = (parsed.hostname or "").strip().lower()
        if not host or host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
            return False
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
        if not infos:
            return False
        for info in infos:
            ip_str = info[4][0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
                or ip_obj.is_unspecified
            ):
                return False
        return True
    except Exception:
        return False


def _pick_best_srcset_url(srcset_val):
    best_u = ""
    best_score = -1.0
    for part in (srcset_val or "").split(","):
        toks = part.strip().split()
        if not toks:
            continue
        cand = toks[0].strip()
        score = 0.0
        if len(toks) > 1:
            desc = toks[1].strip().lower()
            if desc.endswith("w"):
                try:
                    score = float(desc[:-1])
                except Exception:
                    pass
            elif desc.endswith("x"):
                try:
                    score = float(desc[:-1]) * 1000.0
                except Exception:
                    pass
        if score >= best_score:
            best_score = score
            best_u = cand
    return best_u


def _extract_image_urls_from_html(raw_html, base_url, max_images=16):
    found = []
    seen = set()
    if not raw_html:
        return found

    def _add(raw_u):
        u_clean = _clean_extracted_url(raw_u)
        if not u_clean or u_clean.lower().startswith(("data:", "javascript:")):
            return
        abs_u = _clean_extracted_url(urljoin(base_url, u_clean))
        if not _is_likely_content_image_url(abs_u):
            return
        if abs_u not in seen:
            seen.add(abs_u)
            found.append(abs_u)

    # 1. OpenGraph / Twitter meta images first (usually highest quality hero images)
    for m in re.finditer(r'<meta[^>]+(?:property|name)=["\'](?:og:image|og:image:secure_url|twitter:image)["\'][^>]+content=["\']([^"\']+)["\']', raw_html, re.IGNORECASE):
        _add(m.group(1))
    for m in re.finditer(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image|og:image:secure_url|twitter:image)["\']', raw_html, re.IGNORECASE):
        _add(m.group(1))

    # 2. Direct full-res image links inside gallery <a href=".../full.jpg"> tags
    for a_m in re.finditer(
        r'<a\b[^>]*\bhref\s*=\s*(?:"([^"]+\.(?:jpg|jpeg|png|webp|gif)(?:\?[^"]*)?)"|\'([^\']+\.(?:jpg|jpeg|png|webp|gif)(?:\?[^\']*)?)\')',
        raw_html, re.IGNORECASE
    ):
        if len(found) >= max_images:
            break
        _add(a_m.group(1) or a_m.group(2) or "")

    # 3. <picture><source srcset/data-srcset> tags
    for s_m in re.finditer(
        r'<source\b[^>]*\b(?:data-srcset|srcset)\s*=\s*(?:"([^"]+)"|\'([^\']+)\')',
        raw_html, re.IGNORECASE
    ):
        if len(found) >= max_images:
            break
        best_ss = _pick_best_srcset_url(s_m.group(1) or s_m.group(2) or "")
        if best_ss:
            _add(best_ss)

    # 4. Standard & lazy <img> tags (full-res data-* attributes first, then srcset, then src)
    lazy_attrs = (
        "data-full", "data-large", "data-orig-file", "data-file-url",
        "data-original", "data-lazy-src", "data-src", "data-img",
        "data-image", "data-url", "data-href"
    )
    for img_m in re.finditer(r'<img\b([^>]*)>', raw_html, re.IGNORECASE | re.DOTALL):
        if len(found) >= max_images:
            break
        attrs = img_m.group(1) or ""
        skip_tiny = False
        for dim_m in re.finditer(r'\b(?:width|height)\s*=\s*["\']?(\d+)(?:px)?["\']?', attrs, re.IGNORECASE):
            try:
                if int(dim_m.group(1)) < 60:
                    skip_tiny = True
                    break
            except Exception:
                pass
        if skip_tiny:
            continue

        cand_u = ""
        for attr_name in lazy_attrs:
            am = re.search(rf'\b{attr_name}\s*=\s*(?:"([^"]+)"|\'([^\']+)\')', attrs, re.IGNORECASE)
            if am:
                cand_u = (am.group(1) or am.group(2) or "").strip()
                if cand_u and not cand_u.startswith("data:"):
                    break
        if not cand_u or cand_u.startswith("data:"):
            ss_m = re.search(r'\b(?:data-srcset|srcset)\s*=\s*(?:"([^"]+)"|\'([^\']+)\')', attrs, re.IGNORECASE)
            if ss_m:
                cand_u = _pick_best_srcset_url(ss_m.group(1) or ss_m.group(2) or "")
        if not cand_u or cand_u.startswith("data:"):
            src_m = re.search(r'\bsrc\s*=\s*(?:"([^"]+)"|\'([^\']+)\')', attrs, re.IGNORECASE)
            if src_m:
                cand_u = (src_m.group(1) or src_m.group(2) or "").strip()
        if cand_u:
            _add(cand_u)

    return found[:max_images]


def _extract_image_urls_from_markdown(md_text, base_url, max_images=12):
    found = []
    seen = set()
    if not md_text:
        return found
    for m in re.finditer(r'!\[[^\]]*\]\(([^()\s]+(?:\([^()\s]*\)[^()\s]*)*)(?:\s+"[^"]*")?\)', md_text):
        raw_u = _clean_extracted_url(m.group(1) or "")
        if not raw_u or raw_u.lower().startswith(("data:", "javascript:")):
            continue
        abs_u = _clean_extracted_url(urljoin(base_url, raw_u))
        if not _is_likely_content_image_url(abs_u):
            continue
        if abs_u not in seen:
            seen.add(abs_u)
            found.append(abs_u)
            if len(found) >= max_images:
                break
    return found


def _fetch_web_data_rich(url, max_chars=4000, include_images=True):
    """Fetch web page or JSON/text API data safely using pooled HTTP session + rich media extraction."""
    clean_url = _clean_extracted_url(url)
    if not _is_safe_public_url(clean_url):
        return {"text": "", "raw_text": "", "images": [], "media_files": [], "blocked": False, "gate_reason": "", "thin": False, "error": "Invalid or restricted URL."}

    sess = web_media_engine.get_http_session() or requests
    resp = None
    try:
        resp = sess.get(
            clean_url,
            timeout=12,
            stream=True,
            headers={
                "User-Agent": web_media_engine.BROWSER_HEADERS["User-Agent"],
                "Accept": "text/html,application/json,text/plain,application/xml,*/*;q=0.8",
                "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            },
            allow_redirects=True,
        )
        chunks = []
        total = 0
        for ch in resp.iter_content(chunk_size=16384):
            if not ch:
                continue
            chunks.append(ch)
            total += len(ch)
            if total >= 768 * 1024:
                break
        raw_bytes = b"".join(chunks)
        ctype = (resp.headers.get("Content-Type") or "").lower()
        encoding = resp.encoding or "utf-8"
        text_raw = raw_bytes.decode(encoding, errors="replace")

        blocked, gate_reason = web_media_engine.detect_antibot_gate(resp.status_code, resp.headers, text_raw[:20000])
        if blocked:
            return {
                "text": "",
                "raw_text": "",
                "images": [],
                "media_files": [],
                "blocked": True,
                "gate_reason": gate_reason,
                "thin": False,
                "error": gate_reason,
            }

        if resp.status_code != 200:
            return {
                "text": "",
                "raw_text": "",
                "images": [],
                "media_files": [],
                "blocked": False,
                "gate_reason": "",
                "thin": True,
                "error": f"HTTP {resp.status_code}",
            }

        if "json" in ctype or text_raw.lstrip().startswith(("{", "[")):
            return {"text": text_raw[:max_chars], "raw_text": text_raw[:max_chars], "images": [], "media_files": [], "blocked": False, "gate_reason": "", "thin": False, "error": ""}
        if "text/plain" in ctype or "csv" in ctype or "xml" in ctype:
            return {"text": text_raw[:max_chars], "raw_text": text_raw[:max_chars], "images": [], "media_files": [], "blocked": False, "gate_reason": "", "thin": False, "error": ""}

        plain_txt = _strip_html_tags(text_raw)[:max_chars]
        body_txt = plain_txt
        imgs = []
        media_files = []
        if include_images:
            imgs, media_files = web_media_engine.extract_html_media_and_files(
                text_raw,
                resp.url or clean_url,
                clean_url_fn=_clean_extracted_url,
                is_img_fn=_is_likely_content_image_url,
                pick_srcset_fn=_pick_best_srcset_url,
                max_images=16,
                max_files=10,
            )
            if imgs:
                body_txt += "\n\n[Extracted Direct Image URLs (use directly in ATTACH_IMAGE or EMBED_URL)]:\n" + "\n".join(f"- {u}" for u in imgs)
            if media_files:
                body_txt += "\n\n[Extracted Direct Video / File URLs (usable in FETCH_MEDIA)]:\n" + "\n".join(
                    f"- [{f['type']}] {f['url']}" + (f" ({f['label']})" if f.get("label") else "")
                    for f in media_files
                )
        return {
            "text": body_txt,
            "raw_text": plain_txt,
            "images": imgs,
            "media_files": media_files,
            "blocked": False,
            "gate_reason": "",
            "thin": len(plain_txt.strip()) < 350,
            "error": "",
        }
    except Exception as exc:
        return {"text": "", "raw_text": "", "images": [], "media_files": [], "blocked": False, "gate_reason": "", "thin": True, "error": str(exc)[:160]}
    finally:
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass


def _fetch_web_data_with_images(url, max_chars=4000, include_images=True):
    """Fetch web page or JSON/text API data safely; returns (text_summary, image_urls)."""
    res = _fetch_web_data_rich(url, max_chars=max_chars, include_images=include_images)
    if res.get("blocked"):
        return f"[Access Blocked]: {res.get('gate_reason') or 'Anti-bot / CAPTCHA gate'}", []
    return res.get("text") or "", res.get("images") or []


def fetch_web_data_payload(url, max_chars=4000, include_images=True):
    """Fetch web page or JSON/text API data safely; returns text summary (with discovered image URLs for HTML)."""
    txt, _ = _fetch_web_data_with_images(url, max_chars=max_chars, include_images=include_images)
    return txt


def scrape_web_page(url, max_chars=3500):
    return fetch_web_data_payload(url, max_chars=max_chars, include_images=True)


def _format_firecrawl_scrape_result(data, clean_url, max_chars=6000, include_images=True, source="firecrawl_v2"):
    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    title = str(meta.get("title") or "").strip()
    desc = str(meta.get("description") or "").strip()
    md = str(data.get("markdown") or "").strip()
    html_main = str(data.get("html") or "")
    raw_html_str = str(data.get("rawHtml") or "")
    json_data = data.get("json")
    screenshot_url = str(data.get("screenshot") or meta.get("screenshot") or "").strip()

    parts = []
    if title:
        parts.append(f"Title: {title}")
    if desc:
        parts.append(f"Description: {desc}")
    parts.append(f"Source URL: {clean_url}")
    if json_data:
        try:
            parts.append(f"\n[Structured JSON Extracted]:\n{json.dumps(json_data, ensure_ascii=False, indent=2)[:max_chars]}")
        except Exception:
            pass
    if md:
        parts.append(f"\n[Scraped Content (Markdown)]:\n{md[:max_chars]}")

    imgs = []
    media_files = []
    links = []
    if include_images:
        seen = set()

        def _add_img(raw_candidate):
            u = _clean_extracted_url(urljoin(clean_url, _clean_extracted_url(raw_candidate)))
            if _is_likely_content_image_url(u) and u not in seen:
                seen.add(u)
                imgs.append(u)

        if screenshot_url.lower().startswith(("http://", "https://")):
            _add_img(screenshot_url)
            parts.append(f"\n[Rendered Page Screenshot (usable in INSPECT_IMAGE or ATTACH_IMAGE)]:\n- {screenshot_url}")
        for k in ("ogImage", "twitterImage", "og:image", "og:image:secure_url", "twitter:image"):
            val = meta.get(k)
            if isinstance(val, str) and val.strip():
                _add_img(val)
        native_imgs = data.get("images")
        if isinstance(native_imgs, list):
            for entry in native_imgs:
                if isinstance(entry, str):
                    _add_img(entry)
                elif isinstance(entry, dict):
                    _add_img(entry.get("url") or entry.get("src") or entry.get("imageUrl") or "")
        for u in _extract_image_urls_from_markdown(md, clean_url, max_images=16):
            _add_img(u)
        if html_main:
            _, h_files = web_media_engine.extract_html_media_and_files(
                html_main, clean_url,
                clean_url_fn=_clean_extracted_url,
                is_img_fn=_is_likely_content_image_url,
                pick_srcset_fn=_pick_best_srcset_url,
                max_images=16, max_files=10,
            )
            for u in _extract_image_urls_from_html(html_main, clean_url, max_images=16):
                _add_img(u)
            media_files.extend(h_files or [])
        if raw_html_str and raw_html_str != html_main:
            _, rh_files = web_media_engine.extract_html_media_and_files(
                raw_html_str, clean_url,
                clean_url_fn=_clean_extracted_url,
                is_img_fn=_is_likely_content_image_url,
                pick_srcset_fn=_pick_best_srcset_url,
                max_images=16, max_files=10,
            )
            for u in _extract_image_urls_from_html(raw_html_str, clean_url, max_images=16):
                _add_img(u)
            seen_mf = {f.get("url") for f in media_files if isinstance(f, dict)}
            for mf in (rh_files or []):
                if isinstance(mf, dict) and mf.get("url") not in seen_mf:
                    seen_mf.add(mf.get("url"))
                    media_files.append(mf)

        imgs = imgs[:16]
        if imgs:
            parts.append(
                "\n[Extracted Direct Image URLs (use directly in ATTACH_IMAGE)]:\n"
                + "\n".join(f"- {u}" for u in imgs)
            )
        media_files = media_files[:10]
        if media_files:
            parts.append(
                "\n[Extracted Direct Video / File URLs (usable in FETCH_MEDIA)]:\n"
                + "\n".join(f"- [{f['type']}] {f['url']}" + (f" ({f['label']})" if f.get('label') else "") for f in media_files)
            )

    raw_links = data.get("links")
    if isinstance(raw_links, list):
        seen_l = set()
        img_set = set(imgs)
        for ln in raw_links:
            lu = _clean_extracted_url(ln.get("url") if isinstance(ln, dict) else str(ln or ""))
            lu_path = (urlparse(lu).path or "").lower() if lu else ""
            is_img_file = lu_path.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg", ".avif", ".bmp", ".ico"))
            if lu.lower().startswith(("http://", "https://")) and lu not in seen_l and lu not in img_set and not is_img_file:
                seen_l.add(lu)
                links.append(lu)
                if len(links) >= 20:
                    break
        if links:
            parts.append("\n[Extracted Page Links (usable in FIRECRAWL_SCRAPE / FIRECRAWL_MAP)]:\n" + "\n".join(f"- {u}" for u in links[:15]))

    text_out = "\n".join(parts).strip()
    return {"text": text_out, "images": imgs, "media_files": media_files, "links": links, "source": source, "error": ""}


_FIRECRAWL_QUOTA_CACHE = {"key": "", "until": 0.0}


def _is_firecrawl_quota_exhausted(fc_key):
    if not fc_key or fc_key in _RETIRED_FIRECRAWL_KEYS:
        return True
    return (
        _FIRECRAWL_QUOTA_CACHE.get("key") == fc_key
        and time.time() < float(_FIRECRAWL_QUOTA_CACHE.get("until") or 0.0)
    )


def _mark_firecrawl_quota_exhausted(fc_key, status_code):
    if status_code == 200 and fc_key and _FIRECRAWL_QUOTA_CACHE.get("key") == fc_key:
        _FIRECRAWL_QUOTA_CACHE["until"] = 0.0
    elif status_code in (401, 402) and fc_key:
        _FIRECRAWL_QUOTA_CACHE["key"] = fc_key
        _FIRECRAWL_QUOTA_CACHE["until"] = time.time() + 900.0


def _get_venice_api_key():
    return (
        (DB.get("settings", {}).get("venice_api_key") if isinstance(DB.get("settings"), dict) else "")
        or os.getenv("VENICE_API_KEY", "")
    ).strip()


def _free_rich_scrape(clean_url, max_chars=6000, include_images=True):
    rich = _fetch_web_data_rich(clean_url, max_chars=max_chars, include_images=include_images)
    if rich.get("blocked"):
        reason = rich.get("gate_reason") or "Anti-bot / CAPTCHA gate"
        return {
            "text": f"[Access Blocked]: {reason}. This site requires human verification (CAPTCHA/anti-bot) and cannot be automatically read.",
            "images": [],
            "media_files": [],
            "blocked": True,
            "source": "blocked",
            "error": reason,
        }

    imgs = list(rich.get("images") or [])
    mfiles = list(rich.get("media_files") or [])

    need_rendered = rich.get("thin") or (not rich.get("text") and not imgs and not mfiles) or (include_images and not imgs)
    if need_rendered:
        ext_res = None
        v_key = _get_venice_api_key()
        if v_key:
            ext_res = web_media_engine.venice_scrape_page(
                clean_url,
                v_key,
                max_chars=max_chars,
                include_images=include_images,
                clean_url_fn=_clean_extracted_url,
                is_img_fn=_is_likely_content_image_url,
                safe_url_fn=_is_safe_public_url,
            )
            if ext_res.get("blocked") and not rich.get("text"):
                reason = ext_res.get("error") or "Anti-bot / CAPTCHA gate"
                return {
                    "text": f"[Access Blocked]: {reason}. This site requires human verification (CAPTCHA/anti-bot) and cannot be automatically read.",
                    "images": [],
                    "media_files": [],
                    "blocked": True,
                    "source": "blocked",
                    "error": reason,
                }

        if (not ext_res or not ext_res.get("ok")) and (not ext_res or not ext_res.get("blocked")):
            ext_res = web_media_engine.fetch_via_jina_reader(
                clean_url,
                max_chars=max_chars,
                include_images=include_images,
                clean_url_fn=_clean_extracted_url,
                is_img_fn=_is_likely_content_image_url,
                safe_url_fn=_is_safe_public_url,
            )
            if ext_res.get("blocked") and not rich.get("text"):
                reason = ext_res.get("error") or "Anti-bot / CAPTCHA gate"
                return {
                    "text": f"[Access Blocked]: {reason}. This site requires human verification (CAPTCHA/anti-bot) and cannot be automatically read.",
                    "images": [],
                    "media_files": [],
                    "blocked": True,
                    "source": "blocked",
                    "error": reason,
                }

        if ext_res and ext_res.get("ok"):
            seen_i = set(imgs)
            for u in (ext_res.get("images") or []):
                if u not in seen_i:
                    seen_i.add(u)
                    imgs.append(u)
            imgs = imgs[:16]

            seen_f = {f.get("url") for f in mfiles if isinstance(f, dict)}
            for mf in (ext_res.get("media_files") or []):
                u = mf.get("url") if isinstance(mf, dict) else ""
                if u and u not in seen_f:
                    seen_f.add(u)
                    mfiles.append(mf)
            mfiles = mfiles[:10]

            parts = []
            if ext_res.get("title"):
                parts.append(f"Title: {ext_res['title']}")
            parts.append(f"Source URL: {clean_url}")
            if ext_res.get("content") and (rich.get("thin") or not rich.get("raw_text") or len(ext_res["content"]) >= len(rich.get("raw_text", ""))):
                parts.append(f"\n[Scraped Content (Markdown / JS-Rendered)]:\n{ext_res['content'][:max_chars]}")
            elif rich.get("raw_text"):
                parts.append(f"\n[Scraped Content]:\n{rich['raw_text'][:max_chars]}")
            if include_images and imgs:
                parts.append(
                    "\n[Extracted Direct Image URLs (use directly in ATTACH_IMAGE)]:\n"
                    + "\n".join(f"- {u}" for u in imgs)
                )
            if mfiles:
                parts.append(
                    "\n[Extracted Direct Video / File URLs (usable in FETCH_MEDIA)]:\n"
                    + "\n".join(f"- [{f['type']}] {f['url']}" + (f" ({f['label']})" if f.get('label') else "") for f in mfiles)
                )
            return {
                "text": "\n".join(parts).strip(),
                "images": imgs,
                "media_files": mfiles,
                "source": ext_res.get("source") or "venice_scrape",
                "error": "",
            }

    if rich.get("text") or imgs or mfiles:
        return {
            "text": rich.get("text") or "",
            "images": imgs,
            "media_files": mfiles,
            "source": "http_rich",
            "error": "",
        }
    pub_fb = web_media_engine.legitimate_public_scrape_fallback(clean_url, safe_url_fn=_is_safe_public_url, timeout=14)
    if pub_fb.get("ok") and pub_fb.get("content"):
        return {
            "text": f"Source URL: {clean_url}\n\n[Scraped Content ({pub_fb.get('source', 'public_api')})]:\n{pub_fb['content'][:max_chars]}",
            "images": pub_fb.get("images") or imgs,
            "media_files": mfiles,
            "source": pub_fb.get("source") or "public_api",
            "error": "",
        }
    if pub_fb.get("blocked"):
        return {
            "text": f"[Access Blocked]: {pub_fb.get('blocked_reason') or pub_fb.get('error')}",
            "images": [],
            "media_files": [],
            "blocked": True,
            "source": "blocked",
            "error": pub_fb.get("error") or "Anti-bot / CAPTCHA gate",
        }
    return {
        "text": "",
        "images": [],
        "media_files": [],
        "source": "failed",
        "error": rich.get("error") or "Could not extract page content.",
    }


def firecrawl_scrape_rich(url, max_chars=6000, include_images=True, only_main_content=True, scrape_opts=None):
    """
    Full-permission Firecrawl v2 web scraping, browser-actions, screenshot & media extraction tool.
    Uses Firecrawl when quota is available; seamlessly uses free rich HTTP + JSON-LD +
    media/file extraction + Venice/Jina Reader fallback when exhausted/failing, while
    detecting and reporting anti-bot/CAPTCHA gates without bypassing them.
    """
    clean_url = _clean_extracted_url(url)
    if not _is_safe_public_url(clean_url):
        return {"text": "", "images": [], "links": [], "source": "invalid", "error": "Invalid or restricted URL."}

    opts = scrape_opts if isinstance(scrape_opts, dict) else {}
    effective_only_main = bool(opts.get("onlyMainContent")) if "onlyMainContent" in opts else bool(only_main_content)

    fc_key = _get_firecrawl_api_key()
    if _is_firecrawl_quota_exhausted(fc_key):
        return _free_rich_scrape(clean_url, max_chars=max_chars, include_images=include_images)

    fc_headers = {
        "Authorization": f"Bearer {fc_key}",
        "Content-Type": "application/json",
    }
    sess = web_media_engine.get_http_session() or requests
    last_err = ""

    # Attempt 1: Firecrawl v2 /scrape with full parameters (links, actions, mobile, waitFor, screenshot)
    try:
        base_formats = ["markdown", "images", "links", "html", "rawHtml"] if include_images else ["markdown", "links"]
        custom_formats = opts.get("formats")
        if isinstance(custom_formats, list) and custom_formats:
            formats_out = list(custom_formats)
            for req_fmt in ("markdown", "images", "links"):
                if (include_images or req_fmt != "images") and req_fmt not in formats_out:
                    formats_out.append(req_fmt)
        else:
            formats_out = base_formats

        if opts.get("fullPageScreenshot"):
            if not any((isinstance(f, dict) and f.get("type") == "screenshot") or f == "screenshot" for f in formats_out):
                formats_out.append({"type": "screenshot", "fullPage": True})
        elif opts.get("screenshot"):
            if "screenshot" not in formats_out:
                formats_out.append("screenshot")

        wait_ms = 1500 if include_images else 0
        if "waitFor" in opts:
            try:
                wait_ms = max(0, min(int(opts.get("waitFor") or 0), 10000))
            except Exception:
                pass

        v2_body = {
            "url": clean_url,
            "formats": formats_out,
            "onlyMainContent": effective_only_main,
            "removeBase64Images": True,
            "blockAds": True,
            "timeout": 30000,
        }
        if wait_ms > 0:
            v2_body["waitFor"] = wait_ms
        if "mobile" in opts:
            v2_body["mobile"] = bool(opts.get("mobile"))
        if isinstance(opts.get("actions"), list) and opts["actions"]:
            v2_body["actions"] = opts["actions"][:8]
        if isinstance(opts.get("includeTags"), list) and opts["includeTags"]:
            v2_body["includeTags"] = [str(t) for t in opts["includeTags"][:16]]
        if isinstance(opts.get("excludeTags"), list) and opts["excludeTags"]:
            v2_body["excludeTags"] = [str(t) for t in opts["excludeTags"][:16]]
        if isinstance(opts.get("location"), dict):
            v2_body["location"] = opts["location"]

        resp = sess.post("https://api.firecrawl.dev/v2/scrape", headers=fc_headers, json=v2_body, timeout=35)
        _mark_firecrawl_quota_exhausted(fc_key, resp.status_code)
        if resp.status_code in (401, 402):
            return _free_rich_scrape(clean_url, max_chars=max_chars, include_images=include_images)
        if resp.status_code == 200:
            payload = resp.json() if resp.content else {}
            if payload.get("success") and isinstance(payload.get("data"), dict):
                res = _format_firecrawl_scrape_result(payload["data"], clean_url, max_chars=max_chars, include_images=include_images, source="firecrawl_v2")
                if res["text"]:
                    return res
            else:
                last_err = str(payload.get("error") or "Firecrawl v2 returned empty data.")
        else:
            last_err = f"HTTP {resp.status_code}"
            print(f"[FIRECRAWL v2->fallback]: {clean_url} -> {last_err}")
    except Exception as e:
        last_err = str(e)
        print(f"[FIRECRAWL v2->fallback]: {clean_url} -> {last_err}")

    # Attempt 2: Firecrawl v1 /scrape fallback (skip if 401/402 triggered)
    if not _is_firecrawl_quota_exhausted(fc_key):
        try:
            v1_body = {
                "url": clean_url,
                "formats": ["markdown", "html"] if include_images else ["markdown"],
                "onlyMainContent": effective_only_main,
                "timeout": 25000,
            }
            resp1 = sess.post("https://api.firecrawl.dev/v1/scrape", headers=fc_headers, json=v1_body, timeout=30)
            _mark_firecrawl_quota_exhausted(fc_key, resp1.status_code)
            if resp1.status_code == 200:
                payload1 = resp1.json() if resp1.content else {}
                if payload1.get("success") and isinstance(payload1.get("data"), dict):
                    res1 = _format_firecrawl_scrape_result(payload1["data"], clean_url, max_chars=max_chars, include_images=include_images, source="firecrawl_v1")
                    if res1["text"]:
                        return res1
            else:
                last_err = f"v1 HTTP {resp1.status_code}"
        except Exception as e:
            last_err = str(e)

    # Attempt 3: Free rich HTTP + Venice / Jina Reader fallback
    fb = _free_rich_scrape(clean_url, max_chars=max_chars, include_images=include_images)
    if fb.get("text") or fb.get("images") or fb.get("media_files") or fb.get("blocked"):
        return fb
    return {"text": "", "images": [], "links": [], "source": "failed", "error": last_err or fb.get("error") or "Could not scrape URL."}


def firecrawl_scrape(url, max_chars=6000, include_images=True, only_main_content=True):
    """Backward-compatible wrapper returning formatted scrape text."""
    return firecrawl_scrape_rich(
        url, max_chars=max_chars, include_images=include_images, only_main_content=only_main_content
    ).get("text", "")


def firecrawl_map(url, search=None, limit=40, include_subdomains=False):
    """
    Map / discover URLs across an entire website via Firecrawl /v2/map
    with seamless link-extraction fallback if Firecrawl is unavailable or exhausted.
    Returns {"text", "links", "source", "error"}.
    """
    clean_url = _clean_extracted_url(url)
    if not _is_safe_public_url(clean_url):
        return {"text": "", "links": [], "source": "invalid", "error": "Invalid or restricted URL."}

    cap = max(5, min(int(limit or 40), 100))
    search_q = str(search or "").strip()[:200]

    def _fallback_map():
        links = []
        seen = set()
        try:
            sess = web_media_engine.get_http_session() or requests
            resp = sess.get(
                clean_url,
                timeout=12,
                headers={"User-Agent": web_media_engine.BROWSER_HEADERS["User-Agent"]},
                allow_redirects=True,
            )
            if resp.status_code == 200 and resp.text:
                base_u = resp.url or clean_url
                for m in re.finditer(r'href=["\']([^"\'#]+)["\']', resp.text, flags=re.I):
                    lu = _clean_extracted_url(urljoin(base_u, m.group(1)))
                    if lu.lower().startswith(("http://", "https://")) and _is_safe_public_url(lu) and lu not in seen:
                        if not search_q or search_q.lower() in lu.lower():
                            seen.add(lu)
                            links.append(lu)
                            if len(links) >= cap:
                                break
        except Exception:
            pass
        if not links:
            v_key = _get_venice_api_key()
            if v_key:
                vs = web_media_engine.venice_scrape_page(clean_url, v_key, max_chars=5000, include_images=False, clean_url_fn=_clean_extracted_url, safe_url_fn=_is_safe_public_url)
                for m in re.finditer(r'\[[^\]]*\]\((https?://[^)\s]+)\)', vs.get("content") or ""):
                    lu = _clean_extracted_url(m.group(1))
                    if lu and lu not in seen:
                        if not search_q or search_q.lower() in lu.lower():
                            seen.add(lu)
                            links.append(lu)
                            if len(links) >= cap:
                                break
        if links:
            txt = f"[FIRECRAWL_MAP '{clean_url}'] (fallback_links, {len(links)} URLs):\n" + "\n".join(f"- {u}" for u in links)
            return {"text": txt, "links": links, "source": "fallback_map", "error": ""}
        return {"text": "", "links": [], "source": "failed", "error": "Could not map website URLs."}

    fc_key = _get_firecrawl_api_key()
    if _is_firecrawl_quota_exhausted(fc_key):
        return _fallback_map()

    sess = web_media_engine.get_http_session() or requests
    body = {
        "url": clean_url,
        "limit": cap,
        "includeSubdomains": bool(include_subdomains),
    }
    if search_q:
        body["search"] = search_q
    try:
        resp = sess.post(
            "https://api.firecrawl.dev/v2/map",
            headers={"Authorization": f"Bearer {fc_key}", "Content-Type": "application/json"},
            json=body,
            timeout=25,
        )
        _mark_firecrawl_quota_exhausted(fc_key, resp.status_code)
        if resp.status_code != 200:
            return _fallback_map()
        data = resp.json() if resp.content else {}
        raw_links = data.get("links") or (data.get("data") if isinstance(data.get("data"), list) else []) or []
        links = []
        formatted = []
        seen = set()
        for item in raw_links:
            if isinstance(item, dict):
                lu = _clean_extracted_url(item.get("url") or item.get("link") or "")
                ttl = str(item.get("title") or "").strip()[:90]
            else:
                lu = _clean_extracted_url(str(item or ""))
                ttl = ""
            if not lu.lower().startswith(("http://", "https://")) or lu in seen:
                continue
            seen.add(lu)
            links.append(lu)
            formatted.append(f"- {lu}" + (f" | {ttl}" if ttl else ""))
            if len(links) >= cap:
                break
        if not links:
            return _fallback_map()
        txt = f"[FIRECRAWL_MAP '{clean_url}'] (firecrawl_v2, {len(links)} URLs discovered):\n" + "\n".join(formatted)
        return {"text": txt, "links": links, "source": "firecrawl_map", "error": ""}
    except Exception:
        return _fallback_map()


def firecrawl_crawl(url, limit=5, max_depth=2, include_paths=None, exclude_paths=None, prompt=None):
    """
    Multi-page autonomous website crawl via Firecrawl /v2/crawl (+ polling),
    collecting Markdown summaries, links, and direct image URLs across subpages.
    Falls back to mapping + concurrent page scraping if Firecrawl is unavailable or exhausted.
    """
    clean_url = _clean_extracted_url(url)
    if not _is_safe_public_url(clean_url):
        return {"text": "", "images": [], "links": [], "source": "invalid", "error": "Invalid or restricted URL."}

    cap = max(1, min(int(limit or 5), 12))
    depth = max(1, min(int(max_depth or 2), 3))

    def _fallback_crawl():
        mapped = firecrawl_map(clean_url, limit=cap * 2)
        targets = [clean_url]
        for u in (mapped.get("links") or []):
            if u not in targets and len(targets) < min(cap, 4):
                targets.append(u)
        pages_txt = []
        all_imgs = []
        seen_i = set()
        with ThreadPoolExecutor(max_workers=min(4, len(targets))) as pool:
            futs = [pool.submit(_free_rich_scrape, u, 2200, True) for u in targets]
            for idx, fut in enumerate(futs):
                try:
                    res = fut.result() or {}
                    if res.get("text"):
                        pages_txt.append(f"=== Page {idx+1}: {targets[idx]} ===\n{res['text'][:1800]}")
                    for iu in (res.get("images") or []):
                        if iu not in seen_i:
                            seen_i.add(iu)
                            all_imgs.append(iu)
                except Exception:
                    pass
        if pages_txt or all_imgs:
            return {
                "text": "\n\n".join(pages_txt)[:9000],
                "images": all_imgs[:18],
                "links": targets,
                "source": "fallback_crawl",
                "error": "",
            }
        return {"text": "", "images": [], "links": [], "source": "failed", "error": "Could not crawl target website."}

    fc_key = _get_firecrawl_api_key()
    if _is_firecrawl_quota_exhausted(fc_key):
        return _fallback_crawl()

    sess = web_media_engine.get_http_session() or requests
    fc_headers = {"Authorization": f"Bearer {fc_key}", "Content-Type": "application/json"}
    body = {
        "url": clean_url,
        "limit": cap,
        "maxDiscoveryDepth": depth,
        "scrapeOptions": {
            "formats": ["markdown", "images", "links"],
            "onlyMainContent": True,
            "removeBase64Images": True,
        },
    }
    if isinstance(include_paths, list) and include_paths:
        body["includePaths"] = [str(p) for p in include_paths[:12]]
    if isinstance(exclude_paths, list) and exclude_paths:
        body["excludePaths"] = [str(p) for p in exclude_paths[:12]]
    if prompt and str(prompt).strip():
        body["prompt"] = str(prompt).strip()[:400]

    try:
        start_resp = sess.post("https://api.firecrawl.dev/v2/crawl", headers=fc_headers, json=body, timeout=25)
        _mark_firecrawl_quota_exhausted(fc_key, start_resp.status_code)
        if start_resp.status_code != 200:
            return _fallback_crawl()
        start_data = start_resp.json() if start_resp.content else {}
        job_id = str(start_data.get("id") or "").strip()
        if not job_id:
            return _fallback_crawl()

        pages_data = []
        deadline = time.time() + 36.0
        while time.time() < deadline:
            time.sleep(1.5)
            poll_resp = sess.get(f"https://api.firecrawl.dev/v2/crawl/{job_id}", headers=fc_headers, timeout=15)
            if poll_resp.status_code != 200:
                break
            poll_json = poll_resp.json() if poll_resp.content else {}
            if isinstance(poll_json.get("data"), list):
                pages_data = poll_json["data"]
            st = str(poll_json.get("status") or "").lower()
            if st in ("completed", "failed", "cancelled"):
                break

        if not pages_data:
            return _fallback_crawl()

        per_page_chars = max(900, min(2200, int(7500 / max(1, len(pages_data)))))
        chunks = []
        all_imgs = []
        all_links = []
        seen_i = set()
        seen_l = set()
        for idx, pdata in enumerate(pages_data[:cap]):
            if not isinstance(pdata, dict):
                continue
            meta = pdata.get("metadata") if isinstance(pdata.get("metadata"), dict) else {}
            purl = _clean_extracted_url(meta.get("sourceURL") or meta.get("url") or clean_url)
            formatted = _format_firecrawl_scrape_result(pdata, purl or clean_url, max_chars=per_page_chars, include_images=True, source="firecrawl_crawl")
            if formatted.get("text"):
                chunks.append(f"=== Crawled Page {idx+1}: {purl} ===\n{formatted['text']}")
            for iu in (formatted.get("images") or []):
                if iu not in seen_i:
                    seen_i.add(iu)
                    all_imgs.append(iu)
            for lu in (formatted.get("links") or []):
                if lu not in seen_l:
                    seen_l.add(lu)
                    all_links.append(lu)
        if not chunks and not all_imgs:
            return _fallback_crawl()
        return {
            "text": "\n\n".join(chunks)[:9500],
            "images": all_imgs[:20],
            "links": all_links[:25],
            "source": "firecrawl_crawl",
            "error": "",
        }
    except Exception:
        return _fallback_crawl()


def firecrawl_extract(urls, prompt="", schema=None, enable_web_search=False):
    """
    Structured AI data extraction across 1-5 URLs via Firecrawl /v2/extract (+ polling),
    with automatic rich-scrape fallback if Firecrawl is unavailable or exhausted.
    """
    clean_urls = []
    for u in (urls if isinstance(urls, (list, tuple)) else [urls]):
        cu = _clean_extracted_url(u)
        if cu.lower().startswith(("http://", "https://")) and _is_safe_public_url(cu) and cu not in clean_urls:
            clean_urls.append(cu)
    if not clean_urls:
        return {"text": "", "data": None, "images": [], "source": "invalid", "error": "No valid public URLs provided."}

    pr_clean = str(prompt or "Extract key facts, items, prices, specs, and direct media/image URLs cleanly.").strip()[:1200]

    def _fallback_extract():
        parts = []
        imgs = []
        for target_u in clean_urls[:2]:
            fr = _free_rich_scrape(target_u, max_chars=3500, include_images=True)
            if fr.get("text"):
                parts.append(f"=== Source: {target_u} ===\n{fr['text']}")
            imgs.extend(fr.get("images") or [])
        if parts:
            return {
                "text": f"[FIRECRAWL_EXTRACT fallback raw content for prompt '{pr_clean[:120]}']:\n" + "\n\n".join(parts)[:7500],
                "data": None,
                "images": imgs[:12],
                "source": "fallback_extract",
                "error": "",
            }
        return {"text": "", "data": None, "images": [], "source": "failed", "error": "Could not extract data from URL(s)."}

    fc_key = _get_firecrawl_api_key()
    if _is_firecrawl_quota_exhausted(fc_key):
        return _fallback_extract()

    sess = web_media_engine.get_http_session() or requests
    fc_headers = {"Authorization": f"Bearer {fc_key}", "Content-Type": "application/json"}
    body = {
        "urls": clean_urls[:5],
        "prompt": pr_clean,
        "enableWebSearch": bool(enable_web_search),
    }
    if isinstance(schema, dict) and schema:
        body["schema"] = schema

    try:
        resp = sess.post("https://api.firecrawl.dev/v2/extract", headers=fc_headers, json=body, timeout=30)
        _mark_firecrawl_quota_exhausted(fc_key, resp.status_code)
        if resp.status_code != 200:
            return _fallback_extract()
        res_json = resp.json() if resp.content else {}
        extracted_data = res_json.get("data")
        job_id = str(res_json.get("id") or "").strip()
        if not extracted_data and job_id:
            deadline = time.time() + 30.0
            while time.time() < deadline:
                time.sleep(1.5)
                poll_r = sess.get(f"https://api.firecrawl.dev/v2/extract/{job_id}", headers=fc_headers, timeout=15)
                if poll_r.status_code != 200:
                    break
                poll_j = poll_r.json() if poll_r.content else {}
                if poll_j.get("data"):
                    extracted_data = poll_j["data"]
                st = str(poll_j.get("status") or "").lower()
                if st in ("completed", "failed", "cancelled"):
                    break
        if not extracted_data:
            return _fallback_extract()
        pretty = json.dumps(extracted_data, ensure_ascii=False, indent=2)[:7000]
        found_imgs = [
            _clean_extracted_url(u)
            for u in re.findall(r'https?://[^\s"\'<>\]\}]+', pretty)
            if _is_likely_content_image_url(_clean_extracted_url(u))
        ][:12]
        return {
            "text": f"[FIRECRAWL_EXTRACT] (firecrawl_v2):\n{pretty}",
            "data": extracted_data,
            "images": found_imgs,
            "source": "firecrawl_extract",
            "error": "",
        }
    except Exception:
        return _fallback_extract()


def firecrawl_search(query, sources=None, limit=8, search_opts=None):
    """
    Search the web, images, and news via Firecrawl /v2/search with time/location/scrape options
    and automatic concurrent free fallback (Venice/Bing/DDG/Flickr/Wikipedia/Wikimedia/Openverse)
    whenever Firecrawl key is missing, exhausted (HTTP 402), or failing.
    Returns {"web": [...], "images": [...], "news": [...], "error": "..."}.
    """
    q = (query or "").strip()
    if not q:
        return {"web": [], "images": [], "news": [], "error": "Empty query."}

    opts = search_opts if isinstance(search_opts, dict) else {}
    raw_lim = opts.get("limit") if opts.get("limit") is not None else limit
    max_lim = max(1, min(int(raw_lim or 8), 20))
    effective_sources = opts.get("sources") if isinstance(opts.get("sources"), list) and opts.get("sources") else (sources or ["web", "images"])
    src_objs = [{"type": s} if isinstance(s, str) else s for s in effective_sources]
    src_types = {str(o.get("type") or "").lower() for o in src_objs if isinstance(o, dict)}
    want_web = (not src_types) or ("web" in src_types) or ("news" in src_types)
    want_images = (not src_types) or ("images" in src_types) or ("image" in src_types)

    def _run_free_fallback():
        web_res = []
        img_res = []
        v_key = _get_venice_api_key()

        def _do_web():
            return web_media_engine.free_search_web(
                q,
                max_results=max_lim,
                clean_url_fn=_clean_extracted_url,
                strip_html_fn=_strip_html_tags,
                safe_url_fn=_is_safe_public_url,
                yandex_fallback_fn=_direct_search_yandex,
                venice_api_key=v_key,
            )

        def _do_imgs():
            raw_imgs = web_media_engine.free_search_images(
                q,
                limit=max(max_lim, 8),
                clean_url_fn=_clean_extracted_url,
                is_img_fn=_is_likely_content_image_url,
                safe_url_fn=_is_safe_public_url,
                wikimedia_fn=search_wikimedia_images,
                venice_api_key=v_key,
            )
            return [
                {
                    "url": it.get("image_url") or it.get("url") or "",
                    "title": str(it.get("title") or "")[:100],
                    "source_url": str(it.get("source_url") or ""),
                    "width": None,
                    "height": None,
                }
                for it in raw_imgs
                if it.get("image_url") or it.get("url")
            ][:max_lim]

        if want_web and want_images:
            with ThreadPoolExecutor(max_workers=2) as pool:
                f_web = pool.submit(_do_web)
                f_img = pool.submit(_do_imgs)
                try:
                    web_res = f_web.result() or []
                except Exception:
                    web_res = []
                try:
                    img_res = f_img.result() or []
                except Exception:
                    img_res = []
        elif want_web:
            try:
                web_res = _do_web()
            except Exception:
                web_res = []
        elif want_images:
            try:
                img_res = _do_imgs()
            except Exception:
                img_res = []

        if want_images and not img_res:
            if not web_res:
                try:
                    web_res = _do_web()
                except Exception:
                    web_res = []
            for wr in web_res[:3]:
                pg_url = _clean_extracted_url(wr.get("url") or "")
                if not pg_url:
                    continue
                rich = _fetch_web_data_rich(pg_url, max_chars=2000, include_images=True)
                p_imgs = list(rich.get("images") or [])
                if not p_imgs and v_key and not rich.get("blocked"):
                    vs = web_media_engine.venice_scrape_page(
                        pg_url, v_key, max_chars=2500, include_images=True,
                        clean_url_fn=_clean_extracted_url,
                        is_img_fn=_is_likely_content_image_url,
                        safe_url_fn=_is_safe_public_url,
                    )
                    if vs.get("ok"):
                        p_imgs = list(vs.get("images") or [])
                for u in p_imgs:
                    img_res.append({
                        "url": u,
                        "title": str(wr.get("title") or "")[:100],
                        "source_url": pg_url,
                        "width": None,
                        "height": None,
                    })
                    if len(img_res) >= max_lim:
                        break
                if len(img_res) >= max_lim:
                    break

        return {"web": web_res, "images": img_res[:max_lim], "news": [], "error": ""}

    fc_key = _get_firecrawl_api_key()
    if _is_firecrawl_quota_exhausted(fc_key):
        return _run_free_fallback()

    payload = {
        "query": q[:480],
        "sources": src_objs,
        "limit": max_lim,
        "timeout": 25000,
    }
    if opts.get("tbs"):
        payload["tbs"] = str(opts["tbs"])[:32]
    if opts.get("location"):
        payload["location"] = str(opts["location"])[:80]
    if opts.get("country"):
        payload["country"] = str(opts["country"])[:16]
    if isinstance(opts.get("scrapeOptions"), dict):
        payload["scrapeOptions"] = opts["scrapeOptions"]

    web_out = []
    img_out = []
    news_out = []
    seen_web = set()
    seen_imgs = set()
    sess = web_media_engine.get_http_session() or requests
    try:
        resp = sess.post(
            "https://api.firecrawl.dev/v2/search",
            headers={"Authorization": f"Bearer {fc_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=30,
        )
        _mark_firecrawl_quota_exhausted(fc_key, resp.status_code)
        if resp.status_code != 200:
            err_msg = f"Firecrawl search HTTP {resp.status_code}"
            print(f"[FIRECRAWL SEARCH WARN]: {q[:60]} -> {err_msg}; using free engines")
            return _run_free_fallback()
        body = resp.json() if resp.content else {}
        data = body.get("data")
        if isinstance(data, dict):
            for it in (data.get("web") or []):
                if not isinstance(it, dict):
                    continue
                u = _clean_extracted_url(it.get("url") or "")
                if not u or u in seen_web:
                    continue
                seen_web.add(u)
                snip = str(it.get("description") or it.get("snippet") or (it.get("markdown") or "")[:300]).strip()
                web_out.append({
                    "title": str(it.get("title") or u)[:160],
                    "url": u,
                    "snippet": snip[:350],
                })
            for it in (data.get("news") or []):
                if not isinstance(it, dict):
                    continue
                u = _clean_extracted_url(it.get("url") or "")
                if not u:
                    continue
                snip = str(it.get("snippet") or it.get("description") or "").strip()
                dt = str(it.get("date") or "").strip()
                news_item = {
                    "title": str(it.get("title") or u)[:160],
                    "url": u,
                    "snippet": ((f"[{dt}] " if dt else "") + snip)[:350],
                }
                news_out.append(news_item)
                if u not in seen_web:
                    seen_web.add(u)
                    web_out.append(news_item)
            for it in (data.get("images") or []):
                if not isinstance(it, dict):
                    continue
                iu = _clean_extracted_url(it.get("imageUrl") or it.get("url") or "")
                if not _is_likely_content_image_url(iu) or iu in seen_imgs:
                    continue
                w_dim = it.get("imageWidth") or it.get("width")
                h_dim = it.get("imageHeight") or it.get("height")
                try:
                    if (w_dim is not None and int(w_dim) < 120) or (h_dim is not None and int(h_dim) < 120):
                        continue
                except Exception:
                    pass
                seen_imgs.add(iu)
                img_out.append({
                    "url": iu,
                    "title": str(it.get("title") or "")[:100],
                    "source_url": _clean_extracted_url(it.get("url") or ""),
                    "width": w_dim,
                    "height": h_dim,
                })
        elif isinstance(data, list):
            for it in data:
                if not isinstance(it, dict):
                    continue
                u = _clean_extracted_url(it.get("url") or "")
                if not u or u in seen_web:
                    continue
                seen_web.add(u)
                snip = str(it.get("description") or (it.get("markdown") or "")[:300]).strip()
                web_out.append({"title": str(it.get("title") or u)[:160], "url": u, "snippet": snip[:350]})
        if not web_out and not img_out:
            return _run_free_fallback()
        return {"web": web_out, "images": img_out, "news": news_out, "error": ""}
    except Exception as e:
        print(f"[FIRECRAWL SEARCH ERR]: {e}; falling back to free engines")
        return _run_free_fallback()


def search_wikimedia_images(query, limit=6):
    """Search Wikimedia Commons API for verified free real photos."""
    q = (query or "").strip()
    if not q:
        return []
    out = []
    try:
        resp = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrnamespace": 6,
                "gsrsearch": q,
                "gsrlimit": min(max(int(limit or 6) * 3, 6), 18),
                "prop": "imageinfo",
                "iiprop": "url|mime|size",
                "iiurlwidth": 1280,
                "format": "json",
            },
            headers={"User-Agent": "AethelStudio/1.0 (https://aethel.app)"},
            timeout=10,
        )
        if resp.status_code != 200:
            return []
        pages = ((resp.json() or {}).get("query") or {}).get("pages") or {}
        for _, page in pages.items():
            iis = page.get("imageinfo") or []
            if not iis:
                continue
            ii = iis[0]
            mime = (ii.get("mime") or "").lower()
            if mime not in ("image/jpeg", "image/png", "image/webp"):
                continue
            width = int(ii.get("width") or 0)
            if width and width < 200:
                continue
            iu = _clean_extracted_url(ii.get("thumburl") or ii.get("url") or "")
            if not _is_likely_content_image_url(iu):
                continue
            title_clean = re.sub(r'^File:', '', str(page.get("title") or ""), flags=re.IGNORECASE)
            title_clean = re.sub(r'\.[a-z0-9]{2,5}$', '', title_clean, flags=re.IGNORECASE).replace("_", " ").strip()
            out.append({
                "url": iu,
                "title": title_clean[:100] or "Wikimedia Photo",
                "source_url": _clean_extracted_url(ii.get("descriptionurl") or ""),
            })
            if len(out) >= limit:
                break
    except Exception:
        pass
    return out


def search_images_web(query, limit=6):
    """
    Search for verified direct real image URLs across free concurrent engines
    (Bing, Flickr, Wikipedia, Wikimedia, Openverse), Venice Search + page/Scrape extraction,
    and optional Firecrawl top-up.
    """
    q = (query or "").strip()
    if not q:
        return []
    combined = []
    seen = set()
    v_key = _get_venice_api_key()

    def _add_items(items):
        for it in items:
            iu = _clean_extracted_url(it.get("url") or it.get("image_url") or "")
            if not _is_likely_content_image_url(iu) or iu in seen:
                continue
            seen.add(iu)
            combined.append({
                "url": iu,
                "title": str(it.get("title") or "").strip()[:100],
                "source_url": str(it.get("source_url") or "").strip(),
            })
            if len(combined) >= limit:
                return True
        return False

    # Step 1: Concurrent image engines — Firecrawl Images (when active) + free engines (Bing, Flickr, Wikipedia, Wikimedia, Openverse)
    fc_key = _get_firecrawl_api_key()
    fc_active = bool(fc_key and not _is_firecrawl_quota_exhausted(fc_key))
    fc_imgs = []
    free_imgs = []
    if fc_active:
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_fc = pool.submit(firecrawl_search, q, ["images"], max(limit * 2, 10))
            f_free = pool.submit(
                web_media_engine.free_search_images,
                q,
                limit=max(limit * 2, 10),
                clean_url_fn=_clean_extracted_url,
                is_img_fn=_is_likely_content_image_url,
                safe_url_fn=_is_safe_public_url,
                wikimedia_fn=search_wikimedia_images,
                venice_api_key=v_key,
            )
            try:
                fc_imgs = (f_fc.result() or {}).get("images") or []
            except Exception:
                fc_imgs = []
            try:
                free_imgs = f_free.result() or []
            except Exception:
                free_imgs = []
        if _add_items(fc_imgs):
            return combined[:limit]
    else:
        free_imgs = web_media_engine.free_search_images(
            q,
            limit=max(limit * 2, 10),
            clean_url_fn=_clean_extracted_url,
            is_img_fn=_is_likely_content_image_url,
            safe_url_fn=_is_safe_public_url,
            wikimedia_fn=search_wikimedia_images,
            venice_api_key=v_key,
        )
    if _add_items(free_imgs):
        return combined[:limit]

    # Step 2: Search web (via Venice Brave/Google + Bing RSS + DDG + Wikipedia) and extract images from top pages
    if len(combined) < limit:
        web_res = web_media_engine.free_search_web(
            q,
            max_results=8,
            clean_url_fn=_clean_extracted_url,
            strip_html_fn=_strip_html_tags,
            safe_url_fn=_is_safe_public_url,
            yandex_fallback_fn=_direct_search_yandex,
            venice_api_key=v_key,
        )
        if not web_res and "photo" not in q.lower():
            web_res = web_media_engine.free_search_web(
                f"{q} photos",
                max_results=8,
                clean_url_fn=_clean_extracted_url,
                strip_html_fn=_strip_html_tags,
                safe_url_fn=_is_safe_public_url,
                yandex_fallback_fn=_direct_search_yandex,
                venice_api_key=v_key,
            )

        primary_pages = []
        deferred_pages = []
        seen_domains = set()
        for wr in web_res:
            pg_url = _clean_extracted_url(wr.get("url") or "")
            if not pg_url:
                continue
            dom = (urlparse(pg_url).hostname or "").lower().lstrip("www.")
            if dom in seen_domains:
                continue
            seen_domains.add(dom)
            if dom in ("x.com", "twitter.com", "t.co"):
                deferred_pages.append((pg_url, wr.get("title", "")))
            else:
                primary_pages.append((pg_url, wr.get("title", "")))
        candidate_pages = (primary_pages + deferred_pages)[:5]

        def _extract_imgs_from_page(pg_url):
            rich = _fetch_web_data_rich(pg_url, max_chars=2500, include_images=True)
            imgs = list(rich.get("images") or [])
            if not imgs and v_key and not rich.get("blocked"):
                vs = web_media_engine.venice_scrape_page(
                    pg_url,
                    v_key,
                    max_chars=3500,
                    include_images=True,
                    clean_url_fn=_clean_extracted_url,
                    is_img_fn=_is_likely_content_image_url,
                    safe_url_fn=_is_safe_public_url,
                )
                if vs.get("ok"):
                    imgs = list(vs.get("images") or [])
            return imgs

        if candidate_pages:
            pool = ThreadPoolExecutor(max_workers=min(5, len(candidate_pages)))
            try:
                fut_map = {
                    pool.submit(_extract_imgs_from_page, pg_url): (pg_url, ttl)
                    for pg_url, ttl in candidate_pages
                }
                try:
                    for fut in as_completed(fut_map, timeout=18):
                        pg_url, ttl = fut_map[fut]
                        try:
                            page_imgs = fut.result() or []
                            wrapped = [{"url": u, "title": ttl, "source_url": pg_url} for u in page_imgs]
                            if _add_items(wrapped):
                                break
                        except Exception:
                            pass
                except Exception:
                    pass
            finally:
                pool.shutdown(wait=False, cancel_futures=True)

    # Step 3: Optional Firecrawl top-up only if fewer than 2 images remain and quota is active
    fc_key = _get_firecrawl_api_key()
    if len(combined) < 2 and fc_key and not _is_firecrawl_quota_exhausted(fc_key):
        fc_res = firecrawl_search(q, sources=["images"], limit=max(limit * 2, 10))
        if _add_items(fc_res.get("images") or []):
            return combined[:limit]

    return combined[:limit]


def _resolve_image_referer(url):
    try:
        pu = urlparse(url or "")
        host = (pu.hostname or "").lower()
        ref_map = (
            ("donmai.us", "https://danbooru.donmai.us/"),
            ("pximg.net", "https://www.pixiv.net/"),
            ("redd.it", "https://www.reddit.com/"),
            ("redditmedia.com", "https://www.reddit.com/"),
            ("gelbooru.com", "https://gelbooru.com/"),
            ("safebooru.org", "https://safebooru.org/"),
            ("zerochan.net", "https://www.zerochan.net/"),
            ("twimg.com", "https://x.com/"),
            ("pinimg.com", "https://www.pinterest.com/"),
            ("artstation.com", "https://www.artstation.com/"),
            ("wikia.nocookie.net", "https://www.fandom.com/"),
        )
        for suffix, ref_url in ref_map:
            if host == suffix or host.endswith("." + suffix):
                return ref_url
        if pu.scheme and pu.netloc:
            return f"{pu.scheme}://{pu.netloc}/"
    except Exception:
        pass
    return ""


def _decode_and_normalize_image_bytes(raw, min_dim=16):
    if not raw:
        return None, "", "", "Empty image response."
    try:
        from PIL import Image, ImageFile
        ImageFile.LOAD_TRUNCATED_IMAGES = True
        im = Image.open(BytesIO(raw))
        im.load()
        if im.size[0] < min_dim or im.size[1] < min_dim:
            return None, "", "", "Image dimensions too small (tracking pixel)."
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA" if "A" in im.mode else "RGB")
        if max(im.size) > 2048:
            im.thumbnail((2048, 2048))
        out_buf = BytesIO()
        if im.mode == "RGBA":
            im.save(out_buf, format="PNG")
            mime = "image/png"
        else:
            im.save(out_buf, format="JPEG", quality=90)
            mime = "image/jpeg"
        clean_bytes = out_buf.getvalue()
        b64 = base64.b64encode(clean_bytes).decode("ascii")
        data_url = f"data:{mime};base64,{b64}"
        return clean_bytes, mime, data_url, None
    except Exception as e:
        return None, "", "", sanitize_user_error(f"Could not decode image: {e}")


def _make_vision_inspect_data_url(raw_bytes, fallback_data_url="", max_side=768):
    """Create a lightweight JPEG data URL for LLM visual verification while keeping full-res bytes in image_cache."""
    if not raw_bytes:
        return fallback_data_url
    try:
        from PIL import Image, ImageFile
        ImageFile.LOAD_TRUNCATED_IMAGES = True
        im = Image.open(BytesIO(raw_bytes))
        im.load()
        if im.mode in ("RGBA", "LA") or ("transparency" in im.info):
            rgba = im.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (20, 21, 24))
            bg.paste(rgba, mask=rgba.split()[-1])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        if max(im.size) > max_side:
            im.thumbnail((max_side, max_side))
        out_buf = BytesIO()
        im.save(out_buf, format="JPEG", quality=80)
        b64 = base64.b64encode(out_buf.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"
    except Exception:
        return fallback_data_url


def fetch_web_image_bytes(url, max_bytes=10 * 1024 * 1024, min_dim=16, _depth=0):
    """
    Safely download an image from a public http(s) URL, validate with Pillow,
    and return (raw_bytes, mime, data_url, error_str).
    Uses shared keep-alive session + TTL RAM cache, checks anti-bot gates honestly,
    and skips Firecrawl when its quota is exhausted.
    """
    clean_url = _clean_extracted_url(url)
    if not _is_safe_public_url(clean_url):
        return None, "", "", "Invalid or restricted image URL."

    if _depth == 0:
        cached = web_media_engine.img_cache_get(clean_url)
        if cached and len(cached) == 4 and cached[0] and cached[2]:
            return cached

    def _extract_html_hero_urls(html_txt, base_u):
        imgs, _ = web_media_engine.extract_html_media_and_files(
            html_txt,
            base_u,
            clean_url_fn=_clean_extracted_url,
            is_img_fn=_is_likely_content_image_url,
            pick_srcset_fn=_pick_best_srcset_url,
            max_images=4,
            max_files=0,
        )
        return imgs

    sess = web_media_engine.get_http_session() or requests
    site_ref = _resolve_image_referer(clean_url)
    ua = web_media_engine.BROWSER_HEADERS["User-Agent"]
    base_img_hdrs = {
        "User-Agent": ua,
        "Accept": "image/avif,image/webp,image/apng,image/jpeg,image/png,image/*,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9,tr;q=0.8",
        "Sec-Fetch-Dest": "image",
        "Sec-Fetch-Mode": "no-cors",
        "Sec-Fetch-Site": "cross-site",
    }
    header_attempts = []
    if site_ref:
        header_attempts.append(dict(base_img_hdrs, Referer=site_ref))
    header_attempts.append(dict(base_img_hdrs))

    last_err = "Could not fetch image."
    is_svg = False
    is_gated = False
    for hdrs in header_attempts:
        resp = None
        try:
            resp = sess.get(clean_url, timeout=12, stream=True, headers=hdrs, allow_redirects=True)
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if resp.status_code in (403, 429, 503):
                preview_raw = b""
                if "html" in ctype or "text" in ctype or not ctype:
                    for ch in resp.iter_content(chunk_size=8192):
                        if not ch:
                            continue
                        preview_raw += ch
                        if len(preview_raw) >= 32768:
                            break
                blocked, gate_reason = web_media_engine.detect_antibot_gate(
                    resp.status_code, resp.headers, preview_raw.decode("utf-8", errors="ignore")
                )
                if blocked:
                    is_gated = True
                    return None, "", "", f"Access blocked by site anti-bot gate ({gate_reason})."
                last_err = f"Image URL returned HTTP {resp.status_code}."
                continue
            if resp.status_code != 200:
                last_err = f"Image URL returned HTTP {resp.status_code}."
                continue
            if "image/svg" in ctype:
                is_svg = True
                return None, "", "", "SVG vector images cannot be rasterized directly."

            if "text/html" in ctype or "application/xhtml" in ctype:
                if _depth >= 1:
                    last_err = "URL points to an HTML page, not a direct image."
                    continue
                html_chunks = []
                html_tot = 0
                for ch in resp.iter_content(chunk_size=16384):
                    if not ch:
                        continue
                    html_chunks.append(ch)
                    html_tot += len(ch)
                    if html_tot >= 262144:
                        break
                html_txt = b"".join(html_chunks).decode("utf-8", errors="ignore")
                blocked, gate_reason = web_media_engine.detect_antibot_gate(resp.status_code, resp.headers, html_txt)
                if blocked:
                    is_gated = True
                    return None, "", "", f"Access blocked by site anti-bot gate ({gate_reason})."
                hero_urls = _extract_html_hero_urls(html_txt, resp.url or clean_url)
                for hu in hero_urls[:2]:
                    res = fetch_web_image_bytes(hu, max_bytes=max_bytes, min_dim=min_dim, _depth=_depth + 1)
                    if res and res[0] and res[2]:
                        if _depth == 0:
                            web_media_engine.img_cache_put(clean_url, res)
                        return res
                last_err = "URL returned an HTML page without a downloadable image."
                continue

            chunks = []
            total = 0
            for ch in resp.iter_content(chunk_size=32768):
                if not ch:
                    continue
                chunks.append(ch)
                total += len(ch)
                if total > max_bytes:
                    return None, "", "", "Remote image exceeds 10 MB limit."
            raw = b"".join(chunks)
            c_bytes, mime, data_url, dec_err = _decode_and_normalize_image_bytes(raw, min_dim=min_dim)
            if c_bytes and data_url:
                result = (c_bytes, mime, data_url, None)
                web_media_engine.img_cache_put(clean_url, result)
                return result
            last_err = dec_err or "Could not decode image."
        except Exception as e:
            last_err = sanitize_user_error(f"Could not fetch image: {e}")
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass

    # Firecrawl v2 rawBase64 fallback only when key is active, not gated, and quota not exhausted
    fc_key = _get_firecrawl_api_key()
    if not is_svg and not is_gated and fc_key and not _is_firecrawl_quota_exhausted(fc_key):
        try:
            fc_resp = sess.post(
                "https://api.firecrawl.dev/v2/scrape",
                headers={"Authorization": f"Bearer {fc_key}", "Content-Type": "application/json"},
                json={"url": clean_url, "formats": ["rawBase64"], "timeout": 20000},
                timeout=24,
            )
            _mark_firecrawl_quota_exhausted(fc_key, fc_resp.status_code)
            if fc_resp.status_code == 200 and fc_resp.content:
                fc_payload = fc_resp.json()
                if fc_payload.get("success") and isinstance(fc_payload.get("data"), dict):
                    fc_data = fc_payload["data"]
                    raw_b64 = fc_data.get("rawBase64")
                    meta = fc_data.get("metadata") if isinstance(fc_data.get("metadata"), dict) else {}
                    fc_ctype = str(meta.get("contentType") or "").lower()
                    if "image/svg" in fc_ctype:
                        return None, "", "", "SVG vector images cannot be rasterized directly."
                    if isinstance(raw_b64, str) and raw_b64.strip():
                        raw_fc = base64.b64decode(raw_b64.strip())
                        if len(raw_fc) > max_bytes:
                            return None, "", "", "Remote image exceeds 10 MB limit."
                        if "text/html" in fc_ctype or "application/xhtml" in fc_ctype:
                            if _depth < 1:
                                hero_urls = _extract_html_hero_urls(raw_fc.decode("utf-8", errors="ignore"), clean_url)
                                for hu in hero_urls[:2]:
                                    res = fetch_web_image_bytes(hu, max_bytes=max_bytes, min_dim=min_dim, _depth=_depth + 1)
                                    if res and res[0] and res[2]:
                                        web_media_engine.img_cache_put(clean_url, res)
                                        return res
                        else:
                            c_bytes, mime, data_url, dec_err = _decode_and_normalize_image_bytes(raw_fc, min_dim=min_dim)
                            if c_bytes and data_url:
                                result = (c_bytes, mime, data_url, None)
                                web_media_engine.img_cache_put(clean_url, result)
                                return result
                            if dec_err:
                                last_err = dec_err
        except Exception:
            pass

    return None, "", "", last_err


def _direct_search_yandex(query, max_results=6):
    q = (query or "").strip()
    if not q:
        return []
    sess = web_media_engine.get_http_session() or requests
    headers = {
        "User-Agent": web_media_engine.BROWSER_HEADERS["User-Agent"],
        "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    }
    results = []
    for domain in ("https://yandex.com.tr/search/", "https://yandex.com/search/"):
        try:
            r = sess.get(domain, params={"text": q, "lr": "11508"}, headers=headers, timeout=8)
            blocked, _ = web_media_engine.detect_antibot_gate(r.status_code, r.headers, (r.text or "")[:8000])
            if blocked or r.status_code != 200:
                continue
            html_body = r.text
            blocks = re.findall(r'<li[^>]*class="[^"]*serp-item[^"]*"[^>]*>(.*?)</li>', html_body, re.S)
            for blk in blocks:
                link_m = re.search(r'<a[^>]*href="(https?://[^"]+)"[^>]*>(.*?)</a>', blk, re.S)
                if not link_m:
                    continue
                href = _clean_extracted_url(link_m.group(1))
                if not href or ("yandex." in href and "/clck/" not in href):
                    continue
                title = _strip_html_tags(link_m.group(2))
                snip_m = re.search(r'class="[^"]*(?:OrganicTextContentSpan|text-container|extended-text)[^"]*"[^>]*>(.*?)</div>', blk, re.S)
                snippet = _strip_html_tags(snip_m.group(1)) if snip_m else _strip_html_tags(blk)[:280]
                if title or snippet:
                    results.append({"title": title[:160], "url": href, "snippet": snippet[:350], "provider": "yandex"})
                if len(results) >= max_results:
                    break
            if results:
                return results
        except Exception:
            continue
    return results


def search_yandex_web(query, max_results=6):
    q = (query or "").strip()
    if not q:
        return []
    return web_media_engine.free_search_web(
        q,
        max_results=max_results,
        clean_url_fn=_clean_extracted_url,
        strip_html_fn=_strip_html_tags,
        safe_url_fn=_is_safe_public_url,
        yandex_fallback_fn=_direct_search_yandex,
        venice_api_key=_get_venice_api_key(),
    )


def build_web_search_context(query_text):
    q = (query_text or "").strip()
    if not q:
        return ""
    lines = ["\n\n[WEB ARAMA & FIRECRAWL — CANLI SONUÇLAR]"]
    urls = re.findall(r'https?://[^\s<>"\']+', q)
    for u in urls[:2]:
        scraped = firecrawl_scrape(u, max_chars=3500, include_images=True)
        if scraped:
            lines.append(f"Sayfa İçeriği ({u}):\n{scraped}")

    fc = firecrawl_search(q, sources=["web", "images"], limit=5)
    results = fc.get("web") or []
    imgs = fc.get("images") or []
    if not results:
        results = search_yandex_web(q, max_results=6)

    if results:
        for i, item in enumerate(results, 1):
            lines.append(f"{i}. {item['title']}\n   URL: {item['url']}\n   Özet: {item['snippet']}")
    else:
        lines.append("Arama sonucu bulunamadı; mevcut bilginle yanıtla ancak asla 'web araması yapamıyorum' deme.")

    if imgs:
        lines.append("\n[Discovered Web Image URLs (usable directly in ATTACH_IMAGE)]:")
        for im in imgs[:6]:
            cap = f" ({im['title']})" if im.get("title") else ""
            lines.append(f"- {im['url']}{cap}")

    lines.append("Talimat: Yukarıdaki canlı arama sonuçlarını kullanarak güncel ve doğru yanıt ver. Asla 'I cannot perform web searches' veya 'web araması yapamıyorum' deme.")
    return "\n".join(lines)


def build_assistant_venice_params(web_search=False):
    if web_search:
        return {
            "enable_web_search": "on",
            "enable_web_scraping": True,
            "enable_web_citations": True
        }
    return {
        "enable_web_search": "off",
        "enable_web_scraping": False
    }


def _read_media_bytes_by_url(media_url):
    if not media_url:
        return None
    if str(media_url).startswith("data:") and "," in str(media_url):
        try:
            return base64.b64decode(str(media_url).split(",", 1)[1])
        except Exception:
            return None
    base = os.path.basename(clean_media_path(media_url))
    if not base:
        return None
    fpath = os.path.join(MEDIA_DIR, base)
    if os.path.exists(fpath):
        try:
            with open(fpath, "rb") as f:
                return f.read()
        except Exception:
            pass
    _, pg_bytes = get_media_blob_from_pg(base)
    return pg_bytes


def _pick_image_model(prefer_edit=False, model_id=None):
    all_models = DB.get("models", []) or []
    if model_id:
        m = next((x for x in all_models if x["id"] == model_id and x["type"] == "image"), None)
        if m:
            return m
    active_imgs = [x for x in all_models if x.get("type") == "image" and x.get("active", True)]
    if prefer_edit:
        assigned_edit = (DB.get("settings", {}).get("assistant_edit_model_id") or "").strip()
        if assigned_edit:
            m_assigned = next((x for x in active_imgs if x["id"] == assigned_edit), None)
            if m_assigned:
                return m_assigned
        for kw in ("edit", "qwen", "firered", "turbo", "kontext", "klein"):
            for m in active_imgs:
                hay = f"{m.get('api_model_id', '')} {m.get('name', '')}".lower()
                if kw in hay:
                    return m
        # Check inactive edit models before falling back to virtual edit model
        for kw in ("edit", "qwen", "firered", "kontext"):
            for m in all_models:
                if m.get("type") == "image":
                    hay = f"{m.get('api_model_id', '')} {m.get('name', '')}".lower()
                    if kw in hay:
                        return m
        return {
            "id": "venice_edit_auto",
            "name": f"{_platform_brand_name()} Image Edit",
            "api_model_id": "qwen-image-2-1-turbo-edit",
            "type": "image",
            "unit_usd": 0.04,
            "cost": 4000,
            "active": True,
        }
    if not active_imgs:
        return None
    assigned_id = (DB.get("settings", {}).get("assistant_image_model_id") or "").strip()
    if assigned_id:
        m_assigned = next((x for x in active_imgs if x["id"] == assigned_id), None)
        if m_assigned:
            return m_assigned
    return active_imgs[0]


def _client_chat_snapshot(chat):
    snap = dict(chat)
    snap["session_files"] = attachment_store.sanitize_session_files_for_client(chat)
    return snap


def save_generated_pdf_helper(user, chat, title, content, image_map=None):
    brand_name = (DB["settings"].get("site_title") or "Aethel").split("//")[0].strip() or "Aethel"
    pdf_bytes = pdf_engine.build_rich_pdf_bytes(
        title=title or f"{brand_name} Document",
        markdown_content=content,
        image_map=image_map or {},
        brand_name=brand_name
    )
    media_id = "med_" + uuid.uuid4().hex[:8]
    filename = f"aethel_{media_id}.pdf"
    filepath = os.path.join(MEDIA_DIR, filename)
    with open(filepath, "wb") as f:
        f.write(pdf_bytes)
    save_media_blob_to_pg(filename, "application/pdf", pdf_bytes)
    size_kb = round(len(pdf_bytes) / 1024.0, 2)
    public_url = f"/static/media/{filename}"
    media_item = {
        "id": media_id,
        "user": user["username"],
        "type": "pdf",
        "mode": "assistant_pdf",
        "prompt": title or "Document",
        "model": f"{brand_name} PDF",
        "aspect_ratio": "A4",
        "file_path": public_url,
        "size_kb": size_kb,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    DB.setdefault("media", {})[media_id] = media_item
    sf = None
    if isinstance(chat, dict):
        sf = attachment_store.register_session_file(
            chat, name=f"{(title or 'Document')[:50]}.pdf", mime="application/pdf",
            kind="pdf", media_url=public_url, raw_bytes=pdf_bytes,
            extracted_text=content[:60000], media_id=media_id,
            title=(title or "Document")[:120], source="pdf"
        )
    return {
        "id": media_id,
        "file_id": sf["file_id"] if sf else "",
        "type": "pdf",
        "url": public_url,
        "title": title or f"{brand_name} Document",
        "size_kb": size_kb
    }


def _parse_tag_payload(raw):
    raw = (raw or "").strip()
    if raw.startswith("{"):
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
        # Fix trailing commas before } or ] and retry JSON
        fixed = re.sub(r',\s*([}\]])', r'\1', raw)
        try:
            obj = json.loads(fixed)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
        # Fallback for Python-style single-quoted dict literals
        try:
            obj = ast.literal_eval(raw)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return {"prompt": raw}


def _iter_tool_tag_matches(text, tag_names):
    """
    Scan text for `[TAG: payload]`, `[[TAG: payload]]`, or backtick-wrapped variants,
    properly handling nested `{...}` and `[...]` brackets inside payloads.
    Yields (full_match, tag_name_upper, inner_payload).
    """
    if not text or not tag_names:
        return
    names_alt = "|".join(re.escape(t) for t in tag_names)
    open_pat = re.compile(rf'`?(\[{{1,2}})\s*({names_alt})\s*:', re.IGNORECASE)
    pos = 0
    n = len(text)
    while pos < n:
        m = open_pat.search(text, pos)
        if not m:
            break
        start_idx = m.start()
        open_brackets = len(m.group(1))
        tag_up = m.group(2).upper()
        i = m.end()
        brace_depth = 0
        bracket_depth = 0
        in_str = False
        str_ch = ""
        esc = False
        found_end = -1
        inner_end = -1

        while i < n:
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == str_ch:
                    in_str = False
            else:
                if ch in ('"', "'"):
                    in_str = True
                    str_ch = ch
                elif ch == "{":
                    brace_depth += 1
                elif ch == "}":
                    if brace_depth > 0:
                        brace_depth -= 1
                elif ch == "[":
                    bracket_depth += 1
                elif ch == "]":
                    if brace_depth == 0 and bracket_depth == 0:
                        inner_end = i
                        if open_brackets == 2 and i + 1 < n and text[i + 1] == "]":
                            found_end = i + 2
                        else:
                            found_end = i + 1
                        if found_end < n and text[found_end] == "`":
                            found_end += 1
                        break
                    elif bracket_depth > 0:
                        bracket_depth -= 1
            i += 1

        if found_end != -1:
            yield (text[start_idx:found_end], tag_up, text[m.end():inner_end].strip())
            pos = found_end
        else:
            pos = m.end()


def _extract_urls_from_attach_inner(raw_inner):
    """
    Extract [(clean_url, caption), ...] from an ATTACH_IMAGE / FETCH_IMAGE payload.
    Handles JSON dicts, single-quoted dicts, pipe-separated `url | caption`,
    Markdown links `[cap](url)`, and malformed JSON with unescaped quotes.
    """
    raw = (raw_inner or "").strip()
    if not raw:
        return []
    out = []
    seen = set()

    def _add(u, cap=""):
        cu = _clean_extracted_url(u)
        if cu and cu.lower().startswith(("http://", "https://")) and cu not in seen:
            seen.add(cu)
            out.append((cu, str(cap or "").strip()))

    if raw.startswith("{"):
        pl = _parse_tag_payload(raw)
        if isinstance(pl, dict) and set(pl.keys()) != {"prompt"}:
            cap = str(pl.get("caption") or pl.get("title") or pl.get("alt") or pl.get("label") or "").strip()
            for list_k in ("urls", "image_urls", "images"):
                val_l = pl.get(list_k)
                if isinstance(val_l, list):
                    for item in val_l:
                        if isinstance(item, str):
                            _add(item, cap)
                        elif isinstance(item, dict):
                            _add(
                                item.get("url") or item.get("image_url") or item.get("src") or item.get("href") or item.get("link") or "",
                                item.get("caption") or item.get("title") or cap,
                            )
            for single_k in ("url", "image_url", "src", "href", "link"):
                if isinstance(pl.get(single_k), str):
                    _add(pl.get(single_k), cap)

    if not out and not raw.startswith("{"):
        parts = raw.split("|", 1)
        left = parts[0].strip()
        cap = parts[1].strip().strip('"').strip("'") if len(parts) > 1 else ""
        if not cap:
            md_l = re.match(r'^!?\[([^\]]*)\]\(([^()\s]+(?:\([^()\s]*\)[^()\s]*)*)\)$', left)
            if md_l:
                cap = (md_l.group(1) or "").strip()
        _add(left, cap)

    # Crucial fallback: broken JSON (e.g. unescaped Turkish quotes inside caption) or mixed text
    if not out:
        cap_m = re.search(r'"(?:caption|title|alt|label)"\s*:\s*"([^"\n]{0,160})"', raw, re.IGNORECASE)
        fallback_cap = cap_m.group(1).strip() if cap_m else ""
        for u_raw in re.findall(r'https?://[^\s"\'<>\]}]+', raw, re.IGNORECASE):
            _add(u_raw, fallback_cap)

    return out


def _extract_value_from_tool_inner(raw_inner, prefer_url=False):
    raw = (raw_inner or "").strip()
    if not raw:
        return ""
    if raw.startswith("{"):
        pl = _parse_tag_payload(raw)
        if isinstance(pl, dict):
            keys = ("url", "href", "link", "query", "q", "prompt", "file_id", "mem_id", "id") if prefer_url else ("query", "q", "url", "file_id", "mem_id", "id", "prompt")
            for k in keys:
                v = pl.get(k)
                if isinstance(v, str) and v.strip():
                    return _clean_extracted_url(v) if prefer_url else v.strip().strip('"').strip("'")
            if prefer_url and isinstance(pl.get("urls"), list) and pl["urls"]:
                return _clean_extracted_url(str(pl["urls"][0]))
    if prefer_url:
        cleaned = _clean_extracted_url(raw.split("|", 1)[0])
        if cleaned:
            return cleaned
    return raw.strip().strip('"').strip("'")


def _extract_tool_tags(text):
    """
    Tolerant parser for autonomous tool tags (single/double brackets, optional backticks, JSON or plain).
    Returns dict with lists: image_searches, web_searches, identity_searches, tts_speaks,
    generate_musics, generate_sfx, firecrawl_urls, fetch_urls, inspect_images, read_files, etc.
    """
    res = {
        "image_searches": [],
        "web_searches": [],
        "identity_searches": [],
        "tts_speaks": [],
        "generate_musics": [],
        "generate_sfx": [],
        "web_search_opts": {},
        "firecrawl_urls": [],
        "firecrawl_scrape_opts": {},
        "firecrawl_maps": [],
        "firecrawl_crawls": [],
        "firecrawl_extracts": [],
        "fetch_urls": [],
        "inspect_images": [],
        "read_files": [],
        "read_memories": [],
        "search_files": [],
        "list_files": [],
        "label_files": [],
    }
    if not text:
        return res
    seen = {k: set() for k in res if isinstance(res[k], list)}

    def _push(bucket, val):
        v = (val or "").strip()
        if v and v not in seen[bucket]:
            seen[bucket].add(v)
            res[bucket].append(v)

    tag_list = (
        "IMAGE_SEARCH", "SEARCH_IMAGES", "FIND_IMAGES", "FIRECRAWL_IMAGES",
        "IDENTITY_SEARCH", "TTS_SPEAK", "GENERATE_MUSIC", "GENERATE_SFX",
        "WEB_SEARCH", "FIRECRAWL_SEARCH", "SEARCH_WEB",
        "FIRECRAWL_SCRAPE", "FIRECRAWL_MAP", "FIRECRAWL_CRAWL", "FIRECRAWL_EXTRACT", "FIRECRAWL",
        "FETCH_URL", "WEB_SCRAPE",
        "INSPECT_IMAGE", "VIEW_IMAGE", "ANALYZE_IMAGE",
        "READ_FILE", "READ_MEMORY",
        "SEARCH_FILES", "FIND_FILES", "LIST_FILES",
        "LABEL_FILE", "TAG_FILE", "TITLE_FILE", "RENAME_FILE",
    )
    for _, tag_up, inner in _iter_tool_tag_matches(text, tag_list):
        if tag_up in ("IMAGE_SEARCH", "SEARCH_IMAGES", "FIND_IMAGES", "FIRECRAWL_IMAGES"):
            _push("image_searches", _extract_value_from_tool_inner(inner, prefer_url=False))
        elif tag_up == "IDENTITY_SEARCH":
            _push("identity_searches", _extract_value_from_tool_inner(inner, prefer_url=False))
        elif tag_up == "TTS_SPEAK":
            pl = _parse_tag_payload(inner) if inner.strip().startswith("{") else {"text": inner.strip()}
            t_txt = str(pl.get("text") or pl.get("input") or "").strip()
            if t_txt:
                res["tts_speaks"].append({"text": t_txt, "voice": str(pl.get("voice") or "").strip()})
        elif tag_up == "GENERATE_MUSIC":
            pl = _parse_tag_payload(inner) if inner.strip().startswith("{") else {"prompt": inner.strip()}
            p_txt = str(pl.get("prompt") or "").strip()
            if p_txt:
                res["generate_musics"].append({
                    "prompt": p_txt,
                    "duration": pl.get("duration") or pl.get("duration_seconds"),
                    "instrumental": bool(pl.get("instrumental") or pl.get("force_instrumental", False)),
                    "lyrics": str(pl.get("lyrics") or "").strip()
                })
        elif tag_up == "GENERATE_SFX":
            pl = _parse_tag_payload(inner) if inner.strip().startswith("{") else {"prompt": inner.strip()}
            p_txt = str(pl.get("prompt") or "").strip()
            if p_txt:
                res["generate_sfx"].append({"prompt": p_txt, "duration": pl.get("duration") or pl.get("duration_seconds") or 5})
        elif tag_up in ("WEB_SEARCH", "FIRECRAWL_SEARCH", "SEARCH_WEB"):
            if inner.startswith("{"):
                pl = _parse_tag_payload(inner)
                q_str = str(pl.get("query") or pl.get("q") or "").strip()
                if q_str:
                    _push("web_searches", q_str)
                    res["web_search_opts"][q_str] = pl
                    continue
            _push("web_searches", _extract_value_from_tool_inner(inner, prefer_url=False))
        elif tag_up in ("FIRECRAWL_SCRAPE", "FIRECRAWL"):
            if inner.startswith("{"):
                pl = _parse_tag_payload(inner)
                if isinstance(pl.get("urls"), list):
                    for u_item in pl["urls"]:
                        cu = _clean_extracted_url(str(u_item))
                        if cu.lower().startswith(("http://", "https://")):
                            _push("firecrawl_urls", cu)
                            res["firecrawl_scrape_opts"][cu] = pl
                    continue
                cu_single = _clean_extracted_url(str(pl.get("url") or pl.get("href") or pl.get("link") or ""))
                if cu_single.lower().startswith(("http://", "https://")):
                    _push("firecrawl_urls", cu_single)
                    res["firecrawl_scrape_opts"][cu_single] = pl
                    continue
            cand = _extract_value_from_tool_inner(inner, prefer_url=True)
            if cand.lower().startswith(("http://", "https://")):
                _push("firecrawl_urls", cand)
            else:
                q_fallback = _extract_value_from_tool_inner(inner, prefer_url=False)
                if q_fallback:
                    _push("web_searches", q_fallback)
        elif tag_up == "FIRECRAWL_MAP":
            map_url = ""
            map_search = ""
            map_limit = 40
            map_subs = False
            if inner.startswith("{"):
                pl = _parse_tag_payload(inner)
                map_url = _clean_extracted_url(str(pl.get("url") or pl.get("href") or ""))
                map_search = str(pl.get("search") or pl.get("query") or "").strip()
                try:
                    if pl.get("limit") is not None:
                        map_limit = int(pl.get("limit"))
                except Exception:
                    pass
                map_subs = bool(pl.get("includeSubdomains"))
            else:
                parts_m = inner.split("|", 1)
                map_url = _clean_extracted_url(parts_m[0])
                map_search = parts_m[1].strip().strip('"').strip("'") if len(parts_m) > 1 else ""
            if map_url.lower().startswith(("http://", "https://")):
                mkey = f"{map_url}||{map_search}"
                if mkey not in seen["firecrawl_maps"]:
                    seen["firecrawl_maps"].add(mkey)
                    res["firecrawl_maps"].append({
                        "url": map_url, "search": map_search,
                        "limit": map_limit, "include_subdomains": map_subs,
                    })
        elif tag_up == "FIRECRAWL_CRAWL":
            c_url = ""
            c_lim = 5
            c_depth = 2
            c_inc = None
            c_exc = None
            c_prompt = ""
            if inner.startswith("{"):
                pl = _parse_tag_payload(inner)
                c_url = _clean_extracted_url(str(pl.get("url") or pl.get("href") or ""))
                try:
                    if pl.get("limit") is not None:
                        c_lim = int(pl.get("limit"))
                except Exception:
                    pass
                try:
                    if pl.get("maxDiscoveryDepth") is not None:
                        c_depth = int(pl.get("maxDiscoveryDepth"))
                    elif pl.get("maxDepth") is not None:
                        c_depth = int(pl.get("maxDepth"))
                except Exception:
                    pass
                if isinstance(pl.get("includePaths"), list):
                    c_inc = pl["includePaths"]
                if isinstance(pl.get("excludePaths"), list):
                    c_exc = pl["excludePaths"]
                c_prompt = str(pl.get("prompt") or "").strip()
            else:
                parts_c = inner.split("|", 1)
                c_url = _clean_extracted_url(parts_c[0])
                c_prompt = parts_c[1].strip().strip('"').strip("'") if len(parts_c) > 1 else ""
            if c_url.lower().startswith(("http://", "https://")) and c_url not in seen["firecrawl_crawls"]:
                seen["firecrawl_crawls"].add(c_url)
                res["firecrawl_crawls"].append({
                    "url": c_url, "limit": c_lim, "max_depth": c_depth,
                    "include_paths": c_inc, "exclude_paths": c_exc, "prompt": c_prompt,
                })
        elif tag_up == "FIRECRAWL_EXTRACT":
            ex_urls = []
            ex_prompt = ""
            ex_schema = None
            ex_ws = False
            if inner.startswith("{"):
                pl = _parse_tag_payload(inner)
                if isinstance(pl.get("urls"), list):
                    ex_urls = [_clean_extracted_url(str(u)) for u in pl["urls"] if _clean_extracted_url(str(u)).lower().startswith(("http://", "https://"))]
                elif isinstance(pl.get("url"), str):
                    cu = _clean_extracted_url(pl["url"])
                    if cu.lower().startswith(("http://", "https://")):
                        ex_urls = [cu]
                ex_prompt = str(pl.get("prompt") or pl.get("query") or "").strip()
                if isinstance(pl.get("schema"), dict):
                    ex_schema = pl["schema"]
                ex_ws = bool(pl.get("enableWebSearch"))
            else:
                parts_e = inner.split("|", 1)
                cu = _clean_extracted_url(parts_e[0])
                if cu.lower().startswith(("http://", "https://")):
                    ex_urls = [cu]
                ex_prompt = parts_e[1].strip().strip('"').strip("'") if len(parts_e) > 1 else ""
            if ex_urls:
                ekey = ",".join(ex_urls[:5]) + "||" + ex_prompt[:80]
                if ekey not in seen["firecrawl_extracts"]:
                    seen["firecrawl_extracts"].add(ekey)
                    res["firecrawl_extracts"].append({
                        "urls": ex_urls[:5], "prompt": ex_prompt,
                        "schema": ex_schema, "enable_web_search": ex_ws,
                    })
        elif tag_up in ("FETCH_URL", "WEB_SCRAPE"):
            cand = _extract_value_from_tool_inner(inner, prefer_url=True)
            if cand.lower().startswith(("http://", "https://")):
                _push("fetch_urls", cand)
        elif tag_up in ("INSPECT_IMAGE", "VIEW_IMAGE", "ANALYZE_IMAGE"):
            if inner.startswith("{"):
                pl = _parse_tag_payload(inner)
                if isinstance(pl.get("urls"), list):
                    for u_item in pl["urls"]:
                        cu = _clean_extracted_url(str(u_item))
                        if cu.lower().startswith(("http://", "https://")):
                            _push("inspect_images", cu)
                    continue
            cand = _extract_value_from_tool_inner(inner, prefer_url=True)
            if cand.lower().startswith(("http://", "https://")):
                _push("inspect_images", cand)
        elif tag_up == "READ_FILE":
            if inner.startswith("{"):
                pl = _parse_tag_payload(inner)
                if isinstance(pl.get("file_ids"), list):
                    for r_item in pl["file_ids"]:
                        s_r = str(r_item or "").strip()
                        if s_r and len(s_r) <= 120:
                            _push("read_files", s_r)
                    continue
                single = str(pl.get("file_id") or pl.get("ref") or pl.get("id") or "").strip()
                if single and len(single) <= 120:
                    _push("read_files", single)
                continue
            for part_ref in re.split(r"[,;\n]+", inner):
                s_ref = part_ref.strip().strip('"').strip("'")
                if s_ref and len(s_ref) <= 120:
                    _push("read_files", s_ref)
        elif tag_up == "READ_MEMORY":
            mid = _extract_value_from_tool_inner(inner, prefer_url=False)
            if re.match(r'^[a-zA-Z0-9_\-]+$', mid):
                _push("read_memories", mid)
        elif tag_up in ("SEARCH_FILES", "FIND_FILES"):
            sq = _extract_value_from_tool_inner(inner, prefer_url=False)
            if sq:
                _push("search_files", sq)
        elif tag_up == "LIST_FILES":
            ls_spec = _extract_value_from_tool_inner(inner, prefer_url=False) or "1-40"
            _push("list_files", ls_spec)
        elif tag_up in ("LABEL_FILE", "TAG_FILE", "TITLE_FILE", "RENAME_FILE"):
            l_ref = ""
            l_title = ""
            if inner.startswith("{"):
                pl = _parse_tag_payload(inner)
                l_ref = str(pl.get("file_id") or pl.get("ref") or pl.get("id") or "").strip()
                l_title = str(pl.get("title") or pl.get("label") or pl.get("name") or "").strip()
            else:
                parts_l = inner.split("|", 1)
                if len(parts_l) == 2:
                    l_ref = parts_l[0].strip().strip('"').strip("'")
                    l_title = parts_l[1].strip().strip('"').strip("'")
            if l_ref and l_title:
                key_l = f"{l_ref.lower()}||{l_title}"
                if key_l not in seen["label_files"]:
                    seen["label_files"].add(key_l)
                    res["label_files"].append((l_ref, l_title))

    if not res["list_files"] and re.search(r'\[{1,2}\s*LIST_FILES\s*\]{1,2}', text, re.IGNORECASE):
        _push("list_files", "1-40")

    return res


def _apply_label_file_tags(chat, label_tuples):
    obs = []
    applied = 0
    seen = set()
    for item in (label_tuples or [])[:12]:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        ref = str(item[0] or "").strip()
        title = str(item[1] or "").strip()
        if not ref or not title:
            continue
        k = (ref.lower(), title)
        if k in seen:
            continue
        seen.add(k)
        rec, err = attachment_store.label_session_file(chat, ref, title)
        if rec:
            applied += 1
            obs.append(f"[LABEL_FILE '{rec.get('file_id')}']: Title set to \"{rec.get('title')}\".")
        else:
            obs.append(f"[LABEL_FILE '{ref}' FAILED]: {err or 'Not found.'}")
    return obs, applied


def _compact_tool_loop_messages(msgs, base_len, keep_recent_passes=2):
    if not isinstance(msgs, list):
        return msgs
    keep_tail_start = max(int(base_len or 0), len(msgs) - max(1, int(keep_recent_passes or 2)) * 2)
    if keep_tail_start <= int(base_len or 0):
        return msgs
    out = list(msgs[:base_len])
    for m in msgs[base_len:keep_tail_start]:
        if not isinstance(m, dict):
            out.append(m)
            continue
        c = m.get("content")
        if isinstance(c, list):
            new_parts = []
            for p in c:
                if not isinstance(p, dict):
                    new_parts.append(p)
                    continue
                ptype = p.get("type")
                if ptype == "image_url":
                    new_parts.append({"type": "text", "text": "[Earlier inspected image compacted to save context]"})
                elif ptype == "text":
                    txt = str(p.get("text") or "")
                    if len(txt) > 1200:
                        txt = txt[:900] + "\n... [earlier tool output compacted to save context] ...\n" + txt[-220:]
                    new_parts.append({"type": "text", "text": txt})
                else:
                    new_parts.append(p)
            out.append({"role": m.get("role", "user"), "content": new_parts})
        elif isinstance(c, str) and len(c) > 1200:
            out.append({"role": m.get("role", "user"), "content": c[:900] + "\n... [compacted] ...\n" + c[-220:]})
        else:
            out.append(m)
    out.extend(msgs[keep_tail_start:])
    return out


def _user_explicitly_requested_web_photos(user_text):
    ut = (user_text or "").strip().lower()
    if not ut:
        return False
    # Do not treat explicit AI art creation prompts as real web photo requests
    ai_create_words = (
        "çiz", "ciz", "oluştur", "olustur", "üret", "uret",
        "generate ", "create ", "draw ", "paint ", "render ", "ai art", "illustration"
    )
    if any(w in ut for w in ai_create_words):
        return False
    photo_nouns = (
        "fotoğraf", "fotograf", "foto ", "fotolar", "fotoğraflar", "fotograflar",
        "resim", "resimler", "resmi", "görsel", "gorsel", "görseller", "gorseller",
        "photo", "photos", "picture", "pictures", "pic ", "pics", "image", "images"
    )
    return any(n in ut for n in photo_nouns) or bool(re.search(r'\b(foto|pic|pics|photo|image|resim|görsel|gorsel)\b', ut))


def _reply_needs_web_image_processing(reply, discovered_image_urls=None, user_query="", allow_blind_discovered_fallback=True):
    if not reply and not discovered_image_urls:
        return False
    reply_upper = (reply or "").upper()
    if any(tag in reply_upper for tag in ("ATTACH_IMAGE", "FETCH_IMAGE", "SEND_IMAGE", "SHOW_IMAGE", "SHOW_FILE")):
        return True
    if re.search(r'!\[[^\]]*\]\(https?://[^)]+\)|https?://[^\s<>"\'\)\]]+?\.(?:jpg|jpeg|png|webp|gif)(?:\?[^\s<>"\'\)\]]*)?', reply or "", re.IGNORECASE):
        return True
    if discovered_image_urls:
        clean_rep = (reply or "")
        for du in discovered_image_urls:
            if du and du in clean_rep:
                return True
        if allow_blind_discovered_fallback and _user_explicitly_requested_web_photos(user_query):
            return True
    return False


def _resolve_session_image_url(chat, file_id="", source_url="", allow_latest_fallback=False):
    if source_url:
        return source_url
    if file_id:
        rec = attachment_store.resolve_session_file(chat, file_id, kind="image")
        if rec and rec.get("media_url"):
            return rec["media_url"]
        return ""
    if allow_latest_fallback:
        files = attachment_store.ensure_session_files_synced(chat) if isinstance(chat, dict) else []
        for f in reversed(files):
            if f.get("kind") == "image" and f.get("media_url"):
                return f["media_url"]
    return ""


def _maybe_recover_hallucinated_image_tag(user_text, reply, chat=None):
    """
    Safety net: if auto_media is enabled and the user asked to generate/edit/run an image,
    or the LLM stalled with 'Running it now.' / fake Markdown without emitting a literal tool tag,
    synthesize the appropriate `[EDIT_IMAGE: ...]` or `[GENERATE_IMAGE: ...]` tag so execution actually runs.
    """
    ut = (user_text or "").strip()
    rp = (reply or "").strip()
    if not ut or not rp:
        return None

    ut_l = ut.lower()
    rp_l = rp.lower()

    recent_context = ""
    latest_img_fid = ""
    if isinstance(chat, dict):
        files = attachment_store.ensure_session_files_synced(chat)
        for f in reversed(files):
            if f.get("kind") == "image" and f.get("file_id"):
                latest_img_fid = str(f["file_id"])
                break
        hist = []
        for m in (chat.get("messages") or [])[-6:-1]:
            if isinstance(m, dict) and m.get("content"):
                hist.append(str(m["content"]))
        recent_context = "\n".join(hist).lower()

    user_img_verbs = (
        "generate an image", "generate image", "generate ai image", "create an image", "create image", "create ai image",
        "make an image", "make ai image", "make a picture", "draw ", "draw me", "paint ",
        "render an image", "generate a photo", "create a photo", "show me a picture",
        "görsel oluştur", "gorsel olustur", "görseli oluştur", "gorseli olustur",
        "görsel üret", "gorsel uret", "resim çiz", "resim ciz", "resmi çiz", "resmi ciz",
        "resim oluştur", "resim olustur", "resim üret", "resim uret",
        "fotoğraf oluştur", "fotograf olustur", "fotoğraf üret", "fotograf uret",
        "bir görsel", "bir gorsel", "bir resim"
    )
    wants_image = any(k in ut_l for k in user_img_verbs)
    if not wants_image and re.search(r'\b(image|picture|photo|illustration|artwork|logo|wallpaper|portrait|görsel|resim|resmi|fotoğraf)\s+(of|about|showing|for|yap|üret|oluştur|çiz|ciz)\b', ut_l):
        wants_image = True

    push_run = bool(re.search(
        r"\b(?:run it|do it|ur not running|you(?:'re| are) not running|not running it|you didn'?t run|just run|execute it|go ahead|make it|apply the edit|çalıştır|calistir|yapmadın|yapmadin)\b",
        ut_l
    ))
    recent_media_talk = any(k in recent_context for k in (
        "img2img", "edit", "generate a fresh", "running it now", "want me to run", "repaint", "strength", "image"
    ))

    fake_md_match = re.search(r'!\[([^\]]*)\]\([^)]+\)', rp)
    claim_phrases = (
        "here is the image", "here's the image", "here is your image", "here's your image",
        "i have generated", "i've generated", "i generated the image", "i created the image",
        "i've created the image", "i have created the image", "image has been generated",
        "image is ready", "here is the illustration", "here's the illustration",
        "here is a picture", "here's a picture", "generated image:", "image generated",
        "fresh ai image done", "ai image done", "generating a brand new one", "there she is", "there it is",
        "running it now", "doing it now", "starting it now", "editing it now", "generating it now",
        "executing now", "on it now", "applying the edit",
        "görseli oluşturdum", "gorseli olusturdum", "görsel oluşturuldu", "gorsel olusturuldu",
        "resmi çizdim", "resmi cizdim", "resmi oluşturdum", "resmi olusturdum",
        "işte görsel", "iste gorsel", "işte resim", "iste resim", "görseliniz hazır", "gorseliniz hazir",
        "hemen çalıştırıyorum", "şimdi çalıştırıyorum", "düzenliyorum", "oluşturuyorum",
    )
    hallucinated = bool(fake_md_match) or any(p in rp_l for p in claim_phrases)

    if not (wants_image or (push_run and recent_media_talk)):
        return None
    if not (hallucinated or (push_run and recent_media_talk)):
        return None

    cleaned = re.sub(r'!\[[^\]]*\]\([^)]+\)', '', rp).strip()
    is_edit_context = bool(latest_img_fid) and any(k in (ut_l + " " + recent_context) for k in ("img2img", "edit", "strength", "repaint", "keep", "base"))
    prompt_str = ut
    if fake_md_match and len((fake_md_match.group(1) or "").strip()) >= 12:
        prompt_str = fake_md_match.group(1).strip()
    elif push_run and recent_context and len(ut) < 40:
        # Recover the substantive edit/generation intent from the prior user message if available
        prior_users = [
            str(m.get("content") or "").strip()
            for m in ((chat or {}).get("messages") or [])[:-1]
            if isinstance(m, dict) and m.get("role") == "user"
            and len(str(m.get("content") or "").strip()) > 12
            and not re.search(r"\b(?:img2img\?|run it|ur not running)\b", str(m.get("content") or "").lower())
        ]
        if prior_users:
            prompt_str = prior_users[-1]

    if is_edit_context and "fresh one" not in ut_l and "brand new" not in ut_l:
        tag = f'[EDIT_IMAGE: {json.dumps({"file_id": latest_img_fid, "prompt": prompt_str[:500], "strength": 0.65}, ensure_ascii=False)}]'
    else:
        tag = f'[GENERATE_IMAGE: {json.dumps({"prompt": prompt_str[:500], "aspect_ratio": "1:1"}, ensure_ascii=False)}]'
    return (cleaned + "\n\n" + tag).strip() if cleaned else tag


def _append_auto_media_off_notice_if_fake(reply, auto_media=False, has_files=False):
    if auto_media or has_files or not reply:
        return reply
    rp_l = reply.lower()
    fake_claims = (
        "here you go —", "here you go:", "widening ", "generating a brand new one",
        "fresh ai image done", "ai image done", "done —", "image is ready",
        "image has been generated", "i've generated", "i have generated",
        "görseli oluşturdum", "görseliniz hazır", "resmi çizdim", "yeni görsel hazır",
    )
    if any(p in rp_l for p in fake_claims):
        notice = "\n\n*(Not: Üst çubuktaki **⚡ Auto Media** butonu kapalı olduğu için gerçek görsel üretilmedi/düzenlenmedi. Görsel üretmek için **⚡** butonunu açın.)*"
        if "auto media" not in rp_l:
            return (reply + notice).strip()
    return reply


def process_assistant_auto_media(user, chat, reply, discovered_image_urls=None, user_query="", image_cache=None, allow_blind_discovered_fallback=True):
    """
    Modules 4 & 5: Executes autonomous rich PDFs (with embedded user attachments & parallel AI images),
    parallel multi-image generation (default singular, capped at max_images_per_turn),
    in-chat Img2Img edits, and video generation. Charges credits atomically ONLY for succeeded outputs.
    """
    generated_files = []
    clean_reply = reply
    cfg = pricing_engine.get_pricing_config(DB)
    max_imgs = cfg.get("max_images_per_turn", 4)
    api_key = (DB["settings"].get("venice_api_key") or os.getenv("VENICE_API_KEY", "")).strip()
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"} if api_key else {}

    def _run_one_image(model_obj, prompt_txt, aspect_ratio="1:1", source_media=None, strength=0.65):
        in_chk = _run_safety_check(
            user,
            surface=("assistant_img2img" if source_media else "media_image"),
            stage="media_input",
            text=prompt_txt,
            image_refs=[source_media] if source_media else None,
        )
        if not in_chk.get("allowed", True):
            return None, in_chk.get("user_message") or "This image request violates our safety guidelines."
        endpoint = model_obj.get("endpoint_override") or DB["settings"].get("image_endpoint", "https://api.venice.ai/api/v1/image/generate")
        data_url, api_err = smart_generate_image(
            endpoint, headers, model_obj["api_model_id"],
            prompt_txt, "", aspect_ratio,
            source_media=source_media, strength=strength
        )
        if api_err or not data_url:
            return None, api_err or "Image generation failed"
        out_chk = _run_safety_check(
            user,
            surface=("assistant_img2img" if source_media else "media_image"),
            stage="media_output",
            text=prompt_txt,
            image_refs=[data_url],
        )
        if not out_chk.get("allowed", True):
            return None, out_chk.get("user_message") or "The generated image violated our safety guidelines."
        media_id, public_url, size_kb = save_media_file_helper(data_url, "image")
        raw_bytes = _read_media_bytes_by_url(public_url)
        return {
            "media_id": media_id, "public_url": public_url, "size_kb": size_kb,
            "prompt": prompt_txt, "aspect_ratio": aspect_ratio, "raw_bytes": raw_bytes
        }, None

    # 1. Visually Rich PDF blocks: [[GENERATE_PDF: Title]] ... [[/GENERATE_PDF]]
    pdf_block_pat = re.compile(r'\[\[GENERATE_PDF(?::\s*([^\]]*))?\]\]([\s\S]*?)\[\[/GENERATE_PDF\]\]', re.IGNORECASE)
    for m in list(pdf_block_pat.finditer(clean_reply)):
        title = (m.group(1) or "Aethel Document").strip()
        body = (m.group(2) or "").strip()
        image_map = {}

        # 1a. Resolve [[EMBED_FILE: file_id | caption]] (or [EMBED_FILE: ...], #N, JSON) from chat session_files
        embed_pat = re.compile(r'\[{1,2}\s*EMBED_FILE\s*:\s*(\{[\s\S]*?\}|[^|\]]+)(?:\|([^\]]*))?\]{1,2}', re.IGNORECASE)
        embed_idx = 0
        for em in list(embed_pat.finditer(body)):
            raw_fid = em.group(1).strip()
            cap = (em.group(2) or "").strip()
            if raw_fid.startswith("{"):
                pl_ef = _parse_tag_payload(raw_fid)
                fid = str(pl_ef.get("file_id") or pl_ef.get("ref") or pl_ef.get("id") or "").strip()
                cap = cap or str(pl_ef.get("caption") or pl_ef.get("title") or "").strip()
            else:
                fid = raw_fid
            img_bytes = None
            if fid.lower().startswith(("http://", "https://")):
                yield ("status", "Fetching web image for PDF...")
                img_bytes, _, _, _ = fetch_web_image_bytes(fid)
            else:
                src_url = _resolve_session_image_url(chat, file_id=fid, allow_latest_fallback=False)
                if src_url:
                    img_bytes = _read_media_bytes_by_url(src_url)
            if img_bytes:
                tok_key = f"embed_{embed_idx}"
                embed_idx += 1
                image_map[tok_key] = img_bytes
                body = body.replace(em.group(0), f"\n[[IMG_TOKEN:{tok_key}|{cap}]]\n", 1)
            else:
                body = body.replace(em.group(0), "", 1)

        # 1a-2. Resolve [[EMBED_URL: https://... | caption]] directly from web URLs (up to 16 per PDF)
        embed_url_pat = re.compile(r'\[{1,2}\s*EMBED_URL\s*:\s*(\{[\s\S]*?\}|[^|\]]+)(?:\|([^\]]*))?\]{1,2}', re.IGNORECASE)
        web_embed_matches = list(embed_url_pat.finditer(body))[:16]
        if web_embed_matches:
            yield ("status", f"Fetching {len(web_embed_matches)} web image(s) for PDF...")
            for w_idx, wm in enumerate(web_embed_matches):
                raw_target = wm.group(1).strip()
                cap = (wm.group(2) or "").strip()
                if raw_target.startswith("{"):
                    pl = _parse_tag_payload(raw_target)
                    raw_target = str(pl.get("url") or "").strip()
                    cap = cap or str(pl.get("caption") or pl.get("title") or "").strip()
                w_bytes, w_mime, w_data_url, w_err = fetch_web_image_bytes(raw_target)
                if w_bytes and w_data_url:
                    tok_key = f"web_{w_idx}"
                    image_map[tok_key] = w_bytes
                    try:
                        m_id, pub_u, sz_kb = save_media_file_helper(w_data_url, "image")
                        pdf_img_title = (cap or os.path.basename(urlparse(raw_target).path) or f"PDF Image {w_idx+1}")[:120]
                        DB.setdefault("media", {})[m_id] = {
                            "id": m_id, "user": user["username"], "type": "image",
                            "mode": "web_pdf_embed", "prompt": pdf_img_title, "model": "Web Fetch",
                            "file_path": pub_u, "size_kb": sz_kb,
                            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        }
                        if isinstance(chat, dict):
                            attachment_store.register_session_file(
                                chat, name=f"web_img_{w_idx+1}.png", mime=w_mime or "image/png", kind="image",
                                media_url=pub_u, raw_bytes=w_bytes, media_id=m_id,
                                title=pdf_img_title, source="pdf_embed", source_url=raw_target,
                                summary=f"PDF web image ({pdf_img_title}) from {raw_target[:100]}"
                            )
                    except Exception:
                        pass
                    body = body.replace(wm.group(0), f"\n[[IMG_TOKEN:{tok_key}|{cap}]]\n", 1)
                else:
                    body = body.replace(wm.group(0), "", 1)
        body = embed_url_pat.sub("", body)

        # 1b. Collect & generate multiple [[PDF_IMAGE: {...}]] in parallel (also supports direct "url")
        pdf_img_pat = re.compile(r'\[\[PDF_IMAGE:\s*(\{[\s\S]*?\}|[^\]]+)\]\]', re.IGNORECASE)
        all_pdf_img_matches = list(pdf_img_pat.finditer(body))
        pdf_img_matches = []
        web_pdf_idx = 0
        for pm in all_pdf_img_matches:
            pl = _parse_tag_payload(pm.group(1))
            direct_u = str(pl.get("url") or "").strip()
            if direct_u.lower().startswith(("http://", "https://")) and web_pdf_idx < 6:
                yield ("status", "Fetching web image for PDF...")
                w_bytes, _, _, _ = fetch_web_image_bytes(direct_u)
                cap = str(pl.get("caption") or pl.get("title") or "").strip()
                if w_bytes:
                    tok_key = f"webpdf_{web_pdf_idx}"
                    web_pdf_idx += 1
                    image_map[tok_key] = w_bytes
                    body = body.replace(pm.group(0), f"\n[[IMG_TOKEN:{tok_key}|{cap}]]\n", 1)
                else:
                    body = body.replace(pm.group(0), "", 1)
            else:
                pdf_img_matches.append(pm)
        pdf_img_matches = pdf_img_matches[:max_imgs]
        if pdf_img_matches:
            img_model = _pick_image_model(prefer_edit=False)
            if img_model and api_key:
                total_pdf_imgs = len(pdf_img_matches)
                est_total_credits, _ = pricing_engine.calculate_media_charge(img_model, total_pdf_imgs, DB, is_edit=False)
                ok_pf, err_pf = preflight_check_credit(user, img_model, min_credits=est_total_credits)
                if ok_pf:
                    yield ("status", f"Generating PDF images 0/{total_pdf_imgs}...")
                    jobs = []
                    for j_idx, pm in enumerate(pdf_img_matches):
                        pl = _parse_tag_payload(pm.group(1))
                        jobs.append((j_idx, pm.group(0), str(pl.get("prompt") or "").strip(), str(pl.get("aspect_ratio") or "16:9"), str(pl.get("caption") or "").strip()))

                    results_by_idx = {}
                    succeeded = 0
                    with ThreadPoolExecutor(max_workers=min(4, len(jobs))) as pool:
                        fut_map = {
                            pool.submit(_run_one_image, img_model, j_prompt, j_ar): (j_idx, j_raw, j_cap)
                            for (j_idx, j_raw, j_prompt, j_ar, j_cap) in jobs if j_prompt
                        }
                        done_cnt = 0
                        for fut in as_completed(fut_map):
                            done_cnt += 1
                            j_idx, j_raw, j_cap = fut_map[fut]
                            yield ("status", f"Generating PDF images {done_cnt}/{total_pdf_imgs}...")
                            try:
                                res_obj, res_err = fut.result()
                                if res_obj and res_obj.get("raw_bytes"):
                                    results_by_idx[j_idx] = (j_raw, j_cap, res_obj)
                                    succeeded += 1
                                else:
                                    results_by_idx[j_idx] = (j_raw, j_cap, None)
                            except Exception:
                                results_by_idx[j_idx] = (j_raw, j_cap, None)

                    for j_idx in sorted(results_by_idx.keys()):
                        j_raw, j_cap, res_obj = results_by_idx[j_idx]
                        if res_obj:
                            tok_key = f"ai_{j_idx}"
                            image_map[tok_key] = res_obj["raw_bytes"]
                            DB.setdefault("media", {})[res_obj["media_id"]] = {
                                "id": res_obj["media_id"], "user": user["username"], "type": "image",
                                "mode": "pdf_illustration", "prompt": res_obj["prompt"], "model": img_model["name"],
                                "aspect_ratio": res_obj["aspect_ratio"], "file_path": res_obj["public_url"],
                                "size_kb": res_obj["size_kb"], "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                            }
                            if isinstance(chat, dict):
                                attachment_store.register_session_file(
                                    chat, name=f"pdf_img_{j_idx+1}.png", mime="image/png", kind="image",
                                    media_url=res_obj["public_url"], raw_bytes=res_obj["raw_bytes"], media_id=res_obj["media_id"],
                                    title=(j_cap or res_obj["prompt"][:80]), summary=res_obj["prompt"][:220], source="pdf_illustration"
                                )
                            body = body.replace(j_raw, f"\n[[IMG_TOKEN:{tok_key}|{j_cap}]]\n", 1)
                        else:
                            body = body.replace(j_raw, "", 1)

                    if succeeded > 0:
                        actual_cr, raw_u = pricing_engine.calculate_media_charge(img_model, succeeded, DB, is_edit=False)
                        atomic_charge_credits(user["username"], actual_cr, log_entry={
                            "model": img_model["name"], "api_model_id": img_model["api_model_id"],
                            "action": "pdf_multi_image", "media_count": succeeded, "raw_usd_cost": raw_u
                        })
                else:
                    for pm in pdf_img_matches:
                        body = body.replace(pm.group(0), "", 1)
            else:
                for pm in pdf_img_matches:
                    body = body.replace(pm.group(0), "", 1)

        # Strip any excess PDF_IMAGE tags beyond max_imgs
        body = pdf_img_pat.sub("", body)

        yield ("status", f"Compiling PDF: {title}...")
        try:
            item = save_generated_pdf_helper(user, chat, title, body, image_map=image_map)
            generated_files.append(item)
            clean_reply = clean_reply.replace(m.group(0), "", 1)
        except Exception as e:
            clean_reply = clean_reply.replace(m.group(0), f"\n[PDF generation failed: {e}]\n", 1)

    # 2. Inline JSON/text PDF tag: [GENERATE_PDF: {...}]
    pdf_inline_pat = re.compile(r'\[GENERATE_PDF:\s*(\{[\s\S]*?\}|[^\]]+)\]', re.IGNORECASE)
    for m in list(pdf_inline_pat.finditer(clean_reply)):
        payload = _parse_tag_payload(m.group(1))
        title = str(payload.get("title") or "Aethel Document").strip()
        body = str(payload.get("content") or payload.get("prompt") or "").strip()
        yield ("status", f"Compiling PDF: {title}...")
        try:
            item = save_generated_pdf_helper(user, chat, title, body)
            generated_files.append(item)
            clean_reply = clean_reply.replace(m.group(0), "", 1)
        except Exception as e:
            clean_reply = clean_reply.replace(m.group(0), f"\n[PDF generation failed: {e}]\n", 1)

    # 3. In-chat Img2Img tags: [EDIT_IMAGE: {"file_id": "...", "prompt": "...", "strength": 0.65}]
    edit_pat = re.compile(r'\[EDIT_IMAGE:\s*(\{[\s\S]*?\}|[^\]]+)\]', re.IGNORECASE)
    for m in list(edit_pat.finditer(clean_reply)):
        payload = _parse_tag_payload(m.group(1))
        prompt = str(payload.get("prompt") or "").strip()
        fid = str(payload.get("file_id") or "").strip()
        src_url = _resolve_session_image_url(
            chat, file_id=fid,
            source_url=str(payload.get("source_url") or "").strip(),
            allow_latest_fallback=(not bool(fid))
        )
        strength = float(payload.get("strength") or 0.65)
        aspect_ratio = str(payload.get("aspect_ratio") or "1:1").strip()
        if not prompt or not src_url:
            clean_reply = clean_reply.replace(m.group(0), "\n[Img2Img skipped: source image or prompt missing]\n", 1)
            continue
        edit_model = _pick_image_model(prefer_edit=True)
        if not edit_model or not api_key:
            clean_reply = clean_reply.replace(m.group(0), "\n[Image edit model or API key unavailable]\n", 1)
            continue
        est_cr, raw_u = pricing_engine.calculate_media_charge(edit_model, 1, DB, is_edit=True)
        ok_pf, err_pf = preflight_check_credit(user, edit_model, min_credits=est_cr)
        if not ok_pf:
            clean_reply = clean_reply.replace(m.group(0), f"\n[Img2Img skipped: {err_pf}]\n", 1)
            continue
        yield ("status", "Editing image (Img2Img)...")
        try:
            res_obj, res_err = _run_one_image(edit_model, prompt, aspect_ratio=aspect_ratio, source_media=src_url, strength=strength)
            if res_err or not res_obj:
                clean_reply = clean_reply.replace(m.group(0), f"\n[Img2Img failed: {res_err}]\n", 1)
                continue
            DB.setdefault("media", {})[res_obj["media_id"]] = {
                "id": res_obj["media_id"], "user": user["username"], "type": "image", "mode": "assistant_img2img",
                "prompt": prompt, "model": edit_model["name"], "aspect_ratio": aspect_ratio,
                "file_path": res_obj["public_url"], "size_kb": res_obj["size_kb"],
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            sf = attachment_store.register_session_file(
                chat, name=f"edited_{res_obj['media_id']}.png", mime="image/png", kind="image",
                media_url=res_obj["public_url"], raw_bytes=res_obj["raw_bytes"], media_id=res_obj["media_id"],
                title=f"Edited: {prompt[:70]}", summary=prompt[:220], source="img2img"
            )
            atomic_charge_credits(user["username"], est_cr, log_entry={
                "model": edit_model["name"], "api_model_id": edit_model["api_model_id"],
                "action": "assistant_img2img", "media_count": 1, "raw_usd_cost": raw_u
            })
            generated_files.append({
                "id": res_obj["media_id"], "file_id": sf["file_id"], "type": "image",
                "mode": "img2img", "url": res_obj["public_url"], "title": f"Edited: {prompt[:65]}", "size_kb": res_obj["size_kb"]
            })
            clean_reply = clean_reply.replace(m.group(0), "", 1)
        except Exception as e:
            clean_reply = clean_reply.replace(m.group(0), f"\n[Img2Img error: {e}]\n", 1)

    # 3b. In-chat Image Upscaler tags: [UPSCALE_IMAGE: {"file_id": "...", "scale": 2, "enhance": true}]
    upscale_pat = re.compile(r'\[UPSCALE_IMAGE:\s*(\{[\s\S]*?\}|[^\]]+)\]', re.IGNORECASE)
    for m in list(upscale_pat.finditer(clean_reply)):
        payload = _parse_tag_payload(m.group(1))
        fid = str(payload.get("file_id") or "").strip()
        src_url = _resolve_session_image_url(
            chat, file_id=fid,
            source_url=str(payload.get("source_url") or payload.get("url") or "").strip(),
            allow_latest_fallback=(not bool(fid))
        )
        if not src_url:
            clean_reply = clean_reply.replace(m.group(0), "\n[Upscale skipped: source image not found]\n", 1)
            continue
        up_model = _pick_upscaler_model()
        if not api_key:
            clean_reply = clean_reply.replace(m.group(0), "\n[Upscaler API key unavailable]\n", 1)
            continue
        est_cr, raw_u = pricing_engine.calculate_media_charge(up_model, 1, DB, is_edit=False)
        ok_pf, err_pf = preflight_check_credit(user, up_model, min_credits=est_cr)
        if not ok_pf:
            clean_reply = clean_reply.replace(m.group(0), f"\n[Upscale skipped: {err_pf}]\n", 1)
            continue
        scale_val = payload.get("scale", 2)
        enhance_val = payload.get("enhance", True)
        enhance_cr = payload.get("enhance_creativity", 0.5)
        enhance_pr = str(payload.get("enhance_prompt") or payload.get("prompt") or "").strip()
        rep_val = payload.get("replication", 0.35)
        yield ("status", f"Upscaling image ({scale_val}x)...")
        try:
            res_uri, res_err = call_image_upscale_api(
                src_url,
                scale=scale_val,
                enhance=enhance_val,
                enhance_creativity=enhance_cr,
                enhance_prompt=enhance_pr,
                replication=rep_val,
                model_obj=up_model,
                username=user["username"],
            )
            if res_err or not res_uri:
                clean_reply = clean_reply.replace(m.group(0), f"\n[Upscale failed: {res_err}]\n", 1)
                continue
            mid, pub_url, sz_kb = save_media_file_helper(res_uri, "image")
            raw_bytes_up = b""
            try:
                fp_up = os.path.join(MEDIA_DIR, os.path.basename(clean_media_path(pub_url)))
                if os.path.exists(fp_up):
                    with open(fp_up, "rb") as f_up:
                        raw_bytes_up = f_up.read()
            except Exception:
                pass
            DB.setdefault("media", {})[mid] = {
                "id": mid, "user": user["username"], "type": "image", "mode": "assistant_upscale",
                "prompt": enhance_pr or f"Upscaled {scale_val}x", "model": up_model["name"], "aspect_ratio": "original",
                "file_path": pub_url, "size_kb": sz_kb,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            sf = attachment_store.register_session_file(
                chat, name=f"upscaled_{mid}.png", mime="image/png", kind="image",
                media_url=pub_url, raw_bytes=raw_bytes_up, media_id=mid,
                title=f"Upscaled {scale_val}x", summary=enhance_pr[:220] or f"Upscaled {scale_val}x", source="upscaler"
            )
            atomic_charge_credits(user["username"], est_cr, log_entry={
                "model": up_model["name"], "api_model_id": up_model["api_model_id"],
                "action": "assistant_upscale", "media_count": 1, "raw_usd_cost": raw_u
            })
            generated_files.append({
                "id": mid, "file_id": sf["file_id"], "type": "image",
                "mode": "upscale", "url": pub_url, "title": f"Upscaled {scale_val}x", "size_kb": sz_kb
            })
            clean_reply = clean_reply.replace(m.group(0), "", 1)
        except Exception as e:
            clean_reply = clean_reply.replace(m.group(0), f"\n[Upscale error: {sanitize_user_error(e, source='upscaler')}]\n", 1)

    # 4. Parallel Multi-Image / Singular Image generation tags: [GENERATE_IMAGE: {...}] or [[GENERATE_IMAGE: {...}]]
    img_pat = re.compile(r'`?\[{1,2}\s*GENERATE_IMAGE\s*:\s*(\{[\s\S]*?\}|[^\]]+)\s*\]{1,2}`?', re.IGNORECASE)
    img_matches = list(img_pat.finditer(clean_reply))
    image_tasks = []
    for m in img_matches:
        payload = _parse_tag_payload(m.group(1))
        aspect_ratio = str(payload.get("aspect_ratio") or "1:1").strip()
        prompts_list = payload.get("prompts")
        if isinstance(prompts_list, list) and prompts_list:
            for p_item in prompts_list:
                pt = str(p_item or "").strip()
                if pt and len(image_tasks) < max_imgs:
                    image_tasks.append((pt, aspect_ratio))
        else:
            pt = str(payload.get("prompt") or "").strip()
            try:
                cnt = max(1, min(max_imgs, int(payload.get("count") or 1)))
            except Exception:
                cnt = 1
            if pt:
                for _ in range(cnt):
                    if len(image_tasks) < max_imgs:
                        image_tasks.append((pt, aspect_ratio))
        clean_reply = clean_reply.replace(m.group(0), "", 1)

    if image_tasks:
        img_model = _pick_image_model(prefer_edit=False)
        if not img_model or not api_key:
            clean_reply += "\n[Image model or API key unavailable]"
        else:
            total_tasks = len(image_tasks)
            est_credits, _ = pricing_engine.calculate_media_charge(img_model, total_tasks, DB, is_edit=False)
            ok_pf, err_pf = preflight_check_credit(user, img_model, min_credits=est_credits)
            if not ok_pf:
                clean_reply += f"\n[Image skipped: {err_pf}]"
            else:
                yield ("status", "Generating image..." if total_tasks == 1 else f"Generating images 0/{total_tasks}...")
                succeeded_objs = []
                with ThreadPoolExecutor(max_workers=min(4, total_tasks)) as pool:
                    fut_map = {
                        pool.submit(_run_one_image, img_model, pt, ar): idx
                        for idx, (pt, ar) in enumerate(image_tasks)
                    }
                    done_cnt = 0
                    ordered = {}
                    for fut in as_completed(fut_map):
                        done_cnt += 1
                        idx = fut_map[fut]
                        if total_tasks > 1:
                            yield ("status", f"Generating images {done_cnt}/{total_tasks}...")
                        try:
                            res_obj, _ = fut.result()
                            if res_obj:
                                ordered[idx] = res_obj
                        except Exception:
                            pass
                    for idx in sorted(ordered.keys()):
                        succeeded_objs.append(ordered[idx])

                if succeeded_objs:
                    for s_idx, res_obj in enumerate(succeeded_objs):
                        DB.setdefault("media", {})[res_obj["media_id"]] = {
                            "id": res_obj["media_id"], "user": user["username"], "type": "image",
                            "mode": "assistant_auto", "prompt": res_obj["prompt"], "model": img_model["name"],
                            "aspect_ratio": res_obj["aspect_ratio"], "file_path": res_obj["public_url"],
                            "size_kb": res_obj["size_kb"], "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        }
                        sf = attachment_store.register_session_file(
                            chat, name=f"generated_{res_obj['media_id']}.png", mime="image/png", kind="image",
                            media_url=res_obj["public_url"], raw_bytes=res_obj["raw_bytes"], media_id=res_obj["media_id"],
                            title=res_obj["prompt"][:80], summary=res_obj["prompt"][:220], source="generated"
                        )
                        generated_files.append({
                            "id": res_obj["media_id"], "file_id": sf["file_id"], "type": "image",
                            "url": res_obj["public_url"], "title": sf.get("title") or res_obj["prompt"][:70], "size_kb": res_obj["size_kb"]
                        })
                    actual_cr, raw_u = pricing_engine.calculate_media_charge(img_model, len(succeeded_objs), DB, is_edit=False)
                    atomic_charge_credits(user["username"], actual_cr, log_entry={
                        "model": img_model["name"], "api_model_id": img_model["api_model_id"],
                        "action": "assistant_multi_image" if len(succeeded_objs) > 1 else "assistant_image",
                        "media_count": len(succeeded_objs), "raw_usd_cost": raw_u
                    })
                else:
                    clean_reply += "\n[Image generation failed. No credits charged.]"

    # 5. Video generation tags: [GENERATE_VIDEO: {...}]
    vid_pat = re.compile(r'\[GENERATE_VIDEO:\s*(\{[\s\S]*?\}|[^\]]+)\]', re.IGNORECASE)
    for m in list(vid_pat.finditer(clean_reply)):
        payload = _parse_tag_payload(m.group(1))
        prompt = str(payload.get("prompt") or "").strip()
        aspect_ratio = str(payload.get("aspect_ratio") or "16:9").strip()
        if not prompt:
            clean_reply = clean_reply.replace(m.group(0), "", 1)
            continue
        active_vids = [x for x in DB["models"] if x["type"] == "video" and x.get("active", True)]
        assigned_vid_id = (DB.get("settings", {}).get("assistant_video_model_id") or "").strip()
        vid_model = next((x for x in active_vids if x["id"] == assigned_vid_id), None) if assigned_vid_id else None
        if not vid_model and active_vids:
            vid_model = active_vids[0]
        if not vid_model or not api_key:
            clean_reply = clean_reply.replace(m.group(0), "\n[Video model or API key unavailable]\n", 1)
            continue
        est_cr, raw_u = pricing_engine.calculate_media_charge(vid_model, 1, DB, is_edit=False)
        ok_pf, err_pf = preflight_check_credit(user, vid_model, min_credits=est_cr)
        if not ok_pf:
            clean_reply = clean_reply.replace(m.group(0), f"\n[Video skipped: {err_pf}]\n", 1)
            continue
        vid_chk = _run_safety_check(
            user,
            surface="media_video",
            stage="media_input",
            text=prompt,
        )
        if not vid_chk.get("allowed", True):
            clean_reply = clean_reply.replace(m.group(0), f"\n[Video blocked: {vid_chk.get('user_message') or 'Safety policy violation.'}]\n", 1)
            continue
        yield ("status", "Generating video...")
        try:
            endpoint = vid_model.get("endpoint_override") or DB["settings"].get("video_endpoint", "https://api.venice.ai/api/v1/video/queue")
            data_url, api_err = smart_generate_video(endpoint, headers, vid_model["api_model_id"], prompt, "", aspect_ratio)
            if api_err or not data_url:
                clean_reply = clean_reply.replace(m.group(0), f"\n[Video generation failed: {api_err}]\n", 1)
                continue
            media_id, public_url, size_kb = save_media_file_helper(data_url, "video")
            DB.setdefault("media", {})[media_id] = {
                "id": media_id, "user": user["username"], "type": "video", "mode": "assistant_auto",
                "prompt": prompt, "model": vid_model["name"], "aspect_ratio": aspect_ratio,
                "file_path": public_url, "size_kb": size_kb,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            atomic_charge_credits(user["username"], est_cr, log_entry={
                "model": vid_model["name"], "api_model_id": vid_model["api_model_id"],
                "action": "assistant_video", "media_count": 1, "raw_usd_cost": raw_u
            })
            generated_files.append({"id": media_id, "type": "video", "url": public_url, "title": prompt[:70], "size_kb": size_kb})
            clean_reply = clean_reply.replace(m.group(0), "", 1)
        except Exception as e:
            clean_reply = clean_reply.replace(m.group(0), f"\n[Video generation error: {sanitize_user_error(e)}]\n", 1)

    # 6. Attach remote web images OR re-attach stored session images ([SHOW_FILE: file_id | caption])
    show_file_matches = list(_iter_tool_tag_matches(clean_reply, ("SHOW_FILE",)))
    for full_tag, _, raw_inner in show_file_matches:
        sf_ref = ""
        sf_cap = ""
        if raw_inner.startswith("{"):
            pl_sf = _parse_tag_payload(raw_inner)
            sf_ref = str(pl_sf.get("file_id") or pl_sf.get("ref") or pl_sf.get("id") or "").strip()
            sf_cap = str(pl_sf.get("caption") or pl_sf.get("title") or "").strip()
        else:
            p_sf = raw_inner.split("|", 1)
            sf_ref = p_sf[0].strip().strip('"').strip("'")
            sf_cap = p_sf[1].strip().strip('"').strip("'") if len(p_sf) > 1 else ""
        rec_sf = attachment_store.resolve_session_file(chat, sf_ref, kind="image") if sf_ref else None
        if rec_sf and rec_sf.get("media_url"):
            generated_files.append({
                "id": rec_sf.get("media_id") or rec_sf["file_id"],
                "file_id": rec_sf["file_id"],
                "type": "image",
                "url": rec_sf["media_url"],
                "title": (sf_cap or rec_sf.get("title") or rec_sf.get("name") or "Session Image")[:80],
                "size_kb": rec_sf.get("size_kb", 0)
            })
        clean_reply = clean_reply.replace(full_tag, "", 1)

    attach_matches = list(_iter_tool_tag_matches(clean_reply, ("ATTACH_IMAGE", "FETCH_IMAGE", "SEND_IMAGE", "SHOW_IMAGE")))
    md_img_pat = re.compile(r'!\[([^\]]*)\]\((https?://(?:[^\s()]+|\([^\s()]*\))+)(?:\s+"[^"]*")?\)', re.IGNORECASE)
    md_img_matches = list(md_img_pat.finditer(clean_reply))
    direct_img_pat = re.compile(r'(https?://[^\s<>"\'\)\]]+?\.(?:jpg|jpeg|png|webp|gif)(?:\?[^\s<>"\'\)\]]*)?)', re.IGNORECASE)
    direct_img_matches = list(direct_img_pat.finditer(clean_reply))
    discovered_list = [_clean_extracted_url(u) for u in (discovered_image_urls or []) if _clean_extracted_url(u)]
    has_ai_image = any(g.get("type") == "image" for g in generated_files)

    if attach_matches or md_img_matches or direct_img_matches or discovered_list:
        fetched_count = 0
        seen_urls = set()
        max_web_attach = max(4, int(max_imgs or 4))
        failed_attaches = []
        _prefetch_errors = {}

        def _attach_one_remote(img_url, cap):
            nonlocal fetched_count
            if fetched_count >= max_web_attach:
                return False, "Limit reached."
            clean_u = _clean_extracted_url(img_url)
            if not clean_u.lower().startswith(("http://", "https://")) or clean_u in seen_urls:
                return False, "Duplicate or invalid URL."
            seen_urls.add(clean_u)
            cached_hit = image_cache.get(clean_u) if isinstance(image_cache, dict) else None
            if cached_hit and len(cached_hit) == 3 and cached_hit[0] and cached_hit[2]:
                w_bytes, w_mime, w_data_url = cached_hit
                w_err = None
            elif clean_u in _prefetch_errors:
                w_bytes, w_mime, w_data_url, w_err = None, None, None, _prefetch_errors[clean_u]
            else:
                w_bytes, w_mime, w_data_url, w_err = fetch_web_image_bytes(clean_u)
                if w_bytes and w_data_url and isinstance(image_cache, dict):
                    image_cache[clean_u] = (w_bytes, w_mime, w_data_url)
            if w_bytes and w_data_url:
                media_id, public_url, size_kb = save_media_file_helper(w_data_url, "image")
                title_lbl = (cap or os.path.basename(urlparse(clean_u).path) or "Web Image")[:70]
                DB.setdefault("media", {})[media_id] = {
                    "id": media_id, "user": user["username"], "type": "image",
                    "mode": "web_attach", "prompt": title_lbl, "model": "Web Fetch",
                    "file_path": public_url, "size_kb": size_kb,
                    "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                }
                sf = attachment_store.register_session_file(
                    chat, name=f"web_{media_id}.png", mime=w_mime or "image/png", kind="image",
                    media_url=public_url, raw_bytes=w_bytes, media_id=media_id,
                    title=title_lbl, source="web_attach", source_url=clean_u,
                    summary=f"Web image ({title_lbl}) from {clean_u[:100]}"
                )
                generated_files.append({
                    "id": media_id, "file_id": sf["file_id"], "type": "image",
                    "url": public_url, "title": sf.get("title") or title_lbl, "size_kb": size_kb
                })
                fetched_count += 1
                return True, ""
            err_str = w_err or "Could not fetch image."
            failed_attaches.append({"url": clean_u, "error": err_str})
            return False, err_str

        prefetch_urls = []
        for _, _, raw_inner in attach_matches:
            for u, _ in _extract_urls_from_attach_inner(raw_inner):
                cu = _clean_extracted_url(u)
                if cu.lower().startswith(("http://", "https://")) and cu not in prefetch_urls:
                    prefetch_urls.append(cu)
        for mm in md_img_matches:
            cu = _clean_extracted_url(mm.group(2) or "")
            if cu.lower().startswith(("http://", "https://")) and cu not in prefetch_urls:
                prefetch_urls.append(cu)
        for dm in direct_img_matches:
            cu = _clean_extracted_url(dm.group(1) or "")
            if cu.lower().startswith(("http://", "https://")) and cu not in prefetch_urls:
                prefetch_urls.append(cu)

        prefetch_targets = [
            u for u in prefetch_urls[: max_web_attach * 2]
            if not (isinstance(image_cache, dict) and u in image_cache)
        ]
        if len(prefetch_targets) > 1:
            yield ("status", f"{len(prefetch_targets)} görsel paralel indiriliyor...")
            with ThreadPoolExecutor(max_workers=min(4, len(prefetch_targets))) as pool:
                fut_map = {pool.submit(fetch_web_image_bytes, u): u for u in prefetch_targets}
                for fut in as_completed(fut_map):
                    u = fut_map[fut]
                    try:
                        b, m, du, err = fut.result()
                        if b and du and isinstance(image_cache, dict):
                            image_cache[u] = (b, m, du)
                        elif err:
                            _prefetch_errors[u] = err
                    except Exception as exc:
                        _prefetch_errors[u] = str(exc)

        for full_tag, _, raw_inner in attach_matches:
            items_to_fetch = _extract_urls_from_attach_inner(raw_inner)
            if not items_to_fetch:
                p_loc = raw_inner.split("|", 1)
                loc_ref = p_loc[0].strip().strip('"').strip("'")
                loc_cap = p_loc[1].strip().strip('"').strip("'") if len(p_loc) > 1 else ""
                loc_rec = attachment_store.resolve_session_file(chat, loc_ref, kind="image") if loc_ref else None
                if loc_rec and loc_rec.get("media_url"):
                    generated_files.append({
                        "id": loc_rec.get("media_id") or loc_rec["file_id"],
                        "file_id": loc_rec["file_id"],
                        "type": "image",
                        "url": loc_rec["media_url"],
                        "title": (loc_cap or loc_rec.get("title") or loc_rec.get("name") or "Session Image")[:80],
                        "size_kb": loc_rec.get("size_kb", 0)
                    })
                    clean_reply = clean_reply.replace(full_tag, "", 1)
                    continue
                failed_attaches.append({
                    "url": str(raw_inner or "")[:80],
                    "error": "Invalid ATTACH_IMAGE tag: missing direct http(s):// image URL or session file_id."
                })
                clean_reply = clean_reply.replace(full_tag, "", 1)
                continue
            failed_fallbacks = []
            for img_url, cap in items_to_fetch:
                if fetched_count >= max_web_attach:
                    break
                yield ("status", "Fetching image from URL...")
                ok_att, _ = _attach_one_remote(img_url, cap)
                if not ok_att and img_url.lower().startswith(("http://", "https://")):
                    lbl = (cap or "Image").replace("[", "").replace("]", "")
                    failed_fallbacks.append(f"![{lbl}]({img_url})")

            replacement_txt = "\n".join(failed_fallbacks) if failed_fallbacks else ""
            clean_reply = clean_reply.replace(full_tag, replacement_txt, 1)

        for mm in md_img_matches:
            if fetched_count >= max_web_attach:
                break
            cap = (mm.group(1) or "").strip()
            img_url = _clean_extracted_url(mm.group(2) or "")
            if not img_url or img_url in seen_urls:
                continue
            yield ("status", "Attaching web image...")
            ok_att, _ = _attach_one_remote(img_url, cap)
            if ok_att:
                clean_reply = clean_reply.replace(mm.group(0), "", 1)

        for dm in direct_img_matches:
            if fetched_count >= max_web_attach:
                break
            raw_dm = (dm.group(1) or "").strip()
            img_url = _clean_extracted_url(raw_dm)
            if not img_url or img_url in seen_urls:
                continue
            yield ("status", "Attaching web image...")
            ok_att, _ = _attach_one_remote(img_url, "")
            if ok_att:
                clean_reply = re.sub(rf'^[ \t]*(?:[-*]\s+)?{re.escape(raw_dm)}[ \t]*$', '', clean_reply, flags=re.MULTILINE)

        # Discovered URLs match pass (catches extensionless CDN URLs like Unsplash/Pexels/Wikimedia mentioned in reply)
        for du in discovered_list:
            if fetched_count >= max_web_attach:
                break
            if du in seen_urls or du not in clean_reply:
                continue
            yield ("status", "Attaching web image...")
            ok_att, _ = _attach_one_remote(du, "")
            if ok_att:
                clean_reply = re.sub(rf'^[ \t]*(?:[-*]\s+)?{re.escape(du)}[ \t]*$', '', clean_reply, flags=re.MULTILINE)

        # Auto-attach safety net only when blind fallback is allowed (disabled once [INSPECT_IMAGE] was used)
        if allow_blind_discovered_fallback and fetched_count == 0 and not has_ai_image and discovered_list and _user_explicitly_requested_web_photos(user_query):
            for du in discovered_list:
                if fetched_count >= min(3, max_web_attach):
                    break
                if du in seen_urls:
                    continue
                yield ("status", "Attaching web photo...")
                _attach_one_remote(du, "")

        if attach_matches or failed_attaches:
            yield ("attach_report", {"attached": fetched_count, "failed": failed_attaches})

    clean_reply = _strip_non_agent_status_tags(clean_reply)
    clean_reply = re.sub(r'\n{3,}', '\n\n', clean_reply)
    yield ("result", (clean_reply.strip(), generated_files))


def build_agent_mode_instructions(max_imgs=4, max_steps=10):
    return (
        "\n\n[DYNAMIC AUTONOMOUS AGENTIC MODE ENABLED — FULL FIRECRAWL v2 PERMISSIONS GRANTED]\n"
        f"You are operating in a dynamic multi-step autonomous agent loop (you decide how many steps are needed, up to a limit of {max_steps} steps — finish early when done, or take multiple steps for complex tasks).\n"
        "LIVE UI & SELF-MANAGEMENT TAGS (output these naturally during intermediate steps so the user can follow your progress):\n"
        "1. ONE-SENTENCE THOUGHT HEADLINE (REQUIRED on each step): `[HEADLINE: 1 concise sentence in the user's language summarizing what you are thinking/doing right now]`\n"
        "2. DYNAMIC GOAL CHECKLIST (`[GOALS: ...]`): Manage your sub-goals live! Add goals, mark them `active`, tick completed ones `done`, cross out failed ones `failed`, or delete obsolete ones `remove`:\n"
        "   `[GOALS: [{\"id\":\"g1\",\"text\":\"Kaynakları araştır\",\"status\":\"done\"}, {\"id\":\"g2\",\"text\":\"Görseli ekle\",\"status\":\"active\"}, {\"id\":\"g3\",\"text\":\"Gereksiz adım\",\"status\":\"remove\"}]]`\n"
        "3. REASONING & SELF-ERROR REPORTS: Think inside `[THOUGHT]...[/THOUGHT]`. Whenever a tool fails, returns empty data, or you spot a mistake in your own output, emit `[ERROR_REPORT: short explanation of the issue and your fix]` or `[REPORT: brief note]` and retry.\n"
        "4. AUTONOMOUS TOOLS — FULL FIRECRAWL & MEDIA SUITE (results return in `[OBSERVATION]` — NEVER emit `[FINAL_ANSWER]` on the same step as a search/map/crawl/scrape/extract/read tool!):\n"
        "   - Search Real Photos / Images (Firecrawl Images + concurrent image engines): `[IMAGE_SEARCH: concise search query]` (or `[FIRECRAWL_IMAGES: query]`)\n"
        "   - Firecrawl Live Search (Web, Images & News + time filter): `[WEB_SEARCH: concise search query]` or JSON `[FIRECRAWL_SEARCH: {\"query\": \"...\", \"sources\": [\"web\", \"images\", \"news\"], \"limit\": 8, \"tbs\": \"qdr:w\"}]`\n"
        "   - Firecrawl Site Map (discover ALL URLs/subpages/galleries/docs on a site BEFORE guessing): `[FIRECRAWL_MAP: https://site-url]` or JSON `[FIRECRAWL_MAP: {\"url\": \"https://...\", \"search\": \"keyword\", \"limit\": 40, \"includeSubdomains\": false}]`\n"
        "   - Firecrawl Multi-Page Deep Crawl (collect Markdown, links & images across up to 10 subpages in one step): `[FIRECRAWL_CRAWL: https://site-url]` or JSON `[FIRECRAWL_CRAWL: {\"url\": \"https://...\", \"limit\": 6, \"maxDiscoveryDepth\": 2, \"includePaths\": [\"/docs/.*\"]}]`\n"
        "   - Firecrawl Deep Web Scrape & Browser Actions (JS-rendered Markdown, page links, media URLs, optional scroll/click actions & screenshot): `[FIRECRAWL_SCRAPE: https://full-url]` or JSON `[FIRECRAWL_SCRAPE: {\"url\": \"https://...\", \"onlyMainContent\": false, \"waitFor\": 3000, \"mobile\": false, \"screenshot\": false, \"actions\": [{\"type\": \"scroll\", \"direction\": \"down\"}]}]`\n"
        "   - Firecrawl AI Structured Extract (structured JSON tables/prices/specs/lists across 1–5 URLs): `[FIRECRAWL_EXTRACT: {\"urls\": [\"https://...\"], \"prompt\": \"Extract structured items, prices, specs, and media URLs\"}]`\n"
        "   - Lightweight Web/JSON Fetch: `[FETCH_URL: https://full-url]`\n"
        "   - Attach Remote Web Image by URL directly as Chat Attachment: `[ATTACH_IMAGE: https://exact-url | Clear Descriptive Title]`\n"
        "   - Visually Inspect / Compare Web Image WITHOUT attaching it to chat: `[INSPECT_IMAGE: https://exact-url]`\n"
        "   - Search / Browse All Chat Session Files & Images by Title/Index: `[SEARCH_FILES: keyword]`, `[LIST_FILES: 1-30]` (or `[LIST_FILES: first 15]` / `images`)\n"
        "   - Assign/Update Clear Descriptive Title on Unnamed/Inspected Image or File: `[LABEL_FILE: file_id | Clear Title]`\n"
        "   - Inspect/Re-analyze Earlier Session File(s) or Image(s): `[READ_FILE: file_id1, file_id2]` (or `Img #N`)\n"
        "   - Re-send an Earlier Session Image directly in Chat: `[SHOW_FILE: file_id | Caption]`\n"
        "   - Open Archived Research/Analysis Memory (only when needed): `[READ_MEMORY: mem_id]`\n"
        f"   - Media & Rich PDF Tools (when Auto Media is enabled, max {max_imgs} images, max 2 PDFs): `[GENERATE_IMAGE: ...]`, `[EDIT_IMAGE: ...]`, `[GENERATE_VIDEO: ...]`, `[[GENERATE_PDF: Title]]...[[EMBED_FILE: file_id | caption]]...[[EMBED_URL: https://... | caption]]...[[/GENERATE_PDF]]`.\n"
        "5. ANCHOR-FIRST VISUAL VERIFICATION, FIRECRAWL ORCHESTRATION & EXACT HISTORY PICKING RULE:\n"
        "   - When exploring a whole domain/site/catalog/docs/gallery: call `[FIRECRAWL_MAP: ...]` first to map exact URLs, then `[FIRECRAWL_SCRAPE: ...]` / `[FIRECRAWL_CRAWL: ...]` / `[FIRECRAWL_EXTRACT: ...]` on the best targets.\n"
        "   - When finding/comparing photos of a specific person/account/handle, product/model/variant, vehicle, character, artwork, or place: set explicit `[GOALS: ...]` steps to (a) establish a baseline visual anchor (`[READ_FILE: file_id]` or profile/canonical `[WEB_SEARCH]`/`[FIRECRAWL_SCRAPE]` + `[INSPECT_IMAGE]`), and (b) visually inspect top candidate URLs via `[INSPECT_IMAGE: https://exact-url]` against that anchor BEFORE emitting `[ATTACH_IMAGE: ...]`. When the user requests earliest/first/numbered images from earlier in chat (e.g. 'baştaki görsellerden PDF yap'), ALWAYS use the exact chronological `Img #1, Img #2, ...` `file_id`s (check via `[LIST_FILES: first 15]` or `[SEARCH_FILES: ...]` if hidden) — NEVER substitute recent images!\n"
        "6. FINAL DELIVERY: Once your tools finish and results are verified, mark remaining goals `done` via `[GOALS: ...]`, include ONLY visually verified `[ATTACH_IMAGE: https://exact-url | Short Caption]` (or `[SHOW_FILE: file_id | Caption]`) items inside `[FINAL_ANSWER]...[/FINAL_ANSWER]` (with NO `[THOUGHT]`, `[HEADLINE]`, `[GOALS]`, or search/crawl tags inside `[FINAL_ANSWER]`, and ALWAYS include `https://` on all URLs)."
    )


def _clean_agent_final_text(text):
    if not text:
        return ""
    m = re.search(r'\[FINAL_ANSWER\]([\s\S]*?)\[/FINAL_ANSWER\]', text, re.IGNORECASE)
    out = m.group(1) if m else text
    out = re.sub(r'\[THOUGHT\][\s\S]*?\[/THOUGHT\]', '', out, flags=re.IGNORECASE)
    out = re.sub(r'\[/?FINAL_ANSWER\]', '', out, flags=re.IGNORECASE)
    for full_tag, _, _ in list(_iter_tool_tag_matches(out, (
        "STATUS", "HEADLINE", "ERROR_REPORT", "REPORT",
        "IMAGE_SEARCH", "SEARCH_IMAGES", "FIND_IMAGES", "FIRECRAWL_IMAGES",
        "WEB_SEARCH", "FIRECRAWL_SEARCH", "SEARCH_WEB",
        "WEB_SCRAPE", "FETCH_URL", "FIRECRAWL_SCRAPE", "FIRECRAWL_MAP", "FIRECRAWL_CRAWL", "FIRECRAWL_EXTRACT", "FIRECRAWL",
        "INSPECT_IMAGE", "VIEW_IMAGE", "ANALYZE_IMAGE",
        "READ_FILE", "READ_MEMORY",
        "SEARCH_FILES", "FIND_FILES", "LIST_FILES",
        "LABEL_FILE", "TAG_FILE", "TITLE_FILE", "RENAME_FILE", "SHOW_FILE"
    ))):
        out = out.replace(full_tag, "")
    out = re.sub(r'\[GOALS:\s*\[[\s\S]*?\]\s*\]', '', out, flags=re.IGNORECASE)
    out = re.sub(r'\[\s*Assistant\s+Generated/Attached\s+Media\s*:[^\]]*\]', '', out, flags=re.IGNORECASE)
    out = re.sub(r'\(Delivered in this turn:[^\n\)]*\)', '', out, flags=re.IGNORECASE)
    out = local_fs_tools.strip_local_fs_and_relay_tags(out)
    out = re.sub(r'\n{3,}', '\n\n', out)
    return sanitize_model_leak(out).strip()


def _extract_and_strip_ask_user_tags(text):
    """Parse `[ASK_USER: {...}]` interactive question cards and remove raw tags from visible text."""
    if not text:
        return "", []
    out = str(text)
    cards = []
    to_remove = []
    for full_tag, _, inner in list(_iter_tool_tag_matches(out, ("ASK_USER",))):
        to_remove.append(full_tag)
        pl = _parse_tag_payload(inner) if inner.strip().startswith("{") else {}
        qs = pl.get("questions") if isinstance(pl.get("questions"), list) else []
        if not qs and inner.strip():
            # Plain text fallback -> single free-text question
            qs = [{"id": "q1", "label": inner.strip(), "type": "text", "placeholder": "Yanıtınızı yazın..."}]
        norm_qs = []
        for idx, q in enumerate(qs[:8]):
            if not isinstance(q, dict):
                continue
            qtype = str(q.get("type") or "single").strip().lower()
            if qtype not in ("single", "multi", "text"):
                qtype = "single"
            opts = [str(o) for o in (q.get("options") or []) if o] if isinstance(q.get("options"), list) else []
            if qtype in ("single", "multi") and not opts:
                qtype = "text"
            norm_qs.append({
                "id": str(q.get("id") or f"q_{idx + 1}"),
                "label": str(q.get("label") or q.get("question") or f"Soru {idx + 1}"),
                "type": qtype,
                "options": opts[:12],
                "allow_custom": bool(q.get("allow_custom", qtype != "text")),
                "placeholder": str(q.get("placeholder") or "Özel yanıt yazın..."),
            })
        if norm_qs:
            cards.append({
                "id": str(pl.get("id") or ("qc_" + uuid.uuid4().hex[:6])),
                "title": str(pl.get("title") or "Bilgi / Seçim İstegi"),
                "mode": str(pl.get("mode") or "continue"),
                "answered": False,
                "questions": norm_qs,
            })
    for ft in to_remove:
        out = out.replace(ft, "")
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out, cards


def _extract_and_apply_assistant_memory_tags(user, text):
    """Parse `[REMEMBER: ...]` / `[REPLACE_MEMORY: ...]` tags, update user's 1K personal memory if enabled, and return (clean_text, warning_msg)."""
    if not text:
        return "", ""
    out = str(text)
    remembers = []
    replacements = []
    to_remove = []
    for full_tag, tag_name, inner in list(_iter_tool_tag_matches(out, ("REMEMBER", "REPLACE_MEMORY"))):
        to_remove.append(full_tag)
        val = str(inner or "").strip()
        if not val:
            continue
        if str(tag_name).upper() == "REPLACE_MEMORY":
            replacements.append(val)
        else:
            remembers.append(val)
    for ft in to_remove:
        out = out.replace(ft, "")

    warning = ""
    if isinstance(user, dict) and (remembers or replacements):
        mem = user.get("assistant_memory")
        if isinstance(mem, dict) and mem.get("enabled"):
            max_c = int(mem.get("max_chars", 1000) or 1000)
            cur = str(mem.get("content") or "").strip()
            if replacements:
                cur = replacements[-1][:max_c]
            for item in remembers:
                if item.lower() in cur.lower():
                    continue
                candidate = (cur + ("\n" if cur else "") + "- " + item).strip()
                if len(candidate) > max_c:
                    warning = f"Kişisel hafıza kapasitesi ({max_c}/{max_c} karakter) doldu! Yeni bilgi eklenemedi; Ayarlar'dan eski bilgileri düzenleyebilirsiniz."
                    break
                cur = candidate
            mem["content"] = cur[:max_c]
            if not warning and len(mem["content"]) >= max_c:
                warning = f"Kişisel hafıza kapasitesi ({max_c}/{max_c} karakter) doldu! Ayarlar'dan düzenleyebilirsiniz."
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out, warning


def _strip_non_agent_status_tags(text):
    if not text:
        return ""
    out = str(text)
    for full_tag, _, _ in list(_iter_tool_tag_matches(out, (
        "STATUS", "HEADLINE", "ERROR_REPORT", "REPORT",
        "SEARCH_FILES", "FIND_FILES", "LIST_FILES",
        "LABEL_FILE", "TAG_FILE", "TITLE_FILE", "RENAME_FILE", "SHOW_FILE",
        "IDENTITY_SEARCH", "TTS_SPEAK", "GENERATE_MUSIC", "GENERATE_SFX", "TRANSCRIBE_AUDIO"
    ))):
        out = out.replace(full_tag, "")
    out = re.sub(r'\[\s*Assistant\s+Generated/Attached\s+Media\s*:[^\]]*\]', '', out, flags=re.IGNORECASE)
    out = re.sub(r'\(Delivered in this turn:[^\n\)]*\)', '', out, flags=re.IGNORECASE)
    out = local_fs_tools.strip_local_fs_and_relay_tags(out)
    out = re.sub(r'\n{3,}', '\n\n', out)
    return sanitize_model_leak(out).strip()


def _detect_hallucinated_media_attachment(
    reply, session_by_id=None, had_discovery_in_turn=False,
    discovered_image_urls=None, user_query="", had_media_files=False
):
    if not reply or had_media_files:
        return None
    if list(_iter_tool_tag_matches(reply, (
        "ATTACH_IMAGE", "FETCH_IMAGE", "SEND_IMAGE", "SHOW_IMAGE", "SHOW_FILE",
        "GENERATE_IMAGE", "GENERATE_VIDEO", "GENERATE_PDF", "EDIT_IMAGE", "UPSCALE_IMAGE",
        "IMAGE_SEARCH", "SEARCH_IMAGES", "FIND_IMAGES", "FIRECRAWL_IMAGES",
        "WEB_SEARCH", "FIRECRAWL_SEARCH", "SEARCH_WEB",
        "FIRECRAWL_SCRAPE", "FIRECRAWL_MAP", "FIRECRAWL_CRAWL", "FIRECRAWL_EXTRACT", "FIRECRAWL", "WEB_SCRAPE", "FETCH_URL",
        "INSPECT_IMAGE", "VIEW_IMAGE", "ANALYZE_IMAGE", "READ_FILE",
        "SEARCH_FILES", "FIND_FILES", "LIST_FILES",
        "LABEL_FILE", "TAG_FILE", "TITLE_FILE", "RENAME_FILE",
        "FETCH_MEDIA", "DOWNLOAD_FILE", "RELAY_MEDIA", "ATTACH_VIDEO", "ATTACH_FILE",
        "FS_WRITE", "FS_PATCH", "FS_SEARCH", "FS_READ", "FS_LIST", "FS_MKDIR", "FS_DELETE"
    ))):
        return None
    if re.search(r'!\[[^\]]*\]\(https?://[^)]+\)|https?://[^\s<>"\'\)\]]+?\.(?:jpg|jpeg|png|webp|gif)(?:\?[^\s<>"\'\)\]]*)?', reply, re.IGNORECASE):
        return None

    if re.search(r'\[\s*Assistant\s+Generated/Attached\s+Media\s*:', reply, re.IGNORECASE):
        return "Model wrote fake '[Assistant Generated/Attached Media: ...]' text instead of emitting real [ATTACH_IMAGE: https://...] tags."

    no_code = re.sub(r'```[\s\S]*?```', '', reply)
    known_ids = session_by_id if isinstance(session_by_id, dict) else {}
    mentioned_fids = re.findall(r'\b(file_[a-f0-9]{6,12})\b', no_code, re.IGNORECASE)
    fake_fids = []
    for fid in mentioned_fids:
        if fid not in known_ids and fid.lower() not in known_ids:
            if fid not in fake_fids:
                fake_fids.append(fid)
    if fake_fids:
        return f"Model fabricated nonexistent session file_id(s): {', '.join(fake_fids[:4])} instead of emitting [ATTACH_IMAGE: https://...]."

    if had_discovery_in_turn or bool(discovered_image_urls) or _user_explicitly_requested_web_photos(user_query):
        if re.search(
            r'(?:grinding|fetching|scraping|pulling|loading|çekiyorum|tarıyorum|getiriyorum|arıyorum)[^.!?\n]{0,60}:\s*$',
            no_code.strip(), re.IGNORECASE
        ):
            return "Model ended with a pending promise ('...: ') without emitting any tool or [ATTACH_IMAGE: ...] tag."
        claim_patterns = (
            r"\bhere(?:'s| is| are)\s+(?:her|his|their|the)\s+(?:first\s+)?(?:dump|batch|photos?|images?|pics?)\b",
            r"\ball\s+face-?checked\b",
            r"(?:görselleri|fotoğrafları)\s+(?:ekledim|attım|gönderdim)",
            r"\bişte\s+(?:doğrulanmış\s+)?(?:fotoğraflar|görseller)[^.\n]{0,30}:",
        )
        for pat in claim_patterns:
            if re.search(pat, no_code, re.IGNORECASE):
                return "Model claimed photos were delivered/checked without attaching any real image or emitting [ATTACH_IMAGE: https://...]."

    return None


def _detect_stalled_media_promise(reply, user_query="", chat=None, auto_media=False, had_media_files=False):
    """Detect when auto_media is ON and the model stalled with 'Running it now.' or didn't emit EDIT_IMAGE/GENERATE_IMAGE despite user push."""
    if not auto_media or not reply or had_media_files:
        return None
    rp_up = reply.upper()
    if any(tag in rp_up for tag in ("GENERATE_IMAGE", "GENERATE_VIDEO", "GENERATE_PDF", "EDIT_IMAGE", "UPSCALE_IMAGE", "ATTACH_IMAGE")):
        return None

    no_code = re.sub(r'```[\s\S]*?```', '', reply).strip()
    if re.search(
        r"\b(?:running it now|doing it now|starting (?:it|the edit|generation)|editing (?:it )?now|generating (?:it )?(?:now|a fresh)|"
        r"executing now|on it now|applying (?:the )?edit|let me run (?:it|that)|working on (?:it|that) now|"
        r"hemen çalıştırıyorum|şimdi çalıştırıyorum|düzenliyorum|oluşturuyorum)\b",
        no_code, re.IGNORECASE
    ):
        return "Model claimed it is running/generating/editing now without emitting a literal [EDIT_IMAGE: ...], [GENERATE_IMAGE: ...], or [UPSCALE_IMAGE: ...] tag."

    ut_l = (user_query or "").strip().lower()
    if re.search(r"\b(?:run it|do it|ur not running|you(?:'re| are) not running|not running it|you didn'?t run|just run|execute it|çalıştır|calistir|yapmadın|yapmadin)\b", ut_l):
        hist_txt = ""
        if isinstance(chat, dict):
            hist_txt = "\n".join(str(m.get("content") or "") for m in (chat.get("messages") or [])[-6:-1] if isinstance(m, dict)).lower()
        if any(k in hist_txt for k in ("img2img", "edit", "generate", "running it now", "want me to run", "repaint", "upscale", "image")):
            return "User pushed to run the pending image generation/edit ('" + ut_l[:60] + "'), but model still omitted the literal [EDIT_IMAGE: ...] or [GENERATE_IMAGE: ...] tag."

    return None


def _extract_first_sentence(txt, max_len=115):
    clean = re.sub(r'\s+', ' ', (txt or "").strip())
    if not clean:
        return ""
    parts = re.split(r'(?<=[.!?])\s+', clean, maxsplit=1)
    first = parts[0].strip()
    if len(first) > max_len:
        return first[:max_len - 1].rstrip() + "…"
    return first


def _apply_goal_updates(goals_list, raw_json_str):
    try:
        items = json.loads(raw_json_str)
        if not isinstance(items, list):
            return goals_list
    except Exception:
        return goals_list

    by_id = {g["id"]: g for g in goals_list if isinstance(g, dict) and g.get("id")}
    for item in items:
        if not isinstance(item, dict):
            continue
        gid = str(item.get("id") or "").strip() or ("g_" + uuid.uuid4().hex[:5])
        status = str(item.get("status") or "pending").strip().lower()
        text = str(item.get("text") or "").strip()
        if status in ("remove", "delete", "deleted", "drop"):
            goals_list = [g for g in goals_list if g.get("id") != gid]
            by_id.pop(gid, None)
            continue
        if status not in ("pending", "active", "done", "failed"):
            status = "pending"
        if gid in by_id:
            if text:
                by_id[gid]["text"] = text[:140]
            by_id[gid]["status"] = status
        elif text:
            rec = {"id": gid, "text": text[:140], "status": status}
            goals_list.append(rec)
            by_id[gid] = rec
    return goals_list[-12:]


def run_assistant_agent_loop(
    user, chat, prompt_msgs, model_obj,
    temperature=None, max_tokens=None, venice_override=None,
    auto_media=False, image_detail="auto", user_query_text="",
    app_mode=False, local_fs_state=None
):
    """
    Dynamic Autonomous Agentic Loop:
    - Model decides number of steps up to Admin-configured agent_max_steps
    - Emits 1-sentence thought headlines, live dynamic checklist goals (add/tick/cross/remove),
      error self-reports, and detailed live trace state for collapsible UI curtain
    - Automatic refusal/censorship check (Admin-configured judge model) & ordered uncensored fallback chain
    - Automatic gemma-4-uncensored vision fallback
    Yields: ("agent_state", dict) | ("status", str) | ("result", (final_reply, generated_files, total_in, total_out, used_model, agent_state))
    """
    cfg = pricing_engine.get_pricing_config(DB)
    max_imgs = int(cfg.get("max_images_per_turn", 4) or 4)
    max_steps = int(cfg.get("agent_max_steps", 10) or 10)

    attachment_store.ensure_session_files_synced(chat)
    agent_msgs = list(prompt_msgs)
    base_agent_len = len(agent_msgs)
    if agent_msgs and agent_msgs[0].get("role") == "system":
        agent_msgs[0] = {
            "role": "system",
            "content": agent_msgs[0]["content"] + build_agent_mode_instructions(max_imgs=max_imgs, max_steps=max_steps)
        }

    total_in = 0
    total_out = 0
    used_model = model_obj
    generated_files_all = []
    discovered_image_urls = []
    discovered_seen = set()
    image_cache = {}
    inspected_any = False
    had_discovery_in_turn = False
    hallucination_retries_ag = 0
    media_gen_calls = 0
    pdf_gen_calls = 0
    final_reply = ""
    last_step_reply = ""

    def _remember_discovered_imgs(urls):
        for u in (urls or []):
            cu = _clean_extracted_url(u)
            if _is_likely_content_image_url(cu) and cu not in discovered_seen:
                discovered_seen.add(cu)
                discovered_image_urls.append(cu)

    state = {
        "active": True,
        "step": 0,
        "max_steps": max_steps,
        "headline": "Görev analiz ediliyor...",
        "goals": [],
        "logs": []
    }

    def _emit_state():
        return ("agent_state", json.loads(json.dumps(state, ensure_ascii=False)))

    def _push_log(step_num, kind, headline, detail=""):
        state["logs"].append({
            "step": step_num,
            "type": kind,
            "headline": str(headline or "")[:160],
            "detail": sanitize_user_error(str(detail or ""))[:600] if kind == "error" else str(detail or "")[:600]
        })
        if len(state["logs"]) > 40:
            state["logs"] = state["logs"][-40:]

    u_txt_ref = user_query_text or ""
    if not u_txt_ref:
        for m in reversed(prompt_msgs or []):
            if m.get("role") == "user":
                c = m.get("content")
                u_txt_ref = c if isinstance(c, str) else str(c)
                break

    for step in range(1, max_steps + 1):
        state["step"] = step
        state["headline"] = "Adım planlanıyor ve analiz ediliyor..." if step == 1 else state.get("headline") or "Sonraki adım değerlendiriliyor..."
        yield _emit_state()

        step_max_tokens = max(int(max_tokens or 2048), 2048)
        agent_msgs = _compact_tool_loop_messages(agent_msgs, base_agent_len)
        raw_reply, usage, step_model = _call_llm_with_vision_fallback(
            agent_msgs, used_model,
            temperature=temperature,
            max_tokens=step_max_tokens,
            venice_params_override=venice_override
        )
        used_model = step_model or used_model
        total_in += int(usage.get("prompt_tokens") or pricing_engine.estimate_tokens(agent_msgs))
        total_out += int(usage.get("completion_tokens") or pricing_engine.estimate_tokens(raw_reply))

        step_reply = sanitize_model_leak(strip_thinking_tags(raw_reply)).strip()

        # Check for censorship/refusal and trigger Admin-ordered uncensored fallback models if detected
        if _judge_is_refusal(u_txt_ref, step_reply):
            fb_models = _get_ordered_uncensored_fallback_models(exclude_model_obj=used_model)
            if fb_models:
                state["headline"] = "Filtre tespit edildi, filtresiz yedek modele geçiliyor..."
                _push_log(step, "fallback", "Filtre / reddetme tespit edildi", f"'{used_model.get('name', 'Model')}' yanıtı reddetti. Sıralı filtresiz yedek modeller deneniyor...")
                yield _emit_state()
                fb_reply, fb_usage, fb_model = _run_uncensored_fallback_chain(
                    agent_msgs, used_model, u_txt_ref,
                    temperature=temperature, max_tokens=step_max_tokens,
                    venice_params_override=venice_override
                )
                if fb_reply and fb_model:
                    step_reply = fb_reply
                    used_model = fb_model
                    total_in += int((fb_usage or {}).get("prompt_tokens") or 0)
                    total_out += int((fb_usage or {}).get("completion_tokens") or 0)
                    _push_log(step, "fallback", f"Yedek model devreye alındı: {fb_model.get('name', 'Model')}", "Filtresiz yanıt üretildi ve ajana devam ediliyor.")
                    yield _emit_state()

        last_step_reply = step_reply

        # Parse live [HEADLINE], [GOALS], [THOUGHT], [ERROR_REPORT], [REPORT]
        hl_matches = re.findall(r'\[HEADLINE:\s*([^\]]+)\]', step_reply, re.IGNORECASE)
        thought_blocks = re.findall(r'\[THOUGHT\]([\s\S]*?)\[/THOUGHT\]', step_reply, re.IGNORECASE)
        if hl_matches:
            state["headline"] = _extract_first_sentence(hl_matches[-1], max_len=125)
        elif thought_blocks:
            state["headline"] = _extract_first_sentence(thought_blocks[-1], max_len=125)

        if thought_blocks:
            _push_log(step, "thought", state["headline"], thought_blocks[-1].strip()[:500])

        for gm in re.finditer(r'\[GOALS:\s*(\[[\s\S]*?\])\s*\]', step_reply, re.IGNORECASE):
            state["goals"] = _apply_goal_updates(state["goals"], gm.group(1))

        for er in re.findall(r'\[ERROR_REPORT:\s*([^\]]+)\]', step_reply, re.IGNORECASE):
            _push_log(step, "error", "Hata Tespiti & Düzeltme", er.strip())

        for rp in re.findall(r'\[REPORT:\s*([^\]]+)\]', step_reply, re.IGNORECASE):
            _push_log(step, "report", "Durum Raporu", rp.strip())

        yield _emit_state()

        # Check explicit [FINAL_ANSWER] or tolerant autonomous tool triggers
        has_final_tag = bool(re.search(r'\[FINAL_ANSWER\]', step_reply, re.IGNORECASE))
        tags = _extract_tool_tags(step_reply)
        label_obs = []
        if tags.get("label_files"):
            label_obs, label_cnt = _apply_label_file_tags(chat, tags["label_files"])
            if label_cnt:
                _push_log(step, "tool", f"{label_cnt} dosya/görsel başlığı kaydedildi")
        lfs_parsed = (
            local_fs_tools.extract_local_fs_and_relay_tags(step_reply)
            if (app_mode and local_fs_state is not None)
            else {}
        )
        has_lfs_code = local_fs_tools.has_fs_code_tags(lfs_parsed)
        lfs_fetch_medias = (lfs_parsed.get("fetch_medias") or []) if isinstance(lfs_parsed, dict) else []
        image_searches = tags["image_searches"]
        firecrawl_urls = tags["firecrawl_urls"]
        firecrawl_maps = tags.get("firecrawl_maps", [])
        firecrawl_crawls = tags.get("firecrawl_crawls", [])
        firecrawl_extracts = tags.get("firecrawl_extracts", [])
        web_searches = tags["web_searches"]
        web_scrapes = tags["fetch_urls"]
        inspect_images = tags["inspect_images"]
        read_files = tags["read_files"]
        read_memories = tags["read_memories"]
        search_files = tags.get("search_files", [])
        list_files = tags.get("list_files", [])
        has_discovery_tools = bool(
            image_searches or firecrawl_urls or firecrawl_maps or firecrawl_crawls or firecrawl_extracts
            or web_searches or web_scrapes or inspect_images
            or read_files or read_memories or search_files or list_files or has_lfs_code
        )
        has_web_img_tag = _reply_needs_web_image_processing(
            step_reply, discovered_image_urls if has_final_tag else None, u_txt_ref,
            allow_blind_discovered_fallback=(not inspected_any)
        )
        has_media_tag = has_web_img_tag or bool(lfs_fetch_medias) or any(
            tag in step_reply.upper() for tag in ("GENERATE_IMAGE", "GENERATE_VIDEO", "GENERATE_PDF", "EDIT_IMAGE", "UPSCALE_IMAGE")
        )

        if (has_final_tag and not has_discovery_tools) or (not has_discovery_tools and not has_media_tag) or step == max_steps:
            candidate_raw = step_reply
            cand_lfs = local_fs_tools.extract_local_fs_and_relay_tags(candidate_raw) if (app_mode and local_fs_state is not None) else {}
            cand_fms = (cand_lfs.get("fetch_medias") or []) if isinstance(cand_lfs, dict) else []
            if app_mode and local_fs_state is not None and cand_fms:
                for mu, mtitle in cand_fms[:4]:
                    state["headline"] = f"Medya cihaz belleğine yönlendiriliyor: {mu[:45]}..."
                    yield _emit_state()
                    rmeta, rerr = local_fs_tools.probe_remote_media_meta(
                        mu, suggested_title=mtitle,
                        requests_mod=requests, safe_url_fn=_is_safe_public_url,
                        referer_fn=_resolve_image_referer
                    )
                    if rmeta:
                        local_fs_state.setdefault("relay_files", []).append(rmeta)
                        yield ("local_relay_file", rmeta)
                        _push_log(step, "tool", f"RAM yönlendirme: {rmeta.get('filename')}", mu)
                    else:
                        _push_log(step, "error", "Uzak dosya/medya alınamadı", f"{mu} ({rerr or ''})")
            candidate = _clean_agent_final_text(candidate_raw)
            cand_up = candidate.upper()
            cand_has_web_img = _reply_needs_web_image_processing(
                candidate, discovered_image_urls, u_txt_ref,
                allow_blind_discovered_fallback=(not inspected_any)
            )
            cand_has_auto_media = any(tag in cand_up for tag in ("GENERATE_IMAGE", "GENERATE_VIDEO", "GENERATE_PDF", "EDIT_IMAGE", "UPSCALE_IMAGE"))
            if cand_has_web_img or (auto_media and cand_has_auto_media):
                state["headline"] = "Medya ve PDF çıktıları hazırlanıyor..."
                yield _emit_state()
                for kind, payload in process_assistant_auto_media(
                    user, chat, candidate,
                    discovered_image_urls=discovered_image_urls,
                    user_query=u_txt_ref,
                    image_cache=image_cache,
                    allow_blind_discovered_fallback=(not inspected_any)
                ):
                    if kind == "status":
                        state["headline"] = str(payload)[:125]
                        yield _emit_state()
                    elif kind == "result":
                        candidate, new_files = payload
                        generated_files_all.extend(new_files)
                        if new_files:
                            _push_log(step, "tool", f"{len(new_files)} dosya/medya üretildi", ", ".join(f.get("title", f.get("type", "")) for f in new_files))
            if step < max_steps and not generated_files_all and not cand_has_web_img and not cand_has_auto_media and hallucination_retries_ag < 2:
                session_by_id_cur = {f["file_id"]: f for f in (chat.get("session_files") or []) if isinstance(f, dict)}
                halluc_ag = _detect_hallucinated_media_attachment(
                    candidate,
                    session_by_id=session_by_id_cur,
                    had_discovery_in_turn=had_discovery_in_turn,
                    discovered_image_urls=discovered_image_urls,
                    user_query=u_txt_ref,
                    had_media_files=bool(generated_files_all),
                )
                if halluc_ag:
                    hallucination_retries_ag += 1
                    _push_log(step, "error", "Sahte görsel eki engellendi", halluc_ag)
                    yield _emit_state()
                    agent_msgs.append({"role": "assistant", "content": step_reply})
                    agent_msgs.append({
                        "role": "user",
                        "content": (
                            f"[OBSERVATION]\nSYSTEM CHECK FAILED ({halluc_ag}): ZERO images were attached! "
                            "Never write '[Assistant Generated/Attached Media: ...]', never invent file_ids, and never claim photos were attached without emitting real tool tags. "
                            "Emit literal [ATTACH_IMAGE: https://exact-url | Short Caption] tags with verified URLs or run discovery tools ([FIRECRAWL_SCRAPE] / [IMAGE_SEARCH]), "
                            "or honestly explain inside `[FINAL_ANSWER]` that 0 images could be attached."
                        )
                    })
                    continue
            final_reply = _clean_agent_final_text(candidate)
            for g in state["goals"]:
                if g.get("status") == "active":
                    g["status"] = "done"
            state["active"] = False
            state["headline"] = "Tamamlandı"
            yield _emit_state()
            break

        # Execute requested tools and collect observations
        if has_discovery_tools:
            had_discovery_in_turn = True
        obs_texts = []
        obs_parts = []

        for iq in image_searches[:3]:
            iq_clean = iq.strip()
            if not iq_clean:
                continue
            state["headline"] = f"Görseller aranıyor: {iq_clean[:50]}..."
            yield _emit_state()
            img_hits = search_images_web(iq_clean, limit=6)
            if img_hits:
                _remember_discovered_imgs([x["url"] for x in img_hits])
                formatted_imgs = "\n".join(
                    f"  {idx+1}. {x['url']}" + (f" | {x['title']}" if x.get("title") else "")
                    for idx, x in enumerate(img_hits)
                )
                obs_texts.append(
                    f"[IMAGE_SEARCH '{iq_clean}'] (Direct verified image URLs — emit [ATTACH_IMAGE: https://exact-url | Short Caption] in your answer):\n{formatted_imgs}"
                )
                save_chat_memory_artifact(chat, "image_search", iq_clean, formatted_imgs)
                _push_log(step, "tool", f"Görsel araması: {len(img_hits)} görsel bulundu", iq_clean)
            else:
                obs_texts.append(f"[IMAGE_SEARCH '{iq_clean}']: No direct image URLs found.")
                _push_log(step, "error", "Görsel araması sonuç vermedi", iq_clean)

        fc_scrape_opts_map = tags.get("firecrawl_scrape_opts") or {}
        for fu in firecrawl_urls[:3]:
            fu_clean = fu.strip()
            state["headline"] = f"Web sayfası derinlemesine taranıyor: {fu_clean[:50]}..."
            yield _emit_state()
            fc_rich = firecrawl_scrape_rich(
                fu_clean, max_chars=6000, include_images=True,
                scrape_opts=fc_scrape_opts_map.get(fu_clean),
            )
            fc_res = fc_rich.get("text") or ""
            _remember_discovered_imgs(fc_rich.get("images"))
            if fc_res:
                obs_texts.append(f"[FIRECRAWL_SCRAPE '{fu_clean}'] ({fc_rich.get('source', 'firecrawl')}):\n{fc_res}")
                save_chat_memory_artifact(chat, "firecrawl", fu_clean, fc_res)
                _push_log(step, "tool", f"Firecrawl kazıma tamamlandı ({len(fc_rich.get('images') or [])} görsel, {len(fc_rich.get('links') or [])} link)", fu_clean)
            else:
                err_note = fc_rich.get("error") or "Could not scrape URL content."
                obs_texts.append(f"[FIRECRAWL_SCRAPE '{fu_clean}']: Failed — {err_note}")
                _push_log(step, "error", "Firecrawl kazıma başarısız", f"{fu_clean} ({err_note})")

        for mp in firecrawl_maps[:2]:
            m_url = mp.get("url", "")
            state["headline"] = f"Site haritası çıkarılıyor: {m_url[:50]}..."
            yield _emit_state()
            m_res = firecrawl_map(
                m_url, search=mp.get("search"),
                limit=mp.get("limit", 40),
                include_subdomains=mp.get("include_subdomains", False),
            )
            if m_res.get("text"):
                obs_texts.append(m_res["text"])
                save_chat_memory_artifact(chat, "firecrawl_map", m_url, m_res["text"])
                _push_log(step, "tool", f"Site haritası ({len(m_res.get('links') or [])} URL)", m_url)
            else:
                obs_texts.append(f"[FIRECRAWL_MAP '{m_url}']: Failed — {m_res.get('error') or 'No links found.'}")
                _push_log(step, "error", "Site haritası alınamadı", m_url)

        for cr in firecrawl_crawls[:2]:
            c_url = cr.get("url", "")
            state["headline"] = f"Site çoklu sayfa taranıyor: {c_url[:50]}..."
            yield _emit_state()
            c_res = firecrawl_crawl(
                c_url,
                limit=cr.get("limit", 5),
                max_depth=cr.get("max_depth", 2),
                include_paths=cr.get("include_paths"),
                exclude_paths=cr.get("exclude_paths"),
                prompt=cr.get("prompt"),
            )
            _remember_discovered_imgs(c_res.get("images"))
            if c_res.get("text"):
                obs_texts.append(f"[FIRECRAWL_CRAWL '{c_url}'] ({c_res.get('source', 'firecrawl_crawl')}):\n{c_res['text']}")
                save_chat_memory_artifact(chat, "firecrawl_crawl", c_url, c_res["text"])
                _push_log(step, "tool", f"Çoklu sayfa tarama ({len(c_res.get('images') or [])} görsel)", c_url)
            else:
                obs_texts.append(f"[FIRECRAWL_CRAWL '{c_url}']: Failed — {c_res.get('error') or 'No pages crawled.'}")
                _push_log(step, "error", "Çoklu sayfa tarama başarısız", c_url)

        for ex in firecrawl_extracts[:2]:
            ex_urls = ex.get("urls") or []
            ex_label = ex_urls[0] if ex_urls else ""
            state["headline"] = f"Yapılandırılmış veri çekiliyor: {ex_label[:48]}..."
            yield _emit_state()
            ex_res = firecrawl_extract(
                ex_urls,
                prompt=ex.get("prompt", ""),
                schema=ex.get("schema"),
                enable_web_search=ex.get("enable_web_search", False),
            )
            _remember_discovered_imgs(ex_res.get("images"))
            if ex_res.get("text"):
                obs_texts.append(ex_res["text"])
                save_chat_memory_artifact(chat, "firecrawl_extract", ex_label, ex_res["text"])
                _push_log(step, "tool", "Firecrawl veri çıkarımı tamamlandı", ex_label)
            else:
                obs_texts.append(f"[FIRECRAWL_EXTRACT '{ex_label}']: Failed — {ex_res.get('error') or 'Extraction failed.'}")
                _push_log(step, "error", "Firecrawl veri çıkarımı başarısız", ex_label)

        w_search_opts_map = tags.get("web_search_opts") or {}
        for q in web_searches[:3]:
            q_clean = q.strip()
            if not q_clean:
                continue
            state["headline"] = f"Web araması yapılıyor: {q_clean[:55]}..."
            yield _emit_state()
            fc_s = firecrawl_search(q_clean, sources=["web", "images"], limit=6, search_opts=w_search_opts_map.get(q_clean))
            res = fc_s.get("web") or search_yandex_web(q_clean, max_results=5)
            fc_imgs = fc_s.get("images") or []
            if fc_imgs:
                _remember_discovered_imgs([x["url"] for x in fc_imgs])
            if res or fc_imgs:
                chunk_lines = []
                if res:
                    chunk_lines.append("\n".join(f"  - {r['title']} | {r['url']} | {r['snippet']}" for r in res))
                if fc_imgs:
                    chunk_lines.append("  [Extracted Image URLs (usable in ATTACH_IMAGE)]:\n" + "\n".join(f"  - {im['url']}" for im in fc_imgs[:5]))
                formatted = "\n".join(chunk_lines)
                obs_texts.append(f"[WEB_SEARCH '{q_clean}']:\n{formatted}")
                save_chat_memory_artifact(chat, "web_search", q_clean, formatted)
                _push_log(step, "tool", f"Web araması: {len(res)} web, {len(fc_imgs)} görsel", q_clean)
            else:
                obs_texts.append(f"[WEB_SEARCH '{q_clean}']: No results found.")
                _push_log(step, "error", "Web araması sonuç vermedi", q_clean)

        for u in web_scrapes[:3]:
            u_clean = u.strip()
            state["headline"] = f"Web verisi çekiliyor: {u_clean[:55]}..."
            yield _emit_state()
            scraped, scraped_imgs = _fetch_web_data_with_images(u_clean, max_chars=4000, include_images=True)
            _remember_discovered_imgs(scraped_imgs)
            if scraped:
                obs_texts.append(f"[FETCH_URL '{u_clean}']:\n{scraped}")
                save_chat_memory_artifact(chat, "url_fetch", u_clean, scraped)
                _push_log(step, "tool", "URL verisi alındı", u_clean)
            else:
                obs_texts.append(f"[FETCH_URL '{u_clean}']: Could not extract page/API content.")
                _push_log(step, "error", "URL verisi çekilemedi", u_clean)

        if inspect_images:
            cleaned_inspect = []
            for iu in inspect_images[:5]:
                iu_clean = _clean_extracted_url(iu)
                if iu_clean and iu_clean not in cleaned_inspect:
                    cleaned_inspect.append(iu_clean)
            if cleaned_inspect:
                inspected_any = True
                state["headline"] = (
                    f"{len(cleaned_inspect)} görsel paralel doğrulanıyor..."
                    if len(cleaned_inspect) > 1
                    else f"Görsel doğrulanıyor: {cleaned_inspect[0][:50]}..."
                )
                yield _emit_state()
                fetched_map = {}
                to_fetch = []
                for iu_clean in cleaned_inspect:
                    if iu_clean in image_cache:
                        b, m, du = image_cache[iu_clean]
                        fetched_map[iu_clean] = (b, m, du, None)
                    else:
                        to_fetch.append(iu_clean)
                if len(to_fetch) == 1:
                    fetched_map[to_fetch[0]] = fetch_web_image_bytes(to_fetch[0])
                elif len(to_fetch) > 1:
                    with ThreadPoolExecutor(max_workers=min(5, len(to_fetch))) as pool:
                        fut_map = {pool.submit(fetch_web_image_bytes, iu_clean): iu_clean for iu_clean in to_fetch}
                        for fut in as_completed(fut_map):
                            u_key = fut_map[fut]
                            try:
                                fetched_map[u_key] = fut.result()
                            except Exception as exc:
                                fetched_map[u_key] = (None, None, None, str(exc))

                for iu_clean in cleaned_inspect:
                    w_bytes, w_mime, w_data_url, w_err = fetched_map.get(iu_clean, (None, None, None, "unavailable"))
                    if w_bytes and w_data_url:
                        _remember_discovered_imgs([iu_clean])
                        image_cache[iu_clean] = (w_bytes, w_mime, w_data_url)
                        inspect_view_url = _make_vision_inspect_data_url(w_bytes, w_data_url)
                        obs_parts.append({"type": "text", "text": f"[INSPECT_IMAGE '{iu_clean}'] (Loaded for visual analysis/comparison only — NOT attached to chat):"})
                        obs_parts.append({"type": "image_url", "image_url": {"url": inspect_view_url, "detail": image_detail}})
                        obs_texts.append(f"[INSPECT_IMAGE '{iu_clean}']: Loaded visually.")
                        _push_log(step, "tool", "Görsel doğrulama için yüklendi", iu_clean)
                    else:
                        obs_texts.append(f"[INSPECT_IMAGE '{iu_clean}']: Could not load image ({w_err or 'unavailable'}).")
                        _push_log(step, "error", "Görsel yüklenemedi", f"{iu_clean} ({w_err or ''})")

        if read_memories:
            mem_by_id = {m["mem_id"]: m for m in (chat.get("memory_artifacts") or []) if isinstance(m, dict) and m.get("mem_id")}
            for mid in read_memories[:3]:
                mrec = mem_by_id.get(mid.strip())
                if mrec:
                    obs_texts.append(f"[READ_MEMORY '{mid}' — {mrec.get('title')}]:\n{mrec.get('content', '')[:6000]}")
                    _push_log(step, "tool", f"Arşiv hafıza açıldı: {mrec.get('title', mid)[:45]}")
                else:
                    obs_texts.append(f"[READ_MEMORY '{mid}']: Memory ID not found.")
                    _push_log(step, "error", "Arşiv hafıza bulunamadı", mid)

        if read_files:
            for rfid in read_files[:6]:
                frec = attachment_store.resolve_session_file(chat, rfid)
                if frec:
                    part = attachment_store.load_session_file_for_llm(frec, MEDIA_DIR, get_media_blob_from_pg, image_detail=image_detail)
                    if part:
                        ttl_lbl = frec.get("title") or frec.get("name") or frec.get("file_id")
                        if frec.get("kind") == "image":
                            obs_parts.append({"type": "text", "text": f"[RE-LOADED SESSION IMAGE: {frec.get('file_id')} — {ttl_lbl}]"})
                        obs_parts.append(part)
                        obs_texts.append(f"[READ_FILE '{frec.get('file_id')}']: Loaded successfully.")
                        _push_log(step, "tool", f"Dosya/görsel yeniden incelendi: {ttl_lbl}")
                    else:
                        obs_texts.append(f"[READ_FILE '{rfid}']: File content unavailable.")
                        _push_log(step, "error", "Dosya içeriği okunamadı", rfid)
                else:
                    obs_texts.append(f"[READ_FILE '{rfid}']: File/image reference not found.")
                    _push_log(step, "error", "Dosya ID bulunamadı", rfid)

        if search_files:
            for sq in search_files[:3]:
                state["headline"] = f"Geçmiş dosyalar taranıyor: {sq[:40]}..."
                yield _emit_state()
                s_res = attachment_store.search_session_files(chat, sq)
                obs_texts.append(s_res)
                _push_log(step, "tool", f"Dosya geçmişi arandı: {sq[:45]}")

        if list_files:
            for ls_spec in list_files[:3]:
                state["headline"] = "Sohbet dosya dizini listeleniyor..."
                yield _emit_state()
                l_res = attachment_store.list_session_files(chat, ls_spec)
                obs_texts.append(l_res)
                _push_log(step, "tool", f"Dosya dizini listelendi: {ls_spec or '1-40'}")

        if label_obs:
            obs_texts.extend(label_obs)

        if app_mode and local_fs_state is not None and has_lfs_code:
            state["headline"] = "Cihaz klasörü analiz ediliyor / güncelleniyor..."
            yield _emit_state()
            obs_lfs, new_ops, lfs_fail = local_fs_tools.execute_local_fs_tools(local_fs_state, lfs_parsed)
            for l_op in new_ops:
                yield ("local_fs_op", l_op)
            if obs_lfs:
                obs_texts.extend(obs_lfs)
                _push_log(step, "error" if lfs_fail else "tool", "Cihaz klasörü aracı çalıştı", "; ".join(x.splitlines()[0][:55] for x in obs_lfs[:3]))

        if app_mode and local_fs_state is not None and lfs_fetch_medias:
            for mu, mtitle in lfs_fetch_medias[:4]:
                state["headline"] = f"Medya cihaz belleğine yönlendiriliyor: {mu[:45]}..."
                yield _emit_state()
                rmeta, rerr = local_fs_tools.probe_remote_media_meta(
                    mu, suggested_title=mtitle,
                    requests_mod=requests, safe_url_fn=_is_safe_public_url,
                    referer_fn=_resolve_image_referer
                )
                if rmeta:
                    local_fs_state.setdefault("relay_files", []).append(rmeta)
                    yield ("local_relay_file", rmeta)
                    obs_texts.append(f"[FETCH_MEDIA '{mu}']: Ready and relaying '{rmeta.get('filename')}' ({rmeta.get('kind')}) to device RAM.")
                    _push_log(step, "tool", f"RAM yönlendirme: {rmeta.get('filename')}", mu)
                else:
                    obs_texts.append(f"[FETCH_MEDIA '{mu}' FAILED]: {rerr or 'Unavailable'}")
                    _push_log(step, "error", "Uzak dosya/medya alınamadı", f"{mu} ({rerr or ''})")

        if (auto_media and has_media_tag) or _reply_needs_web_image_processing(step_reply, None, ""):
            wants_pdf = "GENERATE_PDF" in step_reply.upper()
            wants_img = any(t in step_reply.upper() for t in ("GENERATE_IMAGE", "EDIT_IMAGE", "GENERATE_VIDEO"))
            budget_ok = True
            if wants_pdf and pdf_gen_calls >= 2:
                budget_ok = False
                obs_texts.append("[MEDIA/PDF BUDGET]: Maximum 2 PDFs per request reached. Do not generate more PDFs; summarize existing files.")
                _push_log(step, "error", "PDF sınırı doldu (maks. 2)")
            if wants_img and media_gen_calls >= max_imgs:
                budget_ok = False
                obs_texts.append(f"[MEDIA BUDGET]: Maximum {max_imgs} media generations reached. Use existing generated files.")
                _push_log(step, "error", f"Görsel sınırı doldu (maks. {max_imgs})")

            if budget_ok:
                state["headline"] = "Görsel / PDF çıktıları üretiliyor ve doğrulanıyor..."
                yield _emit_state()
                step_cleaned_media = step_reply
                new_files = []
                attach_rep = {}
                for kind, payload in process_assistant_auto_media(
                    user, chat, step_reply,
                    image_cache=image_cache,
                    allow_blind_discovered_fallback=(not inspected_any)
                ):
                    if kind == "status":
                        state["headline"] = str(payload)[:125]
                        yield _emit_state()
                    elif kind == "attach_report":
                        attach_rep = payload or {}
                    elif kind == "result":
                        step_cleaned_media, new_files = payload
                if wants_pdf:
                    pdf_gen_calls += 1
                if wants_img:
                    media_gen_calls += max(1, len([f for f in new_files if f.get("type") in ("image", "video")]))
                generated_files_all.extend(new_files)
                if new_files:
                    summary_lines = [
                        f"  - {f.get('type', 'file').upper()}: '{f.get('title', '')}' ({f.get('size_kb', 0)} KB) URL: {f.get('url', '')}"
                        for f in new_files
                    ]
                    obs_texts.append("[MEDIA/PDF EXECUTION SUCCEEDED]:\n" + "\n".join(summary_lines))
                    _push_log(step, "tool", f"{len(new_files)} medya/PDF başarıyla oluşturuldu", "; ".join(f.get("title", "")[:40] for f in new_files))
                if attach_rep.get("failed") and not new_files:
                    fail_lines = "; ".join(f"{x.get('url', '')[:60]} ({x.get('error', '')})" for x in attach_rep["failed"][:3])
                    obs_texts.append(f"[ATTACH_IMAGE FAILED]: Could not download remote image(s): {fail_lines}. Try different image URLs from your search/scrape results or run [IMAGE_SEARCH: ...].")
                    _push_log(step, "error", "Görsel URL indirilemedi", fail_lines[:300])
                if any(err_tok in step_cleaned_media for err_tok in ("failed", "error", "Failed", "Error", "limit")):
                    obs_texts.append(f"[MEDIA/PDF FEEDBACK]: {step_cleaned_media[:400]}")
                    _push_log(step, "error", "Medya/PDF uyarısı", step_cleaned_media[:300])

        yield _emit_state()

        agent_msgs.append({"role": "assistant", "content": step_reply})
        obs_header = "[OBSERVATION]\n" + ("\n\n".join(obs_texts) if obs_texts else "No tool output.")
        if step >= max_steps - 1:
            obs_header += "\n\n[INSTRUCTION]: This is your final step. Update any remaining `[GOALS: ...]` to `done` or `failed`, report any issues briefly, then output ONLY your complete `[FINAL_ANSWER]...[/FINAL_ANSWER]` for the user (attach ONLY visually verified matches via `[ATTACH_IMAGE: https://exact-url | Short Caption]` if ready)."
        else:
            inspect_note = (
                " Compare the inspected `[INSPECT_IMAGE]` candidate(s) against your anchor reference and target criteria: reject mismatches/namesakes/lookalikes/AI fakes and re-search with sharper queries if needed — NEVER attach unverified or wrong photos."
                if inspect_images else ""
            )
            obs_header += f"\n\n[INSTRUCTION]: Emit `[HEADLINE: ...]`, update `[GOALS: ...]` (tick `done`, cross `failed`, `remove` obsolete, add new), critique/fix any errors with `[ERROR_REPORT: ...]` inside `[THOUGHT]...[/THOUGHT]`, run further tools if needed, or conclude with `[FINAL_ANSWER]...[/FINAL_ANSWER]` (include `[ATTACH_IMAGE: https://exact-url | Short Caption]` inside `[FINAL_ANSWER]` if verified images should attach now).{inspect_note}"

        if obs_parts:
            agent_msgs.append({"role": "user", "content": [{"type": "text", "text": obs_header}] + obs_parts})
        else:
            agent_msgs.append({"role": "user", "content": obs_header})

    if not final_reply:
        final_reply = _clean_agent_final_text(last_step_reply)
        if _reply_needs_web_image_processing(
            final_reply, discovered_image_urls, u_txt_ref,
            allow_blind_discovered_fallback=(not inspected_any)
        ):
            for kind, payload in process_assistant_auto_media(
                user, chat, final_reply,
                discovered_image_urls=discovered_image_urls,
                user_query=u_txt_ref,
                image_cache=image_cache,
                allow_blind_discovered_fallback=(not inspected_any)
            ):
                if kind == "result":
                    final_reply, extra_files = payload
                    generated_files_all.extend(extra_files)
            final_reply = _clean_agent_final_text(final_reply)
    state["active"] = False
    yield ("result", (final_reply, generated_files_all, total_in, total_out, used_model, state))


def _run_non_agent_tool_passes(
    user, chat, prompt_msgs, initial_reply, active_model,
    temperature=None, max_tokens=None, venice_override=None,
    image_detail="auto", max_passes=6, user_query="", auto_media=False,
    app_mode=False, local_fs_state=None, reasoning_level=2, stop_event=None
):
    """
    Quiet Multi-Pass Tool Executor for Unified Assistant.
    - Runs anchor-first visual verification, cross-platform identity search, audio/music generation,
      on-device App Mode folder tools ([FS_*], [FETCH_MEDIA]), and autonomous retries on failures.
    """
    reply = initial_reply
    add_in = 0
    add_out = 0
    conv_msgs = list(prompt_msgs)
    base_conv_len = len(conv_msgs)
    attachment_store.ensure_session_files_synced(chat)
    session_by_id = {f["file_id"]: f for f in (chat.get("session_files") or []) if isinstance(f, dict)}
    mem_by_id = {m["mem_id"]: m for m in (chat.get("memory_artifacts") or []) if isinstance(m, dict) and m.get("mem_id")}
    executed_keys = set()
    discovered_image_urls = []
    discovered_seen = set()
    image_cache = {}
    pre_generated_files = []
    media_already_processed = False
    inspected_any = False
    attach_retries = 0
    fetch_media_retries = 0
    had_discovery_in_turn = False
    hallucination_retries = 0

    def _remember_imgs(urls):
        for u in (urls or []):
            cu = _clean_extracted_url(u)
            if _is_likely_content_image_url(cu) and cu not in discovered_seen:
                discovered_seen.add(cu)
                discovered_image_urls.append(cu)

    for pass_idx in range(max_passes):
        if stop_event is not None and stop_event.is_set():
            yield ("stopped", True)
            return
        retries_left = (max_passes - 1) - pass_idx
        session_by_id = {f["file_id"]: f for f in (chat.get("session_files") or []) if isinstance(f, dict)}

        tags = _extract_tool_tags(reply)
        label_obs = []
        if tags.get("label_files"):
            label_obs, _ = _apply_label_file_tags(chat, tags["label_files"])
            session_by_id = {f["file_id"]: f for f in (chat.get("session_files") or []) if isinstance(f, dict)}

        lfs_parsed = (
            local_fs_tools.extract_local_fs_and_relay_tags(reply)
            if (app_mode and local_fs_state is not None)
            else {}
        )
        has_lfs_code = local_fs_tools.has_fs_code_tags(lfs_parsed)
        lfs_fetch_medias = (lfs_parsed.get("fetch_medias") or []) if isinstance(lfs_parsed, dict) else []
        discovery_keys = (
            "image_searches", "web_searches", "identity_searches", "firecrawl_urls",
            "firecrawl_maps", "firecrawl_crawls", "firecrawl_extracts", "fetch_urls",
            "inspect_images", "read_files", "read_memories", "search_files", "list_files",
        )
        has_discovery = any(tags.get(k) for k in discovery_keys) or has_lfs_code

        if not has_discovery:
            attach_hits = list(_iter_tool_tag_matches(reply, ("ATTACH_IMAGE", "FETCH_IMAGE", "SEND_IMAGE", "SHOW_IMAGE", "SHOW_FILE")))

            if lfs_fetch_medias and app_mode and local_fs_state is not None:
                fm_ok = 0
                fm_failed = []
                for mu, mtitle in lfs_fetch_medias[:4]:
                    yield ("status", "Medya/dosya cihaz belleğine yönlendiriliyor...")
                    rmeta, rerr = local_fs_tools.probe_remote_media_meta(
                        mu, suggested_title=mtitle,
                        requests_mod=requests, safe_url_fn=_is_safe_public_url,
                        referer_fn=_resolve_image_referer
                    )
                    if rmeta:
                        local_fs_state.setdefault("relay_files", []).append(rmeta)
                        yield ("local_relay_file", rmeta)
                        fm_ok += 1
                    else:
                        fm_failed.append(f"{mu[:65]} -> {rerr or 'Unavailable'}")

                reply = local_fs_tools.strip_local_fs_and_relay_tags(reply)
                if fm_ok == 0 and fm_failed and not attach_hits and retries_left > 0 and fetch_media_retries < 3:
                    fetch_media_retries += 1
                    yield ("status", f"Medya kaynağı engellendi — alternatif deneniyor ({fetch_media_retries}/3)...")
                    fm_retry_prompt = (
                        f"[FETCH_MEDIA FAILED — {retries_left} step(s) left]\n"
                        f"Could not reach/relay URL(s): {'; '.join(fm_failed)}\n"
                        "Do NOT reuse broken URLs. Briefly tell the user if needed and try [WEB_SEARCH: ...] or [FIRECRAWL_SCRAPE: https://...] for direct downloadable media links."
                    )
                    conv_msgs = _compact_tool_loop_messages(
                        conv_msgs + [
                            {"role": "assistant", "content": reply},
                            {"role": "user", "content": fm_retry_prompt}
                        ],
                        base_conv_len
                    )
                    usage_fm = {}
                    meta_fm = {"used_model": active_model}
                    parts_fm = []
                    yield ("reset_stream", True)
                    for delta_fm in _stream_llm_with_vision_fallback(
                        conv_msgs, active_model,
                        temperature=temperature, max_tokens=max_tokens,
                        venice_params_override=venice_override,
                        usage_out=usage_fm, meta_out=meta_fm
                    ):
                        if meta_fm.get("needs_reset"):
                            meta_fm["needs_reset"] = False
                            parts_fm.clear()
                            yield ("reset_stream", True)
                        parts_fm.append(delta_fm)
                        yield ("delta", delta_fm)
                    active_model = meta_fm.get("used_model") or active_model
                    reply = sanitize_model_leak(strip_thinking_tags("".join(parts_fm))).strip()
                    add_in += int(usage_fm.get("prompt_tokens") or pricing_engine.estimate_tokens(conv_msgs))
                    add_out += int(usage_fm.get("completion_tokens") or pricing_engine.estimate_tokens(reply))
                    continue

                if fm_failed and not attach_hits:
                    if not any(k in reply.lower() for k in ("indirilemedi", "eklenemedi", "failed", "unreachable", "blocked")):
                        reply = (reply + f"\n\n*(Not: {len(fm_failed)} uzak dosya/medya kaynağına erişilemedi.)*").strip()
                if not attach_hits:
                    break

            if not attach_hits:
                halluc_reason = _detect_hallucinated_media_attachment(
                    reply,
                    session_by_id=session_by_id,
                    had_discovery_in_turn=had_discovery_in_turn,
                    discovered_image_urls=discovered_image_urls,
                    user_query=user_query,
                    had_media_files=bool(pre_generated_files)
                )
                stalled_media_reason = None if halluc_reason else _detect_stalled_media_promise(
                    reply,
                    user_query=user_query,
                    chat=chat,
                    auto_media=auto_media,
                    had_media_files=bool(pre_generated_files)
                )
                active_reason = halluc_reason or stalled_media_reason
                if active_reason and retries_left > 0 and hallucination_retries < 2:
                    hallucination_retries += 1
                    if stalled_media_reason:
                        yield ("status", "Triggering image tool...")
                        latest_fid = ""
                        for _f in reversed(attachment_store.ensure_session_files_synced(chat)):
                            if _f.get("kind") == "image" and _f.get("file_id"):
                                latest_fid = _f["file_id"]
                                break
                        fid_hint = f" (latest session image is `{latest_fid}`)" if latest_fid else ""
                        corr_prompt = (
                            f"[SYSTEM CHECK FAILED — {retries_left} step(s) left]\n"
                            f"{stalled_media_reason}\n"
                            "You CANNOT execute an edit or generation by saying 'Running it now.' or asking again in plain text!\n"
                            f"Output the literal `[EDIT_IMAGE: {{\"file_id\": \"{latest_fid or 'file_xxxxxxxx'}\", \"prompt\": \"clear English edit instructions\", \"strength\": 0.65}}]` "
                            "or `[GENERATE_IMAGE: {\"prompt\": \"...\", \"aspect_ratio\": \"1:1\"}]` "
                            f"or `[UPSCALE_IMAGE: {{\"file_id\": \"{latest_fid or 'file_xxxxxxxx'}\", \"scale\": 2}}]` tag RIGHT NOW in this response{fid_hint}. "
                            "Do NOT reply without the literal tool tag."
                        )
                    else:
                        yield ("status", "Verifying media attachment — fixing...")
                        corr_prompt = (
                            f"[SYSTEM CHECK FAILED — {retries_left} step(s) left]\n"
                            f"{halluc_reason}\n"
                            "ZERO images were actually attached! Never write '[Assistant Generated/Attached Media: ...]', "
                            "never invent file_ids, and never say 'here are the photos / grinding now' without emitting real tool tags. "
                            "Emit literal [ATTACH_IMAGE: https://exact-verified-url | Short Caption] tags using ONLY real direct image URLs already returned by tools "
                            "(or run [FIRECRAWL_SCRAPE: https://...] / [IMAGE_SEARCH: ...] now if you still need direct image URLs). "
                            "If no real verified image URLs could be obtained, honestly state that 0 images were attached and explain why."
                        )
                    conv_msgs = _compact_tool_loop_messages(
                        conv_msgs + [
                            {"role": "assistant", "content": reply},
                            {"role": "user", "content": corr_prompt}
                        ],
                        base_conv_len
                    )
                    usage_h = {}
                    meta_h = {"used_model": active_model}
                    parts_h = []
                    yield ("reset_stream", True)
                    for delta_h in _stream_llm_with_vision_fallback(
                        conv_msgs,
                        active_model,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        venice_params_override=venice_override,
                        usage_out=usage_h,
                        meta_out=meta_h
                    ):
                        if meta_h.get("needs_reset"):
                            meta_h["needs_reset"] = False
                            parts_h.clear()
                            yield ("reset_stream", True)
                        parts_h.append(delta_h)
                        yield ("delta", delta_h)
                    active_model = meta_h.get("used_model") or active_model
                    reply = sanitize_model_leak(strip_thinking_tags("".join(parts_h))).strip()
                    add_in += int(usage_h.get("prompt_tokens") or pricing_engine.estimate_tokens(conv_msgs))
                    add_out += int(usage_h.get("completion_tokens") or pricing_engine.estimate_tokens(reply))
                    continue
                if halluc_reason:
                    reply = _strip_non_agent_status_tags(reply)
                    if not any(k in reply.lower() for k in ("indirilemedi", "eklenemedi", "0 images", "could not attach", "failed")):
                        reply = (reply + "\n\n*(Note: No image could be attached in this step.)*").strip()
                break

            yield ("status", "Görsel ekleniyor...")
            cleaned_reply = reply
            new_files = []
            attach_rep = {}
            for kind, payload in process_assistant_auto_media(
                user, chat, reply,
                discovered_image_urls=discovered_image_urls,
                user_query=user_query,
                image_cache=image_cache,
                allow_blind_discovered_fallback=(not inspected_any)
            ):
                if kind == "status":
                    yield ("status", payload)
                elif kind == "attach_report":
                    attach_rep = payload or {}
                elif kind == "result":
                    cleaned_reply, new_files = payload

            if new_files or not attach_rep.get("failed") or retries_left <= 0 or attach_retries >= 3:
                reply = _strip_non_agent_status_tags(cleaned_reply)
                if not new_files and attach_rep.get("failed"):
                    if not any(k in reply.lower() for k in ("indirilemedi", "eklenemedi", "failed", "could not fetch", "blocked")):
                        reply = (reply + f"\n\n*(Not: {len(attach_rep['failed'])} görsel sunucu üzerinden indirilemedi — kaynak erişim engeli veya geçersiz bağlantı.)*").strip()
                pre_generated_files.extend(new_files)
                media_already_processed = True
                break

            # All ATTACH_IMAGE targets failed & retries remain -> retry quietly
            attach_retries += 1
            fail_summary = "; ".join(f"{x.get('url', '')[:65]} -> {x.get('error', '')}" for x in attach_rep["failed"][:4])
            yield ("status", f"Kaynak engellendi — alternatif deneniyor ({attach_retries}/3)...")

            retry_prompt = (
                f"[ATTACH_IMAGE FAILED — {retries_left} retry step(s) left]\n"
                f"Those image URL(s) failed to download: {fail_summary}\n"
                "Do NOT retry those exact failed URLs. Briefly tell the user what failed if helpful, "
                "and run [IMAGE_SEARCH: ...], [WEB_SEARCH: ...], or [FIRECRAWL_SCRAPE: https://...] on a different working source/query."
            )
            conv_msgs = _compact_tool_loop_messages(
                conv_msgs + [
                    {"role": "assistant", "content": reply},
                    {"role": "user", "content": retry_prompt}
                ],
                base_conv_len
            )
            usage_r = {}
            meta_r = {"used_model": active_model}
            parts_r = []
            yield ("reset_stream", True)
            for delta_r in _stream_llm_with_vision_fallback(
                conv_msgs,
                active_model,
                temperature=temperature,
                max_tokens=max_tokens,
                venice_params_override=venice_override,
                usage_out=usage_r,
                meta_out=meta_r
            ):
                if meta_r.get("needs_reset"):
                    meta_r["needs_reset"] = False
                    parts_r.clear()
                    yield ("reset_stream", True)
                parts_r.append(delta_r)
                yield ("delta", delta_r)
            active_model = meta_r.get("used_model") or active_model
            reply = sanitize_model_leak(strip_thinking_tags("".join(parts_r))).strip()
            add_in += int(usage_r.get("prompt_tokens") or pricing_engine.estimate_tokens(conv_msgs))
            add_out += int(usage_r.get("completion_tokens") or pricing_engine.estimate_tokens(reply))
            continue

        # Case B: Discovery / verification tools present
        tool_parts = []
        loaded_any = False
        pass_had_failures = False
        pass_found_candidate_imgs = False

        for iq in tags["image_searches"][:2]:
            key = ("img", iq.lower())
            if key in executed_keys:
                continue
            executed_keys.add(key)
            yield ("status", "Görseller aranıyor...")
            img_hits = search_images_web(iq, limit=6)
            if img_hits:
                pass_found_candidate_imgs = True
                _remember_imgs([x["url"] for x in img_hits])
                formatted = "\n".join(
                    f"  {idx+1}. {x['url']}" + (f" | {x['title']}" if x.get("title") else "")
                    for idx, x in enumerate(img_hits)
                )
                tool_parts.append({"type": "text", "text": f"[IMAGE_SEARCH '{iq}'] (Candidate image URLs — inspect with [INSPECT_IMAGE: url] if identity/match matters):\n{formatted}"})
                save_chat_memory_artifact(chat, "image_search", iq, formatted)
            else:
                pass_had_failures = True
                tool_parts.append({"type": "text", "text": f"[IMAGE_SEARCH '{iq}' FAILED]: No direct image URLs found."})
            loaded_any = True

        w_search_opts_na = tags.get("web_search_opts") or {}
        for wq in tags["web_searches"][:2]:
            key = ("web", wq.lower())
            if key in executed_keys:
                continue
            executed_keys.add(key)
            yield ("status", "Web araması yapılıyor...")
            fc_s = firecrawl_search(wq, sources=["web", "images"], limit=6, search_opts=w_search_opts_na.get(wq))
            w_res = fc_s.get("web") or search_yandex_web(wq, max_results=5)
            w_imgs = fc_s.get("images") or []
            if w_imgs:
                pass_found_candidate_imgs = True
                _remember_imgs([x["url"] for x in w_imgs])
            lines_w = []
            if w_res:
                lines_w.append("\n".join(f"  - {r['title']} | {r['url']} | {r['snippet']}" for r in w_res))
            if w_imgs:
                lines_w.append("  [Extracted Image URLs (usable in INSPECT_IMAGE or ATTACH_IMAGE)]:\n" + "\n".join(f"  - {im['url']}" for im in w_imgs[:5]))
            if lines_w:
                txt_w = "\n".join(lines_w)
                tool_parts.append({"type": "text", "text": f"[WEB_SEARCH '{wq}']:\n{txt_w}"})
                save_chat_memory_artifact(chat, "web_search", wq, txt_w)
            else:
                pass_had_failures = True
                tool_parts.append({"type": "text", "text": f"[WEB_SEARCH '{wq}' FAILED]: No results found."})
            loaded_any = True

        for iq_id in (tags.get("identity_searches") or [])[:2]:
            key = ("ident", iq_id.lower())
            if key in executed_keys:
                continue
            executed_keys.add(key)
            yield ("status", "Çapraz platform profil & takma ad taranıyor...")
            id_res = web_media_engine.cross_platform_identity_search(
                iq_id, firecrawl_api_key=_get_firecrawl_api_key(), venice_api_key=_get_venice_api_key()
            )
            if id_res.get("profiles") or id_res.get("discovered_aliases") or id_res.get("web_matches"):
                txt_id = id_res.get("summary") or ""
                for pf in (id_res.get("profiles") or []):
                    if pf.get("avatar_url"):
                        _remember_imgs([pf["avatar_url"]])
                tool_parts.append({"type": "text", "text": txt_id})
                save_chat_memory_artifact(chat, "identity_search", iq_id, txt_id)
            else:
                pass_had_failures = True
                tool_parts.append({"type": "text", "text": f"[IDENTITY_SEARCH '{iq_id}']: Herkese açık profil bulunamadı."})
            loaded_any = True

        fc_scrape_opts_na = tags.get("firecrawl_scrape_opts") or {}
        for fcu in tags["firecrawl_urls"][:3]:
            key = ("fc", fcu)
            if key in executed_keys:
                continue
            executed_keys.add(key)
            yield ("status", "Sayfa taranıyor...")
            fc_rich = firecrawl_scrape_rich(
                fcu, max_chars=6000, include_images=True,
                scrape_opts=fc_scrape_opts_na.get(fcu),
            )
            _remember_imgs(fc_rich.get("images"))
            if fc_rich.get("images"):
                pass_found_candidate_imgs = True
            if fc_rich.get("text"):
                tool_parts.append({"type": "text", "text": f"[FIRECRAWL_SCRAPE '{fcu}'] ({fc_rich.get('source', 'firecrawl')}):\n{fc_rich['text']}"})
                save_chat_memory_artifact(chat, "firecrawl", fcu, fc_rich["text"])
            else:
                pass_had_failures = True
                err_note = fc_rich.get("error") or "unavailable"
                tool_parts.append({"type": "text", "text": f"[FIRECRAWL_SCRAPE '{fcu}' FAILED]: Could not scrape content ({err_note})."})
            loaded_any = True

        for mp in tags.get("firecrawl_maps", [])[:2]:
            m_url = mp.get("url", "")
            key = ("fc_map", m_url, mp.get("search", ""))
            if key in executed_keys:
                continue
            executed_keys.add(key)
            yield ("status", "Site haritası çıkarılıyor...")
            m_res = firecrawl_map(
                m_url, search=mp.get("search"),
                limit=mp.get("limit", 40),
                include_subdomains=mp.get("include_subdomains", False),
            )
            if m_res.get("text"):
                tool_parts.append({"type": "text", "text": m_res["text"]})
                save_chat_memory_artifact(chat, "firecrawl_map", m_url, m_res["text"])
            else:
                pass_had_failures = True
                tool_parts.append({"type": "text", "text": f"[FIRECRAWL_MAP '{m_url}' FAILED]: {m_res.get('error') or 'unavailable'}"})
            loaded_any = True

        for cr in tags.get("firecrawl_crawls", [])[:2]:
            c_url = cr.get("url", "")
            key = ("fc_crawl", c_url)
            if key in executed_keys:
                continue
            executed_keys.add(key)
            yield ("status", "Site çoklu sayfa taranıyor...")
            c_res = firecrawl_crawl(
                c_url,
                limit=cr.get("limit", 5),
                max_depth=cr.get("max_depth", 2),
                include_paths=cr.get("include_paths"),
                exclude_paths=cr.get("exclude_paths"),
                prompt=cr.get("prompt"),
            )
            _remember_imgs(c_res.get("images"))
            if c_res.get("images"):
                pass_found_candidate_imgs = True
            if c_res.get("text"):
                tool_parts.append({"type": "text", "text": f"[FIRECRAWL_CRAWL '{c_url}'] ({c_res.get('source', 'firecrawl_crawl')}):\n{c_res['text']}"})
                save_chat_memory_artifact(chat, "firecrawl_crawl", c_url, c_res["text"])
            else:
                pass_had_failures = True
                tool_parts.append({"type": "text", "text": f"[FIRECRAWL_CRAWL '{c_url}' FAILED]: {c_res.get('error') or 'unavailable'}"})
            loaded_any = True

        for ex in tags.get("firecrawl_extracts", [])[:2]:
            ex_urls = ex.get("urls") or []
            ex_label = ex_urls[0] if ex_urls else ""
            key = ("fc_extract", tuple(ex_urls), ex.get("prompt", "")[:60])
            if key in executed_keys:
                continue
            executed_keys.add(key)
            yield ("status", "Yapılandırılmış veri çekiliyor...")
            ex_res = firecrawl_extract(
                ex_urls,
                prompt=ex.get("prompt", ""),
                schema=ex.get("schema"),
                enable_web_search=ex.get("enable_web_search", False),
            )
            _remember_imgs(ex_res.get("images"))
            if ex_res.get("images"):
                pass_found_candidate_imgs = True
            if ex_res.get("text"):
                tool_parts.append({"type": "text", "text": ex_res["text"]})
                save_chat_memory_artifact(chat, "firecrawl_extract", ex_label, ex_res["text"])
            else:
                pass_had_failures = True
                tool_parts.append({"type": "text", "text": f"[FIRECRAWL_EXTRACT '{ex_label}' FAILED]: {ex_res.get('error') or 'unavailable'}"})
            loaded_any = True

        for fu in tags["fetch_urls"][:3]:
            key = ("fetch", fu)
            if key in executed_keys:
                continue
            executed_keys.add(key)
            yield ("status", "Web verisi çekiliyor...")
            scraped, scraped_imgs = _fetch_web_data_with_images(fu, max_chars=4000, include_images=True)
            _remember_imgs(scraped_imgs)
            if scraped_imgs:
                pass_found_candidate_imgs = True
            if scraped:
                tool_parts.append({"type": "text", "text": f"[FETCH_URL '{fu}']:\n{scraped}"})
                save_chat_memory_artifact(chat, "url_fetch", fu, scraped)
            else:
                pass_had_failures = True
                tool_parts.append({"type": "text", "text": f"[FETCH_URL '{fu}' FAILED]: Could not fetch content."})
            loaded_any = True

        pending_inspect = []
        for iu in tags["inspect_images"][:5]:
            key = ("ins", iu)
            if key in executed_keys:
                continue
            executed_keys.add(key)
            pending_inspect.append(iu)

        if pending_inspect:
            inspected_any = True
            loaded_any = True
            yield ("status", f"{len(pending_inspect)} görsel paralel doğrulanıyor..." if len(pending_inspect) > 1 else "Görsel doğrulanıyor...")
            fetched_map = {}
            to_fetch = []
            for iu in pending_inspect:
                if iu in image_cache:
                    b, m, du = image_cache[iu]
                    fetched_map[iu] = (b, m, du, None)
                else:
                    to_fetch.append(iu)
            if len(to_fetch) == 1:
                fetched_map[to_fetch[0]] = fetch_web_image_bytes(to_fetch[0])
            elif len(to_fetch) > 1:
                with ThreadPoolExecutor(max_workers=min(5, len(to_fetch))) as pool:
                    fut_map = {pool.submit(fetch_web_image_bytes, iu): iu for iu in to_fetch}
                    for fut in as_completed(fut_map):
                        u_key = fut_map[fut]
                        try:
                            fetched_map[u_key] = fut.result()
                        except Exception as exc:
                            fetched_map[u_key] = (None, None, None, str(exc))

            for iu in pending_inspect:
                w_bytes, w_mime, w_data_url, w_err = fetched_map.get(iu, (None, None, None, "unavailable"))
                if w_bytes and w_data_url:
                    _remember_imgs([iu])
                    image_cache[iu] = (w_bytes, w_mime, w_data_url)
                    inspect_view_url = _make_vision_inspect_data_url(w_bytes, w_data_url)
                    tool_parts.append({"type": "text", "text": f"[INSPECT_IMAGE '{iu}'] (Loaded for visual analysis/comparison only — NOT attached to chat):"})
                    tool_parts.append({"type": "image_url", "image_url": {"url": inspect_view_url, "detail": image_detail}})
                else:
                    pass_had_failures = True
                    err_txt = w_err or "unavailable"
                    tool_parts.append({"type": "text", "text": f"[INSPECT_IMAGE '{iu}' FAILED]: Could not load image ({err_txt})."})

        for rfid in tags["read_files"][:6]:
            key = ("rf", rfid.strip().lower())
            if key in executed_keys:
                continue
            executed_keys.add(key)
            frec = attachment_store.resolve_session_file(chat, rfid)
            if frec:
                part = attachment_store.load_session_file_for_llm(frec, MEDIA_DIR, get_media_blob_from_pg, image_detail=image_detail)
                if part:
                    ttl_lbl = frec.get("title") or frec.get("name") or frec.get("file_id")
                    if frec.get("kind") == "image":
                        tool_parts.append({"type": "text", "text": f"[RE-LOADED SESSION IMAGE: {frec.get('file_id')} — {ttl_lbl}]"})
                    tool_parts.append(part)
                    loaded_any = True
            else:
                pass_had_failures = True
                tool_parts.append({"type": "text", "text": f"[READ_FILE '{rfid}' FAILED]: File/image reference not found in session catalog."})
                loaded_any = True

        for mid in tags["read_memories"][:3]:
            key = ("rm", mid)
            if key in executed_keys:
                continue
            executed_keys.add(key)
            mrec = mem_by_id.get(mid.strip())
            if mrec:
                tool_parts.append({"type": "text", "text": f"[READ_MEMORY '{mid}' — {mrec.get('title')}]:\n{mrec.get('content', '')[:6000]}"})
                loaded_any = True

        for sq in tags.get("search_files", [])[:3]:
            key = ("sf", sq.lower())
            if key in executed_keys:
                continue
            executed_keys.add(key)
            yield ("status", "Sohbet geçmişindeki dosyalar aranıyor...")
            tool_parts.append({"type": "text", "text": attachment_store.search_session_files(chat, sq)})
            loaded_any = True

        for ls_spec in tags.get("list_files", [])[:3]:
            key = ("lf", ls_spec.lower())
            if key in executed_keys:
                continue
            executed_keys.add(key)
            yield ("status", "Sohbet dosya dizini listeleniyor...")
            tool_parts.append({"type": "text", "text": attachment_store.list_session_files(chat, ls_spec)})
            loaded_any = True

        if label_obs:
            for l_ob in label_obs:
                tool_parts.append({"type": "text", "text": l_ob})

        if app_mode and local_fs_state is not None and has_lfs_code:
            yield ("status", "Cihaz klasörü analiz ediliyor / güncelleniyor...")
            obs_lfs, new_ops, lfs_fail = local_fs_tools.execute_local_fs_tools(local_fs_state, lfs_parsed)
            for l_op in new_ops:
                yield ("local_fs_op", l_op)
            for ob_t in obs_lfs:
                tool_parts.append({"type": "text", "text": ob_t})
            if lfs_fail:
                pass_had_failures = True
            if obs_lfs:
                loaded_any = True

        if app_mode and local_fs_state is not None and lfs_fetch_medias:
            for mu, mtitle in lfs_fetch_medias[:4]:
                key = ("fm", mu)
                if key in executed_keys:
                    continue
                executed_keys.add(key)
                yield ("status", "Medya/dosya cihaz belleği için hazırlanıyor...")
                rmeta, rerr = local_fs_tools.probe_remote_media_meta(
                    mu, suggested_title=mtitle,
                    requests_mod=requests, safe_url_fn=_is_safe_public_url,
                    referer_fn=_resolve_image_referer
                )
                if rmeta:
                    local_fs_state.setdefault("relay_files", []).append(rmeta)
                    yield ("local_relay_file", rmeta)
                    tool_parts.append({"type": "text", "text": f"[FETCH_MEDIA '{mu}']: Verified and relaying '{rmeta.get('filename')}' ({rmeta.get('kind')}) straight to device RAM (zero server storage)."})
                else:
                    pass_had_failures = True
                    tool_parts.append({"type": "text", "text": f"[FETCH_MEDIA '{mu}' FAILED]: {rerr or 'Unavailable'}"})
                loaded_any = True

        if not loaded_any:
            break
        had_discovery_in_turn = True

        if (tags["read_files"] or tags["read_memories"] or tags.get("search_files") or tags.get("list_files")) and not (tags["image_searches"] or tags["web_searches"] or tags["firecrawl_urls"] or tags["fetch_urls"] or tags["inspect_images"] or has_lfs_code):
            yield ("status", "Reading memory / session file...")

        has_lfs_reads = bool(has_lfs_code and (lfs_parsed.get("fs_searches") or lfs_parsed.get("fs_reads") or lfs_parsed.get("fs_lists")))
        has_lfs_writes = bool(has_lfs_code and (lfs_parsed.get("fs_writes") or lfs_parsed.get("fs_patches") or lfs_parsed.get("fs_mkdirs") or lfs_parsed.get("fs_deletes")))

        if retries_left <= 0:
            hdr_txt = (
                "Tool pass complete. Do NOT emit discovery tool tags again. "
                "Reply cleanly to the user with what was completed/verified, or honestly note any failed sources."
            )
        elif pass_had_failures:
            hdr_txt = (
                f"Some tool calls above failed or returned empty (up to {retries_left} step(s) left). "
                "If you still need verified results, try a smarter refined query or different authoritative domain/path now; "
                "otherwise answer directly with what succeeded and briefly tell the user what failed."
            )
        elif tags["inspect_images"]:
            hdr_txt = (
                f"Inspect the loaded image(s) carefully against your anchor reference and the user's request ({retries_left} step(s) left). "
                "For a person/account: verify exact facial identity & features — reject namesakes, lookalikes, or AI fakes. "
                "For products, vehicles, characters, or places: verify exact model, variant, design, and authenticity. "
                "If this was your baseline anchor image, now run a refined search and verify candidates with [INSPECT_IMAGE: https://...]. "
                "If candidates matched, attach ONLY the verified ones via [ATTACH_IMAGE: https://exact-url | Short Caption]. "
                "If any candidate did NOT match, do NOT attach it — immediately refine your query/source and inspect better candidates."
            )
        elif has_lfs_reads and not has_lfs_writes:
            hdr_txt = (
                f"Local device folder search/read output returned above ({retries_left} step(s) left). "
                "Inspect the exact lines and apply targeted edits via [FS_PATCH: path]...[/FS_PATCH], create/update files via [FS_WRITE: path]...[/FS_WRITE], "
                "or answer the user directly."
            )
        elif has_lfs_writes:
            hdr_txt = (
                "Local device folder edits above have been applied and synced to the user's device. "
                "Give a clear, concise summary to the user (or inspect/patch more files only if further changes are still needed — do NOT rewrite files already saved)."
            )
        elif pass_found_candidate_imgs:
            hdr_txt = (
                f"Candidate image URLs returned above ({retries_left} step(s) left). "
                "If the user asked about a specific person/account, specific product/model/variant, character, or more photos matching a chat/reference image: "
                "FIRST check/load an anchor ([READ_FILE: file_id] or [INSPECT_IMAGE: ...]) and visually verify top candidate URLs with [INSPECT_IMAGE: https://...] BEFORE attaching. "
                "For generic non-specific photos or already-verified anchors, attach 1-4 best via [ATTACH_IMAGE: https://exact-url | Short Caption]. Do NOT invent unverified URLs."
            )
        else:
            hdr_txt = (
                "Results returned above. Answer the user directly now "
                "(only call another tool if critical verification/details are still missing)."
            )

        conv_msgs = _compact_tool_loop_messages(
            conv_msgs + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": [{"type": "text", "text": hdr_txt}] + tool_parts}
            ],
            base_conv_len
        )
        usage_p = {}
        meta_p = {"used_model": active_model}
        parts_p = []
        yield ("reset_stream", True)
        for item_p in _stream_llm_with_vision_fallback(
            conv_msgs,
            active_model,
            temperature=temperature,
            max_tokens=max_tokens,
            venice_params_override=venice_override,
            usage_out=usage_p,
            meta_out=meta_p,
            reasoning_level=reasoning_level,
            yield_structured=True
        ):
            if stop_event is not None and stop_event.is_set():
                yield ("stopped", True)
                return
            if meta_p.get("needs_reset"):
                meta_p["needs_reset"] = False
                parts_p.clear()
                yield ("reset_stream", True)
            kind_p, txt_p = item_p if isinstance(item_p, tuple) else ("content", item_p)
            if kind_p == "reasoning" and txt_p:
                yield ("reasoning_delta", txt_p)
            elif kind_p == "content" and txt_p:
                parts_p.append(txt_p)
                yield ("delta", txt_p)
        active_model = meta_p.get("used_model") or active_model
        reply = sanitize_model_leak(strip_thinking_tags("".join(parts_p))).strip()
        add_in += int(usage_p.get("prompt_tokens") or pricing_engine.estimate_tokens(conv_msgs))
        add_out += int(usage_p.get("completion_tokens") or pricing_engine.estimate_tokens(reply))

    # Execute in-chat Audio / Music / SFX tags on final assistant output
    final_tags = _extract_tool_tags(reply)
    if final_tags.get("tts_speaks") or final_tags.get("generate_musics") or final_tags.get("generate_sfx"):
        v_key_aud = _get_venice_api_key()
        v_base_aud = DB["settings"].get("api_base_url", "https://api.venice.ai/api/v1")
        for tts_req in (final_tags.get("tts_speaks") or [])[:2]:
            yield ("status", "Ses sentezleniyor (TTS)...")
            tts_m = (
                next((m for m in DB["models"] if m.get("type") == "tts" and m.get("active", True)), None)
                or {"id": "tts-kokoro", "name": "Aethel Voice Lite", "api_model_id": "tts-kokoro", "type": "tts", "capabilities": {"voices": ["af_sky"]}}
            )
            ok_q, err_q = preflight_check_credit(user, tts_m, feature_key="audio_tts")
            if ok_q:
                try:
                    a_bytes, a_mime, a_ext, a_chars = audio_engine.generate_tts(
                        v_key_aud, tts_m, tts_req.get("text", ""), voice=tts_req.get("voice"), base_url=v_base_aud
                    )
                    _, out_a = _persist_audio_output(user, a_bytes, a_ext, a_mime, tts_req.get("text", "")[:90], tts_m.get("name"), mode="tts", chat=chat)
                    c_a, u_a = pricing_engine.calculate_audio_charge(tts_m, DB, chars=a_chars)
                    atomic_charge_credits(user["username"], c_a, log_entry={"model": tts_m.get("name"), "api_model_id": tts_m.get("api_model_id"), "action": "audio_tts_chat", "media_count": 1, "raw_usd_cost": u_a})
                    pre_generated_files.append(out_a)
                except Exception as exc_a:
                    reply += f"\n\n*(Ses üretimi hatası: {sanitize_user_error(exc_a)})*"
            else:
                reply += f"\n\n*({err_q})*"

        for mus_req in (final_tags.get("generate_musics") or [])[:1]:
            yield ("status", "Müzik besteleniyor...")
            mus_m = (
                next((m for m in DB["models"] if m.get("type") == "music" and m.get("active", True) and not (m.get("capabilities") or {}).get("voice_changer") and not (m.get("capabilities") or {}).get("is_sfx")), None)
                or {"id": "ace-step-15", "name": "Aethel Beat Studio", "api_model_id": "ace-step-15", "type": "music", "capabilities": {"duration_options": [60, 90, 120, 150, 180, 210], "supports_force_instrumental": True}}
            )
            ok_q, err_q = preflight_check_credit(user, mus_m, feature_key="audio_music")
            if ok_q:
                try:
                    a_bytes, a_mime, a_ext, used_d = audio_engine.generate_music_or_sfx(
                        v_key_aud, mus_m, mus_req.get("prompt", ""),
                        duration_seconds=mus_req.get("duration"),
                        force_instrumental=mus_req.get("instrumental", False),
                        lyrics=mus_req.get("lyrics"), base_url=v_base_aud
                    )
                    _, out_a = _persist_audio_output(user, a_bytes, a_ext, a_mime, mus_req.get("prompt", "")[:90], mus_m.get("name"), mode="music", chat=chat)
                    c_a, u_a = pricing_engine.calculate_audio_charge(mus_m, DB, duration_seconds=(used_d or 60), units=1)
                    atomic_charge_credits(user["username"], c_a, log_entry={"model": mus_m.get("name"), "api_model_id": mus_m.get("api_model_id"), "action": "audio_music_chat", "media_count": 1, "raw_usd_cost": u_a})
                    pre_generated_files.append(out_a)
                except Exception as exc_a:
                    reply += f"\n\n*(Müzik üretimi hatası: {sanitize_user_error(exc_a)})*"
            else:
                reply += f"\n\n*({err_q})*"

        for sfx_req in (final_tags.get("generate_sfx") or [])[:2]:
            yield ("status", "Ses efekti üretiliyor...")
            sfx_m = (
                next((m for m in DB["models"] if m.get("type") == "music" and m.get("active", True) and (m.get("capabilities") or {}).get("is_sfx")), None)
                or {"id": "elevenlabs-sound-effects-v2", "name": "Sound Effects", "api_model_id": "elevenlabs-sound-effects-v2", "type": "music", "capabilities": {"is_sfx": True, "min_duration": 1, "max_duration": 22}}
            )
            ok_q, err_q = preflight_check_credit(user, sfx_m, feature_key="audio_music")
            if ok_q:
                try:
                    a_bytes, a_mime, a_ext, used_d = audio_engine.generate_music_or_sfx(
                        v_key_aud, sfx_m, sfx_req.get("prompt", ""),
                        duration_seconds=sfx_req.get("duration") or 5, base_url=v_base_aud
                    )
                    _, out_a = _persist_audio_output(user, a_bytes, a_ext, a_mime, sfx_req.get("prompt", "")[:90], sfx_m.get("name"), mode="sfx", chat=chat)
                    c_a, u_a = pricing_engine.calculate_audio_charge(sfx_m, DB, duration_seconds=(used_d or 5), units=1)
                    atomic_charge_credits(user["username"], c_a, log_entry={"model": sfx_m.get("name"), "api_model_id": sfx_m.get("api_model_id"), "action": "audio_sfx_chat", "media_count": 1, "raw_usd_cost": u_a})
                    pre_generated_files.append(out_a)
                except Exception as exc_a:
                    reply += f"\n\n*(Ses efekti hatası: {sanitize_user_error(exc_a)})*"
            else:
                reply += f"\n\n*({err_q})*"

    reply = _strip_non_agent_status_tags(reply)
    yield ("result", (reply, active_model, add_in, add_out, discovered_image_urls, pre_generated_files, None, media_already_processed, image_cache, inspected_any))



@app.route("/api/assistant/send/stream", methods=["POST"])
@login_required
def api_assistant_send_stream():
    user = get_current_user()
    data = request.json or {}
    chat_id = data.get("chat_id")
    content = (data.get("content") or "").strip()
    attachments = data.get("attachments") if isinstance(data.get("attachments"), list) else []
    referenced_file_ids = data.get("referenced_file_ids") if isinstance(data.get("referenced_file_ids"), list) else []
    model_id = data.get("model_id")
    code_mode = bool(data.get("code_mode", False))
    web_search = bool(data.get("web_search", False))
    auto_media = bool(data.get("auto_media", False))
    subject_memory = bool(data.get("subject_memory", (user.get("preferences") or {}).get("ast_subject_memory", True)))
    reasoning_level = subscription_engine.clamp_reasoning_level(
        user, DB, data.get("reasoning_level") or (5 if data.get("agent_mode") else 2)
    )
    app_mode = bool(data.get("app_mode", False))
    image_detail = (data.get("image_detail") or "auto").strip()
    context_limit = min(max(int(data.get("context_limit") or 16384), 4096), 131072)
    workspace_files = data.get("workspace_files") if isinstance(data.get("workspace_files"), dict) else None
    active_file = (data.get("active_file") or "").strip()
    local_fs_state = None
    if app_mode:
        local_fs_state = local_fs_tools.init_local_fs_state(
            data.get("local_project_name"),
            data.get("local_project_list"),
            data.get("local_project_files"),
        )
        workspace_files = None
    custom_system = (data.get("system_prompt") or "").strip()
    temperature = data.get("temperature")
    max_tokens = data.get("max_tokens")
    if max_tokens is None and (code_mode or reasoning_level >= 4 or app_mode):
        max_tokens = 4096

    if not content and not attachments and not referenced_file_ids:
        return jsonify({"error": "Please enter a message or attach a file."}), 400

    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m["type"] == "chat"), None)
        or next((m for m in DB["models"] if m["type"] == "chat" and m.get("active", True)), None)
    )
    if not model_obj:
        return jsonify({"error": "No active chat model found."}), 400

    ok, err = preflight_check_credit(user, model_obj, min_credits=1, reasoning_level=reasoning_level)
    if not ok:
        return jsonify({"error": sanitize_user_error(err)}), 403

    chat = DB["assistant_chats"].get(chat_id) if chat_id else None
    if chat and chat["user"] != user["username"] and user.get("role") != "admin":
        return jsonify({"error": "You do not have access to this chat."}), 403

    if not chat:
        chat_id = "ast_" + uuid.uuid4().hex[:8]
        title_src = content or (attachments[0].get("name", "File Analysis") if attachments else "New Chat")
        chat = {
            "id": chat_id,
            "user": user["username"],
            "title": str(title_src)[:32],
            "messages": [],
            "session_files": [],
            "workspace_files": (workspace_files or {}) if not app_mode else {},
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        DB["assistant_chats"][chat_id] = chat
    elif workspace_files is not None and not app_mode:
        chat["workspace_files"] = workspace_files

    api_user_content = prepare_assistant_turn_payload(
        user, chat, content, attachments,
        image_detail=image_detail,
        referenced_file_ids=referenced_file_ids
    )
    is_admin_snap = (user.get("role") == "admin")
    avail_audio = [
        pricing_engine.sanitize_model_for_client(m, is_admin=is_admin_snap)
        for m in DB.get("models", [])
        if m.get("active", True) and m.get("type") in ("tts", "asr", "music")
    ]
    sys_prompt = build_assistant_system_prompt(
        code_mode=code_mode,
        workspace_files=(None if app_mode else (chat.get("workspace_files") or workspace_files)),
        active_file=active_file,
        custom_system=custom_system,
        model_name=model_obj.get("name", "Assistant"),
        auto_media=auto_media,
        chat=chat,
        app_mode=app_mode,
        local_fs_state=local_fs_state,
        reasoning_level=reasoning_level,
        available_audio_models=avail_audio,
        user=user,
        subject_memory=subject_memory,
    )
    if web_search:
        ws_ctx = build_web_search_context(content)
        sys_prompt += ws_ctx
        save_chat_memory_artifact(chat, "web_search", content[:80] or "Web Search", ws_ctx)
    prompt_msgs = build_assistant_prompt_messages(
        sys_prompt, chat["messages"],
        last_user_api_content=api_user_content,
        context_limit=context_limit
    )
    venice_override = build_assistant_venice_params(web_search=web_search)

    uname_snap = user["username"]
    prompt_est_tokens = pricing_engine.estimate_tokens(prompt_msgs)
    stream_id, stop_event = register_active_stream(uname_snap, chat_id=chat_id)

    def _on_ast_stopped_drain(used_m, final_usage, full_upstream_txt, full_upstream_reason):
        m_used = used_m or model_obj
        in_t = int((final_usage or {}).get("prompt_tokens") or prompt_est_tokens)
        out_t = int(
            (final_usage or {}).get("completion_tokens")
            or pricing_engine.estimate_tokens((full_upstream_txt or "") + "\n" + (full_upstream_reason or ""))
        )
        r_tok = int((final_usage or {}).get("reasoning_tokens") or 0)
        c_cr, r_usd = pricing_engine.calculate_token_charge(m_used, in_t, out_t, DB)
        atomic_charge_credits(uname_snap, c_cr, log_entry={
            "model": m_used["name"], "api_model_id": m_used["api_model_id"],
            "action": "assistant_stopped_drain", "input_tokens": in_t, "output_tokens": out_t,
            "reasoning_tokens": r_tok, "raw_usd_cost": r_usd
        })

    def generate():
        full_reply = []
        full_reasoning = []
        usage_out = {}
        meta_out = {"used_model": model_obj}
        total_in = 0
        total_out = 0
        total_reason_tok = 0
        active_model = model_obj
        was_stopped = False
        try:
            yield f"data: {json.dumps({'stream_id': stream_id, 'chat_id': chat_id, 'reasoning_level': reasoning_level}, ensure_ascii=False)}\n\n"
            active_prompt_msgs = prompt_msgs
            if _should_run_multi_agent_reasoning(content, reasoning_level):
                for r_kind, r_payload in _run_multi_agent_reasoning_pipeline(
                    content, prompt_msgs, model_obj, reasoning_level=reasoning_level, stop_event=stop_event
                ):
                    if stop_event.is_set() or r_kind == "stopped":
                        was_stopped = True
                        break
                    if r_kind == "status":
                        yield f"data: {json.dumps({'status': r_payload}, ensure_ascii=False)}\n\n"
                    elif r_kind == "reasoning_delta" and r_payload:
                        full_reasoning.append(r_payload)
                        yield f"data: {json.dumps({'reasoning_delta': r_payload}, ensure_ascii=False)}\n\n"
                    elif r_kind == "result" and isinstance(r_payload, dict):
                        total_in += int(r_payload.get("in_tokens") or 0)
                        total_out += int(r_payload.get("out_tokens") or 0)
                        total_reason_tok += int(r_payload.get("out_tokens") or 0)
                        if r_payload.get("brief"):
                            active_prompt_msgs = _inject_reasoning_brief_into_messages(prompt_msgs, r_payload["brief"], reasoning_level=reasoning_level)

            if not was_stopped:
                for kind, payload in run_drainable_llm_stream(
                    active_prompt_msgs,
                    model_obj,
                    stop_event=stop_event,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    venice_params_override=venice_override,
                    usage_out=usage_out,
                    meta_out=meta_out,
                    reasoning_level=reasoning_level,
                    on_stopped_drain=_on_ast_stopped_drain
                ):
                    if kind == "reset_stream":
                        full_reply.clear()
                        full_reasoning.clear()
                        yield f"data: {json.dumps({'reset_stream': True}, ensure_ascii=False)}\n\n"
                    elif kind == "stopped":
                        was_stopped = True
                        break
                    elif kind == "reasoning" and payload:
                        full_reasoning.append(payload)
                        yield f"data: {json.dumps({'reasoning_delta': payload}, ensure_ascii=False)}\n\n"
                    elif kind == "content" and payload:
                        full_reply.append(payload)
                        yield f"data: {json.dumps({'delta': payload}, ensure_ascii=False)}\n\n"

            active_model = meta_out.get("used_model") or model_obj
            raw_joined = "".join(full_reply)
            reply = sanitize_model_leak(strip_thinking_tags(raw_joined)).strip()
            reason_txt = sanitize_model_leak("".join(full_reasoning)).strip()

            if was_stopped:
                reply, qcards_partial = _extract_and_strip_ask_user_tags(reply)
                reply = _strip_non_agent_status_tags(reply)
                if reply or reason_txt:
                    msg_obj = {"role": "assistant", "content": reply or "(Akış durduruldu)", "stopped": True}
                    if reason_txt:
                        msg_obj["reasoning_content"] = reason_txt
                    if qcards_partial:
                        msg_obj["interactive_questions"] = qcards_partial
                    chat["messages"].append(msg_obj)
                else:
                    if chat.get("messages"):
                        chat["messages"].pop()
                chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                save_db()
                u_now = DB["users"].get(uname_snap)
                yield f"data: {json.dumps({'stopped': True, 'chat': _client_chat_snapshot(chat), 'quota': subscription_engine.get_user_quota_summary(u_now, DB, include_internal=is_admin_snap)}, ensure_ascii=False)}\n\n"
                return

            total_in += int(usage_out.get("prompt_tokens") or prompt_est_tokens)
            total_out += int(usage_out.get("completion_tokens") or pricing_engine.estimate_tokens(reply))
            total_reason_tok += int(usage_out.get("reasoning_tokens") or 0)

            discovered_image_urls = []
            pre_generated_files = []
            media_already_processed = False
            image_cache = {}
            inspected_any = False
            tool_max_passes = 8 if reasoning_level >= 5 else 6
            for kind, payload in _run_non_agent_tool_passes(
                user, chat, prompt_msgs, reply, active_model,
                temperature=temperature, max_tokens=max_tokens,
                venice_override=venice_override, image_detail=image_detail,
                max_passes=tool_max_passes, user_query=content, auto_media=auto_media,
                app_mode=app_mode, local_fs_state=local_fs_state,
                reasoning_level=reasoning_level, stop_event=stop_event
            ):
                if stop_event.is_set() or kind == "stopped":
                    was_stopped = True
                    break
                if kind == "status":
                    yield f"data: {json.dumps({'status': payload}, ensure_ascii=False)}\n\n"
                elif kind == "local_fs_op":
                    yield f"data: {json.dumps({'local_fs_op': payload}, ensure_ascii=False)}\n\n"
                elif kind == "local_relay_file":
                    yield f"data: {json.dumps({'local_relay_file': payload}, ensure_ascii=False)}\n\n"
                elif kind == "reset_stream":
                    yield f"data: {json.dumps({'reset_stream': True}, ensure_ascii=False)}\n\n"
                elif kind == "reasoning_delta":
                    full_reasoning.append(payload)
                    yield f"data: {json.dumps({'reasoning_delta': payload}, ensure_ascii=False)}\n\n"
                elif kind == "delta":
                    yield f"data: {json.dumps({'delta': payload}, ensure_ascii=False)}\n\n"
                elif kind == "result":
                    reply, active_model, add_in, add_out, discovered_image_urls, pre_generated_files, _, media_already_processed, image_cache, inspected_any = payload
                    total_in += add_in
                    total_out += add_out

            reason_txt = sanitize_model_leak("".join(full_reasoning)).strip()
            if was_stopped:
                reply = _strip_non_agent_status_tags(reply)
                if reply or pre_generated_files:
                    msg_obj = {"role": "assistant", "content": reply or "(Akış durduruldu)", "stopped": True}
                    if pre_generated_files:
                        msg_obj["generated_files"] = list(pre_generated_files)
                    if reason_txt:
                        msg_obj["reasoning_content"] = reason_txt
                    chat["messages"].append(msg_obj)
                chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                save_db()
                u_now = DB["users"].get(uname_snap)
                yield f"data: {json.dumps({'stopped': True, 'chat': _client_chat_snapshot(chat), 'quota': subscription_engine.get_user_quota_summary(u_now, DB, include_internal=is_admin_snap)}, ensure_ascii=False)}\n\n"
                return

            # Uncensored fallback check if response refused/censored
            if reply and _get_ordered_uncensored_fallback_models(exclude_model_obj=active_model) and _judge_is_refusal(content, reply):
                yield f"data: {json.dumps({'status': 'Filtre tespit edildi — filtresiz yedek modele geçiliyor...'}, ensure_ascii=False)}\n\n"
                fb_reply, fb_usage, fb_model = _run_uncensored_fallback_chain(
                    prompt_msgs, active_model, content,
                    temperature=temperature, max_tokens=max_tokens,
                    venice_params_override=venice_override
                )
                if fb_reply and fb_model:
                    reply = fb_reply
                    active_model = fb_model
                    media_already_processed = False
                    total_in += int((fb_usage or {}).get("prompt_tokens") or 0)
                    total_out += int((fb_usage or {}).get("completion_tokens") or 0)
                    yield f"data: {json.dumps({'reset_stream': True}, ensure_ascii=False)}\n\n"
                    yield f"data: {json.dumps({'delta': reply}, ensure_ascii=False)}\n\n"

            reply, interactive_questions = _extract_and_strip_ask_user_tags(reply)
            u_mem_ref = DB["users"].get(uname_snap)
            reply, memory_warning = _extract_and_apply_assistant_memory_tags(u_mem_ref, reply)

            has_local_outputs = bool(local_fs_state and (local_fs_state.get("relay_files") or local_fs_state.get("ops")))
            if not reply and not pre_generated_files and not has_local_outputs and not interactive_questions and reason_txt:
                yield f"data: {json.dumps({'status': 'Finalizing answer...'}, ensure_ascii=False)}\n\n"
                try:
                    cont_msgs = list(prompt_msgs) + [
                        {"role": "assistant", "content": f"<think>\n{reason_txt[:2200]}\n</think>"},
                        {"role": "user", "content": "Your thinking phase is done. Now write ONLY your complete, formatted final response directly for the user (outside any <think> tags; do NOT repeat your reasoning)."}
                    ]
                    cont_usage = {}
                    cont_parts = []
                    for c_kind, c_val in run_drainable_llm_stream(
                        cont_msgs,
                        active_model,
                        stop_event=stop_event,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        venice_params_override=venice_override,
                        usage_out=cont_usage,
                        reasoning_level=1,
                    ):
                        if c_kind == "content" and c_val:
                            cont_parts.append(c_val)
                            yield f"data: {json.dumps({'delta': c_val}, ensure_ascii=False)}\n\n"
                    total_in += int(cont_usage.get("prompt_tokens") or 0)
                    total_out += int(cont_usage.get("completion_tokens") or 0)
                    cand_reply = sanitize_model_leak(strip_thinking_tags("".join(cont_parts))).strip()
                    if cand_reply:
                        cand_reply, interactive_questions = _extract_and_strip_ask_user_tags(cand_reply)
                        cand_reply, mem_w2 = _extract_and_apply_assistant_memory_tags(u_mem_ref, cand_reply)
                        if mem_w2 and not memory_warning:
                            memory_warning = mem_w2
                        reply = cand_reply
                except Exception:
                    pass
                if not reply and reason_txt:
                    reply = reason_txt
                    reason_txt = ""
                    yield f"data: {json.dumps({'delta': reply}, ensure_ascii=False)}\n\n"

            if not reply and not pre_generated_files and not has_local_outputs and not interactive_questions:
                log_api_error(
                    source="chat_empty_reply",
                    status_code=200,
                    raw_error="Model returned 0 content and 0 reasoning tokens after recovery.",
                    model_id=(active_model or {}).get("api_model_id", ""),
                    username=uname_snap,
                )
                if chat.get("messages"):
                    chat["messages"].pop()
                yield f"data: {json.dumps({'error': 'Model returned an empty response. No quota was deducted.'}, ensure_ascii=False)}\n\n"
                return

            if total_in <= 0:
                total_in = max(1, int(prompt_est_tokens or 1))
            if total_out <= 0:
                total_out = max(1, int(pricing_engine.estimate_tokens((reply or "") + "\n" + (reason_txt or "")) or 1))

            charge_credits, raw_usd = pricing_engine.calculate_token_charge(active_model, total_in, total_out, DB)
            if raw_usd <= 0.0:
                cfg_p = pricing_engine.get_pricing_config(DB)
                denom_p = max(1.0, float(cfg_p["credit_per_usd"]) * max(1.0, float(cfg_p["profit_margin"])))
                raw_usd = max(0.00005, float(charge_credits or 1) / denom_p)
            _, _, new_bal = atomic_charge_credits(uname_snap, charge_credits, log_entry={
                "model": active_model["name"], "api_model_id": active_model["api_model_id"],
                "action": "assistant_chat", "input_tokens": total_in, "output_tokens": total_out,
                "reasoning_tokens": total_reason_tok, "raw_usd_cost": raw_usd
            })

            generated_files = list(pre_generated_files or [])
            reply_upper = (reply or "").upper()
            has_web_img_tag = _reply_needs_web_image_processing(
                reply, discovered_image_urls, content,
                allow_blind_discovered_fallback=(not inspected_any)
            )
            has_media_tag = any(tag in reply_upper for tag in ("GENERATE_IMAGE", "GENERATE_VIDEO", "GENERATE_PDF", "EDIT_IMAGE", "UPSCALE_IMAGE"))
            if auto_media and not has_media_tag and not has_web_img_tag and not generated_files and not has_local_outputs:
                recovered = _maybe_recover_hallucinated_image_tag(content, reply, chat=chat)
                if recovered:
                    reply = recovered
                    has_media_tag = True
            if not auto_media and not generated_files and not has_local_outputs:
                reply = _append_auto_media_off_notice_if_fake(reply, auto_media=auto_media, has_files=bool(generated_files))
            if (not media_already_processed and has_web_img_tag) or (auto_media and has_media_tag):
                for kind, payload in process_assistant_auto_media(
                    user, chat, reply,
                    discovered_image_urls=discovered_image_urls,
                    user_query=content,
                    image_cache=image_cache,
                    allow_blind_discovered_fallback=(not inspected_any)
                ):
                    if kind == "status":
                        yield f"data: {json.dumps({'status': payload}, ensure_ascii=False)}\n\n"
                    elif kind == "result":
                        reply, extra_files = payload
                        generated_files.extend(extra_files)
                new_bal = int(DB["users"].get(uname_snap, {}).get("credits", new_bal))

            if app_mode and local_fs_state is not None:
                for f_op in local_fs_tools.extract_fenced_workspace_ops(reply, local_fs_state):
                    yield f"data: {json.dumps({'local_fs_op': f_op}, ensure_ascii=False)}\n\n"
            reply = _strip_non_agent_status_tags(reply)
            if not reply:
                if local_fs_state and local_fs_state.get("relay_files"):
                    reply = "Media/file(s) routed to device memory."
                elif local_fs_state and local_fs_state.get("ops"):
                    reply = "Device folder updated."
                elif interactive_questions:
                    reply = "Please choose your options before continuing:"

            if interactive_questions:
                yield f"data: {json.dumps({'interactive_questions': interactive_questions}, ensure_ascii=False)}\n\n"

            msg_obj = {"role": "assistant", "content": reply}
            if reason_txt:
                msg_obj["reasoning_content"] = reason_txt
                msg_obj["reasoning_level"] = reasoning_level
            if interactive_questions:
                msg_obj["interactive_questions"] = interactive_questions
            if generated_files:
                msg_obj["generated_files"] = generated_files
            if local_fs_state and local_fs_state.get("relay_files"):
                msg_obj["local_relay_files"] = local_fs_state["relay_files"]
            chat["messages"].append(msg_obj)
            chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if not chat.get("title_manual") and not chat.get("title_ai_done") and len(chat["messages"]) <= 2:
                smart_title = _generate_smart_chat_title(content, reply)
                if smart_title:
                    chat["title"] = smart_title
                chat["title_ai_done"] = True
            save_db()
            u_now = DB["users"].get(uname_snap)
            quota_now = subscription_engine.get_user_quota_summary(u_now, DB, include_internal=is_admin_snap)
            done_payload = {
                "done": True,
                "chat": _client_chat_snapshot(chat),
                "quota": quota_now,
                "credits": new_bal if is_admin_snap else None,
            }
            if isinstance(u_now, dict) and isinstance(u_now.get("assistant_memory"), dict):
                done_payload["assistant_memory"] = u_now["assistant_memory"]
            if memory_warning:
                done_payload["memory_warning"] = memory_warning
            yield f"data: {json.dumps(done_payload, ensure_ascii=False)}\n\n"
        except Exception as e:
            if chat.get("messages"):
                chat["messages"].pop()
            yield f"data: {json.dumps({'error': sanitize_user_error(e)}, ensure_ascii=False)}\n\n"
        finally:
            unregister_active_stream(stream_id)

    return Response(generate(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/api/assistant/send", methods=["POST"])
@login_required
def api_assistant_send():
    user = get_current_user()
    data = request.json or {}
    chat_id = data.get("chat_id")
    content = (data.get("content") or "").strip()
    attachments = data.get("attachments") if isinstance(data.get("attachments"), list) else []
    referenced_file_ids = data.get("referenced_file_ids") if isinstance(data.get("referenced_file_ids"), list) else []
    model_id = data.get("model_id")
    code_mode = bool(data.get("code_mode", False))
    web_search = bool(data.get("web_search", False))
    image_detail = (data.get("image_detail") or "auto").strip()
    workspace_files = data.get("workspace_files") if isinstance(data.get("workspace_files"), dict) else None
    active_file = (data.get("active_file") or "").strip()
    custom_system = (data.get("system_prompt") or "").strip()
    temperature = data.get("temperature")
    max_tokens = data.get("max_tokens")
    if max_tokens is None and code_mode:
        max_tokens = 4096

    if not content and not attachments:
        return jsonify({"error": "Please enter a message or attach a file."}), 400

    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m["type"] == "chat"), None)
        or next((m for m in DB["models"] if m["type"] == "chat" and m.get("active", True)), None)
    )
    if not model_obj:
        return jsonify({"error": "No active chat model found."}), 400

    ok, err = preflight_check_credit(user, model_obj, min_credits=1)
    if not ok:
        return jsonify({"error": sanitize_user_error(err)}), 403

    chat = DB["assistant_chats"].get(chat_id) if chat_id else None
    if chat and chat["user"] != user["username"] and user.get("role") != "admin":
        return jsonify({"error": "Access denied to this chat."}), 403

    if not chat:
        chat_id = "ast_" + uuid.uuid4().hex[:8]
        title_src = content or (attachments[0].get("name", "File Analysis") if attachments else "New Chat")
        chat = {
            "id": chat_id,
            "user": user["username"],
            "title": str(title_src)[:32],
            "messages": [],
            "session_files": [],
            "workspace_files": workspace_files or {},
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        DB["assistant_chats"][chat_id] = chat
    elif workspace_files is not None:
        chat["workspace_files"] = workspace_files

    api_user_content = prepare_assistant_turn_payload(
        user, chat, content, attachments,
        image_detail=image_detail, referenced_file_ids=referenced_file_ids
    )
    sys_prompt = build_assistant_system_prompt(
        code_mode=code_mode,
        workspace_files=chat.get("workspace_files") or workspace_files,
        active_file=active_file,
        custom_system=custom_system,
        model_name=model_obj.get("name", "Assistant"),
        chat=chat,
        user=user,
        subject_memory=bool(data.get("subject_memory", (user.get("preferences") or {}).get("ast_subject_memory", True))),
    )
    if web_search:
        sys_prompt += build_web_search_context(content)
    prompt_msgs = build_assistant_prompt_messages(sys_prompt, chat["messages"], last_user_api_content=api_user_content)
    venice_override = build_assistant_venice_params(web_search=web_search)

    used_model = model_obj
    try:
        reply, usage, used_model = _call_llm_with_vision_fallback(
            prompt_msgs,
            model_obj,
            temperature=temperature,
            max_tokens=max_tokens,
            venice_params_override=venice_override
        )
        reply = sanitize_model_leak(reply)
        if not (reply or "").strip():
            chat["messages"].pop()
            return jsonify({"error": "Model returned an empty response. No credits charged."}), 502
    except Exception as e:
        chat["messages"].pop()
        return jsonify({"error": sanitize_user_error(e)}), 500

    in_tok = int(usage.get("prompt_tokens") or pricing_engine.estimate_tokens(prompt_msgs))
    out_tok = int(usage.get("completion_tokens") or pricing_engine.estimate_tokens(reply))
    charge_credits, raw_usd = pricing_engine.calculate_token_charge(used_model, in_tok, out_tok, DB)
    chat["messages"].append({"role": "assistant", "content": reply})
    chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _, _, new_bal = atomic_charge_credits(user["username"], charge_credits, log_entry={
        "model": used_model["name"], "api_model_id": used_model["api_model_id"],
        "action": "assistant_chat", "input_tokens": in_tok, "output_tokens": out_tok,
        "raw_usd_cost": raw_usd
    })
    return jsonify({"success": True, "chat": _client_chat_snapshot(chat), "credits": new_bal})


@app.route("/api/assistant/img2img", methods=["POST"])
@login_required
def api_assistant_img2img():
    """Module 5: Quick 1-click Img2Img edit directly inside AI Assistant chat."""
    user = get_current_user()
    data = request.json or {}
    chat_id = data.get("chat_id")
    file_id = (data.get("file_id") or "").strip()
    source_url = (data.get("source_url") or "").strip()
    prompt = (data.get("prompt") or "").strip()
    strength = float(data.get("strength") or 0.65)
    aspect_ratio = (data.get("aspect_ratio") or "1:1").strip()
    model_id = data.get("model_id")

    if not prompt:
        return jsonify({"error": "Edit prompt cannot be empty."}), 400
    chat = DB["assistant_chats"].get(chat_id) if chat_id else None
    if chat and chat["user"] != user["username"] and user.get("role") != "admin":
        return jsonify({"error": "Access denied to this chat."}), 403
    if not chat:
        chat_id = "ast_" + uuid.uuid4().hex[:8]
        chat = {
            "id": chat_id, "user": user["username"], "title": f"Edit: {prompt[:26]}",
            "messages": [], "session_files": [], "workspace_files": {},
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        DB["assistant_chats"][chat_id] = chat

    resolved_src = _resolve_session_image_url(chat, file_id=file_id, source_url=source_url)
    if not resolved_src:
        return jsonify({"error": "Source image not found in this chat."}), 400

    edit_model = _pick_image_model(prefer_edit=True, model_id=model_id)
    if not edit_model:
        return jsonify({"error": "No active image edit model found."}), 400

    est_cr, raw_u = pricing_engine.calculate_media_charge(edit_model, 1, DB, is_edit=True)
    ok_pf, err_pf = preflight_check_credit(user, edit_model, min_credits=est_cr)
    if not ok_pf:
        return jsonify({"error": err_pf}), 403

    img2img_chk = _run_safety_check(
        user,
        surface="assistant_img2img",
        stage="media_input",
        text=prompt,
        context_messages=chat.get("messages", []),
        image_refs=[resolved_src],
    )
    if not img2img_chk.get("allowed", True):
        return jsonify({"error": img2img_chk.get("user_message") or "This image edit violates our safety guidelines."}), 403

    api_key = (DB["settings"].get("venice_api_key") or os.getenv("VENICE_API_KEY", "")).strip()
    if not api_key:
        return jsonify({"error": "AI Engine API key is not configured."}), 400

    endpoint = edit_model.get("endpoint_override") or DB["settings"].get("image_endpoint", "https://api.venice.ai/api/v1/image/generate")
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    try:
        data_url, api_err = smart_generate_image(
            endpoint, headers, edit_model["api_model_id"], prompt, "", aspect_ratio,
            source_media=resolved_src, strength=strength
        )
        if api_err or not data_url:
            return jsonify({"error": api_err or "Img2Img edit failed. No credits charged."}), 400
        img2img_out_chk = _run_safety_check(
            user,
            surface="assistant_img2img",
            stage="media_output",
            text=prompt,
            image_refs=[data_url],
        )
        if not img2img_out_chk.get("allowed", True):
            return jsonify({"error": img2img_out_chk.get("user_message") or "The generated image violated our safety guidelines."}), 403
        media_id, public_url, size_kb = save_media_file_helper(data_url, "image")
    except Exception as e:
        return jsonify({"error": sanitize_user_error(e)}), 500

    raw_bytes = _read_media_bytes_by_url(public_url)
    media_item = {
        "id": media_id, "user": user["username"], "type": "image", "mode": "assistant_img2img",
        "prompt": prompt, "model": edit_model["name"], "aspect_ratio": aspect_ratio,
        "file_path": public_url, "size_kb": size_kb,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    DB.setdefault("media", {})[media_id] = media_item
    sf = attachment_store.register_session_file(
        chat, name=f"edited_{media_id}.png", mime="image/png", kind="image",
        media_url=public_url, raw_bytes=raw_bytes, media_id=media_id,
        title=f"Edited: {prompt[:70]}", summary=prompt[:220], source="img2img"
    )
    chat["messages"].append({"role": "user", "content": f"[Img2Img Edit] {prompt}"})
    chat["messages"].append({
        "role": "assistant",
        "content": f"Image edited with **{edit_model['name']}**.",
        "generated_files": [{
            "id": media_id, "file_id": sf["file_id"], "type": "image", "mode": "img2img",
            "url": public_url, "title": prompt[:70], "size_kb": size_kb
        }]
    })
    chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _, _, new_bal = atomic_charge_credits(user["username"], est_cr, log_entry={
        "model": edit_model["name"], "api_model_id": edit_model["api_model_id"],
        "action": "assistant_img2img", "media_count": 1, "raw_usd_cost": raw_u
    })
    return jsonify({
        "success": True,
        "chat": _client_chat_snapshot(chat),
        "media": media_item | {"preview_url": public_url},
        "credits": new_bal
    })


@app.route("/api/assistant/chats/<chat_id>/import-image", methods=["POST"])
@login_required
def api_assistant_import_image(chat_id):
    """Import a remote or browser-loaded image URL into Aethel media storage and chat session_files so it can be edited or tagged."""
    user = get_current_user()
    chat = DB["assistant_chats"].get(chat_id)
    if not chat or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404

    data = request.json or {}
    raw_url = (data.get("url") or "").strip()
    caption = (data.get("caption") or "").strip()
    data_url_in = (data.get("data_url") or "").strip()

    w_bytes, w_mime, w_data_url, w_err = None, "", "", "No image URL or data provided."
    if data_url_in.startswith("data:image/") and "," in data_url_in:
        try:
            raw_b = base64.b64decode(data_url_in.split(",", 1)[1])
            w_bytes, w_mime, w_data_url, w_err = _decode_and_normalize_image_bytes(raw_b)
        except Exception as e:
            w_err = sanitize_user_error(e)
    elif raw_url:
        w_bytes, w_mime, w_data_url, w_err = fetch_web_image_bytes(raw_url)

    if not w_bytes or not w_data_url:
        return jsonify({"error": w_err or "Could not import image."}), 400

    media_id, public_url, size_kb = save_media_file_helper(w_data_url, "image")
    title_lbl = (caption or os.path.basename(urlparse(raw_url).path) or "Web Image")[:70]
    DB.setdefault("media", {})[media_id] = {
        "id": media_id, "user": user["username"], "type": "image",
        "mode": "web_import", "prompt": title_lbl, "model": "Web Import",
        "file_path": public_url, "size_kb": size_kb,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    sf = attachment_store.register_session_file(
        chat, name=f"web_{media_id}.png", mime=w_mime or "image/png", kind="image",
        media_url=public_url, raw_bytes=w_bytes, media_id=media_id,
        title=title_lbl, source="web_import", source_url=raw_url,
        summary=f"Web image ({title_lbl}) from {(raw_url or 'browser')[:100]}"
    )
    chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_db()
    client_files = attachment_store.sanitize_session_files_for_client(chat)
    sf_client = next((f for f in client_files if f.get("file_id") == sf["file_id"]), {
        "file_id": sf["file_id"], "name": sf["name"], "title": sf.get("title") or title_lbl,
        "kind": "image", "mime": sf["mime"], "media_url": public_url, "size_kb": size_kb
    })
    return jsonify({
        "success": True,
        "file": sf_client,
        "media_id": media_id,
        "media_url": public_url,
        "chat": _client_chat_snapshot(chat)
    })


@app.route("/api/assistant/chats/<chat_id>/files/<file_id>/label", methods=["POST"])
@login_required
def api_assistant_label_session_file(chat_id, file_id):
    user = get_current_user()
    chat = DB["assistant_chats"].get(chat_id)
    if not chat or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404
    data = request.json or {}
    new_title = (data.get("title") or "").strip()[:120]
    if not new_title:
        return jsonify({"error": "Title cannot be empty."}), 400
    rec, err = attachment_store.label_session_file(chat, file_id, new_title)
    if err or not rec:
        return jsonify({"error": err or "File not found."}), 404
    chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_db()
    client_files = attachment_store.sanitize_session_files_for_client(chat)
    sf_client = next((f for f in client_files if f.get("file_id") == rec.get("file_id")), None)
    return jsonify({
        "success": True,
        "file": sf_client,
        "chat": _client_chat_snapshot(chat)
    })


@app.route("/api/assistant/relay-download", methods=["GET", "POST"])
@login_required
def api_assistant_relay_download():
    """
    Zero-storage streaming proxy: relays remote video/PDF/audio/files straight to
    device RAM or download without writing any file bytes to server disk or DB.
    """
    body = request.get_json(silent=True) or {}
    raw_url = (request.args.get("url") or body.get("url") or "").strip()
    req_filename = (request.args.get("filename") or body.get("filename") or "").strip()
    as_attach = str(request.args.get("download") or body.get("download") or "").lower() in ("1", "true", "yes")

    clean_url = _clean_extracted_url(raw_url)
    if not clean_url or not _is_safe_public_url(clean_url):
        return jsonify({"error": "Invalid or restricted media URL."}), 400

    MAX_RELAY_BYTES = 150 * 1024 * 1024
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    site_ref = _resolve_image_referer(clean_url)
    attempts = []
    if site_ref:
        attempts.append({"User-Agent": ua, "Accept": "*/*", "Referer": site_ref})
    attempts.append({"User-Agent": ua, "Accept": "*/*"})

    upstream_resp = None
    last_status = 502
    last_err = "Could not connect to upstream source."
    for hdrs in attempts:
        try:
            r = requests.get(clean_url, headers=hdrs, stream=True, timeout=(12, 60), allow_redirects=True)
            if r.status_code in (200, 206):
                upstream_resp = r
                break
            last_status = r.status_code
            last_err = f"Upstream returned HTTP {r.status_code}."
            r.close()
            if r.status_code not in (401, 403):
                break
        except Exception as e:
            last_err = sanitize_user_error(e)

    if upstream_resp is None:
        return jsonify({"error": last_err}), 403 if last_status in (401, 403) else 502

    final_url = str(getattr(upstream_resp, "url", "") or clean_url)
    if not _is_safe_public_url(final_url):
        try:
            upstream_resp.close()
        except Exception:
            pass
        return jsonify({"error": "Redirect destination blocked by security policy."}), 400

    ctype = str(upstream_resp.headers.get("Content-Type") or "application/octet-stream").split(";")[0].strip()
    cl_hdr = str(upstream_resp.headers.get("Content-Length") or "").strip()
    if cl_hdr.isdigit() and int(cl_hdr) > MAX_RELAY_BYTES:
        try:
            upstream_resp.close()
        except Exception:
            pass
        return jsonify({"error": "Remote file exceeds 150 MB relay limit."}), 413

    out_name = os.path.basename(req_filename) if req_filename else ""
    if not out_name:
        out_name = os.path.basename(urlparse(final_url).path or "") or "aethel_media.bin"
    safe_disp_name = re.sub(r'["\\\r\n;]+', "_", out_name)[:120] or "aethel_media.bin"

    def _stream_chunks():
        sent = 0
        try:
            for chunk in upstream_resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                sent += len(chunk)
                if sent > MAX_RELAY_BYTES:
                    break
                yield chunk
        finally:
            try:
                upstream_resp.close()
            except Exception:
                pass

    disp_type = "attachment" if as_attach else "inline"
    resp_headers = {
        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f'{disp_type}; filename="{safe_disp_name}"',
    }
    if cl_hdr.isdigit():
        resp_headers["Content-Length"] = cl_hdr
    return Response(stream_with_context(_stream_chunks()), content_type=ctype or "application/octet-stream", headers=resp_headers)


@app.route("/api/assistant/chats/<chat_id>/message/<int:msg_idx>", methods=["PUT", "DELETE"])
@login_required
def api_assistant_edit_or_delete_message(chat_id, msg_idx):
    user = get_current_user()
    chat = DB["assistant_chats"].get(chat_id)
    if not chat or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404
    msgs = chat.get("messages", [])
    if msg_idx < 0 or msg_idx >= len(msgs):
        return jsonify({"error": "Message not found."}), 404

    if request.method == "DELETE":
        popped = msgs.pop(msg_idx)
        gen_files = popped.get("generated_files") or []
        rm_fids = {str(g.get("file_id") or "").strip() for g in gen_files if isinstance(g, dict) and g.get("file_id")}
        rm_mids = {str(g.get("id") or "").strip() for g in gen_files if isinstance(g, dict) and g.get("id")}
        if rm_fids or rm_mids:
            sfiles = chat.get("session_files") or []
            kept_sf = []
            for sf in sfiles:
                if not isinstance(sf, dict):
                    continue
                if (sf.get("file_id") and str(sf["file_id"]).strip() in rm_fids) or (sf.get("media_id") and str(sf["media_id"]).strip() in rm_mids):
                    continue
                kept_sf.append(sf)
            chat["session_files"] = kept_sf
            for mid_rm in rm_mids:
                m_obj = DB.get("media", {}).pop(mid_rm, None)
                if m_obj and m_obj.get("file_path"):
                    try:
                        fp_rm = os.path.join(MEDIA_DIR, os.path.basename(clean_media_path(m_obj["file_path"])))
                        if os.path.exists(fp_rm):
                            os.remove(fp_rm)
                    except Exception:
                        pass
        chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        save_db()
        return jsonify({"success": True, "chat": _client_chat_snapshot(chat)})

    data = request.json or {}
    new_content = (data.get("content") or "").strip()
    if not new_content:
        return jsonify({"error": "Message cannot be empty."}), 400
    msgs[msg_idx]["content"] = new_content
    if bool(data.get("trim_after", False)):
        chat["messages"] = msgs[:msg_idx + 1]
    chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_db()
    return jsonify({"success": True, "chat": _client_chat_snapshot(chat)})


@app.route("/api/assistant/chats/<chat_id>/files/<file_id>", methods=["DELETE"])
@login_required
def api_assistant_delete_session_file(chat_id, file_id):
    user = get_current_user()
    chat = DB["assistant_chats"].get(chat_id)
    if not chat or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404
    fid = str(file_id or "").strip()
    if not fid:
        return jsonify({"error": "File ID is required."}), 400

    rm_mids = set()
    sfiles = chat.get("session_files") or []
    new_sf = []
    removed = False
    for sf in sfiles:
        if isinstance(sf, dict) and (str(sf.get("file_id") or "").strip() == fid or str(sf.get("media_id") or "").strip() == fid):
            removed = True
            if sf.get("media_id"):
                rm_mids.add(str(sf["media_id"]).strip())
            continue
        new_sf.append(sf)
    chat["session_files"] = new_sf

    for m in (chat.get("messages") or []):
        gf = m.get("generated_files")
        if isinstance(gf, list) and gf:
            new_gf = []
            for g in gf:
                if isinstance(g, dict) and (str(g.get("file_id") or "").strip() == fid or str(g.get("id") or "").strip() == fid or str(g.get("id") or "").strip() in rm_mids):
                    removed = True
                    if g.get("id"):
                        rm_mids.add(str(g["id"]).strip())
                    continue
                new_gf.append(g)
            m["generated_files"] = new_gf

    for mid_rm in rm_mids:
        m_obj = DB.get("media", {}).pop(mid_rm, None)
        if m_obj and m_obj.get("file_path"):
            try:
                fp_rm = os.path.join(MEDIA_DIR, os.path.basename(clean_media_path(m_obj["file_path"])))
                if os.path.exists(fp_rm):
                    os.remove(fp_rm)
            except Exception:
                pass

    if not removed:
        return jsonify({"error": "File not found."}), 404
    chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_db()
    return jsonify({"success": True, "chat": _client_chat_snapshot(chat)})


@app.route("/api/assistant/chats/<chat_id>/regenerate/stream", methods=["POST"])
@login_required
def api_assistant_regenerate_stream(chat_id):
    user = get_current_user()
    chat = DB["assistant_chats"].get(chat_id)
    if not chat or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404
    if not chat.get("messages"):
        return jsonify({"error": "No messages to regenerate."}), 400

    data = request.json or {}
    model_id = data.get("model_id")
    code_mode = bool(data.get("code_mode", False))
    web_search = bool(data.get("web_search", False))
    auto_media = bool(data.get("auto_media", False))
    subject_memory = bool(data.get("subject_memory", (user.get("preferences") or {}).get("ast_subject_memory", True)))
    agent_mode = bool(data.get("agent_mode", False))
    reasoning_level = subscription_engine.clamp_reasoning_level(
        user, DB, data.get("reasoning_level") or (5 if agent_mode else 2)
    )
    app_mode = bool(data.get("app_mode", False))
    image_detail = (data.get("image_detail") or "auto").strip()
    workspace_files = data.get("workspace_files") if isinstance(data.get("workspace_files"), dict) else None
    active_file = (data.get("active_file") or "").strip()
    local_fs_state = None
    if app_mode:
        local_fs_state = local_fs_tools.init_local_fs_state(
            data.get("local_project_name"),
            data.get("local_project_list"),
            data.get("local_project_files"),
        )
        workspace_files = None
    custom_system = (data.get("system_prompt") or "").strip()
    temperature = data.get("temperature")
    max_tokens = data.get("max_tokens")
    if max_tokens is None and (code_mode or agent_mode or reasoning_level >= 4 or app_mode):
        max_tokens = 4096

    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m["type"] == "chat"), None)
        or next((m for m in DB["models"] if m["type"] == "chat" and m.get("active", True)), None)
    )
    if not model_obj:
        return jsonify({"error": "No active chat model found."}), 400

    ok, err = preflight_check_credit(user, model_obj, min_credits=1, reasoning_level=reasoning_level)
    if not ok:
        return jsonify({"error": sanitize_user_error(err)}), 403

    if chat["messages"][-1].get("role") == "assistant":
        chat["messages"].pop()
    if not chat["messages"]:
        return jsonify({"error": "No user prompt to regenerate."}), 400

    last_user_msg = next((m for m in reversed(chat["messages"]) if m.get("role") == "user"), None)
    last_user_q = (last_user_msg.get("content") or "") if isinstance(last_user_msg, dict) else ""
    last_user_api_content = None
    if isinstance(last_user_msg, dict):
        orig_att_ids = [
            str(a.get("file_id") or "").strip()
            for a in (last_user_msg.get("attachments") or [])
            if isinstance(a, dict) and a.get("file_id")
        ]
        prev_ref_ids = [str(x).strip() for x in (last_user_msg.get("referenced_file_ids") or []) if str(x).strip()]
        regen_ref_ids = attachment_store.detect_referenced_file_ids(
            chat, last_user_q, explicit_ids=orig_att_ids + prev_ref_ids
        )
        if regen_ref_ids:
            attachment_store.ensure_session_files_synced(chat)
            s_by_id = {f["file_id"]: f for f in (chat.get("session_files") or []) if isinstance(f, dict)}
            regen_parts = [{"type": "text", "text": last_user_q or "Analyze the attached files/images."}]
            loaded_regen = []
            for fid in regen_ref_ids:
                frec = s_by_id.get(fid)
                if not frec:
                    continue
                part = attachment_store.load_session_file_for_llm(
                    frec, MEDIA_DIR, get_media_blob_from_pg, image_detail=image_detail
                )
                if part:
                    if frec.get("kind") == "image":
                        tag_lbl = "RE-LOADED SESSION IMAGE" if fid not in orig_att_ids else "ATTACHED IMAGE"
                        ttl_lbl = frec.get("title") or frec.get("name") or fid
                        regen_parts.append({"type": "text", "text": f"[{tag_lbl}: {fid} — {ttl_lbl}]"})
                    regen_parts.append(part)
                    loaded_regen.append(fid)
            if loaded_regen:
                last_user_api_content = regen_parts

    is_admin_regen = (user.get("role") == "admin")
    avail_audio_r = [
        pricing_engine.sanitize_model_for_client(m, is_admin=is_admin_regen)
        for m in DB.get("models", [])
        if m.get("active", True) and m.get("type") in ("tts", "asr", "music")
    ]
    sys_prompt = build_assistant_system_prompt(
        code_mode=code_mode,
        workspace_files=(None if app_mode else (workspace_files or chat.get("workspace_files"))),
        active_file=active_file,
        custom_system=custom_system,
        model_name=model_obj.get("name", "Assistant"),
        auto_media=auto_media,
        chat=chat,
        app_mode=app_mode,
        local_fs_state=local_fs_state,
        reasoning_level=reasoning_level,
        available_audio_models=avail_audio_r,
        user=user,
        subject_memory=subject_memory,
    )
    if web_search:
        ws_ctx = build_web_search_context(last_user_q)
        sys_prompt += ws_ctx
        save_chat_memory_artifact(chat, "web_search", last_user_q[:80] or "Web Search", ws_ctx)
    context_limit = min(max(int(data.get("context_limit") or 16384), 4096), 131072)
    prompt_msgs = build_assistant_prompt_messages(
        sys_prompt, chat["messages"],
        last_user_api_content=last_user_api_content,
        context_limit=context_limit
    )
    venice_override = build_assistant_venice_params(web_search=web_search)

    def generate():
        full_reply = []
        full_reasoning = []
        usage_out = {}
        meta_out = {"used_model": model_obj}
        try:
            if agent_mode:
                reply = ""
                generated_files = []
                in_tok = 0
                out_tok = 0
                active_model = model_obj
                agent_trace = None
                last_user_q = next((m.get("content", "") for m in reversed(chat.get("messages", [])) if m.get("role") == "user"), "")
                for kind, payload in run_assistant_agent_loop(
                    user, chat, prompt_msgs, model_obj,
                    temperature=temperature, max_tokens=max_tokens,
                    venice_override=venice_override, auto_media=auto_media,
                    image_detail=image_detail, user_query_text=last_user_q,
                    app_mode=app_mode, local_fs_state=local_fs_state
                ):
                    if kind == "agent_state":
                        yield f"data: {json.dumps({'agent_state': payload}, ensure_ascii=False)}\n\n"
                    elif kind == "status":
                        yield f"data: {json.dumps({'status': payload}, ensure_ascii=False)}\n\n"
                    elif kind == "local_fs_op":
                        yield f"data: {json.dumps({'local_fs_op': payload}, ensure_ascii=False)}\n\n"
                    elif kind == "local_relay_file":
                        yield f"data: {json.dumps({'local_relay_file': payload}, ensure_ascii=False)}\n\n"
                    elif kind == "result":
                        reply, generated_files, in_tok, out_tok, active_model, agent_trace = payload

                if app_mode and local_fs_state is not None:
                    for f_op in local_fs_tools.extract_fenced_workspace_ops(reply, local_fs_state):
                        yield f"data: {json.dumps({'local_fs_op': f_op}, ensure_ascii=False)}\n\n"
                has_local_ag = bool(local_fs_state and (local_fs_state.get("relay_files") or local_fs_state.get("ops")))
                if not (reply or "").strip() and not generated_files and not has_local_ag:
                    yield f"data: {json.dumps({'error': 'Model returned an empty response. No credits charged.'}, ensure_ascii=False)}\n\n"
                    return
                if not (reply or "").strip() and local_fs_state:
                    if local_fs_state.get("relay_files"):
                        reply = "Media/file(s) routed to device memory."
                    elif local_fs_state.get("ops"):
                        reply = "Device folder updated."
                if reply:
                    yield f"data: {json.dumps({'delta': reply}, ensure_ascii=False)}\n\n"

                charge_credits, raw_usd = pricing_engine.calculate_token_charge(active_model or model_obj, in_tok, out_tok, DB)
                _, _, new_bal = atomic_charge_credits(user["username"], charge_credits, log_entry={
                    "model": (active_model or model_obj)["name"], "api_model_id": (active_model or model_obj)["api_model_id"],
                    "action": "assistant_agent_regen", "input_tokens": in_tok, "output_tokens": out_tok,
                    "raw_usd_cost": raw_usd
                })
                new_bal = int(DB["users"].get(user["username"], {}).get("credits", new_bal))
                msg_obj = {"role": "assistant", "content": reply}
                if generated_files:
                    msg_obj["generated_files"] = generated_files
                if local_fs_state and local_fs_state.get("relay_files"):
                    msg_obj["local_relay_files"] = local_fs_state["relay_files"]
                if agent_trace:
                    msg_obj["agent_trace"] = agent_trace
                chat["messages"].append(msg_obj)
                chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                save_db()
                yield f"data: {json.dumps({'done': True, 'chat': _client_chat_snapshot(chat), 'credits': new_bal, 'last_charge': {'credits': charge_credits if user.get('role') != 'admin' else 0, 'input_tokens': in_tok, 'output_tokens': out_tok, 'model': (active_model or model_obj)['name']}}, ensure_ascii=False)}\n\n"
                return

            regen_user_q = next((m.get("content", "") for m in reversed(chat.get("messages", [])) if m.get("role") == "user"), "")
            active_prompt_msgs = prompt_msgs
            ma_in_tok = 0
            ma_out_tok = 0
            if _should_run_multi_agent_reasoning(regen_user_q, reasoning_level):
                for r_kind, r_payload in _run_multi_agent_reasoning_pipeline(
                    regen_user_q, prompt_msgs, model_obj, reasoning_level=reasoning_level, stop_event=None
                ):
                    if r_kind == "status":
                        yield f"data: {json.dumps({'status': r_payload}, ensure_ascii=False)}\n\n"
                    elif r_kind == "reasoning_delta" and r_payload:
                        full_reasoning.append(r_payload)
                        yield f"data: {json.dumps({'reasoning_delta': r_payload}, ensure_ascii=False)}\n\n"
                    elif r_kind == "result" and isinstance(r_payload, dict):
                        ma_in_tok += int(r_payload.get("in_tokens") or 0)
                        ma_out_tok += int(r_payload.get("out_tokens") or 0)
                        if r_payload.get("brief"):
                            active_prompt_msgs = _inject_reasoning_brief_into_messages(prompt_msgs, r_payload["brief"], reasoning_level=reasoning_level)

            for item in _stream_llm_with_vision_fallback(
                active_prompt_msgs,
                model_obj,
                temperature=temperature,
                max_tokens=max_tokens,
                venice_params_override=venice_override,
                usage_out=usage_out,
                meta_out=meta_out,
                reasoning_level=reasoning_level,
                yield_structured=True,
            ):
                if meta_out.get("needs_reset"):
                    meta_out["needs_reset"] = False
                    full_reply.clear()
                    full_reasoning.clear()
                    yield f"data: {json.dumps({'reset_stream': True}, ensure_ascii=False)}\n\n"
                kind_s, delta_s = item if isinstance(item, tuple) else ("content", item)
                if kind_s == "reasoning" and delta_s:
                    full_reasoning.append(delta_s)
                    yield f"data: {json.dumps({'reasoning_delta': delta_s}, ensure_ascii=False)}\n\n"
                elif delta_s:
                    full_reply.append(delta_s)
                    yield f"data: {json.dumps({'delta': delta_s}, ensure_ascii=False)}\n\n"
            active_model = meta_out.get("used_model") or model_obj
            reply = sanitize_model_leak(strip_thinking_tags("".join(full_reply))).strip()
            reason_txt = sanitize_model_leak("".join(full_reasoning)).strip()
            last_user_q = next((m.get("content", "") for m in reversed(chat.get("messages", [])) if m.get("role") == "user"), "")
            in_tok = int(usage_out.get("prompt_tokens") or pricing_engine.estimate_tokens(active_prompt_msgs)) + ma_in_tok
            out_tok = int(usage_out.get("completion_tokens") or pricing_engine.estimate_tokens(reply)) + ma_out_tok

            discovered_image_urls = []
            pre_generated_files = []
            media_already_processed = False
            image_cache = {}
            inspected_any = False
            for kind, payload in _run_non_agent_tool_passes(
                user, chat, prompt_msgs, reply, active_model,
                temperature=temperature, max_tokens=max_tokens,
                venice_override=venice_override, image_detail=image_detail,
                max_passes=6, user_query=last_user_q, auto_media=auto_media,
                app_mode=app_mode, local_fs_state=local_fs_state,
                reasoning_level=reasoning_level,
            ):
                if kind == "status":
                    yield f"data: {json.dumps({'status': payload}, ensure_ascii=False)}\n\n"
                elif kind == "local_fs_op":
                    yield f"data: {json.dumps({'local_fs_op': payload}, ensure_ascii=False)}\n\n"
                elif kind == "local_relay_file":
                    yield f"data: {json.dumps({'local_relay_file': payload}, ensure_ascii=False)}\n\n"
                elif kind == "reset_stream":
                    yield f"data: {json.dumps({'reset_stream': True}, ensure_ascii=False)}\n\n"
                elif kind == "reasoning_delta":
                    full_reasoning.append(payload)
                    yield f"data: {json.dumps({'reasoning_delta': payload}, ensure_ascii=False)}\n\n"
                elif kind == "delta":
                    yield f"data: {json.dumps({'delta': payload}, ensure_ascii=False)}\n\n"
                elif kind == "result":
                    reply, active_model, add_in, add_out, discovered_image_urls, pre_generated_files, _, media_already_processed, image_cache, inspected_any = payload
                    in_tok += add_in
                    out_tok += add_out

            reason_txt = sanitize_model_leak("".join(full_reasoning)).strip()
            if reply and _get_ordered_uncensored_fallback_models(exclude_model_obj=active_model) and _judge_is_refusal(last_user_q, reply):
                yield f"data: {json.dumps({'status': 'Filtre tespit edildi — filtresiz yedek modele geçiliyor...'}, ensure_ascii=False)}\n\n"
                fb_reply, fb_usage, fb_model = _run_uncensored_fallback_chain(
                    prompt_msgs, active_model, last_user_q,
                    temperature=temperature, max_tokens=max_tokens,
                    venice_params_override=venice_override
                )
                if fb_reply and fb_model:
                    reply = fb_reply
                    active_model = fb_model
                    media_already_processed = False
                    in_tok += int((fb_usage or {}).get("prompt_tokens") or 0)
                    out_tok += int((fb_usage or {}).get("completion_tokens") or 0)
                    yield f"data: {json.dumps({'reset_stream': True}, ensure_ascii=False)}\n\n"
                    yield f"data: {json.dumps({'delta': reply}, ensure_ascii=False)}\n\n"

            has_local_outputs = bool(local_fs_state and (local_fs_state.get("relay_files") or local_fs_state.get("ops")))
            if not reply and not pre_generated_files and not has_local_outputs and reason_txt:
                reply = reason_txt
                reason_txt = ""
                yield f"data: {json.dumps({'delta': reply}, ensure_ascii=False)}\n\n"
            if not reply and not pre_generated_files and not has_local_outputs:
                log_api_error(
                    source="chat_empty_reply",
                    status_code=200,
                    raw_error="Regenerate returned 0 content and 0 reasoning tokens.",
                    model_id=(active_model or {}).get("api_model_id", ""),
                    username=user.get("username", ""),
                )
                yield f"data: {json.dumps({'error': 'Model returned an empty response. No credits charged.'}, ensure_ascii=False)}\n\n"
                return
            charge_credits, raw_usd = pricing_engine.calculate_token_charge(active_model, in_tok, out_tok, DB)
            _, _, new_bal = atomic_charge_credits(user["username"], charge_credits, log_entry={
                "model": active_model["name"], "api_model_id": active_model["api_model_id"],
                "action": "assistant_regen", "input_tokens": in_tok, "output_tokens": out_tok,
                "raw_usd_cost": raw_usd
            })

            generated_files = list(pre_generated_files or [])
            reply_upper = (reply or "").upper()
            has_web_img_tag = _reply_needs_web_image_processing(
                reply, discovered_image_urls, last_user_q,
                allow_blind_discovered_fallback=(not inspected_any)
            )
            has_media_tag = any(tag in reply_upper for tag in ("GENERATE_IMAGE", "GENERATE_VIDEO", "GENERATE_PDF", "EDIT_IMAGE", "UPSCALE_IMAGE"))
            if auto_media and not has_media_tag and not has_web_img_tag and not generated_files and not has_local_outputs:
                last_user_txt = ""
                for _m in reversed(chat.get("messages", [])):
                    if _m.get("role") == "user":
                        last_user_txt = _m.get("content") or ""
                        break
                recovered = _maybe_recover_hallucinated_image_tag(last_user_txt, reply, chat=chat)
                if recovered:
                    reply = recovered
                    has_media_tag = True
            if (not media_already_processed and has_web_img_tag) or (auto_media and has_media_tag):
                for kind, payload in process_assistant_auto_media(
                    user, chat, reply,
                    discovered_image_urls=discovered_image_urls,
                    user_query=last_user_q,
                    image_cache=image_cache,
                    allow_blind_discovered_fallback=(not inspected_any)
                ):
                    if kind == "status":
                        yield f"data: {json.dumps({'status': payload}, ensure_ascii=False)}\n\n"
                    elif kind == "result":
                        reply, extra_files = payload
                        generated_files.extend(extra_files)
                new_bal = int(DB["users"].get(user["username"], {}).get("credits", new_bal))

            if app_mode and local_fs_state is not None:
                for f_op in local_fs_tools.extract_fenced_workspace_ops(reply, local_fs_state):
                    yield f"data: {json.dumps({'local_fs_op': f_op}, ensure_ascii=False)}\n\n"
            reply = _strip_non_agent_status_tags(reply)
            if not reply and local_fs_state:
                if local_fs_state.get("relay_files"):
                    reply = "Media/file(s) routed to device memory."
                elif local_fs_state.get("ops"):
                    reply = "Device folder updated."
            reply, iq_regen = _extract_and_strip_ask_user_tags(reply)
            if iq_regen:
                yield f"data: {json.dumps({'interactive_questions': iq_regen}, ensure_ascii=False)}\n\n"
            msg_obj = {"role": "assistant", "content": reply}
            if reason_txt:
                msg_obj["reasoning_content"] = reason_txt
                msg_obj["reasoning_level"] = reasoning_level
            if iq_regen:
                msg_obj["interactive_questions"] = iq_regen
            if generated_files:
                msg_obj["generated_files"] = generated_files
            if local_fs_state and local_fs_state.get("relay_files"):
                msg_obj["local_relay_files"] = local_fs_state["relay_files"]
            chat["messages"].append(msg_obj)
            chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            save_db()
            is_adm_r = (user.get("role") == "admin")
            quota_now = subscription_engine.get_user_quota_summary(user, DB, include_internal=is_adm_r)
            yield f"data: {json.dumps({'done': True, 'chat': _client_chat_snapshot(chat), 'quota': quota_now, 'credits': new_bal if is_adm_r else None}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': sanitize_user_error(e)}, ensure_ascii=False)}\n\n"

    return Response(generate(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _generate_smart_chat_title(user_msg, assistant_msg=""):
    """Generate a concise smart chat title (max 6-7 words) using JSON + few-shot via Venice GLM 4.7 Flash."""
    u = re.sub(r'\s+', ' ', str(user_msg or "")).strip()
    a = str(assistant_msg or "").strip()[:300]
    if not u:
        return ""
    # Tiny messages like "Merhaba", "Hi", "Selam" don't need an LLM call
    if len(u.split()) <= 2 and len(u) <= 24:
        return u[:1].upper() + u[1:]
    try:
        sys_p = (
            "Return ONLY a JSON object with a single key \"title\" (2 to 6 words, same language as the user). "
            "No explanations, no reasoning, no extra text.\n"
            "Examples:\n"
            "Input: Python'da pandas ile CSV nasıl birleştirilir?\n"
            "Output: {\"title\": \"Pandas ile CSV Birleştirme\"}\n"
            "Input: TÜBİTAK 2209-A proje başvurusu için yardım lazım\n"
            "Output: {\"title\": \"TÜBİTAK 2209-A Proje Başvurusu\"}\n"
            "Input: How do I optimize a Docker image size?\n"
            "Output: {\"title\": \"Docker Image Size Optimization\"}"
        )
        usr_p = f"Input: {u[:450]}" + (f"\nContext: {a}" if a else "") + "\nOutput:"
        raw_t, _ = call_llm_api_with_usage(
            [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}],
            GROUP_RP_DRAFT_MODEL_ID,
            temperature=0.1,
            max_tokens=256,
            venice_params_override={
                "include_venice_system_prompt": False,
                "strip_thinking_response": True,
                "disable_thinking": True,
            },
            extra_params={"chat_template_kwargs": {"enable_thinking": False, "clear_thinking": True}},
        )
        t = str(raw_t or "")
        # Strip any <think>...</think> blocks (closed or unclosed)
        t = re.sub(r'<think(?:ing)?>[\s\S]*?</think(?:ing)?>', '', t, flags=re.I)
        t = re.sub(r'<think(?:ing)?>[\s\S]*$', '', t, flags=re.I).strip()

        title = ""
        # Strict JSON extraction (take the last valid {"title": "..."} object)
        json_matches = re.findall(r'\{[^{}]*"title"\s*:\s*"[^"]{1,100}"[^{}]*\}', t, flags=re.S)
        if json_matches:
            try:
                obj = json.loads(json_matches[-1])
                if isinstance(obj, dict) and obj.get("title"):
                    title = str(obj["title"]).strip()
            except Exception:
                title = ""
        if not title:
            return ""

        title = re.sub(r'[\r\n"*`#]+', ' ', title).strip()
        title = re.sub(r'\s+', ' ', title).strip(" .,:;-—")
        low = title.lower()
        # Reject any leaked reasoning or truncated parenthetical text
        bad_markers = (
            "analyze the request", "task:", "user:", "user message:", "wants help",
            "create ultra-short", "thinking process", "output:", "input:", "assistant:"
        )
        if not title or any(bad in low for bad in bad_markers):
            return ""
        if title.count("(") != title.count(")"):
            return ""
        words = title.split()
        if len(words) > 7:
            title = " ".join(words[:7])
        return title[:64]
    except Exception:
        return ""


@app.route("/api/assistant/chats/<chat_id>", methods=["DELETE", "PATCH"])
@login_required
def api_delete_assistant_chat(chat_id):
    user = get_current_user()
    chat = DB["assistant_chats"].get(chat_id)
    if not chat or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404
    if request.method == "PATCH":
        data = request.json or {}
        if "title" in data:
            new_title = re.sub(r'\s+', ' ', str(data.get("title") or "")).strip()[:80]
            if not new_title:
                return jsonify({"error": "Title cannot be empty."}), 400
            chat["title"] = new_title
            chat["title_manual"] = True
            chat["title_ai_done"] = True
        if "pinned" in data:
            chat["pinned"] = bool(data.get("pinned"))
        save_db()
        return jsonify({"success": True, "chat": _client_chat_snapshot(chat)})
    del DB["assistant_chats"][chat_id]
    save_db()
    return jsonify({"success": True})


def process_ai_commands_for_chat(content, room_list, user, room_type="dm", target_user=None):
    is_txt = content.startswith("@txt ")
    is_img = content.startswith("@img ")
    is_vid = content.startswith("@vid ")
    is_edit = content.startswith("@img2img ") or content.startswith("@edit ")
    if not (is_txt or is_img or is_vid or is_edit):
        return False

    api_key = (DB["settings"].get("venice_api_key") or os.getenv("VENICE_API_KEY", "")).strip()
    if content.startswith("@img2img "):
        prompt = content[9:].strip()
    elif content.startswith("@edit "):
        prompt = content[6:].strip()
    else:
        prompt = content[5:].strip()
    if not prompt:
        return False

    if is_txt:
        model_obj = next((m for m in DB["models"] if m["type"] == "chat" and m.get("active", True)), None)
        ok, _ = preflight_check_credit(user, model_obj, min_credits=1) if model_obj else (False, None)
        if ok and model_obj:
            ctx = [{"role": "system", "content": "You are Aethel in a chat room. Participants speak as [Name]: message."}]
            for m in room_list[-15:]:
                if m.get("type") == "ai_text":
                    ctx.append({"role": "assistant", "content": m["content"]})
                elif m.get("type") == "text" or "content" in m:
                    u_name = m.get("user") or m.get("sender")
                    clean_c = re.sub(r'^\s*@(?:txt|img2img|edit|img|vid)\b\s*', '', str(m.get("content") or ""), flags=re.IGNORECASE).strip()
                    if clean_c:
                        ctx.append({"role": "user", "content": f"[{u_name}]: {clean_c}"})
            try:
                reply, usage = call_llm_api_with_usage(ctx, model_obj["api_model_id"], model_obj.get("endpoint_override", ""))
                if not (reply or "").strip():
                    return True
                in_tok = int(usage.get("prompt_tokens") or pricing_engine.estimate_tokens(ctx))
                out_tok = int(usage.get("completion_tokens") or pricing_engine.estimate_tokens(reply))
                charge_cr, raw_u = pricing_engine.calculate_token_charge(model_obj, in_tok, out_tok, DB)
                msg_obj = {
                    "id": ("gmsg_" if room_type == "global" else "dm_") + uuid.uuid4().hex[:8],
                    "sender" if room_type in ("dm", "dm_group") else "user": "Aethel",
                    "type": "ai_text",
                    "content": reply,
                    "timestamp": datetime.now().strftime("%H:%M")
                }
                if room_type == "dm":
                    msg_obj["receiver"] = target_user
                room_list.append(msg_obj)
                atomic_charge_credits(user["username"], charge_cr, log_entry={
                    "model": model_obj["name"], "api_model_id": model_obj["api_model_id"],
                    "action": "dm_ai_chat", "input_tokens": in_tok, "output_tokens": out_tok, "raw_usd_cost": raw_u
                })
            except Exception:
                pass
        return True

    elif is_edit:
        # Find latest image in room_list to edit via Img2Img
        src_url = ""
        for m in reversed(room_list):
            u = m.get("media_url") or m.get("file_path") or ""
            if u and not str(u).lower().endswith(".mp4"):
                src_url = u
                break
        model_obj = _pick_image_model(prefer_edit=True)
        if not src_url or not model_obj or not api_key:
            return True
        est_cr, raw_u = pricing_engine.calculate_media_charge(model_obj, 1, DB, is_edit=True)
        ok, _ = preflight_check_credit(user, model_obj, min_credits=est_cr)
        if ok:
            in_dm_i2i = _run_safety_check(
                user, surface="assistant_img2img", stage="media_input",
                text=prompt, image_refs=[src_url],
            )
            if not in_dm_i2i.get("allowed", True):
                return True
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            endpoint = model_obj.get("endpoint_override") or DB["settings"].get("image_endpoint", "https://api.venice.ai/api/v1/image/generate")
            try:
                data_url, _ = smart_generate_image(endpoint, headers, model_obj["api_model_id"], prompt, "", "1:1", source_media=src_url, strength=0.65)
                if data_url:
                    out_dm_i2i = _run_safety_check(
                        user, surface="assistant_img2img", stage="media_output",
                        text=prompt, image_refs=[data_url],
                    )
                    if not out_dm_i2i.get("allowed", True):
                        return True
                    m_id, public_url, size = save_media_file_helper(data_url, "image")
                    DB.setdefault("media", {})[m_id] = {
                        "id": m_id, "user": user["username"], "type": "image", "mode": "dm_img2img",
                        "prompt": prompt, "model": model_obj["name"], "aspect_ratio": "1:1",
                        "file_path": public_url, "size_kb": size, "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    }
                    msg_obj = {
                        "id": ("gmsg_" if room_type == "global" else "dm_") + uuid.uuid4().hex[:8],
                        "sender" if room_type in ("dm", "dm_group") else "user": "Aethel",
                        "type": "image", "content": f"[Img2Img] {prompt}", "file_path": public_url,
                        "media_url": public_url, "media_id": m_id,
                        "timestamp": datetime.now().strftime("%H:%M")
                    }
                    if room_type == "dm":
                        msg_obj["receiver"] = target_user
                    room_list.append(msg_obj)
                    atomic_charge_credits(user["username"], est_cr, log_entry={
                        "model": model_obj["name"], "api_model_id": model_obj["api_model_id"],
                        "action": "dm_img2img", "media_count": 1, "raw_usd_cost": raw_u
                    })
            except Exception:
                pass
        return True

    elif is_img:
        model_obj = _pick_image_model(prefer_edit=False)
        if not model_obj or not api_key:
            return True
        est_cr, raw_u = pricing_engine.calculate_media_charge(model_obj, 1, DB, is_edit=False)
        ok, _ = preflight_check_credit(user, model_obj, min_credits=est_cr)
        if ok:
            in_dm_img = _run_safety_check(
                user, surface="media_image", stage="media_input", text=prompt,
            )
            if not in_dm_img.get("allowed", True):
                return True
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            endpoint = model_obj.get("endpoint_override") or DB["settings"].get("image_endpoint", "https://api.venice.ai/api/v1/image/generate")
            try:
                data_url, _ = smart_generate_image(endpoint, headers, model_obj["api_model_id"], prompt, "", "1:1")
                if data_url:
                    out_dm_img = _run_safety_check(
                        user, surface="media_image", stage="media_output",
                        text=prompt, image_refs=[data_url],
                    )
                    if not out_dm_img.get("allowed", True):
                        return True
                    m_id, public_url, size = save_media_file_helper(data_url, "image")
                    DB.setdefault("media", {})[m_id] = {
                        "id": m_id, "user": user["username"], "type": "image", "mode": "chat_ai",
                        "prompt": prompt, "model": model_obj["name"], "aspect_ratio": "1:1",
                        "file_path": public_url, "size_kb": size, "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    }
                    msg_obj = {
                        "id": ("gmsg_" if room_type == "global" else "dm_") + uuid.uuid4().hex[:8],
                        "sender" if room_type in ("dm", "dm_group") else "user": "Aethel",
                        "type": "image", "content": prompt, "file_path": public_url,
                        "media_url": public_url, "media_id": m_id,
                        "timestamp": datetime.now().strftime("%H:%M")
                    }
                    if room_type == "dm":
                        msg_obj["receiver"] = target_user
                    room_list.append(msg_obj)
                    atomic_charge_credits(user["username"], est_cr, log_entry={
                        "model": model_obj["name"], "api_model_id": model_obj["api_model_id"],
                        "action": "dm_image", "media_count": 1, "raw_usd_cost": raw_u
                    })
            except Exception:
                pass
        return True

    elif is_vid:
        model_obj = next((m for m in DB["models"] if m["type"] == "video" and m.get("active", True)), None)
        if not model_obj or not api_key:
            return True
        est_cr, raw_u = pricing_engine.calculate_media_charge(model_obj, 1, DB, is_edit=False)
        ok, _ = preflight_check_credit(user, model_obj, min_credits=est_cr)
        if ok:
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            endpoint = model_obj.get("endpoint_override") or DB["settings"].get("video_endpoint", "https://api.venice.ai/api/v1/video/queue")
            try:
                data_url, _ = smart_generate_video(endpoint, headers, model_obj["api_model_id"], prompt, "", "16:9", "720p")
                if data_url:
                    m_id, public_url, size = save_media_file_helper(data_url, "video")
                    DB.setdefault("media", {})[m_id] = {
                        "id": m_id, "user": user["username"], "type": "video", "mode": "chat_ai",
                        "prompt": prompt, "model": model_obj["name"], "aspect_ratio": "16:9",
                        "file_path": public_url, "size_kb": size, "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    }
                    msg_obj = {
                        "id": ("gmsg_" if room_type == "global" else "dm_") + uuid.uuid4().hex[:8],
                        "sender" if room_type in ("dm", "dm_group") else "user": "Aethel",
                        "type": "video", "content": prompt, "file_path": public_url,
                        "media_url": public_url, "media_id": m_id,
                        "timestamp": datetime.now().strftime("%H:%M")
                    }
                    if room_type == "dm":
                        msg_obj["receiver"] = target_user
                    room_list.append(msg_obj)
                    atomic_charge_credits(user["username"], est_cr, log_entry={
                        "model": model_obj["name"], "api_model_id": model_obj["api_model_id"],
                        "action": "dm_video", "media_count": 1, "raw_usd_cost": raw_u
                    })
            except Exception:
                pass
        return True

    return False


@app.route("/api/dm/img2img", methods=["POST"])
@login_required
def api_dm_img2img():
    """Module 5: Direct Img2Img image editing inside Messages (1:1 DM and Group Chats)."""
    user = get_current_user()
    data = request.json or {}
    target_user = (data.get("target_user") or "").strip()
    group_id = (data.get("group_id") or "").strip()
    source_url = (data.get("source_url") or "").strip()
    prompt = (data.get("prompt") or "").strip()
    strength = float(data.get("strength") or 0.65)
    model_id = data.get("model_id")

    if not prompt or not source_url:
        return jsonify({"error": "Source image and edit prompt are required."}), 400

    room_list = None
    room_type = "dm"
    if group_id:
        grp = DB.setdefault("dm_groups", {}).get(group_id)
        if not grp or (user["username"] not in grp.get("members", []) and user.get("role") != "admin"):
            return jsonify({"error": "Group not found or access denied."}), 403
        room_list = grp.setdefault("messages", [])
        room_type = "dm_group"
    elif target_user:
        if target_user not in DB["users"]:
            return jsonify({"error": "User not found."}), 404
        rkey = get_dm_room_key(user["username"], target_user)
        room_list = DB.setdefault("dms", {}).setdefault(rkey, [])
        room_type = "dm"
    else:
        return jsonify({"error": "Select a conversation first."}), 400

    edit_model = _pick_image_model(prefer_edit=True, model_id=model_id)
    if not edit_model:
        return jsonify({"error": "No active image edit model found."}), 400
    est_cr, raw_u = pricing_engine.calculate_media_charge(edit_model, 1, DB, is_edit=True)
    ok_pf, err_pf = preflight_check_credit(user, edit_model, min_credits=est_cr)
    if not ok_pf:
        return jsonify({"error": err_pf}), 403

    dm_in_chk = _run_safety_check(
        user, surface="assistant_img2img", stage="media_input",
        text=prompt, image_refs=[source_url],
    )
    if not dm_in_chk.get("allowed", True):
        return jsonify({"error": dm_in_chk.get("user_message") or "This image edit violates our safety guidelines."}), 403

    api_key = (DB["settings"].get("venice_api_key") or os.getenv("VENICE_API_KEY", "")).strip()
    if not api_key:
        return jsonify({"error": "AI Engine API key is not configured."}), 400

    endpoint = edit_model.get("endpoint_override") or DB["settings"].get("image_endpoint", "https://api.venice.ai/api/v1/image/generate")
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    try:
        data_url, api_err = smart_generate_image(
            endpoint, headers, edit_model["api_model_id"], prompt, "", "1:1",
            source_media=source_url, strength=strength
        )
        if api_err or not data_url:
            return jsonify({"error": api_err or "Img2Img edit failed. No credits charged."}), 400
        dm_out_chk = _run_safety_check(
            user, surface="assistant_img2img", stage="media_output",
            text=prompt, image_refs=[data_url],
        )
        if not dm_out_chk.get("allowed", True):
            return jsonify({"error": dm_out_chk.get("user_message") or "The generated image violated our safety guidelines."}), 403
        m_id, public_url, size_kb = save_media_file_helper(data_url, "image")
    except Exception as e:
        return jsonify({"error": sanitize_user_error(e)}), 500

    DB.setdefault("media", {})[m_id] = {
        "id": m_id, "user": user["username"], "type": "image", "mode": "dm_img2img",
        "prompt": prompt, "model": edit_model["name"], "aspect_ratio": "1:1",
        "file_path": public_url, "size_kb": size_kb,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    msg_obj = {
        "id": "dm_" + uuid.uuid4().hex[:8],
        "sender": "Aethel",
        "type": "image",
        "content": f"[Img2Img by @{user['username']}] {prompt}",
        "media_url": public_url,
        "file_path": public_url,
        "media_id": m_id,
        "timestamp": datetime.now().strftime("%H:%M")
    }
    if room_type == "dm":
        msg_obj["receiver"] = target_user
    else:
        msg_obj["group_id"] = group_id
    room_list.append(msg_obj)
    _, _, new_bal = atomic_charge_credits(user["username"], est_cr, log_entry={
        "model": edit_model["name"], "api_model_id": edit_model["api_model_id"],
        "action": "dm_img2img", "media_count": 1, "raw_usd_cost": raw_u
    })
    return jsonify({"success": True, "message": msg_obj, "credits": new_bal})


@app.route("/api/global/sync", methods=["GET"])
@login_required
def api_global_sync():
    return jsonify({"error": "Global chat is disabled."}), 403


@app.route("/api/global/send", methods=["POST"])
@login_required
def api_global_send():
    return jsonify({"error": "Global chat is disabled."}), 403


@app.route("/api/global/message/<msg_id>", methods=["DELETE"])
@login_required
def api_global_delete_message(msg_id):
    return jsonify({"error": "Global chat is disabled."}), 403


def get_dm_room_key(u1, u2):
    return "::".join(sorted([u1, u2]))


@app.route("/api/dm/list", methods=["GET"])
@login_required
def api_dm_list():
    user = get_current_user()
    uname = user["username"]
    is_admin = user.get("role") == "admin"
    DB.setdefault("dms", {})
    DB.setdefault("dm_groups", {})
    users_info = []
    for u_key, u_obj in DB["users"].items():
        if u_key == uname or u_obj.get("banned"):
            continue
        rkey = get_dm_room_key(uname, u_key)
        room_msgs = DB["dms"].get(rkey, [])
        # Module 6: Respect directory privacy toggle
        if not u_obj.get("show_in_directory", True) and not is_admin and not room_msgs:
            continue
        last_msg = room_msgs[-1] if room_msgs else None
        users_info.append({
            "username": u_key,
            "persona_name": u_obj.get("persona_name", u_key),
            "role": u_obj.get("role", "user"),
            "last_message": last_msg["content"][:40] if last_msg else "",
            "last_time": last_msg["timestamp"] if last_msg else ""
        })

    groups_info = []
    for gid, grp in DB["dm_groups"].items():
        if not isinstance(grp, dict):
            continue
        members = grp.get("members", [])
        if uname not in members and not is_admin:
            continue
        gmsgs = grp.get("messages", [])
        last_msg = gmsgs[-1] if gmsgs else None
        groups_info.append({
            "id": gid,
            "name": grp.get("name", "Group"),
            "creator": grp.get("creator", ""),
            "members": members,
            "last_message": (f"{last_msg.get('sender', '')}: {last_msg.get('content', '')}")[:40] if last_msg else "",
            "last_time": last_msg.get("timestamp", "") if last_msg else ""
        })
    return jsonify({"success": True, "contacts": users_info, "groups": groups_info})


@app.route("/api/dm/groups", methods=["POST"])
@login_required
def api_dm_create_group():
    user = get_current_user()
    uname = user["username"]
    data = request.json or {}
    name = (data.get("name") or "").strip()[:60]
    raw_members = data.get("members") or []
    if not name:
        return jsonify({"error": "Group name is required."}), 400
    valid_members = []
    for m in raw_members:
        ms = str(m).strip()
        if ms and ms in DB["users"] and not DB["users"][ms].get("banned") and ms not in valid_members:
            valid_members.append(ms)
    if uname not in valid_members:
        valid_members.insert(0, uname)
    if len(valid_members) < 2:
        return jsonify({"error": "Please select at least 1 other member."}), 400

    gid = "grp_" + uuid.uuid4().hex[:8]
    DB.setdefault("dm_groups", {})[gid] = {
        "id": gid,
        "name": name,
        "creator": uname,
        "members": valid_members,
        "messages": [],
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    save_db()
    return jsonify({"success": True, "group": DB["dm_groups"][gid]})


@app.route("/api/dm/groups/<group_id>", methods=["GET"])
@login_required
def api_dm_get_group_messages(group_id):
    user = get_current_user()
    grp = DB.setdefault("dm_groups", {}).get(group_id)
    if not grp:
        return jsonify({"error": "Group not found."}), 404
    if user["username"] not in grp.get("members", []) and user.get("role") != "admin":
        return jsonify({"error": "You do not have access to this group."}), 403
    return jsonify({"success": True, "group": grp, "messages": grp.get("messages", [])[-100:]})


@app.route("/api/dm/groups/<group_id>/send", methods=["POST"])
@login_required
def api_dm_group_send_message(group_id):
    user = get_current_user()
    grp = DB.setdefault("dm_groups", {}).get(group_id)
    if not grp:
        return jsonify({"error": "Group not found."}), 404
    if user["username"] not in grp.get("members", []) and user.get("role") != "admin":
        return jsonify({"error": "You do not have permission to message this group."}), 403

    data = request.json or {}
    content = (data.get("content") or "").strip()
    media_data = data.get("media_data")
    if not content and not media_data:
        return jsonify({"error": "Message cannot be empty."}), 400

    media_url = ""
    if media_data:
        try:
            mtype = "video" if "video" in media_data[:30] else "image"
            _, media_url, _ = save_media_file_helper(media_data, mtype)
        except Exception:
            pass

    grp.setdefault("messages", [])
    msg_obj = {
        "id": "dm_" + uuid.uuid4().hex[:8],
        "sender": user["username"],
        "group_id": group_id,
        "content": content,
        "media_url": media_url,
        "timestamp": datetime.now().strftime("%H:%M")
    }
    grp["messages"].append(msg_obj)
    save_db()

    threading.Thread(
        target=process_ai_commands_for_chat,
        args=(content, grp["messages"], user, "dm_group", group_id),
        daemon=True
    ).start()
    return jsonify({"success": True, "message": msg_obj, "credits": user["credits"]})


@app.route("/api/dm/groups/<group_id>/message/<msg_id>", methods=["DELETE"])
@login_required
def api_dm_group_delete_message(group_id, msg_id):
    user = get_current_user()
    grp = DB.setdefault("dm_groups", {}).get(group_id)
    if not grp:
        return jsonify({"error": "Group not found."}), 404
    if user["username"] not in grp.get("members", []) and user.get("role") != "admin":
        return jsonify({"error": "You do not have access to this group."}), 403
    msgs = grp.get("messages", [])
    target = next((m for m in msgs if m.get("id") == msg_id), None)
    if not target:
        return jsonify({"error": "Message not found."}), 404
    if target.get("sender") != user["username"] and user.get("role") != "admin":
        return jsonify({"error": "Silme yetkiniz yok."}), 403
    grp["messages"] = [m for m in msgs if m.get("id") != msg_id]
    save_db()
    return jsonify({"success": True})


@app.route("/api/dm/groups/<group_id>", methods=["DELETE"])
@login_required
def api_dm_delete_group(group_id):
    user = get_current_user()
    grp = DB.setdefault("dm_groups", {}).get(group_id)
    if not grp:
        return jsonify({"error": "Group not found."}), 404
    if grp.get("creator") != user["username"] and user.get("role") != "admin":
        return jsonify({"error": "Grubu silme yetkiniz yok."}), 403
    del DB["dm_groups"][group_id]
    save_db()
    return jsonify({"success": True})


@app.route("/api/dm/<target_user>", methods=["GET"])
@login_required
def api_dm_get_messages(target_user):
    user = get_current_user()
    if target_user not in DB["users"]:
        return jsonify({"error": "User not found."}), 404
    rkey = get_dm_room_key(user["username"], target_user)
    msgs = DB.setdefault("dms", {}).get(rkey, [])
    return jsonify({"success": True, "messages": msgs[-100:]})


@app.route("/api/dm/<target_user>/send", methods=["POST"])
@login_required
def api_dm_send_message(target_user):
    user = get_current_user()
    if target_user not in DB["users"]:
        return jsonify({"error": "Recipient not found."}), 404
    data = request.json or {}
    content = (data.get("content") or "").strip()
    media_data = data.get("media_data")
    if not content and not media_data:
        return jsonify({"error": "Message cannot be empty."}), 400

    media_url = ""
    if media_data:
        try:
            mtype = "video" if "video" in media_data[:30] else "image"
            _, media_url, _ = save_media_file_helper(media_data, mtype)
        except Exception:
            pass

    rkey = get_dm_room_key(user["username"], target_user)
    DB.setdefault("dms", {}).setdefault(rkey, [])

    msg_obj = {
        "id": "dm_" + uuid.uuid4().hex[:8],
        "sender": user["username"],
        "receiver": target_user,
        "content": content,
        "media_url": media_url,
        "timestamp": datetime.now().strftime("%H:%M")
    }
    DB["dms"][rkey].append(msg_obj)
    save_db()

    threading.Thread(
        target=process_ai_commands_for_chat,
        args=(content, DB["dms"][rkey], user, "dm", target_user),
        daemon=True
    ).start()
    return jsonify({"success": True, "message": msg_obj, "credits": user["credits"]})


@app.route("/api/dm/<target_user>/message/<msg_id>", methods=["DELETE"])
@login_required
def api_dm_delete_message(target_user, msg_id):
    user = get_current_user()
    rkey = get_dm_room_key(user["username"], target_user)
    msgs = DB.setdefault("dms", {}).get(rkey, [])
    target = next((m for m in msgs if m.get("id") == msg_id), None)
    if not target:
        return jsonify({"error": "Message not found."}), 404
    if target.get("sender") != user["username"] and user.get("role") != "admin":
        return jsonify({"error": "Silme yetkiniz yok."}), 403
    DB["dms"][rkey] = [m for m in msgs if m.get("id") != msg_id]
    save_db()
    return jsonify({"success": True})


@app.route("/api/media/generate", methods=["POST"])
@login_required
def api_generate_media():
    user = get_current_user()
    data = request.json or {}
    media_type = data.get("type", "image")
    prompt = (data.get("prompt") or "").strip()
    negative_prompt = (data.get("negative_prompt") or "").strip()
    aspect_ratio = data.get("aspect_ratio", "1:1")
    resolution = data.get("resolution", "720p")
    model_id = data.get("model_id")
    trained_id = data.get("trained_id", "")
    raw_source = data.get("source_media") or ""
    source_media = clean_media_path(raw_source) if not str(raw_source).startswith("data:") else str(raw_source).strip()
    raw_sources = data.get("source_images") or []
    source_images = [
        clean_media_path(s) if not str(s).startswith("data:") else str(s).strip()
        for s in raw_sources if s
    ]
    if source_media and not source_images:
        source_images = [source_media]
    elif source_images and not source_media:
        source_media = source_images[0]
    strength = float(data.get("strength") or 0.65)

    # 422 Engelleyici parametreleri
    bypass_422 = bool(data.get("bypass_422", False)) and bool(source_media) and (media_type == "image")
    bypass_model_id = (data.get("bypass_model_id") or "").strip()

    if media_type == "image":
        if data.get("mode") == "char_ref":
            mode = "char_ref"
        elif source_media:
            mode = "img2img_422_bypass" if bypass_422 else "img2img"
        else:
            mode = "txt2img"
    else:
        if source_media:
            mode = "vid2vid" if ("mp4" in source_media[:40].lower() or source_media.startswith("data:video")) else "img2vid"
        else:
            mode = "txt2vid"

    if not prompt:
        return jsonify({"error": "Prompt cannot be empty."}), 400

    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m["type"] == media_type), None)
        or next((m for m in DB["models"] if m["type"] == media_type and m.get("active", True)), None)
    )
    if not model_obj:
        return jsonify({"error": f"No active {media_type} model found."}), 400

    # 422 Engelleyici seçiliyse engelleyici modeli ve ekstra kredi maliyetini belirle
    extra_bypass_cost = 0
    bypass_api_model_id = "firered-image-edit"
    if bypass_422:
        bypass_model_obj = (
            next((m for m in DB["models"] if m["id"] == bypass_model_id and m["type"] == "image"), None)
            or next((m for m in DB["models"] if m.get("api_model_id") == "firered-image-edit"), None)
            or model_obj
        )
        bypass_api_model_id = bypass_model_obj.get("api_model_id", "firered-image-edit")
        base_bypass_fee = int(DB["settings"].get("bypass_422_base_credit", 85))
        extra_bypass_cost = base_bypass_fee + int(bypass_model_obj.get("cost", 15))

    is_edit_mode = bool(source_media) and (media_type == "image")
    est_credits, raw_usd = pricing_engine.calculate_media_charge(
        model_obj, 1, DB, is_edit=is_edit_mode, extra_credits=extra_bypass_cost
    )
    ok, err = preflight_check_credit(user, model_obj, min_credits=est_credits)
    if not ok:
        return jsonify({"error": err}), 403

    final_prompt = prompt
    if trained_id:
        tm = next((t for t in DB["trained_models"] if t["id"] == trained_id), None)
        if tm:
            final_prompt = f"{tm.get('trigger_word', '')}, {prompt} ({tm.get('training_data', '')[:100]})"

    media_chk = _run_safety_check(
        user,
        surface=("media_video" if media_type == "video" else "media_image"),
        stage="media_input",
        text=f"{final_prompt}\nNegative: {negative_prompt}" if negative_prompt else final_prompt,
        image_refs=source_images or ([source_media] if source_media else None),
    )
    if not media_chk.get("allowed", True):
        return jsonify({"error": media_chk.get("user_message") or "This media request violates our safety guidelines."}), 403

    api_key = (DB["settings"].get("venice_api_key") or os.getenv("VENICE_API_KEY", "")).strip()
    if not api_key:
        return jsonify({"error": "AI Engine API key is not configured."}), 400

    endpoint = model_obj.get("endpoint_override") or (
        DB["settings"].get("image_endpoint", "https://api.venice.ai/api/v1/image/generate")
        if media_type == "image"
        else DB["settings"].get("video_endpoint", "https://api.venice.ai/api/v1/video/queue")
    )
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    try:
        if media_type == "image":
            data_url, api_err = smart_generate_image(
                endpoint,
                headers,
                model_obj["api_model_id"],
                final_prompt,
                negative_prompt,
                aspect_ratio,
                source_media=source_media,
                strength=strength,
                bypass_422=bypass_422,
                bypass_model_api_id=bypass_api_model_id,
                source_images=source_images
            )
        else:
            data_url, api_err = smart_generate_video(
                endpoint,
                headers,
                model_obj["api_model_id"],
                final_prompt,
                negative_prompt,
                aspect_ratio,
                resolution=resolution,
                source_media=source_media,
                strength=strength
            )

        if api_err or not data_url:
            return jsonify({"error": api_err or "Media generation failed. No credits charged."}), 400
    except Exception as e:
        return jsonify({"error": sanitize_user_error(e)}), 500

    if media_type == "image":
        media_out_chk = _run_safety_check(
            user,
            surface="media_image",
            stage="media_output",
            text=final_prompt,
            image_refs=[data_url],
        )
        if not media_out_chk.get("allowed", True):
            return jsonify({"error": media_out_chk.get("user_message") or "The generated image violated our safety guidelines."}), 403

    try:
        media_id, public_url, size_kb = save_media_file_helper(data_url, media_type)
    except Exception as e:
        return jsonify({"error": f"File save error: {str(e)}"}), 500

    media_item = {
        "id": media_id,
        "user": user["username"],
        "type": media_type,
        "mode": mode,
        "prompt": final_prompt,
        "model": model_obj["name"],
        "aspect_ratio": aspect_ratio,
        "file_path": public_url,
        "size_kb": size_kb,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

    DB.setdefault("media", {})[media_id] = media_item
    _, _, new_bal = atomic_charge_credits(user["username"], est_credits, log_entry={
        "model": model_obj["name"], "api_model_id": model_obj["api_model_id"],
        "action": mode, "media_count": 1, "raw_usd_cost": raw_usd
    })

    return jsonify({
        "success": True,
        "media": media_item | {"preview_url": public_url},
        "credits": new_bal
    })


def _extract_media_basename(val):
    if not val or not isinstance(val, str):
        return ""
    cleaned = clean_media_path(val).split("?")[0]
    return os.path.basename(cleaned) if "/" in cleaned else cleaned


def can_user_access_media(user, filename):
    if not user or user.get("banned"):
        return False
    if user.get("role") == "admin":
        return True
    uname = user.get("username", "")
    safe_name = os.path.basename(str(filename or "").split("?")[0])
    if not safe_name:
        return False

    for c in DB.get("characters", []):
        if c.get("is_public", True) or c.get("creator") == uname:
            if _extract_media_basename(c.get("avatar")) == safe_name or _extract_media_basename(c.get("reference_image")) == safe_name:
                return True

    for chat in DB.get("chats", {}).values():
        if chat.get("user") != uname:
            continue
        for msg in chat.get("messages", []):
            if _extract_media_basename(msg.get("image_url")) == safe_name or _extract_media_basename(msg.get("media_url")) == safe_name:
                return True
            for alt in (msg.get("alts") or []):
                if isinstance(alt, dict) and _extract_media_basename(alt.get("image_url")) == safe_name:
                    return True

    for achat in DB.get("assistant_chats", {}).values():
        if achat.get("user") != uname:
            continue
        for sf in (achat.get("session_files") or []):
            if isinstance(sf, dict) and _extract_media_basename(sf.get("media_url")) == safe_name:
                return True
        for msg in achat.get("messages", []):
            if _extract_media_basename(msg.get("media_url")) == safe_name:
                return True
            for att in (msg.get("attachments") or []):
                if isinstance(att, dict) and _extract_media_basename(att.get("media_url") or att.get("file_path") or att.get("url")) == safe_name:
                    return True
            for gf in (msg.get("generated_files") or []):
                if isinstance(gf, dict) and _extract_media_basename(gf.get("url")) == safe_name:
                    return True

    for rkey, msgs in DB.get("dms", {}).items():
        if uname not in rkey.split("::"):
            continue
        for msg in msgs:
            if _extract_media_basename(msg.get("media_url") or msg.get("file_path")) == safe_name:
                return True

    for grp in DB.get("dm_groups", {}).values():
        if not isinstance(grp, dict) or uname not in grp.get("members", []):
            continue
        for msg in grp.get("messages", []):
            if _extract_media_basename(msg.get("media_url") or msg.get("file_path")) == safe_name:
                return True

    for m in DB.get("media", {}).values():
        if not isinstance(m, dict):
            continue
        if _extract_media_basename(m.get("file_path")) == safe_name and m.get("user") == uname:
            return True

    return False


_MISSING_MEDIA_RETRY_TS = {}


def _guess_media_mime(filename):
    ext = os.path.splitext(str(filename or "").lower())[1]
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".pdf": "application/pdf",
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".zip": "application/zip",
    }.get(ext, "application/octet-stream")


def _find_web_source_url_for_media(safe_name):
    if not safe_name:
        return ""
    for achat in DB.get("assistant_chats", {}).values():
        if not isinstance(achat, dict):
            continue
        for sf in (achat.get("session_files") or []):
            if not isinstance(sf, dict):
                continue
            if _extract_media_basename(sf.get("media_url")) == safe_name:
                su = str(sf.get("source_url") or "").strip()
                if su.lower().startswith(("http://", "https://")):
                    return su
    for m in DB.get("media", {}).values():
        if not isinstance(m, dict):
            continue
        if _extract_media_basename(m.get("file_path")) == safe_name:
            su = str(m.get("source_url") or "").strip()
            if su.lower().startswith(("http://", "https://")):
                return su
    return ""


@app.route("/static/media/<path:filename>", methods=["GET"])
@app.route("/api/media/file/<path:filename>", methods=["GET"])
@login_required
def serve_media_fallback(filename):
    user = get_current_user()
    safe_name = os.path.basename(filename)
    if not can_user_access_media(user, safe_name):
        return "Bu medyaya erişim yetkiniz yok.", 403
    filepath = os.path.join(MEDIA_DIR, safe_name)
    if os.path.exists(filepath):
        resp = make_response(send_file(filepath))
        resp.headers["Cache-Control"] = "private, max-age=604800, immutable"
        return resp
    mime_type, raw_bytes = get_media_blob_from_pg(safe_name)
    if raw_bytes:
        try:
            with open(filepath, "wb") as f:
                f.write(raw_bytes)
        except Exception:
            pass
        resp = Response(raw_bytes, mimetype=mime_type or _guess_media_mime(safe_name))
        resp.headers["Cache-Control"] = "private, max-age=604800, immutable"
        return resp

    if os.path.splitext(safe_name.lower())[1] in (".png", ".jpg", ".jpeg", ".webp", ".gif", ""):
        now = time.time()
        last_try = _MISSING_MEDIA_RETRY_TS.get(safe_name, 0.0)
        if now - last_try >= 120.0:
            if len(_MISSING_MEDIA_RETRY_TS) > 300:
                _MISSING_MEDIA_RETRY_TS.clear()
            _MISSING_MEDIA_RETRY_TS[safe_name] = now
            src_url = _find_web_source_url_for_media(safe_name)
            if src_url:
                w_bytes, w_mime, _, _ = fetch_web_image_bytes(src_url)
                if w_bytes:
                    resolved_mime = w_mime or _guess_media_mime(safe_name)
                    try:
                        with open(filepath, "wb") as f:
                            f.write(w_bytes)
                    except Exception:
                        pass
                    save_media_blob_to_pg(safe_name, resolved_mime, w_bytes)
                    _MISSING_MEDIA_RETRY_TS.pop(safe_name, None)
                    resp = Response(w_bytes, mimetype=resolved_mime)
                    resp.headers["Cache-Control"] = "private, max-age=604800, immutable"
                    return resp

    return "Medya bulunamadı.", 404


@app.route("/api/media/download/<media_id>", methods=["GET"])
@login_required
def api_download_media(media_id):
    user = get_current_user()
    m = DB.get("media", {}).get(media_id)
    if not m:
        return "Medya veritabanında bulunamadı.", 404
    filename = os.path.basename(clean_media_path(m["file_path"]))
    if m.get("user") != user["username"] and user.get("role") != "admin" and not can_user_access_media(user, filename):
        return "Bu medyayı indirme yetkiniz yok.", 403
    filepath = os.path.join(MEDIA_DIR, filename)
    if os.path.exists(filepath):
        resp = make_response(send_file(filepath, as_attachment=True, download_name=filename))
        resp.headers["Cache-Control"] = "private, max-age=604800, immutable"
        return resp
    mime_type, raw_bytes = get_media_blob_from_pg(filename)
    if raw_bytes:
        try:
            with open(filepath, "wb") as f:
                f.write(raw_bytes)
        except Exception:
            pass
        resp = make_response(send_file(BytesIO(raw_bytes), mimetype=mime_type or "application/octet-stream", as_attachment=True, download_name=filename))
        resp.headers["Cache-Control"] = "private, max-age=604800, immutable"
        return resp
    return "Dosya bulunamadı.", 404


_ADMIN_VENICE_BAL_CACHE = {"ts": 0.0, "val": None}


@app.route("/api/admin/state", methods=["GET"])
@admin_required
def api_admin_state():
    ram_items = []
    user_chats = {}

    def _add_user_chat(uname_val, item_obj):
        ukey = str(uname_val or "unknown")
        user_chats.setdefault(ukey, []).append(item_obj)

    for cid, c in list(DB.get("chats", {}).items()):
        sz = round(len(json.dumps(c, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) / 1024.0, 2)
        uname_c = c.get("user") or "unknown"
        title_c = c.get("title") or cid
        ram_items.append({"id": cid, "category": "rp_chat", "size_kb": sz, "username": uname_c, "label": f"RP: {title_c} ({uname_c})"})
        _add_user_chat(uname_c, {
            "id": cid,
            "category": "rp_chat",
            "title": title_c,
            "msg_count": len(c.get("messages") or []),
            "size_kb": sz,
            "updated_at": c.get("updated_at") or "",
        })
    for aid, a in list(DB.get("assistant_chats", {}).items()):
        sz = round(len(json.dumps(a, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) / 1024.0, 2)
        uname_a = a.get("user") or "unknown"
        title_a = a.get("title") or aid
        ram_items.append({"id": aid, "category": "assistant_chat", "size_kb": sz, "username": uname_a, "label": f"Ast: {title_a} ({uname_a})"})
        _add_user_chat(uname_a, {
            "id": aid,
            "category": "assistant_chat",
            "title": title_a,
            "msg_count": len(a.get("messages") or []),
            "size_kb": sz,
            "updated_at": a.get("updated_at") or "",
        })
    for u_list in user_chats.values():
        u_list.sort(key=lambda x: str(x.get("updated_at") or ""), reverse=True)

    for mid, m in list(DB.get("media", {}).items())[-120:]:
        fp = clean_media_path(m.get("file_path", ""))
        ram_items.append({"id": mid, "category": "db_media", "size_kb": m.get("size_kb", 0), "username": m.get("user") or "", "preview_url": fp, "media_type": m.get("type", "image"), "label": f"Media: {m.get('prompt', '')[:45]}... ({m.get('user')})"})

    ram_items.sort(key=lambda x: float(x.get("size_kb") or 0), reverse=True)
    ram_items = ram_items[:200]

    # Sanitize users so password_hash / recovery_key_hash are never sent to admin UI
    safe_users = {}
    for uname, u in DB.get("users", {}).items():
        su = security_utils.sanitize_user_for_client(u, include_admin_fields=True)
        su["quota"] = subscription_engine.get_user_quota_summary(u, DB, include_internal=True)
        safe_users[uname] = su

    enriched_models = [pricing_engine.enrich_model_with_pricing(m, DB) for m in DB.get("models", [])]
    subscription_engine.ensure_plans_and_bank_settings(DB)
    safe_db = {
        "users": safe_users,
        "models": enriched_models,
        "settings": DB.get("settings", {}),
        "access_keys": DB.get("access_keys", {}),
        "devices": DB.get("devices", {}),
        "subscription_plans": DB.get("subscription_plans", []),
    }

    now = time.time()
    if now - _ADMIN_VENICE_BAL_CACHE["ts"] > 60.0:
        _ADMIN_VENICE_BAL_CACHE["val"] = get_venice_api_balance()
        _ADMIN_VENICE_BAL_CACHE["ts"] = now

    pg_targets_status = []
    connected_hosts = []
    for t_name, t_dsn in _pg_targets():
        t_host = ""
        try:
            t_host = (urlparse(t_dsn).hostname or "")[:48]
        except Exception:
            t_host = ""
        t_ok = False
        c_chk = get_pg_conn(retries=0, dsn_override=t_dsn, target_name=t_name)
        if c_chk is not None:
            t_ok = True
            if t_host:
                connected_hosts.append(t_host)
            try:
                c_chk.close()
            except Exception:
                pass
        pg_targets_status.append({
            "name": t_name,
            "host": t_host,
            "connected": t_ok,
        })
    pg_connected = any(t["connected"] for t in pg_targets_status)
    pg_host = ", ".join(connected_hosts) if connected_hosts else (pg_targets_status[0]["host"] if pg_targets_status else "")

    return jsonify({
        "ram_usage_mb": get_ram_usage_mb(),
        "ram_limit_mb": 512,
        "pg_connected": pg_connected,
        "pg_host": pg_host,
        "pg_targets": pg_targets_status,
        "db": safe_db,
        "subscription_plans": DB.get("subscription_plans", []),
        "bank_config": {
            "bank_site_url": DB["settings"].get("bank_site_url", ""),
            "bank_checkout_path": DB["settings"].get("bank_checkout_path", "/checkout"),
            "bank_webhook_secret": DB["settings"].get("bank_webhook_secret", ""),
            "bank_api_key": DB["settings"].get("bank_api_key", ""),
        },
        "pricing_config": pricing_engine.get_pricing_config(DB),
        "usage_logs": list(reversed(DB.get("usage_logs", [])[-60:])),
        "api_error_logs": list(reversed(DB.get("api_error_logs", [])[-100:])),
        "moderation_logs": list(reversed(DB.get("moderation_logs", [])[-200:])),
        "moderation_summary": safety_engine.get_user_violation_summary(DB),
        "safety_config": {
            "enabled": safety_engine.is_safety_enabled(DB),
            "model_id": safety_engine.get_safety_model_id(DB),
            "context_max_chars": safety_engine.get_context_max_chars(DB),
            "terms_version": safety_engine.TERMS_VERSION,
        },
        "ram_items": ram_items,
        "user_chats": user_chats,
        "venice_balance": _ADMIN_VENICE_BAL_CACHE["val"],
    })


@app.route("/api/admin/error-logs/clear", methods=["POST"])
@admin_required
def api_admin_clear_error_logs():
    with db_lock:
        DB["api_error_logs"] = []
        save_db_unlocked()
    return jsonify({"success": True})


@app.route("/api/admin/moderation-logs/clear", methods=["POST"])
@admin_required
def api_admin_clear_moderation_logs():
    with db_lock:
        DB["moderation_logs"] = []
        save_db_unlocked()
    return jsonify({"success": True})


@app.route("/api/admin/safety/config", methods=["POST"])
@admin_required
def api_admin_update_safety_config():
    data = request.json or {}
    with db_lock:
        if "enabled" in data:
            DB["settings"]["safety_enabled"] = "true" if bool(data.get("enabled")) else "false"
        if "model_id" in data and str(data.get("model_id") or "").strip():
            DB["settings"]["safety_model_id"] = str(data.get("model_id")).strip()[:100]
        if "context_max_chars" in data:
            try:
                val = max(2000, min(4000, int(data.get("context_max_chars"))))
                DB["settings"]["safety_context_max_chars"] = str(val)
            except Exception:
                pass
        save_db_unlocked()
    return jsonify({
        "success": True,
        "safety_config": {
            "enabled": safety_engine.is_safety_enabled(DB),
            "model_id": safety_engine.get_safety_model_id(DB),
            "context_max_chars": safety_engine.get_context_max_chars(DB),
            "terms_version": safety_engine.TERMS_VERSION,
        },
    })


@app.route("/api/admin/pricing/audit", methods=["POST"])
@admin_required
def api_admin_pricing_audit():
    data = request.json or {}
    apply_fixes = bool(data.get("apply_fixes", False))
    with db_lock:
        res = pricing_engine.audit_venice_pricing(DB, apply_fixes=apply_fixes)
        if res.get("success") and apply_fixes:
            save_db_unlocked()
    return jsonify(res), (200 if res.get("success") else 400)


@app.route("/api/admin/pricing/sync", methods=["POST"])
@admin_required
def api_admin_pricing_sync():
    data = request.json or {}
    add_missing = bool(data.get("add_missing", False))
    with db_lock:
        result = pricing_engine.sync_venice_pricing(DB, add_missing=add_missing)
        if result.get("success"):
            save_db_unlocked()
    status_code = 200 if result.get("success") else 400
    return jsonify(result), status_code


@app.route("/api/admin/pricing/config", methods=["POST"])
@admin_required
def api_admin_pricing_config():
    data = request.json or {}
    with db_lock:
        if "credit_per_usd" in data:
            val = max(1, int(float(data["credit_per_usd"])))
            DB["settings"]["credit_per_usd"] = str(val)
        if "profit_margin" in data:
            val = max(0.1, round(float(data["profit_margin"]), 4))
            DB["settings"]["profit_margin"] = str(val)
        if "pricing_auto_sync_hours" in data:
            val = max(0, int(float(data["pricing_auto_sync_hours"])))
            DB["settings"]["pricing_auto_sync_hours"] = str(val)
        if "max_images_per_turn" in data:
            val = max(1, min(8, int(float(data["max_images_per_turn"]))))
            DB["settings"]["max_images_per_turn"] = str(val)
        if "agent_max_steps" in data:
            val = max(1, min(30, int(float(data["agent_max_steps"]))))
            DB["settings"]["agent_max_steps"] = str(val)
        for k in ("assistant_image_model_id", "assistant_edit_model_id", "assistant_video_model_id", "refusal_judge_model_id"):
            if k in data:
                DB["settings"][k] = str(data.get(k) or "").strip()
        if "uncensored_fallback_models" in data:
            raw_list = data.get("uncensored_fallback_models")
            if isinstance(raw_list, list):
                clean_list = [str(x).strip() for x in raw_list if str(x).strip()]
            else:
                clean_list = []
            DB["settings"]["uncensored_fallback_models"] = json.dumps(clean_list)
        pricing_engine.refresh_all_model_costs(DB)
        save_db_unlocked()
    return jsonify({
        "success": True,
        "pricing_config": pricing_engine.get_pricing_config(DB),
        "models": [pricing_engine.enrich_model_with_pricing(m, DB) for m in DB["models"]]
    })


@app.route("/api/admin/assistant", methods=["POST"])
@admin_required
def api_admin_assistant():
    data = request.json or {}
    instruction = (data.get("instruction") or "").strip()
    history = data.get("history") if isinstance(data.get("history"), list) else []
    if not instruction:
        return jsonify({"error": "Please enter an instruction."}), 400

    subscription_engine.ensure_plans_and_bank_settings(DB)
    cfg = pricing_engine.get_pricing_config(DB)
    models_brief = [
        {
            "id": m.get("id"),
            "name": m.get("name"),
            "api_model_id": m.get("api_model_id"),
            "type": m.get("type"),
            "active": m.get("active", True),
            "sort_order": m.get("sort_order", 100),
            "is_legacy": bool(m.get("is_legacy", False)),
            "supports_vision": bool(m.get("supports_vision", False)),
            "short_desc": str(m.get("short_desc") or "")[:80],
        }
        for m in DB.get("models", [])
    ]
    users_brief = []
    for u in DB.get("users", {}).values():
        uname = u.get("username")
        q = subscription_engine.get_user_quota_summary(u, DB, include_internal=True)
        ast_list = [{"id": cid, "category": "assistant_chat", "title": c.get("title")} for cid, c in DB.get("assistant_chats", {}).items() if c.get("user") == uname]
        rp_list = [{"id": cid, "category": "rp_chat", "title": c.get("title")} for cid, c in DB.get("chats", {}).items() if c.get("user") == uname]
        users_brief.append({
            "username": uname,
            "role": u.get("role"),
            "credits": u.get("credits", 0),
            "char_limit": u.get("char_limit", 3),
            "train_limit": u.get("train_limit", 1),
            "plan_id": q.get("plan_id"),
            "remaining_percent": q.get("remaining_percent"),
            "chats": (ast_list + rp_list)[:20],
            "total_chats": len(ast_list) + len(rp_list),
        })

    plans_brief = [
        {
            "id": p.get("id"),
            "name": p.get("name"),
            "price_usd": p.get("price_usd"),
            "monthly_usd_budget": p.get("monthly_usd_budget"),
            "daily_usd_limit": p.get("daily_usd_limit"),
            "weekly_usd_limit": p.get("weekly_usd_limit"),
            "max_reasoning_level": p.get("max_reasoning_level"),
            "active": p.get("active", True),
        }
        for p in DB.get("subscription_plans", [])
    ]
    secret_keys = {"venice_api_key", "firecrawl_api_key", "bank_webhook_secret", "bank_api_key"}
    settings_brief = {
        k: ("***configured***" if (k in secret_keys and v) else v)
        for k, v in (DB.get("settings") or {}).items()
        if not str(k).startswith("_")
    }
    sys_overview = {
        "ram_usage_mb": get_ram_usage_mb(),
        "ram_limit_mb": 512,
        "media_count": len(DB.get("media", {})),
        "assistant_chats_count": len(DB.get("assistant_chats", {})),
        "rp_chats_count": len(DB.get("chats", {})),
        "error_logs_count": len(DB.get("api_error_logs", [])),
        "recent_errors": [
            {"source": e.get("source"), "status": e.get("status_code"), "model": e.get("model_id"), "err": str(e.get("raw_error") or "")[:120]}
            for e in (DB.get("api_error_logs") or [])[-5:]
        ],
        "usage_logs_count": len(DB.get("usage_logs", [])),
        "access_keys_count": len(DB.get("access_keys", {})),
        "devices_count": len(DB.get("authorized_devices", {})),
        "bank_config": {
            "bank_site_url": DB["settings"].get("bank_site_url", ""),
            "bank_checkout_path": DB["settings"].get("bank_checkout_path", "/checkout"),
        },
    }

    sys_msg = (
        "You are the Aethel Admin AI Assistant (claude-haiku-5-5), fully integrated with every panel in Admin HTML "
        "(Pricing & Sync, Subscriptions & Bank, Routing & Uncensored, Models, Usage & Error Logs, Users & Access Keys, RAM/Media/Chats & System Settings).\n"
        "Understand the admin's natural-language request (and any recent conversation turns) and output a valid JSON object with:\n"
        "1. \"reply\": A concise explanation (match admin's language: Turkish or English) of what you inspected or changed.\n"
        "2. \"actions\": A list of server actions to execute (use [] if purely answering a question). Supported actions:\n"
        "   - {\"type\": \"set_config\", \"key\": \"agent_max_steps|max_images_per_turn|credit_per_usd|profit_margin|pricing_auto_sync_hours|assistant_image_model_id|assistant_edit_model_id|assistant_video_model_id|refusal_judge_model_id\", \"value\": ...}\n"
        "   - {\"type\": \"set_uncensored_chain\", \"model_ids\": [\"id1\", \"id2\", ...]}\n"
        "   - {\"type\": \"toggle_model\", \"model_id\": \"id\", \"active\": true|false}\n"
        "   - {\"type\": \"bulk_toggle_models\", \"active\": true|false, \"model_type\": \"optional: chat|image|video|tts|asr|music\"}\n"
        "   - {\"type\": \"update_model\", \"model_id\": \"id\", \"name\": \"...\", \"short_desc\": \"...\", \"sort_order\": 10, \"is_legacy\": false, \"active\": true, \"supports_vision\": true}\n"
        "   - {\"type\": \"delete_model\", \"model_id\": \"id\"}\n"
        "   - {\"type\": \"sync_pricing\", \"add_missing\": false} | {\"type\": \"audit_pricing\", \"apply_fixes\": true}\n"
        "   - {\"type\": \"apply_whitelabel\"}\n"
        "   - {\"type\": \"set_user_credits\", \"username\": \"...\", \"credits\": 10000}\n"
        "   - {\"type\": \"add_user_credits\", \"username\": \"...\", \"amount\": 5000}\n"
        "   - {\"type\": \"upsert_user\", \"username\": \"...\", \"role\": \"user|admin\", \"char_limit\": 3, \"train_limit\": 1, \"allowed_models\": [\"*\"]}\n"
        "   - {\"type\": \"delete_user\", \"username\": \"...\"}\n"
        "   - {\"type\": \"assign_user_plan\", \"username\": \"...\", \"plan_id\": \"...\"}\n"
        "   - {\"type\": \"reset_user_quota\", \"username\": \"...\"}\n"
        "   - {\"type\": \"upsert_plan\", \"id\": \"...\", \"name\": \"...\", \"price_usd\": 9.9, \"monthly_usd_budget\": 5.0, \"daily_usd_limit\": 1.0, \"weekly_usd_limit\": 3.0, \"max_reasoning_level\": 6, \"active\": true}\n"
        "   - {\"type\": \"delete_plan\", \"plan_id\": \"...\"}\n"
        "   - {\"type\": \"set_bank_config\", \"bank_site_url\": \"...\", \"bank_checkout_path\": \"/checkout\"}\n"
        "   - {\"type\": \"set_setting\", \"key\": \"...\", \"value\": \"...\"}\n"
        "   - {\"type\": \"delete_setting\", \"key\": \"...\"}\n"
        "   - {\"type\": \"clear_error_logs\"}\n"
        "   - {\"type\": \"delete_ram_items\", \"target\": \"all_media|user_chats|items\", \"username\": \"optional\", \"items\": [{\"category\": \"assistant_chat|rp_chat|db_media\", \"id\": \"...\"}]}\n"
        "   - {\"type\": \"create_access_key\", \"label\": \"...\", \"expires_days\": 30} | {\"type\": \"delete_access_key\", \"key\": \"...\"}\n"
        "Return ONLY raw JSON (no markdown fences). Match exact IDs/usernames from the snapshot."
    )
    user_msg = (
        f"SYSTEM OVERVIEW:\n{json.dumps(sys_overview, ensure_ascii=False)}\n\n"
        f"PRICING & AGENT CONFIG:\n{json.dumps(cfg, ensure_ascii=False)}\n\n"
        f"SUBSCRIPTION PLANS:\n{json.dumps(plans_brief, ensure_ascii=False)}\n\n"
        f"MODELS:\n{json.dumps(models_brief, ensure_ascii=False)}\n\n"
        f"USERS & CHATS:\n{json.dumps(users_brief, ensure_ascii=False)}\n\n"
        f"SETTINGS:\n{json.dumps(settings_brief, ensure_ascii=False)}\n\n"
        f"ADMIN REQUEST:\n{instruction}"
    )

    llm_msgs = [{"role": "system", "content": sys_msg}]
    for h in history[-6:]:
        if isinstance(h, dict) and h.get("role") in ("user", "assistant") and h.get("content"):
            llm_msgs.append({"role": h["role"], "content": str(h["content"])[:600]})
    llm_msgs.append({"role": "user", "content": user_msg})

    try:
        raw_reply, _ = call_llm_api_with_usage(
            llm_msgs,
            "claude-haiku-5-5",
            temperature=0.1,
            max_tokens=2000,
        )
        cleaned = re.sub(r'^```(?:json)?\s*|\s*```$', '', (raw_reply or "").strip(), flags=re.IGNORECASE)
        parsed = json.loads(cleaned)
        if not isinstance(parsed, dict):
            raise ValueError("Invalid JSON object from Admin AI")
    except Exception as e:
        return jsonify({"error": sanitize_user_error(f"Admin AI error: {e}")}), 500

    actions = parsed.get("actions") if isinstance(parsed.get("actions"), list) else []
    executed = []

    with db_lock:
        for act in actions[:25]:
            if not isinstance(act, dict):
                continue
            atype = str(act.get("type") or "").strip()
            if atype == "set_config":
                k = str(act.get("key") or "").strip()
                v = act.get("value")
                if k == "agent_max_steps":
                    DB["settings"][k] = str(max(1, min(30, int(float(v)))))
                    executed.append(f"agent_max_steps={DB['settings'][k]}")
                elif k == "max_images_per_turn":
                    DB["settings"][k] = str(max(1, min(8, int(float(v)))))
                    executed.append(f"max_images_per_turn={DB['settings'][k]}")
                elif k == "credit_per_usd":
                    DB["settings"][k] = str(max(1, int(float(v))))
                    executed.append(f"credit_per_usd={DB['settings'][k]}")
                elif k == "profit_margin":
                    DB["settings"][k] = str(max(0.1, round(float(v), 4)))
                    executed.append(f"profit_margin={DB['settings'][k]}")
                elif k == "pricing_auto_sync_hours":
                    DB["settings"][k] = str(max(0, int(float(v))))
                    executed.append(f"pricing_auto_sync_hours={DB['settings'][k]}")
                elif k in ("assistant_image_model_id", "assistant_edit_model_id", "assistant_video_model_id", "refusal_judge_model_id"):
                    DB["settings"][k] = str(v or "").strip()
                    executed.append(f"{k}={DB['settings'][k]}")
            elif atype == "set_uncensored_chain":
                mids = act.get("model_ids") if isinstance(act.get("model_ids"), list) else []
                clean_mids = [str(x).strip() for x in mids if str(x).strip()]
                DB["settings"]["uncensored_fallback_models"] = json.dumps(clean_mids)
                executed.append(f"uncensored_fallback_models={clean_mids}")
            elif atype == "toggle_model":
                mid = str(act.get("model_id") or "").strip()
                active_val = bool(act.get("active", True))
                for m in DB.get("models", []):
                    if m.get("id") == mid or m.get("api_model_id") == mid:
                        m["active"] = active_val
                        executed.append(f"model[{m.get('id')}].active={active_val}")
            elif atype == "bulk_toggle_models":
                active_val = bool(act.get("active", True))
                mtype_f = str(act.get("model_type") or "").strip()
                cnt_t = 0
                for m in DB.get("models", []):
                    if not mtype_f or m.get("type") == mtype_f:
                        m["active"] = active_val
                        cnt_t += 1
                executed.append(f"bulk_toggle({mtype_f or 'all'})={active_val} ({cnt_t})")
            elif atype == "update_model":
                mid = str(act.get("model_id") or "").strip()
                for m in DB.get("models", []):
                    if m.get("id") == mid or m.get("api_model_id") == mid:
                        for fk in ("name", "short_desc"):
                            if fk in act:
                                m[fk] = str(act[fk] or "").strip()
                        if "sort_order" in act:
                            m["sort_order"] = int(float(act["sort_order"]))
                        for bk in ("is_legacy", "active", "supports_vision"):
                            if bk in act:
                                m[bk] = bool(act[bk])
                        if isinstance(act.get("tags"), list):
                            m["tags"] = [str(t).strip() for t in act["tags"] if str(t).strip()]
                        executed.append(f"model[{m.get('id')}] updated")
            elif atype == "delete_model":
                mid = str(act.get("model_id") or "").strip()
                before_l = len(DB.get("models", []))
                DB["models"] = [m for m in DB.get("models", []) if m.get("id") != mid and m.get("api_model_id") != mid]
                if len(DB["models"]) != before_l:
                    executed.append(f"deleted model[{mid}]")
            elif atype == "sync_pricing":
                res_s = pricing_engine.sync_venice_pricing(DB, add_missing=bool(act.get("add_missing", False)))
                if res_s.get("success"):
                    executed.append("sync_pricing completed")
            elif atype == "audit_pricing":
                res_a = pricing_engine.audit_venice_pricing(DB, apply_fixes=bool(act.get("apply_fixes", True)))
                if res_a.get("success"):
                    executed.append("audit_pricing completed")
            elif atype == "apply_whitelabel":
                for m in DB.get("models", []):
                    info = pricing_engine.classify_model_branding(m.get("api_model_id", ""), m.get("type", "chat"), m.get("license_notice", ""), m.get("name", ""))
                    m["name"] = info.get("aethel_name") or m.get("name")
                    m["aethel_name"] = m["name"]
                executed.append("apply_whitelabel completed")
            elif atype == "set_user_credits":
                uname = str(act.get("username") or "").strip()
                if uname in DB.get("users", {}):
                    DB["users"][uname]["credits"] = max(0, int(float(act.get("credits") or 0)))
                    executed.append(f"user[{uname}].credits={DB['users'][uname]['credits']}")
            elif atype == "add_user_credits":
                uname = str(act.get("username") or "").strip()
                if uname in DB.get("users", {}):
                    cur = int(DB["users"][uname].get("credits") or 0)
                    DB["users"][uname]["credits"] = max(0, cur + int(float(act.get("amount") or 0)))
                    executed.append(f"user[{uname}].credits={DB['users'][uname]['credits']}")
            elif atype == "upsert_user":
                uname = str(act.get("username") or "").strip()
                if uname and uname in DB.get("users", {}):
                    u_rec = DB["users"][uname]
                    if "role" in act and act["role"] in ("user", "admin") and uname != "Admin":
                        u_rec["role"] = act["role"]
                    if "char_limit" in act:
                        u_rec["char_limit"] = max(0, int(float(act["char_limit"])))
                    if "train_limit" in act:
                        u_rec["train_limit"] = max(0, int(float(act["train_limit"])))
                    if isinstance(act.get("allowed_models"), list):
                        u_rec["allowed_models"] = [str(x).strip() for x in act["allowed_models"] if str(x).strip()] or ["*"]
                    executed.append(f"user[{uname}] updated")
            elif atype == "delete_user":
                uname = str(act.get("username") or "").strip()
                if uname and uname != "Admin" and uname in DB.get("users", {}):
                    del DB["users"][uname]
                    executed.append(f"deleted user[{uname}]")
            elif atype == "assign_user_plan":
                uname = str(act.get("username") or "").strip()
                pid = str(act.get("plan_id") or "").strip()
                if uname in DB.get("users", {}) and pid:
                    subscription_engine.assign_plan_to_user(DB["users"][uname], DB, pid, reset_cycle=False)
                    executed.append(f"user[{uname}].plan={pid}")
            elif atype == "reset_user_quota":
                uname = str(act.get("username") or "").strip()
                if uname in DB.get("users", {}):
                    subscription_engine.reset_user_usage_cycle(DB["users"][uname], DB)
                    executed.append(f"user[{uname}] quota reset")
            elif atype == "upsert_plan":
                pid = str(act.get("id") or "").strip()
                if pid:
                    plans = DB.setdefault("subscription_plans", [])
                    p_rec = next((p for p in plans if p.get("id") == pid), None)
                    if not p_rec:
                        p_rec = {"id": pid, "name": pid, "features": ["chat", "vision", "audio"]}
                        plans.append(p_rec)
                    if "name" in act:
                        p_rec["name"] = str(act["name"] or pid).strip()
                    for nk in ("price_usd", "monthly_usd_budget", "daily_usd_limit", "weekly_usd_limit"):
                        if nk in act:
                            p_rec[nk] = max(0.0, float(act[nk]))
                    if "max_reasoning_level" in act:
                        p_rec["max_reasoning_level"] = max(1, min(6, int(float(act["max_reasoning_level"]))))
                    if "active" in act:
                        p_rec["active"] = bool(act["active"])
                    executed.append(f"plan[{pid}] updated")
            elif atype == "delete_plan":
                pid = str(act.get("plan_id") or "").strip()
                if pid and pid != "free":
                    DB["subscription_plans"] = [p for p in DB.get("subscription_plans", []) if p.get("id") != pid]
                    executed.append(f"deleted plan[{pid}]")
            elif atype == "set_bank_config":
                for bk in ("bank_site_url", "bank_checkout_path"):
                    if bk in act:
                        DB.setdefault("settings", {})[bk] = str(act[bk] or "").strip()
                executed.append("bank_config updated")
            elif atype == "set_setting":
                k = str(act.get("key") or "").strip()
                if k and not k.startswith("_"):
                    DB.setdefault("settings", {})[k] = str(act.get("value") or "")
                    executed.append(f"settings[{k}] updated")
            elif atype == "delete_setting":
                k = str(act.get("key") or "").strip()
                if k in DB.get("settings", {}):
                    del DB["settings"][k]
                    executed.append(f"deleted settings[{k}]")
            elif atype == "clear_error_logs":
                DB["api_error_logs"] = []
                executed.append("cleared api_error_logs")
            elif atype == "delete_ram_items":
                tgt = str(act.get("target") or "items").strip()
                if tgt == "all_media":
                    cnt_m = len(DB.get("media", {}))
                    for m in DB.get("media", {}).values():
                        try:
                            os.remove(os.path.join(MEDIA_DIR, os.path.basename(clean_media_path(m["file_path"]))))
                        except Exception:
                            pass
                    DB["media"] = {}
                    executed.append(f"deleted all media ({cnt_m})")
                elif tgt == "user_chats":
                    u_del = str(act.get("username") or "").strip()
                    if u_del:
                        rm_ast = [cid for cid, c in DB.get("assistant_chats", {}).items() if c.get("user") == u_del]
                        rm_rp = [cid for cid, c in DB.get("chats", {}).items() if c.get("user") == u_del]
                        for cid in rm_ast:
                            del DB["assistant_chats"][cid]
                        for cid in rm_rp:
                            del DB["chats"][cid]
                        executed.append(f"deleted {len(rm_ast)+len(rm_rp)} chats of {u_del}")
                elif tgt == "items" and isinstance(act.get("items"), list):
                    del_cnt = 0
                    for it in act["items"]:
                        if not isinstance(it, dict):
                            continue
                        cat_i, id_i = it.get("category"), it.get("id")
                        if cat_i in ("temp_media", "db_media") and id_i in DB.get("media", {}):
                            try:
                                os.remove(os.path.join(MEDIA_DIR, os.path.basename(clean_media_path(DB["media"][id_i]["file_path"]))))
                            except Exception:
                                pass
                            del DB["media"][id_i]
                            del_cnt += 1
                        elif cat_i == "rp_chat" and id_i in DB.get("chats", {}):
                            del DB["chats"][id_i]
                            del_cnt += 1
                        elif cat_i == "assistant_chat" and id_i in DB.get("assistant_chats", {}):
                            del DB["assistant_chats"][id_i]
                            del_cnt += 1
                    executed.append(f"deleted {del_cnt} ram/chat items")
            elif atype == "create_access_key":
                lbl = str(act.get("label") or "Admin AI Key").strip()[:80]
                exp_days = max(1, min(3650, int(float(act.get("expires_days") or 30))))
                new_k = "AETHEL-" + uuid.uuid4().hex[:12].upper()
                DB.setdefault("access_keys", {})[new_k] = {
                    "key": new_k,
                    "label": lbl,
                    "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "expires_at": (datetime.now() + timedelta(days=exp_days)).strftime("%Y-%m-%d %H:%M:%S"),
                    "used_by": [],
                }
                executed.append(f"created key {new_k}")
            elif atype == "delete_access_key":
                ak = str(act.get("key") or "").strip()
                if ak in DB.get("access_keys", {}):
                    del DB["access_keys"][ak]
                    executed.append(f"deleted key {ak}")

        if executed:
            pricing_engine.refresh_all_model_costs(DB)
            save_db_unlocked()

    return jsonify({
        "success": True,
        "reply": str(parsed.get("reply") or "İşlem tamamlandı."),
        "executed": executed
    })


@app.route("/api/admin/usage-logs", methods=["GET"])
@admin_required
def api_admin_usage_logs():
    user_filter = (request.args.get("username") or "").strip().lower()
    logs = list(reversed(DB.get("usage_logs", [])))
    if user_filter:
        logs = [l for l in logs if user_filter in str(l.get("username", "")).lower()]
    return jsonify({"success": True, "logs": logs[:300]})


@app.route("/api/admin/access-keys", methods=["GET", "POST"])
@admin_required
def api_admin_access_keys():
    DB.setdefault("access_keys", {})
    DB.setdefault("authorized_devices", {})
    if request.method == "GET":
        return jsonify({
            "success": True,
            "access_keys": list(DB["access_keys"].values()),
            "authorized_devices": list(DB["authorized_devices"].values())
        })
    import secrets
    data = request.json or {}
    manual_key = (data.get("key") or "").strip()
    if manual_key:
        if manual_key in DB["access_keys"]:
            return jsonify({"error": "This access key already exists."}), 400
        new_key = manual_key
    else:
        new_key = "nx_" + secrets.token_urlsafe(24)
    DB["access_keys"][new_key] = {
        "key": new_key,
        "used": False,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "used_by_device": "",
        "used_at": ""
    }
    save_db()
    return jsonify({"success": True, "key": new_key, "record": DB["access_keys"][new_key]})


@app.route("/api/admin/access-keys/<path:key>", methods=["DELETE"])
@admin_required
def api_admin_delete_access_key(key):
    if key in DB.setdefault("access_keys", {}):
        del DB["access_keys"][key]
        save_db()
    return jsonify({"success": True})


@app.route("/api/admin/devices/<path:device_id>", methods=["DELETE"])
@admin_required
def api_admin_delete_device(device_id):
    if device_id in DB.setdefault("authorized_devices", {}):
        del DB["authorized_devices"][device_id]
    if device_id in DB.setdefault("device_tokens", {}):
        del DB["device_tokens"][device_id]
    save_db()
    return jsonify({"success": True})


@app.route("/api/admin/settings", methods=["POST"])
@admin_required
def api_admin_update_settings():
    for k, v in (request.json or {}).get("settings", {}).items():
        if str(k).strip():
            DB["settings"][str(k).strip()] = str(v)
    pricing_engine.refresh_all_model_costs(DB)
    save_db()
    return jsonify({"success": True, "settings": DB["settings"]})


@app.route("/api/admin/settings/<key>", methods=["DELETE"])
@admin_required
def api_admin_delete_setting(key):
    if key in DB["settings"]:
        del DB["settings"][key]
        save_db()
    return jsonify({"success": True})


@app.route("/api/admin/users", methods=["POST"])
@admin_required
def api_admin_save_user():
    data = request.json or {}
    username = (data.get("username") or "").strip()
    if not username:
        return jsonify({"error": "Username is required."}), 400

    existing = DB["users"].get(username, {})
    allowed = data.get("allowed_models", existing.get("allowed_models", ["*"]))
    if isinstance(allowed, str):
        allowed = [x.strip() for x in allowed.split(",") if x.strip()] or ["*"]

    new_plain_pw = (data.get("password") or "").strip()
    if new_plain_pw:
        pw_hash = security_utils.hash_secret(new_plain_pw)
    elif existing.get("password_hash"):
        pw_hash = existing["password_hash"]
    else:
        pw_hash = security_utils.hash_secret("456456456" if username == "Admin" else "1234")

    rec = {
        "username": username,
        "password_hash": pw_hash,
        "role": "admin" if username == "Admin" else data.get("role", existing.get("role", "user")),
        "credits": int(data.get("credits", existing.get("credits", 10000))),
        "char_limit": int(data.get("char_limit", existing.get("char_limit", 3))),
        "train_limit": int(data.get("train_limit", existing.get("train_limit", 1))),
        "allowed_models": allowed,
        "banned": False if username == "Admin" else bool(data.get("banned", existing.get("banned", False))),
        "persona_name": existing.get("persona_name", username),
        "persona_desc": existing.get("persona_desc", "Adventurer"),
        "show_in_directory": existing.get("show_in_directory", True),
        "preferences": existing.get("preferences", {}),
        "created_at": existing.get("created_at", datetime.now().strftime("%Y-%m-%d %H:%M"))
    }
    if existing.get("recovery_key_hash"):
        rec["recovery_key_hash"] = existing["recovery_key_hash"]
    DB["users"][username] = rec
    save_db()
    return jsonify({"success": True})


@app.route("/api/admin/users/<username>", methods=["DELETE"])
@admin_required
def api_admin_delete_user(username):
    if username == "Admin":
        return jsonify({"error": "Founder account cannot be deleted."}), 400
    if username in DB["users"]:
        del DB["users"][username]
        save_db()
    return jsonify({"success": True})


def _opt_float(val):
    if val is None or str(val).strip() == "":
        return None
    try:
        return round(float(val), 6)
    except Exception:
        return None


@app.route("/api/admin/models", methods=["POST"])
@admin_required
def api_admin_save_model():
    data = request.json or {}
    mid = data.get("id") or ("mdl_" + uuid.uuid4().hex[:6])
    existing = next((m for m in DB["models"] if m["id"] == mid), {})

    model_obj = dict(existing)
    model_obj.update({
        "id": mid,
        "name": (data.get("name") or existing.get("name") or "New Model").strip(),
        "api_model_id": (data.get("api_model_id") or existing.get("api_model_id") or "venice-uncensored").strip(),
        "type": data.get("type", existing.get("type", "chat")),
        "cost": max(1, int(data.get("cost", existing.get("cost", 1)) or 1)),
        "endpoint_override": (data.get("endpoint_override") if "endpoint_override" in data else existing.get("endpoint_override", "")).strip(),
        "active": bool(data.get("active", existing.get("active", True))),
        "manual_override": bool(data.get("manual_override", existing.get("manual_override", False))),
        "short_desc": str(data.get("short_desc") if "short_desc" in data else existing.get("short_desc", "")).strip()[:200],
        "is_legacy": bool(data.get("is_legacy", existing.get("is_legacy", False))),
        "sort_order": int(data.get("sort_order") if data.get("sort_order") is not None else existing.get("sort_order", 100) or 100)
    })
    if "input_usd_per_1m" in data:
        model_obj["input_usd_per_1m"] = _opt_float(data.get("input_usd_per_1m"))
    if "output_usd_per_1m" in data:
        model_obj["output_usd_per_1m"] = _opt_float(data.get("output_usd_per_1m"))
    if "unit_usd" in data:
        model_obj["unit_usd"] = _opt_float(data.get("unit_usd"))
    if "edit_usd" in data:
        model_obj["edit_usd"] = _opt_float(data.get("edit_usd"))

    info = pricing_engine.compute_model_display_credits(model_obj, DB)
    model_obj["cost"] = info["cost"]
    if "edit_cost" in info:
        model_obj["edit_cost"] = info["edit_cost"]

    replaced = False
    for i, m in enumerate(DB["models"]):
        if m["id"] == mid:
            DB["models"][i] = model_obj
            replaced = True
            break
    if not replaced:
        DB["models"].append(model_obj)
    save_db()
    return jsonify({"success": True, "model": pricing_engine.enrich_model_with_pricing(model_obj, DB)})


@app.route("/api/admin/models/<mid>/toggle", methods=["POST"])
@admin_required
def api_admin_toggle_model(mid):
    data = request.json or {}
    field = data.get("field")
    if field not in ("active", "manual_override", "is_legacy"):
        return jsonify({"error": "Invalid toggle field."}), 400
    for m in DB["models"]:
        if m["id"] == mid:
            m[field] = bool(data.get("value", not m.get(field, False)))
            save_db()
            return jsonify({"success": True, "model": pricing_engine.enrich_model_with_pricing(m, DB)})
    return jsonify({"error": "Model not found."}), 404


@app.route("/api/admin/models/<mid>", methods=["DELETE"])
@admin_required
def api_admin_delete_model(mid):
    DB["models"] = [m for m in DB["models"] if m["id"] != mid]
    save_db()
    return jsonify({"success": True})


@app.route("/api/admin/models/clear-all", methods=["POST"])
@admin_required
def api_admin_models_clear_all():
    with db_lock:
        removed = len(DB.get("models") or [])
        DB["models"] = []
        DB.setdefault("settings", {})["_curated_models_reset_v1"] = True
        save_db_unlocked()
    return jsonify({"success": True, "removed": removed})


@app.route("/api/admin/ram/delete", methods=["POST"])
@app.route("/api/admin/ram/bulk-delete", methods=["POST"])
@admin_required
def api_admin_ram_delete():
    data = request.json or {}
    items = data.get("items") if isinstance(data.get("items"), list) else None
    if items is None:
        items = [{"category": data.get("category"), "id": data.get("id")}]

    deleted = 0
    with db_lock:
        for it in items:
            if not isinstance(it, dict):
                continue
            cat, iid = it.get("category"), it.get("id")
            if cat in ("temp_media", "db_media"):
                if iid == "ALL":
                    deleted += len(DB.get("media", {}))
                    for m in DB.get("media", {}).values():
                        try:
                            os.remove(os.path.join(MEDIA_DIR, os.path.basename(clean_media_path(m["file_path"]))))
                        except Exception:
                            pass
                    DB["media"] = {}
                elif iid in DB.get("media", {}):
                    try:
                        os.remove(os.path.join(MEDIA_DIR, os.path.basename(clean_media_path(DB["media"][iid]["file_path"]))))
                    except Exception:
                        pass
                    del DB["media"][iid]
                    deleted += 1
            elif cat == "rp_chat" and iid in DB.get("chats", {}):
                del DB["chats"][iid]
                deleted += 1
            elif cat == "assistant_chat" and iid in DB.get("assistant_chats", {}):
                del DB["assistant_chats"][iid]
                deleted += 1
        save_db_unlocked()
    return jsonify({"success": True, "deleted": deleted})


@app.route("/api/admin/db/export", methods=["GET"])
@admin_required
def api_admin_export_db():
    # Ensure zero plain-text passwords or recovery keys exist in backup export
    export_copy = json.loads(json.dumps(DB, ensure_ascii=False))
    security_utils.migrate_users_security(export_copy)
    json_bytes = json.dumps(export_copy, ensure_ascii=False, indent=2).encode("utf-8")
    return send_file(
        BytesIO(json_bytes),
        mimetype="application/json",
        as_attachment=True,
        download_name=f"aethel_db_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    )


@app.route("/api/admin/db/import", methods=["POST"])
@admin_required
def api_admin_import_db():
    global DB
    loaded = json.load(request.files["file"]) if "file" in request.files else request.json
    if not isinstance(loaded, dict) or "settings" not in loaded:
        return jsonify({"error": "Invalid JSON format!"}), 400

    existing_media = DB.get("media", {})
    loaded = ensure_db_compatibility(loaded)
    if existing_media:
        for mid, m in existing_media.items():
            loaded.setdefault("media", {}).setdefault(mid, m)

    with db_lock:
        DB = loaded
        sync_disk_media_to_db()
        save_db_unlocked()
    return jsonify({"success": True})


@app.route("/api/admin/media/export", methods=["GET"])
@admin_required
def api_admin_export_media():
    with db_lock:
        media_snapshot = [
            (mid, dict(m))
            for mid, m in DB.get("media", {}).items()
            if isinstance(m, dict)
        ]

    def _stream_media_backup():
        conn = get_pg_conn(retries=1)
        try:
            def _read_blob(fname):
                safe = os.path.basename(clean_media_path(fname))
                if not safe:
                    return None, None
                fpath = os.path.join(MEDIA_DIR, safe)
                if os.path.exists(fpath):
                    try:
                        with open(fpath, "rb") as f:
                            return _guess_media_mime(safe), f.read()
                    except Exception:
                        pass
                if conn:
                    try:
                        with conn.cursor() as cur:
                            cur.execute(
                                "SELECT mime_type, data FROM media_blobs WHERE filename = %s;",
                                (safe,),
                            )
                            row = cur.fetchone()
                            if row and row[1]:
                                return row[0] or _guess_media_mime(safe), bytes(row[1])
                    except Exception:
                        pass
                return None, None

            exported_at = json.dumps(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            yield f'{{"bundle_type":"aethel_media_backup","exported_at":{exported_at},"media":{{'

            exported_fnames = set()
            first = True
            for mid, entry in media_snapshot:
                fname = os.path.basename(clean_media_path(entry.get("file_path", "")))
                if fname:
                    mime_t, raw_b = _read_blob(fname)
                    if raw_b:
                        entry["file_b64"] = base64.b64encode(raw_b).decode("ascii")
                        entry["filename"] = fname
                        entry["mime_type"] = mime_t or _guess_media_mime(fname)
                        exported_fnames.add(fname)
                prefix = "," if not first else ""
                first = False
                yield prefix + json.dumps(str(mid), ensure_ascii=False) + ":" + json.dumps(
                    entry, ensure_ascii=False, separators=(",", ":")
                )

            yield '},"extra_blobs":{'

            extra_names = set()
            if os.path.isdir(MEDIA_DIR):
                try:
                    for fn in os.listdir(MEDIA_DIR):
                        if fn and not fn.startswith("."):
                            extra_names.add(fn)
                except Exception:
                    pass
            if conn:
                try:
                    with conn.cursor() as cur:
                        cur.execute("SELECT filename FROM media_blobs;")
                        for r in cur.fetchall():
                            if r and r[0]:
                                extra_names.add(os.path.basename(str(r[0])))
                except Exception:
                    pass

            first_extra = True
            for fname in sorted(extra_names - exported_fnames):
                mime_t, raw_b = _read_blob(fname)
                if not raw_b:
                    continue
                prefix = "," if not first_extra else ""
                first_extra = False
                blob_obj = {
                    "mime_type": mime_t or _guess_media_mime(fname),
                    "file_b64": base64.b64encode(raw_b).decode("ascii"),
                }
                yield prefix + json.dumps(fname, ensure_ascii=False) + ":" + json.dumps(
                    blob_obj, ensure_ascii=False, separators=(",", ":")
                )

            yield "}}"
        finally:
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass

    dl_name = f"aethel_media_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    return Response(
        stream_with_context(_stream_media_backup()),
        mimetype="application/json",
        headers={"Content-Disposition": f'attachment; filename="{dl_name}"'},
    )


@app.route("/api/admin/media/import", methods=["POST"])
@admin_required
def api_admin_import_media():
    loaded = json.load(request.files["file"]) if "file" in request.files else request.json
    m_dict = loaded.get("media") if isinstance(loaded, dict) and "media" in loaded else (loaded if isinstance(loaded, dict) else None)
    if not isinstance(m_dict, dict):
        return jsonify({"error": "Media data not found!"}), 400
    extra_blobs = loaded.get("extra_blobs") if isinstance(loaded, dict) and isinstance(loaded.get("extra_blobs"), dict) else {}

    conn = get_pg_conn(retries=1)
    pending_commits = 0
    c = 0
    files_saved_to_disk = 0
    files_saved_to_pg = 0
    missing_binary_count = 0
    extra_restored = 0

    def _persist_blob(fname, mime_t, raw_bytes):
        nonlocal files_saved_to_disk, files_saved_to_pg, pending_commits
        safe_fn = os.path.basename(clean_media_path(fname))
        if not safe_fn or not raw_bytes:
            return
        try:
            with open(os.path.join(MEDIA_DIR, safe_fn), "wb") as wf:
                wf.write(raw_bytes)
            files_saved_to_disk += 1
        except Exception as e:
            print(f"[MEDYA YAZMA HATASI]: {e}")
        if conn and psycopg2 is not None:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO media_blobs (filename, mime_type, data)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (filename) DO UPDATE SET
                            mime_type = EXCLUDED.mime_type,
                            data = EXCLUDED.data;
                        """,
                        (safe_fn, mime_t or _guess_media_mime(safe_fn), psycopg2.Binary(raw_bytes)),
                    )
                files_saved_to_pg += 1
                pending_commits += 1
                if pending_commits >= 10:
                    conn.commit()
                    pending_commits = 0
            except Exception as e:
                print(f"[PG MEDYA IMPORT HATASI]: {e}")

    try:
        with db_lock:
            DB.setdefault("media", {})
            for mid, m in m_dict.items():
                if not isinstance(m, dict) or "type" not in m:
                    continue
                entry = dict(m)
                b64_str = entry.pop("file_b64", None)
                explicit_mime = entry.pop("mime_type", None)
                fname = os.path.basename(
                    clean_media_path(entry.pop("filename", None) or os.path.basename(entry.get("file_path", f"aethel_{mid}.png")))
                ) or f"aethel_{mid}.png"
                if b64_str and isinstance(b64_str, str):
                    try:
                        raw_b = base64.b64decode(b64_str)
                        _persist_blob(fname, explicit_mime or _guess_media_mime(fname), raw_b)
                    except Exception as e:
                        print(f"[MEDYA BASE64 HATASI]: {e}")
                        missing_binary_count += 1
                else:
                    missing_binary_count += 1
                entry["file_path"] = f"/static/media/{fname}"
                DB["media"][mid] = entry
                c += 1

            for raw_fname, blob_meta in extra_blobs.items():
                safe_fn = os.path.basename(clean_media_path(raw_fname))
                if not safe_fn:
                    continue
                b64_str = blob_meta.get("file_b64") if isinstance(blob_meta, dict) else (blob_meta if isinstance(blob_meta, str) else None)
                mime_t = blob_meta.get("mime_type") if isinstance(blob_meta, dict) else None
                if not b64_str or not isinstance(b64_str, str):
                    continue
                try:
                    raw_b = base64.b64decode(b64_str)
                    _persist_blob(safe_fn, mime_t or _guess_media_mime(safe_fn), raw_b)
                    extra_restored += 1
                except Exception as e:
                    print(f"[EXTRA MEDYA IMPORT HATASI]: {e}")

            if conn and pending_commits > 0:
                try:
                    conn.commit()
                    pending_commits = 0
                except Exception as e:
                    print(f"[PG MEDYA COMMIT HATASI]: {e}")

            save_db_unlocked()
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass

    return jsonify({
        "success": True,
        "restored_count": c,
        "files_saved_to_disk": files_saved_to_disk,
        "files_saved_to_pg": files_saved_to_pg,
        "extra_restored": extra_restored,
        "missing_binary_count": missing_binary_count,
    })


@app.route("/api/admin/media/migrate-from-pg", methods=["POST"])
@admin_required
def api_admin_migrate_media_from_pg():
    if psycopg2 is None or not DATABASE_URL:
        return jsonify({"error": "Target PostgreSQL database is not configured."}), 400
    body = request.get_json(silent=True) or {}
    src_url = str(body.get("source_database_url") or "").strip()
    if not src_url.startswith(("postgres://", "postgresql://")):
        return jsonify({"error": "Enter a valid PostgreSQL URL (postgresql://...)."}), 400

    src_conn = None
    dst_conn = None
    try:
        try:
            src_conn = psycopg2.connect(src_url, connect_timeout=12)
        except Exception as e:
            err_l = str(e).lower()
            stripped = _strip_channel_binding(src_url)
            if stripped != src_url and ("channel_binding" in err_l or "channel binding" in err_l or "scram" in err_l):
                src_conn = psycopg2.connect(stripped, connect_timeout=12)
            else:
                raise

        dst_conn = get_pg_conn(retries=1)
        if not dst_conn:
            return jsonify({"error": "Could not connect to target PostgreSQL database."}), 500

        with dst_conn.cursor() as cur:
            cur.execute("SELECT filename FROM media_blobs;")
            existing_set = {os.path.basename(str(r[0])) for r in cur.fetchall() if r and r[0]}

        with src_conn.cursor() as cur:
            cur.execute("SELECT filename FROM media_blobs;")
            src_names = [os.path.basename(str(r[0])) for r in cur.fetchall() if r and r[0]]

        copied = 0
        skipped = 0
        pending = 0
        for fname in src_names:
            if fname in existing_set:
                skipped += 1
                continue
            with src_conn.cursor() as scur:
                scur.execute("SELECT mime_type, data FROM media_blobs WHERE filename = %s;", (fname,))
                row = scur.fetchone()
            if not row or not row[1]:
                continue
            mime_t = row[0] or _guess_media_mime(fname)
            raw_b = bytes(row[1])
            try:
                with open(os.path.join(MEDIA_DIR, fname), "wb") as wf:
                    wf.write(raw_b)
            except Exception:
                pass
            with dst_conn.cursor() as dcur:
                dcur.execute(
                    """
                    INSERT INTO media_blobs (filename, mime_type, data)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (filename) DO NOTHING;
                    """,
                    (fname, mime_t, psycopg2.Binary(raw_b)),
                )
            existing_set.add(fname)
            copied += 1
            pending += 1
            if pending >= 5:
                dst_conn.commit()
                pending = 0

        if pending > 0:
            dst_conn.commit()

        return jsonify({
            "success": True,
            "copied_count": copied,
            "skipped_existing": skipped,
            "total_source": len(src_names),
        })
    except Exception as e:
        redacted = re.sub(r"://[^@\s]+@", "://***@", str(e))
        return jsonify({"error": sanitize_user_error(f"Could not connect to source database or migration failed: {redacted}")}), 400
    finally:
        for c_obj in (src_conn, dst_conn):
            if c_obj is not None:
                try:
                    c_obj.close()
                except Exception:
                    pass


@app.route("/api/stream/stop/<stream_id>", methods=["POST"])
@login_required
def api_stream_stop(stream_id):
    user = get_current_user()
    ok, err = request_stop_active_stream(
        stream_id,
        username=user["username"],
        is_admin=(user.get("role") == "admin")
    )
    if not ok:
        return jsonify({"success": False, "error": err}), 404
    return jsonify({"success": True, "stream_id": stream_id})


@app.route("/api/assistant/chats/<chat_id>/answer-question", methods=["POST"])
@login_required
def api_assistant_answer_question(chat_id):
    user = get_current_user()
    chat = DB["assistant_chats"].get(chat_id)
    if not chat or (chat["user"] != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404

    data = request.json or {}
    qcard_id = str(data.get("question_card_id") or "").strip()
    answers = data.get("answers") if isinstance(data.get("answers"), dict) else {}
    mode = str(data.get("mode") or "continue").strip().lower()
    summary_text = str(data.get("summary_text") or "").strip()

    with db_lock:
        for msg in reversed(chat.get("messages") or []):
            if not isinstance(msg, dict):
                continue
            qcards = msg.get("interactive_questions")
            if not isinstance(qcards, list):
                continue
            for qc in qcards:
                if isinstance(qc, dict) and (not qcard_id or qc.get("id") == qcard_id):
                    qc["answered"] = True
                    qc["user_answers"] = answers
                    qc["answer_mode"] = mode
                    qc["answered_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")

        if mode == "note" and summary_text:
            notes = chat.setdefault("notes", [])
            notes.append({
                "id": "note_" + uuid.uuid4().hex[:8],
                "title": str(data.get("title") or "Kullanıcı Tercihi")[:80],
                "summary": summary_text[:800],
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
            })
            if len(notes) > 40:
                chat["notes"] = notes[-40:]
        chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        save_db_unlocked()

    return jsonify({"success": True, "chat": _client_chat_snapshot(chat)})


@app.route("/api/assistant/export-zip", methods=["POST"])
@login_required
def api_assistant_export_zip():
    data = request.json or {}
    project_name = re.sub(r"[^a-zA-Z0-9_\-.]+", "_", str(data.get("project_name") or "aethel_project").strip()).strip("._") or "aethel_project"
    files_map = data.get("files") if isinstance(data.get("files"), dict) else {}
    if not files_map:
        return jsonify({"error": "File to download not found."}), 400

    buf = BytesIO()
    written = 0
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for raw_path, content in list(files_map.items())[:150]:
            rel = str(raw_path or "").replace("\\", "/").strip().lstrip("/")
            if not rel or rel.startswith("/") or ".." in rel.split("/"):
                continue
            safe_parts = [p for p in rel.split("/") if p and p not in (".", "..")]
            if not safe_parts:
                continue
            arc_name = "/".join(safe_parts)
            zf.writestr(arc_name, str(content or ""))
            written += 1

    if written == 0:
        return jsonify({"error": "Valid file path not found."}), 400
    buf.seek(0)
    return send_file(
        buf,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"{project_name}.zip"
    )


def _persist_audio_output(user, audio_bytes, ext, mime_type, prompt, model_name, mode="tts", chat=None):
    media_id = "med_" + uuid.uuid4().hex[:8]
    safe_ext = re.sub(r"[^a-z0-9]", "", str(ext or "mp3").lower()) or "mp3"
    filename = f"aethel_{media_id}.{safe_ext}"
    filepath = os.path.join(MEDIA_DIR, filename)
    with open(filepath, "wb") as f:
        f.write(audio_bytes)
    save_media_blob_to_pg(filename, mime_type or f"audio/{safe_ext}", audio_bytes)
    size_kb = round(len(audio_bytes) / 1024.0, 2)
    pub_url = f"/static/media/{filename}"
    rec = {
        "id": media_id,
        "user": user["username"],
        "type": "audio",
        "mode": mode,
        "prompt": str(prompt or "")[:300],
        "model": str(model_name or "Aethel Audio"),
        "file_path": pub_url,
        "size_kb": size_kb,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    DB.setdefault("media", {})[media_id] = rec
    out_obj = {
        "id": media_id,
        "type": "audio",
        "mode": mode,
        "media_url": pub_url,
        "mime": mime_type or "audio/mpeg",
        "title": str(prompt or mode)[:80],
        "filename": filename,
    }
    if chat is not None:
        sf = attachment_store.register_session_file(
            chat, name=filename, mime=mime_type or "audio/mpeg", kind="audio",
            media_url=pub_url, raw_bytes=audio_bytes, media_id=media_id,
            title=out_obj["title"], source="generated"
        )
        out_obj["file_id"] = sf["file_id"]
    return rec, out_obj


@app.route("/api/audio/models", methods=["GET"])
@login_required
def api_audio_models():
    user = get_current_user()
    is_admin = (user.get("role") == "admin")
    list_m = [
        pricing_engine.sanitize_model_for_client(
            pricing_engine.enrich_model_with_pricing(m, DB),
            is_admin=is_admin
        )
        for m in DB.get("models", [])
        if m.get("active", True) and m.get("type") in ("tts", "asr", "music")
    ]
    return jsonify({
        "success": True,
        "models": list_m,
        "cloned_voices": user.get("cloned_voices") or []
    })


@app.route("/api/audio/speech", methods=["POST"])
@login_required
def api_audio_speech():
    user = get_current_user()
    data = request.json or {}
    text = str(data.get("text") or "").strip()
    model_id = data.get("model_id")
    voice = str(data.get("voice") or "").strip()
    fmt = str(data.get("response_format") or "").strip()
    speed = data.get("speed", 1.0)
    if not text:
        return jsonify({"error": "Text to speak cannot be empty."}), 400

    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m.get("type") == "tts"), None)
        or next((m for m in DB["models"] if m.get("type") == "tts" and m.get("active", True)), None)
        or {"id": "tts-kokoro", "name": "Aethel Voice Lite", "api_model_id": "tts-kokoro", "type": "tts", "capabilities": {"voices": ["af_sky", "af_bella", "am_adam", "am_michael"], "supported_formats": ["mp3", "wav", "opus"]}}
    )
    ok, err = preflight_check_credit(user, model_obj, feature_key="audio_tts")
    if not ok:
        return jsonify({"error": err}), 403

    api_key = _get_venice_api_key()
    base_url = DB["settings"].get("api_base_url", "https://api.venice.ai/api/v1")
    try:
        audio_bytes, mime, ext, chars = audio_engine.generate_tts(
            api_key, model_obj, text, voice=voice, response_format=fmt, speed=speed, base_url=base_url
        )
        credits, raw_usd = pricing_engine.calculate_audio_charge(model_obj, DB, chars=chars)
        rec, out_obj = _persist_audio_output(user, audio_bytes, ext, mime, text[:120], model_obj.get("name"), mode="tts")
        atomic_charge_credits(user["username"], credits, log_entry={
            "model": model_obj.get("name"), "api_model_id": model_obj.get("api_model_id"),
            "action": "audio_tts", "media_count": 1, "raw_usd_cost": raw_usd
        })
        save_db()
        return jsonify({
            "success": True,
            "media": rec,
            "audio": out_obj,
            "quota": subscription_engine.get_user_quota_summary(user, DB, include_internal=(user.get("role") == "admin"))
        })
    except Exception as e:
        return jsonify({"error": sanitize_user_error(e)}), 500


@app.route("/api/audio/voices/clone", methods=["POST"])
@login_required
def api_audio_clone_voice():
    user = get_current_user()
    if "file" not in request.files:
        return jsonify({"error": "Please upload a reference audio file."}), 400
    f = request.files["file"]
    raw = f.read()
    if len(raw) > 20 * 1024 * 1024:
        return jsonify({"error": "Audio file must be smaller than 20 MB."}), 400
    label = str(request.form.get("name") or f.filename or "Özel Ses").strip()[:50]
    model_id = str(request.form.get("model_id") or "").strip()

    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m.get("type") == "tts"), None)
        or next((m for m in DB["models"] if m.get("type") == "tts" and (m.get("capabilities") or {}).get("voice_cloning") and m.get("active", True)), None)
        or {"id": "tts-chatterbox-hd", "name": "Aethel Voice Clone HD", "api_model_id": "tts-chatterbox-hd", "type": "tts", "capabilities": {"voice_cloning": True}}
    )
    ok, err = preflight_check_credit(user, model_obj, feature_key="voice_cloning")
    if not ok:
        return jsonify({"error": err}), 403

    try:
        res = audio_engine.clone_voice(
            _get_venice_api_key(), model_obj.get("api_model_id", "tts-chatterbox-hd"),
            raw, filename=f.filename or "sample.mp3", mime_type=f.mimetype or "audio/mpeg",
            base_url=DB["settings"].get("api_base_url", "https://api.venice.ai/api/v1")
        )
        res["name"] = label
        voices_list = user.setdefault("cloned_voices", [])
        voices_list.append(res)
        user["cloned_voices"] = voices_list[-20:]
        save_db()
        return jsonify({"success": True, "voice": res, "cloned_voices": user["cloned_voices"]})
    except Exception as e:
        return jsonify({"error": sanitize_user_error(e)}), 500


@app.route("/api/audio/voices/cloned", methods=["GET"])
@login_required
def api_audio_list_cloned_voices():
    user = get_current_user()
    return jsonify({"success": True, "cloned_voices": user.get("cloned_voices") or []})


@app.route("/api/audio/voices/cloned/<voice_id>", methods=["DELETE"])
@login_required
def api_audio_delete_cloned_voice(voice_id):
    user = get_current_user()
    user["cloned_voices"] = [v for v in (user.get("cloned_voices") or []) if isinstance(v, dict) and v.get("id") != voice_id]
    save_db()
    return jsonify({"success": True, "cloned_voices": user["cloned_voices"]})


@app.route("/api/audio/transcribe", methods=["POST"])
@login_required
def api_audio_transcribe():
    user = get_current_user()
    if "file" not in request.files:
        return jsonify({"error": "Please upload an audio file."}), 400
    f = request.files["file"]
    raw = f.read()
    if len(raw) > 25 * 1024 * 1024:
        return jsonify({"error": "Audio file must be smaller than 25 MB."}), 400
    model_id = str(request.form.get("model_id") or "").strip()
    timestamps = str(request.form.get("timestamps") or "false").lower() == "true"

    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m.get("type") == "asr"), None)
        or next((m for m in DB["models"] if m.get("type") == "asr" and m.get("active", True)), None)
        or {"id": "openai/whisper-large-v3", "name": "Aethel Ear STT", "api_model_id": "openai/whisper-large-v3", "type": "asr", "capabilities": {"usd_per_second": 0.0001}}
    )
    ok, err = preflight_check_credit(user, model_obj, feature_key="audio_stt")
    if not ok:
        return jsonify({"error": err}), 403

    try:
        out = audio_engine.transcribe_audio(
            _get_venice_api_key(), model_obj, raw,
            filename=f.filename or "audio.webm", mime_type=f.mimetype or "audio/webm",
            timestamps=timestamps, base_url=DB["settings"].get("api_base_url", "https://api.venice.ai/api/v1")
        )
        dur_sec = max(5.0, float(out.get("duration_seconds") or 10.0))
        credits, raw_usd = pricing_engine.calculate_audio_charge(model_obj, DB, duration_seconds=dur_sec)
        atomic_charge_credits(user["username"], credits, log_entry={
            "model": model_obj.get("name"), "api_model_id": model_obj.get("api_model_id"),
            "action": "audio_stt", "media_count": 1, "raw_usd_cost": raw_usd
        })
        save_db()
        out["success"] = True
        out["quota"] = subscription_engine.get_user_quota_summary(user, DB, include_internal=(user.get("role") == "admin"))
        return jsonify(out)
    except Exception as e:
        return jsonify({"error": sanitize_user_error(e)}), 500


@app.route("/api/audio/music", methods=["POST"])
@login_required
def api_audio_music():
    user = get_current_user()
    data = request.json or {}
    prompt = str(data.get("prompt") or "").strip()
    model_id = str(data.get("model_id") or "").strip()
    duration = data.get("duration_seconds")
    instrumental = bool(data.get("force_instrumental", False))
    lyrics = str(data.get("lyrics") or "").strip()
    if not prompt:
        return jsonify({"error": "Music or sound effect description cannot be empty."}), 400

    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m.get("type") == "music"), None)
        or next((m for m in DB["models"] if m.get("type") == "music" and m.get("active", True) and not (m.get("capabilities") or {}).get("voice_changer")), None)
        or {"id": "ace-step-15", "name": "Aethel Beat Studio", "api_model_id": "ace-step-15", "type": "music", "capabilities": {"duration_options": [60, 90, 120, 150, 180, 210], "supports_force_instrumental": True}}
    )
    ok, err = preflight_check_credit(user, model_obj, feature_key="audio_music")
    if not ok:
        return jsonify({"error": err}), 403

    try:
        audio_bytes, mime, ext, used_dur = audio_engine.generate_music_or_sfx(
            _get_venice_api_key(), model_obj, prompt,
            duration_seconds=duration, force_instrumental=instrumental, lyrics=lyrics,
            base_url=DB["settings"].get("api_base_url", "https://api.venice.ai/api/v1")
        )
        credits, raw_usd = pricing_engine.calculate_audio_charge(model_obj, DB, duration_seconds=(used_dur or duration or 60), units=1)
        rec, out_obj = _persist_audio_output(user, audio_bytes, ext, mime, prompt[:140], model_obj.get("name"), mode="music")
        atomic_charge_credits(user["username"], credits, log_entry={
            "model": model_obj.get("name"), "api_model_id": model_obj.get("api_model_id"),
            "action": "audio_music", "media_count": 1, "raw_usd_cost": raw_usd
        })
        save_db()
        return jsonify({
            "success": True,
            "media": rec,
            "audio": out_obj,
            "quota": subscription_engine.get_user_quota_summary(user, DB, include_internal=(user.get("role") == "admin"))
        })
    except Exception as e:
        return jsonify({"error": sanitize_user_error(e)}), 500


@app.route("/api/audio/voice-change", methods=["POST"])
@login_required
def api_audio_voice_change():
    user = get_current_user()
    if "file" not in request.files:
        return jsonify({"error": "Please upload an audio file."}), 400
    f = request.files["file"]
    raw = f.read()
    model_id = str(request.form.get("model_id") or "").strip()
    voice = str(request.form.get("voice") or "").strip()
    clean_noise = str(request.form.get("remove_background_noise") or "false").lower() == "true"

    model_obj = (
        next((m for m in DB["models"] if m["id"] == model_id and m.get("type") == "music"), None)
        or next((m for m in DB["models"] if (m.get("capabilities") or {}).get("voice_changer") and m.get("active", True)), None)
        or {"id": "elevenlabs-voice-changer", "name": "Voice Changer", "api_model_id": "elevenlabs-voice-changer", "type": "music", "capabilities": {"voice_changer": True}}
    )
    ok, err = preflight_check_credit(user, model_obj, feature_key="voice_changer")
    if not ok:
        return jsonify({"error": err}), 403

    try:
        audio_bytes, mime, ext = audio_engine.change_voice(
            _get_venice_api_key(), model_obj, raw,
            filename=f.filename or "input.mp3", voice=voice,
            remove_background_noise=clean_noise,
            base_url=DB["settings"].get("api_base_url", "https://api.venice.ai/api/v1")
        )
        credits, raw_usd = pricing_engine.calculate_audio_charge(model_obj, DB, duration_seconds=20, units=1)
        rec, out_obj = _persist_audio_output(user, audio_bytes, ext, mime, f"Ses Dönüştürme ({voice})", model_obj.get("name"), mode="voice_changer")
        atomic_charge_credits(user["username"], credits, log_entry={
            "model": model_obj.get("name"), "api_model_id": model_obj.get("api_model_id"),
            "action": "voice_changer", "media_count": 1, "raw_usd_cost": raw_usd
        })
        save_db()
        return jsonify({
            "success": True,
            "media": rec,
            "audio": out_obj,
            "quota": subscription_engine.get_user_quota_summary(user, DB, include_internal=(user.get("role") == "admin"))
        })
    except Exception as e:
        return jsonify({"error": sanitize_user_error(e)}), 500


# ==========================================
# SUBSCRIPTION & EXTERNAL BANK INTEGRATION API
# ==========================================

@app.route("/api/billing/plans", methods=["GET"])
def api_billing_plans():
    return jsonify({
        "success": True,
        "plans": subscription_engine.get_public_plans(DB),
        "bank_configured": bool(str(DB.get("settings", {}).get("bank_site_url") or "").strip())
    })


@app.route("/api/billing/status", methods=["GET"])
@login_required
def api_billing_status():
    user = get_current_user()
    is_admin = (user.get("role") == "admin")
    return jsonify({
        "success": True,
        "quota": subscription_engine.get_user_quota_summary(user, DB, include_internal=is_admin),
        "plans": subscription_engine.get_public_plans(DB),
        "bank_configured": bool(str(DB.get("settings", {}).get("bank_site_url") or "").strip())
    })


@app.route("/api/billing/checkout-intent", methods=["POST"])
@login_required
def api_billing_checkout_intent():
    user = get_current_user()
    data = request.json or {}
    plan_id = str(data.get("plan_id") or "").strip()
    return_url = str(data.get("return_url") or "").strip()
    if not plan_id:
        return jsonify({"error": "Plan selection is required."}), 400
    with db_lock:
        intent, err = subscription_engine.create_checkout_intent(DB, user["username"], plan_id, return_url=return_url)
        if err:
            return jsonify({"error": err}), 400
        save_db_unlocked()
    return jsonify({"success": True, "intent": intent})


@app.route("/api/billing/checkout-status/<session_id>", methods=["GET"])
@login_required
def api_billing_checkout_status(session_id):
    user = get_current_user()
    sess = DB.get("billing_sessions", {}).get(session_id)
    if not sess or (sess.get("username") != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Checkout session not found."}), 404
    is_admin = (user.get("role") == "admin")
    return jsonify({
        "success": True,
        "session_id": session_id,
        "status": sess.get("status", "pending"),
        "failure_reason": sess.get("failure_reason", ""),
        "plan_id": sess.get("plan_id"),
        "quota": subscription_engine.get_user_quota_summary(user, DB, include_internal=is_admin)
    })


@app.route("/api/billing/bank/verify-intent/<session_id>", methods=["GET"])
def api_billing_bank_verify_intent(session_id):
    """Server-to-server endpoint allowing the external Bank app to verify a pending checkout intent."""
    api_key_hdr = (request.headers.get("X-Bank-Api-Key") or "").strip()
    expected_key = str(DB.get("settings", {}).get("bank_api_key") or "").strip()
    if not expected_key or not api_key_hdr or not hmac.compare_digest(api_key_hdr, expected_key):
        return jsonify({"error": "Unauthorized bank API key."}), 401
    sess = DB.get("billing_sessions", {}).get(session_id)
    if not sess:
        return jsonify({"error": "Checkout session not found."}), 404
    exp_dt = subscription_engine._parse_iso(sess.get("expires_at"))
    is_expired = bool(exp_dt and subscription_engine._utc_now() >= exp_dt)
    if is_expired and sess.get("status") == "pending":
        with db_lock:
            sess["status"] = "expired"
            save_db_unlocked()
    return jsonify({"success": True, "intent": sess, "expired": is_expired})


@app.route("/api/billing/bank/webhook", methods=["POST"])
def api_billing_bank_webhook():
    """HMAC-SHA256 verified webhook endpoint called by the separate Bank website upon payment/subscription events."""
    raw_body = request.get_data() or b""
    sig_hdr = request.headers.get("X-Bank-Signature") or request.headers.get("X-Aethel-Signature") or ""
    ts_hdr = request.headers.get("X-Bank-Timestamp") or request.headers.get("X-Aethel-Timestamp") or ""
    secret = str(DB.get("settings", {}).get("bank_webhook_secret") or "").strip()

    if not subscription_engine.verify_webhook_signature(raw_body, sig_hdr, ts_hdr, secret):
        return jsonify({"error": "Invalid webhook signature."}), 401

    try:
        payload = json.loads(raw_body.decode("utf-8") or "{}")
    except Exception:
        return jsonify({"error": "Invalid JSON body."}), 400

    with db_lock:
        ok, res = subscription_engine.process_bank_webhook_event(DB, payload)
        if not ok:
            return jsonify({"error": res}), 400
        save_db_unlocked()
    return jsonify({"success": True, "result": res})


# ==========================================
# ADMIN SUBSCRIPTION, BANK & MODEL MANAGEMENT
# ==========================================

@app.route("/api/admin/plans", methods=["GET", "POST"])
@admin_required
def api_admin_plans():
    if request.method == "GET":
        subscription_engine.ensure_plans_and_bank_settings(DB)
        return jsonify({"success": True, "plans": DB.get("subscription_plans", [])})

    data = request.json or {}
    pid = re.sub(r"[^a-z0-9_-]", "", str(data.get("id") or "").strip().lower())
    if not pid:
        return jsonify({"error": "Plan ID is required (e.g. plus)."}), 400
    with db_lock:
        plans = DB.setdefault("subscription_plans", [])
        existing = next((p for p in plans if isinstance(p, dict) and p.get("id") == pid), None)
        plan_rec = dict(existing or {})
        rate = max(1.0, float(DB.get("settings", {}).get("credit_per_usd", 100000) or 100000))

        daily_usd = data.get("daily_limit_usd")
        if daily_usd is None and data.get("daily_limit_credits") is not None:
            daily_usd = float(data.get("daily_limit_credits")) / rate
        if daily_usd is None:
            daily_usd = plan_rec.get("daily_limit_usd", 0.05)

        weekly_usd = data.get("weekly_limit_usd")
        if weekly_usd is None and data.get("weekly_limit_credits") is not None:
            weekly_usd = float(data.get("weekly_limit_credits")) / rate
        if weekly_usd is None:
            weekly_usd = plan_rec.get("weekly_limit_usd", 0.20)

        daily_usd = max(0.0001, round(float(daily_usd), 6))
        weekly_usd = max(daily_usd, round(float(weekly_usd), 6))
        monthly_usd = max(weekly_usd, float(data.get("monthly_budget_usd") if data.get("monthly_budget_usd") is not None else plan_rec.get("monthly_budget_usd", max(0.50, weekly_usd * 4))))

        plan_rec.update({
            "id": pid,
            "name": str(data.get("name") or plan_rec.get("name") or pid.title()).strip(),
            "price": max(0.0, float(data.get("price") if data.get("price") is not None else plan_rec.get("price", 0))),
            "currency": str(data.get("currency") or plan_rec.get("currency") or "TRY").upper()[:6],
            "billing_period": str(data.get("billing_period") or plan_rec.get("billing_period") or "monthly"),
            "daily_limit_usd": daily_usd,
            "weekly_limit_usd": weekly_usd,
            "monthly_budget_usd": monthly_usd,
            "max_reasoning_level": max(1, min(6, int(data.get("max_reasoning_level") if data.get("max_reasoning_level") is not None else plan_rec.get("max_reasoning_level", 2)))),
            "badge": str(data.get("badge") if "badge" in data else plan_rec.get("badge", "")).strip(),
            "active": bool(data.get("active", plan_rec.get("active", True))),
            "sort_order": int(data.get("sort_order") if data.get("sort_order") is not None else plan_rec.get("sort_order", len(plans) + 1)),
            "features": dict(data.get("features") if isinstance(data.get("features"), dict) else plan_rec.get("features", {})),
            "highlights": list(data.get("highlights") if isinstance(data.get("highlights"), list) else plan_rec.get("highlights", []))
        })
        if existing:
            idx = plans.index(existing)
            plans[idx] = plan_rec
        else:
            plans.append(plan_rec)
        plans.sort(key=lambda x: int(x.get("sort_order", 99)))
        save_db_unlocked()
    return jsonify({"success": True, "plan": plan_rec, "plans": DB["subscription_plans"]})


@app.route("/api/admin/plans/<plan_id>", methods=["DELETE"])
@admin_required
def api_admin_delete_plan(plan_id):
    if plan_id == "free":
        return jsonify({"error": "The free base plan cannot be deleted."}), 400
    with db_lock:
        DB["subscription_plans"] = [p for p in DB.get("subscription_plans", []) if p.get("id") != plan_id]
        save_db_unlocked()
    return jsonify({"success": True, "plans": DB.get("subscription_plans", [])})


@app.route("/api/admin/bank-config", methods=["POST"])
@admin_required
def api_admin_bank_config():
    data = request.json or {}
    with db_lock:
        subscription_engine.ensure_plans_and_bank_settings(DB)
        if "bank_site_url" in data:
            DB["settings"]["bank_site_url"] = str(data.get("bank_site_url") or "").strip().rstrip("/")
            DB["settings"]["bank_config_manual"] = True
        if "bank_checkout_path" in data:
            DB["settings"]["bank_checkout_path"] = str(data.get("bank_checkout_path") or "/checkout").strip()
            DB["settings"]["bank_config_manual"] = True
        if data.get("rotate_secrets"):
            import secrets as _sec
            DB["settings"]["bank_webhook_secret"] = "whsec_" + _sec.token_hex(24)
            DB["settings"]["bank_api_key"] = "bk_live_" + _sec.token_hex(24)
            DB["settings"]["bank_secrets_rotated"] = True
        save_db_unlocked()
    return jsonify({
        "success": True,
        "bank_config": {
            "bank_site_url": DB["settings"].get("bank_site_url", ""),
            "bank_checkout_path": DB["settings"].get("bank_checkout_path", "/checkout"),
            "bank_webhook_secret": DB["settings"].get("bank_webhook_secret", ""),
            "bank_api_key": DB["settings"].get("bank_api_key", ""),
        }
    })


@app.route("/api/admin/users/<username>/subscription", methods=["POST"])
@admin_required
def api_admin_user_subscription(username):
    u = DB.get("users", {}).get(username)
    if not u:
        return jsonify({"error": "User not found."}), 404
    data = request.json or {}
    with db_lock:
        sub = subscription_engine.ensure_user_subscription(u, DB)
        if data.get("plan_id"):
            plan = subscription_engine.get_plan_by_id(DB, data["plan_id"])
            sub["plan_id"] = plan["id"]
            sub["status"] = "active"
        if data.get("reset_usage"):
            sub["daily_spent_usd"] = 0.0
            sub["weekly_spent_usd"] = 0.0
            sub["cycle_spent_usd"] = 0.0
        if "bonus_usd" in data and data.get("bonus_usd") is not None:
            sub["bonus_usd"] = max(0.0, float(data["bonus_usd"]))
        save_db_unlocked()
    return jsonify({"success": True, "quota": subscription_engine.get_user_quota_summary(u, DB, include_internal=True)})


@app.route("/api/assistant/chats/<chat_id>/pinned-instruction", methods=["POST"])
@login_required
def api_assistant_pinned_instruction(chat_id):
    user = get_current_user()
    chat = DB.get("assistant_chats", {}).get(chat_id)
    if not chat or (chat.get("user") != user["username"] and user.get("role") != "admin"):
        return jsonify({"error": "Chat not found."}), 404
    data = request.json or {}
    instruction = str(data.get("instruction") or "").strip()[:2000]
    chat["pinned_instruction"] = instruction
    chat["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_db()
    return jsonify({"success": True, "pinned_instruction": instruction, "chat": _client_chat_snapshot(chat)})


@app.route("/api/admin/models/bulk-toggle", methods=["POST"])
@admin_required
def api_admin_models_bulk_toggle():
    data = request.json or {}
    active_val = bool(data.get("active", False))
    mids = data.get("model_ids") if isinstance(data.get("model_ids"), list) else None
    mtype = data.get("type") or None
    with db_lock:
        changed = pricing_engine.bulk_set_models_active(DB, active=active_val, model_ids=mids, mtype=mtype)
        save_db_unlocked()
    return jsonify({"success": True, "changed": changed, "active": active_val})


@app.route("/api/admin/models/apply-whitelabel", methods=["POST"])
@admin_required
def api_admin_models_apply_whitelabel():
    with db_lock:
        renamed = pricing_engine.apply_whitelabel_to_db_models(DB)
        save_db_unlocked()
    return jsonify({"success": True, "renamed": renamed})


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=(os.getenv("FLASK_DEBUG", "1") == "1"),
    )
