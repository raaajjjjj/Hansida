import os
import asyncio

from whatsapp.parser import parse_message
from whatsapp.sender import send_text, send_welcome
from core.llm import get_response_async, reset_chat
from core.document import process_document
from core.embeddings import store_document_async, has_document
from core.session import (
    get_session, update_session, reset_session,
    get_mode, is_quiz_active, is_flashcard_active,
    get_doc_text
)
from features.quiz import start_quiz, handle_quiz_answer
from features.flashcard import start_flashcards, handle_flashcard_nav
from features.revision import start_revision
from features.teach import start_teach
from features.project import start_project
from features.chat import handle_chat, send_help


# ── Main entry point ──────────────────────────────────────
async def handle_message(data: dict):
    msg = parse_message(data)
    if not msg:
        return

    phone = msg["phone"]
    print(f"[HANDLER] Message from {phone}: {msg}")

    if msg["file_path"]:
        await handle_file(phone, msg)
        return

    text    = msg["text"] or ""
    list_id = msg["list_id"]
    btn_id  = msg["button_id"]

    # ── Active quiz → handle answer FIRST ────────────────
    if is_quiz_active(phone):
        answer = btn_id or list_id or text
        await handle_quiz_answer(phone, answer)
        return

    # ── Active flashcard → handle nav FIRST ──────────────
    if is_flashcard_active(phone):
        nav = btn_id or list_id or text
        await handle_flashcard_nav(phone, nav)
        return

    # ── Menu selection ────────────────────────────────────
    if list_id or btn_id:
        choice = list_id or btn_id
        await handle_menu_choice(phone, choice)
        return

    # ── Commands ──────────────────────────────────────────
    lower = text.lower().strip()

    if lower in ["hi", "hello", "hey", "start", "menu"]:
        send_welcome(phone, has_document(phone))
        return

    if lower in ["reset", "clear", "restart"]:
        reset_session(phone)
        reset_chat(phone)
        send_text(phone, "Session reset! Starting fresh.\n\nSend *menu* to see options.")
        return

    if lower in ["help"]:
        send_help(phone)
        return

    # ── Regular chat ──────────────────────────────────────
    await handle_chat(phone, text)


# ── File handler ──────────────────────────────────────────
async def handle_file(phone: str, msg: dict):
    file_path = msg["file_path"]
    mime      = msg["mime_type"] or ""

    send_text(phone, "Processing your file... please wait!")

    # Images → send directly to LLM
    if mime.startswith("image/"):
        caption  = msg.get("text") or "What is in this document?"
        response = await get_response_async(caption, phone, file_path)
        send_text(phone, response)
        return

    # Documents → extract text → store in ChromaDB
    try:
        text = await asyncio.to_thread(process_document, file_path)
        if not text or len(text.strip()) < 50:
            send_text(phone, "Couldn't extract text from this file. Try a different format!")
            return

        filename = os.path.basename(file_path)
        chunks   = await store_document_async(phone, text, filename)

        update_session(
            phone,
            has_doc=True,
            doc_filename=filename,
            doc_text=text
        )

        send_text(
            phone,
            f"*{filename}* processed!\n"
            f"{chunks} chunks stored\n"
            f"{len(text)} characters extracted\n\n"
            f"What would you like to do with it?"
        )

        send_welcome(phone, has_doc=True)

    except Exception as e:
        print(f"[HANDLER] File error: {e}")
        send_text(phone, f"Error processing file: {str(e)}")


# ── Menu choice handler ───────────────────────────────────
async def handle_menu_choice(phone: str, choice: str):
    choice = choice.lower().strip()

    if choice == "quiz":
        await start_quiz(phone)
    elif choice == "flashcard":
        await start_flashcards(phone)
    elif choice == "revision":
        await start_revision(phone)
    elif choice == "teach":
        await start_teach(phone)
    elif choice == "project":
        await start_project(phone)
    elif choice == "chat":
        update_session(phone, mode="chat")
        send_text(
            phone,
            "*Chat mode active!*\n\n"
            "Ask me anything about your document or any topic!"
        )
    else:
        send_welcome(phone, has_document(phone))