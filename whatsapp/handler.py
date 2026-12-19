"""Main WhatsApp message router with tools, slash shortcuts, and interactive buttons."""

import asyncio
import os
import re

from core.document import process_document
from core.embeddings import delete_document, get_filename, has_document, store_document_async
from core.llm import get_response_async, reset_chat, transcribe_audio_async
from core.session import (
    clear_document_state,
    clear_tasks,
    get_mode,
    get_session,
    is_flashcard_active,
    is_quiz_active,
    mark_message_seen,
    mark_task_done,
    reset_flashcards,
    reset_quiz,
    reset_session,
    update_session,
)
from core.tools import safe_calculate
from features.builder import start_build
from features.chat import handle_chat, send_help
from features.flashcard import handle_flashcard_nav, start_flashcards
from features.planner import handle_task_command, send_tasks_view, start_plan
from features.project import start_project
from features.quiz import handle_quiz_answer, start_quiz
from features.research import start_research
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
        await handle_interactive_choice(phone, list_id or btn_id)
        return

    if lower in ("hi", "hello", "hey", "start", "menu", "/menu"):
        doc_flag = has_document(phone)
        send_welcome(phone, doc_flag, get_filename(phone) if doc_flag else None)
        return

    if lower in ("reset", "clear", "restart", "/reset"):
        reset_session(phone)
        reset_chat(phone)
        delete_document(phone)
        send_text(phone, "🔄 Session, tasks, and document cleared! Send *menu* to start fresh.")
        return

    if lower in ("cleardoc", "/cleardoc"):
        delete_document(phone)
        clear_document_state(phone)
        send_text(phone, "🗑️ Uploaded document removed. Ask anything or upload a new file!")
        return

    if lower in ("status", "/status"):
        doc_flag = has_document(phone)
        doc_name = get_filename(phone) if doc_flag else "None"
        n_tasks = len(get_session(phone).get("tasks", []))
        send_text(
            phone,
            f"📊 *Session Status*\n• Mode: *{get_mode(phone)}*\n• Document: *{doc_name}*\n• Saved Tasks: *{n_tasks}*",
        )
        return

    if lower in ("help", "/help"):
        send_help(phone)
        return

    if handle_task_command(phone, text):
        return

    # ── Slash command shortcuts ───────────────────────────
    if lower.startswith("/calc "):
        expr = text.split(" ", 1)[1]
        val = safe_calculate(expr)
        if val is not None:
            send_text(phone, f"🧮 `{expr.strip()}` = *{val}*")
        else:
            send_text(phone, "❌ Could not evaluate expression. Example: */calc sqrt(144) + comb(6,2)*")
        return

    if lower == "/research" or lower.startswith("/research "):
        arg = text.split(" ", 1)[1] if " " in text else None
        await start_research(phone, arg)
        return

    if lower == "/build" or lower.startswith("/build "):
        arg = text.split(" ", 1)[1] if " " in text else None
        await start_build(phone, arg)
        return

    if lower == "/plan" or lower.startswith("/plan "):
        arg = text.split(" ", 1)[1] if " " in text else None
        await start_plan(phone, arg)
        return

    if lower in ("/quiz", "quiz"):
        await start_quiz(phone)
        return

    if lower in ("/cards", "/flashcards"):
        await start_flashcards(phone)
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
        response = await get_response_async(caption, phone, file_path, task="vision")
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


async def handle_interactive_choice(phone: str, choice: str) -> None:
    choice = choice.lower().strip()

    if choice == "btn_main_menu":
        doc_flag = has_document(phone)
        send_welcome(phone, doc_flag, get_filename(phone) if doc_flag else None)
        return
    if choice == "btn_quiz_topic":
        await start_quiz(phone)
        return
    if choice == "btn_flash_topic":
        await start_flashcards(phone)
        return
    if choice == "btn_plan_topic":
        await start_plan(phone)
        return
    if choice == "btn_build_code":
        await start_build(phone, follow_up_kind="code")
        return
    if choice == "btn_build_tests":
        await start_build(phone, follow_up_kind="tests")
        return
    if choice == "btn_clear_tasks":
        clear_tasks(phone)
        send_text(phone, "🗑️ Checklist cleared.")
        return

    done_btn = re.match(r"^btn_done_(\d+)$", choice)
    if done_btn:
        idx = int(done_btn.group(1))
        ok, _ = mark_task_done(phone, idx)
        if ok:
            send_text(phone, f"🎉 Task #{idx} marked done!")
        send_tasks_view(phone)
        return

    if choice == "research":
        await start_research(phone)
    elif choice == "build":
        await start_build(phone)
    elif choice == "quiz":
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
