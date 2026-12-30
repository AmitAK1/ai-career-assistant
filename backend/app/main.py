"""HTTP API."""
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import BackgroundTasks, Cookie, Depends, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, auth, chat_store, config, dashboard, db, jobs, labels, matching, memory, resume
from .llm import CallContext, LLMError
from .throttle import Throttle

COOKIE = "login"
failed_logins = Throttle(config.FAILED_LOGINS_PER_15_MIN, 15 * 60)
sign_ups = Throttle(config.SIGN_UPS_PER_HOUR, 60 * 60)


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


class Feedback(BaseModel):
    rating: Literal["happy", "neutral", "not_happy"] | None


def current_user(login: Annotated[str | None, Cookie()] = None) -> dict:
    user = auth.user_for_token(login) if login else None
    if not user:
        raise HTTPException(401, "Please log in.")
    return user


User = Annotated[dict, Depends(current_user)]


def current_admin(user: User) -> dict:
    if not user["is_admin"]:
        raise HTTPException(403, "Only admins can see this.")
    return user


ADMIN_ONLY = [Depends(current_admin)]


def client_address(request: Request) -> str:
    """Caddy sets X-Forwarded-For itself, and the app can be reached only through Caddy."""
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[-1].strip() or (request.client.host if request.client else "")


Address = Annotated[str, Depends(client_address)]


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
def register(body: Credentials, response: Response, address: Address):
    if sign_ups.is_blocked(address):
        raise HTTPException(429, "Too many new accounts from your network. Please try again in an hour.")
    if auth.create_user(body.username, body.password) is None:
        raise HTTPException(409, "This username is taken.")
    sign_ups.add(address)
    return start_login(response, body)


@app.post("/api/login")
def login(body: Credentials, response: Response, address: Address):
    if failed_logins.is_blocked(address):
        raise HTTPException(429, "Too many failed logins. Please try again in 15 minutes.")
    try:
        return start_login(response, body)
    except HTTPException:
        failed_logins.add(address)
        raise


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
    return chat_store.history(user["id"], before_id, with_usage=user["is_admin"])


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
    background.add_task(labels.label_new_questions)
    return save_reply(user, conversation_id, question_id, reply.text,
                      {"sources": reply.sources, "jobs": reply.jobs})


@app.put("/api/messages/{message_id}/feedback", status_code=204)
def give_feedback(message_id: int, body: Feedback, user: User):
    if not chat_store.set_feedback(user["id"], message_id, body.rating):
        raise HTTPException(404, "Message not found.")


@app.post("/api/resume")
def upload_resume(file: UploadFile, user: User):
    """The file name is ignored on purpose: it often contains the person's name."""
    check_daily_limit(user)
    try:
        text = resume.extract_text(file.file.read(resume.MAX_BYTES + 1))
    except resume.ResumeError as error:
        raise HTTPException(422, str(error)) from None
    conversation_id, question_id = chat_store.add_user_message(user["id"], chat_store.RESUME_UPLOAD)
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
    return save_reply(user, conversation_id, question_id, reply, {"sources": [], "jobs": found})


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
    if not user["is_admin"] and chat_store.cost_today() >= config.SITE_USD_PER_DAY:
        raise HTTPException(429, "The assistant has reached its daily limit for all users. Please try again tomorrow.")
    if chat_store.messages_today(user["id"]) >= config.MESSAGES_PER_USER_PER_DAY:
        raise HTTPException(429, "You have reached today's message limit. Please come back tomorrow.")


def save_reply(user: dict, conversation_id: int, question_id: int, text: str, extra: dict) -> dict:
    reply_id = chat_store.add_reply(conversation_id, question_id, text, extra)
    return {"id": reply_id, "conversation_id": conversation_id, "reply_to": question_id,
            "role": "assistant", "text": text, "extra": extra, "feedback": None,
            # Only admins see costs. For others the server does not even send them.
            "usage": chat_store.usage_by("message_id", [question_id]).get(question_id) if user["is_admin"] else None}


@app.get("/api/admin/dashboard", dependencies=ADMIN_ONLY)
def admin_dashboard(days: Literal["7", "30", "all"] = "30"):
    return dashboard.read(None if days == "all" else int(days))


@app.get("/api/admin/conversations/{conversation_id}", dependencies=ADMIN_ONLY)
def admin_conversation(conversation_id: int):
    details = dashboard.conversation(conversation_id)
    if not details:
        raise HTTPException(404, "Conversation not found.")
    return details


# The React build is served by the same app, so there is one URL and no CORS setup.
if config.WEB_BUILD.is_dir():
    app.mount("/", StaticFiles(directory=config.WEB_BUILD, html=True))
