"""Interactive Study & Project Planner with persistent SQLite task checklist."""

import re

from core.embeddings import has_document, retrieve_context_async
from core.llm import get_response_async
from core.session import (
    add_task,
    clear_tasks,
    get_session,
    get_tasks,
    mark_task_done,
    set_tasks,
    update_session,
)
from whatsapp.sender import send_buttons, send_text


async def start_plan(phone: str, topic_override: str | None = None) -> None:
    session = get_session(phone)
    has_doc = has_document(phone)
    topic = (topic_override or "").strip() or session.get("current_topic")

    if not topic:
        send_text(
            phone,
            "🗓️ *Planner & Task Tracker!*\n\n"
            "Send your *goal + deadline + daily hours* and I'll generate a schedule + interactive checklist.\n\n"
            "Examples:\n"
            "• *ML exam in 5 days, 2 hrs/day*\n"
            "• *Build and deploy a FastAPI RAG app in 3 days*\n\n"
            "Commands: */tasks* · */add <task>* · */done <num>*",
        )
        update_session(phone, mode="plan", waiting_for="plan_topic")
        return

    send_text(phone, "🗓️ *Building your roadmap & checklist...*")
    extra_ctx = ""
    if has_doc:
        ctx = await retrieve_context_async(phone, "syllabus chapters topics units", top_k=5)
        if ctx:
            extra_ctx = f"\n\nUploaded Syllabus / Notes:\n{ctx}"

    prompt = (
        f"Build a realistic, actionable schedule for: {topic}{extra_ctx}\n\n"
        "Output TWO parts:\n"
        "Part 1: Concise WhatsApp schedule (*bold* day blocks, • bullets).\n"
        "Part 2: Exactly 4 to 6 concrete checklist milestones at the bottom under the exact header:\n"
        "CHECKLIST:\n"
        "- [short milestone 1]\n"
        "- [short milestone 2]"
    )

    response = await get_response_async(prompt, phone, save_history=False, task="plan")
    schedule_text, checklist_items = _split_checklist(response)
    if checklist_items:
        set_tasks(phone, checklist_items)

    send_text(phone, f"🗓️ *Your Plan*\n\n{schedule_text}")
    if checklist_items:
        send_tasks_view(phone)
    update_session(phone, mode="chat", waiting_for=None)


def _split_checklist(raw: str) -> tuple[str, list[str]]:
    match = re.search(r"CHECKLIST\s*:\s*\n(.+)$", raw, flags=re.I | re.S)
    if not match:
        return raw, []
    schedule = raw[: match.start()].strip()
    items = []
    for line in match.group(1).splitlines():
        cleaned = re.sub(r"^\s*(?:[-*•]|\d+[.)]|\[[ xX]?\])\s*", "", line).strip()
        if cleaned:
            items.append(cleaned)
    return schedule, items


def send_tasks_view(phone: str) -> None:
    tasks = get_tasks(phone)
    if not tasks:
        send_text(phone, "📋 *No saved tasks yet.* Send */plan <goal>* or */add <task>* to start!")
        return

    lines = ["📋 *Your Active Checklist*"]
    next_idx = None
    for i, t in enumerate(tasks, 1):
        box = "✅" if t.get("done") else "⬜"
        lines.append(f"{box} *{i}.* {t['text']}")
        if not t.get("done") and next_idx is None:
            next_idx = i

    lines.append("\nReply */done <number>* or tap below:")
    send_text(phone, "\n".join(lines))

    if next_idx is not None:
        send_buttons(
            phone,
            f"Mark task #{next_idx} complete?",
            [
                {"id": f"btn_done_{next_idx}", "title": f"Done #{next_idx}"},
                {"id": "btn_clear_tasks", "title": "Clear List"},
                {"id": "btn_main_menu", "title": "Main Menu"},
            ],
        )


def handle_task_command(phone: str, cmd_text: str) -> bool:
    """Handle /tasks, /add <item>, /done <n>, /cleartasks. Returns True if handled."""
    stripped = cmd_text.strip()
    lower = stripped.lower()

    if lower in ("/tasks", "tasks"):
        send_tasks_view(phone)
        return True
    if lower in ("/cleartasks", "cleartasks"):
        clear_tasks(phone)
        send_text(phone, "🗑️ Checklist cleared.")
        return True
    if lower.startswith(("/add ", "add task ")):
        item = stripped.split(" ", 1)[1] if lower.startswith("/add ") else stripped[9:]
        add_task(phone, item)
        send_tasks_view(phone)
        return True
    done_match = re.match(r"^/?done\s+(\d+)$", lower)
    if done_match:
        idx = int(done_match.group(1))
        ok, _ = mark_task_done(phone, idx)
        if not ok:
            send_text(phone, f"❌ No task #{idx}. Send */tasks* to see your list.")
        else:
            send_text(phone, f"🎉 Task #{idx} marked done!")
            send_tasks_view(phone)
        return True
    return False
