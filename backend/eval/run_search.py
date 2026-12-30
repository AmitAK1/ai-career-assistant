"""Does search find the right section? One embedding call for all questions.

Run from backend/:  python -m eval.run_search
"""
import json
from pathlib import Path

from app import db, knowledge, llm

cases = json.loads((Path(__file__).parent / "search_cases.json").read_text(encoding="utf-8"))
db.init()
knowledge.ensure_index()
vectors = llm.embed("eval", [c["q"] for c in cases], "RETRIEVAL_QUERY")
hits = {5: 0, 10: 0}
for case, vector in zip(cases, vectors, strict=True):
    sources = [c["source"].split(" > ")[-1] for c in knowledge.rank(case["q"], vector, 10)]
    place = next((i for i, s in enumerate(sources, 1) if s in case["want"]), None)
    for limit in hits:
        hits[limit] += bool(place and place <= limit)
    if not place or place > 5:
        print(f"MISS (place {place}): {case['q']} -> {sources[:5]}")
print(f"found in top 5: {hits[5]}/{len(cases)}, in top 10: {hits[10]}/{len(cases)}")
