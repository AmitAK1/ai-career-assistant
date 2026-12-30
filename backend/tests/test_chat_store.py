from datetime import timedelta

from app import auth, chat_store, config
from app.db import now

START = now()


def test_gap_starts_a_new_conversation_but_history_stays_continuous():
    user = auth.create_user("asha", "password1")
    c1, q1 = chat_store.add_user_message(user, "What is the fee?", START)
    chat_store.add_reply(c1, q1, "₹20,060", {"sources": ["3."]}, START)
    c2, _ = chat_store.add_user_message(user, "And dates?", START + config.CONVERSATION_GAP / 2)
    c3, _ = chat_store.add_user_message(user, "Hi", START + config.CONVERSATION_GAP * 2)

    assert c1 == c2 != c3
    assert [m["text"] for m in chat_store.recent_messages(c3)] == ["Hi"]
    shown = chat_store.history(user)
    assert [m["text"] for m in shown] == ["What is the fee?", "₹20,060", "And dates?", "Hi"]
    assert shown[1]["extra"] == {"sources": ["3."]}


def test_gap_counts_from_the_last_message():
    user = auth.create_user("asha", "password1")
    step = config.CONVERSATION_GAP - timedelta(minutes=1)
    ids = {chat_store.add_user_message(user, "x", START + step * i)[0] for i in range(4)}
    assert len(ids) == 1


def test_users_never_see_each_other_and_pages_work():
    a, b = auth.create_user("asha", "password1"), auth.create_user("bala", "password1")
    for i in range(5):
        chat_store.add_user_message(a, f"a{i}")
    chat_store.add_user_message(b, "b0")
    assert [m["text"] for m in chat_store.history(b)] == ["b0"]
    page = chat_store.history(a, limit=2)
    assert [m["text"] for m in page] == ["a3", "a4"]
    assert [m["text"] for m in chat_store.history(a, page[0]["id"], 2)] == ["a1", "a2"]
