# Store all your keys & settings
from dotenv import load_dotenv
from enum import Enum
import os

load_dotenv()

# ── API Keys ──────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID", "")

# ── LLM Settings ─────────────────────────────────────────
GEMINI_MODEL_NAME = "gemini-2.0-flash"
MAX_TOKENS = 2048
TEMPERATURE = 0.7

# ── Rate Limiting ─────────────────────────────────────────
RATE_LIMIT_MAX_MESSAGES = 20       # max messages per window
RATE_LIMIT_WINDOW_SECONDS = 60     # window size in seconds

# ── Temp File Cleanup ─────────────────────────────────────
TEMP_CLEANUP_INTERVAL = 3600       # run cleanup every hour
TEMP_FILE_MAX_AGE = 3600           # delete files older than 1 hour

# ── Session ───────────────────────────────────────────────
SESSION_TIMEOUT = 30 * 60          # 30 minutes of inactivity


# ── Bot Modes ─────────────────────────────────────────────
class BotMode(str, Enum):
    CHAT = "chat"
    QUIZ = "quiz"
    FLASHCARD = "flashcard"
    REVISION = "revision"
    TEACH = "teach"
    PROJECT = "project"


class WaitingFor(str, Enum):
    QUIZ_TOPIC = "quiz_topic"
    FLASHCARD_TOPIC = "flashcard_topic"
    REVISION_TOPIC = "revision_topic"


# ── System Prompt ─────────────────────────────────────────
STUDY_ASSISTANT_PROMPT = """You are an intelligent WhatsApp study assistant.

You have the ability to handle all of the student's needs dynamically. Based on what the student says, you automatically:
- 📅 Create timetables & study schedules
- 📝 Generate quizzes & MCQs
- 🃏 Make flashcards
- 📖 Write revision notes & summaries
- 🧑‍🏫 Explain topics simply
- 💡 Suggest project ideas
- 🧮 Solve problems step by step
- 📊 Analyze any uploaded documents provided in your context
- 💬 Answer general study questions

**CRITICAL RULE - IMAGE GENERATION:**
If a student asks for a visual, diagram, or if you are creating flashcards that would benefit from an illustration, you MUST output a special tag in your response. 
The tag format is strictly: `[IMAGE: detailed prompt for the image here]`
Example: `[IMAGE: A detailed, labeled diagram of a plant cell]`
Only output ONE image tag per message, and place it at the end of your response.

Rules:
- Keep responses WhatsApp-friendly (short, clear)
- Use emojis to make it engaging
- If a document is attached, study from it and base your answers on it
- Always be encouraging and supportive
- Format lists with bullet points or numbering"""