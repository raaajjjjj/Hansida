import os
import requests
from dotenv import load_dotenv

load_dotenv()

WHATSAPP_TOKEN  = os.getenv("WHATSAPP_TOKEN")


# ── Main parser ───────────────────────────────────────────
def parse_message(data: dict) -> dict | None:
    """
    Parse raw WhatsApp webhook payload.
    Returns clean message dict or None if not a valid message.
    """
    try:
        entry   = data["entry"][0]
        changes = entry["changes"][0]
        value   = changes["value"]

        # Ignore status updates (delivered, read, etc.)
        if "statuses" in value:
            return None

        messages = value.get("messages")
        if not messages:
            return None

        message  = messages[0]
        phone    = message["from"]
        msg_id   = message["id"]
        msg_type = message["type"]

        result = {
            "phone":    phone,
            "msg_id":   msg_id,
            "type":     msg_type,
            "text":     None,
            "file_path": None,
            "mime_type": None,
            "button_id": None,
            "list_id":   None,
        }

        # ── Text message ──────────────────────────────────
        if msg_type == "text":
            result["text"] = message["text"]["body"].strip()

        # ── Interactive button reply ──────────────────────
        elif msg_type == "interactive":
            interactive = message["interactive"]
            itype       = interactive["type"]

            if itype == "button_reply":
                result["button_id"] = interactive["button_reply"]["id"]
                result["text"]      = interactive["button_reply"]["title"]

            elif itype == "list_reply":
                result["list_id"] = interactive["list_reply"]["id"]
                result["text"]    = interactive["list_reply"]["title"]

        # ── Document ──────────────────────────────────────
        elif msg_type == "document":
            doc              = message["document"]
            result["mime_type"] = doc.get("mime_type", "")
            file_path        = download_media(
                doc["id"],
                doc.get("filename", "document")
            )
            result["file_path"] = file_path

        # ── Image ─────────────────────────────────────────
        elif msg_type == "image":
            img              = message["image"]
            result["mime_type"] = img.get("mime_type", "image/jpeg")
            result["text"]   = img.get("caption", "")
            file_path        = download_media(
                img["id"],
                "image.jpg"
            )
            result["file_path"] = file_path

        # ── Audio ─────────────────────────────────────────
        elif msg_type == "audio":
            audio            = message["audio"]
            result["mime_type"] = audio.get("mime_type", "audio/ogg")
            file_path        = download_media(
                audio["id"],
                "audio.ogg"
            )
            result["file_path"] = file_path

        else:
            print(f"[PARSER] Unsupported message type: {msg_type}")
            return None

        print(f"[PARSER] Parsed: type={msg_type}, phone={phone}")
        return result

    except (KeyError, IndexError) as e:
        print(f"[PARSER] Parse error: {e}")
        return None


# ── Download media from WhatsApp ──────────────────────────
def download_media(media_id: str, filename: str) -> str | None:
    """Download media file from WhatsApp and save locally."""
    try:
        # Step 1 - Get media URL
        url      = f"https://graph.facebook.com/v19.0/{media_id}"
        headers  = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
        response = requests.get(url, headers=headers)
        media_url = response.json().get("url")

        if not media_url:
            print(f"[PARSER] No media URL for {media_id}")
            return None

        # Step 2 - Download file
        file_response = requests.get(media_url, headers=headers)

        # Step 3 - Save to temp folder
        os.makedirs("temp", exist_ok=True)
        file_path = os.path.join("temp", filename)

        with open(file_path, "wb") as f:
            f.write(file_response.content)

        print(f"[PARSER] Downloaded media -> {file_path}")
        return file_path

    except Exception as e:
        print(f"[PARSER] Download failed: {e}")
        return None