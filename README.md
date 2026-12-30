# AI Career Assistant

A WhatsApp-style AI agent, built for Alumnx AI Labs as part of their AI FDE Talent Hunt. It answers questions from the Alumnx Knowledge Base and finds jobs on the Alumnx Jobs portal through MCP.

**Live:** https://my-career-assistant.duckdns.org

- **Chat:** answers with their sources, says when the Knowledge Base has no answer, and remembers the user across sessions
- **Resume and jobs:** upload a PDF or Word file and get ranked jobs with reasons and skill gaps
- **Admin dashboard:** question types, user feedback, AI sentiment, tokens and cost by user, conversation, question and step

![Design](Updated_Flowchart.png)

## Run it

You need Python 3.12 or newer and Node.js 22 or newer.

```
python -m venv .venv
.venv\Scripts\activate            # Mac or Linux: source .venv/bin/activate
pip install -r backend/requirements-dev.txt
```

Copy `.env.example` to `.env` and fill it in. For local use, set `COOKIE_SECURE=false`. Then:

```
python scripts/check_gemini.py    # optional: checks the Gemini key
python scripts/check_mcp.py       # optional: lists the job portal's tools
cd frontend
npm install
npm run build
cd ../backend
uvicorn app.main:app --reload
```

Open http://localhost:8000. The API docs are at http://localhost:8000/docs.

When changing the frontend, keep `uvicorn` running and use `npm run dev` in `frontend/` for live reload.

## Deploy it

The app runs in Docker behind Caddy, which provides HTTPS. See [deploy/README.md](deploy/README.md) for the AWS EC2 steps, backups and restore.

## Test it

Run these from `backend/`:

```
python -m pytest                  # no key needed
python -m eval.run_search         # live: does search find the right section?
python -m eval.run_agent 1        # live: real questions, batches 1 to 6, a minute apart
```

## Design choices

- **One agent, no framework.** Gemini chooses tools in a short loop (`backend/app/agent.py`), so every step is easy to read and test.
- **Rules are enforced in code, not only in the prompt.** Sources must be sections that were really retrieved. "Not available" needs a second, wider search. Job links are copied from the portal and never pass through the model.
- **Hybrid search without a vector database.** The Knowledge Base has 54 chunks, so SQLite and plain Python are enough. Embeddings find meaning; full-text search finds names, fees and dates.
- **Chunks follow the document's headings.** Tables stay whole, so a fee is never separated from its plan.
- **Resume jobs are ranked by the app, not only listed.** Results from the portal's resume search and two job-title searches are merged. Jobs far above the user's experience are dropped, then Gemini judges the rest. Code checks its answer: only real jobs, only skill gaps the job really lists, and no poor matches.
- **Resume privacy.** The file and its text stay in memory only. Contact details are removed before the text goes to Gemini. The portal gets only a skills profile, and the user can delete the saved profile.
- **One continuous chat per user.** After a 2-hour gap, a message counts as a new request, but the history stays visible.
- **Memory is a short summary, not the full history.** The model gets the summary plus recent messages, so long chats stay cheap. Users still see everything.
- **Every model call is logged** with its step, tokens and cost. Only admins see costs; the server does not send them to other users.
- **Human feedback and AI sentiment never mix.** They are in separate tables and separate charts. The AI chart covers only questions the user did not rate.
- **The dashboard protects privacy.** Admins see numbers, not chats. The one exception is questions the Knowledge Base could not answer, shown without a username.
- **Spending is capped.** Each user has a daily message limit, and all users together have a daily Gemini spending limit (`SITE_USD_PER_DAY`). Repeated failed logins and mass sign-ups from one address are blocked for a while.
- **Only two MCP tools can be called.** All others, including `post_job`, are refused by the server.

## Knowledge Base version

The agent uses `About Alumnx AI Labs.docx`, which had the same content as the live "About Alumnx AI Labs" document on 30 December 2026. The document linked under Scope 1 of the guide was an older copy with different Talent Hunt dates.

To rebuild the chunks after changing the document, run this from `backend/`:

```
python -m app.chunker "../About Alumnx AI Labs.docx" data/kb_chunks.json
```
