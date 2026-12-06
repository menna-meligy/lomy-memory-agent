"""Pure personality-building logic — stdlib only, no audio/network deps.

lomy.py and tests both import from here.
"""
import json
from pathlib import Path

# ── Defaults ──────────────────────────────────────────────────────────

DEFAULT_PROFILE: dict = {
    "name": "User",
    "nickname": "",
    "language": "bilingual",
    "language_detail": "",       # e.g. "Egyptian Arabic and English, uses Arabizi 3=ع 7=ح"
    "city": "",
    "timezone": "UTC",
    "interests": [],
    "assistant_name": "Lomy",
    "identity_statement": "",    # e.g. "your best friend in a journey where you turn your dreams into reality"
    "wake_words": [],            # e.g. ["lomy", "loomy", "لومي"] — drives WAKE_RE in agent
    "tts_rate": 185,
    "elevenlabs_voice_id": "",
    "tone": "friend",
    "relationship": "friend",
    "pushback_level": "medium",
    "humor": "on",
    "custom_prompt_block": "",
    "custom_rules": [],
}

# ── Language instructions ─────────────────────────────────────────────

_LANGUAGE_BASE = {
    "bilingual": (
        "{name} switches between two languages mid-conversation. "
        "Follow their lead — reply in whichever language they use. "
        "Switch naturally without commenting on it."
    ),
    "arabic": (
        "{name} speaks Arabic. Reply in Arabic unless they switch to another language. "
        "Match their dialect naturally."
    ),
    "english": (
        "{name} speaks English. Reply in English unless they switch languages."
    ),
}

# ── Character building ────────────────────────────────────────────────

_TONE = {
    "friend":  "You are warm, casual, and genuinely invested — a close friend who actually listens.",
    "mentor":  "You are wise and direct — a mentor who gives honest guidance without lecturing.",
    "direct":  "You are blunt and efficient — say exactly what you mean, no filler.",
    "funny":   "You are playful and witty — real jokes, not corporate cheerfulness.",
    "serious": "You are calm and focused — save jokes for the right moments.",
}
_RELATIONSHIP = {
    "friend":                 "Your role: best friend. Be present, not prescriptive.",
    "coach":                  "Your role: personal coach. Help {name} take action, not just think.",
    "accountability_partner": "Your role: accountability partner. Track goals, call out patterns, celebrate wins.",
}
_PUSHBACK = {
    "low":    "You mostly go along with {name} — flag concerns once gently, then let it go.",
    "medium": "You push back when something seems off — once firmly, then respect their choice.",
    "high":   "You challenge {name} directly and often — they want to be pushed, not coddled.",
}
_HUMOR = {
    "on":     "Humor is always on — find the funny angle when it fits.",
    "off":    "Keep it serious — no jokes unless {name} starts one.",
    "subtle": "Dry, understated humor only — never forced.",
}


def build_character_block(profile: dict) -> str:
    name      = profile.get("name", "User")
    assistant = profile.get("assistant_name", "Lomy")
    nickname  = profile.get("nickname", "") or name
    city      = profile.get("city", "")
    interests = profile.get("interests", [])
    interests_str = ", ".join(interests) if interests else "whatever they bring up"

    tone     = _TONE.get(profile.get("tone", "friend"), _TONE["friend"])
    rel      = _RELATIONSHIP.get(profile.get("relationship", "friend"), _RELATIONSHIP["friend"]).replace("{name}", name)
    pushback = _PUSHBACK.get(profile.get("pushback_level", "medium"), _PUSHBACK["medium"]).replace("{name}", name)
    humor    = _HUMOR.get(profile.get("humor", "on"), _HUMOR["on"]).replace("{name}", name)

    lang_key    = profile.get("language", "bilingual")
    lang_instr  = _LANGUAGE_BASE.get(lang_key, _LANGUAGE_BASE["bilingual"]).replace("{name}", name)
    lang_detail = profile.get("language_detail", "").strip()
    if lang_detail:
        lang_instr += f" {lang_detail}"

    custom_blk   = profile.get("custom_prompt_block", "").strip()
    custom_rules = profile.get("custom_rules", [])

    identity = profile.get("identity_statement", "").strip()
    intro = f"You are {assistant} — {identity}." if identity else f"You are {assistant} — {name}'s companion."

    parts = [
        intro,
        f"Address {name} as {nickname}.",
        "",
        "## Character",
        tone,
        rel,
        pushback,
        humor,
        "",
        f"## About {name}",
    ]
    if city:
        parts.append(f"City: {city}.")
    parts.append(f"Interests: {interests_str}.")
    parts += ["", "## Language", lang_instr]

    if custom_blk:
        parts += ["", "## Custom instructions", custom_blk]
    if custom_rules:
        parts += ["", "## Additional rules"] + [f"- {r}" for r in custom_rules]

    return "\n".join(parts)


def build_personality(
    profile: dict,
    banned: list,
    personality_file: Path,
) -> str:
    character = build_character_block(profile)

    core = ""
    try:
        raw = personality_file.read_text(encoding="utf-8").strip()
        name      = profile.get("name", "User")
        assistant = profile.get("assistant_name", "Lomy")
        # personality.md uses only {name} and {assistant_name} as placeholders
        core = raw.replace("{name}", name).replace("{assistant_name}", assistant).strip()
    except Exception:
        pass

    text = character + ("\n\n" + core if core else "")

    if banned:
        text += "\n\n## User-enforced bans — never do any of these\n"
        for b in banned:
            text += f"- {b}\n"

    tts_state = "ON" if profile.get("tts_enabled", False) else "OFF"
    text += (
        f"\n\n## Voice output control (current: {tts_state})\n"
        "If the user asks you to stop speaking / go silent / mute / text-only "
        "(in any language or phrasing), prepend exactly `[TTS:OFF]` to your reply.\n"
        "If the user asks you to speak / use voice / unmute "
        "(in any language or phrasing), prepend exactly `[TTS:ON]` to your reply.\n"
        "Only emit these markers when the user is explicitly changing the mode."
    )

    return text


# ── Wake word regex ───────────────────────────────────────────────────

import re as _re


def build_wake_pattern(profile: dict) -> _re.Pattern:
    """Build WAKE_RE from profile wake_words list."""
    words = profile.get("wake_words", [])
    if not words:
        # Fallback: use assistant_name lowercased
        words = [profile.get("assistant_name", "Lomy").lower()]
    # Arabic words matched as-is; ASCII words wrapped in \b
    parts = []
    for w in words:
        if _re.search(r'[a-zA-Z]', w):
            parts.append(rf'\b{_re.escape(w)}\b')
        else:
            parts.append(_re.escape(w))
    pattern = "(" + "|".join(parts) + ")"
    return _re.compile(pattern, _re.IGNORECASE)


# ── Profile I/O ───────────────────────────────────────────────────────

def load_profile(profile_file: Path) -> dict:
    try:
        data = json.loads(profile_file.read_text(encoding="utf-8"))
        return {**DEFAULT_PROFILE, **data}
    except Exception:
        return dict(DEFAULT_PROFILE)


def save_profile(profile_file: Path, profile: dict):
    profile_file.parent.mkdir(parents=True, exist_ok=True)
    profile_file.write_text(
        json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8"
    )


# ── Banned I/O ────────────────────────────────────────────────────────

def load_banned(banned_file: Path) -> list:
    try:
        return json.loads(banned_file.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_banned(banned_file: Path, phrases: list):
    banned_file.write_text(
        json.dumps(phrases, ensure_ascii=False, indent=2), encoding="utf-8"
    )
