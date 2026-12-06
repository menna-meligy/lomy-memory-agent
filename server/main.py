"""LOMY Server — FastAPI bridge between voice agent and dashboard."""
import asyncio
import json
import os
import sys
import time
import uuid
from datetime import date
from pathlib import Path
from typing import Any

# Allow importing agent modules (memory.py lives in ../agent/)
sys.path.insert(0, str(Path(__file__).parent.parent / "agent"))

import requests as http_requests
from dotenv import load_dotenv
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

import auth as _auth
import notes as _notes

load_dotenv()

app = FastAPI(title="LOMY Server", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Chat persistence (daily flat files — kept for backward compat) ─────

CHATS_DIR = Path(__file__).parent.parent / "data" / "chats"
CHATS_DIR.mkdir(parents=True, exist_ok=True)


def _today_file() -> Path:
    return CHATS_DIR / f"{date.today().isoformat()}.json"


def _load_today() -> list:
    f = _today_file()
    if f.exists():
        try:
            return json.loads(f.read_text())
        except Exception:
            return []
    return []


def _save_message(msg: dict):
    f = _today_file()
    msgs = _load_today()
    msgs.append(msg)
    f.write_text(json.dumps(msgs, ensure_ascii=False, indent=2))


# ── Conversation persistence ───────────────────────────────────────────

CONVS_DIR = Path(__file__).parent.parent / "data" / "conversations"
CONVS_DIR.mkdir(parents=True, exist_ok=True)
CONVS_INDEX = CONVS_DIR / "_index.json"


def _load_index(user_id: str = "") -> list:
    if CONVS_INDEX.exists():
        try:
            all_entries = json.loads(CONVS_INDEX.read_text())
            if user_id:
                return [e for e in all_entries if e.get("user_id") == user_id]
            return all_entries
        except Exception:
            return []
    return []


def _save_index(index: list):
    CONVS_INDEX.write_text(json.dumps(index, ensure_ascii=False, indent=2))


def _conv_file(conv_id: str) -> Path:
    return CONVS_DIR / f"{conv_id}.json"


def _load_conv(conv_id: str) -> dict | None:
    f = _conv_file(conv_id)
    if f.exists():
        try:
            return json.loads(f.read_text())
        except Exception:
            return None
    return None


def _save_conv(conv: dict):
    conv["updated_at"] = time.time()
    _conv_file(conv["id"]).write_text(json.dumps(conv, ensure_ascii=False, indent=2))
    index = _load_index()
    entry = {
        "id": conv["id"],
        "user_id": conv.get("user_id", ""),
        "title": conv["title"],
        "created_at": conv["created_at"],
        "updated_at": conv["updated_at"],
        "message_count": len(conv.get("messages", [])),
    }
    for i, e in enumerate(index):
        if e["id"] == conv["id"]:
            index[i] = entry
            _save_index(index)
            return
    index.insert(0, entry)
    _save_index(index)


def _new_conversation(user_id: str = "") -> dict:
    import secrets as _sec
    conv_id = f"conv_{int(time.time() * 1000)}_{_sec.token_hex(4)}"
    conv = {
        "id": conv_id,
        "user_id": user_id,
        "title": "New Conversation",
        "created_at": time.time(),
        "updated_at": time.time(),
        "messages": [],
    }
    _save_conv(conv)
    return conv


# Title generation via Groq (runs in thread pool, doesn't block event loop)
async def _generate_title(conv_id: str, messages: list):
    api_key = os.getenv("GROQ_API_KEY", "")
    if not api_key:
        return

    def _call():
        snippet = "\n".join(
            f"{m['role']}: {m['text'][:120]}" for m in messages[:6]
        )
        try:
            resp = http_requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "llama-3.3-70b-versatile",
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Generate a 3-5 word title for this conversation. "
                                "Use the dominant language spoken (Arabic or English). "
                                "Return ONLY the title — no quotes, no punctuation."
                            ),
                        },
                        {"role": "user", "content": snippet},
                    ],
                    "max_tokens": 20,
                    "temperature": 0.3,
                },
                timeout=12,
            )
            if resp.ok:
                return resp.json()["choices"][0]["message"]["content"].strip().strip("\"'")
        except Exception:
            pass
        return None

    title = await asyncio.to_thread(_call)
    if not title:
        return

    conv = _load_conv(conv_id)
    if conv and conv["title"] == "New Conversation":
        conv["title"] = title
        _save_conv(conv)
        await broadcast({
            "type": "conversation_update",
            "data": {"id": conv_id, "title": title, "updated_at": conv["updated_at"]},
        })


# ── Roadmap persistence ───────────────────────────────────────────────

ROADMAP_FILE = Path(__file__).parent.parent / "data" / "roadmap.json"

_ROADMAP_DEFAULT: dict = {
    "user_name": "User",
    "user_level": 1,
    "user_xp": 100,
    "user_xp_next": 500,
    "goals": [
        {
            "id": "lomy",
            "name": "Ship LOMY v1",
            "emoji": "🍋",
            "levels": [
                {"id": "lomy-0", "name": "Phase 0 — Scaffold",              "status": "completed", "xp": 100, "completed_at": None},
                {"id": "lomy-1", "name": "Phase 1 — Voice Loop",             "status": "completed", "xp": 200, "completed_at": None},
                {"id": "lomy-2", "name": "Phase 3 — Bilingual Arabic",       "status": "current",   "xp": 150, "completed_at": None},
                {"id": "lomy-3", "name": "Phase 4 — Persistent Memory",      "status": "locked",    "xp": 250, "completed_at": None},
                {"id": "lomy-4", "name": "Phase 5 — Live Dashboard",         "status": "locked",    "xp": 200, "completed_at": None},
                {"id": "lomy-5", "name": "Phase 6 — Auto-categorized Notes", "status": "locked",    "xp": 100, "completed_at": None},
                {"id": "lomy-6", "name": "Phase 7 — Accountability Skills",  "status": "locked",    "xp": 300, "completed_at": None},
                {"id": "lomy-7", "name": "Phase 8 — Gamified Roadmap",       "status": "locked",    "xp": 400, "completed_at": None},
            ],
        },
        {
            "id": "faith",
            "name": "5 prayers daily — 30 days",
            "emoji": "🕌",
            "levels": [
                {"id": "faith-1", "name": "Week 1",        "status": "locked", "xp": 50,  "completed_at": None},
                {"id": "faith-2", "name": "Week 2",        "status": "locked", "xp": 50,  "completed_at": None},
                {"id": "faith-3", "name": "Week 3",        "status": "locked", "xp": 50,  "completed_at": None},
                {"id": "faith-4", "name": "Week 4",        "status": "locked", "xp": 50,  "completed_at": None},
                {"id": "faith-5", "name": "Final 10 days", "status": "locked", "xp": 100, "completed_at": None},
            ],
        },
    ],
}


def _load_roadmap() -> dict:
    try:
        data = json.loads(ROADMAP_FILE.read_text(encoding="utf-8"))
        return data
    except Exception:
        return dict(_ROADMAP_DEFAULT)


def _save_roadmap():
    ROADMAP_FILE.parent.mkdir(parents=True, exist_ok=True)
    ROADMAP_FILE.write_text(
        json.dumps(_roadmap, ensure_ascii=False, indent=2), encoding="utf-8"
    )


# ── Checkins / Streak persistence ────────────────────────────────────

_DATA_DIR = Path(__file__).parent.parent / "data"
CHECKINS_FILE = _DATA_DIR / "checkins.json"


def _load_checkins() -> list:
    try:
        return json.loads(CHECKINS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_checkins(checkins: list):
    _DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CHECKINS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(checkins, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(CHECKINS_FILE)


def _compute_streak(ctype: str) -> int:
    """Count consecutive days ending today (or yesterday) with a check-in of ctype."""
    dates = {c["date"] for c in _load_checkins() if c.get("type") == ctype}
    if not dates:
        return 0
    streak = 0
    d = date.today()
    while d.isoformat() in dates:
        streak += 1
        d = date.fromordinal(d.toordinal() - 1)
    if streak == 0:
        # Check if streak ended yesterday (still valid, not broken today yet)
        d = date.fromordinal(date.today().toordinal() - 1)
        while d.isoformat() in dates:
            streak += 1
            d = date.fromordinal(d.toordinal() - 1)
    return streak


# ── Goals persistence ─────────────────────────────────────────────────

GOALS_FILE = Path(__file__).parent.parent / "data" / "goals.json"


def _load_goals() -> list:
    try:
        return json.loads(GOALS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_goals(goals: list):
    GOALS_FILE.write_text(json.dumps(goals, ensure_ascii=False, indent=2))


# ── State ─────────────────────────────────────────────────────────────

_state: dict[str, Any] = {
    "agent": "idle",
    "muted": False,
    "phase": "3-bilingual",
    "today_conversations": 0,
    "prayer_streak": _compute_streak("prayer"),
    "xp": 100,
    "level": 1,
    "continuous_mode": False,
    "listening_requested": False,
    "agent_online": False,
    "agent_last_seen": None,
}

_transcript: list[dict] = _load_today()
_events: list[dict] = []

_roadmap_file_existed = ROADMAP_FILE.exists()

# Load roadmap from file (or seed from default and save)
_roadmap: dict = _load_roadmap()
if not _roadmap_file_existed:
    # First run: sync user_name from profile before saving
    try:
        _roadmap["user_name"] = json.loads(
            (Path(__file__).parent.parent / "data" / "profile.json").read_text(encoding="utf-8")
        ).get("name", "User")
    except Exception:
        pass
    _save_roadmap()

_ws_clients: list[WebSocket] = []
_ws_user_map: dict[int, str] = {}  # id(ws) -> user_id
_main_loop: asyncio.AbstractEventLoop | None = None  # set on first WS connect

# Active conversation being recorded (None = no session started yet)
_current_conv: dict | None = None
# Track which convs already had title generated
_title_gen_done: set[str] = set()


# ── Broadcast ─────────────────────────────────────────────────────────

async def broadcast(event: dict):
    dead = []
    for ws in _ws_clients:
        try:
            await ws.send_json(event)
        except Exception:
            dead.append(ws)
    for ws in dead:
        if ws in _ws_clients:
            _ws_clients.remove(ws)


async def broadcast_to_user(user_id: str, event: dict):
    """Send event only to WS connections belonging to a specific user."""
    dead = []
    for ws in _ws_clients:
        if _ws_user_map.get(id(ws), "") != user_id:
            continue
        try:
            await ws.send_json(event)
        except Exception:
            dead.append(ws)
    for ws in dead:
        if ws in _ws_clients:
            _ws_clients.remove(ws)
        _ws_user_map.pop(id(ws), None)


# ── Endpoints ─────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"ok": True, "phase": _state["phase"]}


@app.get("/status")
async def status():
    return _state


@app.post("/state")
async def update_state(update: dict):
    if update.get("agent_online"):
        _state["agent_online"] = True
        _state["agent_last_seen"] = time.time()
        return {"ok": True}
    _state.update(update)
    await broadcast({"type": "state_update", "data": _state})
    return {"ok": True}


@app.get("/events")
async def get_events():
    return _events[-50:]


@app.post("/events")
async def add_event(evt: dict):
    evt.setdefault("ts", time.time())
    _events.append(evt)
    if len(_events) > 100:
        _events.pop(0)
    await broadcast({"type": "event", "data": evt})
    return {"ok": True}


@app.get("/transcript")
async def get_transcript(limit: int = 100):
    return _transcript[-limit:]


@app.post("/transcript")
async def add_transcript(msg: dict):
    global _current_conv
    msg.setdefault("timestamp", time.time())
    _transcript.append(msg)
    if len(_transcript) > 500:
        _transcript.pop(0)
    if msg.get("role") == "user":
        _state["today_conversations"] = _state.get("today_conversations", 0) + 1
    _save_message(msg)
    await broadcast({"type": "transcript", "data": msg})

    # Auto-create a conversation if the agent sends a message without one
    if _current_conv is None:
        _current_conv = _new_conversation()
        await broadcast({
            "type": "conversation_new",
            "data": {
                "id": _current_conv["id"],
                "title": _current_conv["title"],
                "created_at": _current_conv["created_at"],
                "updated_at": _current_conv["updated_at"],
                "message_count": 0,
            },
        })

    # Add to active conversation
    if _current_conv is not None:
        _current_conv["messages"].append(msg)
        _save_conv(_current_conv)
        await broadcast({
            "type": "conversation_update",
            "data": {
                "id": _current_conv["id"],
                "title": _current_conv["title"],
                "updated_at": _current_conv["updated_at"],
                "message_count": len(_current_conv["messages"]),
            },
        })
        # Trigger title generation after first lomy response
        conv_id = _current_conv["id"]
        lomy_msgs = [m for m in _current_conv["messages"] if m["role"] == "lomy"]
        if len(lomy_msgs) == 1 and conv_id not in _title_gen_done:
            _title_gen_done.add(conv_id)
            asyncio.create_task(_generate_title(conv_id, _current_conv["messages"]))

    return {"ok": True}


@app.post("/conversations/new")
async def new_conversation_endpoint(request: Request):
    """Always create a fresh conversation entry and set it as current.
    Does NOT start voice — just creates the sidebar entry."""
    global _current_conv
    user = _auth.get_session_user(_bearer(request))
    user_id = user["id"] if user else ""
    _current_conv = _new_conversation(user_id)
    entry = {
        "id": _current_conv["id"],
        "title": _current_conv["title"],
        "created_at": _current_conv["created_at"],
        "updated_at": _current_conv["updated_at"],
        "message_count": 0,
    }
    if user_id:
        await broadcast_to_user(user_id, {"type": "conversation_new", "data": entry})
    else:
        await broadcast({"type": "conversation_new", "data": entry})
    return {"ok": True, "conv_id": _current_conv["id"]}


@app.post("/chat/start")
async def chat_start():
    global _current_conv
    # Reuse the current conversation if it had a message in the last 3 minutes
    if _current_conv is not None:
        last_ts = max((m["timestamp"] for m in _current_conv["messages"]), default=0)
        if time.time() - last_ts < 180:
            # Continue the same conversation
            _state["continuous_mode"] = True
            _state["listening_requested"] = True
            await broadcast({"type": "state_update", "data": _state})
            return {"ok": True, "conv_id": _current_conv["id"]}

    # Start a fresh conversation
    _current_conv = _new_conversation()
    await broadcast({
        "type": "conversation_new",
        "data": {
            "id": _current_conv["id"],
            "title": _current_conv["title"],
            "created_at": _current_conv["created_at"],
            "updated_at": _current_conv["updated_at"],
            "message_count": 0,
        },
    })
    _state["continuous_mode"] = True
    _state["listening_requested"] = True
    await broadcast({"type": "state_update", "data": _state})
    return {"ok": True, "conv_id": _current_conv["id"]}


@app.post("/chat/stop")
async def chat_stop():
    _state["continuous_mode"] = False
    _state["listening_requested"] = False
    await broadcast({"type": "state_update", "data": _state})
    return {"ok": True}


@app.post("/chat/text")
async def chat_text(body: dict):
    global _current_conv
    text = body.get("text", "").strip()
    if not text:
        return {"ok": False, "error": "empty text"}
    # Ensure a conversation exists
    if _current_conv is None:
        _current_conv = _new_conversation()
        await broadcast({
            "type": "conversation_new",
            "data": {
                "id": _current_conv["id"],
                "title": _current_conv["title"],
                "created_at": _current_conv["created_at"],
                "updated_at": _current_conv["updated_at"],
                "message_count": 0,
            },
        })
    _state["pending_text"] = text
    msg = {"role": "user", "text": text, "timestamp": time.time()}
    _transcript.append(msg)
    _save_message(msg)
    _current_conv["messages"].append(msg)
    _save_conv(_current_conv)
    await broadcast({"type": "transcript", "data": msg})
    return {"ok": True}


@app.post("/chat/loop")
async def chat_loop():
    _state["continuous_mode"] = True
    _state["listening_requested"] = True
    await broadcast({"type": "state_update", "data": _state})
    return {"ok": True}


@app.get("/chat/history")
async def chat_history():
    files = sorted(CHATS_DIR.glob("*.json"), reverse=True)[:7]
    result = {}
    for f in files:
        try:
            result[f.stem] = json.loads(f.read_text())
        except Exception:
            pass
    return result


# ── Conversation endpoints ─────────────────────────────────────────────

@app.get("/conversations")
async def list_conversations(request: Request):
    user = _auth.get_session_user(_bearer(request))
    if not user:
        return []
    return _load_index(user["id"])


@app.get("/conversations/{conv_id}")
async def get_conversation(conv_id: str):
    conv = _load_conv(conv_id)
    if conv is None:
        return {"error": "not found"}, 404
    return conv


@app.delete("/conversations/{conv_id}")
async def delete_conversation(conv_id: str, request: Request):
    global _current_conv
    user    = _auth.get_session_user(_bearer(request))
    user_id = user["id"] if user else ""
    conv    = _load_conv(conv_id)
    if conv is None:
        return {"ok": False, "error": "not found"}
    if user_id and conv.get("user_id", "") != user_id:
        return {"ok": False, "error": "forbidden"}
    f = _conv_file(conv_id)
    if f.exists():
        f.unlink()
    index = _load_index()
    _save_index([e for e in index if e["id"] != conv_id])
    if _current_conv and _current_conv["id"] == conv_id:
        _current_conv = None
    event = {"type": "conversation_deleted", "data": {"id": conv_id}}
    if user_id:
        await broadcast_to_user(user_id, event)
    else:
        await broadcast(event)
    return {"ok": True}


@app.patch("/conversations/{conv_id}/title")
async def rename_conversation(conv_id: str, request: Request, body: dict):
    title = body.get("title", "").strip()
    if not title:
        return {"ok": False, "error": "empty title"}
    user = _auth.get_session_user(_bearer(request))
    user_id = user["id"] if user else ""
    conv = _load_conv(conv_id)
    if conv is None:
        return {"ok": False, "error": "not found"}
    if user_id and conv.get("user_id", "") != user_id:
        return {"ok": False, "error": "forbidden"}
    conv["title"] = title
    _save_conv(conv)
    if _current_conv and _current_conv["id"] == conv_id:
        _current_conv["title"] = title
    event = {"type": "conversation_update",
             "data": {"id": conv_id, "title": title, "updated_at": conv["updated_at"]}}
    if user_id:
        await broadcast_to_user(user_id, event)
    else:
        await broadcast(event)
    return {"ok": True}


# ── Profile ───────────────────────────────────────────────────────────

PROFILE_FILE = Path(__file__).parent.parent / "data" / "profile.json"

_DEFAULT_PROFILE: dict[str, Any] = {
    "name": "User",
    "nickname": "",
    "language": "bilingual",
    "city": "",
    "timezone": "UTC",
    "interests": [],
    "assistant_name": "Lomy",
    "tts_rate": 185,
    "elevenlabs_voice_id": "",
    "tone": "friend",
    "relationship": "friend",
    "pushback_level": "medium",
    "humor": "on",
    "custom_prompt_block": "",
    "custom_rules": [],
}


def _load_profile() -> dict:
    try:
        data = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
        return {**_DEFAULT_PROFILE, **data}
    except Exception:
        return dict(_DEFAULT_PROFILE)


def _save_profile(profile: dict):
    PROFILE_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_FILE.write_text(
        json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8"
    )


@app.get("/profile")
async def get_profile():
    return _load_profile()


@app.post("/profile")
async def update_profile(update: dict):
    profile = _load_profile()
    profile.update({k: v for k, v in update.items() if k in _DEFAULT_PROFILE})
    _save_profile(profile)
    _state["profile_reload_requested"] = True
    await broadcast({"type": "profile_updated", "data": profile})
    if "name" in update:
        _roadmap["user_name"] = update["name"]
        _save_roadmap()
        await broadcast({"type": "roadmap_update", "data": _roadmap})
    return {"ok": True, "profile": profile}


# ── Goals endpoints ────────────────────────────────────────────────────

@app.get("/goals")
async def list_goals():
    return _load_goals()


@app.post("/goals")
async def create_goal(body: dict):
    goals = _load_goals()
    goal = {
        "id": f"goal_{int(time.time()*1000)}",
        "text": body.get("text", "").strip(),
        "status": "open",
        "created_at": time.time(),
        "updated_at": time.time(),
        "deadline": body.get("deadline"),
        "xp_reward": body.get("xp_reward", 50),
        "conv_id": body.get("conv_id"),
    }
    if not goal["text"]:
        return {"ok": False, "error": "empty text"}
    goals.append(goal)
    _save_goals(goals)
    await broadcast({"type": "goals_update", "data": goals})
    return {"ok": True, "goal": goal}


@app.patch("/goals/{goal_id}")
async def update_goal(goal_id: str, body: dict):
    goals = _load_goals()
    for g in goals:
        if g["id"] == goal_id:
            if "status" in body:
                g["status"] = body["status"]
                g["updated_at"] = time.time()
                if body["status"] == "done":
                    xp = g.get("xp_reward", 50)
                    _state["xp"] = _state.get("xp", 0) + xp
                    _roadmap["user_xp"] = _roadmap.get("user_xp", 0) + xp
                    await broadcast({"type": "state_update", "data": _state})
            if "text" in body:
                g["text"] = body["text"]
                g["updated_at"] = time.time()
            _save_goals(goals)
            await broadcast({"type": "goals_update", "data": goals})
            return {"ok": True, "goal": g}
    return {"ok": False, "error": "not found"}


@app.delete("/goals/{goal_id}")
async def delete_goal(goal_id: str):
    goals = _load_goals()
    goals = [g for g in goals if g["id"] != goal_id]
    _save_goals(goals)
    await broadcast({"type": "goals_update", "data": goals})
    return {"ok": True}


# ── Checkins ──────────────────────────────────────────────────────────

@app.post("/checkins")
async def add_checkin(body: dict):
    ctype = body.get("type", "prayer").strip().lower()
    today = date.today().isoformat()
    checkins = _load_checkins()
    # Idempotent — one check-in per type per day
    if not any(c.get("type") == ctype and c.get("date") == today for c in checkins):
        checkins.append({"type": ctype, "date": today, "ts": time.time()})
        _save_checkins(checkins)
    streak = _compute_streak(ctype)
    if ctype == "prayer":
        _state["prayer_streak"] = streak
        await broadcast({"type": "state_update", "data": _state})
    return {"ok": True, "streak": streak, "date": today}


@app.get("/checkins")
async def list_checkins(type: str = "prayer"):
    checkins = _load_checkins()
    filtered = [c for c in checkins if c.get("type") == type]
    return {"checkins": filtered, "streak": _compute_streak(type)}


# ── Roadmap ────────────────────────────────────────────────────────────

@app.get("/roadmap")
async def get_roadmap():
    return _roadmap


def _complete_milestone(milestone_id: str) -> dict:
    for goal in _roadmap["goals"]:
        for i, lvl in enumerate(goal["levels"]):
            if lvl["id"] == milestone_id:
                if lvl["status"] == "completed":
                    return {"ok": True, "xp_earned": 0, "leveled_up": False, "new_level": _roadmap["user_level"]}
                lvl["status"] = "completed"
                lvl["completed_at"] = time.time()
                xp_earned = lvl.get("xp", 0)
                _roadmap["user_xp"] = _roadmap.get("user_xp", 0) + xp_earned
                if i + 1 < len(goal["levels"]) and goal["levels"][i + 1]["status"] == "locked":
                    goal["levels"][i + 1]["status"] = "current"
                leveled_up = False
                while _roadmap["user_xp"] >= _roadmap["user_xp_next"]:
                    _roadmap["user_level"] = _roadmap.get("user_level", 1) + 1
                    _roadmap["user_xp_next"] = int(_roadmap["user_xp_next"] * 1.5)
                    leveled_up = True
                _state["xp"] = _roadmap["user_xp"]
                _state["level"] = _roadmap["user_level"]
                _save_roadmap()
                return {"ok": True, "xp_earned": xp_earned, "leveled_up": leveled_up, "new_level": _roadmap["user_level"]}
    return {"ok": False, "error": "not found"}


@app.post("/roadmap/level/complete")
async def complete_level(body: dict):
    level_id = body.get("level_id")
    if not level_id:
        return {"ok": False, "error": "level_id required"}
    result = _complete_milestone(level_id)
    if result.get("ok"):
        await broadcast({"type": "roadmap_update", "data": _roadmap})
        await broadcast({"type": "state_update", "data": _state})
    return result


@app.post("/roadmap/goal")
async def add_roadmap_goal(body: dict):
    name = (body.get("name") or "").strip()
    emoji = (body.get("emoji") or "🎯").strip()
    if not name:
        return {"ok": False, "error": "name required"}
    goal = {"id": str(uuid.uuid4())[:8], "name": name, "emoji": emoji, "levels": []}
    _roadmap["goals"].append(goal)
    _save_roadmap()
    await broadcast({"type": "roadmap_update", "data": _roadmap})
    return {"ok": True, "goal": goal}


@app.patch("/roadmap/goal/{goal_id}")
async def edit_roadmap_goal(goal_id: str, body: dict):
    for goal in _roadmap["goals"]:
        if goal["id"] == goal_id:
            if "name" in body:
                goal["name"] = body["name"]
            if "emoji" in body:
                goal["emoji"] = body["emoji"]
            _save_roadmap()
            await broadcast({"type": "roadmap_update", "data": _roadmap})
            return {"ok": True, "goal": goal}
    return {"ok": False, "error": "not found"}


@app.delete("/roadmap/goal/{goal_id}")
async def delete_roadmap_goal(goal_id: str):
    before = len(_roadmap["goals"])
    _roadmap["goals"] = [g for g in _roadmap["goals"] if g["id"] != goal_id]
    if len(_roadmap["goals"]) == before:
        return {"ok": False, "error": "not found"}
    _save_roadmap()
    await broadcast({"type": "roadmap_update", "data": _roadmap})
    return {"ok": True}


@app.post("/roadmap/goal/{goal_id}/milestone")
async def add_roadmap_milestone(goal_id: str, body: dict):
    name = (body.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "name required"}
    xp = int(body.get("xp") or 100)
    for goal in _roadmap["goals"]:
        if goal["id"] == goal_id:
            has_incomplete = any(l["status"] in ("current", "locked") for l in goal["levels"])
            status = "locked" if has_incomplete else "current"
            ms = {"id": str(uuid.uuid4())[:8], "name": name, "status": status, "xp": xp, "completed_at": None}
            goal["levels"].append(ms)
            _save_roadmap()
            await broadcast({"type": "roadmap_update", "data": _roadmap})
            return {"ok": True, "milestone": ms}
    return {"ok": False, "error": "goal not found"}


@app.patch("/roadmap/milestone/{milestone_id}")
async def edit_roadmap_milestone(milestone_id: str, body: dict):
    for goal in _roadmap["goals"]:
        for lvl in goal["levels"]:
            if lvl["id"] == milestone_id:
                if "name" in body:
                    lvl["name"] = body["name"]
                if "xp" in body:
                    lvl["xp"] = int(body["xp"])
                _save_roadmap()
                await broadcast({"type": "roadmap_update", "data": _roadmap})
                return {"ok": True, "milestone": lvl}
    return {"ok": False, "error": "not found"}


@app.delete("/roadmap/milestone/{milestone_id}")
async def delete_roadmap_milestone(milestone_id: str):
    for goal in _roadmap["goals"]:
        before = len(goal["levels"])
        goal["levels"] = [l for l in goal["levels"] if l["id"] != milestone_id]
        if len(goal["levels"]) < before:
            _save_roadmap()
            await broadcast({"type": "roadmap_update", "data": _roadmap})
            return {"ok": True}
    return {"ok": False, "error": "not found"}


@app.post("/roadmap/milestone/{milestone_id}/complete")
async def complete_roadmap_milestone(milestone_id: str):
    result = _complete_milestone(milestone_id)
    if result.get("ok"):
        await broadcast({"type": "roadmap_update", "data": _roadmap})
        await broadcast({"type": "state_update", "data": _state})
    return result


@app.get("/roadmap/context")
async def roadmap_context():
    from fastapi.responses import PlainTextResponse
    lines = []
    for goal in _roadmap.get("goals", []):
        current = next((l for l in goal.get("levels", []) if l["status"] == "current"), None)
        if current:
            lines.append(f"Current goal: {goal['name']} — next step: {current['name']} (+{current.get('xp', 0)} XP)")
    return PlainTextResponse("\n".join(lines))


# ── Auth ──────────────────────────────────────────────────────────────

WEB_URL = os.getenv("WEB_URL", "http://localhost:5173")


def _bearer(request: Request) -> str:
    auth = request.headers.get("Authorization", "")
    return auth[7:].strip() if auth.startswith("Bearer ") else ""


@app.post("/auth/signup")
async def auth_signup(body: dict):
    email     = (body.get("email") or "").strip()
    full_name = (body.get("full_name") or "").strip()
    password  = body.get("password") or ""
    profile   = body.get("profile") or {}

    if not email or not full_name or not password:
        return {"ok": False, "error": "email, full_name and password are required"}

    ok, error, user_id, token = _auth.create_user(email, full_name, password, profile)
    if not ok:
        return {"ok": False, "error": error}

    sent = _auth.send_verification_email(email, full_name, token, WEB_URL)
    resp: dict = {"ok": True, "message": "Check your email to verify your account."}
    if not sent:
        resp["dev_verify_link"] = f"{WEB_URL}/verify?token={token}"
    return resp


@app.post("/auth/login")
async def auth_login(body: dict):
    email    = (body.get("email") or "").strip()
    password = body.get("password") or ""

    ok, error, payload = _auth.login(email, password)
    if not ok:
        return {"ok": False, "error": error}

    # Sync user's saved profile to the active profile.json
    user_profile = _auth.get_user_profile(payload["token"])
    if user_profile:
        merged = {**_DEFAULT_PROFILE, **user_profile}
        _save_profile(merged)
        _state["profile_reload_requested"] = True

    return {"ok": True, "token": payload["token"], "user": payload["user"]}


@app.post("/auth/logout")
async def auth_logout(request: Request):
    token = _bearer(request)
    if token:
        _auth.logout(token)
    return {"ok": True}


@app.get("/auth/me")
async def auth_me(request: Request):
    token = _bearer(request)
    user = _auth.get_session_user(token) if token else None
    if not user:
        from fastapi.responses import JSONResponse
        return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
    return {"ok": True, "user": user}


@app.get("/auth/verify/{token}")
async def auth_verify(token: str):
    ok, result = _auth.verify_email(token)
    if ok:
        return {"ok": True, "email": result}
    return {"ok": False, "error": result}


# ── Notes ──────────────────────────────────────────────────────────────

@app.get("/notes")
async def get_notes(request: Request):
    token = _bearer(request)
    user  = _auth.get_session_user(token) if token else None
    if not user:
        return []
    return _notes.list_notes(user["id"])


@app.post("/notes")
async def add_note(request: Request, body: dict):
    token = _bearer(request)
    user  = _auth.get_session_user(token) if token else None
    uid   = user["id"] if user else ""

    text   = (body.get("text") or "").strip()
    source = body.get("source", "manual")
    if not text:
        return {"ok": False, "error": "empty text"}

    note = _notes.create_note(text, source, uid)

    def _on_categorized(note_id, category, tags, summary):
        _notes.update_note_category(note_id, category, tags, summary)
        if _main_loop:
            updated = next((n for n in _notes.list_notes(uid) if n["id"] == note_id), None)
            if updated:
                asyncio.run_coroutine_threadsafe(
                    broadcast_to_user(uid, {"type": "note_update", "data": updated}),
                    _main_loop,
                )

    _notes.categorize_async(note["id"], text, _on_categorized)
    await broadcast_to_user(uid, {"type": "note_new", "data": note})
    return {"ok": True, "note": note}


@app.delete("/notes/{note_id}")
async def delete_note(note_id: str, request: Request):
    token = _bearer(request)
    user  = _auth.get_session_user(token) if token else None
    uid   = user["id"] if user else ""
    ok = _notes.delete_note(note_id, uid)
    if ok:
        await broadcast_to_user(uid, {"type": "note_deleted", "data": {"id": note_id}})
    return {"ok": ok}


@app.patch("/notes/{note_id}")
async def edit_note(note_id: str, request: Request, body: dict):
    token = _bearer(request)
    user  = _auth.get_session_user(token) if token else None
    uid   = user["id"] if user else ""

    text = (body.get("text") or "").strip()
    if not text:
        return {"ok": False, "error": "empty text"}

    note = _notes.update_note_text(note_id, text, uid)
    if not note:
        return {"ok": False, "error": "not found"}

    def _on_re_categorized(nid, category, tags, summary):
        _notes.update_note_category(nid, category, tags, summary)
        if _main_loop:
            updated = next((n for n in _notes.list_notes(uid) if n["id"] == nid), None)
            if updated:
                asyncio.run_coroutine_threadsafe(
                    broadcast_to_user(uid, {"type": "note_update", "data": updated}),
                    _main_loop,
                )

    _notes.categorize_async(note["id"], text, _on_re_categorized)
    await broadcast_to_user(uid, {"type": "note_update", "data": note})
    return {"ok": True, "note": note}


# ── Memory ─────────────────────────────────────────────────────────────

_MEMORY_DIR = Path(__file__).parent.parent / "data" / "memory"

try:
    from memory import MemoryStore as _MemoryStore
    _memory_store = _MemoryStore(_MEMORY_DIR)
except Exception:
    _memory_store = None  # type: ignore


@app.get("/memory/facts")
async def get_memory_facts(request: Request):
    token = _bearer(request)
    if not _auth.get_session_user(token):
        from fastapi.responses import JSONResponse
        return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
    if not _memory_store or not _memory_store._ok:
        return {"ok": True, "facts": [], "status": "memory_unavailable"}
    try:
        raw = _memory_store._facts.get(include=["documents", "metadatas"])
        facts = [
            {"text": doc, "tags": meta.get("tags", []), "ts": meta.get("ts", 0)}
            for doc, meta in zip(raw["documents"], raw["metadatas"])
        ]
        facts.sort(key=lambda f: f["ts"], reverse=True)
        return {"ok": True, "facts": facts, "status": "ok"}
    except Exception as e:
        return {"ok": True, "facts": [], "status": str(e)}


@app.get("/memory/episodes")
async def get_memory_episodes(request: Request, limit: int = 40):
    token = _bearer(request)
    if not _auth.get_session_user(token):
        from fastapi.responses import JSONResponse
        return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
    if not _memory_store or not _memory_store._ok:
        return {"ok": True, "episodes": [], "status": "memory_unavailable"}
    try:
        turns = _memory_store.get_recent_history(limit)
        return {"ok": True, "episodes": turns, "status": "ok"}
    except Exception as e:
        return {"ok": True, "episodes": [], "status": str(e)}


@app.delete("/memory/facts")
async def clear_memory_facts(request: Request):
    token = _bearer(request)
    if not _auth.get_session_user(token):
        from fastapi.responses import JSONResponse
        return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
    if not _memory_store or not _memory_store._ok:
        return {"ok": False, "error": "memory_unavailable"}
    try:
        ids = _memory_store._facts.get()["ids"]
        if ids:
            _memory_store._facts.delete(ids=ids)
        return {"ok": True, "deleted": len(ids)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ── WebSocket ──────────────────────────────────────────────────────────

@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket, token: str = ""):
    global _main_loop
    await ws.accept()
    _ws_clients.append(ws)
    _main_loop = asyncio.get_event_loop()
    if _state.get("agent_last_seen") and time.time() - _state["agent_last_seen"] > 8:
        _state["agent_online"] = False

    # Resolve user_id from token if provided
    ws_user = _auth.get_session_user(token) if token else None
    ws_user_id = ws_user["id"] if ws_user else ""
    _ws_user_map[id(ws)] = ws_user_id

    await ws.send_json({
        "type": "connected",
        "data": {
            "state": _state,
            "transcript": _transcript[-100:],
            "roadmap": _roadmap,
            "events": _events[-50:],
            "conversations": _load_index(ws_user_id),
            "current_conv_id": _current_conv["id"] if _current_conv else None,
            "profile": _load_profile(),
            "notes": _notes.list_notes(ws_user_id),
            "goals": _load_goals(),
        },
    })
    try:
        while True:
            try:
                msg = await asyncio.wait_for(ws.receive_text(), timeout=20.0)
                data = json.loads(msg)
                if data.get("type") == "ping":
                    await ws.send_json({"type": "pong"})
            except asyncio.TimeoutError:
                await ws.send_json({"type": "ping"})
    except WebSocketDisconnect:
        if ws in _ws_clients:
            _ws_clients.remove(ws)
        _ws_user_map.pop(id(ws), None)
