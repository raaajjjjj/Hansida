from whatsapp.sender import send_text, send_quiz_question, send_list
from core.llm import get_response_async
from core.embeddings import has_document, retrieve_context_async
from core.session import (
    get_session, update_session,
    get_quiz_state, get_doc_text,
    reset_quiz as session_reset_quiz,
)


# ── Quiz ──────────────────────────────────────────────────
async def start_quiz(phone: str):
    session  = get_session(phone)
    has_doc  = has_document(phone)
    doc_text = get_doc_text(phone)
    topic    = session.get("current_topic")

    # No doc, no topic → ask first
    if not has_doc and not topic:
        send_text(
            phone,
            "📝 *Quiz Time!*\n\n"
            "What topic should I quiz you on?\n\n"
            "Just type it! Example:\n"
            "• Photosynthesis\n"
            "• French Revolution\n"
            "• Data Structures"
        )
        update_session(phone, waiting_for="quiz_topic")
        return

    send_text(phone, "📝 *Generating quiz...* please wait!")

    if has_doc and doc_text:
        context = await retrieve_context_async(phone, "main topics key concepts")
        prompt  = f"""Generate a 5-question MCQ quiz from this content.

Content:
{context}

Format EXACTLY like this for each question:
Q1: [question text]
A) [option]
B) [option]
C) [option]
D) [option]
ANSWER: A
EXPLANATION: [brief explanation]

Generate all 5 questions now:"""
    else:
        prompt = f"""Generate a 5-question MCQ quiz about: {topic}

Format EXACTLY like this for each question:
Q1: [question text]
A) [option]
B) [option]
C) [option]
D) [option]
ANSWER: A
EXPLANATION: [brief explanation]

Generate all 5 questions now:"""

    raw       = await get_response_async(prompt, phone)
    questions = parse_quiz(raw)

    if not questions:
        send_text(phone, "❌ Couldn't generate quiz. Please try again!")
        return

    update_session(
        phone,
        mode="quiz",
        quiz_active=True,
        quiz_questions=questions,
        quiz_index=0,
        quiz_score=0,
        quiz_total=len(questions)
    )

    send_text(phone, f"🎯 *Quiz Ready!* {len(questions)} questions\n\nLet's begin!")
    send_next_question(phone)


def send_next_question(phone: str):
    state     = get_quiz_state(phone)
    questions = state["questions"]
    index     = state["index"]

    if index >= len(questions):
        end_quiz(phone)
        return

    q = questions[index]
    send_quiz_question(
        phone,
        q["question"],
        q["options"],
        index + 1,
        state["total"]
    )


async def handle_quiz_answer(phone: str, answer: str):
    state     = get_quiz_state(phone)
    questions = state["questions"]
    index     = state["index"]

    if index >= len(questions):
        end_quiz(phone)
        return

    q              = questions[index]
    correct_letter = q["answer"].upper().strip()
    user_letter    = answer.upper().strip()

    if len(user_letter) > 1:
        user_letter = user_letter[0]

    is_correct = user_letter == correct_letter

    if is_correct:
        update_session(phone, quiz_score=state["score"] + 1)
        feedback = f"✅ *Correct!*\n\n💡 {q.get('explanation', '')}"
    else:
        # Guard against index out of range
        option_index = ord(correct_letter) - ord('A')
        if 0 <= option_index < len(q["options"]):
            correct_text = q["options"][option_index]
        else:
            correct_text = "N/A"
        feedback = (
            f"❌ *Wrong!*\n"
            f"Correct answer: *{correct_letter}) {correct_text}*\n\n"
            f"💡 {q.get('explanation', '')}"
        )

    send_text(phone, feedback)
    update_session(phone, quiz_index=index + 1)
    send_next_question(phone)


def end_quiz(phone: str):
    state = get_quiz_state(phone)
    score = state["score"]
    total = state["total"]
    pct   = int((score / total) * 100) if total > 0 else 0

    if pct >= 80:
        emoji, msg = "🏆", "Excellent work!"
    elif pct >= 60:
        emoji, msg = "👍", "Good job!"
    elif pct >= 40:
        emoji, msg = "📚", "Keep studying!"
    else:
        emoji, msg = "💪", "Don't give up, try again!"

    send_text(
        phone,
        f"{emoji} *Quiz Complete!*\n\n"
        f"Score: *{score}/{total}* ({pct}%)\n"
        f"{msg}\n\n"
        f"Send *menu* to continue."
    )
    session_reset_quiz(phone)


# ── Quiz Parser ───────────────────────────────────────────
def parse_quiz(raw: str) -> list:
    questions = []
    blocks    = raw.strip().split("\n\n")

    for block in blocks:
        lines = block.strip().split("\n")
        if len(lines) < 6:
            continue

        try:
            question    = ""
            options     = []
            answer      = ""
            explanation = ""

            for line in lines:
                line = line.strip()
                if line.startswith("Q") and ":" in line:
                    question = line.split(":", 1)[1].strip()
                elif line.startswith(("A)", "B)", "C)", "D)")):
                    options.append(line[3:].strip())
                elif line.startswith("ANSWER:"):
                    answer = line.split(":", 1)[1].strip()
                elif line.startswith("EXPLANATION:"):
                    explanation = line.split(":", 1)[1].strip()

            if question and len(options) >= 2 and answer:
                questions.append({
                    "question":    question,
                    "options":     options,
                    "answer":      answer,
                    "explanation": explanation
                })
        except Exception:
            continue

    return questions
