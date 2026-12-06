import os
import re
import json
import uuid
from urllib.parse import urlparse, unquote

MAX_FILES = 150
MAX_FILE_BYTES = 450 * 1024
MAX_TOTAL_BYTES = 4 * 1024 * 1024


def sanitize_project_name(name):
    raw = str(name or "").strip().replace("\\", "/")
    raw = raw.split("/")[-1].strip()
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", raw).strip(".-")
    if not cleaned or cleaned in (".", ".."):
        return "default"
    return cleaned[:60]


def sanitize_rel_path(path):
    raw = str(path or "").strip().strip('"').strip("'").replace("\\", "/")
    if not raw or any(ord(c) < 32 for c in raw):
        return ""
    while raw.startswith("./"):
        raw = raw[2:]
    raw = raw.lstrip("/")
    if not raw or len(raw) > 240:
        return ""
    parts = []
    for seg in raw.split("/"):
        if not seg or seg in (".", ".."):
            return ""
        parts.append(seg)
    return "/".join(parts)


def init_local_fs_state(project_name=None, project_list=None, files_dict=None):
    cur_proj = sanitize_project_name(project_name or "default")
    projects = []
    seen_p = set()
    for p in ([cur_proj] + (project_list if isinstance(project_list, list) else [])):
        sp = sanitize_project_name(p)
        if sp and sp not in seen_p:
            seen_p.add(sp)
            projects.append(sp)

    norm_files = {}
    dirs = set()
    total_bytes = 0
    if isinstance(files_dict, dict):
        for k, v in list(files_dict.items())[:MAX_FILES]:
            rel = sanitize_rel_path(k)
            if not rel:
                continue
            txt = v if isinstance(v, str) else str(v if v is not None else "")
            b_len = len(txt.encode("utf-8", errors="ignore"))
            if b_len > MAX_FILE_BYTES or total_bytes + b_len > MAX_TOTAL_BYTES:
                continue
            total_bytes += b_len
            norm_files[rel] = txt
            parent = os.path.dirname(rel)
            while parent:
                dirs.add(parent)
                parent = os.path.dirname(parent)

    return {
        "project": cur_proj,
        "projects": projects,
        "files": norm_files,
        "dirs": dirs,
        "ops": [],
        "relay_files": [],
    }


def build_local_app_mode_prompt(local_fs_state, active_file=""):
    st = local_fs_state if isinstance(local_fs_state, dict) else init_local_fs_state()
    cur_proj = st.get("project") or "default"
    projects = st.get("projects") or [cur_proj]
    files = st.get("files") or {}

    tree_lines = []
    for fpath in sorted(files.keys())[:MAX_FILES]:
        content = files[fpath] or ""
        n_lines = max(1, len(content.splitlines())) if content else 0
        kb = round(len(content.encode("utf-8", errors="ignore")) / 1024.0, 1)
        act = " (ACTIVE)" if fpath == active_file else ""
        tree_lines.append(f"  - {fpath}{act} ({n_lines} lines, {kb} KB)")

    tree_block = "\n".join(tree_lines) if tree_lines else "  (empty project folder)"
    proj_list_str = ", ".join(projects[:20])

    return (
        "\n\n[APP MODE ACTIVE — LOCAL DEVICE FOLDER, CTRL+F CODE ANALYSIS & EPHEMERAL RAM MEDIA RELAY]\n"
        "You are operating in App Mode connected directly to the user's on-device AethelStudio folder (`projects/` & `saved_media/`). "
        "Code files live on the USER'S DEVICE (zero permanent code/media storage on server when relaying).\n"
        f"- Active Local Project Folder: `{cur_proj}`\n"
        f"- Available Project Folders: [{proj_list_str}]\n"
        f"- Compact File Index in `{cur_proj}` ({len(files)} file(s)):\n{tree_block}\n"
        "LOCAL DEVICE WORKSPACE TOOLS (emit exact literal tags without markdown backticks when exploring, editing, or fetching):\n"
        "- Create/Switch Project Folder or Subfolder: `[FS_MKDIR: project:my-app]` or `[FS_MKDIR: src/components]`\n"
        "- List Directory Tree: `[FS_LIST: optional/subdir]`\n"
        "- Ctrl+F Keyword / Symbol Hunt Across All Files: `[FS_SEARCH: keyword | optional_path_or_ext]` (supports `regex:pattern | .js`)\n"
        "- Read File Slice With Line Numbers (1-based): `[FS_READ: path/to/file | start-end]` (e.g. `[FS_READ: src/app.js | 1-120]`)\n"
        "- Create or Write File Into Device Folder:\n"
        "  [FS_WRITE: path/to/file]\n"
        "  ...full file code...\n"
        "  [/FS_WRITE]\n"
        "- Line-Based Patch Edit (NEVER rewrite huge files blindly — search + read first, then patch exact line ranges!):\n"
        "  [FS_PATCH: path/to/file]\n"
        "  REPLACE 14-18\n"
        "  new line 1\n"
        "  END\n"
        "  INSERT_AFTER 25\n"
        "  inserted line\n"
        "  END\n"
        "  DELETE 30-32\n"
        "  END\n"
        "  [/FS_PATCH]\n"
        "- Delete File: `[FS_DELETE: path/to/file]`\n"
        "- Relay Video / PDF / Audio / File Directly to Device RAM (ZERO Server Storage): `[FETCH_MEDIA: https://exact-url | Short Title or Filename]`\n"
        "  (Use `[FETCH_MEDIA: ...]` instead of `[ATTACH_IMAGE]` for videos, PDFs, audio, ZIPs, or general documents; the server proxies straight into device RAM with an unsaved-RAM warning + 'Save to Private Folder' button.)\n"
        "MULTI-FILE CODING & FULL ANALYSIS RULE:\n"
        "1. When creating a new multi-file app/project, optionally create a dedicated project folder `[FS_MKDIR: project:app-name]` first (or use current project) and write clean structured files using `[FS_WRITE: ...]`.\n"
        "2. Before editing existing project files, ALWAYS hunt symbols/keywords with `[FS_SEARCH: ...]` and inspect exact lines with `[FS_READ: path | start-end]`, then apply surgical line edits with `[FS_PATCH: path]...[/FS_PATCH]` instead of rewriting everything.\n"
        "3. Never claim a file was written, patched, searched, or relayed to RAM unless you emitted the actual tag and received confirmation."
    )


def apply_line_patch_text(original_text, patch_body):
    lines = (original_text or "").splitlines()
    patch_lines = (patch_body or "").splitlines()
    ops = []
    i = 0
    n = len(patch_lines)
    while i < n:
        hdr = patch_lines[i].strip()
        m = re.match(r"^REPLACE\s+(\d+)(?:\s*-\s*(\d+))?$", hdr, re.IGNORECASE)
        if m:
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else start
            body = []
            i += 1
            while i < n and patch_lines[i].strip().upper() != "END":
                body.append(patch_lines[i])
                i += 1
            ops.append({"type": "replace", "start": start, "end": end, "body": body})
            if i < n and patch_lines[i].strip().upper() == "END":
                i += 1
            continue

        m = re.match(r"^INSERT_AFTER\s+(\d+)$", hdr, re.IGNORECASE)
        if m:
            line_no = int(m.group(1))
            body = []
            i += 1
            while i < n and patch_lines[i].strip().upper() != "END":
                body.append(patch_lines[i])
                i += 1
            ops.append({"type": "insert", "start": line_no, "end": line_no, "body": body})
            if i < n and patch_lines[i].strip().upper() == "END":
                i += 1
            continue

        m = re.match(r"^DELETE\s+(\d+)(?:\s*-\s*(\d+))?$", hdr, re.IGNORECASE)
        if m:
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else start
            ops.append({"type": "delete", "start": start, "end": end, "body": []})
            i += 1
            if i < n and patch_lines[i].strip().upper() == "END":
                i += 1
            continue

        i += 1

    if not ops:
        return original_text, 0, "No valid REPLACE / INSERT_AFTER / DELETE commands found in patch block."

    for op in ops:
        if op["start"] < 1 and not (op["type"] == "insert" and op["start"] == 0):
            return original_text, 0, f"Invalid 1-based line number: {op['start']}"
        if op["end"] < op["start"]:
            return original_text, 0, f"Invalid line range {op['start']}-{op['end']}"

    # Sort descending by start line (inserts on same line after replace/delete sort higher first)
    ops.sort(key=lambda o: (o["start"], 1 if o["type"] == "insert" else 0), reverse=True)
    for op in ops:
        if op["type"] == "replace":
            idx_s = max(0, op["start"] - 1)
            del_cnt = max(0, op["end"] - op["start"] + 1)
            lines[idx_s:idx_s + del_cnt] = op["body"]
        elif op["type"] == "insert":
            idx_a = min(len(lines), max(0, op["start"]))
            lines[idx_a:idx_a] = op["body"]
        elif op["type"] == "delete":
            idx_s = max(0, op["start"] - 1)
            del_cnt = max(0, op["end"] - op["start"] + 1)
            del lines[idx_s:idx_s + del_cnt]

    return "\n".join(lines), len(ops), None


_BLOCK_WRITE_RE = re.compile(
    r"`?\[{1,2}\s*FS_WRITE\s*:\s*([^\]]+?)\s*\]{1,2}`?\s*\n?([\s\S]*?)`?\[{1,2}\s*/FS_WRITE\s*\]{1,2}`?",
    re.IGNORECASE,
)
_BLOCK_PATCH_RE = re.compile(
    r"`?\[{1,2}\s*FS_PATCH\s*:\s*([^\]]+?)\s*\]{1,2}`?\s*\n?([\s\S]*?)`?\[{1,2}\s*/FS_PATCH\s*\]{1,2}`?",
    re.IGNORECASE,
)


def _strip_optional_code_fence(txt):
    s = str(txt or "")
    m = re.match(r"^\s*```[^\n]*\n([\s\S]*?)\n```\s*$", s)
    if m:
        return m.group(1)
    return s.strip("\r\n")


def _iter_inline_tag_matches(text, tag_names):
    if not text:
        return
    names_re = "|".join(re.escape(t) for t in tag_names)
    pat = re.compile(rf"`?(\[{{1,2}})\s*({names_re})\s*:", re.IGNORECASE)
    pos = 0
    n = len(text)
    while pos < n:
        m = pat.search(text, pos)
        if not m:
            break
        start_idx = m.start()
        open_count = len(m.group(1))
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
                        if open_count == 2 and i + 1 < n and text[i + 1] == "]":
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


def extract_local_fs_and_relay_tags(reply):
    res = {
        "fs_mkdirs": [],
        "fs_lists": [],
        "fs_searches": [],
        "fs_reads": [],
        "fs_writes": [],
        "fs_patches": [],
        "fs_deletes": [],
        "fetch_medias": [],
    }
    if not reply:
        return res

    cleaned = reply
    for m in _BLOCK_WRITE_RE.finditer(reply):
        p = (m.group(1) or "").strip()
        body = _strip_optional_code_fence(m.group(2) or "")
        if p:
            res["fs_writes"].append((p, body))
    cleaned = _BLOCK_WRITE_RE.sub("", cleaned)

    for m in _BLOCK_PATCH_RE.finditer(cleaned):
        p = (m.group(1) or "").strip()
        body = _strip_optional_code_fence(m.group(2) or "")
        if p:
            res["fs_patches"].append((p, body))
    cleaned = _BLOCK_PATCH_RE.sub("", cleaned)

    tag_list = (
        "FS_MKDIR", "FS_LIST", "FS_SEARCH", "FS_READ", "FS_DELETE",
        "FETCH_MEDIA", "DOWNLOAD_FILE", "RELAY_MEDIA", "ATTACH_VIDEO", "ATTACH_FILE"
    )
    for _, tag_up, inner in _iter_inline_tag_matches(cleaned, tag_list):
        if tag_up == "FS_MKDIR":
            if inner:
                res["fs_mkdirs"].append(inner)
        elif tag_up == "FS_LIST":
            res["fs_lists"].append(inner)
        elif tag_up == "FS_SEARCH":
            if inner:
                res["fs_searches"].append(inner)
        elif tag_up == "FS_READ":
            if inner:
                res["fs_reads"].append(inner)
        elif tag_up == "FS_DELETE":
            if inner:
                res["fs_deletes"].append(inner)
        elif tag_up in ("FETCH_MEDIA", "DOWNLOAD_FILE", "RELAY_MEDIA", "ATTACH_VIDEO", "ATTACH_FILE"):
            url_val = ""
            title_val = ""
            if inner.startswith("{"):
                try:
                    pl = json.loads(inner)
                    if isinstance(pl, dict):
                        url_val = str(pl.get("url") or pl.get("href") or pl.get("src") or "").strip()
                        title_val = str(pl.get("title") or pl.get("caption") or pl.get("filename") or "").strip()
                except Exception:
                    pass
            if not url_val:
                parts = inner.split("|", 1)
                url_val = parts[0].strip().strip('"').strip("'")
                title_val = parts[1].strip().strip('"').strip("'") if len(parts) > 1 else ""
            if url_val.lower().startswith(("http://", "https://")):
                res["fetch_medias"].append((url_val, title_val))

    return res


def has_any_local_fs_tags(parsed):
    if not isinstance(parsed, dict):
        return False
    return any(bool(parsed.get(k)) for k in (
        "fs_mkdirs", "fs_lists", "fs_searches", "fs_reads",
        "fs_writes", "fs_patches", "fs_deletes", "fetch_medias"
    ))


def has_fs_code_tags(parsed):
    if not isinstance(parsed, dict):
        return False
    return any(bool(parsed.get(k)) for k in (
        "fs_mkdirs", "fs_lists", "fs_searches", "fs_reads",
        "fs_writes", "fs_patches", "fs_deletes"
    ))


def strip_local_fs_and_relay_tags(text):
    if not text:
        return ""
    out = str(text)
    out = _BLOCK_WRITE_RE.sub("", out)
    out = _BLOCK_PATCH_RE.sub("", out)
    tag_list = (
        "FS_MKDIR", "FS_LIST", "FS_SEARCH", "FS_READ", "FS_DELETE",
        "FETCH_MEDIA", "DOWNLOAD_FILE", "RELAY_MEDIA", "ATTACH_VIDEO", "ATTACH_FILE"
    )
    for full_tag, _, _ in list(_iter_inline_tag_matches(out, tag_list)):
        out = out.replace(full_tag, "")
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def execute_local_fs_tools(local_fs_state, parsed):
    st = local_fs_state if isinstance(local_fs_state, dict) else init_local_fs_state()
    files = st.setdefault("files", {})
    dirs = st.setdefault("dirs", set())
    projects = st.setdefault("projects", [st.get("project") or "default"])
    obs_texts = []
    new_ops = []
    had_failures = False

    def _cur_proj():
        return st.get("project") or "default"

    # 1. FS_MKDIR (create/switch project or subdir)
    for raw_mk in (parsed.get("fs_mkdirs") or [])[:5]:
        arg = str(raw_mk or "").strip().strip('"').strip("'")
        if arg.lower().startswith("project:"):
            pname = sanitize_project_name(arg.split(":", 1)[1])
            if pname != _cur_proj():
                st["project"] = pname
                files.clear()
                dirs.clear()
            if pname not in projects:
                projects.append(pname)
            op = {"op": "switch_project", "project": pname}
            st.setdefault("ops", []).append(op)
            new_ops.append(op)
            obs_texts.append(f"[FS_MKDIR project:{pname}]: Active device project folder set to `{pname}`.")
        else:
            rel_dir = sanitize_rel_path(arg)
            if not rel_dir:
                had_failures = True
                obs_texts.append(f"[FS_MKDIR '{arg}' FAILED]: Invalid directory path.")
                continue
            dirs.add(rel_dir)
            op = {"op": "mkdir", "project": _cur_proj(), "path": rel_dir}
            st.setdefault("ops", []).append(op)
            new_ops.append(op)
            obs_texts.append(f"[FS_MKDIR '{rel_dir}']: Subdirectory ready in project `{_cur_proj()}`.")

    # 2. FS_WRITE
    for raw_p, content in (parsed.get("fs_writes") or [])[:15]:
        rel = sanitize_rel_path(raw_p)
        if not rel:
            had_failures = True
            obs_texts.append(f"[FS_WRITE '{raw_p}' FAILED]: Invalid relative path.")
            continue
        txt = content if isinstance(content, str) else str(content)
        b_len = len(txt.encode("utf-8", errors="ignore"))
        if b_len > MAX_FILE_BYTES:
            had_failures = True
            obs_texts.append(f"[FS_WRITE '{rel}' FAILED]: File exceeds {MAX_FILE_BYTES // 1024} KB limit.")
            continue
        files[rel] = txt
        parent = os.path.dirname(rel)
        while parent:
            dirs.add(parent)
            parent = os.path.dirname(parent)
        op = {"op": "write", "project": _cur_proj(), "path": rel, "content": txt}
        st.setdefault("ops", []).append(op)
        new_ops.append(op)
        n_lines = max(1, len(txt.splitlines())) if txt else 0
        obs_texts.append(f"[FS_WRITE '{rel}']: Saved to device project `{_cur_proj()}` ({n_lines} lines, {round(b_len/1024.0, 1)} KB).")

    # 3. FS_PATCH
    for raw_p, patch_body in (parsed.get("fs_patches") or [])[:15]:
        rel = sanitize_rel_path(raw_p)
        if not rel:
            had_failures = True
            obs_texts.append(f"[FS_PATCH '{raw_p}' FAILED]: Invalid relative path.")
            continue
        if rel not in files:
            had_failures = True
            obs_texts.append(f"[FS_PATCH '{rel}' FAILED]: File does not exist in `{_cur_proj()}`. Check [FS_LIST] or create with [FS_WRITE].")
            continue
        updated, cnt, err = apply_line_patch_text(files[rel], patch_body)
        if err:
            had_failures = True
            obs_texts.append(f"[FS_PATCH '{rel}' FAILED]: {err}")
            continue
        files[rel] = updated
        op = {"op": "write", "project": _cur_proj(), "path": rel, "content": updated}
        st.setdefault("ops", []).append(op)
        new_ops.append(op)
        n_lines = max(1, len(updated.splitlines())) if updated else 0
        obs_texts.append(f"[FS_PATCH '{rel}']: Applied {cnt} line patch op(s) -> now {n_lines} lines in device project `{_cur_proj()}`.")

    # 4. FS_DELETE
    for raw_p in (parsed.get("fs_deletes") or [])[:10]:
        rel = sanitize_rel_path(raw_p)
        if not rel or rel not in files:
            had_failures = True
            obs_texts.append(f"[FS_DELETE '{raw_p}' FAILED]: File not found.")
            continue
        del files[rel]
        op = {"op": "delete", "project": _cur_proj(), "path": rel}
        st.setdefault("ops", []).append(op)
        new_ops.append(op)
        obs_texts.append(f"[FS_DELETE '{rel}']: Deleted from device project `{_cur_proj()}`.")

    # 5. FS_LIST
    for raw_sub in (parsed.get("fs_lists") or [])[:5]:
        sub = sanitize_rel_path(raw_sub) if str(raw_sub or "").strip() else ""
        if str(raw_sub or "").strip() and not sub and ".." in str(raw_sub):
            had_failures = True
            obs_texts.append(f"[FS_LIST '{raw_sub}' FAILED]: Invalid path.")
            continue
        prefix = (sub.rstrip("/") + "/") if sub else ""
        matched = []
        for fpath in sorted(files.keys()):
            if not prefix or fpath.startswith(prefix) or fpath == sub:
                n_lines = max(1, len((files[fpath] or "").splitlines())) if files[fpath] else 0
                kb = round(len((files[fpath] or "").encode("utf-8", errors="ignore")) / 1024.0, 1)
                matched.append(f"  - {fpath} ({n_lines} lines, {kb} KB)")
        dir_hints = [f"  - {d}/" for d in sorted(dirs) if (not prefix or d.startswith(prefix))]
        listing = "\n".join(dir_hints + matched) if (dir_hints or matched) else "  (empty)"
        obs_texts.append(f"[FS_LIST '{sub or '/'}' in project '{_cur_proj()}']:\n{listing}")

    # 6. FS_SEARCH (Ctrl+F across project files)
    for raw_q in (parsed.get("fs_searches") or [])[:5]:
        parts = str(raw_q or "").split("|", 1)
        q_raw = parts[0].strip().strip('"').strip("'")
        flt = parts[1].strip().strip('"').strip("'") if len(parts) > 1 else ""
        if not q_raw:
            had_failures = True
            obs_texts.append("[FS_SEARCH FAILED]: Empty query.")
            continue
        is_regex = False
        pat_re = None
        if q_raw.lower().startswith("regex:"):
            is_regex = True
            try:
                pat_re = re.compile(q_raw[6:].strip(), re.IGNORECASE)
            except re.error as re_err:
                had_failures = True
                obs_texts.append(f"[FS_SEARCH '{q_raw}' FAILED]: Invalid regex: {re_err}")
                continue

        q_low = q_raw.lower()
        flt_low = flt.lower()
        hits = []
        total_hits = 0
        for fpath in sorted(files.keys()):
            if flt_low:
                if flt_low.startswith("."):
                    if not fpath.lower().endswith(flt_low):
                        continue
                elif flt_low not in fpath.lower():
                    continue
            for idx, ln in enumerate((files[fpath] or "").splitlines(), 1):
                matched_line = bool(pat_re.search(ln)) if is_regex else (q_low in ln.lower())
                if matched_line:
                    total_hits += 1
                    if len(hits) < 60:
                        hits.append(f"  {fpath}:{idx}: {ln[:220]}")
        if hits:
            more = f"\n  ... (+{total_hits - len(hits)} more matches)" if total_hits > len(hits) else ""
            obs_texts.append(f"[FS_SEARCH '{q_raw}'] ({total_hits} match(es)):\n" + "\n".join(hits) + more)
        else:
            obs_texts.append(f"[FS_SEARCH '{q_raw}']: 0 matches found across {len(files)} file(s).")

    # 7. FS_READ
    for raw_r in (parsed.get("fs_reads") or [])[:6]:
        parts = str(raw_r or "").split("|", 1)
        rel = sanitize_rel_path(parts[0])
        if not rel or rel not in files:
            had_failures = True
            obs_texts.append(f"[FS_READ '{parts[0].strip()}' FAILED]: File not found in `{_cur_proj()}`.")
            continue
        all_lines = (files[rel] or "").splitlines()
        total_ln = len(all_lines)
        start_ln, end_ln = 1, min(total_ln, 200)
        if len(parts) > 1 and parts[1].strip():
            rm = re.match(r"^(\d+)(?:\s*[-:,]\s*(\d+))?$", parts[1].strip())
            if rm:
                start_ln = max(1, int(rm.group(1)))
                req_end = int(rm.group(2)) if rm.group(2) else (start_ln + 199)
                end_ln = min(total_ln, max(start_ln, min(req_end, start_ln + 299)))
        if total_ln == 0:
            obs_texts.append(f"[FS_READ '{rel}' (0 lines)]:\n  (empty file)")
        else:
            start_ln = min(start_ln, total_ln)
            sliced = "\n".join(f"{i}: {all_lines[i - 1]}" for i in range(start_ln, end_ln + 1))
            obs_texts.append(f"[FS_READ '{rel}' lines {start_ln}-{end_ln} of {total_ln}]:\n{sliced}")

    return obs_texts, new_ops, had_failures


def extract_fenced_workspace_ops(reply, local_fs_state):
    if not reply or not isinstance(local_fs_state, dict):
        return []
    files = local_fs_state.setdefault("files", {})
    dirs = local_fs_state.setdefault("dirs", set())
    cur_proj = local_fs_state.get("project") or "default"
    new_ops = []

    for m in re.finditer(r"```([^\n]*)\n([\s\S]*?)```", reply):
        header = (m.group(1) or "").strip()
        code = m.group(2) or ""
        if ":" not in header:
            continue
        lang, raw_path = header.split(":", 1)
        lang_l = lang.strip().lower()
        rel = sanitize_rel_path(raw_path)
        if not rel or lang_l in ("vm",):
            continue
        if lang_l in ("patch", "diff"):
            if rel in files:
                updated, _, err = apply_line_patch_text(files[rel], code)
                if not err:
                    files[rel] = updated
                    op = {"op": "write", "project": cur_proj, "path": rel, "content": updated}
                    local_fs_state.setdefault("ops", []).append(op)
                    new_ops.append(op)
            continue

        b_len = len(code.encode("utf-8", errors="ignore"))
        if b_len <= MAX_FILE_BYTES:
            files[rel] = code
            parent = os.path.dirname(rel)
            while parent:
                dirs.add(parent)
                parent = os.path.dirname(parent)
            op = {"op": "write", "project": cur_proj, "path": rel, "content": code}
            local_fs_state.setdefault("ops", []).append(op)
            new_ops.append(op)

    return new_ops


def classify_media_kind(content_type="", url_or_name=""):
    ct = (content_type or "").lower()
    nm = (url_or_name or "").lower().split("?")[0]
    if "video/" in ct or nm.endswith((".mp4", ".webm", ".mov", ".m4v", ".mkv", ".avi")):
        return "video"
    if "application/pdf" in ct or nm.endswith(".pdf"):
        return "pdf"
    if "audio/" in ct or nm.endswith((".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac")):
        return "audio"
    if "image/" in ct or nm.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".svg")):
        return "image"
    return "file"


def _filename_from_cd_or_url(cd_header, final_url, suggested_title="", mime=""):
    fname = ""
    if cd_header:
        m_utf = re.search(r"filename\*\s*=\s*UTF-8''([^;\r\n]+)", cd_header, re.IGNORECASE)
        if m_utf:
            fname = unquote(m_utf.group(1)).strip()
        else:
            m_std = re.search(r'filename\s*=\s*"([^"]+)"|filename\s*=\s*([^;\r\n]+)', cd_header, re.IGNORECASE)
            if m_std:
                fname = (m_std.group(1) or m_std.group(2) or "").strip()
    if not fname:
        path_part = unquote(urlparse(final_url or "").path or "")
        fname = os.path.basename(path_part).strip()
    if not fname and suggested_title:
        base = re.sub(r"[^a-zA-Z0-9._-]+", "_", suggested_title.strip()).strip("_")[:50] or "media_file"
        ext_map = {
            "video/mp4": ".mp4", "video/webm": ".webm", "application/pdf": ".pdf",
            "audio/mpeg": ".mp3", "audio/wav": ".wav", "image/jpeg": ".jpg",
            "image/png": ".png", "image/webp": ".webp", "application/zip": ".zip",
        }
        fname = base + ext_map.get((mime or "").lower(), "")
    return (os.path.basename(fname) or "download_file")[:120]


def probe_remote_media_meta(url, suggested_title="", requests_mod=None, safe_url_fn=None, referer_fn=None):
    clean_url = str(url or "").strip()
    if not clean_url or (safe_url_fn and not safe_url_fn(clean_url)):
        return None, "Invalid or restricted media URL."
    if not requests_mod:
        return None, "HTTP client unavailable."

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    site_ref = referer_fn(clean_url) if referer_fn else ""
    hdrs = {"User-Agent": ua, "Accept": "*/*"}
    if site_ref:
        hdrs["Referer"] = site_ref

    resp = None
    last_err = "Could not reach remote media URL."
    try:
        try:
            resp = requests_mod.head(clean_url, headers=hdrs, allow_redirects=True, timeout=12)
        except Exception as e:
            last_err = str(e)
            resp = None

        need_get = (resp is None) or (resp.status_code in (401, 403, 405, 501)) or (resp.status_code >= 400)
        if need_get:
            attempts = [dict(hdrs, Range="bytes=0-1023")]
            if site_ref:
                attempts.append({"User-Agent": ua, "Accept": "*/*", "Range": "bytes=0-1023"})
            for g_hdrs in attempts:
                try:
                    if resp is not None and hasattr(resp, "close"):
                        resp.close()
                    r2 = requests_mod.get(clean_url, headers=g_hdrs, allow_redirects=True, stream=True, timeout=15)
                    resp = r2
                    if r2.status_code in (200, 206):
                        break
                    last_err = f"Remote URL returned HTTP {r2.status_code}."
                except Exception as e:
                    last_err = str(e)

        if resp is None or resp.status_code not in (200, 206):
            return None, last_err

        final_url = str(getattr(resp, "url", "") or clean_url)
        if safe_url_fn and not safe_url_fn(final_url):
            return None, "Redirect target blocked by URL security check."

        headers_map = getattr(resp, "headers", {}) or {}
        ctype = str(headers_map.get("Content-Type") or headers_map.get("content-type") or "").split(";")[0].strip().lower()
        cd_hdr = str(headers_map.get("Content-Disposition") or headers_map.get("content-disposition") or "")

        if ("text/html" in ctype or "application/xhtml" in ctype) and "attachment" not in cd_hdr.lower():
            return None, "URL returned an HTML webpage instead of a direct downloadable media/file."

        size_bytes = 0
        c_range = str(headers_map.get("Content-Range") or headers_map.get("content-range") or "")
        if "/" in c_range:
            tot_part = c_range.split("/")[-1].strip()
            if tot_part.isdigit():
                size_bytes = int(tot_part)
        if not size_bytes:
            cl = str(headers_map.get("Content-Length") or headers_map.get("content-length") or "")
            if cl.isdigit():
                size_bytes = int(cl)

        filename = _filename_from_cd_or_url(cd_hdr, final_url, suggested_title=suggested_title, mime=ctype)
        kind = classify_media_kind(ctype, filename or final_url)
        title_lbl = (str(suggested_title or "").strip() or filename or "Media File")[:80]
        return {
            "relay_id": "rly_" + uuid.uuid4().hex[:10],
            "url": final_url,
            "title": title_lbl,
            "filename": filename,
            "kind": kind,
            "mime": ctype or "application/octet-stream",
            "size_bytes": size_bytes,
            "ephemeral": True,
        }, None
    finally:
        if resp is not None and hasattr(resp, "close"):
            try:
                resp.close()
            except Exception:
                pass
