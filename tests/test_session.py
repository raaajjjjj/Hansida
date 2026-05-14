"""Tests for session management."""
import sys
import os
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.session import (
    get_session, update_session, reset_session,
    get_mode, is_quiz_active, is_flashcard_active,
    get_quiz_state, get_flashcard_state,
    reset_quiz, reset_flashcards, get_doc_text,
)


TEST_PHONE = "test_9999999999"


class TestSessionManagement:
    def setup_method(self):
        """Reset test session before each test."""
        reset_session(TEST_PHONE)

    def test_new_session_defaults(self):
        session = get_session(TEST_PHONE)
        assert session["phone"] == TEST_PHONE
        assert session["mode"] == "chat"
        assert session["has_doc"] is False
        assert session["quiz_active"] is False
        assert session["flashcard_active"] is False

    def test_update_session(self):
        update_session(TEST_PHONE, mode="quiz", quiz_active=True)
        session = get_session(TEST_PHONE)
        assert session["mode"] == "quiz"
        assert session["quiz_active"] is True

    def test_reset_session(self):
        update_session(TEST_PHONE, mode="quiz", quiz_active=True, quiz_score=5)
        reset_session(TEST_PHONE)
        session = get_session(TEST_PHONE)
        assert session["mode"] == "chat"
        assert session["quiz_active"] is False
        assert session["quiz_score"] == 0

    def test_get_mode(self):
        assert get_mode(TEST_PHONE) == "chat"
        update_session(TEST_PHONE, mode="teach")
        assert get_mode(TEST_PHONE) == "teach"

    def test_quiz_state(self):
        questions = [
            {"question": "Q1", "options": ["A", "B"], "answer": "A", "explanation": ""},
            {"question": "Q2", "options": ["C", "D"], "answer": "D", "explanation": ""},
        ]
        update_session(
            TEST_PHONE,
            quiz_active=True,
            quiz_questions=questions,
            quiz_index=1,
            quiz_score=1,
            quiz_total=2
        )

        assert is_quiz_active(TEST_PHONE) is True
        state = get_quiz_state(TEST_PHONE)
        assert len(state["questions"]) == 2
        assert state["index"] == 1
        assert state["score"] == 1

    def test_reset_quiz(self):
        update_session(TEST_PHONE, quiz_active=True, quiz_score=3)
        reset_quiz(TEST_PHONE)
        assert is_quiz_active(TEST_PHONE) is False
        assert get_mode(TEST_PHONE) == "chat"

    def test_flashcard_state(self):
        cards = [
            {"front": "F1", "back": "B1"},
            {"front": "F2", "back": "B2"},
        ]
        update_session(
            TEST_PHONE,
            flashcard_active=True,
            flashcards=cards,
            flashcard_index=0
        )

        assert is_flashcard_active(TEST_PHONE) is True
        state = get_flashcard_state(TEST_PHONE)
        assert len(state["cards"]) == 2
        assert state["index"] == 0

    def test_reset_flashcards(self):
        update_session(TEST_PHONE, flashcard_active=True)
        reset_flashcards(TEST_PHONE)
        assert is_flashcard_active(TEST_PHONE) is False

    def test_doc_text(self):
        assert get_doc_text(TEST_PHONE) is None
        update_session(TEST_PHONE, doc_text="Hello World")
        assert get_doc_text(TEST_PHONE) == "Hello World"

    def test_session_persists_across_gets(self):
        update_session(TEST_PHONE, current_topic="Physics")
        session = get_session(TEST_PHONE)
        assert session.get("current_topic") == "Physics"


class _RateLimiter:
    """Inlined RateLimiter for testing without pulling in main.py deps."""
    def __init__(self, max_messages, window_seconds):
        self.max_messages = max_messages
        self.window = window_seconds
        self._timestamps = {}

    def is_allowed(self, phone):
        import time as _t
        now = _t.time()
        cutoff = now - self.window
        if phone not in self._timestamps:
            self._timestamps[phone] = []
        self._timestamps[phone] = [t for t in self._timestamps[phone] if t > cutoff]
        if len(self._timestamps[phone]) >= self.max_messages:
            return False
        self._timestamps[phone].append(now)
        return True


class TestRateLimiter:
    def test_allows_within_limit(self):
        rl = _RateLimiter(max_messages=5, window_seconds=60)
        for _ in range(5):
            assert rl.is_allowed("test_phone") is True

    def test_blocks_over_limit(self):
        rl = _RateLimiter(max_messages=3, window_seconds=60)
        for _ in range(3):
            rl.is_allowed("test_phone")
        assert rl.is_allowed("test_phone") is False

    def test_different_phones_independent(self):
        rl = _RateLimiter(max_messages=2, window_seconds=60)
        rl.is_allowed("phone_a")
        rl.is_allowed("phone_a")
        assert rl.is_allowed("phone_a") is False
        assert rl.is_allowed("phone_b") is True
