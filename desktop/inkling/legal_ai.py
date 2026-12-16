"""Redrafts plain language into formal contract language, in the voice of a senior Indian advocate, using Claude.

Inkling's rules fix spelling, numbers, money and the like instantly. This goes further: each finished
paragraph is rewritten as an experienced drafter would write it.

Every AI request goes through `ask()`. For customers it goes to the Inkling AI service (server/ in this repository,
run by the seller) with the customer's licence key, so they never need a Claude account. Only when running from source on a developer
machine with no service configured does it fall back to the Claude command-line tool (one-time sign-in; see
`connect()`); the installed app (Inkling.exe) never does.
"""
from __future__ import annotations

import base64
import glob
import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import urllib.error
import urllib.request

from .features import installed

log = logging.getLogger("inkling")
HERE = os.path.dirname(os.path.abspath(__file__))


def service_url() -> str:
    """The Inkling AI service: INKLING_SERVER, else service.json written when the installer is built."""
    url = os.environ.get("INKLING_SERVER", "")
    if not url:
        try:
            with open(os.path.join(HERE, "service.json"), encoding="utf-8-sig") as f:
                url = json.load(f).get("server", "")
        except (OSError, ValueError):
            pass
    return url.rstrip("/")

BRIEF = """You are a senior advocate with thirty years of transactional practice before the Supreme Court of India and the High Courts, and you draft for leading Indian law firms. You turn whatever a client types, however informal, into contract language that a High Court judge would find precise, enforceable and beyond argument.

How you draft (your own working rules):
1. Categories of contract language. Obligations: "[Party] shall [verb]", the obligor as subject, active voice. Prohibitions: "shall not". Discretion: "may". Conditions: "If …, [Party] shall …" (use "provided that" only for a true exception). Declarations of fact: "[Party] represents and warrants that …". Statements of how the agreement works: present tense ("This Agreement is governed by …"). Never "will" or "must" for obligations, never "shall" for anything other than a duty on a party.
2. Name who acts. No passive obligations ("payment shall be made" → "the Client shall pay").
3. Defined terms: use the parties' defined names exactly and consistently; capitalise defined terms; if a new term needs defining, define it once in brackets with curly quotes: (the "Invoice Date").
4. Precision: amounts as INR 1,50,000 (Indian Rupees One Lakh Fifty Thousand only); numbers in words and figures, e.g. thirty (30) days; dates day-first (1 April 2026); time periods with a clear trigger ("within thirty (30) days of receipt of a valid invoice"); state whether days are calendar or Business Days only if the user did.
5. Indian law: keep every clause enforceable under the Indian Contract Act, 1872 (s.10 free consent and lawful object, s.11 capacity, s.23 lawful consideration and object, s.25 consideration, s.27 no restraint of trade after the contract ends, s.28 no ouster of courts except arbitration, s.73–74 damages and reasonable compensation only), the Specific Relief Act, 1963, the Arbitration and Conciliation Act, 1996 (named seat; no unilateral appointment of a sole arbitrator), the Indian Stamp Act, 1899 and state stamp laws, the Information Technology Act, 2000, the Digital Personal Data Protection Act, 2023, GST and TDS under the Income-tax law. If what the user wrote is void or risky, draft the closest enforceable version (for example, a post-termination non-compete becomes a non-solicitation and confidentiality covenant).
6. Terms of art only where they carry exact meaning: "time is of the essence", "without prejudice", "notwithstanding", "mutatis mutandis", "in consideration of", "jointly and severally". No archaic padding: no "witnesseth", "aforesaid", "hereinbefore", "said" as an adjective, or doublets such as "null and void", "each and every", "any and all".
7. Never invent facts. Keep every name, amount, date and number the user gave. If an essential term is missing (a period, a party, an amount), insert a [bracketed placeholder] rather than guessing.
8. Fix every spelling, grammar and punctuation error. Keep it one paragraph unless the content plainly needs (a), (b) sub-clauses.

Output only the redrafted text: no heading, no clause number, no quotation marks around it, no commentary."""


def find_cli():
    """The Claude command-line tool: on PATH, or the copy bundled with the Claude desktop app (newest version)."""
    exe = shutil.which("claude")
    if exe:
        return exe
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Claude-Data")
    found = glob.glob(os.path.join(base, "*", "claude-code", "*", "*", "claude.exe"))
    found.sort(key=os.path.getmtime, reverse=True)
    return found[0] if found else None


def _env():
    env = {k: v for k, v in os.environ.items() if not (k.startswith("CLAUDE_CODE") or k in ("CLAUDECODE", "ANTHROPIC_BASE_URL"))}
    return env


def digest(text: str) -> str:
    return hashlib.sha1(" ".join(text.split()).encode("utf-8")).hexdigest()


class LegalVoice:
    """Runs redrafts one at a time on a worker thread; results come back through `on_result(job, text_or_None)`."""

    def __init__(self, on_result, on_status=None, model="opus", licence=None):
        self.on_result, self.on_status, self.model = on_result, on_status, model
        self.licence = licence or (lambda: "")  # callable: the customer's licence key from settings
        self.server = service_url()
        self.cli = None if (self.server or installed()) else find_cli()  # developer fallback: never in Inkling.exe
        self.signed_in = None  # unknown until the first call
        self.busy = False
        self._lock = threading.Lock()
        self._queue: list = []
        self.workdir = tempfile.mkdtemp(prefix="inkling-")

    def available(self):
        if self.server:
            return bool(self.licence()) and self.signed_in is not False
        return bool(self.cli) and self.signed_in is not False

    @property
    def needs(self) -> str:
        """What the user must do before AI features work: "licence", "signin", "none" (nothing they can do) or ""."""
        if self.available():
            return ""
        if self.server:
            return "licence"
        return "none" if installed() else "signin"

    def check(self) -> str:
        """Ask the service whether the licence key works. Returns a short status line for Settings."""
        if not self.server:
            if self.cli:
                return "Using the Claude app on this computer (developer mode)."
            return "AI features aren’t set up in this copy." if installed() else "No AI service configured."
        try:
            r = self._post("/v1/status", None)
            self.signed_in = True
            return f"Connected. {r['used_today']} of {r['daily_limit']} AI requests used today."
        except RuntimeError as e:
            return str(e)

    def connect(self):
        """Open a window where you sign in to Claude once; after that, redrafting works."""
        if self.server:
            self.signed_in = None  # a new licence key: try again
            return True
        if not self.cli or installed():
            return False
        subprocess.Popen(["cmd", "/k", "echo Sign in to Claude for Inkling: type /login and press Enter, follow the browser, then close this window. & \"" + self.cli + "\""],
                         creationflags=subprocess.CREATE_NEW_CONSOLE, cwd=self.workdir, env=_env())
        self.signed_in = None
        return True

    def submit(self, job: dict):
        """job: {"text": paragraph, "context": surrounding text, ...anything the caller needs back}."""
        if not self.available():
            return False
        with self._lock:
            if any(j.get("key") == job.get("key") for j in self._queue):
                return False
            self._queue.append(job)
            if self.busy:
                return True
            self.busy = True
        threading.Thread(target=self._run, daemon=True, name="inkling-legal").start()
        return True

    def _run(self):
        while True:
            with self._lock:
                if not self._queue:
                    self.busy = False
                    return
                job = self._queue.pop(0)
            job_result = self.redraft(job["text"], job.get("context", ""))
            try:
                self.on_result(job, job_result)
            except Exception:
                log.exception("legal redraft callback failed")

    def _post(self, path, payload, timeout=60):
        key = self.licence()
        if not key:
            self.signed_in = False
            raise RuntimeError("Enter your Inkling licence key in Settings.")
        req = urllib.request.Request(self.server + path, method="GET" if payload is None else "POST",
                                     data=None if payload is None else json.dumps(payload).encode("utf-8"),
                                     headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                                              "User-Agent": "Inkling"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read().decode("utf-8")).get("detail", "")
            except (ValueError, OSError):
                detail = ""
            if e.code == 401:
                self.signed_in = False
                raise RuntimeError(detail or "Your Inkling licence key isn't valid. Check it in Settings.")
            raise RuntimeError(detail or f"The Inkling AI service returned an error ({e.code}).")
        except (urllib.error.URLError, TimeoutError, OSError):
            raise RuntimeError("Can't reach the Inkling AI service. Check your internet connection.")

    def ask(self, prompt: str, timeout: int = 300, model: str | None = None, tools: str | None = None,
            image: str | None = None) -> str:
        """Send a whole prompt to Claude and return the reply text (raises RuntimeError if it can't).
        model: "opus" (drafting), "sonnet" (chat) or "haiku" (quick looks). image: a photo file to include."""
        if self.server:
            payload = {"prompt": prompt, "model": model or self.model}
            if image:
                with open(image, "rb") as f:
                    payload["image_b64"] = base64.b64encode(f.read()).decode("ascii")
                payload["image_type"] = "image/png" if image.lower().endswith(".png") else "image/jpeg"
            out = self._post("/v1/ask", payload, timeout=timeout)
            self.signed_in = True
            return out["text"]
        if installed():
            raise RuntimeError("AI features aren't set up in this copy of Inkling.")
        if image:  # the command-line tool reads the photo from disk itself
            prompt += f"\n\n(The photo is the file at {image}. Read it.)"
            tools = tools or "Read"
        self.cli = find_cli() or self.cli  # the Claude app updates its tool in place; always use the current one
        if not self.cli:
            raise RuntimeError("The Claude command-line tool isn't installed.")
        last = ""
        for attempt in range(3):  # Claude can turn a request away when several run at once: wait and retry
            if attempt:
                import time
                time.sleep(25 * attempt)
            args = [self.cli, "-p", "--model", model or self.model, "--output-format", "text"]
            if tools:
                args += ["--allowedTools", tools]
            p = subprocess.run(args, input=prompt, capture_output=True,
                               text=True, encoding="utf-8", timeout=timeout, cwd=self.workdir, env=_env(),
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            out = (p.stdout or "").strip()
            if "Not logged in" in out:
                self.signed_in = False
                raise RuntimeError("Claude isn't signed in. Use Connect Claude.")
            if not p.returncode and out:
                self.signed_in = True
                return out
            last = ((p.stderr or "") + " " + out).strip()[-300:]
            log.info("Claude call failed (attempt %d, code %s): %s", attempt + 1, p.returncode, last)
        raise RuntimeError(f"Claude returned nothing after 3 tries: {last[:200]}")

    def redraft(self, text: str, context: str = "", timeout: int = 150):
        from . import knowledge
        notes = knowledge.brief_for(context + "\n" + text)
        prompt = (BRIEF + ("\n\n" + notes if notes else "") + "\n\nContext from the same contract (for defined terms and consistency; do not redraft it):\n<<<\n"
                  + context[-4000:] + "\n>>>\n\nRedraft this text:\n<<<\n" + text + "\n>>>")
        try:
            out = self.ask(prompt, timeout=timeout)
        except RuntimeError as e:
            log.info("legal redraft failed: %s", e)
            if self.on_status and (self.signed_in is False or "signed in" in str(e)):
                self.on_status(self.needs or "signin")
            return None
        except (subprocess.TimeoutExpired, OSError) as e:
            log.info("legal redraft failed: %s", e.__class__.__name__)
            return None
        return out.strip().strip("“”\"").strip()
