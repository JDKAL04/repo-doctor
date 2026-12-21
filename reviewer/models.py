"""Gemini with backups: when one model is busy, the next one answers."""
import asyncio
import os
import time

import httpx2  # the network library that google-genai uses
from google.adk.models import Gemini
from google.genai import errors, types

# Tried in order. Free limits are counted per model, so a longer list also means more reviews a day.
NAMES = [m.strip() for m in os.environ.get(
    "REVIEWER_MODELS",
    "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemma-4-26b-a4b-it,gemini-3.5-flash,gemini-3.8-flash").split(",") if m.strip()]
WAIT_AT_MOST = 180  # seconds for one answer, over all models
REST = 60           # seconds before a model that was busy is tried first again
Problem = (errors.APIError, httpx2.HTTPError)

_busy_until: dict[str, float] = {}


def message_for(error: Exception) -> str:
    if isinstance(error, errors.APIError) and error.code in (400, 401, 403):
        return f"Google did not accept the request. Check your Gemini API key. ({error.message})"
    return "No AI model answered: they are busy, or the free limit is used up."


class GeminiWithBackups(Gemini):
    async def generate_content_async(self, llm_request, stream=False):
        config = llm_request.config
        config.http_options = config.http_options or types.HttpOptions()
        config.http_options.timeout = 90_000  # milliseconds
        end, last = time.monotonic() + WAIT_AT_MOST, None
        while True:
            # Models that were busy a moment ago go last.
            for name in sorted(NAMES, key=lambda n: _busy_until.get(n, 0) > time.monotonic()):
                if last and time.monotonic() > end:
                    raise last
                llm_request.model, started = name, False
                try:
                    async for response in super().generate_content_async(llm_request, stream):
                        started = True
                        yield response
                    _busy_until.pop(name, None)
                    return
                except Problem as error:
                    # 404 is a model this key can't use. Other 4xx errors would fail the same way everywhere.
                    if started or (isinstance(error, errors.APIError) and 400 <= error.code < 500
                                   and error.code not in (404, 429)):
                        raise
                    _busy_until[name], last = time.monotonic() + REST, error
            await asyncio.sleep(min(15, max(0, end - time.monotonic())))


def model() -> Gemini:
    return GeminiWithBackups(model=NAMES[0])
