import html
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote_plus, unquote, urljoin, urlparse

try:
    import requests
    from requests.adapters import HTTPAdapter
except ImportError:  # pragma: no cover - allows syntax/unit checks in minimal VMs
    requests = None
    HTTPAdapter = None


BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/133.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,image/apng,*/*;q=0.8"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    "Upgrade-Insecure-Requests": "1",
}

IMAGE_HEADERS = {
    "User-Agent": BROWSER_HEADERS["User-Agent"],
    "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
    "Accept-Language": BROWSER_HEADERS["Accept-Language"],
}

_SESSION_LOCK = threading.Lock()
_HTTP_SESSION = None

_IMG_CACHE_LOCK = threading.Lock()
_IMG_CACHE = {}  # url -> (timestamp, value)

MEDIA_FILE_EXTS = {
    ".mp4": "video",
    ".webm": "video",
    ".mov": "video",
    ".m4v": "video",
    ".mp3": "audio",
    ".wav": "audio",
    ".ogg": "audio",
    ".flac": "audio",
    ".pdf": "document",
    ".docx": "document",
    ".xlsx": "document",
    ".pptx": "document",
    ".csv": "document",
    ".zip": "archive",
    ".tar.gz": "archive",
}

IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif")


def get_http_session():
    """Return a shared thread-safe requests.Session with keep-alive connection pooling."""
    global _HTTP_SESSION
    if requests is None:
        return None
    if _HTTP_SESSION is not None:
        return _HTTP_SESSION
    with _SESSION_LOCK:
        if _HTTP_SESSION is None:
            sess = requests.Session()
            if HTTPAdapter is not None:
                adapter = HTTPAdapter(
                    pool_connections=24,
                    pool_maxsize=24,
                    max_retries=1,
                )
                sess.mount("https://", adapter)
                sess.mount("http://", adapter)
            sess.headers.update(BROWSER_HEADERS)
            _HTTP_SESSION = sess
    return _HTTP_SESSION


def img_cache_get(url, ttl_sec=600):
    """Fetch an un-expired cached image tuple by URL."""
    if not url:
        return None
    now = time.time()
    with _IMG_CACHE_LOCK:
        item = _IMG_CACHE.get(url)
        if not item:
            return None
        ts, val = item
        if now - ts > ttl_sec:
            _IMG_CACHE.pop(url, None)
            return None
        return val


def img_cache_put(url, val, ttl_sec=600, max_entries=24):
    """Store an image tuple in the short-lived TTL RAM cache."""
    if not url or val is None:
        return
    now = time.time()
    with _IMG_CACHE_LOCK:
        # Prune expired entries first
        expired = [k for k, (ts, _) in _IMG_CACHE.items() if now - ts > ttl_sec]
        for k in expired:
            _IMG_CACHE.pop(k, None)
        while len(_IMG_CACHE) >= max_entries:
            oldest_key = min(_IMG_CACHE.items(), key=lambda kv: kv[1][0])[0]
            _IMG_CACHE.pop(oldest_key, None)
        _IMG_CACHE[url] = (now, val)


def _default_clean_url(url):
    if not url:
        return ""
    u = html.unescape(str(url)).strip().strip("\"'<>")
    return u


def _default_strip_html(raw_html):
    text = re.sub(r"<script[^>]*>.*?</script>", " ", raw_html or "", flags=re.I | re.S)
    text = re.sub(r"<style[^>]*>.*?</style>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _default_is_img_url(url):
    if not url:
        return False
    low = str(url).lower().split("#", 1)[0]
    if low.startswith("data:") or low.startswith("javascript:") or low.startswith("blob:"):
        return False
    if not (low.startswith("http://") or low.startswith("https://")):
        return False
    bad_markers = (
        "favicon", "apple-touch-icon", "sprite", "spacer", "pixel.",
        "1x1", "blank.gif", "transparent.png", "doubleclick", "google-analytics",
    )
    if any(b in low for b in bad_markers):
        return False
    if ".svg" in low.split("?", 1)[0]:
        return False
    return True


def _default_pick_srcset(srcset_val):
    best_url = ""
    best_score = -1
    for part in str(srcset_val or "").split(","):
        tokens = part.strip().split()
        if not tokens:
            continue
        candidate = tokens[0].strip()
        score = 0
        if len(tokens) > 1:
            desc = tokens[1].lower()
            m = re.match(r"(\d+(?:\.\d+)?)(w|x)$", desc)
            if m:
                val = float(m.group(1))
                score = val * (1000 if m.group(2) == "x" else 1)
        if score >= best_score:
            best_score = score
            best_url = candidate
    return best_url


def detect_antibot_gate(status_code, headers=None, body_text=""):
    """
    Detect whether an HTTP response is gated by a CAPTCHA or anti-bot challenge.
    Strictly passive detection only; never attempts to solve or bypass challenges.
    """
    hdrs = {str(k).lower(): str(v).lower() for k, v in (headers or {}).items()}
    body = (body_text or "")[:20000]
    body_low = body.lower()

    if hdrs.get("cf-mitigated") == "challenge":
        return True, "Cloudflare anti-bot challenge (cf-mitigated)"
    if "x-datadome" in hdrs or "datadome" in hdrs.get("server", ""):
        if status_code in (401, 403, 429, 503) or "captcha" in body_low:
            return True, "DataDome anti-bot protection"

    # Explicit challenge interstitial signatures
    if (
        ("just a moment..." in body_low and ("_cf_chl_opt" in body_low or "enable javascript and cookies to continue" in body_low or "ray id" in body_low))
        or "attention required! | cloudflare" in body_low
        or ("challenges.cloudflare.com/turnstile" in body_low and len(body_low) < 15000)
        or ('class="cf-turnstile"' in body_low and len(body_low) < 15000)
    ):
        return True, "Cloudflare Turnstile / browser verification gate"

    if "geo.captcha-delivery.com" in body_low or ("datadome" in body_low and "captcha" in body_low and len(body_low) < 15000):
        return True, "DataDome CAPTCHA gate"

    if "smartcaptcha.yandexcloud" in body_low or ("checkcaptcha" in body_low and "yandex" in body_low):
        return True, "Yandex SmartCaptcha gate"

    if ("px-captcha" in body_low or "_pxappid" in body_low) and status_code in (403, 429, 503):
        return True, "PerimeterX anti-bot gate"

    gate_phrases = (
        "verify you are human",
        "are you a robot",
        "complete the captcha",
        "human verification",
        "unusual traffic from your computer",
        "enable javascript and cookies to continue",
        "please turn javascript on and reload",
    )
    has_captcha_widget = (
        "g-recaptcha" in body_low
        or "recaptcha/api.js" in body_low
        or "h-captcha" in body_low
        or "hcaptcha.com/1/api.js" in body_low
    )

    if status_code in (403, 429, 503):
        if has_captcha_widget or any(p in body_low for p in gate_phrases):
            return True, f"Anti-bot / CAPTCHA gate (HTTP {status_code})"
        if status_code == 429 and ("rate limit" in body_low or "too many requests" in body_low):
            return True, "Rate-limited by target server (HTTP 429)"

    if has_captcha_widget and len(body_low) < 6000 and any(p in body_low for p in gate_phrases):
        return True, "CAPTCHA verification page"

    return False, ""


def _classify_media_ext(url):
    path = urlparse(url).path.lower()
    if path.endswith(".tar.gz"):
        return "archive", ".tar.gz"
    for ext, kind in MEDIA_FILE_EXTS.items():
        if path.endswith(ext):
            return kind, ext
    return None, None


def _extract_attr(tag_html, attr_name):
    pat = rf'''\b{re.escape(attr_name)}\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))'''
    m = re.search(pat, tag_html, flags=re.I)
    if not m:
        return ""
    return m.group(1) or m.group(2) or m.group(3) or ""


def _walk_json_ld(node, images_out, videos_out, depth=0):
    if depth > 8 or node is None:
        return
    if isinstance(node, list):
        for item in node[:30]:
            _walk_json_ld(item, images_out, videos_out, depth + 1)
        return
    if not isinstance(node, dict):
        return

    node_type = str(node.get("@type") or "").lower()
    for img_key in ("image", "thumbnailUrl", "primaryImageOfPage", "logo"):
        val = node.get(img_key)
        if isinstance(val, str):
            images_out.append(val)
        elif isinstance(val, dict):
            u = val.get("url") or val.get("contentUrl") or val.get("@id")
            if isinstance(u, str):
                images_out.append(u)
        elif isinstance(val, list):
            for v in val[:10]:
                if isinstance(v, str):
                    images_out.append(v)
                elif isinstance(v, dict):
                    u = v.get("url") or v.get("contentUrl") or v.get("@id")
                    if isinstance(u, str):
                        images_out.append(u)

    if "video" in node_type or "audio" in node_type or "media" in node_type:
        for vid_key in ("contentUrl", "embedUrl"):
            val = node.get(vid_key)
            if isinstance(val, str):
                videos_out.append((val, str(node.get("name") or node_type or "media")))

    # Recurse into child objects (e.g. @graph, mainEntity, video, encoding)
    for k, v in node.items():
        if k in ("image", "thumbnailUrl", "primaryImageOfPage", "logo"):
            continue
        if isinstance(v, (dict, list)):
            _walk_json_ld(v, images_out, videos_out, depth + 1)


def extract_html_media_and_files(
    raw_html,
    base_url,
    clean_url_fn=None,
    is_img_fn=None,
    pick_srcset_fn=None,
    max_images=16,
    max_files=10,
):
    """
    Extract high-priority content images and direct video/audio/document links
    from raw HTML using OpenGraph, Twitter Cards, JSON-LD, <picture>, lazy <img>,
    <noscript>, <video>/<audio>/<source>, and direct file anchors.
    Returns (images: list[str], media_files: list[dict]).
    """
    clean_fn = clean_url_fn or _default_clean_url
    img_ok_fn = is_img_fn or _default_is_img_url
    srcset_fn = pick_srcset_fn or _default_pick_srcset

    images = []
    seen_imgs = set()
    media_files = []
    seen_files = set()

    def _norm(raw_u):
        u = html.unescape(str(raw_u or "")).strip()
        if not u or u.startswith(("data:", "javascript:", "mailto:", "tel:", "blob:", "#")):
            return ""
        if u.startswith("//"):
            scheme = urlparse(base_url).scheme or "https"
            u = f"{scheme}:{u}"
        elif not re.match(r"^https?://", u, flags=re.I):
            u = urljoin(base_url, u)
        return clean_fn(u)

    def _add_img(raw_u):
        if len(images) >= max_images:
            return
        u = _norm(raw_u)
        if not u or u in seen_imgs:
            return
        if not img_ok_fn(u):
            return
        seen_imgs.add(u)
        images.append(u)

    def _add_file(raw_u, forced_kind=None, label=""):
        if len(media_files) >= max_files:
            return
        u = _norm(raw_u)
        if not u or u in seen_files:
            return
        kind, ext = _classify_media_ext(u)
        if forced_kind and not kind:
            kind = forced_kind
            ext = ext or ""
        if not kind:
            return
        seen_files.add(u)
        media_files.append({
            "url": u,
            "type": kind,
            "ext": ext or "",
            "label": (label or "")[:120],
        })

    if not raw_html:
        return images, media_files

    # 1. Meta tags (OG/Twitter image & video)
    for m in re.finditer(r"<meta\b[^>]+>", raw_html, flags=re.I):
        tag = m.group(0)
        prop = (_extract_attr(tag, "property") or _extract_attr(tag, "name")).lower()
        content = _extract_attr(tag, "content")
        if not content:
            continue
        if prop in ("og:image", "og:image:secure_url", "og:image:url", "twitter:image", "twitter:image:src", "thumbnail"):
            _add_img(content)
        elif prop in ("og:video", "og:video:url", "og:video:secure_url", "twitter:player:stream"):
            _add_file(content, forced_kind="video", label=prop)

    # 2. <link rel="image_src" ...>
    for m in re.finditer(r"<link\b[^>]+>", raw_html, flags=re.I):
        tag = m.group(0)
        rel = _extract_attr(tag, "rel").lower()
        href = _extract_attr(tag, "href")
        if "image_src" in rel and href:
            _add_img(href)

    # 3. JSON-LD <script type="application/ld+json">
    for m in re.finditer(
        r'<script\b[^>]*type\s*=\s*["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        raw_html,
        flags=re.I | re.S,
    ):
        raw_json = (m.group(1) or "").strip()
        if not raw_json:
            continue
        try:
            parsed = json.loads(raw_json)
        except Exception:
            continue
        ld_imgs = []
        ld_vids = []
        _walk_json_ld(parsed, ld_imgs, ld_vids)
        for u in ld_imgs:
            _add_img(u)
        for u, lbl in ld_vids:
            _add_file(u, forced_kind="video", label=lbl)

    # 4. Unwrap <noscript> blocks so JS-lazy fallback <img> tags are visible
    noscript_chunks = re.findall(r"<noscript\b[^>]*>(.*?)</noscript>", raw_html, flags=re.I | re.S)
    combined_html = raw_html + ("\n" + "\n".join(noscript_chunks) if noscript_chunks else "")

    # 5. <video> / <audio> / <source> tags
    for m in re.finditer(r"<(?:video|audio|source)\b[^>]+>", combined_html, flags=re.I):
        tag = m.group(0)
        tag_name = tag[1:7].lower()
        srcset = _extract_attr(tag, "srcset") or _extract_attr(tag, "data-srcset")
        if srcset and tag_name.startswith("source"):
            picked = srcset_fn(srcset)
            if picked:
                _add_img(picked)
        src = _extract_attr(tag, "src") or _extract_attr(tag, "data-src")
        poster = _extract_attr(tag, "poster")
        if poster:
            _add_img(poster)
        if src:
            mime_hint = _extract_attr(tag, "type").lower()
            kind_hint = None
            if tag_name.startswith("video") or "video/" in mime_hint:
                kind_hint = "video"
            elif tag_name.startswith("audio") or "audio/" in mime_hint:
                kind_hint = "audio"
            elif any(src.lower().split("?", 1)[0].endswith(ext) for ext in IMG_EXTS) or "image/" in mime_hint:
                _add_img(src)
            if kind_hint:
                _add_file(src, forced_kind=kind_hint, label=tag_name.strip())

    # 6. <img> tags (prioritize lazy high-res attributes & srcset over placeholder src)
    for m in re.finditer(r"<img\b[^>]+>", combined_html, flags=re.I):
        if len(images) >= max_images:
            break
        tag = m.group(0)
        alt = _extract_attr(tag, "alt").lower()
        cls = _extract_attr(tag, "class").lower()
        # Skip obvious UI icons/logos if width/height tiny
        w_str = _extract_attr(tag, "width")
        h_str = _extract_attr(tag, "height")
        if w_str.isdigit() and int(w_str) < 40 and h_str.isdigit() and int(h_str) < 40:
            continue
        if "avatar" in cls and "hero" not in cls:
            continue
        candidates = []
        for attr in ("data-hi-res-src", "data-original", "data-lazy-src", "data-src", "data-url"):
            v = _extract_attr(tag, attr)
            if v:
                candidates.append(v)
        for ss_attr in ("data-srcset", "srcset"):
            ss = _extract_attr(tag, ss_attr)
            if ss:
                picked = srcset_fn(ss)
                if picked:
                    candidates.append(picked)
        src = _extract_attr(tag, "src")
        if src:
            candidates.append(src)
        for cand in candidates:
            low_c = cand.lower()
            if "placeholder" in low_c or "spacer" in low_c or low_c.startswith("data:image/gif"):
                continue
            before_len = len(images)
            _add_img(cand)
            if len(images) > before_len:
                break

    # 7. <a href="..."> pointing directly to images or downloadable media/documents
    for m in re.finditer(r"<a\b[^>]+>", raw_html, flags=re.I):
        tag = m.group(0)
        href = _extract_attr(tag, "href")
        if not href:
            continue
        path_low = href.lower().split("?", 1)[0].split("#", 1)[0]
        if any(path_low.endswith(ext) for ext in IMG_EXTS):
            _add_img(href)
        else:
            kind, _ = _classify_media_ext(path_low)
            if kind:
                _add_file(href, forced_kind=kind, label=href.rsplit("/", 1)[-1][:60])

    return images, media_files


def fetch_via_jina_reader(
    url,
    max_chars=6000,
    include_images=True,
    clean_url_fn=None,
    is_img_fn=None,
    safe_url_fn=None,
    timeout=18,
):
    """
    Fetch clean JS-rendered Markdown & image/file links via public Jina Reader (r.jina.ai).
    Validates the URL with safe_url_fn before requesting and reports anti-bot gates honestly.
    """
    clean_fn = clean_url_fn or _default_clean_url
    img_ok_fn = is_img_fn or _default_is_img_url
    session = get_http_session()
    if session is None:
        return {"ok": False, "error": "HTTP client unavailable"}
    if safe_url_fn and not safe_url_fn(url):
        return {"ok": False, "error": "URL blocked by SSRF safety policy"}

    jina_url = f"https://r.jina.ai/{url}"
    headers = {
        "User-Agent": BROWSER_HEADERS["User-Agent"],
        "Accept": "text/plain, text/markdown;q=0.9, */*;q=0.8",
        "X-Return-Format": "markdown",
    }
    try:
        resp = session.get(jina_url, headers=headers, timeout=timeout)
        body = resp.text or ""
        blocked, gate_reason = detect_antibot_gate(resp.status_code, resp.headers, body)
        if blocked:
            return {"ok": False, "blocked": True, "error": gate_reason, "source": "jina_reader"}
        if resp.status_code >= 400:
            return {"ok": False, "error": f"Jina Reader HTTP {resp.status_code}", "source": "jina_reader"}

        title = ""
        lines = body.splitlines()
        content_start = 0
        for idx, line in enumerate(lines[:10]):
            if line.startswith("Title:"):
                title = line.split(":", 1)[1].strip()
                content_start = idx + 1
            elif line.startswith("URL Source:"):
                content_start = idx + 1
            elif line.startswith("Published Time:"):
                content_start = idx + 1
            elif line.startswith("Markdown Content:"):
                content_start = idx + 1
                break
        md_body = "\n".join(lines[content_start:]).strip() or body.strip()

        imgs = []
        seen_i = set()
        media_files = []
        seen_f = set()

        if include_images:
            # Markdown image links: ![alt](url "title")
            for raw_u in re.findall(r"!\[[^\]]*\]\((https?://[^\s\)\"']+)[^\)]*\)", md_body, flags=re.I):
                u = clean_fn(urljoin(url, raw_u))
                if u and u not in seen_i and img_ok_fn(u):
                    seen_i.add(u)
                    imgs.append(u)
                    if len(imgs) >= 16:
                        break
            # Raw image URLs in markdown text
            if len(imgs) < 16:
                for raw_u in re.findall(
                    r"https?://[^\s\)\"'>]+?\.(?:jpg|jpeg|png|webp|avif)(?:\?[^\s\)\"'>]*)?",
                    md_body,
                    flags=re.I,
                ):
                    u = clean_fn(raw_u)
                    if u and u not in seen_i and img_ok_fn(u):
                        seen_i.add(u)
                        imgs.append(u)
                        if len(imgs) >= 16:
                            break

        # Extract direct video/audio/document links mentioned in markdown links [label](url)
        for lbl, raw_u in re.findall(r"\[([^\]]{1,80})\]\((https?://[^\s\)\"']+)[^\)]*\)", md_body, flags=re.I):
            u = clean_fn(raw_u)
            if not u or u in seen_f:
                continue
            kind, ext = _classify_media_ext(u)
            if kind:
                seen_f.add(u)
                media_files.append({"url": u, "type": kind, "ext": ext or "", "label": lbl.strip()})
                if len(media_files) >= 10:
                    break

        trimmed = md_body[:max_chars]
        if len(md_body) > max_chars:
            trimmed += "\n...[truncated]..."

        return {
            "ok": True,
            "url": url,
            "title": title,
            "content": trimmed,
            "images": imgs,
            "media_files": media_files,
            "source": "jina_reader",
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:180], "source": "jina_reader"}


def _extract_markdown_media(md_body, base_url, include_images, clean_fn, img_ok_fn):
    imgs = []
    seen_i = set()
    media_files = []
    seen_f = set()

    if include_images:
        for raw_u in re.findall(r"!\[[^\]]*\]\((https?://[^\s\)\"']+)[^\)]*\)", md_body, flags=re.I):
            u = clean_fn(urljoin(base_url, raw_u))
            if u and u not in seen_i and img_ok_fn(u):
                seen_i.add(u)
                imgs.append(u)
                if len(imgs) >= 16:
                    break
        if len(imgs) < 16:
            for raw_u in re.findall(
                r"https?://[^\s\)\"'>]+?\.(?:jpg|jpeg|png|webp|avif)(?:\?[^\s\)\"'>]*)?",
                md_body,
                flags=re.I,
            ):
                u = clean_fn(raw_u)
                if u and u not in seen_i and img_ok_fn(u):
                    seen_i.add(u)
                    imgs.append(u)
                    if len(imgs) >= 16:
                        break

    for lbl, raw_u in re.findall(r"\[([^\]]{1,80})\]\((https?://[^\s\)\"']+)[^\)]*\)", md_body, flags=re.I):
        u = clean_fn(raw_u)
        if not u or u in seen_f:
            continue
        kind, ext = _classify_media_ext(u)
        if kind:
            seen_f.add(u)
            media_files.append({"url": u, "type": kind, "ext": ext or "", "label": lbl.strip()})
            if len(media_files) >= 10:
                break
    return imgs, media_files


def venice_search_web(
    query,
    api_key,
    limit=8,
    providers=("brave", "google"),
    clean_url_fn=None,
    strip_html_fn=None,
    safe_url_fn=None,
    timeout=20,
):
    """
    Search the web using Venice AI's official /augment/search endpoint (Brave, Google, Exa).
    Routes through Venice's privacy-preserving search proxy to avoid datacenter CAPTCHA blocks.
    """
    q = str(query or "").strip()
    key = str(api_key or "").strip()
    session = get_http_session()
    if not q or not key or session is None:
        return []
    clean_fn = clean_url_fn or _default_clean_url
    strip_fn = strip_html_fn or _default_strip_html
    cap = max(1, min(int(limit or 8), 20))

    merged = []
    seen = set()
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    for prov in providers:
        if len(merged) >= cap:
            break
        try:
            resp = session.post(
                "https://api.venice.ai/api/v1/augment/search",
                headers=headers,
                json={"query": q[:400], "limit": cap, "search_provider": prov},
                timeout=timeout,
            )
            if resp.status_code != 200:
                continue
            data = resp.json() if resp.content else {}
            results = data.get("results") or []
            for item in results:
                if not isinstance(item, dict):
                    continue
                u = clean_fn(item.get("url") or "")
                if not u or u in seen or not u.startswith(("http://", "https://")):
                    continue
                if safe_url_fn and not safe_url_fn(u):
                    continue
                seen.add(u)
                merged.append({
                    "title": strip_fn(str(item.get("title") or u))[:180],
                    "url": u,
                    "snippet": strip_fn(str(item.get("content") or ""))[:400],
                    "provider": f"venice_{prov}",
                })
                if len(merged) >= cap:
                    break
        except Exception:
            continue
    return merged


def venice_scrape_page(
    url,
    api_key,
    max_chars=6000,
    include_images=True,
    clean_url_fn=None,
    is_img_fn=None,
    safe_url_fn=None,
    timeout=35,
):
    """
    Scrape a public webpage as clean JS-rendered Markdown + images via Venice /augment/scrape.
    """
    clean_fn = clean_url_fn or _default_clean_url
    img_ok_fn = is_img_fn or _default_is_img_url
    key = str(api_key or "").strip()
    session = get_http_session()
    if not key or session is None:
        return {"ok": False, "blocked": False, "error": "Venice API key unavailable", "source": "venice_scrape"}
    if safe_url_fn and not safe_url_fn(url):
        return {"ok": False, "blocked": False, "error": "URL blocked by SSRF safety policy", "source": "venice_scrape"}

    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    try:
        resp = session.post(
            "https://api.venice.ai/api/v1/augment/scrape",
            headers=headers,
            json={"url": url},
            timeout=timeout,
        )
        if resp.status_code != 200:
            err_msg = ""
            try:
                err_msg = str((resp.json() or {}).get("error") or "")
            except Exception:
                err_msg = (resp.text or "")[:240]
            err_low = err_msg.lower()
            is_blocked = resp.status_code == 403 or any(
                m in err_low for m in ("blocks automated access", "captcha", "forbidden", "anti-bot", "access denied")
            )
            return {
                "ok": False,
                "blocked": is_blocked,
                "error": err_msg or f"Venice Scrape HTTP {resp.status_code}",
                "source": "venice_scrape",
            }
        data = resp.json() if resp.content else {}
        md_body = str(data.get("content") or "").strip()
        if not md_body:
            return {"ok": False, "blocked": False, "error": "Empty Venice Scrape response", "source": "venice_scrape"}

        title = ""
        m_h1 = re.search(r"^\s*#\s+(.+)$", md_body, flags=re.M)
        if m_h1:
            title = m_h1.group(1).strip()[:180]

        imgs, media_files = _extract_markdown_media(md_body, url, include_images, clean_fn, img_ok_fn)
        trimmed = md_body[:max_chars]
        if len(md_body) > max_chars:
            trimmed += "\n...[truncated]..."

        return {
            "ok": True,
            "url": url,
            "title": title,
            "content": trimmed,
            "images": imgs,
            "media_files": media_files,
            "source": "venice_scrape",
        }
    except Exception as exc:
        return {"ok": False, "blocked": False, "error": str(exc)[:180], "source": "venice_scrape"}


def _search_bing_images(query, limit=6, clean_url_fn=None, is_img_fn=None):
    clean_fn = clean_url_fn or _default_clean_url
    img_ok_fn = is_img_fn or _default_is_img_url
    session = get_http_session()
    if session is None or not query:
        return []
    url = f"https://www.bing.com/images/search?q={quote_plus(query)}&form=HDRSC2&first=1"
    try:
        resp = session.get(url, timeout=10)
        blocked, _ = detect_antibot_gate(resp.status_code, resp.headers, resp.text[:8000])
        if blocked or resp.status_code >= 400:
            return []
        raw = resp.text or ""
        out = []
        seen = set()
        # Bing embeds JSON metadata inside m="{&quot;murl&quot;:...}"
        for m_attr in re.findall(r'\bm="([^"]{20,3000})"', raw):
            try:
                meta = json.loads(html.unescape(m_attr))
            except Exception:
                continue
            murl = clean_fn(meta.get("murl") or "")
            if not murl or murl in seen or not img_ok_fn(murl):
                continue
            seen.add(murl)
            out.append({
                "image_url": murl,
                "source_url": clean_fn(meta.get("purl") or url),
                "title": str(meta.get("t") or "")[:120],
                "provider": "bing",
            })
            if len(out) >= limit:
                break
        # Fallback if Bing changed m="" format
        if not out:
            for src in re.findall(r'<img[^>]+class="mimg"[^>]+(?:src|data-src)="([^"]+)"', raw, flags=re.I):
                u = clean_fn(src)
                if u and u not in seen and img_ok_fn(u):
                    seen.add(u)
                    out.append({"image_url": u, "source_url": url, "title": "", "provider": "bing"})
                    if len(out) >= limit:
                        break
        return out
    except Exception:
        return []


def _search_openverse_images(query, limit=6, clean_url_fn=None, is_img_fn=None):
    clean_fn = clean_url_fn or _default_clean_url
    img_ok_fn = is_img_fn or _default_is_img_url
    session = get_http_session()
    if session is None or not query:
        return []
    api_url = (
        "https://api.openverse.org/v1/images/"
        f"?q={quote_plus(query)}&page_size={max(4, min(20, int(limit) * 2))}"
    )
    try:
        resp = session.get(api_url, headers={"Accept": "application/json"}, timeout=10)
        if resp.status_code != 200:
            return []
        data = resp.json()
        out = []
        seen = set()
        for item in (data.get("results") or []):
            img_u = clean_fn(item.get("url") or item.get("thumbnail") or "")
            if not img_u or img_u in seen or not img_ok_fn(img_u):
                continue
            seen.add(img_u)
            out.append({
                "image_url": img_u,
                "source_url": clean_fn(item.get("foreign_landing_url") or img_u),
                "title": str(item.get("title") or "")[:120],
                "provider": "openverse",
            })
            if len(out) >= limit:
                break
        return out
    except Exception:
        return []


def _search_wikipedia_pageimages(query, limit=6, clean_url_fn=None, is_img_fn=None):
    clean_fn = clean_url_fn or _default_clean_url
    img_ok_fn = is_img_fn or _default_is_img_url
    session = get_http_session()
    if session is None or not query:
        return []
    out = []
    seen = set()
    for lang in ("en", "tr"):
        if len(out) >= limit:
            break
        api_url = (
            f"https://{lang}.wikipedia.org/w/api.php"
            f"?action=query&generator=search&gsrsearch={quote_plus(query)}"
            f"&gsrlimit={max(4, min(10, int(limit)))}&prop=pageimages|info"
            "&inprop=url&piprop=original|thumbnail&pithumbsize=1200&format=json"
        )
        try:
            resp = session.get(api_url, headers={"Accept": "application/json"}, timeout=8)
            if resp.status_code != 200:
                continue
            pages = (resp.json().get("query") or {}).get("pages") or {}
            for page in sorted(pages.values(), key=lambda p: p.get("index", 999)):
                orig = page.get("original") or {}
                thumb = page.get("thumbnail") or {}
                img_u = clean_fn(thumb.get("source") or orig.get("source") or "")
                if not img_u or img_u in seen or not img_ok_fn(img_u):
                    continue
                seen.add(img_u)
                out.append({
                    "image_url": img_u,
                    "source_url": clean_fn(page.get("fullurl") or f"https://{lang}.wikipedia.org"),
                    "title": str(page.get("title") or "")[:120],
                    "provider": f"wikipedia-{lang}",
                })
                if len(out) >= limit:
                    break
        except Exception:
            continue
    return out


def _search_flickr_images(query, limit=6, clean_url_fn=None, is_img_fn=None):
    clean_fn = clean_url_fn or _default_clean_url
    img_ok_fn = is_img_fn or _default_is_img_url
    session = get_http_session()
    if session is None or not query:
        return []
    tags = ",".join(t for t in re.split(r"[\s,]+", query.strip()) if t)
    if not tags:
        return []
    api_url = (
        "https://api.flickr.com/services/feeds/photos_public.gne"
        f"?format=json&nojsoncallback=1&tags={quote_plus(tags)}"
    )
    try:
        resp = session.get(api_url, headers={"Accept": "application/json"}, timeout=10)
        if resp.status_code != 200:
            return []
        data = resp.json()
        out = []
        seen = set()
        for item in (data.get("items") or []):
            media = item.get("media") if isinstance(item.get("media"), dict) else {}
            m_url = str(media.get("m") or "").strip()
            if not m_url:
                continue
            hi_url = re.sub(r"_m(\.[a-z0-9]+)$", r"_b\1", m_url, flags=re.I)
            img_u = clean_fn(hi_url)
            if not img_u or img_u in seen or not img_ok_fn(img_u):
                continue
            seen.add(img_u)
            out.append({
                "image_url": img_u,
                "url": img_u,
                "source_url": clean_fn(item.get("link") or img_u),
                "title": str(item.get("title") or "")[:120],
                "provider": "flickr",
            })
            if len(out) >= limit:
                break
        return out
    except Exception:
        return []


def free_search_images(
    query,
    limit=8,
    clean_url_fn=None,
    is_img_fn=None,
    safe_url_fn=None,
    wikimedia_fn=None,
    venice_api_key="",
):
    """
    Search multiple free, public image engines concurrently and merge deduplicated results.
    """
    if not query:
        return []
    clean_fn = clean_url_fn or _default_clean_url
    img_ok_fn = is_img_fn or _default_is_img_url
    per_source = max(4, min(10, int(limit or 8)))

    tasks = {
        "bing": lambda: _search_bing_images(query, per_source, clean_fn, img_ok_fn),
        "flickr": lambda: _search_flickr_images(query, per_source, clean_fn, img_ok_fn),
        "wikipedia": lambda: _search_wikipedia_pageimages(query, per_source, clean_fn, img_ok_fn),
        "openverse": lambda: _search_openverse_images(query, per_source, clean_fn, img_ok_fn),
    }
    if wikimedia_fn is not None:
        tasks["wikimedia"] = lambda: wikimedia_fn(query, limit=per_source)

    results_by_provider = {}
    pool = ThreadPoolExecutor(max_workers=len(tasks))
    try:
        future_map = {pool.submit(fn): name for name, fn in tasks.items()}
        try:
            for fut in as_completed(future_map, timeout=12):
                name = future_map[fut]
                try:
                    results_by_provider[name] = fut.result() or []
                except Exception:
                    results_by_provider[name] = []
        except Exception:
            pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    merged = []
    seen = set()
    # Priority order prioritizes broad web photos (Bing + Flickr) + encyclopedic shots + Wikimedia/Openverse
    for prov in ("bing", "flickr", "wikipedia", "wikimedia", "openverse"):
        for item in results_by_provider.get(prov, []):
            iu = clean_fn(item.get("image_url") or item.get("url") or "")
            if not iu or iu in seen or not img_ok_fn(iu):
                continue
            if safe_url_fn and not safe_url_fn(iu):
                continue
            seen.add(iu)
            merged.append({
                "image_url": iu,
                "url": iu,
                "source_url": clean_fn(item.get("source_url") or ""),
                "title": str(item.get("title") or "")[:140],
                "provider": item.get("provider") or prov,
            })
            if len(merged) >= limit:
                return merged
    return merged


def _search_ddg_html(query, max_results=6, clean_url_fn=None, strip_html_fn=None):
    clean_fn = clean_url_fn or _default_clean_url
    strip_fn = strip_html_fn or _default_strip_html
    session = get_http_session()
    if session is None or not query:
        return []
    url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
    try:
        resp = session.get(url, timeout=10)
        blocked, _ = detect_antibot_gate(resp.status_code, resp.headers, resp.text[:8000])
        if blocked or resp.status_code >= 400:
            return []
        raw = resp.text or ""
        out = []
        blocks = re.findall(
            r'<div[^>]+class="[^"]*result__body[^"]*"[^>]*>(.*?)</div>\s*</div>',
            raw,
            flags=re.I | re.S,
        )
        if not blocks:
            # Simpler link + snippet pairing
            anchors = re.findall(
                r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
                raw,
                flags=re.I | re.S,
            )
            snippets = re.findall(
                r'<a[^>]+class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>',
                raw,
                flags=re.I | re.S,
            )
            for idx, (href, title_raw) in enumerate(anchors):
                actual = href
                m_uddg = re.search(r"[?&]uddg=([^&]+)", actual)
                if m_uddg:
                    actual = unquote(m_uddg.group(1))
                actual = clean_fn(actual)
                if not actual or "duckduckgo.com/y.js" in actual or not actual.startswith(("http://", "https://")):
                    continue
                snip = strip_fn(snippets[idx]) if idx < len(snippets) else ""
                out.append({
                    "title": strip_fn(title_raw)[:180],
                    "url": actual,
                    "snippet": snip[:400],
                    "provider": "duckduckgo",
                })
                if len(out) >= max_results:
                    break
            return out

        for blk in blocks:
            m_a = re.search(
                r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
                blk,
                flags=re.I | re.S,
            )
            if not m_a:
                continue
            actual = m_a.group(1)
            m_uddg = re.search(r"[?&]uddg=([^&]+)", actual)
            if m_uddg:
                actual = unquote(m_uddg.group(1))
            actual = clean_fn(actual)
            if not actual or "duckduckgo.com/y.js" in actual or not actual.startswith(("http://", "https://")):
                continue
            m_s = re.search(r'class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</(?:a|div|span)>', blk, flags=re.I | re.S)
            out.append({
                "title": strip_fn(m_a.group(2))[:180],
                "url": actual,
                "snippet": strip_fn(m_s.group(1))[:400] if m_s else "",
                "provider": "duckduckgo",
            })
            if len(out) >= max_results:
                break
        return out
    except Exception:
        return []


def _search_jina_web(query, max_results=6, clean_url_fn=None):
    clean_fn = clean_url_fn or _default_clean_url
    session = get_http_session()
    if session is None or not query:
        return []
    url = f"https://s.jina.ai/?q={quote_plus(query)}"
    try:
        resp = session.get(
            url,
            headers={"Accept": "application/json", "User-Agent": BROWSER_HEADERS["User-Agent"]},
            timeout=12,
        )
        if resp.status_code != 200:
            return []
        out = []
        ct = (resp.headers.get("content-type") or "").lower()
        if "json" in ct:
            data = resp.json()
            for item in (data.get("data") or []):
                u = clean_fn(item.get("url") or "")
                if not u.startswith(("http://", "https://")):
                    continue
                out.append({
                    "title": str(item.get("title") or "")[:180],
                    "url": u,
                    "snippet": str(item.get("description") or item.get("content") or "")[:400],
                    "provider": "jina_search",
                })
                if len(out) >= max_results:
                    break
        else:
            # Parse text blocks `[idx] Title: ...\n[idx] URL Source: ...\n[idx] Description: ...`
            blocks = re.split(r"\n(?=\[\d+\]\s+Title:)", resp.text or "")
            for blk in blocks:
                mt = re.search(r"Title:\s*(.+)", blk)
                mu = re.search(r"URL Source:\s*(https?://\S+)", blk)
                md = re.search(r"Description:\s*(.+)", blk)
                if not mu:
                    continue
                out.append({
                    "title": (mt.group(1).strip() if mt else "")[:180],
                    "url": clean_fn(mu.group(1)),
                    "snippet": (md.group(1).strip() if md else "")[:400],
                    "provider": "jina_search",
                })
                if len(out) >= max_results:
                    break
        return out
    except Exception:
        return []


def _search_wikipedia_web(query, max_results=4, clean_url_fn=None, strip_html_fn=None):
    clean_fn = clean_url_fn or _default_clean_url
    strip_fn = strip_html_fn or _default_strip_html
    session = get_http_session()
    if session is None or not query:
        return []
    out = []
    for lang in ("en", "tr"):
        if len(out) >= max_results:
            break
        api_url = (
            f"https://{lang}.wikipedia.org/w/api.php"
            f"?action=query&list=search&srsearch={quote_plus(query)}"
            f"&srlimit={min(4, max_results)}&format=json"
        )
        try:
            resp = session.get(api_url, headers={"Accept": "application/json"}, timeout=8)
            if resp.status_code != 200:
                continue
            for item in ((resp.json().get("query") or {}).get("search") or []):
                title = item.get("title") or ""
                if not title:
                    continue
                slug = quote_plus(title.replace(" ", "_"))
                out.append({
                    "title": f"{title} - Wikipedia ({lang.upper()})",
                    "url": clean_fn(f"https://{lang}.wikipedia.org/wiki/{slug}"),
                    "snippet": strip_fn(item.get("snippet") or "")[:360],
                    "provider": f"wikipedia-{lang}",
                })
                if len(out) >= max_results:
                    break
        except Exception:
            continue
    return out


def _search_bing_rss(query, max_results=6, clean_url_fn=None, strip_html_fn=None):
    clean_fn = clean_url_fn or _default_clean_url
    strip_fn = strip_html_fn or _default_strip_html
    session = get_http_session()
    if session is None or not query:
        return []
    url = f"https://www.bing.com/search?q={quote_plus(query)}&format=rss"
    try:
        resp = session.get(url, timeout=10)
        if resp.status_code >= 400:
            return []
        raw = resp.text or ""
        if "<item>" not in raw:
            return []
        out = []
        seen = set()
        for blk in re.findall(r"<item>(.*?)</item>", raw, flags=re.I | re.S):
            mt = re.search(r"<title>(.*?)</title>", blk, flags=re.I | re.S)
            ml = re.search(r"<link>(.*?)</link>", blk, flags=re.I | re.S)
            md = re.search(r"<description>(.*?)</description>", blk, flags=re.I | re.S)
            if not ml:
                continue
            link_raw = re.sub(r"^<!\[CDATA\[(.*?)\]\]>$", r"\1", ml.group(1).strip(), flags=re.S)
            u = clean_fn(link_raw)
            if not u or u in seen or not u.startswith(("http://", "https://")):
                continue
            seen.add(u)
            t_raw = re.sub(r"^<!\[CDATA\[(.*?)\]\]>$", r"\1", (mt.group(1).strip() if mt else ""), flags=re.S)
            d_raw = re.sub(r"^<!\[CDATA\[(.*?)\]\]>$", r"\1", (md.group(1).strip() if md else ""), flags=re.S)
            out.append({
                "title": strip_fn(t_raw)[:180],
                "url": u,
                "snippet": strip_fn(d_raw)[:400],
                "provider": "bing_rss",
            })
            if len(out) >= max_results:
                break
        return out
    except Exception:
        return []


def free_search_web(
    query,
    max_results=6,
    clean_url_fn=None,
    strip_html_fn=None,
    safe_url_fn=None,
    yandex_fallback_fn=None,
    venice_api_key="",
):
    """
    Search multiple web search engines concurrently (official Venice Augment Search when key present,
    Bing RSS, DuckDuckGo HTML, Yandex, Wikipedia) and merge deduplicated results.
    """
    if not query:
        return []
    clean_fn = clean_url_fn or _default_clean_url
    strip_fn = strip_html_fn or _default_strip_html

    tasks = {
        "bing_rss": lambda: _search_bing_rss(query, max_results, clean_fn, strip_fn),
        "duckduckgo": lambda: _search_ddg_html(query, max_results, clean_fn, strip_fn),
        "wikipedia": lambda: _search_wikipedia_web(query, min(3, max_results), clean_fn, strip_fn),
    }
    v_key = str(venice_api_key or "").strip()
    if v_key:
        tasks["venice"] = lambda: venice_search_web(
            query,
            v_key,
            limit=max(max_results, 8),
            clean_url_fn=clean_fn,
            strip_html_fn=strip_fn,
            safe_url_fn=safe_url_fn,
        )
    if yandex_fallback_fn is not None:
        tasks["yandex"] = lambda: yandex_fallback_fn(query, max_results=max_results)

    results_by_provider = {}
    pool = ThreadPoolExecutor(max_workers=len(tasks))
    try:
        future_map = {pool.submit(fn): name for name, fn in tasks.items()}
        try:
            for fut in as_completed(future_map, timeout=14):
                name = future_map[fut]
                try:
                    results_by_provider[name] = fut.result() or []
                except Exception:
                    results_by_provider[name] = []
        except Exception:
            pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    merged = []
    seen_urls = set()
    for prov in ("venice", "bing_rss", "duckduckgo", "yandex", "wikipedia"):
        for item in results_by_provider.get(prov, []):
            u = clean_fn(item.get("url") or "")
            if not u or u in seen_urls:
                continue
            if safe_url_fn and not safe_url_fn(u):
                continue
            seen_urls.add(u)
            merged.append({
                "title": str(item.get("title") or "")[:180],
                "url": u,
                "snippet": str(item.get("snippet") or "")[:400],
                "provider": item.get("provider") or prov,
            })
            if len(merged) >= max_results:
                return merged
    return merged
