"""Active-recall flashcard generator and interactive card stepper."""

import re

from core.embeddings import has_document, retrieve_context_async
from core.llm import get_response_async
from core.session import (
    get_doc_text,
    get_flashcard_state,
    get_session,
    reset_flashcards as session_reset_flashcards,
    update_session,
)
from whatsapp.sender import send_buttons, send_text


async def start_flashcards(phone: str) -> None:
    session = get_session(phone)
    has_doc = has_document(phone)
    doc_text = get_doc_text(phone)
    topic = session.get("current_topic")

    if not has_doc and not topic:
        send_text(
            phone,
            "🃏 *Flashcards!*\n\n"
            "What topic should I create active-recall cards for?\n\n"
            "Examples: • *Neural Networks*  • *DBMS Normalization*  • *Human Anatomy*",
        )
        update_session(phone, waiting_for="flashcard_topic")
        return

    send_text(phone, "🃏 *Generating 8 active-recall flashcards...* please wait.")

    if has_doc and doc_text:
        context = await retrieve_context_async(phone, "definitions core concepts theorems terms", top_k=6)
        source_block = f"Use this document content:\n{context}"
    else:
        source_block = f"Topic: {topic}"

    prompt = (
        f"Generate 8 high-yield active-recall flashcards.\n\n{source_block}\n\n"
        "Format EXACTLY like this:\n"
        "CARD 1:\n"
        "FRONT: [concise prompt or concept]\n"
        "BACK: [clear answer + 1-line memory hook or intuition]\n\n"
        "CARD 2:\n"
        "FRONT: ...\n"
        "BACK: ..."
    )

    raw = await get_response_async(prompt, phone, save_history=False, task="flashcard")
    cards = parse_flashcards(raw)

    if not cards:
        send_text(phone, "❌ Couldn't generate flashcards cleanly. Please try again!")
        return

    update_session(
        phone,
        mode="flashcard",
        flashcard_active=True,
        flashcards=cards,
        flashcard_index=0,
    )

    send_text(phone, f"🃏 *{len(cards)} Flashcards Ready!*")
    send_next_flashcard(phone)


def send_next_flashcard(phone: str) -> None:
    state = get_flashcard_state(phone)
    cards = state["cards"]
    index = state["index"]

    if index >= len(cards):
        send_text(phone, "🎉 *All flashcards complete!*\n\nSend *menu* to continue.")
        session_reset_flashcards(phone)
        return

    card = cards[index]
    total = len(cards)

    send_text(
        phone,
        f"🃏 *Card {index + 1}/{total}*\n\n"
        f"📌 *FRONT:*\n{card['front']}\n\n"
        "━━━━━━━━━━━━━━━\n\n"
        f"💡 *BACK:*\n{card['back']}",
    )

    if index < total - 1:
        send_buttons(
            phone,
            "Ready for the next card?",
            [
                {"id": "next_card", "title": "Next Card"},
                {"id": "exit_cards", "title": "Exit Cards"},
            ],
        )
    else:
        session_reset_flashcards(phone)
        send_text(phone, "🎉 *Deck finished!* Send *menu* to quiz yourself or keep studying.")


async def handle_flashcard_nav(phone: str, text: str) -> None:
    lower = text.lower().strip()
    if lower in ("exit_cards", "exit", "stop", "cancel", "quit"):
        session_reset_flashcards(phone)
        send_text(phone, "🛑 Exited flashcards. Send *menu* to choose another mode.")
        return

    state = get_flashcard_state(phone)
    update_session(phone, flashcard_index=state["index"] + 1)
    send_next_flashcard(phone)


def parse_flashcards(raw: str) -> list[dict]:
    cards: list[dict] = []
    cleaned = re.sub(r"\*\*", "", raw.strip())
    blocks = re.split(r"CARD\s+\d*\s*:?", cleaned, flags=re.I)

    for block in blocks[1:]:
        front = ""
        back = ""
        for line in block.strip().splitlines():
            line = line.strip()
            if re.match(r"^FRONT\s*:", line, re.I):
                front = line.split(":", 1)[1].strip()
            elif re.match(r"^BACK\s*:", line, re.I):
                back = line.split(":", 1)[1].strip()
        if front and back:
            cards.append({"front": front, "back": back})

    return cards
