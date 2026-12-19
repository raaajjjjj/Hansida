"""Integration and unit tests for Hansida upgrades and interactive tools."""

import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.session import (
    add_task,
    append_chat_turn,
    clear_chat_history,
    clear_tasks,
    get_chat_history,
    get_tasks,
    mark_message_seen,
    mark_task_done,
    reset_session,
    set_tasks,
)
from core.llm import get_route_for_task
from core.tools import parse_arxiv_xml, safe_calculate
from features.flashcard import parse_flashcards
from features.planner import _split_checklist
from features.quiz import parse_quiz
import main as app_main
from whatsapp.sender import build_welcome_sections, chunk_message, format_for_whatsapp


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


def test_chat_history_tasks_and_dedup_persistence():
    phone = "test_upgrade_phone"
    reset_session(phone)
    clear_chat_history(phone)
    clear_tasks(phone)

    append_chat_turn(phone, "What is entropy?", "Entropy measures uncertainty.")
    hist = get_chat_history(phone)
    assert len(hist) == 2
    assert hist[0]["content"] == "What is entropy?"

    set_tasks(phone, ["Read paper", "Write tests"])
    add_task(phone, "Deploy Render")
    ok, tasks = mark_task_done(phone, 2)
    assert ok is True
    assert len(tasks) == 3
    assert tasks[1]["done"] is True
    assert get_tasks(phone)[0]["done"] is False

    msg_id = "wamid.unique_test_12345"
    first = mark_message_seen(msg_id)
    second = mark_message_seen(msg_id)
    assert second is False
    assert isinstance(first, bool)


def test_real_parsers_and_checklist_split():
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

    plan_raw = "Day 1: Study PPO\n\nCHECKLIST:\n- Read Schulman 2017\n- Implement GAE\n"
    sched, items = _split_checklist(plan_raw)
    assert "Day 1" in sched
    assert items == ["Read Schulman 2017", "Implement GAE"]


def test_safe_calculate_and_arxiv_parser():
    assert safe_calculate("sqrt(144) + comb(6, 2)") == "27"
    assert safe_calculate("2^10") == "1024"
    assert safe_calculate("__import__('os').system('echo hi')") is None

    sample_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>http://arxiv.org/abs/1707.06347v2</id>
        <published>2017-07-20T00:00:00Z</published>
        <title>Proximal Policy Optimization Algorithms</title>
        <summary>We propose a new family of policy gradient methods.</summary>
        <author><name>John Schulman</name></author>
      </entry>
    </feed>"""
    papers = parse_arxiv_xml(sample_xml)
    assert len(papers) == 1
    assert papers[0]["year"] == "2017"
    assert papers[0]["authors"] == "John Schulman"


def test_welcome_menu_within_whatsapp_limits():
    for has_doc in (False, True):
        sections = build_welcome_sections(has_doc)
        total_rows = sum(len(s["rows"]) for s in sections)
        assert 1 <= total_rows <= 10
        for s in sections:
            assert len(s["title"]) <= 24
            for r in s["rows"]:
                assert len(r["title"]) <= 24
                assert len(r["description"]) <= 72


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


def test_task_based_model_routing():
    assert get_route_for_task("build")[0] == ("groq", "openai/gpt-oss-120b")
    assert get_route_for_task("research")[0] == ("gemini", "gemini-3.6-flash")
    assert get_route_for_task("quiz")[0] == ("gemini", "gemini-3.5-flash-lite")
    assert get_route_for_task("chat", has_file=True)[0][0] == "gemini"
