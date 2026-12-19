"""FastAPI webhook server for Hansida WhatsApp AI Study Assistant."""

import asyncio
from collections import defaultdict
from contextlib import asynccontextmanager
import hashlib
import hmac
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse

from config import (
    APP_SECRET,
    DATA_DIR,
    GEMINI_FAST_MODEL,
    GEMINI_MODEL_NAME,
    GROQ_MODEL_NAME,
    RATE_LIMIT_MAX_MESSAGES,
    RATE_LIMIT_WINDOW_SECONDS,
    TASK_ROUTES,
    TEMP_CLEANUP_INTERVAL,
    TEMP_FILE_MAX_AGE,
    VERIFY_TOKEN,
)
from core.session import cleanup_expired
from whatsapp.handler import handle_message

load_dotenv()
START_TIME = time.time()


class RateLimiter:
    """Per-phone sliding-window rate limiter."""

    def __init__(self, max_messages: int, window_seconds: int) -> None:
        self.max_messages = max_messages
        self.window = window_seconds
        self._timestamps: dict[str, list[float]] = defaultdict(list)

    def is_allowed(self, phone: str) -> bool:
        now = time.time()
        cutoff = now - self.window
        self._timestamps[phone] = [t for t in self._timestamps[phone] if t > cutoff]
        if len(self._timestamps[phone]) >= self.max_messages:
            return False
        self._timestamps[phone].append(now)
        return True


rate_limiter = RateLimiter(RATE_LIMIT_MAX_MESSAGES, RATE_LIMIT_WINDOW_SECONDS)
_bg_tasks: set[asyncio.Task] = set()


async def cleanup_temp_files() -> None:
    while True:
        await asyncio.sleep(TEMP_CLEANUP_INTERVAL)
        try:
            temp_dir = os.path.join(DATA_DIR, "temp")
            if not os.path.exists(temp_dir):
                continue
            now = time.time()
            deleted = 0
            for filename in os.listdir(temp_dir):
                filepath = os.path.join(temp_dir, filename)
                if os.path.isfile(filepath) and now - os.path.getmtime(filepath) > TEMP_FILE_MAX_AGE:
                    os.remove(filepath)
                    deleted += 1
            if deleted:
                print(f"[CLEANUP] Deleted {deleted} old temp files")
        except Exception as e:
            print(f"[CLEANUP] Error: {e}")


async def cleanup_sessions_loop() -> None:
    while True:
        await asyncio.sleep(TEMP_CLEANUP_INTERVAL)
        try:
            cleanup_expired()
        except Exception as e:
            print(f"[CLEANUP] Session cleanup error: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    task1 = asyncio.create_task(cleanup_temp_files())
    task2 = asyncio.create_task(cleanup_sessions_loop())
    print("[BOOT] Hansida background cleanup tasks started")
    yield
    task1.cancel()
    task2.cancel()


app = FastAPI(title="Hansida — WhatsApp AI Study Assistant", lifespan=lifespan)


@app.get("/webhook")
async def verify_webhook(request: Request):
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    verify = VERIFY_TOKEN or os.getenv("VERIFY_TOKEN", "my_verify_token")
    if mode == "subscribe" and token == verify:
        print("[WEBHOOK] Verified by Meta")
        return Response(content=challenge or "", media_type="text/plain")
    return JSONResponse(status_code=403, content={"error": "Forbidden"})


@app.post("/webhook")
async def receive_message(request: Request):
    secret = APP_SECRET or os.getenv("APP_SECRET", "")
    if secret:
        signature = request.headers.get("x-hub-signature-256", "")
        body = await request.body()
        if not verify_signature(body, signature, secret):
            return JSONResponse(status_code=403, content={"error": "Invalid signature"})
        data = await request.json()
    else:
        data = await request.json()

    try:
        phone = data["entry"][0]["changes"][0]["value"]["messages"][0]["from"]
        if not rate_limiter.is_allowed(phone):
            print(f"[RATE] Rate limited: {phone}")
            return JSONResponse(status_code=200, content={"status": "rate_limited"})
    except (KeyError, IndexError):
        pass

    # Return 200 immediately so Meta does not retry slow PDF/quiz jobs
    task = asyncio.create_task(_safe_handle(data))
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)
    return JSONResponse(status_code=200, content={"status": "accepted"})


async def _safe_handle(data: dict) -> None:
    try:
        await handle_message(data)
    except Exception as e:
        print(f"[MAIN] Async handler error: {e}")


@app.get("/health")
async def health_json():
    return {
        "status": "ok",
        "service": "Hansida",
        "uptime_seconds": int(time.time() - START_TIME),
        "groq_configured": bool(os.getenv("GROQ_API_KEY")),
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY")),
        "whatsapp_configured": bool(os.getenv("WHATSAPP_TOKEN") and os.getenv("PHONE_NUMBER_ID")),
        "models": {
            "groq_reasoning": GROQ_MODEL_NAME,
            "gemini_primary": GEMINI_MODEL_NAME,
            "gemini_fast": GEMINI_FAST_MODEL,
        },
        "task_routes": {k: [f"{p}:{m}" for p, m in v] for k, v in TASK_ROUTES.items()},
    }


@app.get("/", response_class=HTMLResponse)
async def status_page():
    uptime_min = int((time.time() - START_TIME) // 60)
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Hansida — WhatsApp AI Study Assistant</title>
<style>
  body {{ font-family: system-ui, sans-serif; background:#0b1220; color:#e2e8f0; display:flex; align-items:center; justify-content:center; min-height:100vh; margin:0; }}
  .card {{ background:#111b2e; border:1px solid #233354; border-radius:14px; padding:28px 32px; max-width:520px; box-shadow:0 20px 50px rgba(0,0,0,.4); }}
  .pill {{ display:inline-block; background:#064e3b; color:#6ee7b7; padding:4px 10px; border-radius:999px; font-size:12px; font-weight:600; }}
  h1 {{ margin:12px 0 6px; font-size:24px; color:#fff; }}
  p {{ color:#94a3b8; line-height:1.5; }}
  code {{ background:#1e293b; padding:2px 6px; border-radius:4px; color:#7dd3fc; }}
</style></head>
<body><div class="card">
  <span class="pill">● ONLINE · Uptime {uptime_min}m</span>
  <h1>Hansida Study Assistant</h1>
  <p>WhatsApp RAG, Research &amp; Build AI powered by <code>{GROQ_MODEL_NAME}</code> + <code>{GEMINI_MODEL_NAME}</code> and ONNX ChromaDB.</p>
  <p>Built by <strong>Raj (aka Noaa)</strong> &middot; <a href="https://github.com/raaajjjjj/Hansida" style="color:#7dd3fc">GitHub</a></p>
  <p>Webhook: <code>/webhook</code> &middot; Health JSON: <code>/health</code> &middot; <a href="/privacy" style="color:#7dd3fc">Privacy Policy</a></p>
</div></body></html>"""


@app.get("/privacy", response_class=HTMLResponse)
async def privacy_policy():
    return """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Privacy Policy — Hansida Study Assistant</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 720px; margin: 40px auto; padding: 0 20px; color: #1e293b; line-height: 1.6; }
  h1 { color: #0f172a; } h2 { margin-top: 24px; color: #1e3a8a; font-size: 18px; }
</style></head>
<body>
  <h1>Privacy Policy — Hansida WhatsApp Study Assistant</h1>
  <p><strong>Effective Date:</strong> December 19, 2026 &middot; <strong>Contact:</strong> raj00.mkv@gmail.com</p>
  <h2>1. Information Processed</h2>
  <p>Hansida processes your WhatsApp phone number (as a session key), messages, voice notes, images, and study documents you voluntarily send to the bot in order to generate study responses, quizzes, flashcards, and summaries.</p>
  <h2>2. Third-Party AI Processing</h2>
  <p>To answer your study queries, text excerpts, images, and audio are sent to configured inference providers (Groq and Google Gemini) and Meta's WhatsApp Cloud API solely to deliver replies back to you.</p>
  <h2>3. Retention &amp; Deletion</h2>
  <p>Uploaded temporary media files are automatically deleted within 1 hour. Session state and indexed document chunks expire automatically after inactivity, or can be deleted immediately at any time by sending <code>reset</code> or <code>cleardoc</code> on WhatsApp, or by emailing <a href="mailto:raj00.mkv@gmail.com">raj00.mkv@gmail.com</a>.</p>
</body></html>"""


@app.get("/data-deletion", response_class=HTMLResponse)
async def data_deletion():
    return """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>User Data Deletion — Hansida</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 720px; margin: 40px auto; padding: 0 20px; color: #1e293b; line-height: 1.6; }
  h1 { color: #0f172a; } code { background: #f1f5f9; padding: 2px 6px; border-radius: 4px; }
</style></head>
<body>
  <h1>User Data Deletion Instructions — Hansida</h1>
  <p>You can delete all your stored data immediately in either of two ways:</p>
  <ol>
    <li><strong>Inside WhatsApp:</strong> Send <code>cleardoc</code> to erase your indexed document chunks, or send <code>reset</code> to wipe your entire session, chat history, and uploaded document data immediately.</li>
    <li><strong>By Email:</strong> Send a deletion request with your WhatsApp phone number to <a href="mailto:raj00.mkv@gmail.com">raj00.mkv@gmail.com</a> and we will purge all matching session records.</li>
  </ol>
</body></html>"""


def verify_signature(body: bytes, signature: str, secret: str) -> bool:
    if not secret:
        return False
    try:
        expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature)
    except Exception:
        return False


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
