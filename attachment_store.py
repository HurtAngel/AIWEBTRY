import base64
import os
import re
import uuid
from datetime import datetime
from io import BytesIO

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

MAX_SESSION_FILES = 500
MAX_CACHED_TEXT_DOCS = 35

TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css",
    ".json", ".xml", ".yaml", ".yml", ".csv", ".sql", ".sh", ".bat",
    ".c", ".cpp", ".h", ".java", ".go", ".rs", ".php", ".rb", ".env", ".log"
}

_TR_TRANS = str.maketrans({
    "İ": "i", "I": "i", "ı": "i",
    "Ğ": "g", "ğ": "g",
    "Ü": "u", "ü": "u",
    "Ş": "s", "ş": "s",
    "Ö": "o", "ö": "o",
    "Ç": "c", "ç": "c",
})

_GENERIC_NAME_RE = re.compile(
    r"^(?:"
    r"web_[a-z0-9_]+\.[a-z0-9]{2,5}|"
    r"generated_[a-z0-9_]+\.[a-z0-9]{2,5}|"
    r"edited_[a-z0-9_]+\.[a-z0-9]{2,5}|"
    r"pdf_img_\d+\.[a-z0-9]{2,5}|"
    r"web_img_\d+\.[a-z0-9]{2,5}|"
    r"(?:image|photo|pic|file|upload|media|img)(?:_\d+)?\.[a-z0-9]{2,5}|"
    r"screenshot_[0-9_\-]+\.[a-z0-9]{2,5}|"
    r"med_[a-f0-9]+\.[a-z0-9]{2,5}|"
    r"file_[a-f0-9]+\.[a-z0-9]{2,5}"
    r")$",
    re.IGNORECASE,
)

_STOPWORDS = {
    "gorsel", "gorseller", "gorseli", "gorsellerden", "gorselleri",
    "fotograf", "fotograflar", "fotografi", "fotograflardan", "foto", "fotolar", "fotolardan",
    "resim", "resimler", "resmi", "resimlerden", "resimleri",
    "image", "images", "photo", "photos", "picture", "pictures", "file", "files",
    "belge", "belgeler", "dosya", "dosyalar", "pdf", "yaptigim", "attigim", "buldugun",
    "ilk", "bastaki", "basta", "son", "sondaki", "onceki", "tum", "butun", "hepsi", "hepsini",
    "olan", "icin", "ile", "gibi", "daha", "falan", "bunlar", "sunlar", "onlar", "bunu",
    "first", "last", "previous", "earlier", "from", "with", "that", "this", "the", "all",
    "make", "create", "generate", "show", "find", "using", "use", "olustur", "yap", "goster",
}


def _normalize_tr(s):
    txt = str(s or "").translate(_TR_TRANS).replace("\u0307", "").lower()
    return re.sub(r"\s+", " ", txt).strip()


def _strip_query(url):
    u = str(url or "").strip()
    if not u:
        return ""
    if u.lower().startswith(("http://", "https://", "data:")):
        return u
    return u.split("?")[0]


def _is_generic_filename(name):
    nm = os.path.basename(str(name or "").strip())
    if not nm:
        return True
    if _GENERIC_NAME_RE.match(nm):
        return True
    stem = os.path.splitext(nm)[0]
    if len(stem) <= 2 or re.match(r"^[a-f0-9_\-]{8,}$", stem, re.IGNORECASE):
        return True
    return False


def _is_generic_summary(summary):
    s = _normalize_tr(summary)
    if not s:
        return True
    if s in ("image attachment", "pdf attachment", "file attachment", "document attachment"):
        return True
    if re.match(r"^(image|pdf|file|video|audio)\s+attachment$", s):
        return True
    return False


def _derive_display_title(title="", name="", summary="", kind="file"):
    t = str(title or "").strip()
    if t and not _is_generic_filename(t) and t.lower() not in ("image", "web image", "file", "document"):
        return t[:120]

    nm = str(name or "").strip()
    if nm and not _is_generic_filename(nm):
        stem = os.path.splitext(os.path.basename(nm))[0].replace("_", " ").replace("-", " ")
        stem = re.sub(r"\s+", " ", stem).strip()
        if len(stem) >= 3:
            return nm[:120]

    sm = str(summary or "").strip()
    if sm and not _is_generic_summary(sm):
        m_web = re.match(r"^(?:Web image|PDF web image)\s*\(([^)]+)\)", sm, re.IGNORECASE)
        if m_web and m_web.group(1).strip() and not _is_generic_filename(m_web.group(1).strip()):
            return m_web.group(1).strip()[:120]
        cleaned_sm = re.sub(r"\s+from\s+https?://\S+$", "", sm, flags=re.IGNORECASE).strip()
        if cleaned_sm and not _is_generic_filename(cleaned_sm):
            return cleaned_sm[:90]

    if t:
        return t[:120]
    if nm:
        return nm[:120]
    return "Görsel" if kind == "image" else ("PDF Belgesi" if kind == "pdf" else "Dosya")


def extract_text_from_bytes(raw_bytes, filename, mime=""):
    ext = os.path.splitext(filename or "")[1].lower()
    mime_l = (mime or "").lower()

    if ext == ".pdf" or "pdf" in mime_l:
        if PdfReader is not None:
            try:
                reader = PdfReader(BytesIO(raw_bytes))
                parts = []
                for idx, page in enumerate(reader.pages[:60], 1):
                    txt = (page.extract_text() or "").strip()
                    if txt:
                        parts.append(f"[Page {idx}]\n{txt}")
                joined = "\n\n".join(parts).strip()
                if joined:
                    return joined[:60000]
            except Exception:
                pass
        return ""

    if ext in TEXT_EXTENSIONS or mime_l.startswith("text/") or "json" in mime_l or "xml" in mime_l:
        try:
            return raw_bytes.decode("utf-8", errors="replace")[:60000]
        except Exception:
            return ""

    return ""


def _trim_old_doc_extracted_text(files):
    doc_indices = [i for i, f in enumerate(files) if isinstance(f, dict) and f.get("kind") != "image"]
    if len(doc_indices) <= MAX_CACHED_TEXT_DOCS:
        return
    stale_doc_indices = doc_indices[:-MAX_CACHED_TEXT_DOCS]
    for idx in stale_doc_indices:
        if files[idx].get("extracted_text"):
            files[idx]["extracted_text"] = ""


def register_session_file(
    chat,
    *,
    name,
    mime,
    kind,
    media_url="",
    raw_bytes=None,
    extracted_text="",
    media_id="",
    summary="",
    title="",
    source_url="",
    source="",
    turn_idx=None,
    file_id="",
):
    """Store a persistent file record in chat['session_files'] with a unique file_id and descriptive title."""
    files = chat.setdefault("session_files", [])
    clean_url_cmp = _strip_query(media_url)
    clean_mid = str(media_id or "").strip()
    explicit_fid = str(file_id or "").strip()

    if not extracted_text and raw_bytes and kind != "image":
        extracted_text = extract_text_from_bytes(raw_bytes, name, mime)

    summary_src = (summary or extracted_text or "").strip().replace("\n", " ")
    clean_summary = (summary_src[:220] + "...") if len(summary_src) > 220 else summary_src
    if not clean_summary:
        clean_summary = "Image attachment" if kind == "image" else f"{str(kind or 'file').upper()} attachment"

    clean_title = _derive_display_title(title, name, clean_summary, kind)[:120]
    if turn_idx is None:
        turn_idx = len(chat.get("messages") or [])

    existing = None
    for f in files:
        if not isinstance(f, dict):
            continue
        if explicit_fid and (f.get("file_id") or "").lower() == explicit_fid.lower():
            existing = f
            break
        if clean_mid and (f.get("media_id") or "").strip() == clean_mid:
            existing = f
            break
        if clean_url_cmp and _strip_query(f.get("media_url") or "") == clean_url_cmp:
            existing = f
            break

    if existing is not None:
        if title and (_is_generic_filename(existing.get("title") or "") or not existing.get("title")):
            existing["title"] = clean_title
        elif not existing.get("title"):
            existing["title"] = clean_title
        if clean_summary and not _is_generic_summary(clean_summary) and _is_generic_summary(existing.get("summary") or ""):
            existing["summary"] = clean_summary
        if source_url and not existing.get("source_url"):
            existing["source_url"] = str(source_url)[:300]
        if source and not existing.get("source"):
            existing["source"] = str(source)[:40]
        if clean_mid and not existing.get("media_id"):
            existing["media_id"] = clean_mid
        if extracted_text and not existing.get("extracted_text"):
            existing["extracted_text"] = (extracted_text or "")[:60000]
        if existing.get("turn_idx") is None:
            existing["turn_idx"] = int(turn_idx)
        return existing

    new_fid = explicit_fid or ("file_" + uuid.uuid4().hex[:8])
    size_kb = round(len(raw_bytes) / 1024.0, 2) if raw_bytes else 0.0
    record = {
        "file_id": new_fid,
        "media_id": clean_mid,
        "name": str(name or "file")[:120],
        "title": clean_title,
        "mime": str(mime or "application/octet-stream"),
        "kind": kind,
        "media_url": media_url or "",
        "source_url": str(source_url or "")[:300],
        "source": str(source or "")[:40],
        "size_kb": size_kb,
        "extracted_text": (extracted_text or "")[:60000],
        "summary": clean_summary,
        "turn_idx": int(turn_idx),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    files.append(record)
    if len(files) > MAX_SESSION_FILES:
        chat["session_files"] = files[-MAX_SESSION_FILES:]
    _trim_old_doc_extracted_text(chat["session_files"])
    return record


def ensure_session_files_synced(chat):
    """
    Idempotently reconcile chat['session_files'] against historical chat['messages']:
    - Recovers earlier attachments/generated_files evicted by the old 40-file cap.
    - Backfills missing 'title' and 'turn_idx' fields on legacy records.
    - Preserves true chronological order (earliest message -> latest message).
    """
    if not isinstance(chat, dict):
        return []

    raw_files = chat.get("session_files")
    if not isinstance(raw_files, list):
        raw_files = []
        chat["session_files"] = raw_files

    files = [f for f in raw_files if isinstance(f, dict)]
    by_fid = {}
    by_url = {}
    for f in files:
        fid_l = str(f.get("file_id") or "").strip().lower()
        if fid_l:
            by_fid[fid_l] = f
        u_cmp = _strip_query(f.get("media_url") or "")
        if u_cmp:
            by_url[u_cmp] = f
        if not f.get("title"):
            f["title"] = _derive_display_title("", f.get("name", ""), f.get("summary", ""), f.get("kind", "file"))

    msgs = chat.get("messages") or []
    recovered = []
    for msg_idx, m in enumerate(msgs, 1):
        if not isinstance(m, dict):
            continue

        # 1. Recover user attachments
        for att in (m.get("attachments") or []):
            if not isinstance(att, dict):
                continue
            fid = str(att.get("file_id") or "").strip()
            m_url = str(att.get("media_url") or "").strip()
            u_cmp = _strip_query(m_url)
            existing = (by_fid.get(fid.lower()) if fid else None) or (by_url.get(u_cmp) if u_cmp else None)
            if existing is not None:
                if existing.get("turn_idx") is None:
                    existing["turn_idx"] = msg_idx
                att_title = str(att.get("title") or att.get("name") or "").strip()
                if att_title and _is_generic_filename(existing.get("title") or "") and not _is_generic_filename(att_title):
                    existing["title"] = att_title[:120]
                if not existing.get("source"):
                    existing["source"] = "upload"
                continue
            if not fid and not m_url:
                continue
            kd = str(att.get("kind") or "file").strip() or "file"
            nm = str(att.get("name") or "file")[:120]
            ttl = _derive_display_title(att.get("title") or "", nm, "", kd)
            rec = {
                "file_id": fid or ("file_" + uuid.uuid4().hex[:8]),
                "media_id": str(att.get("media_id") or ""),
                "name": nm,
                "title": ttl,
                "mime": str(att.get("mime") or ("image/png" if kd == "image" else "application/octet-stream")),
                "kind": kd,
                "media_url": m_url,
                "source_url": "",
                "source": "upload",
                "size_kb": float(att.get("size_kb") or 0.0),
                "extracted_text": "",
                "summary": f"User upload: {ttl}",
                "turn_idx": msg_idx,
                "created_at": str(att.get("created_at") or m.get("created_at") or ""),
            }
            recovered.append(rec)
            by_fid[rec["file_id"].lower()] = rec
            if u_cmp:
                by_url[u_cmp] = rec

        # 2. Recover assistant generated/fetched files
        for gf in (m.get("generated_files") or []):
            if not isinstance(gf, dict):
                continue
            fid = str(gf.get("file_id") or "").strip()
            mid = str(gf.get("id") or gf.get("media_id") or "").strip()
            m_url = str(gf.get("url") or gf.get("media_url") or "").strip()
            u_cmp = _strip_query(m_url)
            existing = (by_fid.get(fid.lower()) if fid else None) or (by_url.get(u_cmp) if u_cmp else None)
            if existing is not None:
                if existing.get("turn_idx") is None:
                    existing["turn_idx"] = msg_idx
                if mid and not existing.get("media_id"):
                    existing["media_id"] = mid
                gf_title = str(gf.get("title") or "").strip()
                if gf_title and (_is_generic_filename(existing.get("title") or "") or existing.get("title") == existing.get("name")):
                    existing["title"] = _derive_display_title(gf_title, existing.get("name", ""), existing.get("summary", ""), existing.get("kind", "file"))
                continue
            if not m_url and not fid:
                continue
            kd = str(gf.get("type") or gf.get("kind") or "file").strip() or "file"
            if kd not in ("image", "pdf", "video", "audio", "file"):
                kd = "file"
            raw_title = str(gf.get("title") or "").strip()
            fallback_name = os.path.basename(u_cmp) or (f"{mid or 'file'}.png" if kd == "image" else f"{mid or 'file'}.{kd}")
            ttl = _derive_display_title(raw_title, fallback_name, "", kd)
            rec = {
                "file_id": fid or ("file_" + uuid.uuid4().hex[:8]),
                "media_id": mid,
                "name": fallback_name[:120],
                "title": ttl,
                "mime": "image/png" if kd == "image" else ("application/pdf" if kd == "pdf" else "application/octet-stream"),
                "kind": kd,
                "media_url": m_url,
                "source_url": "",
                "source": str(gf.get("mode") or "generated")[:40],
                "size_kb": float(gf.get("size_kb") or 0.0),
                "extracted_text": "",
                "summary": ttl if ttl else ("Image attachment" if kd == "image" else f"{kd.upper()} attachment"),
                "turn_idx": msg_idx,
                "created_at": str(gf.get("created_at") or ""),
            }
            recovered.append(rec)
            by_fid[rec["file_id"].lower()] = rec
            if u_cmp:
                by_url[u_cmp] = rec

    if recovered:
        combined = recovered + files
        # Assign monotonic fallback turn_idx to items still missing it, then sort stably chronologically
        max_turn = len(msgs)
        for idx, item in enumerate(combined):
            item["_seq"] = idx
            if item.get("turn_idx") is None:
                item["turn_idx"] = max_turn
        combined.sort(key=lambda r: (int(r.get("turn_idx") or 0), r["_seq"]))
        for item in combined:
            item.pop("_seq", None)
        files = combined

    if len(files) > MAX_SESSION_FILES:
        files = files[-MAX_SESSION_FILES:]
    _trim_old_doc_extracted_text(files)
    chat["session_files"] = files
    return files


def _annotate_chronological(files):
    annotated = []
    img_num = 0
    for idx, f in enumerate(files, 1):
        img_idx = None
        if f.get("kind") == "image":
            img_num += 1
            img_idx = img_num
        annotated.append((idx, img_idx, f))
    return annotated


def resolve_session_file(chat, ref, kind=None):
    """
    Strictly resolve a session file by file_id, media_id, URL/basename,
    global #N / Img #N index, or title/name overlap.
    NEVER silently falls back to the most recent file on a miss.
    """
    files = ensure_session_files_synced(chat)
    if not files:
        return None

    q = str(ref or "").strip().strip('"').strip("'")
    if not q:
        return None
    q_low = q.lower()
    q_url = _strip_query(q)
    q_base = os.path.basename(q_url.split("?")[0]) if "/" in q_url else ""

    pool = [f for f in files if (not kind or f.get("kind") == kind)]

    # 1. Exact file_id
    for f in pool:
        if str(f.get("file_id") or "").lower() == q_low:
            return f
    # Also check unfiltered by file_id if kind filter excluded non-matching
    if kind:
        for f in files:
            if str(f.get("file_id") or "").lower() == q_low and f.get("kind") == kind:
                return f

    # 2. Exact media_id
    for f in pool:
        mid = str(f.get("media_id") or "").strip().lower()
        if mid and mid == q_low:
            return f

    # 3. Exact media_url / source_url / basename
    for f in pool:
        u_cmp = _strip_query(f.get("media_url") or "")
        su_cmp = _strip_query(f.get("source_url") or "")
        if u_cmp and (u_cmp == q_url or (q_base and os.path.basename(u_cmp) == q_base)):
            return f
        if su_cmp and su_cmp == q_url:
            return f

    # 4. Ordinal shorthand (#N, Img #N, Görsel 3, 2)
    m_ord = re.match(r"^(?:(img|image|gorsel|görsel|foto|photo|resim)\s*)?#?(\d+)$", q, re.IGNORECASE)
    if m_ord:
        prefix = (m_ord.group(1) or "").strip()
        num = int(m_ord.group(2))
        if num >= 1:
            annotated = _annotate_chronological(files)
            if kind == "image" or prefix:
                for _, img_idx, rec in annotated:
                    if img_idx == num and (not kind or rec.get("kind") == kind):
                        return rec
            else:
                if num <= len(annotated):
                    return annotated[num - 1][2]

    # 5. Title or filename token match (require clear confidence)
    q_norm = _normalize_tr(q)
    if q_norm:
        q_tokens = [t for t in re.findall(r"[a-z0-9]{2,}", q_norm) if t not in _STOPWORDS]
        best_score = 0.0
        best_rec = None
        for f in pool:
            ttl_norm = _normalize_tr(f.get("title") or "")
            nm_norm = _normalize_tr(f.get("name") or "")
            if q_norm == ttl_norm or q_norm == nm_norm:
                return f
            if len(q_norm) >= 4 and (q_norm in ttl_norm or q_norm in nm_norm):
                score = 0.9
                if score > best_score:
                    best_score = score
                    best_rec = f
                continue
            if q_tokens:
                hay = ttl_norm + " " + nm_norm
                hits = sum(1 for tok in q_tokens if tok in hay)
                score = hits / float(len(q_tokens))
                if score >= 0.5 and score > best_score:
                    best_score = score
                    best_rec = f
        if best_rec is not None:
            return best_rec

    return None


def _format_entry_line(g_idx, img_idx, rec):
    fid = rec.get("file_id", "")
    title = rec.get("title") or rec.get("name") or fid
    kind = rec.get("kind", "file")
    turn_idx = rec.get("turn_idx")
    turn_lbl = f"turn #{turn_idx}" if turn_idx else "session"
    tag = f"#{g_idx} (Img #{img_idx})" if img_idx is not None else f"#{g_idx}"
    summ = str(rec.get("summary") or "").strip()
    summ_part = ""
    if summ and not _is_generic_summary(summ) and _normalize_tr(summ) != _normalize_tr(title):
        summ_part = f" — {summ[:90]}"
    return f"- {tag} | {fid} | \"{title}\" | {kind} | {turn_lbl}{summ_part}"


def search_session_files(chat, query, limit=30):
    files = ensure_session_files_synced(chat)
    if not files:
        return "[SEARCH_FILES]: No files or images exist in this chat yet."

    annotated = _annotate_chronological(files)
    q_norm = _normalize_tr(query)
    if not q_norm:
        return list_session_files(chat, "1-30", limit=limit)

    if q_norm in ("images", "image", "gorseller", "gorsel", "fotolar", "foto", "resimler", "resim"):
        imgs = [item for item in annotated if item[2].get("kind") == "image"]
        head = f"[SEARCH_FILES '{query}'] (Showing {min(len(imgs), limit)} of {len(imgs)} images):"
        return head + "\n" + "\n".join(_format_entry_line(*it) for it in imgs[:limit])

    if q_norm in ("pdf", "pdfs", "docs", "doc", "belge", "belgeler", "dosyalar"):
        docs = [item for item in annotated if item[2].get("kind") != "image"]
        head = f"[SEARCH_FILES '{query}'] (Showing {min(len(docs), limit)} of {len(docs)} documents):"
        return head + "\n" + "\n".join(_format_entry_line(*it) for it in docs[:limit])

    if any(w in q_norm.split() for w in ("first", "ilk", "bastaki", "earliest")):
        head = f"[SEARCH_FILES '{query}'] (Earliest {min(len(annotated), limit)} of {len(annotated)} files):"
        return head + "\n" + "\n".join(_format_entry_line(*it) for it in annotated[:limit])

    if any(w in q_norm.split() for w in ("last", "son", "sondaki", "latest", "recent")):
        slice_items = annotated[-limit:]
        head = f"[SEARCH_FILES '{query}'] (Latest {len(slice_items)} of {len(annotated)} files):"
        return head + "\n" + "\n".join(_format_entry_line(*it) for it in slice_items)

    tokens = [t for t in re.findall(r"[a-z0-9]+", q_norm) if t not in _STOPWORDS]
    if not tokens:
        tokens = re.findall(r"[a-z0-9]+", q_norm)

    scored = []
    for g_idx, img_idx, rec in annotated:
        ttl_l = _normalize_tr(rec.get("title") or "")
        nm_l = _normalize_tr(rec.get("name") or "")
        sm_l = _normalize_tr(rec.get("summary") or "")
        fid_l = str(rec.get("file_id") or "").lower()
        meta_l = _normalize_tr(f"{rec.get('kind', '')} {rec.get('source', '')} {rec.get('source_url', '')}")
        score = 0.0
        if q_norm in ttl_l:
            score += 6.0
        if q_norm in nm_l:
            score += 4.0
        if q_norm in sm_l:
            score += 2.5
        for tok in tokens:
            if tok in ttl_l:
                score += 3.0
            if tok in nm_l:
                score += 2.0
            if tok in sm_l:
                score += 1.5
            if tok in fid_l or tok in meta_l:
                score += 1.0
        if score > 0:
            scored.append((score, g_idx, img_idx, rec))

    scored.sort(key=lambda x: (-x[0], x[1]))
    if not scored:
        return (
            f"[SEARCH_FILES '{query}']: 0 matches across {len(files)} session file(s). "
            "Try `[LIST_FILES: 1-40]` or `[LIST_FILES: images]` to browse by index."
        )

    top = scored[:limit]
    lines = [f"[SEARCH_FILES '{query}'] ({len(scored)} match(es) across {len(files)} files):"]
    for _, g_idx, img_idx, rec in top:
        lines.append(_format_entry_line(g_idx, img_idx, rec))
    return "\n".join(lines)


def list_session_files(chat, spec="", limit=40):
    files = ensure_session_files_synced(chat)
    if not files:
        return "[LIST_FILES]: No files or images exist in this chat yet."

    annotated = _annotate_chronological(files)
    total = len(annotated)
    raw = _normalize_tr(spec or "")
    selected = annotated[:limit]
    label = f"1-{min(total, limit)}"

    m_range = re.match(r"^(\d+)\s*[-–:,to ]+\s*(\d+)$", raw)
    if m_range:
        s = max(1, int(m_range.group(1)))
        e = min(total, max(s, int(m_range.group(2))))
        selected = annotated[s - 1 : min(e, s - 1 + limit)]
        label = f"{s}-{s + len(selected) - 1}" if selected else f"{s}-{e}"
    elif re.match(r"^(?:first|ilk|bastaki|earliest)(?:\s+(\d+))?$", raw):
        n = min(limit, int(re.search(r"(\d+)", raw).group(1)) if re.search(r"(\d+)", raw) else 25)
        selected = annotated[:n]
        label = f"first {len(selected)}"
    elif re.match(r"^(?:last|son|sondaki|latest)(?:\s+(\d+))?$", raw):
        n = min(limit, int(re.search(r"(\d+)", raw).group(1)) if re.search(r"(\d+)", raw) else 25)
        selected = annotated[-n:]
        label = f"last {len(selected)}"
    elif raw in ("images", "image", "gorseller", "gorsel", "fotolar", "resimler"):
        imgs = [it for it in annotated if it[2].get("kind") == "image"]
        selected = imgs[:limit]
        label = f"images (1-{len(selected)} of {len(imgs)})"
    elif raw in ("docs", "doc", "pdf", "pdfs", "belge", "belgeler", "dosyalar"):
        docs = [it for it in annotated if it[2].get("kind") != "image"]
        selected = docs[:limit]
        label = f"documents (1-{len(selected)} of {len(docs)})"
    elif raw == "all":
        selected = annotated[:limit]
        label = f"1-{len(selected)} of {total}"

    lines = [f"[LIST_FILES '{label}' — Total: {total} files (True chronological order #1 = oldest)]"]
    for g_idx, img_idx, rec in selected:
        lines.append(_format_entry_line(g_idx, img_idx, rec))
    if len(annotated) > len(selected) and selected:
        last_shown_g = selected[-1][0]
        if last_shown_g < total:
            nxt_end = min(total, last_shown_g + limit)
            lines.append(f"... More files exist. Emit `[LIST_FILES: {last_shown_g + 1}-{nxt_end}]` or `[SEARCH_FILES: keyword]`.")
    return "\n".join(lines)


def label_session_file(chat, ref, new_title, new_summary=""):
    """Assign/update a human-readable title (and optional summary) on a session file and matching message cards."""
    ttl = str(new_title or "").strip()[:120]
    if not ttl:
        return None, "Title cannot be empty."
    rec = resolve_session_file(chat, ref)
    if rec is None:
        return None, f"Session file '{ref}' not found."

    rec["title"] = ttl
    if new_summary and str(new_summary).strip():
        rec["summary"] = str(new_summary).strip()[:220]
    elif _is_generic_summary(rec.get("summary") or ""):
        rec["summary"] = ttl

    target_fid = str(rec.get("file_id") or "").strip().lower()
    target_mid = str(rec.get("media_id") or "").strip()
    target_url = _strip_query(rec.get("media_url") or "")
    for m in (chat.get("messages") or []):
        if not isinstance(m, dict):
            continue
        for gf in (m.get("generated_files") or []):
            if not isinstance(gf, dict):
                continue
            gf_fid = str(gf.get("file_id") or "").strip().lower()
            gf_mid = str(gf.get("id") or gf.get("media_id") or "").strip()
            gf_url = _strip_query(gf.get("url") or gf.get("media_url") or "")
            if (target_fid and gf_fid == target_fid) or (target_mid and gf_mid == target_mid) or (target_url and gf_url == target_url):
                gf["title"] = ttl
        for att in (m.get("attachments") or []):
            if not isinstance(att, dict):
                continue
            a_fid = str(att.get("file_id") or "").strip().lower()
            a_url = _strip_query(att.get("media_url") or "")
            if (target_fid and a_fid == target_fid) or (target_url and a_url == target_url):
                att["title"] = ttl
    return rec, None


def build_session_files_directory_prompt(chat):
    """Build a chronological indexed directory of files/images in this chat session (true #1 = oldest)."""
    files = ensure_session_files_synced(chat)
    if not files:
        return ""

    annotated = _annotate_chronological(files)
    total = len(annotated)
    total_imgs = sum(1 for _, img_idx, _ in annotated if img_idx is not None)
    total_docs = total - total_imgs

    lines = [
        "\n\n[SESSION FILES & IMAGES DIRECTORY — CHRONOLOGICAL HISTORY IN THIS CHAT]",
        f"Total in chat: {total} file(s) ({total_imgs} image(s), {total_docs} doc(s)). "
        f"TRUE chronological order: #1 / Img #1 = EARLIEST/FIRST in chat, #{total} / Img #{total_imgs} = LATEST/MOST RECENT.",
        "Do NOT ask the user to re-upload files. Tools available for this catalog:",
        "- Browse/Filter by index or slice: `[LIST_FILES: 1-30]`, `[LIST_FILES: first 15]`, `[LIST_FILES: images]`",
        "- Search ALL chat files/images by title or topic: `[SEARCH_FILES: keyword]`",
        "- Give clear readable titles to unnamed/inspected files for future recall: `[LABEL_FILE: file_id | Clear Descriptive Title]`",
        "- Inspect/Re-analyze earlier image or document in detail (supports comma-separated IDs or Img #N): `[READ_FILE: file_id1, file_id2]`",
        "- Re-send an earlier session image in chat: `[SHOW_FILE: file_id | Caption]`",
        "- Embed an exact earlier image in `[[GENERATE_PDF: ...]]`: `[[EMBED_FILE: file_id | Caption]]` "
        "(CRITICAL: Always pick the EXACT `file_id` matching the requested chronological position — e.g. `Img #1, Img #2...` when user asks for first/earliest images — NEVER substitute recent images!)."
    ]

    if total <= 60:
        for g_idx, img_idx, rec in annotated:
            lines.append(_format_entry_line(g_idx, img_idx, rec))
    else:
        for g_idx, img_idx, rec in annotated[:20]:
            lines.append(_format_entry_line(g_idx, img_idx, rec))
        hidden_cnt = total - 55
        mid_end = min(60, total - 35)
        lines.append(
            f"- ... ({hidden_cnt} middle entries #21..#{total - 35} hidden from inline directory — "
            f"emit `[LIST_FILES: 21-{mid_end}]` or `[SEARCH_FILES: keyword]` to inspect them) ..."
        )
        for g_idx, img_idx, rec in annotated[-35:]:
            lines.append(_format_entry_line(g_idx, img_idx, rec))

    return "\n".join(lines)


def detect_referenced_file_ids(chat, user_text, explicit_ids=None):
    """
    Resolve which earlier session files/images should be loaded on-demand for this turn:
    1. Explicit IDs selected via UI picker (preserved up to 10).
    2. Explicit file_id, filename, or title matches across ALL session files.
    3. Accurate ordinal, range, earliest ('baştaki'/'ilk'), and latest ('sondaki') references.
    """
    files = ensure_session_files_synced(chat)
    if not files:
        return []

    by_id = {str(f["file_id"]): f for f in files if isinstance(f, dict) and f.get("file_id")}
    resolved = []
    explicit_valid_count = 0

    def add_id(fid):
        if fid in by_id and fid not in resolved:
            resolved.append(fid)

    for eid in (explicit_ids or [])[:10]:
        seid = str(eid).strip()
        if seid in by_id:
            add_id(seid)
            explicit_valid_count += 1

    txt = (user_text or "").strip()
    txt_l = _normalize_tr(txt)

    # Direct file_id mentions
    for m in re.findall(r"\bfile_[a-f0-9]{6,12}\b", txt_l):
        add_id(m)

    # Filename or exact title mentions across all history
    for f in files:
        fname = _normalize_tr(f.get("name") or "")
        ftitle = _normalize_tr(f.get("title") or "")
        if len(fname) >= 4 and not _is_generic_filename(fname) and fname in txt_l:
            add_id(f["file_id"])
        elif len(ftitle) >= 4 and ftitle in txt_l:
            add_id(f["file_id"])

    if txt_l:
        pdf_words = ("pdf", "belge", "dokuman", "document", "rapor", "bolum", "sayfa", "dosya")
        visual_direct = (
            "fotograf", "foto", "gorsel", "resim", "image", "photo",
            "picture", "pic", "karsilastir", "compare", "dogrula", "verify",
        )
        subject_words = (
            "kisi", "person", "karakter", "character", "urun", "product",
            "araba", "car", "yuz", "face", "bunun",
        )
        back_ref = (
            "ilk", "onceki", "az onceki", "attigim", "attigin", "buldugun", "buldurdugum",
            "yukledigim", "bastaki", "basta", "en bas", "baslangic", "bastan",
            "sondaki", "en son", "sonlar", "sondan", "gecmis", "gecmisten", "eski", "eskilerden",
            "first", "earliest", "beginning", "previous", "earlier", "above", "last", "latest",
            "that ", "the ", "ikinci", "ucuncu", "dorduncu", "besinci", "altinci",
            "second", "third", "fourth", "fifth", "ayni", "same", "bunun",
        )

        has_back_ref = (
            any(w in txt_l for w in back_ref)
            or bool(re.search(r"\b(o|bu|son|this|her|him|bunun|ayni)\b", txt_l))
        )
        wants_first = (
            any(w in txt_l for w in ("bastaki", "bastan", "basta", "en bas", "baslangic", "ilkler", "earliest", "beginning"))
            or bool(re.search(r"\b(ilk|first|birinci|1\.)\b", txt_l))
        )
        wants_last = (
            any(w in txt_l for w in ("sondaki", "sondan", "en son", "sonlar", "latest", "recent"))
            or bool(re.search(r"\b(son|last)\b", txt_l))
        )

        # Multi-ordinal detection (1., 2., 3., ikinci, ucuncu, ...)
        ord_map = [
            (r"\b(?:1\.|birinci)\b", 0),
            (r"\b(?:2\.|ikinci|second)\b", 1),
            (r"\b(?:3\.|ucuncu|third)\b", 2),
            (r"\b(?:4\.|dorduncu|fourth)\b", 3),
            (r"\b(?:5\.|besinci|fifth)\b", 4),
            (r"\b(?:6\.|altinci|sixth)\b", 5),
        ]
        ordinal_indices = []
        for pat, o_idx in ord_map:
            if re.search(pat, txt_l):
                ordinal_indices.append(o_idx)

        imgs = [f for f in files if f.get("kind") == "image"]
        docs = [f for f in files if f.get("kind") != "image"]

        # Range detection e.g. "2-4", "1-5 arasi gorseller"
        range_match = re.search(r"\b(\d{1,3})\s*[-–]\s*(\d{1,3})\b", txt_l)
        has_visual_word = any(w in txt_l for w in visual_direct) or any(w in txt_l for w in ("gorsel", "foto", "resim", "image", "photo"))
        range_loaded = False
        if range_match and has_visual_word and imgs:
            r_start = max(1, int(range_match.group(1)))
            r_end = min(len(imgs), max(r_start, int(range_match.group(2))))
            for item in imgs[r_start - 1 : r_start - 1 + min(6, r_end - r_start + 1)]:
                add_id(item["file_id"])
                range_loaded = True

        # Specific PDF/doc back-reference (skip if user is creating/making a brand new PDF from images)
        creating_new_pdf = bool(re.search(
            r"\b(?:pdf(?:\s+\w+)?\s*(?:yap|olustur|hazirla|uret|cikart)|(?:create|make|generate|build)\s+(?:a\s+|an\s+)?pdf)\b",
            txt_l,
        ))
        if not creating_new_pdf and any(w in txt_l for w in pdf_words) and (has_back_ref or "pdf" in txt_l or "tekrar" in txt_l):
            if docs:
                if ordinal_indices:
                    for oi in ordinal_indices:
                        if oi < len(docs):
                            add_id(docs[oi]["file_id"])
                else:
                    pick = docs[0] if wants_first else docs[-1]
                    add_id(pick["file_id"])

        if imgs and not range_loaded:
            visual_action_words = (
                "duzenle", "arka plan", "edit", "style", "analiz", "incele",
                "tekrar", "pdf", "daha fazla", "baska", "benzer", "more", "other",
                "similar", "karsilastir", "compare", "dogrula", "verify", "sec", "al", "kullan", "hatirla",
            )
            subject_intent_words = (
                "daha fazla", "baska", "benzer", "more", "other", "similar",
                "bul", "find", "ara", "search", "kim", "who", "dogrula", "verify",
                "karsilastir", "compare",
            )
            has_visual = has_visual_word and (
                has_back_ref or bool(ordinal_indices) or any(w in txt_l for w in visual_action_words)
            )
            has_subject_ref = (
                has_back_ref
                and any(w in txt_l for w in subject_words)
                and any(w in txt_l for w in subject_intent_words)
            )

            # Check explicit count e.g. "ilk 5 gorsel", "bastaki 3 foto", "son 3 gorsel"
            m_cnt = re.search(r"\b(?:ilk|bastaki|bastan|first|son|sondaki|last)\s+(\d{1,2})\b", txt_l)
            req_count = min(6, max(1, int(m_cnt.group(1)))) if m_cnt else 4

            plural_visual = any(w in txt_l for w in (
                "tum gorsel", "butun gorsel", "all image", "hepsini", "gorselleri", "gorsellerden",
                "fotograflardan", "fotograflari", "fotolardan", "fotolari", "resimlerden", "resimleri", "images", "photos",
            ))

            # Semantic/title token search across all history
            q_tokens = [t for t in re.findall(r"[a-z0-9]{4,}", txt_l) if t not in _STOPWORDS]
            title_matches = []
            if q_tokens and (has_visual_word or has_back_ref or "pdf" in txt_l):
                for im in imgs:
                    hay = _normalize_tr(f"{im.get('title', '')} {im.get('name', '')} {im.get('summary', '')}")
                    hits = sum(1 for tok in q_tokens if tok in hay)
                    if hits > 0:
                        title_matches.append((hits, im["file_id"]))
                title_matches.sort(key=lambda x: -x[0])

            if wants_first and (plural_visual or m_cnt or "pdf" in txt_l or has_visual_word) and not wants_last:
                for im in imgs[:req_count]:
                    add_id(im["file_id"])
            elif wants_last and (plural_visual or m_cnt):
                for im in imgs[-req_count:]:
                    add_id(im["file_id"])
            elif plural_visual:
                if title_matches:
                    for _, fid_m in title_matches[:4]:
                        add_id(fid_m)
                else:
                    # Neither explicitly first nor explicitly last: include sample from start and end!
                    if len(imgs) <= 4:
                        for im in imgs:
                            add_id(im["file_id"])
                    else:
                        for im in (imgs[:2] + imgs[-2:]):
                            add_id(im["file_id"])
            elif ordinal_indices and (has_visual or "pdf" in txt_l):
                for oi in ordinal_indices:
                    if oi < len(imgs):
                        add_id(imgs[oi]["file_id"])
            elif title_matches:
                for _, fid_m in title_matches[:4]:
                    add_id(fid_m)
            elif has_visual or has_subject_ref:
                pick = imgs[0] if wants_first else imgs[-1]
                add_id(pick["file_id"])

    cap = max(6, min(10, explicit_valid_count if explicit_valid_count > 6 else 6))
    return resolved[:cap]


def load_session_file_for_llm(file_rec, media_dir, get_media_blob_fn, image_detail="auto"):
    """
    Convert a session_file record into multimodal LLM part(s):
    - Image -> {"type": "image_url", ...} loaded from disk or PG blob
    - PDF/Text -> {"type": "text", ...} with cached extracted_text (or freshly extracted if needed)
    """
    if not isinstance(file_rec, dict):
        return None
    fid = file_rec.get("file_id", "")
    fname = file_rec.get("title") or file_rec.get("name") or "file"
    kind = file_rec.get("kind", "file")
    mime = file_rec.get("mime", "application/octet-stream")
    media_url = file_rec.get("media_url", "")

    if kind == "image":
        raw_bytes = None
        if media_url:
            base = os.path.basename(media_url.split("?")[0])
            fpath = os.path.join(media_dir, base)
            if os.path.exists(fpath):
                try:
                    with open(fpath, "rb") as f:
                        raw_bytes = f.read()
                except Exception:
                    pass
            if raw_bytes is None and get_media_blob_fn:
                pg_mime, pg_bytes = get_media_blob_fn(base)
                if pg_bytes:
                    raw_bytes = pg_bytes
                    if pg_mime:
                        mime = pg_mime
        if raw_bytes:
            b64 = base64.b64encode(raw_bytes).decode("utf-8")
            detail = image_detail if image_detail in ("auto", "high", "low") else "auto"
            return {
                "type": "image_url",
                "image_url": {"url": f"data:{mime or 'image/png'};base64,{b64}", "detail": detail}
            }
        return {"type": "text", "text": f"[Referenced Image {fid} ({fname}) could not be loaded from storage]"}

    extracted = (file_rec.get("extracted_text") or "").strip()
    if not extracted and media_url:
        base = os.path.basename(media_url.split("?")[0])
        fpath = os.path.join(media_dir, base)
        raw_bytes = None
        if os.path.exists(fpath):
            try:
                with open(fpath, "rb") as f:
                    raw_bytes = f.read()
            except Exception:
                pass
        if raw_bytes is None and get_media_blob_fn:
            _, raw_bytes = get_media_blob_fn(base)
        if raw_bytes:
            extracted = extract_text_from_bytes(raw_bytes, file_rec.get("name") or fname, mime)
            file_rec["extracted_text"] = extracted[:60000]

    if extracted:
        return {
            "type": "text",
            "text": f"[LOADED SESSION FILE: {fid} — {fname}]\n{extracted[:28000]}\n[/LOADED SESSION FILE]"
        }
    return {"type": "text", "text": f"[Session file {fid} ({fname}) has no extractable text content]"}


def sanitize_session_files_for_client(chat):
    """Return lightweight metadata list of all session_files (chronological with titles and indices) for UI picker."""
    files = ensure_session_files_synced(chat)
    annotated = _annotate_chronological(files)
    out = []
    for g_idx, img_idx, f in annotated:
        out.append({
            "index": g_idx,
            "img_index": img_idx,
            "file_id": f.get("file_id", ""),
            "media_id": f.get("media_id", ""),
            "name": f.get("name", "file"),
            "title": f.get("title") or f.get("name") or f.get("file_id", ""),
            "summary": f.get("summary", ""),
            "kind": f.get("kind", "file"),
            "mime": f.get("mime", ""),
            "media_url": f.get("media_url", ""),
            "source": f.get("source", ""),
            "turn_idx": f.get("turn_idx"),
            "size_kb": f.get("size_kb", 0),
            "created_at": f.get("created_at", ""),
        })
    return out
