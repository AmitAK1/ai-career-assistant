import json

import pytest

from app import config, knowledge, llm


@pytest.fixture
def kb(tmp_path, monkeypatch):
    chunks = [{"id": 1, "source": "Fees", "text": "Accelerator costs ₹20,060"},
              {"id": 2, "source": "Founder", "text": "Vijender Pochampally"},
              {"id": 3, "source": "Office", "text": "Kondapur, Hyderabad"}]
    path = tmp_path / "chunks.json"
    path.write_text(json.dumps(chunks), encoding="utf-8")
    monkeypatch.setattr(config, "KB_CHUNKS_PATH", path)
    calls = []

    def embed(step, texts, task_type, context=None):
        calls.append(step)
        return [[2.0, 0, 0], [0, 2.0, 0], [0, 0, 2.0]] if step == "kb_index" else [[0, 0, 5.0]]

    monkeypatch.setattr(llm, "embed", embed)
    return path, chunks, calls


def test_both_kinds_of_search_count(kb):
    found = [c["id"] for c in knowledge.search("Who is Vijender?", 2)]
    assert set(found) == {2, 3}  # 2 by exact word, 3 by meaning


def test_index_is_built_once_and_rebuilt_when_the_text_changes(kb):
    path, chunks, calls = kb
    knowledge.search("office", 1)
    knowledge.search("office", 1)
    assert calls.count("kb_index") == 1
    chunks[2]["text"] = "Moved to Pune"
    path.write_text(json.dumps(chunks), encoding="utf-8")
    assert knowledge.search("Pune", 1)[0]["text"] == "Moved to Pune"
    assert calls.count("kb_index") == 2


@pytest.mark.parametrize("query", ['fee" OR 1', "what is the", "₹ ( * ^", "NEAR AND NOT"])
def test_unusual_queries_do_not_break_the_search(kb, query):
    assert len(knowledge.search(query, 3)) >= 1
