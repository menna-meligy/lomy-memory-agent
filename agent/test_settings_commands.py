#!/usr/bin/env python3
"""
Test suite for voice settings commands.
Proves that every documented voice command triggers the correct profile change.

Run: python3 test_settings_commands.py
"""
import sys
import types
import unittest

# ── Stub heavy dependencies so we can import lomy.py without hardware ─
for mod in ["mlx_whisper", "sounddevice", "numpy", "groq", "requests",
            "sentence_transformers", "chromadb", "dotenv", "elevenlabs"]:
    sys.modules.setdefault(mod, types.ModuleType(mod))

# Stub numpy
import numpy as np_real
try:
    import numpy
except ImportError:
    pass

# Minimal stubs
sys.modules["dotenv"].load_dotenv = lambda *a, **k: None  # type: ignore
sys.modules["groq"].Groq = object  # type: ignore
sys.modules["requests"].post = lambda *a, **k: None  # type: ignore
sys.modules["requests"].get = lambda *a, **k: None  # type: ignore
sys.modules["sounddevice"].InputStream = object  # type: ignore

import numpy
numpy.ndarray = object  # type: ignore
numpy.zeros = lambda *a, **k: []  # type: ignore
numpy.sqrt = lambda x: x  # type: ignore
numpy.mean = lambda x, **k: 0  # type: ignore
numpy.concatenate = lambda x: x[0] if x else []  # type: ignore
numpy.linspace = lambda *a, **k: []  # type: ignore
numpy.sin = lambda x: x  # type: ignore

# Now import the target module
sys.path.insert(0, ".")
import importlib
import lomy as L

PASS = "\033[92m✓\033[0m"
FAIL = "\033[91m✗\033[0m"


def check(label: str, text: str, expected_key: str, expected_val: object):
    """Test a single voice command."""
    # Speed commands
    if expected_key == "tts_rate":
        matched = L._SET_FASTER_RE.search(text) or L._SET_SLOWER_RE.search(text)
        ok = bool(matched)
    else:
        ok = False
        for pat, key, val in L._SET_DISCRETE:
            if pat.search(text) and key == expected_key and val == expected_val:
                ok = True
                break

    icon = PASS if ok else FAIL
    print(f"  {icon}  {label!r:<55} → {expected_key}={expected_val!r}")
    return ok


def run_all():
    cases = [
        # ── Language ───────────────────────────────────────────────────
        ("speak English",              "language", "english"),
        ("switch to English",          "language", "english"),
        ("English only",               "language", "english"),
        ("talk in English",            "language", "english"),
        ("اتكلمي إنجليزي",              "language", "english"),
        ("حولي على إنجليزي",            "language", "english"),

        ("speak Arabic",               "language", "arabic"),
        ("switch to Arabic",           "language", "arabic"),
        ("اتكلمي عربي",                "language", "arabic"),
        ("حولي ع عربي",                "language", "arabic"),

        ("use both",                   "language", "bilingual"),
        ("mix it up",                  "language", "bilingual"),
        ("bilingual please",           "language", "bilingual"),
        ("اتكلمي بالاتنين",             "language", "bilingual"),

        # ── Tone ──────────────────────────────────────────────────────
        ("be direct",                  "tone", "direct"),
        ("just be blunt",              "tone", "direct"),
        ("كوني مباشرة",                "tone", "direct"),
        ("بدون مجاملات",               "tone", "direct"),

        ("be funny",                   "tone", "funny"),
        ("be funnier",                 "tone", "funny"),
        ("ضحكيني",                     "tone", "funny"),
        ("كوني مضحكة",                 "tone", "funny"),

        ("be more serious",            "tone", "serious"),
        ("كوني جادة",                  "tone", "serious"),
        ("وقت جد",                     "tone", "serious"),

        ("be my mentor",               "tone", "mentor"),
        ("be my guide",                "tone", "mentor"),
        ("كوني مرشدتي",               "tone", "mentor"),

        ("be my friend",               "tone", "friend"),
        ("كوني صاحبتي",               "tone", "friend"),

        # ── Relationship ──────────────────────────────────────────────
        ("be my coach",                "relationship", "coach"),
        ("coach me",                   "relationship", "coach"),
        ("كوني مدربتي",               "relationship", "coach"),
        ("دربيني",                     "relationship", "coach"),

        ("hold me accountable",        "relationship", "accountability_partner"),
        ("track my goals",             "relationship", "accountability_partner"),
        ("حاسبيني",                    "relationship", "accountability_partner"),
        ("تابعيني",                    "relationship", "accountability_partner"),

        # ── Pushback ──────────────────────────────────────────────────
        ("push back more",             "pushback_level", "high"),
        ("challenge me more",          "pushback_level", "high"),
        ("disagree with me more often","pushback_level", "high"),
        ("اعترضي أكتر",               "pushback_level", "high"),
        ("تحديني",                     "pushback_level", "high"),

        ("ease up",                    "pushback_level", "low"),
        ("stop pushing back",          "pushback_level", "low"),
        ("just agree with me",         "pushback_level", "low"),
        ("ماتعترضيش",                 "pushback_level", "low"),
        ("وافقيني",                   "pushback_level", "low"),

        ("some pushback",              "pushback_level", "medium"),
        ("اعترضي شوية",               "pushback_level", "medium"),

        # ── Humor ─────────────────────────────────────────────────────
        ("no jokes",                   "humor", "off"),
        ("stop joking",                "humor", "off"),
        ("cut the jokes",              "humor", "off"),
        ("بدون نكت",                   "humor", "off"),
        ("ماتضحكيش",                   "humor", "off"),

        ("jokes back on",              "humor", "on"),
        ("be funny again",             "humor", "on"),
        ("make me laugh",              "humor", "on"),
        ("رجعي النكات",               "humor", "on"),
        ("ضحكيني",                     "humor", "on"),

        ("subtle humor",               "humor", "subtle"),
        ("dry humor",                  "humor", "subtle"),
        ("نكات خفيفة",                 "humor", "subtle"),

        # ── Speed ─────────────────────────────────────────────────────
        ("speak faster",               "tts_rate", "+"),
        ("talk quicker",               "tts_rate", "+"),
        ("اتكلمي أسرع",               "tts_rate", "+"),
        ("سرّعي",                      "tts_rate", "+"),

        ("speak slower",               "tts_rate", "-"),
        ("talk more slowly",           "tts_rate", "-"),
        ("اتكلمي أبطأ",               "tts_rate", "-"),
        ("ابطئي",                      "tts_rate", "-"),
    ]

    # For speed, we just check faster vs slower direction
    def check_speed(label, text, direction):
        if direction == "+":
            ok = bool(L._SET_FASTER_RE.search(text))
        else:
            ok = bool(L._SET_SLOWER_RE.search(text))
        icon = PASS if ok else FAIL
        print(f"  {icon}  {label!r:<55} → tts_rate {direction}20")
        return ok

    passed = failed = 0
    sections: dict[str, list] = {}
    for text, key, val in cases:
        # group by key
        sections.setdefault(key, []).append((text, key, val))

    section_labels = {
        "language": "Language",
        "tone": "Tone",
        "relationship": "Relationship",
        "pushback_level": "Pushback",
        "humor": "Humor",
        "tts_rate": "Speed",
    }

    for key, label in section_labels.items():
        print(f"\n{label}")
        for text, k, val in sections.get(key, []):
            if key == "tts_rate":
                ok = check_speed(text, text, val)
            else:
                ok = check(text, text, k, val)
            if ok:
                passed += 1
            else:
                failed += 1

    print(f"\n{'─'*60}")
    print(f"  {passed} passed  {failed} failed  out of {passed + failed} commands")
    if failed == 0:
        print(f"\n  {PASS} All voice commands verified.")
    else:
        print(f"\n  {FAIL} Some patterns need fixing.")
    return failed == 0


if __name__ == "__main__":
    success = run_all()
    sys.exit(0 if success else 1)
