import os
import re
from datetime import datetime
from io import BytesIO

try:
    from PIL import Image as PILImage
except ImportError:
    PILImage = None

try:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (
        HRFlowable,
        Image as RLImage,
        KeepTogether,
        ListFlowable,
        ListItem,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
FONTS_DIR = os.path.join(BASE_DIR, "static", "fonts")
_FONTS_REGISTERED = False


def _register_utf8_fonts():
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED or not REPORTLAB_AVAILABLE:
        return
    reg_candidates = [
        os.path.join(FONTS_DIR, "DejaVuSans.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    bold_candidates = [
        os.path.join(FONTS_DIR, "DejaVuSans-Bold.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    mono_candidates = [
        os.path.join(FONTS_DIR, "DejaVuSansMono.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ]
    reg_path = next((p for p in reg_candidates if os.path.exists(p)), None)
    bold_path = next((p for p in bold_candidates if os.path.exists(p)), None)
    mono_path = next((p for p in mono_candidates if os.path.exists(p)), None)

    if reg_path:
        pdfmetrics.registerFont(TTFont("AethelSans", reg_path))
        pdfmetrics.registerFont(TTFont("AethelSans-Bold", bold_path or reg_path))
        pdfmetrics.registerFont(TTFont("AethelMono", mono_path or reg_path))
        pdfmetrics.registerFontFamily(
            "AethelSans",
            normal="AethelSans",
            bold="AethelSans-Bold",
            italic="AethelSans",
            boldItalic="AethelSans-Bold",
        )
        _FONTS_REGISTERED = True


def _xml_escape(text):
    return (
        str(text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _format_inline_rl(text):
    """Convert markdown inline bold, italic, and inline code into safe ReportLab XML markup (UTF-8 preserved)."""
    escaped = _xml_escape(text)
    escaped = re.sub(r"`([^`]+)`", r'<font name="AethelMono" color="#1d4ed8">\1</font>', escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", escaped)
    return escaped


def _load_image_for_pdf(img_bytes, max_width_pt=460, max_height_pt=290):
    """Prepare a PIL-normalized PNG/JPEG BytesIO and compute aspect-ratio-safe width & height."""
    if not img_bytes or not REPORTLAB_AVAILABLE:
        return None
    try:
        if PILImage is not None:
            im = PILImage.open(BytesIO(img_bytes))
            if im.mode in ("RGBA", "LA", "P"):
                bg = PILImage.new("RGB", im.size, (255, 255, 255))
                if im.mode == "P":
                    im = im.convert("RGBA")
                bg.paste(im, mask=im.split()[-1] if im.mode in ("RGBA", "LA") else None)
                im = bg
            elif im.mode != "RGB":
                im = im.convert("RGB")
            w_px, h_px = im.size
            if w_px <= 0 or h_px <= 0:
                return None
            out = BytesIO()
            im.save(out, format="JPEG", quality=90)
            out.seek(0)
            scale = min(max_width_pt / float(w_px), max_height_pt / float(h_px), 1.0)
            # If image is tiny, allow gentle upscale up to 340pt wide while keeping crispness
            if w_px * scale < 180 and w_px >= 64:
                scale = min(320.0 / float(w_px), max_height_pt / float(h_px))
            return RLImage(out, width=w_px * scale, height=h_px * scale)
        buf = BytesIO(img_bytes)
        return RLImage(buf, width=max_width_pt, height=max_height_pt * 0.75, kind="proportional")
    except Exception:
        return None


class _NumberedCanvasMixin:
    pass


def _make_numbered_canvas(brand_name="Aethel", doc_title=""):
    from reportlab.pdfgen import canvas as rl_canvas

    class AethelCanvas(rl_canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved_page_states = []

        def showPage(self):
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total_pages = len(self._saved_page_states)
            for state in self._saved_page_states:
                self.__dict__.update(state)
                self._draw_chrome(total_pages)
                super().showPage()
            super().save()

        def _draw_chrome(self, total_pages):
            page_num = self._pageNumber
            width, height = A4
            self.saveState()
            font_reg = "AethelSans" if _FONTS_REGISTERED else "Helvetica"
            font_bold = "AethelSans-Bold" if _FONTS_REGISTERED else "Helvetica-Bold"

            # Subtle top running header on pages 2+
            if page_num > 1:
                self.setStrokeColor(colors.HexColor("#e2e8f0"))
                self.setLineWidth(0.6)
                self.line(18 * mm, height - 14 * mm, width - 18 * mm, height - 14 * mm)
                self.setFont(font_reg, 8)
                self.setFillColor(colors.HexColor("#64748b"))
                self.drawString(18 * mm, height - 11.5 * mm, (doc_title or brand_name)[:68])
                self.drawRightString(width - 18 * mm, height - 11.5 * mm, brand_name)

            # Footer rule & Aethel branding on every page
            self.setStrokeColor(colors.HexColor("#cbd5e1"))
            self.setLineWidth(0.6)
            self.line(18 * mm, 15 * mm, width - 18 * mm, 15 * mm)
            self.setFont(font_bold, 8.5)
            self.setFillColor(colors.HexColor("#1e293b"))
            self.drawString(18 * mm, 10.5 * mm, brand_name)
            self.setFont(font_reg, 8.5)
            self.setFillColor(colors.HexColor("#64748b"))
            self.drawRightString(width - 18 * mm, 10.5 * mm, f"Page {page_num} / {total_pages}")
            self.restoreState()

    return AethelCanvas


def build_rich_pdf_bytes(title, markdown_content, image_map=None, brand_name="Aethel", subtitle=""):
    """
    Build a visually rich, UTF-8 Turkish-capable modern PDF document using ReportLab.

    Supports:
    - Executive dark cover/header banner with brand badge, title, and date
    - H1 (#), H2 (##), H3 (###) with KeepTogether protection
    - Callout boxes (> ...) with soft blue tint and left accent stripe
    - Markdown tables (| Col 1 | Col 2 |) with dark header & zebra striping
    - Bullet (- / *) and numbered (1.) lists
    - Embedded images via placeholders `[[IMG_TOKEN:key|Optional caption]]` resolved from `image_map[key] = bytes`
    - Native UTF-8 Turkish characters (ı, İ, ş, Ş, ğ, Ğ, ü, Ü, ö, Ö, ç, Ç) via bundled DejaVu Sans TTF
    """
    if not REPORTLAB_AVAILABLE:
        raise RuntimeError("ReportLab is required for rich PDF generation (pip install reportlab Pillow).")

    _register_utf8_fonts()
    font_reg = "AethelSans" if _FONTS_REGISTERED else "Helvetica"
    font_bold = "AethelSans-Bold" if _FONTS_REGISTERED else "Helvetica-Bold"

    clean_title = (title or f"{brand_name} Document").strip()
    img_map = image_map or {}
    buf = BytesIO()

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=21 * mm,
        title=clean_title,
        author=brand_name,
    )

    page_content_width = A4[0] - 36 * mm

    # Palette
    c_ink = colors.HexColor("#0f172a")
    c_body = colors.HexColor("#334155")
    c_muted = colors.HexColor("#64748b")
    c_accent = colors.HexColor("#2563eb")
    c_banner_bg = colors.HexColor("#111827")
    c_callout_bg = colors.HexColor("#eff6ff")
    c_table_hdr = colors.HexColor("#1e293b")
    c_table_alt = colors.HexColor("#f8fafc")
    c_border = colors.HexColor("#cbd5e1")

    s_banner_brand = ParagraphStyle(
        "BannerBrand", fontName=font_bold, fontSize=8.5, leading=11,
        textColor=colors.HexColor("#93c5fd"), spaceAfter=4
    )
    s_banner_title = ParagraphStyle(
        "BannerTitle", fontName=font_bold, fontSize=18, leading=23,
        textColor=colors.white, spaceAfter=4
    )
    s_banner_sub = ParagraphStyle(
        "BannerSub", fontName=font_reg, fontSize=9.5, leading=13,
        textColor=colors.HexColor("#cbd5e1")
    )
    s_h1 = ParagraphStyle(
        "H1", fontName=font_bold, fontSize=14.5, leading=19,
        textColor=c_ink, spaceBefore=14, spaceAfter=6, keepWithNext=True
    )
    s_h2 = ParagraphStyle(
        "H2", fontName=font_bold, fontSize=12, leading=16,
        textColor=colors.HexColor("#1e3a8a"), spaceBefore=11, spaceAfter=5, keepWithNext=True
    )
    s_h3 = ParagraphStyle(
        "H3", fontName=font_bold, fontSize=10.5, leading=14.5,
        textColor=c_ink, spaceBefore=8, spaceAfter=4, keepWithNext=True
    )
    s_body = ParagraphStyle(
        "Body", fontName=font_reg, fontSize=10, leading=15,
        textColor=c_body, spaceAfter=6
    )
    s_bullet = ParagraphStyle(
        "Bullet", fontName=font_reg, fontSize=10, leading=14.5,
        textColor=c_body, leftIndent=14, firstLineIndent=-10, spaceAfter=4
    )
    s_callout = ParagraphStyle(
        "Callout", fontName=font_reg, fontSize=9.8, leading=14.5,
        textColor=colors.HexColor("#1e3a8a")
    )
    s_caption = ParagraphStyle(
        "Caption", fontName=font_reg, fontSize=8.5, leading=12,
        textColor=c_muted, alignment=TA_CENTER, spaceBefore=4, spaceAfter=10
    )
    s_th = ParagraphStyle("TH", fontName=font_bold, fontSize=9, leading=12, textColor=colors.white)
    s_td = ParagraphStyle("TD", fontName=font_reg, fontSize=9, leading=12.5, textColor=c_body)

    story = []

    # Executive Top Cover / Header Banner
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    sub_line = subtitle.strip() if subtitle else f"Generated on {date_str}"
    banner_rows = [[
        Paragraph(_xml_escape(brand_name.upper()), s_banner_brand),
    ], [
        Paragraph(_xml_escape(clean_title), s_banner_title),
    ], [
        Paragraph(_xml_escape(sub_line), s_banner_sub),
    ]]
    banner_tbl = Table(banner_rows, colWidths=[page_content_width])
    banner_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), c_banner_bg),
        ("LINEBEFORE", (0, 0), (0, -1), 4, c_accent),
        ("LEFTPADDING", (0, 0), (-1, -1), 16),
        ("RIGHTPADDING", (0, 0), (-1, -1), 14),
        ("TOPPADDING", (0, 0), (-1, 0), 14),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 14),
        ("TOPPADDING", (0, 1), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -2), 2),
    ]))
    story.append(banner_tbl)
    story.append(Spacer(1, 12))

    # Parse markdown lines into rich flowables
    lines = str(markdown_content or "").replace("\r\n", "\n").split("\n")
    i = 0
    n = len(lines)
    img_token_re = re.compile(r"^\[\[IMG_TOKEN:([^|\]]+)(?:\|([^\]]*))?\]\]$")

    while i < n:
        raw = lines[i]
        s = raw.strip()

        if not s:
            i += 1
            continue

        # Image placeholder block
        im_m = img_token_re.match(s)
        if im_m:
            key = im_m.group(1).strip()
            caption = (im_m.group(2) or "").strip()
            img_bytes = img_map.get(key)
            rl_img = _load_image_for_pdf(img_bytes, max_width_pt=page_content_width - 16, max_height_pt=275)
            if rl_img is not None:
                frame_tbl = Table([[rl_img]], colWidths=[page_content_width])
                frame_tbl.setStyle(TableStyle([
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("BOX", (0, 0), (-1, -1), 0.75, c_border),
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ]))
                block = [Spacer(1, 4), frame_tbl]
                if caption:
                    block.append(Paragraph(_format_inline_rl(caption), s_caption))
                else:
                    block.append(Spacer(1, 8))
                story.append(KeepTogether(block))
            i += 1
            continue

        # Horizontal rule
        if s in ("---", "***", "___"):
            story.append(Spacer(1, 4))
            story.append(HRFlowable(width="100%", thickness=0.75, color=c_border))
            story.append(Spacer(1, 8))
            i += 1
            continue

        # Headings
        if s.startswith("### "):
            story.append(Paragraph(_format_inline_rl(s[4:].strip()), s_h3))
            i += 1
            continue
        if s.startswith("## "):
            story.append(Paragraph(_format_inline_rl(s[3:].strip()), s_h2))
            i += 1
            continue
        if s.startswith("# "):
            story.append(Paragraph(_format_inline_rl(s[2:].strip()), s_h1))
            story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#dbeafe")))
            story.append(Spacer(1, 4))
            i += 1
            continue

        # Callout block (> ...)
        if s.startswith(">"):
            quote_lines = []
            while i < n and lines[i].strip().startswith(">"):
                qtxt = lines[i].strip().lstrip(">").strip()
                qtxt = re.sub(r"^\[!(?:NOTE|TIP|IMPORTANT|WARNING|INFO)\]\s*", "", qtxt, flags=re.IGNORECASE)
                if qtxt:
                    quote_lines.append(_format_inline_rl(qtxt))
                i += 1
            if quote_lines:
                c_tbl = Table([[Paragraph("<br/>".join(quote_lines), s_callout)]], colWidths=[page_content_width])
                c_tbl.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, -1), c_callout_bg),
                    ("LINEBEFORE", (0, 0), (0, -1), 3, c_accent),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                    ("LEFTPADDING", (0, 0), (-1, -1), 12),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ]))
                story.append(KeepTogether([Spacer(1, 3), c_tbl, Spacer(1, 8)]))
            continue

        # Markdown Table (| a | b |)
        if s.startswith("|") and "|" in s[1:]:
            tbl_lines = []
            while i < n and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i].strip())
                i += 1
            parsed_rows = []
            for tl in tbl_lines:
                cells = [c.strip() for c in tl.strip("|").split("|")]
                # Skip separator rows like |---|---|
                if all(re.match(r"^:?-{2,}:?$", c.replace(" ", "")) for c in cells if c):
                    continue
                parsed_rows.append(cells)
            if parsed_rows:
                num_cols = max(len(r) for r in parsed_rows)
                norm_rows = []
                for r_idx, row in enumerate(parsed_rows):
                    padded = row + [""] * (num_cols - len(row))
                    style = s_th if r_idx == 0 else s_td
                    norm_rows.append([Paragraph(_format_inline_rl(c), style) for c in padded])
                col_w = page_content_width / float(num_cols)
                t = Table(norm_rows, colWidths=[col_w] * num_cols, repeatRows=1)
                t_style = [
                    ("BACKGROUND", (0, 0), (-1, 0), c_table_hdr),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, c_border),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ]
                for r_idx in range(1, len(norm_rows)):
                    if r_idx % 2 == 0:
                        t_style.append(("BACKGROUND", (0, r_idx), (-1, r_idx), c_table_alt))
                t.setStyle(TableStyle(t_style))
                story.append(Spacer(1, 4))
                story.append(t)
                story.append(Spacer(1, 10))
            continue

        # Bullet / numbered list item
        if re.match(r"^[-*•]\s+", s):
            item_txt = re.sub(r"^[-*•]\s+", "", s)
            story.append(Paragraph(f"•  {_format_inline_rl(item_txt)}", s_bullet))
            i += 1
            continue
        num_m = re.match(r"^(\d+[.)])\s+(.*)", s)
        if num_m:
            story.append(Paragraph(f"<b>{_xml_escape(num_m.group(1))}</b>  {_format_inline_rl(num_m.group(2))}", s_bullet))
            i += 1
            continue

        # Regular paragraph (merge consecutive plain lines)
        para_lines = [s]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith(("#", ">", "|", "- ", "* ", "---", "***", "[[IMG_TOKEN:"))
                or re.match(r"^\d+[.)]\s+", nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1
        story.append(Paragraph(_format_inline_rl(" ".join(para_lines)), s_body))

    if len(story) <= 2:
        story.append(Paragraph("Empty document.", s_body))

    doc.build(story, canvasmaker=_make_numbered_canvas(brand_name=brand_name, doc_title=clean_title))
    return buf.getvalue()
