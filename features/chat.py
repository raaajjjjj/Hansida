"""Chat, grounded RAG Q&A, Feynman Teach mode, Project mode, and Help."""

from core.embeddings import get_filename, has_document, retrieve_context_async
from core.llm import get_response_async
from core.session import get_doc_text, get_mode, get_session, update_session
from whatsapp.sender import send_text


def _lazy_imports():
    from features.flashcard import start_flashcards
    from features.planner import start_plan
    from features.quiz import start_quiz
    from features.revision import start_revision

    return start_revision, start_quiz, start_flashcards, start_plan


async def handle_chat(phone: str, text: str) -> None:
    session = get_session(phone)
    mode = get_mode(phone)
    has_doc = has_document(phone)
    doc_text = get_doc_text(phone)
    waiting_for = session.get("waiting_for")

    start_revision, start_quiz, start_flashcards, start_plan = _lazy_imports()

    if waiting_for == "revision_topic":
        update_session(phone, current_topic=text, waiting_for=None)
        await start_revision(phone)
        return

    if waiting_for == "quiz_topic":
        update_session(phone, current_topic=text, waiting_for=None)
        await start_quiz(phone)
        return

    if waiting_for == "flashcard_topic":
        update_session(phone, current_topic=text, waiting_for=None)
        await start_flashcards(phone)
        return

    if waiting_for == "plan_topic":
        update_session(phone, current_topic=text, waiting_for=None)
        await start_plan(phone)
        return

    update_session(phone, current_topic=text[:120])

    if has_doc and doc_text:
        context = await retrieve_context_async(phone, text, top_k=5)
        filename = get_filename(phone)
        prompt = (
            f"You are answering a student's question grounded in their uploaded document ({filename}).\n\n"
            f"Retrieved Excerpts:\n{context}\n\n"
            f"Student Question: {text}\n\n"
            "Instructions:\n"
            "1. Answer directly from the excerpts and reference excerpt numbers like [Excerpt #2] when relevant.\n"
            "2. If the excerpts do NOT contain the answer, state clearly: 'Not covered in the uploaded excerpts' "
            "and then provide a concise explanation from general knowledge.\n"
            "3. Use WhatsApp formatting (*bold* titles, • bullets, concise sections)."
        )
    elif mode == "teach":
        prompt = (
            f"Explain this topic like a great personal tutor: {text}\n\n"
            "Structure your reply cleanly for WhatsApp:\n"
            "*1. Core Intuition* (plain-language mental model or analogy)\n"
            "*2. How It Works* (3-4 crisp bullet points)\n"
            "*3. Concrete Example* (worked step or code/math snippet)\n"
            "*4. Common Exam Trap* (what students usually mix up)\n"
            "*5. Quick Check* (1 short question for the student to test themselves)"
        )
    elif mode == "project":
        prompt = (
            f"Design 3 practical, resume-worthy project ideas for: {text}\n\n"
            "For each project include:\n"
            "• *Name & Hook*\n"
            "• *Core Tech Stack*\n"
            "• *Key Deliverable* (what makes it stand out)\n"
            "• *Difficulty & Scope* (weekend vs. 2-week build)"
        )
    else:
        prompt = text

    response = await get_response_async(prompt, phone)
    send_text(phone, response)


def send_help(phone: str) -> None:
    send_text(
        phone,
        "📖 *Hansida Study Assistant — Help*\n\n"
        "*Commands:*\n"
        "• *menu* — Open interactive study menu\n"
        "• *status* — Check active mode & uploaded file\n"
        "• *cleardoc* — Remove uploaded document\n"
        "• *cancel* — Exit an active quiz or flashcards\n"
        "• *reset* — Clear session and chat memory\n\n"
        "*Study Modes:*\n"
        "• 📝 *Quiz* — 5 MCQs with instant explanations\n"
        "• 🃏 *Flashcards* — Active-recall cards + memory hooks\n"
        "• ⚡ *Revision* — Exam-ready cheat sheet\n"
        "• 🎓 *Teach* — Intuition, examples & exam traps\n"
        "• 🗓️ *Study Plan* — Realistic day-by-day schedule\n"
        "• 🚀 *Projects* — Portfolio-ready build ideas\n\n"
        "*Tip:* Send any *PDF, DOCX, PPTX, CSV, Excel, image, or voice note* directly!",
    )
