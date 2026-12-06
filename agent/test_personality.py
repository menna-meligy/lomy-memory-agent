#!/usr/bin/env python3
"""Prove that the personality system is fully generic — no hardcoded user data."""
import sys
import tempfile
from pathlib import Path

# personality_builder has zero external deps — imports cleanly without venv
sys.path.insert(0, str(Path(__file__).parent))
from personality_builder import (
    build_personality,
    build_wake_pattern,
    DEFAULT_PROFILE,
)

PERSONALITY_MD = Path(__file__).parent / "personality.md"

PASS = "\033[32mPASS\033[0m"
FAIL = "\033[31mFAIL\033[0m"
errors: list[str] = []


def ok(label: str, cond: bool, detail: str = ""):
    if cond:
        print(f"  {PASS}  {label}")
    else:
        msg = f"{label}" + (f": {detail}" if detail else "")
        print(f"  {FAIL}  {msg}")
        errors.append(msg)


def build(profile: dict, banned: list | None = None) -> str:
    return build_personality({**DEFAULT_PROFILE, **profile}, banned or [], PERSONALITY_MD)


# ── Profile A (bilingual, friend, high pushback) ──────────────

print("\n── Profile A: Alex / لومي ───────────────────────────────────")
A = {
    "name": "Alex",
    "nickname": "يا صاحبي",
    "language": "bilingual",
    "language_detail": "She uses Arabizi: 3=ع 7=ح and mixes Egyptian Arabic with English.",
    "city": "Paris",
    "interests": ["product design", "coding", "music"],
    "assistant_name": "لومي",
    "identity_statement": "her best friend in a journey where she turns her dreams into reality",
    "wake_words": ["لومي", "lomy"],
    "tone": "friend",
    "relationship": "accountability_partner",
    "pushback_level": "high",
    "humor": "on",
    "custom_prompt_block": "Always remind Alex to drink water.",
    "custom_rules": ["never discuss politics"],
}
ta = build(A)
ok("assistant name لومي",           "لومي" in ta)
ok("user name Alex",               "Alex" in ta)
ok("nickname يا صاحبي",               "يا صاحبي" in ta)
ok("city Paris",                   "Paris" in ta)
ok("interests product design",      "product design" in ta)
ok("identity_statement in output",  "best friend" in ta)
ok("language_detail Arabizi",       "Arabizi" in ta)
ok("custom block drink water",      "drink water" in ta)
ok("custom rule no politics",       "never discuss politics" in ta)
ok("accountability role",           "accountability" in ta.lower())
ok("high pushback — challenge",     "challenge" in ta.lower() or "pushed" in ta.lower())
ok("humor on — funny/witty",        "funny" in ta.lower() or "witty" in ta.lower())
ok("TTS control block present",     "TTS:OFF" in ta or "TTS:ON" in ta or "Voice output" in ta)


# ── Profile B — Arjun / Nova (English, coach, no humor) ───────────────

print("\n── Profile B: Arjun / Nova ───────────────────────────────────")
B = {
    "name": "Arjun",
    "nickname": "Arjun",
    "language": "english",
    "city": "Mumbai",
    "interests": ["machine learning", "chess", "running"],
    "assistant_name": "Nova",
    "identity_statement": "a focused coach who helps you ship faster",
    "wake_words": ["nova"],
    "tone": "mentor",
    "relationship": "coach",
    "pushback_level": "medium",
    "humor": "off",
}
tb = build(B)
ok("assistant name Nova",           "Nova" in tb)
ok("user name Arjun",               "Arjun" in tb)
ok("city Mumbai",                   "Mumbai" in tb)
ok("interests machine learning",    "machine learning" in tb)
ok("identity_statement coach",      "coach" in tb.lower())
ok("english language instruction",  "English" in tb)
ok("mentor tone",                   "mentor" in tb.lower() or "wise" in tb.lower())
ok("coach relationship",            "coach" in tb.lower())
ok("humor off — serious",           "serious" in tb.lower() or "no jokes" in tb.lower() or "Keep it serious" in tb)
ok("no Alex in B",                 "Alex" not in tb,           "Alex leaked!")
ok("no لومي in B",                  "لومي" not in tb,            "لومي leaked!")
ok("no Egyptian Arabic in B",       "Egyptian" not in tb,        "Egyptian leaked!")
ok("no Paris in B",                "Paris" not in tb,          "Paris leaked!")


# ── Profile C — Sara / ليلى (Arabic, direct, subtle humor) ────────────

print("\n── Profile C: Sara / ليلى ────────────────────────────────────")
C = {
    "name": "Sara",
    "nickname": "يا سارة",
    "language": "arabic",
    "city": "Cairo",
    "interests": ["art", "travel"],
    "assistant_name": "ليلى",
    "identity_statement": "your honest companion on the creative path",
    "wake_words": ["ليلى"],
    "tone": "direct",
    "relationship": "friend",
    "pushback_level": "low",
    "humor": "subtle",
    "custom_prompt_block": "Sara is learning to code — be encouraging but real.",
}
tc = build(C)
ok("assistant name ليلى",           "ليلى" in tc)
ok("user name Sara",                "Sara" in tc)
ok("city Cairo",                    "Cairo" in tc)
ok("interests art",                 "art" in tc)
ok("arabic language instruction",   "Arabic" in tc)
ok("direct tone",                   "blunt" in tc.lower() or "direct" in tc.lower())
ok("subtle humor",                  "dry" in tc.lower() or "subtle" in tc.lower() or "understated" in tc.lower())
ok("custom block learning to code", "learning to code" in tc)
ok("no Alex in C",                 "Alex" not in tc,   "Alex leaked!")
ok("no لومي in C",                  "لومي" not in tc,    "لومي leaked!")
ok("no Arjun in C",                 "Arjun" not in tc,   "Arjun leaked!")
ok("no Nova in C",                  "Nova"  not in tc,   "Nova leaked!")


# ── Banned phrases ─────────────────────────────────────────────────────

print("\n── Banned phrases ────────────────────────────────────────────")
banned = ["opening with 'let's go'", "motivational tone when venting"]
tb2 = build(A, banned=banned)
ok("banned phrase 1 present",       "opening with" in tb2)
ok("banned phrase 2 present",       "motivational tone" in tb2)
ok("ban section header",            "User-enforced bans" in tb2 or "never do" in tb2.lower())

t_noban = build(A, banned=[])
ok("no ban section when empty",     "User-enforced bans" not in t_noban)


# ── Wake word regex ────────────────────────────────────────────────────

print("\n── Wake word regex ───────────────────────────────────────────")
wake_a = build_wake_pattern({**DEFAULT_PROFILE, **A})
ok("wake: لومي matched",            bool(wake_a.search("يا لومي فيه إيه")))
ok("wake: lomy matched",            bool(wake_a.search("hey lomy what's up")))
ok("wake: Arjun not matched in A",  not wake_a.search("Arjun"))

wake_b = build_wake_pattern({**DEFAULT_PROFILE, **B})
ok("wake B: nova matched",          bool(wake_b.search("hey Nova how are you")))
ok("wake B: لومي not matched in B", not wake_b.search("لومي"))


# ── Core template has no hardcoded user data ───────────────────────────

print("\n── personality.md cleanliness ────────────────────────────────")
core = PERSONALITY_MD.read_text(encoding="utf-8")
ok("no hardcoded 'Alex'",          "Alex"   not in core,  "Alex in personality.md!")
ok("no hardcoded 'Paris'",         "Paris"  not in core,  "Paris in personality.md!")
ok("no hardcoded 'prayer'",         "prayer"  not in core,  "prayer in personality.md!")
ok("no hardcoded 'faith'",          "faith"   not in core,  "faith in personality.md!")
ok("no 'Egyptian Arabic'",          "Egyptian" not in core, "Egyptian Arabic in personality.md!")
ok("{name} placeholder present",    "{name}" in core)
ok("{assistant_name} placeholder",  "{assistant_name}" in core)


# ── Summary ────────────────────────────────────────────────────────────

print(f"\n{'─'*54}")
total = len(errors) + sum(1 for _ in [None])  # just count failures
if errors:
    print(f"\033[31m{len(errors)} FAILED:\033[0m")
    for e in errors:
        print(f"  • {e}")
    sys.exit(1)
else:
    print(f"\033[32mAll tests passed.\033[0m")
