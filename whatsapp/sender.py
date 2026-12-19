"""WhatsApp Cloud API message sender with formatting, chunking, and retry."""

import os
import re
import time

import requests

from config import GRAPH_API_VERSION, PHONE_NUMBER_ID, WHATSAPP_TOKEN

MAX_WHATSAPP_CHARS = 3800


def format_for_whatsapp(text: str) -> str:
    """Convert standard Markdown headings/bold into WhatsApp-native formatting."""
    if not text:
        return ""
    lines = []
    for line in text.splitlines():
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.+)$", line)
        if heading:
            lines.append(f"*{heading.group(1).strip()}*")
            continue
        bullet = re.match(r"^\s*[-*]\s+(.+)$", line)
        if bullet:
            line = f"• {bullet.group(1)}"
        lines.append(line)
    out = "\n".join(lines)
    # **bold** -> *bold*
    out = re.sub(r"\*\*(.+?)\*\*", r"*\1*", out)
    # Remove any accidental [IMAGE: ...] placeholder tags
    out = re.sub(r"\[IMAGE:[^\]]*\]", "", out).strip()
    return out


def chunk_message(text: str, limit: int = MAX_WHATSAPP_CHARS) -> list[str]:
    """Split long replies cleanly on paragraph or newline boundaries."""
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    remaining = text
    while len(remaining) > limit:
        split_at = remaining.rfind("\n\n", 0, limit)
        if split_at < limit // 3:
            split_at = remaining.rfind("\n", 0, limit)
        if split_at < limit // 3:
            split_at = remaining.rfind(" ", 0, limit)
        if split_at <= 0:
            split_at = limit
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks


def _api_url() -> str:
    pid = PHONE_NUMBER_ID or os.getenv("PHONE_NUMBER_ID", "")
    return f"https://graph.facebook.com/{GRAPH_API_VERSION}/{pid}/messages"


def _headers() -> dict[str, str]:
    token = WHATSAPP_TOKEN or os.getenv("WHATSAPP_TOKEN", "")
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def mark_as_read(message_id: str) -> None:
    if not message_id or not (WHATSAPP_TOKEN or os.getenv("WHATSAPP_TOKEN")) or not (PHONE_NUMBER_ID or os.getenv("PHONE_NUMBER_ID")):
        return
    try:
        requests.post(
            _api_url(),
            headers=_headers(),
            json={"messaging_product": "whatsapp", "status": "read", "message_id": message_id},
            timeout=5,
        )
    except Exception:
        pass


def send_text(to: str, message: str) -> bool:
    formatted = format_for_whatsapp(message)
    ok = True
    for part in chunk_message(formatted):
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": part},
        }
        ok = _send(payload) and ok
    return ok


def send_buttons(to: str, body_text: str, buttons: list[dict]) -> bool:
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": format_for_whatsapp(body_text)[:1024]},
            "action": {
                "buttons": [
                    {
                        "type": "reply",
                        "reply": {"id": btn["id"], "title": btn["title"][:20]},
                    }
                    for btn in buttons[:3]
                ]
            },
        },
    }
    return _send(payload)


def send_list(to: str, body_text: str, button_text: str, rows: list[dict]) -> bool:
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "list",
            "body": {"text": format_for_whatsapp(body_text)[:1024]},
            "action": {
                "button": button_text[:20],
                "sections": [
                    {
                        "title": "Options",
                        "rows": [
                            {
                                "id": row["id"],
                                "title": row["title"][:24],
                                "description": row.get("description", "")[:72],
                            }
                            for row in rows[:10]
                        ],
                    }
                ],
            },
        },
    }
    return _send(payload)


def send_quiz_question(to: str, question: str, options: list[str], q_num: int, total: int) -> bool:
    """Display full option text in body (list titles truncate at 24 chars) + A/B/C/D selector."""
    option_lines = "\n".join(f"*{chr(65 + i)})* {opt}" for i, opt in enumerate(options))
    body = f"📝 *Question {q_num}/{total}*\n\n{question}\n\n{option_lines}"
    rows = [
        {
            "id": chr(65 + i),
            "title": f"Option {chr(65 + i)}",
            "description": opt[:72],
        }
        for i, opt in enumerate(options)
    ]
    return send_list(to, body, "Choose Answer", rows)


def send_welcome(to: str, has_doc: bool = False, filename: str | None = None) -> bool:
    if has_doc:
        doc_label = f" (*{filename}*)" if filename else ""
        body = (
            f"📚 *Hansida Study Mode*{doc_label}\n\n"
            "Your document is indexed. Choose an action below, or simply type any question!"
        )
        rows = [
            {"id": "quiz", "title": "Take a Quiz", "description": "5 adaptive MCQs from your doc"},
            {"id": "flashcard", "title": "Flashcards", "description": "Active-recall study cards"},
            {"id": "revision", "title": "Quick Revision", "description": "Exam-ready cheat sheet"},
            {"id": "teach", "title": "Explain Topics", "description": "Step-by-step tutor mode"},
            {"id": "plan", "title": "Study Plan", "description": "Build a revision schedule"},
            {"id": "chat", "title": "Chat with Doc", "description": "Ask any grounded question"},
        ]
    else:
        body = (
            "👋 *Welcome to Hansida — AI Study Assistant*\n\n"
            "Upload any *PDF, Word, PPT, CSV, image, or voice note*, or pick a study mode:"
        )
        rows = [
            {"id": "quiz", "title": "Quiz Me", "description": "5 MCQs on any topic"},
            {"id": "flashcard", "title": "Flashcards", "description": "Active-recall cards + hooks"},
            {"id": "revision", "title": "Quick Revision", "description": "Exam-focused cheat sheet"},
            {"id": "teach", "title": "Teach Me", "description": "Intuition, examples & checks"},
            {"id": "plan", "title": "Study Plan", "description": "Realistic day-by-day schedule"},
            {"id": "project", "title": "Project Ideas", "description": "Practical portfolio builds"},
        ]
    return send_list(to, body, "Study Menu", rows)


def _send(payload: dict) -> bool:
    url = _api_url()
    headers = _headers()
    for attempt in range(3):
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=15)
            if response.status_code == 200:
                print(f"[SENDER] Message sent to {payload.get('to')}")
                return True
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(1.0 * (attempt + 1))
                continue
            print(f"[SENDER] Failed ({response.status_code}): {response.text[:300]}")
            return False
        except Exception as e:
            if attempt < 2:
                time.sleep(1.0 * (attempt + 1))
                continue
            print(f"[SENDER] Exception: {e}")
            return False
    return False
