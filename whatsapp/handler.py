"""Main WhatsApp message router supporting text, docs, images, voice notes, and menus."""

import asyncio
import os

from core.document import process_document
from core.embeddings import delete_document, get_filename, has_document, store_document_async
from core.llm import get_response_async, reset_chat, transcribe_audio_async
from core.session import (
    clear_document_state,
    get_mode,
    is_flashcard_active,
    is_quiz_active,
    mark_message_seen,
    reset_flashcards,
    reset_quiz,
    reset_session,
    update_session,
)
from features.chat import handle_chat, send_help
from features.flashcard import handle_flashcard_nav, start_flashcards
from features.planner import start_plan
from features.project import start_project
from features.quiz import handle_quiz_answer, start_quiz
from features.revision import start_revision
from features.teach import start_teach
from whatsapp.parser import parse_message
from whatsapp.sender import mark_as_read, send_text, send_welcome


async def handle_message(data: dict) -> None:
    msg = parse_message(data)
    if not msg:
        return

    msg_id = msg.get("msg_id", "")
    if not mark_message_seen(msg_id):
        print(f"[HANDLER] Skipping duplicate msg_id={msg_id}")
        return

    phone = msg["phone"]
    mark_as_read(msg_id)
    print(f"[HANDLER] Message from {phone}: type={msg['type']}")

    if msg["file_path"]:
        await handle_file(phone, msg)
        return

    text = msg["text"] or ""
    list_id = msg["list_id"]
    btn_id = msg["button_id"]

    lower = text.lower().strip()

    if lower in ("cancel", "stop") and (is_quiz_active(phone) or is_flashcard_active(phone)):
        reset_quiz(phone)
        reset_flashcards(phone)
        send_text(phone, "🛑 Exited active session. Send *menu* to continue.")
        return

    if is_quiz_active(phone):
        await handle_quiz_answer(phone, btn_id or list_id or text)
        return

    if is_flashcard_active(phone):
        await handle_flashcard_nav(phone, btn_id or list_id or text)
        return

    if list_id or btn_id:
        await handle_menu_choice(phone, list_id or btn_id)
        return

    if lower in ("hi", "hello", "hey", "start", "menu"):
        doc_flag = has_document(phone)
        send_welcome(phone, doc_flag, get_filename(phone) if doc_flag else None)
        return

    if lower in ("reset", "clear", "restart"):
        reset_session(phone)
        reset_chat(phone)
        delete_document(phone)
        send_text(phone, "🔄 Session and document cleared! Send *menu* to start fresh.")
        return

    if lower == "cleardoc":
        delete_document(phone)
        clear_document_state(phone)
        send_text(phone, "🗑️ Uploaded document removed. Ask anything or upload a new file!")
        return

    if lower == "status":
        doc_flag = has_document(phone)
        doc_name = get_filename(phone) if doc_flag else "None"
        send_text(
            phone,
            f"📊 *Session Status*\n• Mode: *{get_mode(phone)}*\n• Document: *{doc_name}*",
        )
        return

    if lower == "help":
        send_help(phone)
        return

    await handle_chat(phone, text)


async def handle_file(phone: str, msg: dict) -> None:
    file_path = msg["file_path"]
    mime = msg["mime_type"] or ""

    if mime.startswith("audio/"):
        send_text(phone, "🎙️ Transcribing your voice note...")
        transcript = await transcribe_audio_async(file_path)
        if not transcript:
            send_text(phone, "❌ Couldn't transcribe that voice note. Please try typing or sending a clearer recording.")
            return
        send_text(phone, f"🗣️ *Heard:* _{transcript}_")
        await handle_chat(phone, transcript)
        return

    if mime.startswith("image/"):
        send_text(phone, "🖼️ Reading your image...")
        caption = msg.get("text") or "Explain the concepts, equations, or questions in this image clearly."
        response = await get_response_async(caption, phone, file_path)
        send_text(phone, response)
        return

    send_text(phone, "📄 Processing and indexing your document... please wait!")
    try:
        text = await asyncio.to_thread(process_document, file_path)
        if not text or len(text.strip()) < 40 or text.startswith("Unsupported file type"):
            send_text(phone, "❌ Couldn't extract readable text from this file. Try PDF, DOCX, PPTX, TXT, CSV, or an image.")
            return

        filename = os.path.basename(file_path).split("_", 1)[-1]
        chunks = await store_document_async(phone, text, filename)
        update_session(phone, has_doc=True, doc_filename=filename, doc_text=text, mode="chat")

        send_text(
            phone,
            f"✅ *{filename}* ready!\n• {chunks} indexed chunks\n• {len(text):,} characters extracted",
        )
        send_welcome(phone, has_doc=True, filename=filename)
    except Exception as e:
        print(f"[HANDLER] File error: {e}")
        send_text(phone, f"❌ Error processing file: {e}")


async def handle_menu_choice(phone: str, choice: str) -> None:
    choice = choice.lower().strip()
    if choice == "quiz":
        await start_quiz(phone)
    elif choice == "flashcard":
        await start_flashcards(phone)
    elif choice == "revision":
        await start_revision(phone)
    elif choice == "teach":
        await start_teach(phone)
    elif choice == "plan":
        await start_plan(phone)
    elif choice == "project":
        await start_project(phone)
    elif choice == "chat":
        update_session(phone, mode="chat", waiting_for=None)
        send_text(phone, "💬 *Chat mode active!* Ask me anything about your document or any subject.")
    else:
        doc_flag = has_document(phone)
        send_welcome(phone, doc_flag, get_filename(phone) if doc_flag else None)
