"""Interactive Build & Debug Assistant for architecture, code scaffolding, and tracebacks."""

from core.llm import get_response_async
from core.session import get_session, update_session
from whatsapp.sender import send_buttons, send_text


async def start_build(phone: str, spec: str | None = None, follow_up_kind: str | None = None) -> None:
    session = get_session(phone)
    target = (spec or "").strip() or session.get("last_build_spec")

    if not target:
        send_text(
            phone,
            "🛠️ *Build & Debug Assistant!*\n\n"
            "Describe what you want to build, architect, or debug (or paste an error traceback).\n\n"
            "Examples:\n"
            "• *FastAPI webhook service with SQLite rate limiter*\n"
            "• *PyTorch PPO actor-critic training loop*\n"
            "• *Paste any Python/Unity error traceback*",
        )
        update_session(phone, mode="build", waiting_for="build_spec")
        return

    update_session(phone, mode="build", last_build_spec=target, current_topic=target[:120], waiting_for=None)

    if follow_up_kind == "code":
        send_text(phone, "💻 *Writing clean starter code...*")
        prompt = (
            f"Write concise, production-ready starter code (with clear file names and runnable structure) for:\n{target}\n\n"
            "Keep explanations minimal and code clean for WhatsApp."
        )
    elif follow_up_kind == "tests":
        send_text(phone, "🧪 *Generating test & verification checklist...*")
        prompt = (
            f"Write a concise pytest/unittest verification plan and key edge-case tests for:\n{target}"
        )
    else:
        send_text(phone, "🛠️ *Designing architecture & build plan...*")
        prompt = (
            f"Act as a senior engineer helping build or debug:\n{target}\n\n"
            "Format cleanly for WhatsApp (*bold* sections, • bullets):\n"
            "*1. Architecture / Root Cause*\n"
            "*2. Clean File Structure / Fix Steps*\n"
            "*3. Key Edge Cases & Pitfalls*\n"
            "*4. First Working Milestone* (what to verify in 15 minutes)"
        )

    reply = await get_response_async(prompt, phone, save_history=True, task="build")
    send_text(phone, f"🛠️ *Build Assistant*\n\n{reply}")
    send_buttons(
        phone,
        "Need code or tests for this?",
        [
            {"id": "btn_build_code", "title": "Starter Code"},
            {"id": "btn_build_tests", "title": "Test Plan"},
            {"id": "btn_main_menu", "title": "Main Menu"},
        ],
    )
