"""Knowledge Base search: by meaning (embeddings) and by exact words (FTS5)."""
import hashlib
import json
import math
import re
import threading

from . import config, llm
from .db import connect

_lock = threading.Lock()
STOP_WORDS = set("a an and any are at be by can do does for from how i in is it me my of on or "
                 "tell that the there this to was what when where which who will with you your".split())


def _unit(vector: list[float]) -> list[float]:
    length = math.sqrt(math.sumprod(vector, vector))
    return [x / length for x in vector]


def ensure_index() -> None:
    """Embed the chunks once. Runs again only if the chunks or the model change."""
    raw = config.KB_CHUNKS_PATH.read_bytes()
    version = hashlib.sha256(raw + config.EMBEDDING_MODEL.encode()).hexdigest()
    with _lock:
        with connect() as db:
            row = db.execute("SELECT version FROM kb_chunks LIMIT 1").fetchone()
        if row and row["version"] == version:
            return
        chunks = json.loads(raw)
        vectors = llm.embed("kb_index", [f"{c['source']}\n{c['text']}" for c in chunks],
                            "RETRIEVAL_DOCUMENT")
        with connect() as db:
            db.execute("DELETE FROM kb_chunks")
            db.execute("DELETE FROM kb_words")
            for chunk, vector in zip(chunks, vectors, strict=True):
                db.execute("INSERT INTO kb_chunks VALUES (?, ?, ?, ?, ?)",
                           (chunk["id"], chunk["source"], chunk["text"],
                            json.dumps(_unit(vector)), version))
                db.execute("INSERT INTO kb_words (rowid, source, text) VALUES (?, ?, ?)",
                           (chunk["id"], chunk["source"], chunk["text"]))


def search(query: str, limit: int, context=llm.CallContext()) -> list[dict]:
    ensure_index()
    vector = _unit(llm.embed("embed_query", [query], "RETRIEVAL_QUERY", context)[0])
    return rank(query, vector, limit)


def rank(query: str, vector: list[float], limit: int) -> list[dict]:
    """Combine both result lists with reciprocal rank fusion: a chunk scores
    higher the nearer it is to the top of each list."""
    with connect() as db:
        chunks = {row["id"]: row for row in db.execute("SELECT * FROM kb_chunks")}
        words = [w for w in re.findall(r"\w+", query.lower()) if w not in STOP_WORDS]
        by_words = [row["rowid"] for row in db.execute(
            "SELECT rowid FROM kb_words WHERE kb_words MATCH ? ORDER BY rank LIMIT 20",
            (" OR ".join(f'"{w}"' for w in words),))] if words else []
    by_meaning = sorted(
        chunks, key=lambda i: -math.sumprod(vector, json.loads(chunks[i]["embedding"])))[:20]
    scores: dict[int, float] = {}
    for ranking in (by_meaning, by_words):
        for place, chunk_id in enumerate(ranking, 1):
            scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (60 + place)
    best = sorted(scores, key=lambda i: -scores[i])[:limit]
    return [{"id": i, "source": chunks[i]["source"], "text": chunks[i]["text"]} for i in best]
