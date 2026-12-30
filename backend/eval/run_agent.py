"""Ask the live agent real questions and check each answer.

Run from backend/:  python -m eval.run_agent 1     (batch number)
The key allows 30 requests a minute, shared with the live site, so a batch can
take a minute or two.
"""
import json
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app import agent, auth, chat_store, db, knowledge, llm


def run(case):
    user = auth.create_user(f"eval-{uuid.uuid4().hex[:12]}", uuid.uuid4().hex)
    started, cost = time.monotonic(), 0
    try:
        for text in case["turns"]:
            conversation, question = chat_store.add_user_message(user, text)
            reply = agent.answer(user, conversation, question)
            chat_store.add_reply(conversation, question, reply.text)
            cost += chat_store.usage_by("message_id", [question])[question]["cost_usd"]
    except llm.LLMError as error:
        return case, None, [f"error: {error}"], cost, 0
    text, problems = reply.text.lower(), []
    problems += [f"missing {w!r}" for w in case.get("has", []) if w.lower() not in text]
    problems += [f"contains {w!r}" for w in case.get("not", []) if w.lower() in text]
    if case.get("has_any") and not any(w.lower() in text for w in case["has_any"]):
        problems.append(f"none of {case['has_any']}")
    if case.get("says_any") and not any(w.lower() in text for w in case["says_any"]):  # needs no source
        problems.append(f"none of {case['says_any']}")
    if case.get("unavailable") and reply.text != agent.NOT_AVAILABLE:
        problems.append("should be not available")
    if case.get("no_sources") and reply.sources:
        problems.append("should have no sources")
    if case.get("jobs") and not reply.jobs:
        problems.append("no jobs")
    if (case.get("has") or case.get("has_any")) and not reply.sources:
        problems.append("no sources")
    return case, reply, problems, cost, time.monotonic() - started


if __name__ == "__main__":
    cases = json.loads((Path(__file__).parent / "agent_cases.json").read_text(encoding="utf-8"))
    cases = [c for c in cases if c["batch"] == int(sys.argv[1])]
    llm.limiter.max_wait = 90  # wait for a free place instead of reporting "busy"
    db.init()
    knowledge.ensure_index()
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(run, cases))
    for case, reply, problems, cost, seconds in results:
        print(f"\n{'FAIL ' + str(problems) if problems else 'PASS'}  {case['turns'][-1]}"
              f"  [${cost:.5f}, {seconds:.1f}s]")
        if reply:
            print(f"  {reply.text}\n  sources: {reply.sources}  jobs: {len(reply.jobs)}")
    print(f"\n{sum(not r[2] for r in results)}/{len(results)} passed, total ${sum(r[3] for r in results):.5f}")
