"""SQLite-backed session, chat history, and webhook deduplication store."""

import json
import os
import sqlite3
import threading
import time
from typing import Optional

from config import DATA_DIR, SESSION_TIMEOUT

DB_PATH = os.path.join(DATA_DIR, "sessions.db")
_lock = threading.Lock()
_cache: dict[str, dict] = {}


def _get_db() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            phone TEXT PRIMARY KEY,
            data TEXT NOT NULL,
            last_active REAL NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS processed_messages (
            msg_id TEXT PRIMARY KEY,
            created_at REAL NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _load_all() -> None:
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


_load_all()


def _persist(phone: str, session: dict) -> None:
    with _lock:
        try:
            conn = _get_db()
            data_json = json.dumps(session, default=str)
            conn.execute(
                "INSERT OR REPLACE INTO sessions (phone, data, last_active) VALUES (?, ?, ?)",
                (phone, data_json, session.get("last_active", time.time())),
            )
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"[SESSION] DB write error: {e}")


def mark_message_seen(msg_id: str) -> bool:
    """Return True if msg_id is new (and record it); False if already processed."""
    if not msg_id:
        return True
    with _lock:
        try:
            conn = _get_db()
            cur = conn.execute(
                "INSERT OR IGNORE INTO processed_messages (msg_id, created_at) VALUES (?, ?)",
                (msg_id, time.time()),
            )
            conn.commit()
            inserted = cur.rowcount == 1
            conn.close()
            return inserted
        except Exception as e:
            print(f"[SESSION] Dedup error: {e}")
            return True


def _new_session(phone: str) -> dict:
    return {
        "phone": phone,
        "mode": "chat",
        "last_active": time.time(),
        "has_doc": False,
        "doc_filename": None,
        "doc_text": None,
        "quiz_active": False,
        "quiz_questions": [],
        "quiz_index": 0,
        "quiz_score": 0,
        "quiz_total": 0,
        "flashcard_active": False,
        "flashcards": [],
        "flashcard_index": 0,
        "waiting_for": None,
        "current_topic": None,
        "chat_history": [],
        "tasks": [],
        "last_build_spec": None,
        "context": {},
    }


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


def update_session(phone: str, **kwargs) -> None:
    session = get_session(phone)
    for key, value in kwargs.items():
        session[key] = value
    _cache[phone] = session
    _persist(phone, session)


def reset_session(phone: str) -> None:
    _cache[phone] = _new_session(phone)
    _persist(phone, _cache[phone])
    print(f"[SESSION] Reset session for {phone}")


def clear_document_state(phone: str) -> None:
    update_session(phone, has_doc=False, doc_filename=None, doc_text=None, mode="chat")


def get_chat_history(phone: str) -> list[dict]:
    return list(get_session(phone).get("chat_history", []))


def append_chat_turn(phone: str, user_msg: str, assistant_msg: str, max_turns: int = 10) -> None:
    history = get_chat_history(phone)
    history.append({"role": "user", "content": user_msg})
    history.append({"role": "assistant", "content": assistant_msg})
    update_session(phone, chat_history=history[-(max_turns * 2) :])


def clear_chat_history(phone: str) -> None:
    update_session(phone, chat_history=[])


def get_tasks(phone: str) -> list[dict]:
    return list(get_session(phone).get("tasks", []))


def set_tasks(phone: str, items: list[str]) -> list[dict]:
    tasks = [{"text": item.strip(), "done": False} for item in items if item.strip()]
    update_session(phone, tasks=tasks[:15])
    return tasks[:15]


def add_task(phone: str, item: str) -> list[dict]:
    tasks = get_tasks(phone)
    if item.strip():
        tasks.append({"text": item.strip(), "done": False})
    update_session(phone, tasks=tasks[:15])
    return tasks[:15]


def mark_task_done(phone: str, index_1based: int) -> tuple[bool, list[dict]]:
    tasks = get_tasks(phone)
    idx = index_1based - 1
    if 0 <= idx < len(tasks):
        tasks[idx]["done"] = True
        update_session(phone, tasks=tasks)
        return True, tasks
    return False, tasks


def clear_tasks(phone: str) -> None:
    update_session(phone, tasks=[])


def reset_quiz(phone: str) -> None:
    update_session(
        phone,
        quiz_active=False,
        quiz_questions=[],
        quiz_index=0,
        quiz_score=0,
        quiz_total=0,
        mode="chat",
    )


def reset_flashcards(phone: str) -> None:
    update_session(
        phone,
        flashcard_active=False,
        flashcards=[],
        flashcard_index=0,
        mode="chat",
    )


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
        "questions": s.get("quiz_questions", []),
        "index": s.get("quiz_index", 0),
        "score": s.get("quiz_score", 0),
        "total": s.get("quiz_total", 0),
    }


def get_flashcard_state(phone: str) -> dict:
    s = get_session(phone)
    return {
        "cards": s.get("flashcards", []),
        "index": s.get("flashcard_index", 0),
    }


def cleanup_expired() -> None:
    now = time.time()
    expired = [
        phone
        for phone, s in list(_cache.items())
        if now - s.get("last_active", 0) > SESSION_TIMEOUT * 2
    ]
    for phone in expired:
        _cache.pop(phone, None)
        with _lock:
            try:
                conn = _get_db()
                conn.execute("DELETE FROM sessions WHERE phone = ?", (phone,))
                conn.commit()
                conn.close()
            except Exception as e:
                print(f"[SESSION] Cleanup error: {e}")

    # Prune processed_messages older than 24h
    with _lock:
        try:
            conn = _get_db()
            conn.execute("DELETE FROM processed_messages WHERE created_at < ?", (now - 86400,))
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"[SESSION] Dedup prune error: {e}")

    if expired:
        print(f"[SESSION] Cleaned up {len(expired)} expired sessions")
