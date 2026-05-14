from whatsapp.sender import send_text
from core.embeddings import has_document
from core.session import update_session


async def start_teach(phone: str):
    has_doc = has_document(phone)

    if has_doc:
        send_text(
            phone,
            "🎓 *Teaching Mode!*\n\n"
            "What topic from the document would you like me to explain?\n\n"
            "Just type your question or topic!"
        )
    else:
        send_text(
            phone,
            "🎓 *Teaching Mode!*\n\n"
            "What topic would you like to learn about?\n\n"
            "Just type it!"
        )

    update_session(phone, mode="teach")
