from whatsapp.sender import send_text
from core.llm import get_response_async
from core.embeddings import has_document, retrieve_context_async
from core.session import (
    get_session, update_session,
    get_mode, get_doc_text,
)

# ── Delayed imports to avoid circular dependencies ────────
def _lazy_imports():
    from features.revision import start_revision
    from features.quiz import start_quiz
    from features.flashcard import start_flashcards
    return start_revision, start_quiz, start_flashcards


async def handle_chat(phone: str, text: str):
    session     = get_session(phone)
    mode        = get_mode(phone)
    has_doc     = has_document(phone)
    doc_text    = get_doc_text(phone)
    waiting_for = session.get("waiting_for")

    start_revision, start_quiz, start_flashcards = _lazy_imports()

    # ── Waiting for topic inputs ──────────────────────────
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

    # Update topic
    update_session(phone, current_topic=text[:100])

    # Build prompt
    if has_doc and doc_text:
        context = await retrieve_context_async(phone, text)
        prompt  = f"""You are a helpful academic assistant.

Use this context from the user's document to answer:
{context}

User question: {text}

Answer helpfully and clearly:"""

    elif mode == "teach":
        prompt = f"""You are an expert teacher. Explain this topic clearly:

Topic: {text}

Provide:
- Simple explanation
- Key concepts
- Examples
- Common misconceptions

Explain in a friendly, easy-to-understand way:"""

    elif mode == "project":
        prompt = f"""Generate creative project ideas for: {text}

Provide 3 project ideas with:
- Project name
- Description
- Key features
- Skills learned
- Difficulty level

Make them practical and interesting:"""

    else:
        prompt = text

    response = await get_response_async(prompt, phone)
    send_text(phone, response)


def send_help(phone: str):
    send_text(
        phone,
        "📖 *Study Bot Help*\n\n"
        "*Commands:*\n"
        "• *menu* — Show main menu\n"
        "• *reset* — Clear session\n"
        "• *help* — Show this message\n\n"
        "*Features:*\n"
        "• 📝 Quiz — MCQ questions\n"
        "• 🃏 Flashcards — Study cards\n"
        "• ⚡ Revision — Quick summary\n"
        "• 🎓 Teach — Topic explanation\n"
        "• 🚀 Projects — Project ideas\n\n"
        "*Tip:* Upload any PDF, Word, or image to study from it!"
    )
