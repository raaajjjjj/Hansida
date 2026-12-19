"""Live academic research mode backed by OpenAlex, arXiv, and Wikipedia."""

from core.llm import get_response_async
from core.session import get_session, update_session
from core.tools import gather_research_async
from whatsapp.sender import send_buttons, send_text


async def start_research(phone: str, query: str | None = None) -> None:
    session = get_session(phone)
    topic = (query or "").strip() or (session.get("current_topic") if session.get("mode") == "research" else None)

    if not topic:
        send_text(
            phone,
            "🔍 *Research Assistant Mode!*\n\n"
            "Send any research topic, paper area, or technical question and I will fetch real papers from *arXiv* & *OpenAlex* plus synthesize key takeaways.\n\n"
            "Examples:\n"
            "• *Belief state estimation in partial observability*\n"
            "• *Proximal Policy Optimization GAE*\n"
            "• *RAG reranking benchmarks*",
        )
        update_session(phone, mode="research", waiting_for="research_topic")
        return

    send_text(phone, f"🔍 *Searching arXiv & OpenAlex for:* _{topic}_ ...")
    bundle = await gather_research_async(topic)
    update_session(phone, mode="research", current_topic=topic, waiting_for=None)

    lines: list[str] = []
    if bundle["wiki"]:
        lines.append(f"Wikipedia summary ({bundle['wiki']['title']}): {bundle['wiki']['extract']}")
    for p in bundle["openalex"]:
        lines.append(
            f"[OpenAlex | {p['year']} | {p['citations']} citations] {p['title']} — {p['authors']} ({p['url']})"
        )
    for p in bundle["arxiv"]:
        lines.append(
            f"[arXiv | {p['year']}] {p['title']} — {p['authors']} ({p['url']})\nAbstract: {p['summary']}"
        )

    if not lines:
        fallback = await get_response_async(
            f"Provide a structured research overview on: {topic}. Be honest about any uncertainty and avoid inventing DOIs.",
            phone,
            save_history=True,
            task="research",
        )
        send_text(phone, fallback)
        return

    sources_blob = "\n".join(lines)
    prompt = (
        f"Synthesize a crisp WhatsApp research brief on: {topic}\n\n"
        f"Verified Sources Found:\n{sources_blob}\n\n"
        "Instructions:\n"
        "1. Start with *1. Core Overview* (2-3 crisp lines).\n"
        "2. List *2. Top Verified Sources* (include exact titles, years, citation counts if given, and exact URLs from above—NEVER invent links).\n"
        "3. End with *3. Open Research Angles / Next Experiment* (2 bullets)."
    )

    brief = await get_response_async(prompt, phone, save_history=True, task="research")
    send_text(phone, f"🔬 *Research Brief: {topic}*\n\n{brief}")
    send_buttons(
        phone,
        "What next with this topic?",
        [
            {"id": "btn_quiz_topic", "title": "Quiz Me"},
            {"id": "btn_plan_topic", "title": "Build Study Plan"},
            {"id": "btn_main_menu", "title": "Main Menu"},
        ],
    )
