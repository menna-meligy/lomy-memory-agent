#!/usr/bin/env python3
"""LOMY Agent — Phase 1: wake word → STT → Groq/Llama → TTS → barge-in.

Wake word : assistant_name from profile (pronunciation variants handled by regex)
STT       : local mlx-whisper
LLM       : llama-3.3-70b-versatile via Groq (free tier, fast)
TTS       : macOS `say`  |  ElevenLabs when ELEVENLABS_API_KEY is set
Barge-in  : speech while LOMY is talking cuts her off immediately
"""
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from groq import Groq
import numpy as np
import requests
import sounddevice as sd
from dotenv import load_dotenv

from memory import MemoryStore

_MEMORY_DIR = Path(__file__).parent.parent / "data" / "memory"

load_dotenv(Path(__file__).parent.parent / ".env")

try:
    import mlx_whisper
    _MLX = True
except ImportError:
    _MLX = False

# ── Config ────────────────────────────────────────────────────────────
_tts_enabled: bool = False   # per-user; synced from profile on startup, toggled by voice
_current_profile: dict = {}  # mirrors the loaded profile for module-level TTS functions
MODEL        = "llama-3.3-70b-versatile"
MLX_MODEL    = "mlx-community/whisper-large-v3-mlx"
SERVER       = "http://localhost:8000"
SR           = 16000
FRAME_MS     = 30
FRAME_N      = SR * FRAME_MS // 1000
CHUNK_SEC    = 1.6
SILENCE_MS   = 2400   # longer hang — Arabic has natural mid-utterance pauses
MIN_UTT_MS   = 300
IDLE_TIMEOUT = 30

PERSONALITY_FILE = Path(__file__).parent / "personality.md"
BANNED_FILE      = Path(__file__).parent / "banned_phrases.json"
PROFILE_FILE     = Path(__file__).parent.parent / "data" / "profile.json"


# ── Voice settings commands ───────────────────────────────────────────

# Discrete: (regex, profile_key, new_value)
_SET_DISCRETE: list[tuple] = [
    # Language
    (re.compile(r'\b(speak|switch to|use|talk in|only)\s*english\b|\benglish\s*only\b'
                r'|اتكلمي\s*[اإ]نجليزي|حولي\s*(على|ع)\s*[اإ]نجليزي', re.I), "language", "english"),
    (re.compile(r'\b(speak|switch to|use|talk in|only)\s*arabic\b'
                r'|اتكلمي\s*عربي|حولي\s*(على|ع)\s*عربي', re.I), "language", "arabic"),
    (re.compile(r'\b(use both|mix|bilingual|both languages|mix it up)\b'
                r'|اتكلمي\s*بالاتنين|مزيج', re.I), "language", "bilingual"),
    # Tone
    (re.compile(r'\b(be|sound|act)\s*(direct|blunt|straight)\b'
                r'|كوني\s*مباشرة|بدون\s*مجاملات', re.I), "tone", "direct"),
    (re.compile(r'\b(be|sound|act)\s*(funny|funnier|playful|more fun)\b'
                r'|ضحكيني|كوني\s*مضحكة', re.I), "tone", "funny"),
    (re.compile(r'\b(be|act)\s*(more\s*)?serious\b'
                r'|كوني\s*جادة|وقت\s*جد', re.I), "tone", "serious"),
    (re.compile(r'\b(be|act as|be my)\s*(mentor|guide)\b'
                r'|كوني\s*مرشدتي', re.I), "tone", "mentor"),
    (re.compile(r'\b(be|act as|be my)\s*friend\b'
                r'|كوني\s*صاحبتي', re.I), "tone", "friend"),
    # Relationship
    (re.compile(r'\b(be|act as|coach)\s*me\b|\bbe my coach\b'
                r'|كوني\s*مدربتي|دربيني', re.I), "relationship", "coach"),
    (re.compile(r'\b(hold me accountable|track my goals|be my accountability)\b'
                r'|حاسبيني|تابعيني', re.I), "relationship", "accountability_partner"),
    # Pushback
    (re.compile(r'\b(push back|challenge|disagree with)\s*(me\s*)?(more|harder|more often)\b'
                r'|اعترضي\s*[أا]كتر|تحديني', re.I), "pushback_level", "high"),
    (re.compile(r'\b(ease up|stop pushing back|just agree|stop disagreeing)\b'
                r'|ماتعترضيش|وافقيني|خففي', re.I), "pushback_level", "low"),
    (re.compile(r'\bsome pushback|balanced|medium pushback'
                r'|اعترضي\s*شوية', re.I), "pushback_level", "medium"),
    # Humor
    (re.compile(r'\bno jokes?\b|stop joking|less funny|cut the jokes'
                r'|بدون\s*نكت|ماتضحكيش|وقفي\s*النكت', re.I), "humor", "off"),
    (re.compile(r'\b(jokes? (back |on|again)|be funny again|make me laugh|humor on)\b'
                r'|رجعي\s*النكات|ضحكيني', re.I), "humor", "on"),
    (re.compile(r'\bsubtle humor|dry humor|understated'
                r'|نكات\s*خفيفة|خلي\s*الطرف\s*خفيف', re.I), "humor", "subtle"),
]

_SET_FASTER_RE = re.compile(
    r'\b(speak|talk|go)\s*(faster|quicker)\b|اتكلمي\s*[أا]سرع|سرّعي|بسرعة\s*[أا]كتر', re.I
)
_SET_SLOWER_RE = re.compile(
    r'\b(speak|talk|go)\s*(slower|more slowly)\b|اتكلمي\s*[أا]بطأ|ابطئي|بطئي', re.I
)


def _settings_confirmation(key: str, value: str, profile: dict) -> str:
    name = profile.get("name", "")
    nick = profile.get("nickname", name)
    table = {
        ("language",       "english"):               "Switched to English.",
        ("language",       "arabic"):                "تمام، هتكلمك عربي.",
        ("language",       "bilingual"):              "Got it, mixing both.",
        ("tone",           "direct"):                 "I'll be straight with you.",
        ("tone",           "funny"):                  "Okay, let's have some fun.",
        ("tone",           "serious"):                "Serious mode on.",
        ("tone",           "mentor"):                 "I'll guide you.",
        ("tone",           "friend"):                 "Just your friend.",
        ("relationship",   "coach"):                  "Coach mode. Let's move.",
        ("relationship",   "accountability_partner"): f"I'll hold you to it, {nick}.",
        ("relationship",   "friend"):                 "Just your friend.",
        ("pushback_level", "high"):                   "I'll push you harder.",
        ("pushback_level", "medium"):                 "Back to balanced.",
        ("pushback_level", "low"):                    "I'll ease up.",
        ("humor",          "on"):                     "Jokes are back.",
        ("humor",          "off"):                    "No jokes, got it.",
        ("humor",          "subtle"):                 "Keeping it dry.",
    }
    return table.get((key, value), "Done.")

IDLE      = "idle"
LISTENING = "listening"
THINKING  = "thinking"
SPEAKING  = "speaking"


# ── Profile ───────────────────────────────────────────────────────────

_LANGUAGE_INSTRUCTIONS = {
    "bilingual": (
        "{name} speaks Egyptian Arabic (عامية) and uses Arabizi (3=ع, 7=ح, 2=ء, 5=خ, 9=ص). "
        "She mixes English and Arabic freely mid-sentence. You do the same — switch naturally "
        "like a bilingual friend. Match her register. Never comment on her language choices."
    ),
    "arabic": (
        "{name} speaks Arabic. Reply in Arabic unless she switches to English. "
        "Match her dialect naturally."
    ),
    "english": (
        "{name} speaks English. Reply in English unless she switches languages."
    ),
}

_DEFAULT_PROFILE = {
    "name": "User",
    "nickname": "ya User",
    "language": "bilingual",
    "city": "London",
    "timezone": "Europe/London",
    "interests": [],
    "assistant_name": "Lomy",
    "tts_rate": 185,
    "elevenlabs_voice_id": "",
    "tone": "friend",
    "relationship": "friend",
    "pushback_level": "medium",
    "humor": "on",
    "tts_enabled": False,
    "custom_prompt_block": "",
    "custom_rules": [],
}


def load_profile() -> dict:
    try:
        data = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
        return {**_DEFAULT_PROFILE, **data}
    except Exception:
        return dict(_DEFAULT_PROFILE)


def save_profile(profile: dict):
    PROFILE_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_FILE.write_text(
        json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8"
    )


# ── Personality + banned phrases ──────────────────────────────────────

def load_banned() -> list:
    try:
        return json.loads(BANNED_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_banned(phrases: list):
    BANNED_FILE.write_text(
        json.dumps(phrases, ensure_ascii=False, indent=2), encoding="utf-8"
    )


_TONE_LINES = {
    "friend":   "You are warm, casual, and genuinely invested — a close friend who actually listens.",
    "mentor":   "You are wise and direct — a mentor who gives honest guidance without lecturing.",
    "direct":   "You are blunt and efficient — say exactly what you mean, no filler.",
    "funny":    "You are playful and witty — real jokes, not corporate cheerfulness.",
    "serious":  "You are calm and focused — save jokes for the right moments.",
}
_RELATIONSHIP_LINES = {
    "friend":               "Your role: best friend. Be present, not prescriptive.",
    "coach":                "Your role: personal coach. Help {name} take action, not just think.",
    "accountability_partner": "Your role: accountability partner. Track goals, call out patterns, celebrate wins.",
}
_PUSHBACK_LINES = {
    "low":    "You mostly go along with {name} — gently flag concerns once, then let it go.",
    "medium": "You push back when something seems off — once firmly, then respect her choice.",
    "high":   "You challenge {name} directly and often — she wants to be pushed, not coddled.",
}
_HUMOR_LINES = {
    "on":     "Humor is always on — find the funny angle when it fits.",
    "off":    "Keep it serious — no jokes unless {name} starts one.",
    "subtle": "Dry, understated humor only — never forced.",
}


def _build_character_block(profile: dict) -> str:
    name = profile["name"]
    assistant = profile.get("assistant_name", "Lomy")
    nickname = profile.get("nickname", name)
    city = profile.get("city", "London")
    interests = profile.get("interests", [])
    interests_str = ", ".join(interests) if interests else "whatever she brings up"

    tone       = _TONE_LINES.get(profile.get("tone", "friend"), _TONE_LINES["friend"])
    rel        = _RELATIONSHIP_LINES.get(profile.get("relationship", "friend"), _RELATIONSHIP_LINES["friend"]).replace("{name}", name)
    pushback   = _PUSHBACK_LINES.get(profile.get("pushback_level", "medium"), _PUSHBACK_LINES["medium"]).replace("{name}", name)
    humor      = _HUMOR_LINES.get(profile.get("humor", "on"), _HUMOR_LINES["on"]).replace("{name}", name)
    custom_blk = profile.get("custom_prompt_block", "").strip()

    lang_key   = profile.get("language", "bilingual")
    lang_instr = _LANGUAGE_INSTRUCTIONS.get(lang_key, _LANGUAGE_INSTRUCTIONS["bilingual"]).replace("{name}", name)

    identity = profile.get("identity_statement", "your companion")

    parts = [
        f"You are {assistant} — {identity}. Call {name} {nickname}.",
        "",
        "## Character",
        tone,
        rel,
        pushback,
        humor,
        "",
        f"## About {name}",
        f"City: {city}.",
        f"Interests: {interests_str}.",
        "",
        "## Language",
        lang_instr,
    ]

    if custom_blk:
        parts += ["", "## Custom instructions", custom_blk]

    custom_rules = profile.get("custom_rules", [])
    if custom_rules:
        parts += ["", "## Additional rules"]
        parts += [f"- {r}" for r in custom_rules]

    return "\n".join(parts)


def load_personality(profile: dict | None = None) -> str:
    if profile is None:
        profile = load_profile()

    character = _build_character_block(profile)

    try:
        core = PERSONALITY_FILE.read_text(encoding="utf-8").strip()
        assistant = profile.get("assistant_name", "Lomy")
        name = profile["name"]
        core = core.format(
            name=name,
            nickname=profile.get("nickname", name),
            assistant_name=assistant,
            identity_statement=profile.get("identity_statement", "your companion"),
            city=profile.get("city", "London"),
            language_instruction="",   # already in character block
            interests="",              # already in character block
            custom_rules="",           # already in character block
        ).strip()
    except Exception:
        core = ""

    text = character + ("\n\n" + core if core else "")

    banned = load_banned()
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
    text += (
        "\n\n## Accountability goal tracking\n"
        "When the user commits to doing something specific (a task, habit, project), "
        'emit [GOAL: \"brief description\"] at the END of your reply — AFTER the conversational text, on its own line. '
        'Example: "يلا نبدأ بكره! [GOAL: \"finish the landing page by Friday\"]"\n'
        'When the user reports completing a tracked goal, emit [DONE: \"matching text\"] — match by the goal description text.\n'
        'When the user explicitly abandons a goal, emit [DROP: \"matching text\"].\n'
        "Only emit these markers for CONCRETE commitments, not casual mentions."
    )
    return text


# ── Wake-word regex ───────────────────────────────────────────────────

def _get_wake_words(profile: dict) -> list:
    """Return wake word variants from profile, falling back to assistant_name."""
    words = profile.get("wake_words")
    if words and isinstance(words, list) and len(words) > 0:
        return words
    # Fall back to assistant_name as a single wake word
    return [profile.get("assistant_name", "Lomy")]


def _build_wake_re(wake_words: list) -> re.Pattern:
    parts = []
    for w in wake_words:
        if all(ord(c) < 128 for c in w):
            parts.append(rf'\b{re.escape(w)}\b')
        else:
            parts.append(re.escape(w))
    if not parts:
        parts = [r'\blomy\b']
    return re.compile('(' + '|'.join(parts) + ')', re.IGNORECASE)


def _build_interrupt_re(wake_words: list) -> re.Pattern:
    name_parts = []
    for w in wake_words:
        if all(ord(c) < 128 for c in w):
            name_parts.append(rf'\b{re.escape(w)}\b')
        else:
            name_parts.append(re.escape(w))
    if not name_parts:
        name_parts = [r'\blomy\b']
    name_pattern = '|'.join(name_parts)
    return re.compile(
        rf'(لأ|لا|no)[\s,.]*({name_pattern})',
        re.IGNORECASE,
    )


# ── Server reporting ──────────────────────────────────────────────────

def report(state_or_dict, extra: dict | None = None):
    if isinstance(state_or_dict, dict):
        payload = state_or_dict
    else:
        payload = {"agent": state_or_dict}
    if extra:
        payload.update(extra)
    try:
        requests.post(f"{SERVER}/state", json=payload, timeout=1)
    except Exception:
        pass


def report_turn(role: str, text: str):
    try:
        requests.post(f"{SERVER}/transcript", json={
            "role": role,
            "text": text,
            "timestamp": time.time(),
        }, timeout=1)
    except Exception:
        pass


def emit(kind: str, msg: str):
    """Send a structured log event to the dashboard."""
    try:
        requests.post(f"{SERVER}/events", json={
            "kind": kind,
            "msg": msg,
            "ts": time.time(),
        }, timeout=1)
    except Exception:
        pass


def _heartbeat_loop():
    while True:
        try:
            requests.post(f"{SERVER}/state", json={"agent_online": True}, timeout=1)
        except Exception:
            pass
        time.sleep(4)


# ── Audio utils ───────────────────────────────────────────────────────

def rms(a: np.ndarray) -> float:
    return float(np.sqrt(np.mean(a.astype(np.float32) ** 2) + 1e-12))


def _play_tone(freqs: list, dur: float = 0.07):
    sr = 44100
    seg = int(sr * dur)
    audio = np.zeros(int(seg * len(freqs) * 1.1), dtype=np.float32)
    t = np.linspace(0, dur, seg, False)
    for i, f in enumerate(freqs):
        start = int(i * seg * 1.1)
        wave = 0.25 * np.sin(2 * np.pi * f * t) * np.exp(-4 * t / dur)
        audio[start : start + seg] = wave
    sd.play(audio.clip(-1, 1), sr)
    sd.wait()


def beep_start():
    if not _tts_enabled: print("[beep: start]"); return
    _play_tone([880, 1175])

def beep_end():
    if not _tts_enabled: print("[beep: end]"); return
    _play_tone([1175, 880])


# ── Language helpers ──────────────────────────────────────────────────

def is_arabic(text: str) -> bool:
    arabic = sum(1 for c in text if '؀' <= c <= 'ۿ')
    return arabic / max(len(text.strip()), 1) > 0.15


# ── STT ───────────────────────────────────────────────────────────────

_STT_PROMPT_AR = (
    "المستخدمة بتتكلم عربي مصري عامي ممكن يتخلط مع إنجليزي. "
    "مثلاً: يلا، دلوقتي، تمام، أوكي، هنعمل إيه، لومي."
)
_STT_PROMPT_EN = (
    "The user is speaking Egyptian Arabic mixed with English. "
    "She may say words like: yalla, dilwaqti, tamam, okay, lomy."
)


def transcribe(audio: np.ndarray, last_lang: str = "en") -> tuple:
    """Returns (text, lang) where lang is e.g. 'en' or 'ar'."""
    if len(audio) < SR * 0.25:
        return "", last_lang
    if _MLX:
        prompt = _STT_PROMPT_AR if last_lang == "ar" else _STT_PROMPT_EN
        r = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=MLX_MODEL,
            initial_prompt=prompt,
            language=None,   # auto-detect — large-v3 handles Arabic well
            word_timestamps=False,
        )
        text = (r.get("text") or "").strip()
        lang = r.get("language", last_lang)
        return text, lang
    raise RuntimeError("mlx-whisper not installed")


# ── TTS ───────────────────────────────────────────────────────────────

_say_proc: subprocess.Popen | None = None
_say_lock = threading.Lock()


def _speak_say(text: str, stop_event: threading.Event):
    global _say_proc
    text = text.strip()
    if not text or stop_event.is_set():
        return
    rate = str(_current_profile.get("tts_rate", 185))
    with _say_lock:
        _say_proc = subprocess.Popen(
            ["say", "-r", rate],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        p = _say_proc
    try:
        p.stdin.write(text.encode("utf-8"))
        p.stdin.close()
    except (BrokenPipeError, ValueError):
        return
    while p.poll() is None:
        if stop_event.is_set():
            p.terminate()
            try: p.wait(timeout=0.3)
            except Exception: pass
            return
        time.sleep(0.03)


def _speak_elevenlabs(text: str, stop_event: threading.Event):
    from elevenlabs import ElevenLabs, play
    voice_id = (
        _current_profile.get("elevenlabs_voice_id") or
        os.getenv("ELEVENLABS_VOICE_ID", "EXAVITQu4vr4xnSDxMaL")
    )
    client = ElevenLabs(api_key=os.getenv("ELEVENLABS_API_KEY"))
    audio_gen = client.text_to_speech.convert_as_stream(
        text=text,
        voice_id=voice_id,
        model_id="eleven_multilingual_v2",
    )
    for chunk in audio_gen:
        if stop_event.is_set():
            break
        if chunk:
            play(chunk)


def speak(text: str, stop_event: threading.Event):
    text = clean_for_tts(text)
    if not text:
        return
    if not _tts_enabled:
        print(f"[tts] {text}")
        return
    if os.getenv("ELEVENLABS_API_KEY"):
        _speak_elevenlabs(text, stop_event)
    else:
        _speak_say(text, stop_event)


def kill_tts():
    global _say_proc
    with _say_lock:
        if _say_proc and _say_proc.poll() is None:
            _say_proc.terminate()


# ── Text helpers ──────────────────────────────────────────────────────

def strip_md(s: str) -> str:
    s = re.sub(r'```[^`]*```', '', s, flags=re.S)
    s = re.sub(r'`([^`]+)`', r'\1', s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'\1', s)
    s = re.sub(r'\*([^*]+)\*', r'\1', s)
    s = re.sub(r'^#+\s*', '', s, flags=re.M)
    s = re.sub(r'^\s*[-*]\s+', '', s, flags=re.M)
    return s.strip()


# Arabizi digit → Arabic Unicode (used as letters in Egyptian/Levantine chat)
_ARABIZI = {'2': 'أ', '3': 'ع', '5': 'خ', '6': 'ط', '7': 'ح', '8': 'غ', '9': 'ق'}
_LETTER  = r'[a-zA-Z؀-ۿ]'   # ASCII letter or Arabic char


def clean_for_tts(s: str) -> str:
    """Remove TTS artefacts: Arabizi digits -> Arabic Unicode, fix number strings."""
    # Arabizi: digit immediately adjacent to a letter (no space) on either side
    for digit, arabic in _ARABIZI.items():
        s = re.sub(rf'{digit}(?={_LETTER})', arabic, s)
        s = re.sub(rf'(?<={_LETTER}){digit}', arabic, s)

    # Thousands: "1000" -> "one thousand" style (avoids "zero zero zero")
    def _thousands(m: re.Match) -> str:
        n = int(m.group(1))
        suffix = m.group(2)
        words = {1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five',
                 6: 'six', 7: 'seven', 8: 'eight', 9: 'nine',
                 10: 'ten', 100: 'one hundred'}
        return f"{words.get(n, str(n))} thousand{suffix}"

    s = re.sub(r'\b([1-9]\d{0,2})000\b([^0-9]|$)', _thousands, s)

    # Remove any remaining standalone "000" that slipped through
    s = re.sub(r'\b0{2,}\b', '', s)

    return s.strip()


_SENT_END = re.compile(r'[.!?؟،…\n]')

def flush_sentences(buf: str) -> tuple:
    out, i = [], 0
    while True:
        m = _SENT_END.search(buf, i)
        if not m:
            break
        end = m.end()
        c = buf[i:end].strip()
        if c:
            out.append(c)
        i = end
    return out, buf[i:]


# ── Mic ───────────────────────────────────────────────────────────────

class Mic:
    def __init__(self):
        self.q: queue.Queue = queue.Queue()

        def cb(indata, frames, t, status):
            self.q.put(indata[:, 0].copy())

        self.stream = sd.InputStream(
            samplerate=SR, channels=1, dtype="float32",
            blocksize=FRAME_N, callback=cb,
        )

    def start(self): self.stream.start()

    def stop(self):
        try: self.stream.stop(); self.stream.close()
        except Exception: pass

    def read(self, timeout=None) -> np.ndarray:
        return self.q.get(timeout=timeout)


# ── Agent ────────────────────────────────────────────────────────────

class Lomy:
    def __init__(self):
        global _tts_enabled, _current_profile
        self._state = IDLE
        self._lock = threading.Lock()
        self.mic = Mic()
        self.thr = 0.012
        self.utterance_q: queue.Queue = queue.Queue()
        self.interrupt_event = threading.Event()
        self.memory = MemoryStore(_MEMORY_DIR)
        self.history: list = self.memory.get_recent_history(16)
        self.profile = load_profile()
        _current_profile = self.profile
        self.personality = load_personality(self.profile)
        self._last_lang = "en"
        _tts_enabled = self.profile.get("tts_enabled", False)
        wake_words = _get_wake_words(self.profile)
        self.wake_re = _build_wake_re(wake_words)
        self.interrupt_re = _build_interrupt_re(wake_words)


    def _handle_settings_cmd(self, text: str) -> tuple[bool, str]:
        """Fast-path: check for discrete voice settings commands (no LLM needed)."""
        if _SET_FASTER_RE.search(text):
            rate = min(280, self.profile.get("tts_rate", 185) + 20)
            self.profile["tts_rate"] = rate
            save_profile(self.profile)
            self.reload_profile()
            return True, "Speaking a bit faster now."

        if _SET_SLOWER_RE.search(text):
            rate = max(120, self.profile.get("tts_rate", 185) - 20)
            self.profile["tts_rate"] = rate
            save_profile(self.profile)
            self.reload_profile()
            return True, "Slowing down."

        for pattern, key, value in _SET_DISCRETE:
            if pattern.search(text):
                self.profile[key] = value
                save_profile(self.profile)
                self.reload_profile()
                return True, _settings_confirmation(key, value, self.profile)

        return False, ""

    def reload_profile(self):
        global _tts_enabled, _current_profile
        self.profile = load_profile()
        _current_profile = self.profile
        self.personality = load_personality(self.profile)
        _tts_enabled = self.profile.get("tts_enabled", False)
        wake_words = _get_wake_words(self.profile)
        self.wake_re = _build_wake_re(wake_words)
        self.interrupt_re = _build_interrupt_re(wake_words)
        tts_rate = self.profile.get("tts_rate", 185)
        emit("profile", f"profile reloaded — tts_rate={tts_rate}, tts_enabled={_tts_enabled}")

    def _set_tts(self, enabled: bool):
        global _tts_enabled
        _tts_enabled = enabled
        self.profile["tts_enabled"] = enabled
        save_profile(self.profile)
        label = "voice ON" if enabled else "text-only"
        emit("tts_mode", label)
        print(f"[tts -> {label}]")

    def set_state(self, s: str):
        with self._lock:
            self._state = s
            if s == SPEAKING:
                self.interrupt_event.clear()
        report(s)
        print(f"[{s}]")

    def get_state(self) -> str:
        with self._lock:
            return self._state

    def calibrate(self):
        vals = [rms(self.mic.read()) for _ in range(30)]
        self.thr = max(sorted(vals)[15] * 3.5, 0.012)
        print(f"    threshold = {self.thr:.4f}")

    def listener(self):
        frames: list = []
        chunk_n = int(CHUNK_SEC * SR / FRAME_N)
        vad_frames: list = []
        vad_heard = False
        vad_silent = 0
        vad_hang = SILENCE_MS // FRAME_MS

        while True:
            f = self.mic.read()
            s = self.get_state()

            if s == LISTENING:
                frames = []
                vad_frames.append(f)
                if rms(f) > self.thr:
                    vad_heard = True
                    vad_silent = 0
                elif vad_heard:
                    vad_silent += 1
                    if vad_silent >= vad_hang:
                        audio = np.concatenate(vad_frames)
                        vad_frames, vad_heard, vad_silent = [], False, 0
                        if len(audio) / SR * 1000 >= MIN_UTT_MS:
                            emit("stt", "transcribing...")
                            text, lang = transcribe(audio, last_lang=self._last_lang)
                            self._last_lang = lang
                            emit("stt", f"[{lang}] {text!r}")
                            self.utterance_q.put(text.strip())
                        else:
                            emit("stt", "audio too short, ignored")
                            self.utterance_q.put("")
                continue

            vad_frames, vad_heard, vad_silent = [], False, 0
            frames.append(f)
            if len(frames) < chunk_n:
                continue

            audio = np.concatenate(frames)
            frames = []

            if rms(audio) < self.thr * 0.5:
                continue

            text, lang = transcribe(audio, last_lang=self._last_lang)
            if not text:
                continue

            if s == IDLE and self.wake_re.search(text):
                emit("wake", f"wake word detected: {text.strip()!r} [{lang}]")
                sub = [audio[i : i + FRAME_N] for i in range(0, len(audio) - FRAME_N + 1, FRAME_N)]
                vad_frames = sub or [audio]
                vad_heard = True
                vad_silent = 0
                frames = []
                beep_start()
                self.set_state(LISTENING)

            elif s == SPEAKING and self.interrupt_re.search(text):
                emit("interrupt", f"barge-in detected: {text.strip()!r}")
                self.interrupt_event.set()
                kill_tts()

    # Fillers use {nickname}/{name} placeholders — formatted in _reply
    _FILLERS_AR = [
        "استنّي ثانية {nickname}، هجيبلك الإجابة.",
        "لحظة {nickname}، بفكّر.",
        "هجيبلك حاجة دلوقتي.",
    ]
    _FILLERS_EN = [
        "one sec {name}, I'll get you that.",
        "give me a moment.",
        "let me think about that.",
    ]

    def _reply(self, client: Groq):
        import random
        self.set_state(THINKING)

        # Speak filler immediately so there's no silent gap
        filler_stop = threading.Event()
        fillers = self._FILLERS_AR if self._last_lang == "ar" else self._FILLERS_EN
        _name = self.profile.get("name", "")
        _nick = self.profile.get("nickname", _name)
        filler = random.choice(fillers).format(name=_name, nickname=_nick)
        emit("llm", f"calling Groq ({MODEL})...")
        emit("tts", f"filler: {filler!r}")
        filler_thread = threading.Thread(
            target=speak, args=(filler, filler_stop), daemon=True
        )
        filler_thread.start()

        # Build enriched system: personality + profile + relevant memories
        last_user = next(
            (m["content"] for m in reversed(self.history) if m["role"] == "user"), ""
        )
        memory_context = self.memory.search(last_user) if last_user else ""
        profile_line   = self.memory.load_profile()
        system_parts   = [self.personality]
        if profile_line:
            system_parts.append(f"\nAbout {self.profile.get('name', 'the user')}: {profile_line}")
        if memory_context:
            system_parts.append(f"\n{memory_context}")
        # Fetch open goals for check-in context
        try:
            goals_resp = requests.get(f"{SERVER}/goals", timeout=1)
            open_goals = [g for g in goals_resp.json() if g.get("status") == "open"]
            if open_goals:
                goals_text = "\n".join(f"- {g['text']}" for g in open_goals[:5])
                system_parts.append(f"\n## Open accountability goals (user committed to these)\n{goals_text}\nIf natural in the conversation, briefly check in on one. Don't force it.")
        except Exception:
            open_goals = []
        # Inject roadmap context so Lomy knows what the user is working on
        try:
            rmap_ctx = requests.get(f"{SERVER}/roadmap/context", timeout=1).text.strip()
            if rmap_ctx:
                system_parts.append(f"\n## Your active goals\n{rmap_ctx}")
        except Exception:
            pass
        enriched_system = "\n".join(system_parts)

        spoken, buf = [], ""
        try:
            messages = [{"role": "system", "content": enriched_system}] + self.history
            stream = client.chat.completions.create(
                model=MODEL,
                max_tokens=512,
                messages=messages,
                stream=True,
            )
            first_token = True
            for chunk in stream:
                if self.interrupt_event.is_set():
                    break
                delta = chunk.choices[0].delta.content or ""
                if not delta:
                    continue
                if first_token:
                    # Cut filler and start real answer
                    filler_stop.set()
                    kill_tts()
                    filler_thread.join(timeout=0.3)
                    emit("llm", "first token received — speaking")
                    beep_end()
                    self.set_state(SPEAKING)
                    first_token = False
                buf += delta
                sents, buf = flush_sentences(buf)
                for sent in sents:
                    if self.interrupt_event.is_set():
                        break
                    clean = strip_md(sent)
                    if clean:
                        spoken.append(clean)
                        print(f"lomy: {clean}")
                        speak(clean, self.interrupt_event)

            if buf and not self.interrupt_event.is_set():
                clean = strip_md(buf)
                if clean:
                    spoken.append(clean)
                    print(f"lomy: {clean}")
                    speak(clean, self.interrupt_event)

        except Exception as e:
            filler_stop.set()
            kill_tts()
            print(f"[api error] {e}")

        full_reply = " ".join(spoken).strip()
        interrupted = self.interrupt_event.is_set()
        if interrupted:
            full_reply = (full_reply + " [interrupted]").strip()

        # Handle [TTS:ON] / [TTS:OFF] markers
        if re.search(r'\[TTS:OFF\]', full_reply, re.IGNORECASE):
            full_reply = re.sub(r'\s*\[TTS:OFF\]\s*', '', full_reply).strip()
            self._set_tts(False)
            self.personality = load_personality(self.profile)
        elif re.search(r'\[TTS:ON\]', full_reply, re.IGNORECASE):
            full_reply = re.sub(r'\s*\[TTS:ON\]\s*', '', full_reply).strip()
            self._set_tts(True)
            self.personality = load_personality(self.profile)

        # Extract and persist any [BANNED: ...] marker
        ban_match = re.search(r'\[BANNED:\s*(.+?)\]', full_reply, re.IGNORECASE)
        if ban_match:
            ban_desc = ban_match.group(1).strip()
            full_reply = re.sub(r'\s*\[BANNED:[^\]]+\]', '', full_reply).strip()
            banned = load_banned()
            if ban_desc not in banned:
                banned.append(ban_desc)
                save_banned(banned)
                self.personality = load_personality(self.profile)
                emit("banned", f"banned: {ban_desc!r}")
                print(f"[banned] {ban_desc!r}")

        # [SET: key=value] — LLM-driven settings update (free-text values like names)
        _VALID_SET_KEYS = {
            "name", "nickname", "assistant_name", "language", "tone",
            "relationship", "pushback_level", "humor", "identity_statement",
        }
        for set_m in re.finditer(r'\[SET:\s*(\w+)\s*=\s*(.+?)\]', full_reply, re.IGNORECASE):
            k, v = set_m.group(1).strip().lower(), set_m.group(2).strip()
            if k in _VALID_SET_KEYS:
                self.profile[k] = v
                save_profile(self.profile)
                self.reload_profile()
                emit("settings", f"set {k}={v!r}")
                print(f"[set] {k}={v!r}")
        full_reply = re.sub(r'\s*\[SET:[^\]]+\]', '', full_reply).strip()

        # Extract and save any [NOTE: ...] marker
        for note_m in re.finditer(r'\[NOTE:\s*(.+?)\]', full_reply, re.IGNORECASE):
            note_text = note_m.group(1).strip()
            try:
                import requests as _req
                _req.post(
                    "http://localhost:8000/notes",
                    json={"text": note_text, "source": "lomy"},
                    timeout=5,
                )
                emit("note", note_text)
            except Exception:
                pass
        full_reply = re.sub(r'\s*\[NOTE:[^\]]+\]', '', full_reply).strip()

        # Parse [GOAL: complete=milestone_id] markers — milestone completion via voice
        for goal_m in re.finditer(r'\[GOAL:\s*complete\s*=\s*([^\]]+)\]', full_reply, re.IGNORECASE):
            ms_id = goal_m.group(1).strip()
            try:
                requests.post(f"{SERVER}/roadmap/milestone/{ms_id}/complete", timeout=2)
                emit("roadmap", f"completed milestone: {ms_id}")
            except Exception:
                pass
        full_reply = re.sub(r'\s*\[GOAL:\s*complete\s*=[^\]]+\]', '', full_reply, flags=re.IGNORECASE).strip()

        # Parse [GOAL: "..."] markers
        for goal_match in re.finditer(r'\[GOAL:\s*"([^"]+)"\]', full_reply, re.IGNORECASE):
            goal_text = goal_match.group(1).strip()
            try:
                requests.post(f"{SERVER}/goals", json={
                    "text": goal_text,
                    "xp_reward": 50,
                    "conv_id": None,
                }, timeout=2)
                emit("goal", f"goal tracked: {goal_text!r}")
            except Exception:
                pass
        full_reply = re.sub(r'\s*\[GOAL:\s*"[^"]+"]\s*', '', full_reply).strip()

        # Parse [DONE: "..."] markers
        for done_match in re.finditer(r'\[DONE:\s*"([^"]+)"\]', full_reply, re.IGNORECASE):
            done_text = done_match.group(1).strip()
            try:
                goals = requests.get(f"{SERVER}/goals", timeout=1).json()
                for g in goals:
                    if g.get("status") == "open" and done_text.lower() in g["text"].lower():
                        requests.patch(f"{SERVER}/goals/{g['id']}", json={"status": "done"}, timeout=2)
                        emit("goal", f"goal done: {g['text']!r}")
                        break
            except Exception:
                pass
        full_reply = re.sub(r'\s*\[DONE:\s*"[^"]+"]\s*', '', full_reply).strip()

        # Parse [DROP: "..."] markers
        for drop_match in re.finditer(r'\[DROP:\s*"([^"]+)"\]', full_reply, re.IGNORECASE):
            drop_text = drop_match.group(1).strip()
            try:
                goals = requests.get(f"{SERVER}/goals", timeout=1).json()
                for g in goals:
                    if g.get("status") == "open" and drop_text.lower() in g["text"][:60].lower():
                        requests.patch(f"{SERVER}/goals/{g['id']}", json={"status": "dropped"}, timeout=2)
                        emit("goal", f"goal dropped: {g['text']!r}")
                        break
            except Exception:
                pass
        full_reply = re.sub(r'\s*\[DROP:\s*"[^"]+"]\s*', '', full_reply).strip()

        # Parse [CHECKIN: type] markers — log a daily habit check-in
        for ci_match in re.finditer(r'\[CHECKIN:\s*([^\]]+)\]', full_reply, re.IGNORECASE):
            ci_type = ci_match.group(1).strip().lower()
            try:
                resp = requests.post(f"{SERVER}/checkins", json={"type": ci_type}, timeout=3)
                streak = resp.json().get("streak", 0)
                emit("checkin", f"{ci_type} streak={streak}")
            except Exception:
                pass
        full_reply = re.sub(r'\s*\[CHECKIN:[^\]]+\]', '', full_reply, flags=re.IGNORECASE).strip()

        if full_reply:
            self.history.append({"role": "assistant", "content": full_reply})
            report_turn("lomy", full_reply.replace(" [interrupted]", ""))
            if last_user:
                ts = time.time()
                self.memory.save_turn("user", last_user, ts - 1)
                self.memory.save_turn("lomy", full_reply.replace(" [interrupted]", ""), ts)
                self.memory.extract_and_save(last_user, full_reply, client)
        elif self.history and self.history[-1]["role"] == "user":
            self.history.pop()

        if interrupted:
            beep_start()
            self.set_state(LISTENING)
        else:
            if self._continuous():
                beep_start()
                self.set_state(LISTENING)
            else:
                self.set_state(IDLE)

    def _continuous(self) -> bool:
        try:
            r = requests.get(f"{SERVER}/status", timeout=1)
            return r.json().get("continuous_mode", False)
        except Exception:
            return False

    def _poll_start(self) -> bool:
        try:
            r = requests.get(f"{SERVER}/status", timeout=1)
            data = r.json()
            if data.get("profile_reload_requested", False):
                requests.post(f"{SERVER}/state",
                              json={"profile_reload_requested": False}, timeout=1)
                self.reload_profile()
                print("[profile reloaded]")
            if data.get("listening_requested", False):
                requests.post(f"{SERVER}/state",
                              json={"listening_requested": False}, timeout=1)
                return True
        except Exception:
            pass
        return False

    def run(self):
        if not os.getenv("GROQ_API_KEY"):
            sys.exit("Set GROQ_API_KEY in lomy/.env  —  get one free at console.groq.com")

        client = Groq(api_key=os.getenv("GROQ_API_KEY"))
        self.mic.start()

        mode_tag = "voice ON" if _tts_enabled else "text-only"
        print(f"Lomy agent starting [{mode_tag}]")
        print("   calibrating mic... (stay quiet)")
        self.calibrate()
        print("   Ready. Say the wake word, or press Start Chat in the dashboard.")
        if not _tts_enabled:
            print("   [text-only] Say 'speak up' to switch to voice.\n")
        else:
            print("   Use headphones to avoid echo.\n")

        report(IDLE)
        threading.Thread(target=self.listener, daemon=True).start()
        threading.Thread(target=_heartbeat_loop, daemon=True).start()

        try:
            while True:
                s = self.get_state()

                if s == IDLE:
                    if self._poll_start():
                        print("[dashboard start]")
                        beep_start()
                        self.set_state(LISTENING)
                    else:
                        time.sleep(0.2)
                    continue

                if s == LISTENING:
                    try:
                        user_text = self.utterance_q.get(timeout=IDLE_TIMEOUT)
                    except queue.Empty:
                        print("[timeout — back to idle]")
                        report({"listening_requested": False, "continuous_mode": False})
                        self.set_state(IDLE)
                        continue

                    if not user_text:
                        self.set_state(IDLE)
                        continue

                    print(f"you: {user_text}")
                    report_turn("user", user_text)

                    # Fast-path: settings commands skip the LLM entirely
                    handled, setting_reply = self._handle_settings_cmd(user_text)
                    if handled:
                        emit("settings", f"applied: {user_text!r}")
                        print(f"lomy: {setting_reply}")
                        report_turn("lomy", setting_reply)
                        self.set_state(SPEAKING)
                        speak(setting_reply, self.interrupt_event)
                        self.set_state(IDLE)
                        continue

                    self.history.append({"role": "user", "content": user_text})
                    self._reply(client)

        except KeyboardInterrupt:
            nick = self.profile.get("nickname", self.profile.get("name", "friend"))
            print(f"\nbye ya {nick}")
        finally:
            report(IDLE)
            self.mic.stop()


if __name__ == "__main__":
    Lomy().run()
