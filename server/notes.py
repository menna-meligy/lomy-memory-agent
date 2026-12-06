"""LOMY Notes — auto-categorized note storage."""
import json
import os
import threading
import time
import uuid
from pathlib import Path

_lock = threading.Lock()

DATA_DIR   = Path(__file__).parent.parent / "data"
NOTES_FILE = DATA_DIR / "notes.json"

CATEGORIES = [
    "💡 Ideas",
    "✅ Tasks",
    "📚 Learnings",
    "🎯 Goals",
    "💬 Insights",
    "🔧 Tech",
    "💼 Work",
    "❤️ Personal",
]

_CAT_LIST = "\n".join(f"- {c}" for c in CATEGORIES)


# ── Persistence ────────────────────────────────────────────────────────

def _load() -> list:
    try:
        return json.loads(NOTES_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save(notes: list):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = NOTES_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(NOTES_FILE)  # atomic on same filesystem


# ── Categorization ─────────────────────────────────────────────────────

def _categorize(note_id: str, text: str, groq_key: str, on_done):
    """Calls Groq in a background thread; calls on_done(note_id, category, tags, summary)."""
    def _run():
        try:
            import requests
            resp = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {groq_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "llama-3.3-70b-versatile",
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are a note categorizer. Given a note, return JSON with:\n"
                                '{"category": "<one of the list>", "tags": ["tag1","tag2"], "summary": "<10 words max>"}\n\n'
                                "Categories (pick exactly one):\n"
                                f"{_CAT_LIST}\n\n"
                                "Rules:\n"
                                "- tags: 2-3 short lowercase words, no #\n"
                                "- summary: one short sentence, omit if note is already short (<12 words)\n"
                                "- Return ONLY valid JSON, no markdown fences."
                            ),
                        },
                        {"role": "user", "content": text},
                    ],
                    "max_tokens": 80,
                    "temperature": 0.1,
                },
                timeout=12,
            )
            if resp.ok:
                raw = resp.json()["choices"][0]["message"]["content"].strip()
                # Strip accidental markdown fences
                if raw.startswith("```"):
                    raw = raw.split("```")[1].lstrip("json").strip()
                data = json.loads(raw)
                cat  = data.get("category", CATEGORIES[0])
                # Validate against allowed list; fall back to first
                if cat not in CATEGORIES:
                    cat = next((c for c in CATEGORIES if c in cat), CATEGORIES[0])
                tags    = data.get("tags", [])[:3]
                summary = data.get("summary", "")
                on_done(note_id, cat, tags, summary)
                return
        except Exception as exc:
            print(f"[notes] categorize error: {exc}")
            on_done(note_id, CATEGORIES[0], [], "")

    threading.Thread(target=_run, daemon=True).start()


# ── Public API ─────────────────────────────────────────────────────────

def create_note(text: str, source: str = "manual", user_id: str = "") -> dict:
    """Create a note synchronously. Category arrives async via update_note_category."""
    note = {
        "id":         str(uuid.uuid4()),
        "text":       text.strip(),
        "category":   "",
        "tags":       [],
        "summary":    "",
        "source":     source,
        "user_id":    user_id,
        "created_at": time.time(),
    }
    with _lock:
        notes = _load()
        notes.insert(0, note)
        _save(notes)
    return note


def update_note_category(note_id: str, category: str, tags: list, summary: str):
    with _lock:
        notes = _load()
        for n in notes:
            if n["id"] == note_id:
                n["category"] = category
                n["tags"]     = tags
                n["summary"]  = summary
                break
        _save(notes)


def delete_note(note_id: str, user_id: str = "") -> bool:
    with _lock:
        notes  = _load()
        before = len(notes)
        notes  = [
            n for n in notes
            if not (n["id"] == note_id and (not user_id or n.get("user_id", "") == user_id))
        ]
        if len(notes) == before:
            return False
        _save(notes)
    return True


def update_note_text(note_id: str, text: str, user_id: str = "") -> dict | None:
    with _lock:
        notes = _load()
        for n in notes:
            if n["id"] == note_id:
                if user_id and n.get("user_id", "") != user_id:
                    return None
                n["text"]     = text.strip()
                n["category"] = ""
                n["tags"]     = []
                n["summary"]  = ""
                _save(notes)
                return n
    return None


def list_notes(user_id: str = "") -> list:
    notes = _load()
    if user_id:
        notes = [n for n in notes if n.get("user_id", "") == user_id]
    return notes


def categorize_async(note_id: str, text: str, on_done):
    groq_key = os.getenv("GROQ_API_KEY", "")
    if not groq_key:
        on_done(note_id, CATEGORIES[0], [], "")
        return
    _categorize(note_id, text, groq_key, on_done)
