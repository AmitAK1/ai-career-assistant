# AI Career Assistant

A WhatsApp-style AI agent, built for Alumnx AI Labs as part of their AI FDE Talent Hunt. It answers questions from the Alumnx Knowledge Base and finds jobs on the Alumnx Jobs portal through MCP.

**Status:** in progress. Working now: login, chat API, Knowledge Base answers with sources, keyword job search, token and cost tracking. Next: chat screen, resume matching, feedback and dashboard.

![Design](Updated_Flowchart.png)

## Run it

You need Python 3.12 or newer.

```
python -m venv .venv
.venv\Scripts\activate            # Mac or Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
```

Copy `.env.example` to `.env` and fill it in. For local use, set `COOKIE_SECURE=false`. Then:

```
python scripts/check_gemini.py    # optional: checks the Gemini key
python scripts/check_mcp.py       # optional: lists the job portal's tools
cd backend
uvicorn app.main:app --reload
```

API docs open at http://localhost:8000/docs.

## Test it

Run these from `backend/`:

```
python -m pytest                  # no key needed
python -m eval.run_search         # live: does search find the right section?
python -m eval.run_agent 1        # live: real questions, batch 1 or 2
```

## Design choices

- **One agent, no framework.** Gemini chooses tools in a short loop (`backend/app/agent.py`), so every step is easy to read and test.
- **Rules are enforced in code, not only in the prompt.** Sources must be sections that were really retrieved. "Not available" needs a second, wider search. Job links are copied from the portal and never pass through the model.
- **Hybrid search without a vector database.** The Knowledge Base has 54 chunks, so SQLite and plain Python are enough. Embeddings find meaning; full-text search finds names, fees and dates.
- **Chunks follow the document's headings.** Tables stay whole, so a fee is never separated from its plan.
- **One continuous chat per user.** After a 2-hour gap, a message counts as a new request, but the history stays visible.
- **Every model call is logged** with its step, tokens and cost.
- **Only two MCP tools can be called.** All others, including `post_job`, are refused by the server.

## Knowledge Base version

The agent uses `About Alumnx AI Labs.docx`, which had the same content as the live "About Alumnx AI Labs" document on 30 December 2026. The document linked under Scope 1 of the guide was an older copy with different Talent Hunt dates.

To rebuild the chunks after changing the document, run this from `backend/`:

```
python -m app.chunker "../About Alumnx AI Labs.docx" data/kb_chunks.json
```
