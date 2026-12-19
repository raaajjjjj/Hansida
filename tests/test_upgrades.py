"""Integration and unit tests for Hansida upgrades."""

import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.session import (
    append_chat_turn,
    clear_chat_history,
    get_chat_history,
    mark_message_seen,
    reset_session,
)
from features.flashcard import parse_flashcards
from features.quiz import parse_quiz
import main as app_main
from whatsapp.sender import chunk_message, format_for_whatsapp


def test_whatsapp_markdown_formatting_and_strip():
    raw = "### Key Idea\n**Bayes Rule** updates *beliefs*.\n- Item one [IMAGE: diagram]"
    formatted = format_for_whatsapp(raw)
    assert "**" not in formatted
    assert "###" not in formatted
    assert "[IMAGE:" not in formatted
    assert "*Key Idea*" in formatted
    assert "*Bayes Rule*" in formatted
    assert "• Item one" in formatted


def test_chunk_message_respects_limit():
    text = ("Paragraph line.\n\n" * 300).strip()
    chunks = chunk_message(text, limit=500)
    assert len(chunks) > 1
    assert all(len(c) <= 500 for c in chunks)


def test_chat_history_and_dedup_persistence():
    phone = "test_upgrade_phone"
    reset_session(phone)
    clear_chat_history(phone)
    append_chat_turn(phone, "What is entropy?", "Entropy measures uncertainty.")
    hist = get_chat_history(phone)
    assert len(hist) == 2
    assert hist[0]["content"] == "What is entropy?"

    msg_id = "wamid.unique_test_12345"
    # First time returns True (or False if already run previously in persistent DB)
    first = mark_message_seen(msg_id)
    second = mark_message_seen(msg_id)
    assert second is False
    assert isinstance(first, bool)


def test_real_parsers_handle_markdown_variants():
    quiz_raw = (
        "1. **What is 2+2?**\n"
        "A) 3\nB) 4\nC) 5\nD) 6\n"
        "ANSWER: B\n"
        "EXPLANATION: 2 + 2 equals 4."
    )
    qs = parse_quiz(quiz_raw)
    assert len(qs) == 1
    assert qs[0]["answer"] == "B"

    cards_raw = "CARD 1:\nFRONT: Overfitting\nBACK: Fits noise on training data.\n"
    cards = parse_flashcards(cards_raw)
    assert len(cards) == 1
    assert cards[0]["front"] == "Overfitting"


def test_fastapi_health_and_webhook_endpoints(monkeypatch):
    monkeypatch.setenv("VERIFY_TOKEN", "secret_verify")
    monkeypatch.setattr(app_main, "VERIFY_TOKEN", "secret_verify")
    monkeypatch.setattr(app_main, "APP_SECRET", "")

    client = TestClient(app_main.app)
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "Hansida Study Assistant" in r_root.text

    r_priv = client.get("/privacy")
    assert r_priv.status_code == 200
    assert "Privacy Policy" in r_priv.text

    r_del = client.get("/data-deletion")
    assert r_del.status_code == 200
    assert "User Data Deletion" in r_del.text

    r_verify = client.get("/webhook?hub.mode=subscribe&hub.verify_token=secret_verify&hub.challenge=9876")
    assert r_verify.status_code == 200
    assert r_verify.text == "9876"

    r_bad = client.get("/webhook?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=9876")
    assert r_bad.status_code == 403
