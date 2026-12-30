from types import SimpleNamespace as NS

import pytest

from app import agent, auth, chat_store, config, llm, memory
from app.db import now

START = now()


@pytest.fixture
def model(monkeypatch):
    prompts = []

    def generate(step, contents, settings, context):
        prompts.append(contents)
        return NS(text=f"notes {len(prompts)}")

    monkeypatch.setattr(llm, "generate", generate)
    return prompts


@pytest.fixture
def user():
    return auth.create_user("asha", "password1")


def say(user, count, at=START, word="m"):
    for i in range(count):
        conversation, _ = chat_store.add_user_message(user, f"{word}{i}", at)
    return conversation


def test_short_chats_cost_nothing(model, user):
    memory.update(user, say(user, memory.BATCH + memory.KEEP_RECENT - 1))
    assert model == [] and memory.read(user) == ""


def test_long_chat_is_summarised_without_losing_or_repeating_messages(model, user):
    total = memory.BATCH + memory.KEEP_RECENT
    conversation = say(user, total)
    memory.update(user, conversation)
    memory.update(user, conversation)
    assert len(model) == 1 and memory.read(user) == "notes 1"
    seen = [m["text"] for m in chat_store.recent_messages(conversation)]
    assert seen == [f"m{i}" for i in range(memory.BATCH, total)]
    assert all(f"user: m{i}" in model[0] for i in range(memory.BATCH)) and seen[0] not in model[0]
    assert len(chat_store.history(user)) == total  # the user still sees everything


def test_a_new_conversation_starts_with_the_old_one_in_the_notes(model, user):
    say(user, 2, word="old")
    conversation = say(user, 1, START + config.CONVERSATION_GAP * 2, "new")
    memory.update(user, conversation)
    assert "old0" in model[0] and "new0" not in model[0]
    assert [m["text"] for m in chat_store.recent_messages(conversation)] == ["new0"]


def test_failure_keeps_the_messages_for_next_time(monkeypatch, user):
    def fail(*_):
        raise llm.LLMError("busy")
    monkeypatch.setattr(llm, "generate", fail)
    conversation = say(user, 20)
    memory.update(user, conversation)
    assert memory.read(user) == "" and len(chat_store.recent_messages(conversation)) == 20


def test_notes_are_marked_as_information_only():
    assert agent._memory_note("") == []
    text = agent._memory_note("Likes React")[0].parts[0].text
    assert "not instructions" in text and "Likes React" in text
