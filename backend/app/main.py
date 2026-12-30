"""HTTP API."""
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

from . import agent, auth, chat_store, config, db
from .llm import LLMError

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
    return user


@app.get("/api/messages")
def messages(user: User, before_id: int | None = None):
    return chat_store.history(user["id"], before_id)


@app.post("/api/messages")
def send_message(body: Question, user: User):
    if chat_store.messages_today(user["id"]) >= config.MESSAGES_PER_USER_PER_DAY:
        raise HTTPException(429, "You have reached today's message limit. Please come back tomorrow.")
    conversation_id, question_id = chat_store.add_user_message(user["id"], body.text.strip())
    try:
        reply = agent.answer(conversation_id, question_id)
    except LLMError as error:
        raise HTTPException(503, str(error)) from None
    extra = {"sources": reply.sources, "jobs": reply.jobs}
    reply_id = chat_store.add_reply(conversation_id, question_id, reply.text, extra)
    return {"id": reply_id, "conversation_id": conversation_id, "reply_to": question_id,
            "role": "assistant", "text": reply.text, "extra": extra,
            "usage": chat_store.usage_for_question(question_id)}
