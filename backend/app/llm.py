"""The only place that talks to Gemini. Every call is logged with its cost."""
import logging
import threading
import time
from dataclasses import dataclass

import httpx
import httpx2
from google import genai
from google.genai import errors, types

from . import config
from .db import connect, now
from .rate_limit import Busy, RateLimiter

RETRY_DELAYS = (2, 6)  # seconds; used only when the service is busy
PAUSE_AFTER_429 = 15   # seconds for all requests; quick retries would only be refused too
# The Gemini SDK uses httpx2 when it is installed (mcp installs it), else httpx.
NETWORK_ERRORS = (httpx.TransportError, httpx2.TransportError)

log = logging.getLogger(__name__)

_client: genai.Client | None = None
_client_lock = threading.Lock()


limiter = RateLimiter(
    config.REQUESTS_PER_MINUTE, config.MAX_PARALLEL_REQUESTS, config.MAX_WAIT_SECONDS)


class LLMError(Exception):
    """Carries a message that is safe to show to the user."""


@dataclass(frozen=True)
class CallContext:
    """What a call belongs to, so its cost can be added up later."""
    conversation_id: int | None = None
    message_id: int | None = None


def client() -> genai.Client:
    """One shared client. The lock matters: a second client made by a parallel
    request would be garbage collected, which closes it in the middle of a call."""
    global _client
    if not config.GEMINI_KEY:
        raise LLMError("The assistant is not configured yet.")
    with _client_lock:
        if _client is None:
            _client = genai.Client(
                api_key=config.GEMINI_KEY,
                http_options={"base_url": config.GEMINI_BASE_URL, "timeout": 60_000},
            )
        return _client


def cost_usd(model: str, input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
    price = config.PRICES[model]
    return (
        (input_tokens - cached_tokens) * price["input"]
        + cached_tokens * price["cached"]
        + output_tokens * price["output"]
    ) / 1_000_000


def generate(step: str, contents, settings: types.GenerateContentConfig,
             context: CallContext = CallContext()):
    started = time.monotonic()
    response = _with_retry(lambda: client().models.generate_content(
        model=config.TEXT_MODEL, contents=contents, config=settings))
    used = response.usage_metadata
    _log(
        step, config.TEXT_MODEL, context, started,
        input_tokens=(used and used.prompt_token_count) or 0,
        cached_tokens=(used and used.cached_content_token_count) or 0,
        output_tokens=((used and used.candidates_token_count) or 0)
        + ((used and used.thoughts_token_count) or 0),
        is_estimate=not used,
    )
    return response


def embed(step: str, texts: list[str], task_type: str,
          context: CallContext = CallContext()) -> list[list[float]]:
    started = time.monotonic()
    response = _with_retry(lambda: client().models.embed_content(
        model=config.EMBEDDING_MODEL, contents=texts,
        config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=768)))
    # Token counts are not reported for embeddings, so use about 4 characters each.
    _log(step, config.EMBEDDING_MODEL, context, started,
         input_tokens=sum(len(t) for t in texts) // 4, cached_tokens=0, output_tokens=0,
         is_estimate=True)
    return [e.values for e in response.embeddings]


def _with_retry(call):
    for delay in (*RETRY_DELAYS, None):
        too_many = False
        try:
            with limiter.slot():
                return call()
        except Busy:
            log.warning("Gemini call refused by our own rate limiter")
            raise LLMError("The assistant is busy. Please try again in a minute.") from None
        except errors.APIError as error:
            # Only the code: the message can contain part of the key.
            log.warning("Gemini error %s", error.code)
            if error.code == 429 and "budget" in str(error).lower():
                raise LLMError("The assistant has used its budget for this month.") from None
            if error.code == 429:
                too_many = True
                limiter.pause(PAUSE_AFTER_429)
            if error.code not in (429, 500, 502, 503, 504):
                raise LLMError("The assistant could not process this request.") from None
        except NETWORK_ERRORS as error:
            log.warning("Gemini network error %s", type(error).__name__)
        if delay is None:
            raise LLMError("The assistant is busy. Please try again in a minute.")
        if not too_many:
            time.sleep(delay)


def _log(step, model, context, started, *, input_tokens, cached_tokens, output_tokens, is_estimate):
    with connect() as db:
        db.execute(
            """INSERT INTO usage (conversation_id, message_id, step, model, input_tokens,
                   cached_tokens, output_tokens, cost_usd, is_estimate, latency_ms, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (context.conversation_id, context.message_id, step, model, input_tokens,
             cached_tokens, output_tokens,
             cost_usd(model, input_tokens, cached_tokens, output_tokens), is_estimate,
             round((time.monotonic() - started) * 1000), now().isoformat()),
        )
