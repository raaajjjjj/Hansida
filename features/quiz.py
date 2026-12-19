"""Adaptive 5-question MCQ quiz generator, parser, and interactive runner."""

import re

from core.embeddings import has_document, retrieve_context_async
from core.llm import get_response_async
from core.session import (
    get_doc_text,
    get_quiz_state,
    get_session,
    reset_quiz as session_reset_quiz,
    update_session,
)
from whatsapp.sender import send_quiz_question, send_text


async def start_quiz(phone: str) -> None:
    session = get_session(phone)
    has_doc = has_document(phone)
    doc_text = get_doc_text(phone)
    topic = session.get("current_topic")

    if not has_doc and not topic:
        send_text(
            phone,
            "📝 *Quiz Time!*\n\n"
            "What topic should I quiz you on?\n\n"
            "Examples: • *Bayesian Probability*  • *Operating Systems*  • *Organic Chemistry*",
        )
        update_session(phone, waiting_for="quiz_topic")
        return

    send_text(phone, "📝 *Generating a 5-question quiz...* please wait a few seconds.")

    if has_doc and doc_text:
        context = await retrieve_context_async(phone, "key concepts definitions mechanisms formulas", top_k=6)
        source_block = f"Use ONLY these document excerpts:\n{context}"
    else:
        source_block = f"Topic: {topic}"

    prompt = (
        f"Create 5 conceptual multiple-choice questions (avoid trivial word-matching; include plausible distractors).\n\n"
        f"{source_block}\n\n"
        "Output EXACTLY in this plain format with a blank line between questions:\n"
        "Q1: [question text]\n"
        "A) [option A]\n"
        "B) [option B]\n"
        "C) [option C]\n"
        "D) [option D]\n"
        "ANSWER: [single letter A, B, C, or D]\n"
        "EXPLANATION: [1-2 sentence explanation of why the answer is right]\n"
    )

    raw = await get_response_async(prompt, phone, save_history=False, task="quiz")
    questions = parse_quiz(raw)

    if not questions:
        send_text(phone, "❌ Couldn't format the quiz cleanly. Please send *quiz* or try a clearer topic.")
        return

    update_session(
        phone,
        mode="quiz",
        quiz_active=True,
        quiz_questions=questions,
        quiz_index=0,
        quiz_score=0,
        quiz_total=len(questions),
    )

    send_text(phone, f"🎯 *Quiz Ready!* ({len(questions)} questions) — type *cancel* anytime to exit.")
    send_next_question(phone)


def send_next_question(phone: str) -> None:
    state = get_quiz_state(phone)
    questions = state["questions"]
    index = state["index"]

    if index >= len(questions):
        end_quiz(phone)
        return

    q = questions[index]
    send_quiz_question(phone, q["question"], q["options"], index + 1, state["total"])


async def handle_quiz_answer(phone: str, answer: str) -> None:
    lower = answer.lower().strip()
    if lower in ("cancel", "stop", "exit", "quit"):
        session_reset_quiz(phone)
        send_text(phone, "🛑 Quiz cancelled. Send *menu* to choose another mode.")
        return

    state = get_quiz_state(phone)
    questions = state["questions"]
    index = state["index"]

    if index >= len(questions):
        end_quiz(phone)
        return

    q = questions[index]
    correct_letter = q["answer"].upper().strip()[:1]
    match = re.search(r"\b([A-D])\b", answer.upper())
    user_letter = match.group(1) if match else answer.upper().strip()[:1]

    if user_letter == correct_letter:
        update_session(phone, quiz_score=state["score"] + 1)
        feedback = f"✅ *Correct!*\n\n💡 {q.get('explanation', '')}"
    else:
        opt_idx = ord(correct_letter) - ord("A")
        correct_text = q["options"][opt_idx] if 0 <= opt_idx < len(q["options"]) else "N/A"
        feedback = (
            f"❌ *Not quite!* Answer: *{correct_letter}) {correct_text}*\n\n"
            f"💡 {q.get('explanation', '')}"
        )

    send_text(phone, feedback)
    update_session(phone, quiz_index=index + 1)
    send_next_question(phone)


def end_quiz(phone: str) -> None:
    state = get_quiz_state(phone)
    score = state["score"]
    total = state["total"]
    pct = int((score / total) * 100) if total > 0 else 0

    if pct >= 80:
        emoji, msg = "🏆", "Strong mastery!"
    elif pct >= 60:
        emoji, msg = "👍", "Solid effort — review the ones you missed."
    elif pct >= 40:
        emoji, msg = "📚", "Getting there — try Quick Revision next."
    else:
        emoji, msg = "💪", "Good diagnostic run — switch to Teach Me to lock in the basics."

    send_text(
        phone,
        f"{emoji} *Quiz Complete!*\n\n"
        f"Score: *{score}/{total}* ({pct}%)\n"
        f"{msg}\n\n"
        "Send *menu* to continue.",
    )
    session_reset_quiz(phone)


def parse_quiz(raw: str) -> list[dict]:
    """Parse LLM quiz output robustly across Q1:/1./**Q1:** variations."""
    questions: list[dict] = []
    cleaned = re.sub(r"\*\*", "", raw.strip())
    blocks = re.split(r"\n(?=(?:Q\d+|\d+[\.\)])\s*:?)", cleaned)

    for block in blocks:
        lines = [ln.strip() for ln in block.strip().splitlines() if ln.strip()]
        if len(lines) < 5:
            continue

        question = ""
        options: list[str] = []
        answer = ""
        explanation = ""

        for line in lines:
            q_match = re.match(r"^(?:Q\d+|\d+)\s*[:.)]\s*(.+)$", line, re.I)
            opt_match = re.match(r"^([A-D])[).:\]]\s*(.+)$", line, re.I)
            ans_match = re.match(r"^ANSWER\s*:\s*([A-D])", line, re.I)
            exp_match = re.match(r"^EXPLANATION\s*:\s*(.+)$", line, re.I)

            if q_match and not opt_match and not ans_match and not exp_match and not question:
                question = q_match.group(1).strip()
            elif opt_match:
                options.append(opt_match.group(2).strip())
            elif ans_match:
                answer = ans_match.group(1).upper()
            elif exp_match:
                explanation = exp_match.group(1).strip()

        if question and len(options) >= 2 and answer in ("A", "B", "C", "D"):
            questions.append(
                {
                    "question": question,
                    "options": options[:4],
                    "answer": answer,
                    "explanation": explanation,
                }
            )

    return questions
