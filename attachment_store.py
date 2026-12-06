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

TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css",
    ".json", ".xml", ".yaml", ".yml", ".csv", ".sql", ".sh", ".bat",
    ".c", ".cpp", ".h", ".java", ".go", ".rs", ".php", ".rb", ".env", ".log"
}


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


def register_session_file(chat, *, name, mime, kind, media_url="", raw_bytes=None, extracted_text="", media_id="", summary=""):
    """Store a persistent file record in chat['session_files'] with a unique file_id."""
    files = chat.setdefault("session_files", [])
    file_id = "file_" + uuid.uuid4().hex[:8]

    if not extracted_text and raw_bytes and kind != "image":
        extracted_text = extract_text_from_bytes(raw_bytes, name, mime)

    summary_src = (summary or extracted_text or "").strip().replace("\n", " ")
    clean_summary = (summary_src[:220] + "...") if len(summary_src) > 220 else summary_src
    if not clean_summary:
        clean_summary = "Image attachment" if kind == "image" else f"{kind.upper()} attachment"

    size_kb = round(len(raw_bytes) / 1024.0, 2) if raw_bytes else 0.0
    record = {
        "file_id": file_id,
        "media_id": media_id or "",
        "name": str(name or "file")[:120],
        "mime": str(mime or "application/octet-stream"),
        "kind": kind,
        "media_url": media_url or "",
        "size_kb": size_kb,
        "extracted_text": (extracted_text or "")[:60000],
        "summary": clean_summary,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    files.append(record)
    # Keep last 40 files per chat session to bound memory
    if len(files) > 40:
        chat["session_files"] = files[-40:]
    return record


def build_session_files_directory_prompt(chat):
    """Build a compact indexed directory of all files/images in this chat session."""
    files = chat.get("session_files") or []
    if not files:
        return ""
    recent = files[-25:]
    lines = [
        "\n\n[SESSION FILES & IMAGES DIRECTORY — PERSISTENT ATTACHMENTS IN THIS CHAT]",
        "All uploaded, generated, and web-fetched files/images in this conversation are listed below in chronological order (#1 = oldest shown, last = most recent). "
        "Do NOT ask the user to re-upload them. To inspect or re-analyze any earlier image or file in full detail, "
        "emit `[READ_FILE: file_id]` (or reference `file_id` in `[EDIT_IMAGE: ...]` or `[[EMBED_FILE: file_id | caption]]`):"
    ]
    img_num = 0
    for idx, f in enumerate(recent, 1):
        fid = f.get("file_id", "")
        fname = f.get("name", "file")
        kind = f.get("kind", "file")
        summ = (f.get("summary") or "")[:140]
        tag = f"#{idx}"
        if kind == "image":
            img_num += 1
            tag = f"#{idx} (Image #{img_num})"
        lines.append(f"- {tag} | {fid} | {fname} | {kind} | {summ}")
    return "\n".join(lines)


def detect_referenced_file_ids(chat, user_text, explicit_ids=None):
    """
    Resolve which earlier session files/images should be loaded on-demand for this turn:
    1. Explicit IDs selected via the UI 'Chat Files' picker.
    2. Explicit file_id or filename mentions in user_text.
    3. Ordinal & natural-language references (e.g. '2. görsel', 'ikinci foto', 'ilk resim', 'son görsel', 'önceki analiz').
    """
    files = chat.get("session_files") or []
    if not files:
        return []

    by_id = {f["file_id"]: f for f in files if isinstance(f, dict) and f.get("file_id")}
    resolved = []

    def add_id(fid):
        if fid in by_id and fid not in resolved:
            resolved.append(fid)

    for eid in (explicit_ids or []):
        add_id(str(eid).strip())

    txt = (user_text or "").strip()
    txt_l = txt.lower()

    # Direct file_id mentions
    for m in re.findall(r'\bfile_[a-f0-9]{6,12}\b', txt_l):
        add_id(m)

    # Filename mentions
    for f in files:
        fname = (f.get("name") or "").strip().lower()
        if len(fname) >= 4 and fname in txt_l:
            add_id(f["file_id"])

    # Natural language & ordinal references
    if txt_l:
        pdf_words = ("pdf", "belge", "doküman", "dokuman", "document", "rapor", "bölüm", "bolum", "sayfa", "section", "dosya")
        visual_direct = (
            "fotoğraf", "fotograf", "foto", "görsel", "gorsel", "resim", "image", "photo",
            "picture", "pic", "karşılaştır", "karsilastir", "compare", "doğrula", "dogrula", "verify"
        )
        subject_words = (
            "kişi", "kisi", "person", "karakter", "character", "ürün", "urun", "product",
            "araba", "car", "yüz", "yuz", "face", "bunun"
        )
        back_ref = (
            "ilk", "önceki", "onceki", "az önceki", "az onceki", "attığım", "attigim",
            "attığın", "attigin", "bulduğun", "buldugun", "yüklediğim", "yukledigim",
            "first", "previous", "earlier", "above", "last", "that ", "the ", "o ", "bu ",
            "son ", "ikinci", "üçüncü", "ucuncu", "dördüncü", "dorduncu", "second", "third",
            "aynı", "ayni", "same", "bunun"
        )

        has_back_ref = any(w in txt_l for w in back_ref) or bool(re.search(r'\b(this|her|him|bunun|ayni|aynı)\b', txt_l))
        wants_first = any(w in txt_l for w in ("ilk ", "first ", "1.", "birinci"))

        ordinal_idx = None
        if any(w in txt_l for w in ("2.", "ikinci", "second")):
            ordinal_idx = 1
        elif any(w in txt_l for w in ("3.", "üçüncü", "ucuncu", "third")):
            ordinal_idx = 2
        elif any(w in txt_l for w in ("4.", "dördüncü", "dorduncu", "fourth")):
            ordinal_idx = 3

        if any(w in txt_l for w in pdf_words) and (has_back_ref or "pdf" in txt_l or "tekrar" in txt_l):
            docs = [f for f in files if f.get("kind") != "image"]
            if docs:
                if ordinal_idx is not None and ordinal_idx < len(docs):
                    add_id(docs[ordinal_idx]["file_id"])
                else:
                    pick = docs[0] if wants_first else docs[-1]
                    add_id(pick["file_id"])

        imgs = [f for f in files if f.get("kind") == "image"]
        if imgs:
            visual_action_words = (
                "düzenle", "duzenle", "arka plan", "edit", "style", "analiz", "incele",
                "tekrar", "pdf", "daha fazla", "başka", "baska", "benzer", "more", "other",
                "similar", "karşılaştır", "karsilastir", "compare", "doğrula", "dogrula", "verify"
            )
            subject_intent_words = (
                "daha fazla", "başka", "baska", "benzer", "more", "other", "similar",
                "bul", "find", "ara", "search", "kim", "who", "doğrula", "dogrula", "verify",
                "karşılaştır", "karsilastir", "compare"
            )
            has_visual = any(w in txt_l for w in visual_direct) and (
                has_back_ref or ordinal_idx is not None or any(w in txt_l for w in visual_action_words)
            )
            has_subject_ref = (
                has_back_ref
                and any(w in txt_l for w in subject_words)
                and any(w in txt_l for w in subject_intent_words)
            )
            if any(w in txt_l for w in ("tüm görsel", "bütün görsel", "all image", "hepsini", "görselleri")):
                for im in imgs[-4:]:
                    add_id(im["file_id"])
            elif has_visual or has_subject_ref:
                if ordinal_idx is not None and ordinal_idx < len(imgs):
                    add_id(imgs[ordinal_idx]["file_id"])
                else:
                    pick = imgs[0] if wants_first else imgs[-1]
                    add_id(pick["file_id"])

    return resolved[:5]


def load_session_file_for_llm(file_rec, media_dir, get_media_blob_fn, image_detail="auto"):
    """
    Convert a session_file record into multimodal LLM part(s):
    - Image -> {"type": "image_url", ...} loaded from disk or PG blob
    - PDF/Text -> {"type": "text", ...} with cached extracted_text (or freshly extracted if needed)
    """
    if not isinstance(file_rec, dict):
        return None
    fid = file_rec.get("file_id", "")
    fname = file_rec.get("name", "file")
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
            extracted = extract_text_from_bytes(raw_bytes, fname, mime)
            file_rec["extracted_text"] = extracted[:60000]

    if extracted:
        return {
            "type": "text",
            "text": f"[LOADED SESSION FILE: {fid} — {fname}]\n{extracted[:28000]}\n[/LOADED SESSION FILE]"
        }
    return {"type": "text", "text": f"[Session file {fid} ({fname}) has no extractable text content]"}


def sanitize_session_files_for_client(chat):
    """Return lightweight metadata list of session_files (without huge extracted_text) for UI picker."""
    out = []
    for f in (chat.get("session_files") or []):
        if not isinstance(f, dict):
            continue
        out.append({
            "file_id": f.get("file_id", ""),
            "name": f.get("name", "file"),
            "kind": f.get("kind", "file"),
            "mime": f.get("mime", ""),
            "media_url": f.get("media_url", ""),
            "size_kb": f.get("size_kb", 0),
            "created_at": f.get("created_at", "")
        })
    return out
