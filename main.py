import sys
import os
import time
import hmac
import hashlib
import asyncio
from collections import defaultdict
from contextlib import asynccontextmanager

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from dotenv import load_dotenv

from whatsapp.handler import handle_message
from core.session import cleanup_expired
from config import (
    RATE_LIMIT_MAX_MESSAGES,
    RATE_LIMIT_WINDOW_SECONDS,
    TEMP_CLEANUP_INTERVAL,
    TEMP_FILE_MAX_AGE,
)

load_dotenv()

VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "my_verify_token")
APP_SECRET   = os.getenv("APP_SECRET", "")


# ── Rate Limiter ──────────────────────────────────────────
class RateLimiter:
    """Simple per-phone token bucket rate limiter."""

    def __init__(self, max_messages: int, window_seconds: int):
        self.max_messages = max_messages
        self.window = window_seconds
        self._timestamps: dict[str, list[float]] = defaultdict(list)

    def is_allowed(self, phone: str) -> bool:
        now = time.time()
        cutoff = now - self.window

        # Remove old timestamps
        self._timestamps[phone] = [
            t for t in self._timestamps[phone] if t > cutoff
        ]

        if len(self._timestamps[phone]) >= self.max_messages:
            return False

        self._timestamps[phone].append(now)
        return True


rate_limiter = RateLimiter(RATE_LIMIT_MAX_MESSAGES, RATE_LIMIT_WINDOW_SECONDS)


# ── Background Tasks ─────────────────────────────────────
async def cleanup_temp_files():
    """Periodically delete old files from temp/ directory."""
    while True:
        await asyncio.sleep(TEMP_CLEANUP_INTERVAL)
        try:
            temp_dir = os.path.join(os.path.dirname(__file__), "temp")
            if not os.path.exists(temp_dir):
                continue

            now = time.time()
            deleted = 0
            for filename in os.listdir(temp_dir):
                filepath = os.path.join(temp_dir, filename)
                if os.path.isfile(filepath):
                    age = now - os.path.getmtime(filepath)
                    if age > TEMP_FILE_MAX_AGE:
                        os.remove(filepath)
                        deleted += 1

            if deleted:
                print(f"[CLEANUP] Deleted {deleted} old temp files")
        except Exception as e:
            print(f"[CLEANUP] Error: {e}")


async def cleanup_sessions():
    """Periodically clean up expired sessions."""
    while True:
        await asyncio.sleep(TEMP_CLEANUP_INTERVAL)
        try:
            cleanup_expired()
        except Exception as e:
            print(f"[CLEANUP] Session cleanup error: {e}")


# ── Lifespan ──────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: launch background tasks
    task1 = asyncio.create_task(cleanup_temp_files())
    task2 = asyncio.create_task(cleanup_sessions())
    print("Background cleanup tasks started")
    yield
    # Shutdown: cancel background tasks
    task1.cancel()
    task2.cancel()


app = FastAPI(lifespan=lifespan)


@app.get("/webhook")
async def verify_webhook(request: Request):
    params    = request.query_params
    mode      = params.get("hub.mode")
    token     = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        print("Webhook verified!")
        return Response(content=challenge, media_type="text/plain")
    else:
        return JSONResponse(status_code=403, content={"error": "Forbidden"})


@app.post("/webhook")
async def receive_message(request: Request):
    # ── Signature verification ────────────────────────────
    if APP_SECRET:
        signature = request.headers.get("x-hub-signature-256", "")
        body = await request.body()
        if not verify_signature(body, signature):
            return JSONResponse(status_code=403, content={"error": "Invalid signature"})
        data = await request.json()
    else:
        data = await request.json()

    print("Incoming webhook received!")

    # ── Extract phone for rate limiting ───────────────────
    try:
        phone = data["entry"][0]["changes"][0]["value"]["messages"][0]["from"]
        if not rate_limiter.is_allowed(phone):
            print(f"[RATE] Rate limited: {phone}")
            return JSONResponse(status_code=200, content={"status": "rate_limited"})
    except (KeyError, IndexError):
        pass  # Not a message event, let handler deal with it

    try:
        await handle_message(data)
    except Exception as e:
        print(f"[MAIN] Handler error: {e}")

    return JSONResponse(status_code=200, content={"status": "ok"})


@app.get("/")
async def health_check():
    return {"status": "Study Bot is running!"}


def verify_signature(body: bytes, signature: str) -> bool:
    if not APP_SECRET:
        return False
    try:
        expected = "sha256=" + hmac.new(
            APP_SECRET.encode(),
            body,
            hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature)
    except Exception:
        return False


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)