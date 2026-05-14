import os
import json
import time
import sqlite3
import threading
from typing import Optional

from config import SESSION_TIMEOUT

# ── SQLite-backed session store ───────────────────────────
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "sessions.db")
_lock = threading.Lock()

# In-memory cache for fast reads
_cache: dict[str, dict] = {}


def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            phone TEXT PRIMARY KEY,
            data TEXT NOT NULL,
            last_active REAL NOT NULL
        )
    """)
    conn.commit()
    return conn


def _load_all():
    """Load all sessions from SQLite into memory cache on startup."""
    global _cache
    try:
        conn = _get_db()
        rows = conn.execute("SELECT phone, data, last_active FROM sessions").fetchall()
        conn.close()
        for phone, data_json, last_active in rows:
            session = json.loads(data_json)
            session["last_active"] = last_active
            _cache[phone] = session
        print(f"[SESSION] Loaded {len(_cache)} sessions from database")
    except Exception as e:
        print(f"[SESSION] DB load error: {e}")


# Load on import
_load_all()


def _persist(phone: str, session: dict):
    """Write session to SQLite."""
    with _lock:
        try:
            conn = _get_db()
            data_json = json.dumps(session, default=str)
            conn.execute(
                "INSERT OR REPLACE INTO sessions (phone, data, last_active) VALUES (?, ?, ?)",
                (phone, data_json, session.get("last_active", time.time()))
            )
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"[SESSION] DB write error: {e}")


# ── New session template ──────────────────────────────────
def _new_session(phone: str) -> dict:
    return {
        "phone": phone,
        "mode": "chat",
        "last_active": time.time(),

        # Document info
        "has_doc": False,
        "doc_filename": None,
        "doc_text": None,

        # Quiz state
        "quiz_active": False,
        "quiz_questions": [],
        "quiz_index": 0,
        "quiz_score": 0,
        "quiz_total": 0,

        # Flashcard state
        "flashcard_active": False,
        "flashcards": [],
        "flashcard_index": 0,

        # General
        "waiting_for": None,
        "current_topic": None,
        "context": {}
    }


# ── Create or get session ─────────────────────────────────
def get_session(phone: str) -> dict:
    now = time.time()

    if phone not in _cache:
        _cache[phone] = _new_session(phone)
        _persist(phone, _cache[phone])
        print(f"[SESSION] New session for {phone}")
    else:
        last_active = _cache[phone].get("last_active", 0)
        if now - last_active > SESSION_TIMEOUT:
            print(f"[SESSION] Session expired for {phone}, resetting...")
            _cache[phone] = _new_session(phone)
            _persist(phone, _cache[phone])

    _cache[phone]["last_active"] = now
    return _cache[phone]


# ── Update session ────────────────────────────────────────
def update_session(phone: str, **kwargs):
    session = get_session(phone)
    for key, value in kwargs.items():
        session[key] = value
    _cache[phone] = session
    _persist(phone, session)


# ── Reset session ─────────────────────────────────────────
def reset_session(phone: str):
    _cache[phone] = _new_session(phone)
    _persist(phone, _cache[phone])
    print(f"[SESSION] Reset session for {phone}")


# ── Reset only quiz state ─────────────────────────────────
def reset_quiz(phone: str):
    update_session(
        phone,
        quiz_active=False,
        quiz_questions=[],
        quiz_index=0,
        quiz_score=0,
        quiz_total=0,
        mode="chat"
    )


# ── Reset only flashcard state ────────────────────────────
def reset_flashcards(phone: str):
    update_session(
        phone,
        flashcard_active=False,
        flashcards=[],
        flashcard_index=0,
        mode="chat"
    )


# ── Helper getters ────────────────────────────────────────
def get_mode(phone: str) -> str:
    return get_session(phone).get("mode", "chat")

def get_doc_text(phone: str) -> Optional[str]:
    return get_session(phone).get("doc_text")

def get_doc_filename(phone: str) -> Optional[str]:
    return get_session(phone).get("doc_filename")

def is_quiz_active(phone: str) -> bool:
    return get_session(phone).get("quiz_active", False)

def is_flashcard_active(phone: str) -> bool:
    return get_session(phone).get("flashcard_active", False)

def get_quiz_state(phone: str) -> dict:
    s = get_session(phone)
    return {
        "questions":  s.get("quiz_questions", []),
        "index":      s.get("quiz_index", 0),
        "score":      s.get("quiz_score", 0),
        "total":      s.get("quiz_total", 0),
    }

def get_flashcard_state(phone: str) -> dict:
    s = get_session(phone)
    return {
        "cards": s.get("flashcards", []),
        "index": s.get("flashcard_index", 0),
    }


# ── Cleanup expired sessions ─────────────────────────────
def cleanup_expired():
    """Remove sessions that have been inactive beyond timeout."""
    now = time.time()
    expired = [
        phone for phone, s in _cache.items()
        if now - s.get("last_active", 0) > SESSION_TIMEOUT * 2
    ]
    for phone in expired:
        del _cache[phone]
        with _lock:
            try:
                conn = _get_db()
                conn.execute("DELETE FROM sessions WHERE phone = ?", (phone,))
                conn.commit()
                conn.close()
            except Exception as e:
                print(f"[SESSION] Cleanup error: {e}")
    if expired:
        print(f"[SESSION] Cleaned up {len(expired)} expired sessions")