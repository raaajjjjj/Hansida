from whatsapp.sender import send_text
from core.llm import get_response_async
from core.embeddings import has_document, retrieve_context_async
from core.session import get_session, update_session, get_doc_text


async def start_revision(phone: str):
    session  = get_session(phone)
    has_doc  = has_document(phone)
    topic    = session.get("current_topic")

    if not has_doc and not topic:
        send_text(
            phone,
            "⚡ *Quick Revision!*\n\n"
            "What topic do you want to revise?\n\n"
            "Just type it! Example:\n"
            "• Newton's Laws\n"
            "• World War 2\n"
            "• Python Basics"
        )
        update_session(phone, mode="revision", waiting_for="revision_topic")
        return

    if has_doc:
        send_text(phone, "⚡ *Generating revision notes from your document...* please wait!")
        context = await retrieve_context_async(phone, "key points summary important concepts")
        prompt  = f"""Create last-minute revision notes from this content.

Content:
{context}

Include:
- 🎯 Key Concepts
- 📌 Important Facts/Dates/Formulas
- ⚡ Quick Tips
- 🔑 Must-Know Points

Keep it concise and exam-focused:"""
    else:
        send_text(phone, f"⚡ *Generating revision notes for {topic}...* please wait!")
        prompt  = f"""Create last-minute revision notes for: {topic}

Include:
- 🎯 Key Concepts
- 📌 Important Facts/Dates/Formulas
- ⚡ Quick Tips
- 🔑 Must-Know Points

Keep it concise and exam-focused:"""

    response = await get_response_async(prompt, phone)
    send_text(phone, f"⚡ *Revision Notes*\n\n{response}")
    send_text(phone, "Send *menu* to continue. 📚")
