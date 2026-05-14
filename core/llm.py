import os
import asyncio
import traceback
from groq import Groq
from google import genai
from google.genai import types
from dotenv import load_dotenv
from config import STUDY_ASSISTANT_PROMPT, TEMPERATURE, MAX_TOKENS

load_dotenv()

# ── Clients ───────────────────────────────────────────────
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))
gemini_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

GROQ_MODEL    = "llama-3.3-70b-versatile"
GEMINI_MODEL  = "gemini-1.5-flash"  # fallback

# ── In-memory chat sessions ───────────────────────────────
chat_sessions: dict[str, list] = {}


def get_response(
    prompt: str,
    user_id: str,
    file_path: str = None
) -> str:
    """Synchronous LLM call — use get_response_async() from async contexts."""

    # If file is provided → use Gemini (handles files natively)
    if file_path and os.path.exists(file_path):
        return _gemini_response(prompt, user_id, file_path)

    # Otherwise → try Groq first
    return _groq_response(prompt, user_id)


async def get_response_async(
    prompt: str,
    user_id: str,
    file_path: str = None
) -> str:
    """Non-blocking wrapper — runs LLM call in a thread to avoid blocking the event loop."""
    return await asyncio.to_thread(get_response, prompt, user_id, file_path)


# ── Groq (Primary) ────────────────────────────────────────
def _groq_response(prompt: str, user_id: str) -> str:
    # Build history
    if user_id not in chat_sessions:
        chat_sessions[user_id] = []

    history = chat_sessions[user_id]
    history.append({"role": "user", "content": prompt})

    try:
        print(f"[LLM] Sending to Groq (user={user_id})...")

        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": STUDY_ASSISTANT_PROMPT}
            ] + history,
            max_tokens=MAX_TOKENS,
            temperature=TEMPERATURE
        )

        reply = response.choices[0].message.content

        # Save assistant reply to history
        history.append({"role": "assistant", "content": reply})
        chat_sessions[user_id] = history[-20:]  # keep last 20 messages

        print(f"[LLM] Groq response received ({len(reply)} chars)")
        return reply

    except Exception as e:
        print(f"[LLM] Groq failed: {e} -> trying Gemini...")
        # Remove the failed user message from history
        if history and history[-1]["role"] == "user":
            history.pop()
        return _gemini_response(prompt, user_id)


# ── Gemini (Fallback) ─────────────────────────────────────
def _gemini_response(
    prompt: str,
    user_id: str,
    file_path: str = None
) -> str:
    content_parts = []

    if file_path and os.path.exists(file_path):
        try:
            print(f"[LLM] Uploading file to Gemini...")
            uploaded = gemini_client.files.upload(file=file_path)
            content_parts.append(uploaded)
        except Exception as e:
            print(f"[LLM] File upload failed: {e}")
            return f"Sorry, I couldn't process that file: {str(e)}"

    if prompt:
        content_parts.append(prompt)

    try:
        print(f"[LLM] Sending to Gemini (user={user_id})...")

        response = gemini_client.models.generate_content(
            model=GEMINI_MODEL,
            contents=content_parts,
            config=types.GenerateContentConfig(
                system_instruction=STUDY_ASSISTANT_PROMPT,
                temperature=TEMPERATURE,
                max_output_tokens=MAX_TOKENS,
            )
        )

        print(f"[LLM] Gemini response received ({len(response.text)} chars)")
        return response.text

    except Exception as e:
        print(f"[LLM] Gemini also failed: {e}")
        traceback.print_exc()
        return "Sorry, I ran into an error. Please try again."


def reset_chat(user_id: str):
    if user_id in chat_sessions:
        del chat_sessions[user_id]