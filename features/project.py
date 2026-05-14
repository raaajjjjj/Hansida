from whatsapp.sender import send_text
from core.session import update_session


async def start_project(phone: str):
    send_text(
        phone,
        "🚀 *Project Ideas!*\n\n"
        "What subject or technology are you interested in?\n\n"
        "Example: *Python, Machine Learning, Web Dev, Biology*"
    )
    update_session(phone, mode="project")
