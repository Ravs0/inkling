"""Inkling's AI service: the app's redrafting, chat, contract drafting and PDF rewrite go through here.

You (the seller) run this; customers never need a Claude account. It holds your Anthropic API key, checks the
customer's licence key, enforces a daily request limit per licence, and calls Claude. Prompts and replies are
never logged or stored; only a per-licence count of requests and tokens per day.

    ANTHROPIC_API_KEY=sk-ant-...  uvicorn inkling_server:app --host 0.0.0.0 --port 8080

Licence keys are managed with admin.py (they are stored hashed in licences.db).
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import os
import sqlite3
import threading
from typing import Literal

import anthropic
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

DB = os.environ.get("INKLING_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "licences.db"))
MODELS = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5"}
EFFORT = {"opus": "high", "sonnet": "medium", "haiku": "low"}  # redrafting is worth thinking about; chat and photos aren't
FALLBACK_BETA = "server-side-fallback-2026-07-01"  # if Claude declines, the API retries on a fallback model in the same call
MAX_PROMPT = 400_000  # characters; a long contract plus context is far below this

app = FastAPI(title="Inkling AI", docs_url=None, redoc_url=None)
_db_lock = threading.Lock()
_client = None


def client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic(max_retries=3, timeout=600)
    return _client


# ------------------------------------------------------------------ licences
def db():
    con = sqlite3.connect(DB, check_same_thread=False)
    con.execute("CREATE TABLE IF NOT EXISTS licences (hash TEXT PRIMARY KEY, name TEXT, daily INTEGER, active INTEGER, created TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS usage (hash TEXT, day TEXT, requests INTEGER, input_tokens INTEGER, "
                "output_tokens INTEGER, PRIMARY KEY (hash, day))")
    return con


def key_hash(key: str) -> str:
    return hashlib.sha256(key.strip().encode()).hexdigest()


def licence(authorization: str | None):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing licence key")
    h = key_hash(authorization[7:])
    with _db_lock:
        con = db()
        row = con.execute("SELECT name, daily, active FROM licences WHERE hash = ?", (h,)).fetchone()
        used = con.execute("SELECT requests FROM usage WHERE hash = ? AND day = ?", (h, today())).fetchone()
        con.close()
    if not row or not row[2]:
        raise HTTPException(401, "This licence key isn't valid")
    return h, row[1], (used[0] if used else 0)


def today():
    return dt.date.today().isoformat()


def record(h, inp, out):
    with _db_lock:
        con = db()
        con.execute("INSERT INTO usage VALUES (?, ?, 1, ?, ?) ON CONFLICT(hash, day) DO UPDATE SET requests = requests + 1, "
                    "input_tokens = input_tokens + excluded.input_tokens, output_tokens = output_tokens + excluded.output_tokens",
                    (h, today(), inp, out))
        con.commit()
        con.close()


# ------------------------------------------------------------------ API
class AskIn(BaseModel):
    prompt: str = Field(max_length=MAX_PROMPT)
    model: Literal["opus", "sonnet", "haiku"] = "opus"
    image_b64: str | None = Field(default=None, max_length=8_000_000)
    image_type: Literal["image/jpeg", "image/png"] = "image/jpeg"


@app.get("/v1/status")
def status(authorization: str | None = Header(default=None)):
    h, daily, used = licence(authorization)
    return {"ok": True, "daily_limit": daily, "used_today": used}


@app.post("/v1/ask")
def ask(body: AskIn, authorization: str | None = Header(default=None)):
    h, daily, used = licence(authorization)
    if used >= daily:
        raise HTTPException(429, "Today's AI limit for this licence is used up; it resets at midnight")
    content = []
    if body.image_b64:
        try:
            base64.b64decode(body.image_b64, validate=True)
        except ValueError:
            raise HTTPException(400, "The image isn't valid base64")
        content.append({"type": "image", "source": {"type": "base64", "media_type": body.image_type, "data": body.image_b64}})
    content.append({"type": "text", "text": body.prompt})
    text, truncated = complete(content, body.model, on_usage=lambda i, o: record(h, i, o))
    return {"text": text, "truncated": truncated}


def complete(content, model="opus", on_usage=None, effort=None, max_tokens=32000):
    """One Claude call (streamed). content: a prompt string or a list of content blocks. Returns (text, truncated).
    Raises HTTPException with a message fit to show the customer. on_usage(input_tokens, output_tokens) is called
    whenever tokens were spent, even if the reply is then refused."""
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    params = dict(model=MODELS[model], max_tokens=max_tokens, output_config={"effort": effort or EFFORT[model]},
                  messages=[{"role": "user", "content": content}])
    if model in ("opus", "sonnet"):
        params.update(betas=[FALLBACK_BETA], fallbacks="default")
    try:
        with client().beta.messages.stream(**params) as stream:  # streamed: a whole-contract rewrite can run for minutes
            msg = stream.get_final_message()
    except anthropic.RateLimitError:
        raise HTTPException(503, "The AI service is busy; try again in a minute")
    except anthropic.AuthenticationError:
        raise HTTPException(503, "The AI service isn't set up correctly on this server (the Anthropic API key was refused)")
    except anthropic.BadRequestError as e:
        raise HTTPException(400, f"The AI service rejected the request: {e.message}")
    except (anthropic.APIStatusError, anthropic.APIConnectionError):
        raise HTTPException(502, "The AI service is unavailable right now")
    if on_usage:
        on_usage(msg.usage.input_tokens, msg.usage.output_tokens)
    if msg.stop_reason == "refusal":
        raise HTTPException(422, "Claude declined this request")
    text = "".join(b.text for b in msg.content if b.type == "text").strip()
    if not text:
        raise HTTPException(502, "The AI service returned nothing")
    return text, msg.stop_reason == "max_tokens"
