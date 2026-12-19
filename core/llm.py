"""Task-routed Dual-LLM client (Groq + Gemini) with SQLite history and Whisper transcription."""

import asyncio
import os
import traceback

from google import genai
from google.genai import types
from groq import Groq

from config import (
    GEMINI_API_KEY,
    GROQ_API_KEY,
    GROQ_WHISPER_FALLBACK,
    GROQ_WHISPER_MODEL,
    MAX_TOKENS,
    STUDY_ASSISTANT_PROMPT,
    TASK_ROUTES,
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


def get_route_for_task(task: str, has_file: bool = False) -> list[tuple[str, str]]:
    """Return ordered (provider, model_id) candidates for a given task."""
    if has_file:
        return TASK_ROUTES["vision"]
    return TASK_ROUTES.get(task, TASK_ROUTES["chat"])


def get_response(
    prompt: str,
    user_id: str,
    file_path: str | None = None,
    save_history: bool = True,
    task: str = "chat",
) -> str:
    """Execute prompt along the task's ordered provider/model fallback chain."""
    has_file = bool(file_path and os.path.exists(file_path))
    route = get_route_for_task(task, has_file=has_file)

    for provider, model_id in route:
        if provider == "groq" and not has_file:
            reply = _groq_response(prompt, user_id, model_id=model_id, save_history=save_history)
            if reply:
                return reply
        elif provider == "gemini":
            reply = _gemini_response(
                prompt,
                user_id,
                model_id=model_id,
                file_path=file_path if has_file else None,
                save_history=save_history,
            )
            if reply:
                return reply

    return "Sorry, I ran into an error reaching the AI model. Please try again in a moment."


async def get_response_async(
    prompt: str,
    user_id: str,
    file_path: str | None = None,
    save_history: bool = True,
    task: str = "chat",
) -> str:
    return await asyncio.to_thread(get_response, prompt, user_id, file_path, save_history, task)


def _groq_response(
    prompt: str,
    user_id: str,
    model_id: str,
    save_history: bool = True,
) -> str | None:
    client = _get_groq()
    if client is None:
        return None

    history = get_chat_history(user_id) if save_history else []
    messages = [{"role": "system", "content": STUDY_ASSISTANT_PROMPT}]
    messages.extend(history)
    messages.append({"role": "user", "content": prompt})

    try:
        print(f"[LLM] Groq ({model_id}, user={user_id})...")
        response = client.chat.completions.create(
            model=model_id,
            messages=messages,
            max_tokens=MAX_TOKENS,
            temperature=TEMPERATURE,
        )
        reply = (response.choices[0].message.content or "").strip()
        if not reply:
            return None
        if save_history:
            append_chat_turn(user_id, prompt, reply)
        print(f"[LLM] Groq reply ({len(reply)} chars)")
        return reply
    except Exception as e:
        print(f"[LLM] Groq ({model_id}) failed: {e}")
        return None


def _gemini_response(
    prompt: str,
    user_id: str,
    model_id: str,
    file_path: str | None = None,
    save_history: bool = True,
) -> str | None:
    client = _get_gemini()
    if client is None:
        return None

    content_parts: list = []
    if file_path and os.path.exists(file_path):
        try:
            print("[LLM] Uploading file to Gemini...")
            uploaded = client.files.upload(file=file_path)
            content_parts.append(uploaded)
        except Exception as e:
            print(f"[LLM] File upload failed: {e}")
            return None

    history = get_chat_history(user_id) if (save_history and not file_path) else []
    if history:
        transcript = "\n".join(
            f"{'Student' if m['role'] == 'user' else 'Hansida'}: {m['content']}"
            for m in history[-8:]
        )
        content_parts.append(f"Recent conversation:\n{transcript}\n\nCurrent request:\n{prompt}")
    elif prompt:
        content_parts.append(prompt)

    try:
        print(f"[LLM] Gemini ({model_id}, user={user_id})...")
        response = client.models.generate_content(
            model=model_id,
            contents=content_parts,
            config=types.GenerateContentConfig(
                system_instruction=STUDY_ASSISTANT_PROMPT,
                temperature=TEMPERATURE,
                max_output_tokens=MAX_TOKENS,
            ),
        )
        reply = (response.text or "").strip()
        if not reply:
            return None
        if save_history:
            append_chat_turn(user_id, prompt, reply)
        print(f"[LLM] Gemini reply ({len(reply)} chars)")
        return reply
    except Exception as e:
        print(f"[LLM] Gemini ({model_id}) failed: {e}")
        traceback.print_exc()
        return None


def transcribe_audio(file_path: str) -> str | None:
    """Transcribe a WhatsApp voice note using Groq Whisper with fallback."""
    client = _get_groq()
    if client is None or not os.path.exists(file_path):
        return None
    for whisper_model in [GROQ_WHISPER_MODEL, GROQ_WHISPER_FALLBACK]:
        try:
            with open(file_path, "rb") as audio_file:
                transcript = client.audio.transcriptions.create(
                    file=(os.path.basename(file_path), audio_file.read()),
                    model=whisper_model,
                    response_format="text",
                )
            text = transcript.strip() if isinstance(transcript, str) else getattr(transcript, "text", "").strip()
            if text:
                return text
        except Exception as e:
            print(f"[LLM] Whisper ({whisper_model}) failed: {e}")
    return None


async def transcribe_audio_async(file_path: str) -> str | None:
    return await asyncio.to_thread(transcribe_audio, file_path)


def reset_chat(user_id: str) -> None:
    clear_chat_history(user_id)
