"""HTTP API."""
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import BackgroundTasks, Cookie, Depends, FastAPI, HTTPException, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, auth, chat_store, config, db, jobs, matching, memory, resume
from .llm import CallContext, LLMError

COOKIE = "login"


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init()
    auth.ensure_admin()
    yield


app = FastAPI(title="Alumnx Assistant", lifespan=lifespan)


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)


class Question(BaseModel):
    text: str = Field(min_length=1, max_length=2000, pattern=r"\S")


def current_user(login: Annotated[str | None, Cookie()] = None) -> dict:
    user = auth.user_for_token(login) if login else None
    if not user:
        raise HTTPException(401, "Please log in.")
    return user


User = Annotated[dict, Depends(current_user)]


def start_login(response: Response, body: Credentials) -> dict:
    token = auth.log_in(body.username, body.password)
    if not token:
        raise HTTPException(401, "Wrong username or password.")
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=config.COOKIE_SECURE,
                        max_age=int(config.LOGIN_LIFETIME.total_seconds()))
    return auth.user_for_token(token)


@app.get("/api/health")
def health():
    with db.connect() as connection:
        connection.execute("SELECT 1 FROM users LIMIT 1")
    return {"status": "ok"}


@app.post("/api/register", status_code=201)
def register(body: Credentials, response: Response):
    if auth.create_user(body.username, body.password) is None:
        raise HTTPException(409, "This username is taken.")
    return start_login(response, body)


@app.post("/api/login")
def login(body: Credentials, response: Response):
    return start_login(response, body)


@app.post("/api/logout", status_code=204)
def logout(response: Response, login: Annotated[str | None, Cookie()] = None):
    if login:
        auth.log_out(login)
    response.delete_cookie(COOKIE)


@app.get("/api/me")
def me(user: User):
    return {**user, "has_resume": resume.read_profile(user["id"]) is not None}


@app.get("/api/messages")
def messages(user: User, before_id: int | None = None):
    return chat_store.history(user["id"], before_id)


@app.post("/api/messages")
def send_message(body: Question, user: User, background: BackgroundTasks):
    check_daily_limit(user)
    conversation_id, question_id = chat_store.add_user_message(user["id"], body.text.strip())
    # After a long gap this folds the previous conversation into the summary first.
    memory.update(user["id"], conversation_id)
    try:
        reply = agent.answer(user["id"], conversation_id, question_id, memory.read(user["id"]))
    except LLMError as error:
        raise HTTPException(503, str(error)) from None
    background.add_task(memory.update, user["id"], conversation_id)
    return save_reply(conversation_id, question_id, reply.text,
                      {"sources": reply.sources, "jobs": reply.jobs})


@app.post("/api/resume")
def upload_resume(file: UploadFile, user: User):
    """The file name is ignored on purpose: it often contains the person's name."""
    check_daily_limit(user)
    try:
        text = resume.extract_text(file.file.read(resume.MAX_BYTES + 1))
    except resume.ResumeError as error:
        raise HTTPException(422, str(error)) from None
    conversation_id, question_id = chat_store.add_user_message(user["id"], "Uploaded a resume")
    context = CallContext(conversation_id, question_id)
    try:
        profile = resume.build_profile(text, context)
        resume.save_profile(user["id"], profile)
        found = matching.find_jobs(profile, context)
        reply = resume_reply(profile, len(found))
    except resume.ResumeError as error:
        found, reply = [], str(error)
    except jobs.JobsError as error:
        found, reply = [], f"I have read your resume, but could not search for jobs. {error}"
    except LLMError as error:
        raise HTTPException(503, str(error)) from None
    return save_reply(conversation_id, question_id, reply, {"sources": [], "jobs": found})


@app.delete("/api/resume", status_code=204)
def delete_resume_profile(user: User):
    resume.save_profile(user["id"], None)


def resume_reply(profile: resume.Profile, found: int) -> str:
    years = f"{profile.years_experience:g} years of experience" if profile.years_experience else "Fresher"
    summary = (f"I have read your resume.\n**Profile:** {profile.headline}\n**Experience:** {years}\n"
               f"**Main skills:** {', '.join(profile.skills[:10])}\n")
    if not found:
        return summary + ("I did not find open jobs on Alumnx Jobs that fit this profile well right now. "
                          "You can ask me to search for a specific role instead.")
    return summary + (f"Here {'is the job' if found == 1 else f'are {found} jobs'} that fit best. You can also ask "
                      "for more, or for a place or work mode.")


def check_daily_limit(user: dict) -> None:
    if chat_store.messages_today(user["id"]) >= config.MESSAGES_PER_USER_PER_DAY:
        raise HTTPException(429, "You have reached today's message limit. Please come back tomorrow.")


def save_reply(conversation_id: int, question_id: int, text: str, extra: dict) -> dict:
    reply_id = chat_store.add_reply(conversation_id, question_id, text, extra)
    return {"id": reply_id, "conversation_id": conversation_id, "reply_to": question_id,
            "role": "assistant", "text": text, "extra": extra,
            "usage": chat_store.usage_for_question(question_id)}


@app.get("/api/conversations/{conversation_id}/usage")
def conversation_usage(conversation_id: int, user: User):
    usage = chat_store.usage_for_conversation(user["id"], conversation_id)
    if usage is None:
        raise HTTPException(404, "Conversation not found.")
    return usage


# The React build is served by the same app, so there is one URL and no CORS setup.
if config.WEB_BUILD.is_dir():
    app.mount("/", StaticFiles(directory=config.WEB_BUILD, html=True))
