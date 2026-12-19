"""Central configuration and WhatsApp-native prompts for Hansida."""

from enum import Enum
import os
from dotenv import load_dotenv

load_dotenv()

# ── API Keys & Secrets ────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID", "")
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "my_verify_token")
APP_SECRET = os.getenv("APP_SECRET", "")
GRAPH_API_VERSION = os.getenv("GRAPH_API_VERSION", "v21.0")

# ── LLM Settings & Task Routing ───────────────────────────
GROQ_MODEL_NAME = os.getenv("GROQ_MODEL_NAME", "openai/gpt-oss-120b")
GROQ_WHISPER_MODEL = os.getenv("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo")
GROQ_WHISPER_FALLBACK = os.getenv("GROQ_WHISPER_FALLBACK", "whisper-large-v3")
GEMINI_MODEL_NAME = os.getenv("GEMINI_MODEL_NAME", "gemini-3.6-flash")
GEMINI_FAST_MODEL = os.getenv("GEMINI_FAST_MODEL", "gemini-3.5-flash-lite")
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "1800"))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.6"))

# Ordered (provider, model_id) fallback chains verified live per task type
TASK_ROUTES: dict[str, list[tuple[str, str]]] = {
    "build": [("groq", GROQ_MODEL_NAME), ("gemini", GEMINI_MODEL_NAME), ("gemini", GEMINI_FAST_MODEL)],
    "plan": [("groq", GROQ_MODEL_NAME), ("gemini", GEMINI_MODEL_NAME), ("gemini", GEMINI_FAST_MODEL)],
    "project": [("groq", GROQ_MODEL_NAME), ("gemini", GEMINI_MODEL_NAME), ("gemini", GEMINI_FAST_MODEL)],
    "research": [("gemini", GEMINI_MODEL_NAME), ("groq", GROQ_MODEL_NAME), ("gemini", GEMINI_FAST_MODEL)],
    "teach": [("gemini", GEMINI_MODEL_NAME), ("groq", GROQ_MODEL_NAME), ("gemini", GEMINI_FAST_MODEL)],
    "rag": [("gemini", GEMINI_MODEL_NAME), ("groq", GROQ_MODEL_NAME), ("gemini", GEMINI_FAST_MODEL)],
    "quiz": [("gemini", GEMINI_FAST_MODEL), ("gemini", GEMINI_FALLBACK_MODEL), ("groq", GROQ_MODEL_NAME)],
    "flashcard": [("gemini", GEMINI_FAST_MODEL), ("gemini", GEMINI_FALLBACK_MODEL), ("groq", GROQ_MODEL_NAME)],
    "revision": [("gemini", GEMINI_FAST_MODEL), ("gemini", GEMINI_FALLBACK_MODEL), ("groq", GROQ_MODEL_NAME)],
    "vision": [("gemini", GEMINI_MODEL_NAME), ("gemini", GEMINI_FAST_MODEL), ("gemini", GEMINI_FALLBACK_MODEL)],
    "chat": [("groq", GROQ_MODEL_NAME), ("gemini", GEMINI_FAST_MODEL), ("gemini", GEMINI_FALLBACK_MODEL)],
}

# ── Rate Limiting & Storage ───────────────────────────────
RATE_LIMIT_MAX_MESSAGES = int(os.getenv("RATE_LIMIT_MAX_MESSAGES", "20"))
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
TEMP_CLEANUP_INTERVAL = int(os.getenv("TEMP_CLEANUP_INTERVAL", "3600"))
TEMP_FILE_MAX_AGE = int(os.getenv("TEMP_FILE_MAX_AGE", "3600"))
SESSION_TIMEOUT = int(os.getenv("SESSION_TIMEOUT", str(60 * 60)))  # 60 min inactivity
DATA_DIR = os.getenv("DATA_DIR", os.path.dirname(os.path.abspath(__file__)))


class BotMode(str, Enum):
    CHAT = "chat"
    QUIZ = "quiz"
    FLASHCARD = "flashcard"
    REVISION = "revision"
    TEACH = "teach"
    PROJECT = "project"
    PLAN = "plan"
    RESEARCH = "research"
    BUILD = "build"


class WaitingFor(str, Enum):
    QUIZ_TOPIC = "quiz_topic"
    FLASHCARD_TOPIC = "flashcard_topic"
    REVISION_TOPIC = "revision_topic"
    PLAN_TOPIC = "plan_topic"
    RESEARCH_TOPIC = "research_topic"
    BUILD_SPEC = "build_spec"


STUDY_ASSISTANT_PROMPT = """You are Hansida, a sharp, warm WhatsApp AI study mentor for school and university students.

Core standards:
- Prioritize accuracy over fluff. If you are answering from an uploaded document and the answer is not in the retrieved excerpts, say so honestly first, then give the best general explanation clearly labeled as general knowledge.
- Write for WhatsApp mobile screens:
  * Use *single asterisks* for bold section titles and key terms (never **double asterisks** and never ### Markdown headings).
  * Use short paragraphs (2-3 lines max) and crisp bullet points (•).
  * Keep answers focused, scannable, and under ~1,800 characters unless generating a multi-item study pack.
- Teach actively: lead with the intuition or core takeaway, follow with a concrete example or formula, and end with a quick 1-line next step or self-check prompt when helpful.
- Never output raw placeholder tags like [IMAGE: ...] or fabricated citations."""
