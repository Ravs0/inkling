"""Inkling on the web: one server that serves the editor and does all the work.

Customers open a URL; nothing is installed on their computer. The page is the editor (static/index.html); this
app proofreads with the full desktop engine (desktop/inkling: rules, dictionary speller, spaCy, Harper and the
neural grammar model), formats uploaded Word files and PDFs, and calls Claude for redrafting. It also carries the
licence-key AI service the desktop app uses (/v1/ask, /v1/status), so there is one server and one deploy.

    uvicorn app:app --host 0.0.0.0 --port 8080          (run from this folder; see README.md)

Settings (environment variables):
    ANTHROPIC_API_KEY   Claude, for "Redraft in legal language", the deep review, drafting from a conversation and
                        merging drafts. Without it everything else works and the page says AI is not set up.
    DEMO_MODE=1         anyone with the link can use the editor without a licence key (limited per visitor).
    INKLING_DB          where licence keys live (default: /data/licences.db in the container).
    ADMIN_PASSWORD      turns on the /admin page for creating and revoking licence keys in the browser.
"""
from __future__ import annotations

import collections
import contextlib
import contextvars
import datetime as dt
import hmac
import json
import logging
import os
import re
import secrets
import sys
import tempfile
import threading
import time
from dataclasses import dataclass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for p in (os.path.join(ROOT, "desktop"), os.path.join(ROOT, "desktop", "tools"), os.path.join(ROOT, "server")):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from starlette.middleware.gzip import GZipMiddleware  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import inkling_server as ai  # noqa: E402  (licences, usage and the Claude call, shared with the desktop AI service)
from inkling import brain, gec, grammar, legal_ai  # noqa: E402
from inkling.engine import GROUPS, Engine  # noqa: E402

log = logging.getLogger("inkling.cloud")
STATIC = os.path.join(HERE, "static")
VERSION = "1.0.0"
COOKIE = "inkling_key"
MAX_TEXT = 200_000  # characters in one proofreading request (a long contract is ~60,000)
MAX_UPLOAD = 15 * 1024 * 1024
MAX_PROMPT = 300_000


def _flag(name, default="0"):
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "on")


def demo_mode() -> bool:
    return _flag("DEMO_MODE")


def ai_configured() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")) or ai._client is not None


# ------------------------------------------------------------------ the engine, loaded once in the background
_started = time.time()
_load_thread = None


def start_loading():
    """spaCy, Harper and the neural model take ~10-20 s to load. Until they are ready, /api/proofread answers with
    the rules and the dictionary alone."""
    global _load_thread
    if _load_thread is None and not _flag("INKLING_NO_MODELS"):
        _load_thread = threading.Thread(target=brain.load, daemon=True, name="inkling-load")
        _load_thread.start()


def engines():
    return {"rules": True, "spelling": grammar.SPELLER.ready, "parser": brain._nlp is not None,
            "grammar": brain._harper is not None, "neural": gec.available(), "ready": brain.ready()}


# ------------------------------------------------------------------ app
def _startup():
    start_loading()
    try:  # create the licence database now, so it belongs to the user the server runs as
        os.makedirs(os.path.dirname(os.path.abspath(ai.DB)), exist_ok=True)
        ai.db().close()
    except Exception as e:
        log.warning("licence database at %s isn't usable: %s", ai.DB, e)


@contextlib.asynccontextmanager
async def lifespan(_app):
    _startup()
    yield


app = FastAPI(title="Inkling", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.include_router(ai.app.router)  # /v1/ask and /v1/status for the desktop app, unchanged
app.mount("/assets", StaticFiles(directory=os.path.join(ROOT, "web", "assets")), name="assets")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def _headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    if request.url.path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp


# ------------------------------------------------------------------ who is asking
def client_ip(request: Request) -> str:
    for h in ("fly-client-ip", "cf-connecting-ip", "true-client-ip"):
        if request.headers.get(h):
            return request.headers[h].strip()
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "?"


class Limiter:
    """In-memory sliding-window limits, per visitor (demo mode) and overall."""

    def __init__(self):
        self.hits: dict = collections.defaultdict(collections.deque)
        self.lock = threading.Lock()

    def take(self, key, limit, window):
        now = time.time()
        with self.lock:
            q = self.hits[key]
            while q and q[0] <= now - window:
                q.popleft()
            if len(q) >= limit:
                return int(q[0] + window - now) + 1
            q.append(now)
            if len(self.hits) > 20_000:  # forget idle visitors
                for k in [k for k, v in self.hits.items() if not v or v[-1] < now - 86400]:
                    del self.hits[k]
            return 0


LIMITS = Limiter()
# (limit, seconds) per demo visitor; AI calls also have a daily cap across all demo visitors
DEMO_LIMITS = {"proofread": (1500, 3600), "file": (30, 3600), "ai": (int(os.environ.get("DEMO_AI_PER_VISITOR", "25")), 86400)}


@dataclass
class Caller:
    kind: str  # "licence" or "demo"
    ident: str  # licence hash or IP address
    name: str = ""
    daily: int = 0
    used: int = 0


def _key_from(request: Request):
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer ") and auth[7:].strip():
        return auth[7:].strip()
    return (request.cookies.get(COOKIE) or "").strip() or None


def lookup(key: str):
    h = ai.key_hash(key)
    with ai._db_lock:
        con = ai.db()
        row = con.execute("SELECT name, daily, active FROM licences WHERE hash = ?", (h,)).fetchone()
        used = con.execute("SELECT requests FROM usage WHERE hash = ? AND day = ?", (h, ai.today())).fetchone()
        con.close()
    if not row or not row[2]:
        return None
    return Caller("licence", h, row[0] or "", row[1], used[0] if used else 0)


def caller(request: Request) -> Caller:
    key = _key_from(request)
    if key:
        c = lookup(key)
        if c:
            return c
        if not demo_mode():
            raise HTTPException(401, "This licence key isn't valid. Check it, or ask for a new one.")
    if demo_mode():
        return Caller("demo", client_ip(request))
    raise HTTPException(401, "Sign in with your licence key.")


def limit(c: Caller, bucket: str):
    if c.kind != "demo":
        return
    n, window = DEMO_LIMITS[bucket]
    wait = LIMITS.take((bucket, c.ident), n, window)
    if wait:
        when = f"{wait // 60 + 1} minutes" if wait < 3600 else "tomorrow"
        raise HTTPException(429, f"The demo's limit for this is used up. Try again in {when}, or sign in with a licence key.")


# ------------------------------------------------------------------ pages
def _page(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as f:
        return f.read()


@app.get("/", response_class=HTMLResponse)
def index():
    return HTMLResponse(_page("index.html"), headers={"Cache-Control": "no-cache"})


@app.get("/admin", response_class=HTMLResponse)
def admin_page():
    if not os.environ.get("ADMIN_PASSWORD"):
        raise HTTPException(404, "Not found")
    return HTMLResponse(_page("admin.html"), headers={"Cache-Control": "no-cache"})


@app.get("/favicon.ico")
def favicon():
    return FileResponse(os.path.join(STATIC, "favicon.svg"), media_type="image/svg+xml")


@app.get("/api/health")
def health():
    return {"ok": True, "version": VERSION, "engines": engines(), "demo": demo_mode(), "ai": ai_configured(),
            "uptime": round(time.time() - _started)}


def _session(c: Caller | None):
    out = {"signed_in": c is not None and c.kind == "licence", "demo": demo_mode(), "ai": ai_configured(),
           "engines": engines()}
    if c is not None and c.kind == "licence":
        out.update(name=c.name, ai_left=max(0, c.daily - c.used), ai_daily=c.daily)
    return out


@app.get("/api/session")
def session(request: Request):
    key = _key_from(request)
    c = lookup(key) if key else None
    return _session(c)


class SignIn(BaseModel):
    key: str = Field(min_length=4, max_length=200)


def _secure(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").startswith("https")


@app.post("/api/signin")
def signin(body: SignIn, request: Request, response: Response):
    wait = LIMITS.take(("signin", client_ip(request)), 20, 600)  # slow down key guessing
    if wait:
        raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")
    c = lookup(body.key)
    if c is None:
        raise HTTPException(401, "That licence key isn't valid. Check it, or ask for a new one.")
    response.set_cookie(COOKIE, body.key.strip(), max_age=60 * 60 * 24 * 90, httponly=True, samesite="lax",
                        secure=_secure(request), path="/")
    return _session(c)


@app.post("/api/signout")
def signout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


# ------------------------------------------------------------------ proofreading
from concurrent.futures import ThreadPoolExecutor  # noqa: E402

_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="inkling-proof")
class ProofIn(BaseModel):
    text: str | None = Field(default=None, max_length=MAX_TEXT)
    texts: list[str] | None = Field(default=None, max_length=2000)
    context: str = Field(default="", max_length=MAX_TEXT)  # the rest of the document: its defined terms apply
    mode: str = Field(default="auto", pattern="^(auto|contract)$")  # auto: each sentence is judged contract or casual
    off: list[str] = Field(default_factory=list, max_length=20)  # rule groups switched off
    ignore: list[str] = Field(default_factory=list, max_length=2000)  # fixes the writer undid ("rule|text")
    check: bool = False  # also run the legal checks on the result


def _fix(f):
    return {"rule": f.rule, "group": f.group, "before": f.before, "after": f.after, "why": f.why, "key": f.key}


def _engine(off=(), ignore=()):
    return Engine(on={g: g not in set(off) for g in GROUPS}, ignore=set(ignore))


def proofread_one(text, context="", mode="auto", off=(), ignore=(), check=False):
    eng = _engine(off, ignore)
    if context:
        eng.learn_terms(context)
    full = brain.ready()  # until the models are loaded: rules and dictionary only, never a wait
    fixes = []
    new = brain.proofread(text, eng, mode, fixes, wait=full, neural=full) if text.strip() else text
    out = {"text": new, "fixes": [_fix(f) for f in fixes], "suggestions": list(eng.suggestions)}
    if check:
        out["flags"] = [f for f in eng.check_document(new) if f.get("rule") != "suggest"]
    return out


@app.post("/api/proofread")
def proofread(body: ProofIn, c: Caller = Depends(caller)):
    limit(c, "proofread")
    if body.text is None and body.texts is None:
        raise HTTPException(422, "Send text to proofread.")
    if body.texts is not None and sum(len(t) for t in body.texts) > MAX_TEXT:
        raise HTTPException(413, "That is too much text for one request.")
    t0 = time.perf_counter()
    args = dict(context=body.context, mode=body.mode, off=body.off, ignore=body.ignore, check=body.check)
    ctx = contextvars.copy_context()  # the speller's per-document words stay with this request
    if body.texts is not None:
        # paragraphs in parallel, so their sentences meet in the neural model's batches (gec._Batcher)
        futs = [_pool.submit(contextvars.copy_context().run, proofread_one, t, **args) for t in body.texts]
        out = {"results": [f.result() for f in futs]}
    else:
        out = ctx.run(proofread_one, body.text, **args)
    out["engine"] = "full" if brain.ready() else "rules"
    out["ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return out


class CheckIn(BaseModel):
    text: str = Field(max_length=MAX_TEXT)


@app.post("/api/check")
def check(body: CheckIn, c: Caller = Depends(caller)):
    """The legal checks on a whole document: risky clauses, blanks, missing clauses for its contract type,
    repeated sentences, broken clause references, unused definitions."""
    limit(c, "proofread")
    flags = [f for f in Engine().check_document(body.text) if f.get("rule") != "suggest"]
    return {"flags": flags}


# ------------------------------------------------------------------ files: Word, text and PDF
_jobs = threading.BoundedSemaphore(int(os.environ.get("INKLING_FILE_WORKERS", "2")))  # heavy work, a few at a time
_files: dict = {}  # token -> (path, download name, media type, expires)
_files_lock = threading.Lock()
FILE_TTL = 30 * 60
WORK = os.environ.get("INKLING_WORK") or tempfile.mkdtemp(prefix="inkling-")
os.makedirs(WORK, exist_ok=True)


def _keep(path, name, media):
    token = secrets.token_urlsafe(24)
    now = time.time()
    with _files_lock:
        for t, (p, *_rest, exp) in list(_files.items()):
            if exp < now:
                _files.pop(t, None)
                try:
                    os.remove(p)
                except OSError:
                    pass
        _files[token] = (path, name, media, now + FILE_TTL)
    return f"/api/files/{token}"


@app.get("/api/files/{token}")
def download(token: str):
    with _files_lock:
        item = _files.get(token)
    if not item or item[3] < time.time() or not os.path.exists(item[0]):
        raise HTTPException(404, "This download has expired. Upload the file again.")
    path, name, media, _ = item
    return FileResponse(path, media_type=media, filename=name)


async def _read_upload(file: UploadFile, kinds):
    name = os.path.basename(file.filename or "document")
    ext = os.path.splitext(name)[1].lower()
    if ext not in kinds:
        raise HTTPException(415, f"Inkling reads {', '.join(kinds)} files. This one is {ext or 'of an unknown type'}.")
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "That file is over 15 MB. Split it or send a smaller copy.")
    if not data:
        raise HTTPException(400, "That file is empty.")
    return name, ext, data


def _stem(name):
    s = re.sub(r"[^\w\s().,-]", "", os.path.splitext(name)[0]).strip() or "Contract"
    return s[:80]


def _summary(fixes, flags, seconds, extra=None):
    groups = collections.Counter(f.group for f in fixes)
    out = {"fixes": len(fixes), "by_group": [{"group": g, "label": GROUPS.get(g, (g.title(),))[0], "count": n}
                                             for g, n in groups.most_common()],
           "examples": [_fix(f) for f in fixes[:60]],
           "flags": [{k: f.get(k) for k in ("rule", "sev", "title", "detail", "match")} for f in flags if f.get("rule") != "suggest"][:60],
           "suggestions": [{k: f.get(k) for k in ("title", "detail", "match")} for f in flags if f.get("rule") == "suggest"][:30],
           "seconds": round(seconds, 1)}
    out.update(extra or {})
    return out


_warm_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="inkling-warm")


def prewarm(paragraphs):
    """Read a whole document's paragraphs at the same time before the real, paragraph-by-paragraph pass: their
    sentences then meet in the neural model's batches (about ten times faster per sentence than one at a time),
    and the real pass finds the model's answers ready (gec's memo). The result is unchanged; only faster."""
    if not brain.ready() or not gec.available():
        return
    from inkling.engine import MARKER, looks_title
    bodies = [MARKER.sub("", p, count=1).strip() for p in paragraphs]
    bodies = [b for b in dict.fromkeys(bodies) if len(b) > 3][:1500]
    full = "\n".join(paragraphs)
    grammar.SPELLER.learn_document(full)  # as process_document() does, in this request's context
    first = [p.strip() for p in paragraphs if p.strip()][:4]
    agreement = any(looks_title(t) and re.search(r"\bagreement\b", t, re.I) for t in first)

    def one(text):
        eng = Engine()
        if agreement:
            eng.terms.add("Agreement")
        eng.learn_terms(full)
        brain.proofread(text, eng, "contract", [])
    futs = [_warm_pool.submit(contextvars.copy_context().run, one, b) for b in bodies]
    for f in futs:
        try:
            f.result()
        except Exception:  # only a warm-up: the real pass reports problems
            pass


def _paragraphs(src):
    if src.endswith(".docx"):
        from docx import Document
        return [p.text for p in Document(src).paragraphs]
    with open(src, encoding="utf-8-sig", errors="replace") as f:
        return f.read().splitlines()


def _tidy_job(src, out_path):
    import tidy_document
    try:
        prewarm(_paragraphs(src))
    except Exception:  # an unreadable file fails properly in tidy() below
        pass
    return tidy_document.tidy(src, out_path)


@app.post("/api/document")
async def document(file: UploadFile = File(...), c: Caller = Depends(caller)):
    """A Word (.docx) or text file: proofread, drafting fixes, clause numbering and layout. Returns a summary and
    links to the corrected .docx and a report."""
    limit(c, "file")
    name, ext, data = await _read_upload(file, (".docx", ".txt", ".md"))
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_document_sync, name, ext, data)


def _document_sync(name, ext, data):
    folder = tempfile.mkdtemp(dir=WORK)
    src = os.path.join(folder, "input" + (".txt" if ext == ".md" else ext))
    with open(src, "wb") as f:
        f.write(data)
    out = os.path.join(folder, "output.docx")
    t0 = time.time()
    with _jobs:
        try:
            _, report, fixes, flags = contextvars.copy_context().run(_tidy_job, src, out)
        except Exception as e:
            log.exception("document failed")
            msg = "This doesn't look like a Word document Inkling can read." if "zip" in str(e).lower() or "package" in str(e).lower() \
                else "Inkling couldn't read this file."
            raise HTTPException(422, msg)
    stem = _stem(name)
    with open(report, encoding="utf-8") as f:
        report_text = f.read()
    try:  # the document's structure, to open it in the editor (fast: the model's answers are remembered)
        texts, kinds, nums, _ = contextvars.copy_context().run(Engine().process_document, _paragraphs(src))
        structure = [{"k": k, "t": t} for t, k in zip(texts, kinds)][:3000]
    except Exception:
        structure = []
    return _summary(fixes, flags, time.time() - t0, {
        "paragraphs": structure,
        "kind": "docx", "name": f"{stem} (Inkling).docx",
        "download": _keep(out, f"{stem} (Inkling).docx",
                          "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        "report": _keep(report, f"{stem} (Inkling report).md", "text/markdown; charset=utf-8"),
        "report_text": report_text[:200_000]})


@app.post("/api/pdf")
async def pdf(file: UploadFile = File(...), c: Caller = Depends(caller)):
    """A PDF, corrected in place: only paragraphs that need a fix are re-typeset, in the same font and spot; legal
    risks become PDF comments."""
    limit(c, "file")
    name, ext, data = await _read_upload(file, (".pdf",))
    if not data.startswith(b"%PDF"):
        raise HTTPException(415, "This file isn't a PDF.")
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_pdf_sync, name, data)


def _pdf_job(src, out):
    from inkling import pdf_fix
    try:
        prewarm(pdf_fix.paragraph_texts(src))
    except Exception:  # a broken PDF fails properly in fix_pdf() below
        pass
    return pdf_fix.fix_pdf(src, Engine(), threading.Lock(), out)


def _pdf_sync(name, data):
    from inkling import pdf_fix
    folder = tempfile.mkdtemp(dir=WORK)
    src = os.path.join(folder, "input.pdf")
    with open(src, "wb") as f:
        f.write(data)
    out = os.path.join(folder, "output.pdf")
    t0 = time.time()
    with _jobs:
        try:
            r = contextvars.copy_context().run(_pdf_job, src, out)
        except ValueError as e:  # password-protected, or a scan: the message is meant for the writer
            raise HTTPException(422, str(e))
        except Exception:
            log.exception("pdf failed")
            raise HTTPException(422, "Inkling couldn't read this PDF. If it opens in your PDF reader, try printing it to a new PDF and uploading that.")
    stem = _stem(name)
    return _summary(r["fixes"], r["flags"], time.time() - t0, {
        "kind": "pdf", "name": f"{stem} (Inkling).pdf", "corrected": r["blocks"], "notes": len(r["noted"]),
        "added_pages": r.get("added_pages", 0),
        "download": _keep(out, f"{stem} (Inkling).pdf", "application/pdf")})


# ------------------------------------------------------------------ Claude
_demo_ai_day = {"day": "", "n": 0}
_demo_ai_lock = threading.Lock()


def _ai_gate(c: Caller):
    """Check before a Claude call; returns the function that records the tokens spent."""
    if not ai_configured():
        raise HTTPException(503, "AI redrafting isn't set up on this server yet (it needs an Anthropic API key). Everything else works.")
    if c.kind == "licence":
        if c.used >= c.daily:
            raise HTTPException(429, "Today's AI limit for this licence is used up. It resets at midnight.")
        return lambda i, o: ai.record(c.ident, i, o)
    limit(c, "ai")
    cap = int(os.environ.get("DEMO_AI_DAILY", "300"))
    with _demo_ai_lock:
        today = dt.date.today().isoformat()
        if _demo_ai_day["day"] != today:
            _demo_ai_day.update(day=today, n=0)
        if _demo_ai_day["n"] >= cap:
            raise HTTPException(429, "The demo has used today's AI allowance. Try again tomorrow, or sign in with a licence key.")
        _demo_ai_day["n"] += 1
    return None


class RedraftIn(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)
    context: str = Field(default="", max_length=MAX_TEXT)


@app.post("/api/redraft")
def redraft(body: RedraftIn, c: Caller = Depends(caller)):
    """Redraft a sentence or clause in formal Indian contract language (Claude, with Inkling's drafting brief and
    the lessons for this kind of contract)."""
    on_usage = _ai_gate(c)
    from inkling import knowledge
    notes = knowledge.brief_for(body.context + "\n" + body.text)
    prompt = (legal_ai.BRIEF + ("\n\n" + notes if notes else "")
              + "\n\nContext from the same contract (for defined terms and consistency; do not redraft it):\n<<<\n"
              + body.context[-4000:] + "\n>>>\n\nRedraft this text:\n<<<\n" + body.text + "\n>>>")
    text, truncated = ai.complete(prompt, "opus", on_usage=on_usage)
    text = text.strip().strip("“”\"").strip()
    if truncated or not text:
        raise HTTPException(502, "The redraft was incomplete. Your original text has been kept.")
    # the rule engine tidies Claude's wording the same way it tidies the writer's (amounts, numbers, dates)
    tidy = proofread_one(text, context=body.context, mode="contract")
    return {"text": tidy["text"], "claude": text, "truncated": truncated}


class AskIn(BaseModel):
    prompt: str = Field(min_length=1, max_length=MAX_PROMPT)
    json_reply: bool = Field(default=False, alias="json")
    model: str = Field(default="opus", pattern="^(opus|sonnet|haiku)$")

    model_config = {"populate_by_name": True}


def parse_json(text: str):
    """The JSON value in Claude's reply (it may come in a ```json fence or after a sentence)."""
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m:
        t = m.group(1).strip()
    dec = json.JSONDecoder()
    for i, ch in enumerate(t):
        if ch in "[{":
            try:
                return dec.raw_decode(t[i:])[0]
            except ValueError:
                continue
    raise ValueError("no JSON")


@app.post("/api/ask")
def ask(body: AskIn, c: Caller = Depends(caller)):
    """The editor's Claude features (deep review, draft a clause, draft from a conversation, merge two drafts)."""
    on_usage = _ai_gate(c)
    text, truncated = ai.complete(body.prompt, body.model, on_usage=on_usage)
    if not body.json_reply:
        return {"text": text, "truncated": truncated}
    try:
        return {"data": parse_json(text), "truncated": truncated}
    except ValueError:
        raise HTTPException(502, "Claude's answer couldn't be read. Try again.")


# ------------------------------------------------------------------ admin: licence keys in the browser
def admin(request: Request):
    pw = os.environ.get("ADMIN_PASSWORD", "")
    given = request.headers.get("x-admin-password", "")
    if not pw:
        raise HTTPException(404, "Not found")
    wait = LIMITS.take(("admin", client_ip(request)), 30, 600)
    if wait or not hmac.compare_digest(given.encode(), pw.encode()):
        raise HTTPException(401, "Wrong admin password.")


class NewKey(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    daily: int = Field(default=300, ge=1, le=100_000)


@app.get("/api/admin/licences", dependencies=[Depends(admin)])
def licences():
    with ai._db_lock:
        con = ai.db()
        rows = con.execute("SELECT l.hash, l.name, l.daily, l.active, l.created, u.requests, u.input_tokens, u.output_tokens "
                           "FROM licences l LEFT JOIN usage u ON u.hash = l.hash AND u.day = ? ORDER BY l.created DESC",
                           (ai.today(),)).fetchall()
        con.close()
    return {"licences": [dict(id=h[:16], name=n, daily=d, active=bool(a), created=(cr or "")[:10], used_today=r or 0,
                              tokens_today=(i or 0) + (o or 0)) for h, n, d, a, cr, r, i, o in rows]}


@app.post("/api/admin/licences", dependencies=[Depends(admin)])
def add_licence(body: NewKey):
    key = "INK-" + "-".join(secrets.token_hex(3).upper() for _ in range(4))
    with ai._db_lock:
        con = ai.db()
        con.execute("INSERT INTO licences VALUES (?, ?, ?, 1, ?)", (ai.key_hash(key), body.name, body.daily, dt.datetime.now().isoformat()))
        con.commit()
        con.close()
    return {"key": key, "name": body.name, "daily": body.daily}


@app.post("/api/admin/licences/{lid}/revoke", dependencies=[Depends(admin)])
def revoke_licence(lid: str):
    if not re.fullmatch(r"[0-9a-f]{16}", lid):
        raise HTTPException(400, "Bad id")
    with ai._db_lock:
        con = ai.db()
        n = con.execute("UPDATE licences SET active = 0 WHERE substr(hash, 1, 16) = ?", (lid,)).rowcount
        con.commit()
        con.close()
    if not n:
        raise HTTPException(404, "No such licence")
    return {"ok": True}


@app.exception_handler(HTTPException)
async def _http_error(request: Request, exc: HTTPException):
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))
