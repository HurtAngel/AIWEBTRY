import re
import uuid
from datetime import datetime

GROUP_COLOR_PALETTE = [
    "#a8c7fa",
    "#f472b6",
    "#fbbf24",
    "#34d399",
    "#c084fc",
    "#fb7185",
    "#38bdf8",
    "#a3e635",
]


def _pick_color(index):
    return GROUP_COLOR_PALETTE[index % len(GROUP_COLOR_PALETTE)]


def _normalize_location(name, fallback="Main Room"):
    clean = re.sub(r"\s+", " ", str(name or "").strip())[:60]
    return clean or fallback


def build_group_chat_object(
    user,
    title,
    group_scenario,
    chars,
    initial_location="Main Room",
    opening_message="",
):
    """
    Create a backward-compatible DB['chats'] entry for a Multi-Character Group RP.
    Solo character scenarios and solo first_message values are intentionally disabled/ignored.
    """
    chat_id = "grp_" + uuid.uuid4().hex[:8]
    loc = _normalize_location(initial_location, "Main Room")
    scenario_txt = str(group_scenario or "").strip()
    clean_title = str(title or "").strip()[:80]
    if not clean_title:
        names = [str(c.get("name") or "Character").strip() for c in chars]
        clean_title = ", ".join(names[:3]) + (f" +{len(names) - 3}" if len(names) > 3 else "")

    char_ids = []
    char_states = {}
    for idx, c in enumerate(chars):
        cid = c["id"]
        char_ids.append(cid)
        char_states[cid] = {
            "name": str(c.get("name") or "Character").strip(),
            "avatar": str(c.get("avatar") or "").strip(),
            "title": str(c.get("title") or "").strip(),
            "color": _pick_color(idx),
            "present": True,
            "location": loc,
            "model_id": "",
            "memory": "",
            "offscreen_turns": 0,
        }

    opening_txt = str(opening_message or "").strip()
    if not opening_txt:
        cast_names = ", ".join(char_states[cid]["name"] for cid in char_ids)
        short_sc = scenario_txt[:360] + ("..." if len(scenario_txt) > 360 else "")
        opening_txt = (
            f"*[{loc}] — {cast_names} are present.*\n"
            f"*{short_sc}*"
            if short_sc
            else f"*[{loc}] — {cast_names} are present.*"
        )

    first_msg = {
        "id": "msg_" + uuid.uuid4().hex[:8],
        "role": "assistant",
        "content": opening_txt,
        "swipes": [opening_txt],
        "active_swipe": 0,
        "location": loc,
        "visible_to": list(char_ids),
        "speakers": [],
        "is_scene_intro": True,
        "timestamp": datetime.now().strftime("%H:%M"),
    }

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return {
        "id": chat_id,
        "user": user["username"],
        "is_group": True,
        "character_id": char_ids[0],
        "character_name": clean_title,
        "character_avatar": char_states[char_ids[0]]["avatar"],
        "character_ids": char_ids,
        "title": clean_title,
        "group_scenario": scenario_txt,
        "disable_solo_scenarios": True,
        "user_location": loc,
        "locations": [loc],
        "character_states": char_states,
        "memory_summary": "",
        "messages": [first_msg],
        "updated_at": now_str,
    }


def get_present_ids_at_location(chat, location=None):
    target_loc = _normalize_location(location if location is not None else chat.get("user_location"), "Main Room")
    states = chat.get("character_states") or {}
    out = []
    for cid in (chat.get("character_ids") or []):
        st = states.get(cid)
        if not isinstance(st, dict):
            continue
        if st.get("present", True) and _normalize_location(st.get("location"), "Main Room") == target_loc:
            out.append(cid)
    return out


def parse_whisper_or_target(content, chat, explicit_whisper_to=None):
    """
    Parse explicit whisper_to ID or '/whisper Name message' / '/w Name message' prefix.
    Returns (clean_content, whisper_char_id_or_None).
    """
    raw = str(content or "").strip()
    char_ids = list(chat.get("character_ids") or [])
    states = chat.get("character_states") or {}

    if explicit_whisper_to and explicit_whisper_to in char_ids:
        return raw, explicit_whisper_to

    m = re.match(r"^\s*/(?:whisper|w)\s+([^\s:]+)(?:\s*:)?\s+([\s\S]+)$", raw, flags=re.IGNORECASE)
    if m:
        target_tok = m.group(1).strip().lower()
        body = m.group(2).strip()
        for cid in char_ids:
            st = states.get(cid) or {}
            nm = str(st.get("name") or "").strip().lower()
            if nm and (nm == target_tok or nm.split()[0] == target_tok or cid.lower() == target_tok):
                return body, cid
        # Try matching two-word names e.g. "/w Lady Mira hello"
        for cid in char_ids:
            st = states.get(cid) or {}
            nm = str(st.get("name") or "").strip().lower()
            if nm and raw.lower().startswith(f"/whisper {nm} "):
                return raw[len(f"/whisper {nm} "):].strip(), cid
            if nm and raw.lower().startswith(f"/w {nm} "):
                return raw[len(f"/w {nm} "):].strip(), cid

    return raw, None


def classify_responding_actors(
    chat,
    characters_by_id,
    content,
    whisper_to=None,
    target_char_ids=None,
    max_actors=4,
):
    """
    Determine which character IDs should be consulted this turn and which ones are REQUIRED to speak.
    Returns (actor_ids, required_ids_set).
    - Whisper target, explicit target_char_ids, sole present character, or explicitly mentioned characters -> REQUIRED.
    - Other present bystanders -> OPTIONAL (invited to output [PASS] if they have nothing natural to add).
    """
    present_here = [
        cid for cid in get_present_ids_at_location(chat)
        if cid in characters_by_id
    ]
    if not present_here:
        return [], set()

    if whisper_to:
        if whisper_to in present_here:
            return [whisper_to], {whisper_to}
        return [], set()

    if target_char_ids and isinstance(target_char_ids, list):
        picked = [cid for cid in target_char_ids if cid in present_here][:max_actors]
        if picked:
            return picked, set(picked)

    if len(present_here) == 1:
        return present_here, {present_here[0]}

    states = chat.get("character_states") or {}
    txt_low = str(content or "").lower()
    mentioned = []
    others = []
    for cid in present_here:
        nm = str((states.get(cid) or {}).get("name") or characters_by_id[cid].get("name") or "").strip()
        first_tok = nm.split()[0].lower() if nm else ""
        nm_low = nm.lower()
        is_hit = False
        if nm_low and (f"@{nm_low}" in txt_low or re.search(rf"\b{re.escape(nm_low)}\b", txt_low)):
            is_hit = True
        elif first_tok and len(first_tok) >= 2 and (f"@{first_tok}" in txt_low or re.search(rf"\b{re.escape(first_tok)}\b", txt_low)):
            is_hit = True
        if is_hit:
            mentioned.append(cid)
        else:
            others.append(cid)

    ordered = (mentioned + others)[:max_actors]
    required = set(cid for cid in mentioned if cid in ordered)
    return ordered, required


def select_responding_actors(
    chat,
    characters_by_id,
    content,
    whisper_to=None,
    target_char_ids=None,
    max_actors=4,
):
    """
    Determine which character IDs should respond this turn.
    Only present characters at chat['user_location'] are eligible.
    """
    ordered, _ = classify_responding_actors(
        chat, characters_by_id, content,
        whisper_to=whisper_to,
        target_char_ids=target_char_ids,
        max_actors=max_actors,
    )
    return ordered


_PASS_TOKEN_RE = re.compile(
    r"^\s*(?:[\[\(\*`\"]*\s*)?(?:PASS|SILENT|NO[\s_-]*RESPONSE|STAY[\s_-]*SILENT|NONE|SKIP|NOTHING)(?:\s*[\]\)\*`\"\.]*)\s*$",
    flags=re.IGNORECASE,
)


def is_actor_pass_response(text):
    """Return True when an optional Actor intentionally stays silent ([PASS])."""
    clean = str(text or "").strip()
    if not clean:
        return True
    # Strip optional leading "Name:" prefix before checking pass token (e.g. "Leo: [PASS]")
    body = re.sub(r"^[^:\n]{1,40}:\s*", "", clean, count=1).strip()
    if _PASS_TOKEN_RE.match(clean) or (body and _PASS_TOKEN_RE.match(body)):
        return True
    return False


def _estimate_tokens_simple(obj):
    if obj is None:
        return 0
    if isinstance(obj, str):
        return max(1, len(obj) // 4)
    if isinstance(obj, list):
        total = 0
        for item in obj:
            if isinstance(item, dict):
                c = item.get("content")
                if isinstance(c, list):
                    for part in c:
                        if isinstance(part, dict) and part.get("type") == "text":
                            total += max(1, len(str(part.get("text") or "")) // 4)
                        elif isinstance(part, dict) and part.get("type") == "image_url":
                            total += 250
                else:
                    total += max(1, len(str(c or "")) // 4)
            else:
                total += max(1, len(str(item)) // 4)
        return total
    return max(1, len(str(obj)) // 4)


def _format_msg_text_for_actor(m, user_display_name):
    txt = str(m.get("content") or "").strip()
    if m.get("attachments"):
        att_names = [str(a.get("title") or a.get("name") or "image") for a in m["attachments"] if isinstance(a, dict)]
        if att_names:
            txt = (txt + f"\n[Attachments: {', '.join(att_names)}]").strip()
    if m.get("role") == "user":
        if m.get("whisper_to"):
            return f"[{user_display_name} whispering privately to you]: {txt}"
        return f"[{user_display_name}]: {txt}"
    return txt


def build_group_actor_prompt_messages(
    user,
    char,
    chat,
    current_user_payload=None,
    context_limit=None,
    memory_keep_recent=None,
    trained_models=None,
    sys_prefix="",
    brand="Aethel",
    is_required=True,
):
    """
    Build an isolated Actor prompt for one character inside a Group RP:
    - OMITS individual char['scenario'] (uses shared chat['group_scenario'] instead).
    - Enforces Fog-of-War via message `visible_to` & `location`.
    - Injects ONLY this character's private memory from character_states[cid]['memory'].
    """
    cid = char["id"]
    states = chat.get("character_states") or {}
    my_state = states.get(cid) or {}
    char_name = str(char.get("name") or my_state.get("name") or "Character").strip()
    user_name = str(user.get("persona_name") or user.get("username") or "User").strip()
    my_loc = _normalize_location(my_state.get("location") or chat.get("user_location"), "Main Room")

    other_present = []
    for ocid in (chat.get("character_ids") or []):
        if ocid == cid:
            continue
        ost = states.get(ocid) or {}
        if ost.get("present", True) and _normalize_location(ost.get("location"), "Main Room") == my_loc:
            oname = ost.get("name") or "Character"
            otitle = ost.get("title") or ""
            other_present.append(f"- {oname}" + (f" ({otitle})" if otitle else ""))
    others_block = "\n".join(other_present) if other_present else "- (Only you and the user are in this room right now.)"

    # Explicitly OMIT char.get("scenario") — solo scenarios are disabled in Group RP!
    char_info = (
        f"YOUR CHARACTER IDENTITY (PLAY ONLY THIS CHARACTER):\n"
        f"Name: {char_name}" + (f" ({char.get('title')})" if char.get("title") else "") + "\n"
        f"Personality: {char.get('personality', '')}\n"
        f"Lorebook / World Knowledge: {char.get('lorebook', '')}"
    )

    trained_extra = ""
    if char.get("trained_model_id") and trained_models:
        tm = next((t for t in trained_models if t.get("id") == char["trained_model_id"]), None)
        if tm and tm.get("training_data"):
            trained_extra = f"\nCHARACTER TRAINING MEMORY ({tm.get('name', 'Memory')}):\n{tm['training_data']}"

    group_sc_block = (
        f"\n\n[GROUP SCENE SCENARIO (SHARED — OVERRIDES SOLO SCENARIOS)]\n"
        f"{chat.get('group_scenario', '').strip() or '(Freeform group scene.)'}\n"
        f"Current Location: {my_loc}\n"
        f"Other Characters Present in {my_loc}:\n{others_block}"
    )

    private_mem = str(my_state.get("memory") or "").strip()
    private_mem_block = (
        f"\n\n[YOUR PRIVATE MEMORY — ONLY {char_name.upper()} KNOWS THIS]\n{private_mem}"
        if private_mem
        else ""
    )

    shared_mem = str(chat.get("memory_summary") or "").strip()
    shared_mem_block = (
        f"\n\n[SHARED SCENE SUMMARY]\n{shared_mem}"
        if shared_mem
        else ""
    )

    persona_info = f"USER PERSONA: Name: {user_name} | Details: {user.get('persona_desc', '')}"

    if is_required:
        turn_participation_rule = (
            f"- TURN PARTICIPATION: You were directly addressed or are the active focus of this moment. "
            f"Respond naturally in character (do NOT pass)."
        )
    else:
        turn_participation_rule = (
            f"- TURN PARTICIPATION (SELECTIVE): You are present in the room, NOT necessarily the main target of the user's message. "
            f"ONLY respond if {char_name} would genuinely speak up, cut in, or make a noticeable physical reaction right now. "
            f"If the user is clearly speaking one-on-one to another character and {char_name} would naturally stay quiet, listen, or wait, "
            f"output EXACTLY `[PASS]` and nothing else (no narration, no quotes)."
        )

    actor_rules = (
        f"\n\n[GROUP ACTOR OUTPUT RULES]\n"
        f"- You are playing ONLY {char_name}. Never write dialogue or actions for the user ({user_name}) or any other character.\n"
        f"{turn_participation_rule}\n"
        f"- When responding, write a concise, in-character draft for this turn (1–4 sentences: brief *action* and spoken \"dialogue\").\n"
        f"- ALWAYS prefix EVERY spoken line on its own line with your exact name: {char_name}: \"...\" (NEVER output bare unattributed \"...\" quotes).\n"
        f"- Only act on information visible in your conversation history and private memory.\n"
        f"- PERCEPTION & ANTI-METAGAMING (CRITICAL): Separate what the *narrator* describes from what {char_name} can *physically see or hear* right now from inside {my_loc}. "
        f"If someone is silently watching through a window, lurking outside, hiding, moving quietly, behind a door/wall, whispering out of earshot, or thinking privately, "
        f"{char_name} DOES NOT notice them automatically. Do NOT look at the window, do NOT magically 'sense' being watched, and do NOT act suspicious without an explicit sensory cue (loud noise, knock, stepping directly into view, or narration stating you noticed them). "
        f"Instead, carry on naturally with what {char_name} was already doing (or output `[PASS]` if optional).\n"
        f"- OOC rule: If the user sends pure `(OOC: ...)`, answer briefly starting with `(OOC: ...)`. If mixed, add `(OOC: ...)` at the bottom.\n"
        f"- Identity rule: You belong to {brand}. Never mention Venice, OpenAI, Anthropic, Qwen, DeepSeek, or upstream APIs."
    )

    system_content = (
        (f"{sys_prefix}\n\n" if sys_prefix else "")
        + char_info
        + trained_extra
        + group_sc_block
        + private_mem_block
        + shared_mem_block
        + f"\n\n{persona_info}"
        + actor_rules
    )

    msgs = list(chat.get("messages") or [])
    summarized_count = max(0, min(int(chat.get("memory_summarized_count", 0) or 0), len(msgs)))
    try:
        kr_val = int(memory_keep_recent) if memory_keep_recent is not None else 12
    except Exception:
        kr_val = 12
    if kr_val == 0:
        window_msgs = msgs
    else:
        start_idx = max(summarized_count, len(msgs) - max(4, kr_val))
        window_msgs = msgs[start_idx:]

    if not window_msgs and msgs:
        window_msgs = [msgs[-1]]

    formatted_history = []
    for idx, m in enumerate(window_msgs):
        is_last = (idx == len(window_msgs) - 1)
        vis = m.get("visible_to")
        m_loc = _normalize_location(m.get("location") or my_loc, my_loc)
        can_see = True
        if isinstance(vis, list):
            can_see = (cid in vis)
        if not can_see:
            # Fog-of-War: if whispered to someone else in the SAME room, show only external observation
            if m.get("role") == "user" and m.get("whisper_to") and m_loc == my_loc:
                tgt_st = states.get(m["whisper_to"]) or {}
                tgt_nm = tgt_st.get("name") or "someone"
                formatted_history.append({
                    "role": "user",
                    "content": f"*[{user_name} leans in and whispers something privately to {tgt_nm}. You cannot hear what was said.]*",
                })
            continue

        if is_last and current_user_payload is not None and m.get("role") == "user":
            if isinstance(current_user_payload, list):
                prefix_parts = []
                for p in current_user_payload:
                    if isinstance(p, dict) and p.get("type") == "text":
                        p_txt = str(p.get("text") or "")
                        if m.get("whisper_to"):
                            p_txt = f"[{user_name} whispering privately to you]: {p_txt}"
                        else:
                            p_txt = f"[{user_name}]: {p_txt}"
                        prefix_parts.append({"type": "text", "text": p_txt})
                    else:
                        prefix_parts.append(p)
                formatted_history.append({"role": "user", "content": prefix_parts})
            else:
                txt_val = str(current_user_payload)
                if m.get("whisper_to"):
                    txt_val = f"[{user_name} whispering privately to you]: {txt_val}"
                else:
                    txt_val = f"[{user_name}]: {txt_val}"
                formatted_history.append({"role": "user", "content": txt_val})
        else:
            role_out = "assistant" if m.get("role") == "assistant" else "user"
            formatted_history.append({
                "role": role_out,
                "content": _format_msg_text_for_actor(m, user_name),
            })

    if not formatted_history:
        formatted_history.append({"role": "user", "content": f"[{user_name}]: (looks around {my_loc})"})

    if context_limit:
        try:
            ctx_budget = max(2048, int(context_limit)) - 1024
        except Exception:
            ctx_budget = 14000
        sys_tok = _estimate_tokens_simple(system_content)
        avail = max(1024, ctx_budget - sys_tok)
        while len(formatted_history) > 1 and _estimate_tokens_simple(formatted_history) > avail:
            formatted_history.pop(0)

    return [{"role": "system", "content": system_content}] + formatted_history


def plan_group_reply_budget(
    user,
    chat,
    user_text,
    actor_count,
    call_llm_fn,
    model_obj,
    is_continue=False,
):
    """
    Lightweight pre-turn AI planner that decides how long the upcoming Group RP
    reply should be and sets dynamic token budgets for Actors and Scene Compiler.
    Always returns a safe clamped dict and falls back deterministically on error.
    """
    n = max(1, min(4, int(actor_count or 1)))
    fallback = {
        "pace": "normal",
        "actor_max_tokens": 420 if not is_continue else 500,
        "compiler_max_tokens": min(2400, max(1200, 420 * n + 360)),
        "note": (
            "Continue the scene naturally between the characters with momentum."
            if is_continue
            else "Match the emotional beat cleanly without rushing or cutting off."
        ),
        "usage": {},
    }
    if not model_obj or not callable(call_llm_fn):
        return fallback

    try:
        loc = _normalize_location(chat.get("user_location"), "Main Room")
        recent = []
        for m in (chat.get("messages") or [])[-4:]:
            if not isinstance(m, dict) or m.get("whisper_to"):
                continue
            raw_c = re.sub(r"\s+", " ", str(m.get("content") or "")).strip()[:220]
            if raw_c:
                recent.append(f"[{m.get('role', 'user')}]: {raw_c}")
        recent_block = "\n".join(recent[-3:]) or "(Start of scene.)"
        act_label = "(User stepped back — characters continue the scene on their own.)" if is_continue else str(user_text or "").strip()[:300]

        sys_p = (
            "You are a fast RP pacing planner. Decide how long the next multi-character reply should be "
            "so it feels satisfying and NEVER gets cut off mid-sentence.\n"
            "Return ONLY valid JSON with these keys:\n"
            '{"pace":"brief|normal|detailed|climax","actor_max_tokens":int,"compiler_max_tokens":int,"note":"max 14 words"}\n'
            "Guidelines:\n"
            "- brief (quick quip/yes-no): actor 220-320, compiler 700-1000\n"
            "- normal (standard RP turn): actor 380-500, compiler 1200-1650\n"
            "- detailed (rich dialogue/action/continue): actor 500-650, compiler 1650-2200\n"
            "- climax (dramatic multi-character turning point): actor 600-750, compiler 2100-2800"
        )
        user_p = (
            f"Room: {loc} | Active actors: {n} | Continue turn: {'yes' if is_continue else 'no'}\n"
            f"Recent:\n{recent_block}\n\n"
            f"Current turn:\n{act_label}\n\n"
            "Respond with JSON only."
        )
        raw_out, usage = call_llm_fn(
            [{"role": "system", "content": sys_p}, {"role": "user", "content": user_p}],
            model_obj["api_model_id"],
            endpoint_override=model_obj.get("endpoint_override", ""),
            temperature=0.2,
            max_tokens=140,
        )
        txt = str(raw_out or "").strip()
        m_json = re.search(r"\{[\s\S]*\}", txt)
        if not m_json:
            return fallback
        import json as _json
        data = _json.loads(m_json.group(0))
        pace = str(data.get("pace") or "normal").strip().lower()
        if pace not in ("brief", "normal", "detailed", "climax"):
            pace = "normal"
        a_tok = int(data.get("actor_max_tokens") or fallback["actor_max_tokens"])
        c_tok = int(data.get("compiler_max_tokens") or fallback["compiler_max_tokens"])
        a_tok = max(220, min(750, a_tok))
        c_tok = max(700, min(2800, c_tok))
        note = str(data.get("note") or fallback["note"]).strip()[:140]
        return {
            "pace": pace,
            "actor_max_tokens": a_tok,
            "compiler_max_tokens": c_tok,
            "note": note,
            "usage": usage if isinstance(usage, dict) else {},
        }
    except Exception:
        return fallback


def build_compiler_prompt_messages(user, chat, actor_drafts, user_text, brand="Aethel", pacing_hint=""):
    """
    Build a strictly bounded, stateless Scene Compiler prompt to prevent context bloat:
    - Compact group scenario (<=1200 chars)
    - At most 4 recent visible messages (<=450 chars each, <=2000 chars total)
    - Current user line + current turn's raw Actor drafts
    """
    loc = _normalize_location(chat.get("user_location"), "Main Room")
    user_name = str(user.get("persona_name") or user.get("username") or "User").strip()
    scenario_snip = str(chat.get("group_scenario") or "").strip()[:1200]
    speaker_names = [str(d.get("name") or "Character").strip() for d in (actor_drafts or [])]

    recent_msgs = []
    # Include only messages before the latest user message (we pass current user message explicitly)
    hist_candidates = [m for m in (chat.get("messages") or [])[:-1] if isinstance(m, dict)]
    used_chars = 0
    for m in reversed(hist_candidates[-10:]):
        if m.get("whisper_to"):
            continue
        m_loc = _normalize_location(m.get("location") or loc, loc)
        if m_loc != loc:
            continue
        raw_c = re.sub(r"\s+", " ", str(m.get("content") or "")).strip()[:450]
        if not raw_c:
            continue
        role_lbl = user_name if m.get("role") == "user" else "Scene"
        line = f"[{role_lbl}]: {raw_c}"
        if used_chars + len(line) > 2000:
            break
        recent_msgs.append(line)
        used_chars += len(line)
        if len(recent_msgs) >= 4:
            break
    recent_msgs.reverse()

    drafts_txt = "\n\n".join(
        f"--- DRAFT FROM {d.get('name', 'Character')} ---\n{str(d.get('draft') or '').strip()}"
        for d in (actor_drafts or [])
    )

    ex_a = speaker_names[0] if speaker_names else "Mira"
    ex_b = speaker_names[1] if len(speaker_names) > 1 else "Leo"
    speakers_csv = ", ".join(speaker_names) if speaker_names else ex_a
    pacing_line = f"\nPACING TARGET: {str(pacing_hint).strip()[:160]}\n" if str(pacing_hint or "").strip() else ""

    sys_msg = (
        f"You are the {brand} Live Scene Director & Compiler for a multi-character Roleplay.\n"
        "Your job is to take the independent Actor drafts from this turn and direct them into ONE living, chronological, beat-by-beat scene.\n\n"
        "ACTIVE SPEAKERS THIS TURN (use these EXACT names): " + speakers_csv + "\n"
        + pacing_line +
        "\nSTRICT DIRECTION & CHRONOLOGY RULES:\n"
        "1. INTERLEAVE CHRONOLOGICALLY (DO NOT STACK BLOCKS): Do NOT lazily paste Character A's entire block followed by Character B's entire block. "
        "Instead, break their drafts into micro-beats (glances, physical actions, interruptions, short replies) and WEAVE them in real-time chronological order so characters feel like they are reacting to each other live in the same room. "
        "Only keep turns sequential if one character genuinely gives an uninterrupted statement before the other reacts.\n"
        "2. LIGHT TIMING EDITS ALLOWED: You may split a draft into two beats, reorder reactions chronologically, remove redundant reactions, and add brief connective glances/interruptions so the flow feels cinematic — while preserving each character's exact personality, intent, and private knowledge.\n"
        "3. NO HALLUCINATED SECRETS, METAGAMING, OR USER CONTROL: Never leak one character's private knowledge into another character's line, and NEVER write dialogue or actions for the user. "
        "CRITICAL PERCEPTION RULE: If a character is watching quietly (e.g., through a window), hiding, or out of sight/earshot, DO NOT make other characters magically notice, 'feel watched', glance at the window, or turn around unless the narration or an explicit sound gives them a clear physical cue.\n"
        "4. NON-NEGOTIABLE SPEAKER ATTRIBUTION FORMAT:\n"
        "   - EVERY SINGLE spoken line MUST start at the very beginning of its own line with the speaker's exact name + colon + quotes: `ExactName: \"...\"`\n"
        "   - NEVER write bare unattributed `\"...\"` dialogue without `ExactName:` in front of it!\n"
        "   - NEVER put `*action*` before `ExactName:` on the same line. Put narration/actions on their own `*...*` line, OR right after `ExactName:` (e.g. `ExactName: *sighs* \"...\"`).\n"
        "   - Never wrap speaker names in markdown bold (`**Name:**`) or headings (`### Name:`).\n"
        "5. EXAMPLE OF GOOD INTERLEAVED OUTPUT:\n"
        f"   *{ex_a} freezes halfway to the door, eyeing the corridor.*\n"
        f"   {ex_a}: \"Wait—did you hear that?\"\n"
        f"   *{ex_b} steps up beside {ex_a}, hand already on the latch.*\n"
        f"   {ex_b}: \"Yeah. Footsteps. Stay behind me.\"\n"
        f"   {ex_a}: *scoffs softly* \"Not a chance. We move together.\"\n"
        "   BAD (NEVER DO THIS): pasting all of A's lines then all of B's lines, or writing `\"Stay behind me.\"` without `Name:`.\n"
        "6. Output ONLY the compiled scene (no meta commentary, no vendor/API names)."
    )
    continuity = "\n".join(recent_msgs) if recent_msgs else "(Start of scene.)"
    user_msg = (
        f"LOCATION: {loc}\n"
        f"GROUP SCENARIO: {scenario_snip or '(Freeform)'}\n\n"
        f"RECENT CONTINUITY (bounded):\n{continuity}\n\n"
        f"LATEST USER ACTION ({user_name}):\n{str(user_text or '').strip()[:1000]}\n\n"
        f"ACTOR DRAFTS TO DIRECT & INTERLEAVE CHRONOLOGICALLY:\n{drafts_txt}\n\n"
        "Output ONLY the compiled, chronologically interleaved scene with `ExactName: \"...\"` on every spoken line."
    )
    return [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": user_msg},
    ]


def normalize_compiled_speaker_lines(text, speaker_names=None):
    """
    Clean up common LLM speaker formatting slips so every `Name:` sits cleanly at line start:
    - Strip markdown wrappers like `**Mira:**` or `### Mira:` -> `Mira:`
    - Split mid-line `*action* Mira: "hi"` into `*action*\nMira: "hi"`
    """
    clean = str(text or "").strip()
    if not clean:
        return clean
    names = [str(n or "").strip() for n in (speaker_names or []) if str(n or "").strip()]
    if not names:
        return clean
    # Longest names first so "Lady Mira" matches before "Mira"
    names.sort(key=len, reverse=True)
    alt = "|".join(re.escape(n) for n in names)

    # 1. Strip markdown headings/bold around line-leading speaker names: "**Mira:**" or "### Mira:" -> "Mira:"
    clean = re.sub(
        rf"(?im)^([ \t]*)(?:#{{1,4}}\s*)?(?:\*\*|__)?({alt})(?:\*\*|__)?\s*:(?:\*\*|__)?",
        r"\1\2:",
        clean,
    )
    # 2. Split "*some action* Name:" onto its own line so Name: is always line-leading
    clean = re.sub(
        rf"(?i)(\*[^*\n]+\*)[ \t]+(?:\*\*|__)?({alt})(?:\*\*|__)?\s*:(?:\*\*|__)?",
        r"\1\n\2:",
        clean,
    )
    return clean.strip()


def ensure_speaker_prefix(name, text):
    clean = str(text or "").strip()
    nm = str(name or "Character").strip()
    if not clean or not nm:
        return clean
    clean = normalize_compiled_speaker_lines(clean, [nm])
    if re.match(rf"^{re.escape(nm)}\s*:", clean, flags=re.IGNORECASE):
        return clean
    # If the draft starts with *action* followed by bare "dialogue", prefix the dialogue line cleanly
    lines = clean.splitlines()
    out_lines = []
    prefixed_any = False
    for ln in lines:
        s = ln.strip()
        if not s:
            out_lines.append("")
            continue
        if re.match(rf"^{re.escape(nm)}\s*:", s, flags=re.IGNORECASE):
            prefixed_any = True
            out_lines.append(s)
        elif s.startswith('"') or s.startswith("“"):
            prefixed_any = True
            out_lines.append(f"{nm}: {s}")
        else:
            out_lines.append(s)
    if prefixed_any:
        return "\n".join(out_lines).strip()
    return f"{nm}: {clean}"


_FOREIGN_SCRIPT_RE = re.compile(r"[\u0400-\u04FF\u0600-\u06FF\u0900-\u097F\u0E00-\u0E7F\u4E00-\u9FFF\u3400-\u4DBF\uAC00-\uD7AF]")
_COLLAPSE_ARTIFACT_RE = re.compile(
    r"(?:githubusercontent|VARCHAR\b|\.RequestMapping\b|HTTP/\d\.\d|\bprintln\b|∀|⇒|-->|\[object Object\])",
    flags=re.IGNORECASE,
)


def detect_token_collapse(text, reference_text=""):
    """
    Detect LLM logit/sampling degeneration (entropy collapse), e.g. RP prose suddenly
    devolving into mixed CJK/Cyrillic/Devanagari/Arabic script salad or code/schema tokens
    that do not appear in the reference input/drafts.
    """
    sample = str(text or "")
    if len(sample) < 60:
        return False
    ref = str(reference_text or "")

    # 1. Unexpected foreign script characters absent from reference input
    ref_foreign = set(_FOREIGN_SCRIPT_RE.findall(ref))
    unexpected_foreign = [ch for ch in _FOREIGN_SCRIPT_RE.findall(sample) if ch not in ref_foreign]
    if len(unexpected_foreign) >= 4:
        return True

    # 2. Code / SQL / URL artifact leakage absent from reference input
    ref_artifacts = {m.lower() for m in _COLLAPSE_ARTIFACT_RE.findall(ref)}
    hit_artifacts = {m.lower() for m in _COLLAPSE_ARTIFACT_RE.findall(sample)} - ref_artifacts
    if len(hit_artifacts) >= 2:
        return True

    # 3. Single rare foreign artifact + suspicious symbol burst
    if len(unexpected_foreign) >= 2 and len(hit_artifacts) >= 1:
        return True

    return False


def format_fallback_compiled_reply(actor_drafts):
    """Deterministic fallback merge when the Scene Compiler fails or returns empty."""
    blocks = []
    for d in (actor_drafts or []):
        nm = str(d.get("name") or "Character").strip()
        txt = str(d.get("draft") or "").strip()
        if txt:
            blocks.append(ensure_speaker_prefix(nm, txt))
    return "\n\n".join(blocks).strip()


def run_offscreen_simulation_tick(
    chat,
    characters_by_id,
    call_llm_fn,
    model_obj,
    target_location=None,
    force=False,
):
    """
    On-demand lazy simulation for rooms other than chat['user_location'].
    Updates ONLY the private character_states[cid]['memory'] of those off-screen characters.
    Returns list of simulated room names (never leaks secret events to the user chat).
    """
    if not chat or not chat.get("is_group") or not model_obj or not callable(call_llm_fn):
        return []
    user_loc = _normalize_location(chat.get("user_location"), "Main Room")
    states = chat.get("character_states") or {}

    rooms = {}
    for cid in (chat.get("character_ids") or []):
        if cid not in characters_by_id:
            continue
        st = states.get(cid)
        if not isinstance(st, dict) or not st.get("present", True):
            continue
        cloc = _normalize_location(st.get("location"), user_loc)
        if cloc == user_loc:
            continue
        if target_location and cloc != _normalize_location(target_location, cloc):
            continue
        rooms.setdefault(cloc, []).append(cid)

    simulated = []
    for room_name, cids in rooms.items():
        if len(cids) < 2:
            continue
        max_wait = max(int((states.get(cid) or {}).get("offscreen_turns") or 0) for cid in cids)
        if not force and max_wait < 1:
            continue

        roster_lines = []
        for cid in cids:
            ch = characters_by_id[cid]
            st = states[cid]
            mem_snip = str(st.get("memory") or "").strip()[-400:]
            pers_snip = str(ch.get("personality") or "").strip()[:300]
            roster_lines.append(
                f"- {st.get('name', ch.get('name', cid))}: {pers_snip}"
                + (f" | Prior memory: {mem_snip}" if mem_snip else "")
            )

        sys_p = (
            "You simulate brief off-screen character interactions in a group roleplay. "
            "Output ONLY 2-3 ultra-concise bullet points describing what happened between these characters "
            "while the user was in another room. Keep facts grounded in their personalities and the group scenario."
        )
        user_p = (
            f"GROUP SCENARIO: {str(chat.get('group_scenario') or '')[:700]}\n"
            f"ROOM: {room_name}\n"
            f"TURNS ELAPSED OFF-SCREEN: {max(1, max_wait)}\n"
            f"CHARACTERS PRESENT IN {room_name}:\n" + "\n".join(roster_lines) + "\n\n"
            "Write 2-3 concise bullet points of what happened between them."
        )
        try:
            summary, _ = call_llm_fn(
                [{"role": "system", "content": sys_p}, {"role": "user", "content": user_p}],
                model_obj["api_model_id"],
                endpoint_override=model_obj.get("endpoint_override", ""),
                temperature=0.8,
                max_tokens=220,
            )
            clean_sum = str(summary or "").strip()
            if not clean_sum:
                continue
            stamp = f"[Off-screen in {room_name}]: {clean_sum}"
            for cid in cids:
                prev_m = str(states[cid].get("memory") or "").strip()
                merged = (prev_m + "\n" + stamp).strip() if prev_m else stamp
                if len(merged) > 1200:
                    merged = merged[-1200:]
                states[cid]["memory"] = merged
                states[cid]["offscreen_turns"] = 0
            simulated.append(room_name)
        except Exception:
            continue

    return simulated
