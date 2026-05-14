import os
import requests
from dotenv import load_dotenv

load_dotenv()

WHATSAPP_TOKEN   = os.getenv("WHATSAPP_TOKEN")
PHONE_NUMBER_ID  = os.getenv("PHONE_NUMBER_ID")
API_URL = f"https://graph.facebook.com/v19.0/{PHONE_NUMBER_ID}/messages"

HEADERS = {
    "Authorization": f"Bearer {WHATSAPP_TOKEN}",
    "Content-Type":  "application/json"
}


# ── Send plain text ───────────────────────────────────────
def send_text(to: str, message: str):
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": message}
    }
    return _send(payload)


# ── Send image ────────────────────────────────────────────
def send_image(to: str, image_path: str, caption: str = ""):
    # First upload image to WhatsApp media
    media_id = _upload_media(image_path)
    if not media_id:
        return send_text(to, "Failed to send image.")

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "image",
        "image": {
            "id": media_id,
            "caption": caption
        }
    }
    return _send(payload)


# ── Send buttons (up to 3 options) ───────────────────────
def send_buttons(to: str, body_text: str, buttons: list):
    """
    buttons = [
        {"id": "A", "title": "Option A"},
        {"id": "B", "title": "Option B"},
    ]
    """
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": body_text},
            "action": {
                "buttons": [
                    {
                        "type": "reply",
                        "reply": {
                            "id":    btn["id"],
                            "title": btn["title"][:20]  # max 20 chars
                        }
                    }
                    for btn in buttons[:3]  # max 3 buttons
                ]
            }
        }
    }
    return _send(payload)


# ── Send list (up to 10 options) ──────────────────────────
def send_list(to: str, body_text: str, button_text: str, rows: list):
    """
    rows = [
        {"id": "1", "title": "Option 1", "description": "..."},
        {"id": "2", "title": "Option 2", "description": "..."},
    ]
    """
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "list",
            "body": {"text": body_text},
            "action": {
                "button": button_text[:20],
                "sections": [{
                    "title": "Options",
                    "rows": [
                        {
                            "id":          row["id"],
                            "title":       row["title"][:24],
                            "description": row.get("description", "")[:72]
                        }
                        for row in rows[:10]  # max 10 rows
                    ]
                }]
            }
        }
    }
    return _send(payload)


# ── Send quiz question with options ──────────────────────
def send_quiz_question(to: str, question: str, options: list, q_num: int, total: int):
    """
    options = ["option A text", "option B text", "option C text", "option D text"]
    """
    header = f"Question {q_num}/{total}"
    body   = f"{header}\n\n{question}"

    rows = [
        {
            "id":    chr(65 + i),        # A, B, C, D
            "title": f"{chr(65+i)}) {options[i]}"
        }
        for i in range(len(options))
    ]

    return send_list(to, body, "Choose Answer", rows)


# ── Send welcome menu ─────────────────────────────────────
def send_welcome(to: str, has_doc: bool = False):
    if has_doc:
        body = (
            "*Document received!*\n\n"
            "What would you like to do with it?"
        )
        rows = [
            {"id": "quiz",      "title": "Take a Quiz",        "description": "MCQ quiz from your doc"},
            {"id": "flashcard", "title": "Flashcards",          "description": "Visual flashcard cards"},
            {"id": "revision",  "title": "Quick Revision",      "description": "Last minute summary"},
            {"id": "teach",     "title": "Explain Topics",      "description": "Teach me this doc"},
            {"id": "chat",      "title": "Chat with Doc",       "description": "Ask anything about it"},
        ]
    else:
        body = (
            "*Welcome to Study Bot!*\n\n"
            "I can help you learn anything. What do you need?"
        )
        rows = [
            {"id": "quiz",      "title": "Quiz Me",             "description": "Quiz on any topic"},
            {"id": "flashcard", "title": "Flashcards",          "description": "Create flashcards"},
            {"id": "revision",  "title": "Quick Revision",      "description": "Summarize a topic"},
            {"id": "teach",     "title": "Teach Me",            "description": "Explain a concept"},
            {"id": "project",   "title": "Project Ideas",       "description": "Get project ideas"},
        ]

    return send_list(to, body, "Choose Option", rows)


# ── Upload media to WhatsApp ──────────────────────────────
def _upload_media(file_path: str) -> str:
    url = f"https://graph.facebook.com/v19.0/{PHONE_NUMBER_ID}/media"

    # Detect mime type
    ext = os.path.splitext(file_path)[1].lower()
    mime_types = {
        ".jpg":  "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png":  "image/png",
        ".pdf":  "application/pdf",
        ".mp4":  "video/mp4",
    }
    mime = mime_types.get(ext, "application/octet-stream")

    try:
        with open(file_path, "rb") as f:
            response = requests.post(
                url,
                headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}"},
                files={"file": (os.path.basename(file_path), f, mime)},
                data={"messaging_product": "whatsapp"}
            )
        result = response.json()
        return result.get("id")
    except Exception as e:
        print(f"[SENDER] Media upload failed: {e}")
        return None


# ── Core send function ────────────────────────────────────
def _send(payload: dict) -> bool:
    try:
        response = requests.post(API_URL, headers=HEADERS, json=payload)
        result   = response.json()

        if response.status_code == 200:
            print(f"[SENDER] Message sent to {payload['to']}")
            return True
        else:
            print(f"[SENDER] Failed: {result}")
            return False

    except Exception as e:
        print(f"[SENDER] Exception: {e}")
        return False