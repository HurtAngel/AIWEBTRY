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


def register_session_file(chat, *, name, mime, kind, media_url="", raw_bytes=None, extracted_text="", media_id=""):
    """Store a persistent file record in chat['session_files'] with a unique file_id."""
    files = chat.setdefault("session_files", [])
    file_id = "file_" + uuid.uuid4().hex[:8]

    if not extracted_text and raw_bytes and kind != "image":
        extracted_text = extract_text_from_bytes(raw_bytes, name, mime)

    summary_src = (extracted_text or "").strip().replace("\n", " ")
    summary = (summary_src[:220] + "...") if len(summary_src) > 220 else summary_src
    if not summary:
        summary = "Image attachment" if kind == "image" else f"{kind.upper()} attachment"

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
        "summary": summary,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    files.append(record)
    # Keep last 40 files per chat session to bound memory
    if len(files) > 40:
        chat["session_files"] = files[-40:]
    return record


def build_session_files_directory_prompt(chat):
    """Build a compact low-token directory of all files in this chat session."""
    files = chat.get("session_files") or []
    if not files:
        return ""
    lines = [
        "\n\n[SESSION FILES DIRECTORY — PERSISTENT ATTACHMENTS IN THIS CHAT]",
        "The user has uploaded or generated the following files in this conversation. "
        "Do NOT ask the user to re-upload them. If you need the full contents of a PDF/text file or need to re-inspect an image, "
        "emit `[READ_FILE: file_id]` (or reference `file_id` directly in `[EDIT_IMAGE: ...]` or `[[EMBED_FILE: file_id | caption]]`):"
    ]
    for f in files[-25:]:
        fid = f.get("file_id", "")
        fname = f.get("name", "file")
        kind = f.get("kind", "file")
        summ = (f.get("summary") or "")[:140]
        lines.append(f"- {fid} | {fname} | {kind} | {summ}")
    return "\n".join(lines)


def detect_referenced_file_ids(chat, user_text, explicit_ids=None):
    """
    Resolve which earlier session files should be loaded on-demand for this turn:
    1. Explicit IDs selected via the UI 'Chat Files' picker.
    2. Explicit file_id or filename mentions in user_text.
    3. Natural-language references to earlier files/PDFs/images (Turkish & English).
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

    # Natural language references (works alongside explicit UI tags too)
    if txt_l:
        pdf_words = ("pdf", "belge", "doküman", "dokuman", "document", "rapor", "bölüm", "bolum", "sayfa", "section", "dosya")
        img_words = ("fotoğraf", "fotograf", "foto", "görsel", "gorsel", "resim", "image", "photo", "picture", "bunun", "arka plan", "background", "düzenle", "duzenle", "edit")
        back_ref = ("ilk", "önceki", "onceki", "az önceki", "attığım", "attigim", "yüklediğim", "yukledigim", "first", "previous", "earlier", "above", "that ", "the ", "o ", "bu ")

        has_back_ref = any(w in txt_l for w in back_ref)
        wants_first = any(w in txt_l for w in ("ilk ", "first ", "1."))

        if any(w in txt_l for w in pdf_words) and (has_back_ref or "pdf" in txt_l):
            docs = [f for f in files if f.get("kind") != "image"]
            if docs:
                pick = docs[0] if wants_first else docs[-1]
                add_id(pick["file_id"])

        if any(w in txt_l for w in img_words) and (has_back_ref or any(w in txt_l for w in ("düzenle", "duzenle", "arka plan", "edit", "style", "cyberpunk", "pdf"))):
            imgs = [f for f in files if f.get("kind") == "image"]
            if imgs:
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
