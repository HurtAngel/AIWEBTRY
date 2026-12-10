import time
import requests
from datetime import datetime, timedelta, timezone


DEFAULT_VENICE_BASE = "https://api.venice.ai/api/v1"

_EXT_MIME_MAP = {
    "mp3": ("audio/mpeg", "mp3"),
    "mpeg": ("audio/mpeg", "mp3"),
    "wav": ("audio/wav", "wav"),
    "opus": ("audio/opus", "opus"),
    "ogg": ("audio/ogg", "ogg"),
    "flac": ("audio/flac", "flac"),
    "aac": ("audio/aac", "aac"),
    "pcm": ("audio/pcm", "pcm"),
    "m4a": ("audio/mp4", "m4a"),
    "webm": ("audio/webm", "webm"),
}


def _mime_to_ext(content_type, fallback_fmt="mp3"):
    ct = str(content_type or "").split(";")[0].strip().lower()
    for ext, (mime, norm_ext) in _EXT_MIME_MAP.items():
        if ct == mime or ct.endswith("/" + ext):
            return mime, norm_ext
    fmt = str(fallback_fmt or "mp3").strip().lower()
    return _EXT_MIME_MAP.get(fmt, ("audio/mpeg", "mp3"))


def build_music_payload(model_obj, prompt, duration_seconds=None, force_instrumental=False, lyrics=None):
    """
    Build a strictly capability-adaptive payload for Venice `/audio/queue`.
    Never sends optional parameters unsupported by the selected model's `capabilities` (prevents HTTP 400).
    """
    api_id = str(model_obj.get("api_model_id") or "").strip()
    caps = model_obj.get("capabilities") if isinstance(model_obj.get("capabilities"), dict) else {}
    payload = {
        "model": api_id,
        "prompt": str(prompt or "").strip(),
    }

    dur_opts = caps.get("duration_options") if isinstance(caps.get("duration_options"), list) else []
    used_duration = None
    if dur_opts:
        numeric_opts = [int(d) for d in dur_opts if isinstance(d, (int, float))]
        if numeric_opts:
            target = int(duration_seconds) if duration_seconds else numeric_opts[0]
            chosen = min(numeric_opts, key=lambda x: abs(x - target))
            payload["duration_seconds"] = chosen
            used_duration = chosen
    elif duration_seconds is not None:
        min_d = int(caps.get("min_duration") or 1)
        max_d = int(caps.get("max_duration") or 210)
        clamped = max(min_d, min(max_d, int(duration_seconds)))
        payload["duration_seconds"] = clamped
        used_duration = clamped

    if caps.get("supports_force_instrumental"):
        payload["force_instrumental"] = bool(force_instrumental)

    if lyrics and str(lyrics).strip():
        if caps.get("lyrics_required") or not caps.get("is_sfx"):
            payload["lyrics"] = str(lyrics).strip()[:4000]

    return payload, used_duration


def _poll_audio_queue(base_url, headers, queue_path, retrieve_path, complete_path, model_id, request_id, timeout_sec=180):
    deadline = time.time() + timeout_sec
    attempt = 0
    while time.time() < deadline:
        attempt += 1
        time.sleep(1.2 if attempt <= 3 else 2.5)
        r = requests.post(
            f"{base_url}{retrieve_path}",
            headers=headers,
            json={"model": model_id, "request_id": request_id, "delete_media_on_completion": False},
            timeout=60,
        )
        ct = (r.headers.get("Content-Type") or "").lower()
        if r.status_code == 200 and not ct.startswith("application/json"):
            audio_bytes = r.content
            mime, ext = _mime_to_ext(ct, "mp3")
            try:
                requests.post(
                    f"{base_url}{complete_path}",
                    headers=headers,
                    json={"model": model_id, "request_id": request_id},
                    timeout=15,
                )
            except Exception:
                pass
            return audio_bytes, mime, ext

        if r.status_code == 200 and ct.startswith("application/json"):
            data = r.json() or {}
            status = str(data.get("status") or "").upper()
            if status in ("FAILED", "ERROR", "CANCELLED"):
                raise RuntimeError(data.get("error") or f"Audio task failed ({status})")
            # PROCESSING -> continue loop
            continue

        if r.status_code in (202, 425):
            continue

        raise RuntimeError(f"Audio retrieve HTTP {r.status_code}: {r.text[:250]}")

    raise TimeoutError("Audio generation timed out waiting for completion.")


def generate_tts(api_key, model_obj, text, voice=None, response_format=None, speed=1.0, base_url=DEFAULT_VENICE_BASE):
    """Synthesize speech cleanly via Venice `/audio/speech` or queued TTS."""
    key = str(api_key or "").strip()
    if not key:
        raise RuntimeError("AI Engine API key is missing.")
    clean_text = str(text or "").strip()
    if not clean_text:
        raise ValueError("Metin boş olamaz.")

    api_id = str(model_obj.get("api_model_id") or "tts-kokoro").strip()
    caps = model_obj.get("capabilities") if isinstance(model_obj.get("capabilities"), dict) else {}
    voices = caps.get("voices") if isinstance(caps.get("voices"), list) else []
    supp_formats = caps.get("supported_formats") if isinstance(caps.get("supported_formats"), list) else ["mp3", "wav", "opus", "flac", "aac", "pcm"]
    def_fmt = str(caps.get("default_format") or "mp3").lower()

    chosen_fmt = str(response_format or def_fmt).strip().lower()
    if supp_formats and chosen_fmt not in supp_formats:
        chosen_fmt = def_fmt if def_fmt in supp_formats else supp_formats[0]

    chosen_voice = str(voice or "").strip()
    if chosen_voice.startswith("vv_"):
        if not caps.get("voice_cloning") and "chatterbox" not in api_id.lower():
            chosen_voice = voices[0] if voices else "af_sky"
    elif voices:
        if chosen_voice not in voices:
            chosen_voice = voices[0]
    elif not chosen_voice:
        chosen_voice = "af_sky"

    try:
        spd = max(0.5, min(2.0, float(speed or 1.0)))
    except Exception:
        spd = 1.0

    snippet = clean_text[:4096]
    base = str(base_url or DEFAULT_VENICE_BASE).rstrip("/")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    if caps.get("queued"):
        q_payload = {"model": api_id, "text": snippet, "voice": chosen_voice, "response_format": chosen_fmt}
        qr = requests.post(f"{base}/audio/queue", headers=headers, json=q_payload, timeout=30)
        if qr.status_code != 200:
            raise RuntimeError(f"TTS Queue HTTP {qr.status_code}: {qr.text[:250]}")
        req_id = (qr.json() or {}).get("request_id")
        if not req_id:
            raise RuntimeError("TTS queue did not return request_id.")
        audio_bytes, mime, ext = _poll_audio_queue(
            base, headers, "/audio/queue", "/audio/retrieve", "/audio/complete", api_id, req_id
        )
        return audio_bytes, mime, ext, len(snippet)

    payload = {
        "model": api_id,
        "voice": chosen_voice,
        "input": snippet,
        "response_format": chosen_fmt,
        "speed": spd,
    }
    r = requests.post(f"{base}/audio/speech", headers=headers, json=payload, timeout=90)
    if r.status_code != 200:
        raise RuntimeError(f"TTS HTTP {r.status_code}: {r.text[:250]}")
    mime, ext = _mime_to_ext(r.headers.get("Content-Type"), chosen_fmt)
    return r.content, mime, ext, len(snippet)


def clone_voice(api_key, model_id, audio_bytes, filename="sample.mp3", mime_type="audio/mpeg", base_url=DEFAULT_VENICE_BASE):
    """Upload a short voice sample to Venice `/audio/voices` for zero-shot voice cloning (`vv_...`)."""
    key = str(api_key or "").strip()
    if not key:
        raise RuntimeError("AI Engine API key is missing.")
    if not audio_bytes:
        raise ValueError("Ses dosyası boş olamaz.")

    base = str(base_url or DEFAULT_VENICE_BASE).rstrip("/")
    headers = {"Authorization": f"Bearer {key}"}
    files = {"file": (filename or "sample.mp3", audio_bytes, mime_type or "audio/mpeg")}
    data = {"model": str(model_id or "tts-chatterbox-hd").strip()}
    r = requests.post(f"{base}/audio/voices", headers=headers, files=files, data=data, timeout=90)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Voice Clone HTTP {r.status_code}: {r.text[:250]}")
    res = r.json() or {}
    vid = res.get("id") or res.get("voice_id")
    if not vid:
        raise RuntimeError("Klonlanmış ses kimliği alınamadı.")
    now = datetime.now(timezone.utc)
    return {
        "id": str(vid),
        "model": data["model"],
        "created_at": now.isoformat(),
        "expires_at": (now + timedelta(days=7)).isoformat()
    }


def transcribe_audio(api_key, model_obj, audio_bytes, filename="audio.webm", mime_type="audio/webm", timestamps=False, base_url=DEFAULT_VENICE_BASE):
    """Transcribe speech to text via Venice `/audio/transcriptions`."""
    key = str(api_key or "").strip()
    if not key:
        raise RuntimeError("AI Engine API key is missing.")
    if not audio_bytes:
        raise ValueError("Ses dosyası boş olamaz.")

    api_id = str(model_obj.get("api_model_id") or "openai/whisper-large-v3").strip()
    caps = model_obj.get("capabilities") if isinstance(model_obj.get("capabilities"), dict) else {}
    base = str(base_url or DEFAULT_VENICE_BASE).rstrip("/")
    headers = {"Authorization": f"Bearer {key}"}
    files = {"file": (filename or "audio.webm", audio_bytes, mime_type or "audio/webm")}
    data = {"model": api_id, "response_format": "json"}
    if timestamps and caps.get("timestamps", True):
        data["timestamps"] = "true"

    r = requests.post(f"{base}/audio/transcriptions", headers=headers, files=files, data=data, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"Transcription HTTP {r.status_code}: {r.text[:250]}")
    ct = (r.headers.get("Content-Type") or "").lower()
    if "application/json" in ct:
        res = r.json() or {}
        text = str(res.get("text") or "").strip()
        ts_list = res.get("timestamps") or res.get("segments") or res.get("words") or []
        dur = res.get("duration") or res.get("duration_seconds") or 0
        return {"text": text, "timestamps": ts_list, "duration_seconds": float(dur or 0)}
    return {"text": r.text.strip(), "timestamps": [], "duration_seconds": 0.0}


def generate_music_or_sfx(api_key, model_obj, prompt, duration_seconds=None, force_instrumental=False, lyrics=None, base_url=DEFAULT_VENICE_BASE):
    """Generate music or sound effects via capability-adaptive Venice `/audio/queue` flow."""
    key = str(api_key or "").strip()
    if not key:
        raise RuntimeError("AI Engine API key is missing.")
    if not str(prompt or "").strip():
        raise ValueError("Müzik veya ses efekti açıklaması boş olamaz.")

    payload, used_dur = build_music_payload(
        model_obj, prompt, duration_seconds=duration_seconds,
        force_instrumental=force_instrumental, lyrics=lyrics
    )
    api_id = payload["model"]
    base = str(base_url or DEFAULT_VENICE_BASE).rstrip("/")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    qr = requests.post(f"{base}/audio/queue", headers=headers, json=payload, timeout=30)
    if qr.status_code != 200:
        raise RuntimeError(f"Music Queue HTTP {qr.status_code}: {qr.text[:250]}")
    req_id = (qr.json() or {}).get("request_id")
    if not req_id:
        raise RuntimeError("Music queue did not return request_id.")

    audio_bytes, mime, ext = _poll_audio_queue(
        base, headers, "/audio/queue", "/audio/retrieve", "/audio/complete", api_id, req_id, timeout_sec=210
    )
    return audio_bytes, mime, ext, used_dur


def change_voice(api_key, model_obj, audio_bytes, filename="input.mp3", voice="", remove_background_noise=False, seed=None, base_url=DEFAULT_VENICE_BASE):
    """Transform speaker voice in audio using Venice `/audio/voice-changer/queue`."""
    key = str(api_key or "").strip()
    if not key:
        raise RuntimeError("AI Engine API key is missing.")
    if not audio_bytes:
        raise ValueError("Ses dosyası boş olamaz.")

    api_id = str(model_obj.get("api_model_id") or "elevenlabs-voice-changer").strip()
    caps = model_obj.get("capabilities") if isinstance(model_obj.get("capabilities"), dict) else {}
    voices = caps.get("voices") if isinstance(caps.get("voices"), list) else []
    chosen_voice = str(voice or (voices[0] if voices else "Rachel")).strip()

    base = str(base_url or DEFAULT_VENICE_BASE).rstrip("/")
    headers = {"Authorization": f"Bearer {key}"}
    files = {"file": (filename or "input.mp3", audio_bytes, "audio/mpeg")}
    data = {
        "model": api_id,
        "voice": chosen_voice,
        "remove_background_noise": "true" if remove_background_noise else "false",
    }
    if seed is not None and str(seed).strip():
        data["seed"] = str(seed).strip()

    qr = requests.post(f"{base}/audio/voice-changer/queue", headers=headers, files=files, data=data, timeout=60)
    if qr.status_code != 200:
        raise RuntimeError(f"Voice Changer HTTP {qr.status_code}: {qr.text[:250]}")
    req_id = (qr.json() or {}).get("request_id")
    if not req_id:
        raise RuntimeError("Voice changer queue did not return request_id.")

    audio_bytes_out, mime, ext = _poll_audio_queue(
        base,
        {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        "/audio/voice-changer/queue",
        "/audio/voice-changer/retrieve",
        "/audio/voice-changer/complete",
        api_id,
        req_id,
        timeout_sec=180,
    )
    return audio_bytes_out, mime, ext
