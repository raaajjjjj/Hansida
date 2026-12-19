"""Personalized study plan and exam timetable generator."""

from core.embeddings import has_document, retrieve_context_async
from core.llm import get_response_async
from core.session import get_session, update_session
from whatsapp.sender import send_text


async def start_plan(phone: str) -> None:
    session = get_session(phone)
    has_doc = has_document(phone)
    topic = session.get("current_topic")

    if not topic:
        send_text(
            phone,
            "🗓️ *Study Plan Builder!*\n\n"
            "Tell me your *subject + deadline + daily hours*.\n\n"
            "Example: *Machine Learning exam in 5 days, 2 hours/day*",
        )
        update_session(phone, mode="plan", waiting_for="plan_topic")
        return

    send_text(phone, "🗓️ *Building your study plan...*")
    extra_ctx = ""
    if has_doc:
        ctx = await retrieve_context_async(phone, "syllabus chapters topics units", top_k=5)
        if ctx:
            extra_ctx = f"\n\nUploaded Syllabus / Notes:\n{ctx}"

    prompt = (
        f"Build a realistic, actionable study schedule for: {topic}{extra_ctx}\n\n"
        "Format cleanly for WhatsApp (*bold* day headers, • bullets):\n"
        "• Break topics into focused blocks with active recall / practice problems (not passive re-reading).\n"
        "• Include short spaced-repetition review slots and a final mock-test block."
    )

    response = await get_response_async(prompt, phone, save_history=False)
    send_text(phone, f"🗓️ *Your Study Plan*\n\n{response}")
    update_session(phone, mode="chat", waiting_for=None)
