from whatsapp.sender import send_text, send_buttons
from core.llm import get_response_async
from core.embeddings import has_document, retrieve_context_async
from core.session import (
    get_session, update_session,
    get_flashcard_state, get_doc_text,
    reset_flashcards as session_reset_flashcards,
)


# ── Flashcards ────────────────────────────────────────────
async def start_flashcards(phone: str):
    session  = get_session(phone)
    has_doc  = has_document(phone)
    doc_text = get_doc_text(phone)
    topic    = session.get("current_topic")

    # No doc, no topic → ask first
    if not has_doc and not topic:
        send_text(
            phone,
            "🃏 *Flashcards!*\n\n"
            "What topic should I create flashcards for?\n\n"
            "Just type it! Example:\n"
            "• Human Biology\n"
            "• JavaScript Basics\n"
            "• Chemical Bonding"
        )
        update_session(phone, waiting_for="flashcard_topic")
        return

    send_text(phone, "🃏 *Generating flashcards...* please wait!")

    if has_doc and doc_text:
        context = await retrieve_context_async(phone, "key concepts definitions terms")
        prompt  = f"""Generate 8 flashcards from this content.

Content:
{context}

Format EXACTLY like this:
CARD 1:
FRONT: [concept or question]
BACK: [answer or explanation]

CARD 2:
FRONT: ...
BACK: ...

Generate all 8 cards:"""
    else:
        prompt = f"""Generate 8 flashcards about: {topic}

Format EXACTLY like this:
CARD 1:
FRONT: [concept or question]
BACK: [answer or explanation]

CARD 2:
FRONT: ...
BACK: ...

Generate all 8 cards:"""

    raw   = await get_response_async(prompt, phone)
    cards = parse_flashcards(raw)

    if not cards:
        send_text(phone, "❌ Couldn't generate flashcards. Please try again!")
        return

    update_session(
        phone,
        mode="flashcard",
        flashcard_active=True,
        flashcards=cards,
        flashcard_index=0
    )

    send_text(phone, f"🃏 *{len(cards)} Flashcards Ready!*\n\nI'll send them one by one.")
    send_next_flashcard(phone)


def send_next_flashcard(phone: str):
    state = get_flashcard_state(phone)
    cards = state["cards"]
    index = state["index"]

    if index >= len(cards):
        send_text(
            phone,
            "🎉 *All flashcards done!*\n\n"
            "Send *menu* to continue."
        )
        session_reset_flashcards(phone)
        return

    card  = cards[index]
    total = len(cards)

    send_text(
        phone,
        f"🃏 *Card {index + 1}/{total}*\n\n"
        f"📌 *FRONT:*\n{card['front']}\n\n"
        f"━━━━━━━━━━━━━━━\n\n"
        f"💡 *BACK:*\n{card['back']}"
    )

    if index < total - 1:
        send_buttons(
            phone,
            "Continue?",
            [{"id": "next_card", "title": "Next Card"}]
        )


async def handle_flashcard_nav(phone: str, text: str):
    lower = text.lower().strip()
    if lower in ["next_card", "next", "➡️ next card"]:
        state = get_flashcard_state(phone)
        update_session(phone, flashcard_index=state["index"] + 1)
        send_next_flashcard(phone)
    else:
        send_next_flashcard(phone)


# ── Flashcard Parser ──────────────────────────────────────
def parse_flashcards(raw: str) -> list:
    cards  = []
    blocks = raw.strip().split("CARD ")

    for block in blocks[1:]:
        try:
            lines = block.strip().split("\n")
            front = ""
            back  = ""

            for line in lines:
                line = line.strip()
                if line.startswith("FRONT:"):
                    front = line.split(":", 1)[1].strip()
                elif line.startswith("BACK:"):
                    back = line.split(":", 1)[1].strip()

            if front and back:
                cards.append({"front": front, "back": back})
        except Exception:
            continue

    return cards
