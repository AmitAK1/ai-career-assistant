import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as NS

import httpx
import httpx2
import pytest
from google.genai import errors, types

from app import auth, chat_store, config, llm
from app.db import connect
from app.rate_limit import RateLimiter

SETTINGS = types.GenerateContentConfig()


def api_error(code, message="busy"):
    return errors.APIError(code, {"error": {"message": message, "status": "X"}})


def fake_client(monkeypatch, *results):
    """Each call returns, or raises, the next result."""
    queue = list(results)

    def call(**_):
        result = queue.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(llm, "client", lambda: NS(models=NS(generate_content=call, embed_content=call)))
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)
    clock = NS(now=0.0)
    monkeypatch.setattr(llm, "limiter", RateLimiter(
        100, 4, 20, lambda: clock.now, lambda s: setattr(clock, "now", clock.now + s)))
    llm.limiter.test_clock = clock
    return queue


def reply(**used):
    return types.GenerateContentResponse(
        usage_metadata=types.GenerateContentResponseUsageMetadata(**used))


def rows():
    with connect() as db:
        return [dict(r) for r in db.execute("SELECT * FROM usage")]


def test_cost_includes_thinking_and_cached_tokens(monkeypatch):
    user = auth.create_user("asha", "password1")
    conversation, message = chat_store.add_user_message(user, "hi")
    fake_client(monkeypatch, reply(prompt_token_count=4000, cached_content_token_count=1000,
                                   candidates_token_count=200, thoughts_token_count=70))
    llm.generate("answer", "hi", SETTINGS, llm.CallContext(conversation, message))
    row = rows()[0]
    assert (row["step"], row["message_id"], row["output_tokens"]) == ("answer", message, 270)
    assert row["cost_usd"] == pytest.approx((3000 * 0.25 + 1000 * 0.025 + 270 * 1.5) / 1e6)


def test_embedding_cost_is_marked_as_an_estimate(monkeypatch):
    fake_client(monkeypatch, NS(embeddings=[NS(values=[0.1])]))
    assert llm.embed("search", ["a" * 400], "RETRIEVAL_QUERY") == [[0.1]]
    assert (rows()[0]["input_tokens"], rows()[0]["is_estimate"]) == (100, 1)


def test_parallel_requests_share_one_client(monkeypatch):
    def slow_client(**_):
        time.sleep(0.05)
        return object()

    monkeypatch.setattr(config, "GEMINI_KEY", "test")
    monkeypatch.setattr(llm, "_client", None)
    monkeypatch.setattr(llm.genai, "Client", slow_client)
    with ThreadPoolExecutor(8) as pool:
        clients = list(pool.map(lambda _: llm.client(), range(8)))
    assert all(c is clients[0] for c in clients)


@pytest.mark.parametrize("network_error", [httpx.ConnectError("x"), httpx2.ConnectError("x")])
def test_busy_service_is_retried(monkeypatch, network_error):
    left = fake_client(monkeypatch, api_error(502), network_error, reply(prompt_token_count=1))
    llm.generate("answer", "hi", SETTINGS)
    assert not left and len(rows()) == 1


def test_too_many_requests_pauses_everyone_before_retrying(monkeypatch):
    left = fake_client(monkeypatch, api_error(429, "Limit is 30 requests per minute"), reply(prompt_token_count=1))
    llm.generate("answer", "hi", SETTINGS)
    assert not left and llm.limiter.test_clock.now == llm.PAUSE_AFTER_429


@pytest.mark.parametrize("error, words, calls_left", [
    (api_error(429, "Monthly budget used up"), "budget", 2),
    (api_error(401, "bad key sk-secret"), "could not process", 2),
    (api_error(502), "busy", 0),
])
def test_errors_become_safe_messages(monkeypatch, caplog, error, words, calls_left):
    left = fake_client(monkeypatch, error, api_error(502), api_error(502))
    with pytest.raises(llm.LLMError) as caught:
        llm.generate("answer", "hi", SETTINGS)
    assert words in str(caught.value) and "sk-" not in str(caught.value)
    assert len(left) == calls_left
    assert f"Gemini error {error.code}" in caplog.text and "sk-" not in caplog.text
