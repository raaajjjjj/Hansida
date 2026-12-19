"""Exam-focused revision cheat-sheet generator."""

from core.embeddings import has_document, retrieve_context_async
from core.llm import get_response_async
from core.session import get_session, update_session
from whatsapp.sender import send_text


async def start_revision(phone: str) -> None:
    session = get_session(phone)
    has_doc = has_document(phone)
    topic = session.get("current_topic")

    if not has_doc and not topic:
        send_text(
            phone,
            "⚡ *Quick Revision!*\n\n"
            "What topic do you want an exam cheat sheet for?\n\n"
            "Examples: • *Backpropagation*  • *TCP Congestion Control*  • *Thermodynamics*",
        )
        update_session(phone, mode="revision", waiting_for="revision_topic")
        return

    if has_doc:
        send_text(phone, "⚡ *Building revision cheat sheet from your document...*")
        context = await retrieve_context_async(phone, "key points summary formulas important concepts", top_k=6)
        source_block = f"Content:\n{context}"
    else:
        send_text(phone, f"⚡ *Building revision cheat sheet for {topic}...*")
        source_block = f"Topic: {topic}"

    prompt = (
        f"Create a crisp, high-yield exam revision cheat sheet.\n\n{source_block}\n\n"
        "Use WhatsApp formatting (*bold* headings, • bullets):\n"
        "*1. Core Takeaways* (3-5 bullets)\n"
        "*2. Key Formulas / Definitions*\n"
        "*3. High-Yield Exam Traps* (common mistakes to avoid)\n"
        "*4. 30-Second Recall Checklist* (3 self-test prompts)"
    )

    response = await get_response_async(prompt, phone, save_history=False, task="revision")
    send_text(phone, f"⚡ *Revision Cheat Sheet*\n\n{response}")
    send_text(phone, "Send *quiz* to test yourself or *menu* for options.")
