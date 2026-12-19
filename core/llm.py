"""Dual-LLM client (Groq + Gemini) with lazy init, SQLite history, and Whisper transcription."""

import asyncio
import os
import traceback

from google import genai
from google.genai import types
from groq import Groq

from config import (
    GEMINI_API_KEY,
    GEMINI_FALLBACK_MODEL,
    GEMINI_MODEL_NAME,
    GROQ_API_KEY,
    GROQ_MODEL_NAME,
    GROQ_WHISPER_MODEL,
    MAX_TOKENS,
    STUDY_ASSISTANT_PROMPT,
    TEMPERATURE,
)
from core.session import append_chat_turn, clear_chat_history, get_chat_history

_groq_client: Groq | None = None
_gemini_client: genai.Client | None = None


def _get_groq() -> Groq | None:
    global _groq_client
    key = GROQ_API_KEY or os.getenv("GROQ_API_KEY", "")
    if not key:
        return None
    if _groq_client is None:
        _groq_client = Groq(api_key=key)
    return _groq_client


def _get_gemini() -> genai.Client | None:
    global _gemini_client
    key = GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")
    if not key:
        return None
    if _gemini_client is None:
        _gemini_client = genai.Client(api_key=key)
    return _gemini_client


def get_response(
    prompt: str,
    user_id: str,
    file_path: str | None = None,
    save_history: bool = True,
) -> str:
    """Call Gemini directly for multimodal files; otherwise try Groq then fallback to Gemini."""
    if file_path and os.path.exists(file_path):
        return _gemini_response(prompt, user_id, file_path=file_path, save_history=save_history)

    if _get_groq() is not None:
        reply = _groq_response(prompt, user_id, save_history=save_history)
        if reply is not None:
            return reply

    if _get_gemini() is not None:
        return _gemini_response(prompt, user_id, file_path=None, save_history=save_history)

    return "Sorry, no AI provider is configured right now. Please check API keys."


async def get_response_async(
    prompt: str,
    user_id: str,
    file_path: str | None = None,
    save_history: bool = True,
) -> str:
    return await asyncio.to_thread(get_response, prompt, user_id, file_path, save_history)


def _groq_response(prompt: str, user_id: str, save_history: bool = True) -> str | None:
    client = _get_groq()
    if client is None:
        return None

    history = get_chat_history(user_id) if save_history else []
    messages = [{"role": "system", "content": STUDY_ASSISTANT_PROMPT}]
    messages.extend(history)
    messages.append({"role": "user", "content": prompt})

    try:
        print(f"[LLM] Sending to Groq ({GROQ_MODEL_NAME}, user={user_id})...")
        response = client.chat.completions.create(
            model=GROQ_MODEL_NAME,
            messages=messages,
            max_tokens=MAX_TOKENS,
            temperature=TEMPERATURE,
        )
        reply = (response.choices[0].message.content or "").strip()
        if not reply:
            return None
        if save_history:
            append_chat_turn(user_id, prompt, reply)
        print(f"[LLM] Groq response received ({len(reply)} chars)")
        return reply
    except Exception as e:
        print(f"[LLM] Groq failed: {e} -> falling back to Gemini...")
        return None


def _gemini_response(
    prompt: str,
    user_id: str,
    file_path: str | None = None,
    save_history: bool = True,
) -> str:
    client = _get_gemini()
    if client is None:
        return "Sorry, Gemini is not configured. Please try again later."

    content_parts: list = []
    if file_path and os.path.exists(file_path):
        try:
            print("[LLM] Uploading file to Gemini...")
            uploaded = client.files.upload(file=file_path)
            content_parts.append(uploaded)
        except Exception as e:
            print(f"[LLM] File upload failed: {e}")
            return f"Sorry, I couldn't read that image/file: {e}"

    history = get_chat_history(user_id) if (save_history and not file_path) else []
    if history:
        transcript = "\n".join(
            f"{'Student' if m['role'] == 'user' else 'Hansida'}: {m['content']}"
            for m in history[-8:]
        )
        content_parts.append(f"Recent conversation:\n{transcript}\n\nCurrent request:\n{prompt}")
    elif prompt:
        content_parts.append(prompt)

    last_err = None
    for model_name in [GEMINI_MODEL_NAME, GEMINI_FALLBACK_MODEL]:
        if not model_name:
            continue
        try:
            print(f"[LLM] Sending to Gemini ({model_name}, user={user_id})...")
            response = client.models.generate_content(
                model=model_name,
                contents=content_parts,
                config=types.GenerateContentConfig(
                    system_instruction=STUDY_ASSISTANT_PROMPT,
                    temperature=TEMPERATURE,
                    max_output_tokens=MAX_TOKENS,
                ),
            )
            reply = (response.text or "").strip()
            if not reply:
                continue
            if save_history:
                append_chat_turn(user_id, prompt, reply)
            print(f"[LLM] Gemini response received ({len(reply)} chars)")
            return reply
        except Exception as e:
            last_err = e
            print(f"[LLM] Gemini ({model_name}) failed: {e}")

    if last_err is not None:
        traceback.print_exc()
    return "Sorry, I ran into an error reaching the AI model. Please try again in a moment."


def transcribe_audio(file_path: str) -> str | None:
    """Transcribe a WhatsApp voice note using Groq Whisper."""
    client = _get_groq()
    if client is None or not os.path.exists(file_path):
        return None
    try:
        with open(file_path, "rb") as audio_file:
            transcript = client.audio.transcriptions.create(
                file=(os.path.basename(file_path), audio_file.read()),
                model=GROQ_WHISPER_MODEL,
                response_format="text",
            )
        text = transcript.strip() if isinstance(transcript, str) else getattr(transcript, "text", "").strip()
        return text or None
    except Exception as e:
        print(f"[LLM] Audio transcription failed: {e}")
        return None


async def transcribe_audio_async(file_path: str) -> str | None:
    return await asyncio.to_thread(transcribe_audio, file_path)


def reset_chat(user_id: str) -> None:
    clear_chat_history(user_id)
