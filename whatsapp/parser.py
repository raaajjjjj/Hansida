"""WhatsApp webhook payload parser and safe media downloader."""

import os
import re

import requests

from config import DATA_DIR, GRAPH_API_VERSION, WHATSAPP_TOKEN


def parse_message(data: dict) -> dict | None:
    """Parse raw WhatsApp webhook payload into a normalized message dict."""
    try:
        entry = data["entry"][0]
        value = entry["changes"][0]["value"]
        if "statuses" in value:
            return None

        messages = value.get("messages")
        if not messages:
            return None

        message = messages[0]
        phone = message["from"]
        msg_id = message["id"]
        msg_type = message["type"]

        result = {
            "phone": phone,
            "msg_id": msg_id,
            "type": msg_type,
            "text": None,
            "file_path": None,
            "mime_type": None,
            "button_id": None,
            "list_id": None,
        }

        if msg_type == "text":
            result["text"] = message["text"]["body"].strip()
        elif msg_type == "interactive":
            interactive = message["interactive"]
            itype = interactive["type"]
            if itype == "button_reply":
                result["button_id"] = interactive["button_reply"]["id"]
                result["text"] = interactive["button_reply"]["title"]
            elif itype == "list_reply":
                result["list_id"] = interactive["list_reply"]["id"]
                result["text"] = interactive["list_reply"]["title"]
        elif msg_type == "document":
            doc = message["document"]
            result["mime_type"] = doc.get("mime_type", "")
            result["file_path"] = download_media(doc["id"], doc.get("filename", "document"))
        elif msg_type == "image":
            img = message["image"]
            result["mime_type"] = img.get("mime_type", "image/jpeg")
            result["text"] = img.get("caption", "")
            result["file_path"] = download_media(img["id"], "image.jpg")
        elif msg_type == "audio":
            audio = message["audio"]
            result["mime_type"] = audio.get("mime_type", "audio/ogg")
            result["file_path"] = download_media(audio["id"], "voice.ogg")
        else:
            print(f"[PARSER] Unsupported message type: {msg_type}")
            return None

        print(f"[PARSER] Parsed: type={msg_type}, phone={phone}")
        return result
    except (KeyError, IndexError) as e:
        print(f"[PARSER] Parse error: {e}")
        return None


def download_media(media_id: str, filename: str) -> str | None:
    """Download media file from Meta Graph API to a collision-free temp path."""
    token = WHATSAPP_TOKEN or os.getenv("WHATSAPP_TOKEN", "")
    if not token:
        print("[PARSER] WHATSAPP_TOKEN not configured")
        return None
    try:
        url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{media_id}"
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(url, headers=headers, timeout=15)
        media_url = response.json().get("url")
        if not media_url:
            print(f"[PARSER] No media URL for {media_id}")
            return None

        file_response = requests.get(media_url, headers=headers, timeout=30)
        file_response.raise_for_status()

        temp_dir = os.path.join(DATA_DIR, "temp")
        os.makedirs(temp_dir, exist_ok=True)
        safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.basename(filename))
        file_path = os.path.join(temp_dir, f"{media_id}_{safe_name}")

        with open(file_path, "wb") as f:
            f.write(file_response.content)

        print(f"[PARSER] Downloaded media -> {file_path}")
        return file_path
    except Exception as e:
        print(f"[PARSER] Download failed: {e}")
        return None
