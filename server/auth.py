"""LOMY Auth — user store, PBKDF2 passwords, opaque sessions, email verification."""
import hashlib
import json
import os
import secrets
import smtplib
import time
import uuid
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Optional

DATA_DIR      = Path(__file__).parent.parent / "data"
USERS_FILE    = DATA_DIR / "users.json"
SESSIONS_FILE = DATA_DIR / "sessions.json"

# ── Persistence ───────────────────────────────────────────────────────

def _load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default

def _dump(path: Path, data):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def _load_users() -> dict:
    return _load(USERS_FILE, {})

def _save_users(u: dict):
    _dump(USERS_FILE, u)

_sessions: dict = _load(SESSIONS_FILE, {})

def _save_sessions():
    _dump(SESSIONS_FILE, _sessions)

SESSION_TTL = 30 * 24 * 3600  # 30 days

# ── Password ──────────────────────────────────────────────────────────

def hash_password(pw: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 260_000)
    return f"{salt}:{dk.hex()}"

def verify_password(pw: str, stored: str) -> bool:
    try:
        salt, dk_hex = stored.split(":", 1)
        dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 260_000)
        return secrets.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False

# ── Signup ────────────────────────────────────────────────────────────

def create_user(
    email: str,
    full_name: str,
    password: str,
    profile: dict,
) -> tuple[bool, str, Optional[str], Optional[str]]:
    """Returns (ok, error, user_id, verify_token)."""
    users = _load_users()
    if any(u["email"].lower() == email.lower().strip() for u in users.values()):
        return False, "Email already registered.", None, None

    user_id = str(uuid.uuid4())
    verify_token = secrets.token_urlsafe(32)

    users[user_id] = {
        "id": user_id,
        "email": email.lower().strip(),
        "full_name": full_name.strip(),
        "password_hash": hash_password(password),
        "verified": False,
        "verify_token": verify_token,
        "verify_expires": time.time() + 86_400,
        "created_at": time.time(),
        "profile": profile,
    }
    _save_users(users)
    return True, "", user_id, verify_token


def send_verification_email(
    email: str,
    full_name: str,
    token: str,
    web_url: str,
) -> bool:
    """Send verification email. Returns True if email was sent via SMTP."""
    verify_url = f"{web_url}/verify?token={token}"

    smtp_host = os.getenv("SMTP_HOST", "")
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_pass = os.getenv("SMTP_PASS", "")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    from_email = os.getenv("FROM_EMAIL", smtp_user or "noreply@lomy.app")

    if not smtp_host or not smtp_user:
        print(f"\n{'='*60}")
        print(f"[LOMY DEV] Email verification for: {email}")
        print(f"Open: {verify_url}")
        print(f"{'='*60}\n")
        return False

    try:
        first = full_name.split()[0] if full_name else "there"
        html = f"""
<div style="background:#0F0F14;color:#fff;font-family:system-ui,sans-serif;
     padding:40px 32px;max-width:480px;margin:0 auto;border-radius:16px;
     border:1px solid #2A2A38;">
  <div style="font-size:36px;margin-bottom:16px;text-align:center;">🍋</div>
  <h1 style="color:#F5D547;font-size:22px;margin:0 0 8px;text-align:center;">
    Welcome, {first}!
  </h1>
  <p style="color:#9ca3af;text-align:center;margin:0 0 28px;font-size:15px;">
    Click below to verify your email and start your journey.
  </p>
  <div style="text-align:center;">
    <a href="{verify_url}"
       style="display:inline-block;background:#F5D547;color:#0F0F14;
              font-weight:700;text-decoration:none;padding:14px 36px;
              border-radius:10px;font-size:15px;letter-spacing:.02em;">
      Verify my email
    </a>
  </div>
  <p style="color:#4B5563;font-size:12px;text-align:center;margin:24px 0 0;">
    Link expires in 24 hours · If you didn't sign up, ignore this email.
  </p>
</div>"""
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "Verify your LOMY account 🍋"
        msg["From"]    = f"LOMY <{from_email}>"
        msg["To"]      = email
        msg.attach(MIMEText(html, "html"))

        with smtplib.SMTP(smtp_host, smtp_port) as s:
            s.ehlo()
            s.starttls()
            s.login(smtp_user, smtp_pass)
            s.sendmail(from_email, email, msg.as_string())
        return True
    except Exception as exc:
        print(f"[auth] SMTP error: {exc}")
        print(f"[auth] verify link: {verify_url}")
        return False


# ── Verify ────────────────────────────────────────────────────────────

def verify_email(token: str) -> tuple[bool, str]:
    users = _load_users()
    for uid, u in users.items():
        if u.get("verify_token") == token:
            if time.time() > u.get("verify_expires", 0):
                return False, "Verification link expired. Please sign up again."
            u["verified"] = True
            u["verify_token"] = ""
            _save_users(users)
            return True, u["email"]
    return False, "Invalid or already-used verification token."


# ── Login ─────────────────────────────────────────────────────────────

def login(email: str, password: str) -> tuple[bool, str, Optional[dict]]:
    """Returns (ok, error, {token, user})."""
    users = _load_users()
    user = next(
        (u for u in users.values() if u["email"].lower() == email.lower().strip()),
        None,
    )
    if not user or not verify_password(password, user["password_hash"]):
        return False, "Invalid email or password.", None
    if not user["verified"]:
        return False, "Please verify your email before logging in.", None

    token = secrets.token_urlsafe(32)
    _sessions[token] = {
        "user_id": user["id"],
        "expires_at": time.time() + SESSION_TTL,
    }
    _save_sessions()
    return True, "", {"token": token, "user": _pub(user), "profile": user.get("profile", {})}


# ── Session helpers ───────────────────────────────────────────────────

def get_session_user(token: str) -> Optional[dict]:
    s = _sessions.get(token)
    if not s:
        return None
    if time.time() > s["expires_at"]:
        del _sessions[token]
        _save_sessions()
        return None
    users = _load_users()
    u = users.get(s["user_id"])
    return _pub(u) if u else None

def get_user_profile(token: str) -> Optional[dict]:
    s = _sessions.get(token)
    if not s:
        return None
    users = _load_users()
    u = users.get(s["user_id"])
    return u.get("profile") if u else None

def update_user_profile(token: str, updates: dict) -> tuple[bool, Optional[dict]]:
    s = _sessions.get(token)
    if not s:
        return False, None
    users = _load_users()
    u = users.get(s["user_id"])
    if not u:
        return False, None
    u["profile"] = {**u.get("profile", {}), **updates}
    _save_users(users)
    return True, u["profile"]

def logout(token: str):
    if token in _sessions:
        del _sessions[token]
        _save_sessions()

def _pub(u: dict) -> dict:
    return {
        "id": u["id"],
        "email": u["email"],
        "full_name": u["full_name"],
        "verified": u["verified"],
    }
