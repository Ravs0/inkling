"""The web product end to end, through FastAPI's TestClient: proofreading with the full engine, Word and PDF round
trips, licence keys, demo mode, the engine still loading, and Claude (replaced by a stand-in: no API key, no tokens).

    cd cloud && python -m pytest -q tests
"""
import io
import os
import sys
import tempfile
import time
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
CLOUD = os.path.dirname(HERE)
ROOT = os.path.dirname(CLOUD)
sys.path.insert(0, CLOUD)
sys.path.insert(0, os.path.join(ROOT, "desktop", "tests", "bench"))
os.environ["INKLING_DB"] = os.path.join(tempfile.mkdtemp(), "licences.db")
os.environ.pop("DEMO_MODE", None)
os.environ.pop("ANTHROPIC_API_KEY", None)

import pytest  # noqa: E402
from docx import Document  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app as A  # noqa: E402
import cases  # noqa: E402  (desktop/tests/bench/cases.py)

FIXTURES = os.path.join(ROOT, "desktop", "tests", "fixtures")
CALLS = []


class FakeStream:
    """Stands in for client.beta.messages.stream(...): records the request, answers like Claude would."""

    def __init__(self, params):
        self.params = params

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        CALLS.append(self.params)
        prompt = self.params["messages"][0]["content"][-1]["text"]
        if "REFUSE" in prompt:
            return SimpleNamespace(stop_reason="refusal", content=[], usage=SimpleNamespace(input_tokens=10, output_tokens=0))
        if "Redraft this text" in prompt:
            reply = "The Tenant shall pay the rent of Rs 25000 on or before the 5th day of each month."
        elif "JSON" in prompt:
            reply = 'Here you go:\n```json\n[{"quote": "best efforts", "replacement": "reasonable efforts", "type": "risk", "reason": "Unclear.", "law": ""}]\n```'
        else:
            reply = "Plain answer."
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=reply)],
                               usage=SimpleNamespace(input_tokens=1200, output_tokens=80))


def fake_claude():
    return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=lambda **p: FakeStream(p))))


@pytest.fixture(scope="module")
def client():
    with TestClient(A.app) as c:  # starts loading spaCy, Harper and the neural model in the background
        t0 = time.time()
        while not A.brain.ready() and time.time() - t0 < 180:
            time.sleep(0.2)
        assert A.brain.ready(), "the engine did not load"
        yield c


@pytest.fixture
def key():
    return make_key()


def make_key(daily=3, active=1):
    import secrets
    k = "INK-" + secrets.token_hex(8).upper()
    con = A.ai.db()
    con.execute("INSERT INTO licences VALUES (?, 'Test Chambers', ?, ?, 'now')", (A.ai.key_hash(k), daily, active))
    con.commit()
    con.close()
    return k


def H(k):
    return {"Authorization": f"Bearer {k}"}


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    A.LIMITS.hits.clear()
    yield
    A.LIMITS.hits.clear()


@pytest.fixture
def claude(monkeypatch):
    monkeypatch.setattr(A.ai, "_client", fake_claude())
    CALLS.clear()
    yield CALLS


# ------------------------------------------------------------------ pages and health
def test_page_and_health(client):
    r = client.get("/")
    assert r.status_code == 200 and "<title>Inkling</title>" in r.text and "/api/proofread" in r.text
    assert "unpkg.com/harper" not in r.text  # the browser no longer downloads the grammar engine
    assert client.get("/static/vendor/jszip.min.js").status_code == 200
    for asset in ("rules.js", "workspace.js", "portrait.js", "workspace.css", "portrait.css"):
        assert f"/assets/{asset}" in r.text
        assert client.get(f"/assets/{asset}").status_code == 200
    h = client.get("/api/health").json()
    assert h["ok"] and h["engines"]["ready"] and h["engines"]["parser"] and h["engines"]["grammar"] and h["engines"]["neural"]
    assert h["demo"] is False and h["ai"] is False


def test_health_and_proofread_while_loading(client, key, monkeypatch):
    """Right after a deploy the models are still loading: the API answers at once with the rules alone."""
    monkeypatch.setattr(A.brain, "_loaded", False)
    monkeypatch.setattr(A.brain, "load", lambda: time.sleep(30))  # if anything waited for the models, this would hang
    assert client.get("/api/health").json()["engines"]["ready"] is False
    t0 = time.time()
    r = client.post("/api/proofread", json={"text": "The Tenant will pay Rs 50000 within 30 days."}, headers=H(key)).json()
    assert time.time() - t0 < 5
    assert r["engine"] == "rules"
    assert r["text"] == "The Tenant shall pay INR 50,000 (Indian Rupees Fifty Thousand only) within thirty (30) days."


# ------------------------------------------------------------------ proofreading with the full engine
def proof(client, key, text, **kw):
    r = client.post("/api/proofread", json=dict(text=text, **kw), headers=H(key))
    assert r.status_code == 200, r.text
    return r.json()


def norm(x):
    return x.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')


@pytest.mark.parametrize("cat,text,ok", [c for c in cases.CASES if c[0] in ("casual", "duty", "noduty", "grammar")][::3])
def test_bench_sentences(client, key, cat, text, ok):
    out = proof(client, key, text)
    assert out["engine"] == "full"
    want = [norm(o) for o in ok] or [norm(text)]
    assert norm(out["text"]) in want, out


def test_casual_sentences_get_no_drafting_changes(client, key):
    for cat, text, _ in cases.CASES:
        if cat != "casual":
            continue
        out = proof(client, key, text)
        assert not [f for f in out["fixes"] if f["group"] in ("drafting", "numbers", "money", "terms")], (text, out)
        assert out["text"] == text


def test_fixes_carry_before_after_why_group(client, key):
    out = proof(client, key, "the tenant will pay Rs 50000 within 30 days and the parties agrees to the terms.")
    assert out["text"] == ("the tenant shall pay INR 50,000 (Indian Rupees Fifty Thousand only) within thirty (30) days "
                           "and the parties agree to the terms.")
    got = {(f["before"], f["after"], f["group"]) for f in out["fixes"]}
    assert ("agrees", "agree", "grammar") in got and ("will", "shall", "drafting") in got
    assert ("Rs 50000", "INR 50,000 (Indian Rupees Fifty Thousand only)", "money") in got
    assert all(f["why"] and f["key"] for f in out["fixes"])


def test_harper_and_neural_layers(client, key):
    out = proof(client, key, "He did not signed it and their going to discuss about it.")
    assert out["text"] == "He did not sign it and they’re going to discuss it."


def test_defined_terms_from_context_and_switches(client, key):
    ctx = 'Meera Iyer, residing at Pune (the "Consultant").'
    s = "The consultant will deliver the reports to the client within 7 days."
    assert proof(client, key, s, context=ctx)["text"] == "The Consultant shall deliver the reports to the client within seven (7) days."
    out = proof(client, key, s, context=ctx, off=["terms", "drafting"])
    assert out["text"] == "The consultant will deliver the reports to the client within seven (7) days."
    out = proof(client, key, "The Tenant will pay the rent.", ignore=["shall|will"])  # the writer undid this one
    assert out["text"] == "The Tenant will pay the rent."


def test_batch_and_legal_checks(client, key):
    r = client.post("/api/proofread", json={"texts": ["the parties agrees.", "I will call you."], "check": True}, headers=H(key)).json()
    assert [x["text"] for x in r["results"]] == ["the parties agree.", "I will call you."]
    flags = client.post("/api/check", json={"text": "Any dispute shall be referred to arbitration. The penalty is INR 5,000."},
                        headers=H(key)).json()["flags"]
    assert {"seat", "penalty"} <= {f["rule"] for f in flags}


def test_concurrent_requests(client, key):
    """Many people typing at once: one Engine per request, the shared models guarded."""
    from concurrent.futures import ThreadPoolExecutor
    texts = ["the parties agrees to the terms.", "He did not signed it.", "The Tenant will pay the rent.", "I will call you."] * 6
    want = ["the parties agree to the terms.", "He did not sign it.", "The Tenant shall pay the rent.", "I will call you."] * 6
    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(lambda t: proof(client, key, t)["text"], texts))
    assert got == want


# ------------------------------------------------------------------ Word, text and PDF files
def docx_bytes(paras):
    d = Document()
    for p in paras:
        d.add_paragraph(p)
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def test_docx_round_trip(client, key):
    data = docx_bytes(["leave and licence aggreement", "This agreement is made on 01/04/2026 at Mumbai.",
                       'Meera Iyer (the "Licensee").', "Payment",
                       "the licensee will pay Rs 45000 per month within 7 days.", "Dispute Resolution",
                       "any dispute shall be referred to arbitration."])
    r = client.post("/api/document", files={"file": ("Lease draft.docx", data, "application/octet-stream")}, headers=H(key))
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["kind"] == "docx" and s["name"] == "Lease draft (Inkling).docx" and s["fixes"] >= 5
    assert {g["group"] for g in s["by_group"]} >= {"money", "numbers", "dates"}
    assert any(f["rule"] == "seat" for f in s["flags"])
    f = client.get(s["download"])
    assert f.status_code == 200 and "Lease%20draft%20%28Inkling%29.docx" in f.headers["content-disposition"]
    text = "\n".join(p.text for p in Document(io.BytesIO(f.content)).paragraphs)
    assert "1 April 2026" in text and "INR 45,000 (Indian Rupees Forty-Five Thousand only)" in text and "seven (7) days" in text
    assert "The Licensee shall pay" in text and "AGREEMENT" in text.upper()
    assert client.get(s["report"]).status_code == 200 and "Inkling report" in s["report_text"]


def test_txt_upload(client, key):
    r = client.post("/api/document", files={"file": ("notes.txt", b"the tenant will pay Rs 20000 within 30 days.\n", "text/plain")},
                    headers=H(key)).json()
    assert r["fixes"] >= 3


def test_pdf_round_trip(client, key):
    with open(os.path.join(FIXTURES, "leave-and-licence.pdf"), "rb") as fh:
        data = fh.read()
    r = client.post("/api/pdf", files={"file": ("leave-and-licence.pdf", data, "application/pdf")}, headers=H(key))
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["kind"] == "pdf" and s["fixes"] > 5 and s["corrected"] >= 6
    out = client.get(s["download"])
    assert out.status_code == 200 and out.content.startswith(b"%PDF") and out.headers["content-type"] == "application/pdf"
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(out.content)
    text = " ".join(" ".join(doc[i].get_textpage().get_text_range().split()) for i in range(len(doc)))
    assert "The Licensee shall pay a monthly licence fee of INR 45,000 (Indian Rupees Forty-Five Thousand only)" in text


def test_bad_files(client, key):
    assert client.post("/api/pdf", files={"file": ("x.pdf", b"not a pdf", "application/pdf")}, headers=H(key)).status_code == 415
    assert client.post("/api/document", files={"file": ("x.exe", b"MZ", "application/octet-stream")}, headers=H(key)).status_code == 415
    r = client.post("/api/document", files={"file": ("broken.docx", b"PK not really", "application/octet-stream")}, headers=H(key))
    assert r.status_code == 422 and "Word" in r.json()["detail"]
    assert client.get("/api/files/nope").status_code == 404


# ------------------------------------------------------------------ licences and demo mode
def test_licence_required(client):
    assert client.post("/api/proofread", json={"text": "x"}).status_code == 401
    assert client.post("/api/proofread", json={"text": "x"}, headers=H("INK-WRONG")).status_code == 401
    revoked = make_key(active=0)
    assert client.post("/api/proofread", json={"text": "x"}, headers=H(revoked)).status_code == 401
    assert client.post("/api/pdf", files={"file": ("a.pdf", b"%PDF", "application/pdf")}).status_code == 401


def test_sign_in_cookie(client, key):
    assert client.post("/api/signin", json={"key": "INK-NOPE-NOPE"}).status_code == 401
    r = client.post("/api/signin", json={"key": key})
    assert r.status_code == 200 and r.json()["signed_in"] and r.json()["name"] == "Test Chambers"
    assert "httponly" in r.headers["set-cookie"].lower()
    assert client.get("/api/session").json()["signed_in"] is True
    assert client.post("/api/proofread", json={"text": "the parties agrees."}).status_code == 200  # the cookie is enough
    client.post("/api/signout")
    client.cookies.clear()
    assert client.get("/api/session").json()["signed_in"] is False
    assert client.post("/api/proofread", json={"text": "x"}).status_code == 401


def test_demo_mode(client, demo, monkeypatch):
    s = client.get("/api/session").json()
    assert s["demo"] is True and s["signed_in"] is False
    assert client.post("/api/proofread", json={"text": "the parties agrees."}).json()["text"] == "the parties agree."
    monkeypatch.setitem(A.DEMO_LIMITS, "proofread", (3, 3600))
    A.LIMITS.hits.clear()
    codes = [client.post("/api/proofread", json={"text": "ok."}, headers={"X-Forwarded-For": "203.0.113.7"}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    other = client.post("/api/proofread", json={"text": "ok."}, headers={"X-Forwarded-For": "198.51.100.9"})
    assert other.status_code == 200  # limits are per visitor


def test_demo_ai_limits(client, demo, claude, monkeypatch):
    monkeypatch.setitem(A.DEMO_LIMITS, "ai", (2, 86400))
    hdr = {"X-Forwarded-For": "203.0.113.50"}
    assert client.post("/api/redraft", json={"text": "tenant to pay rent"}, headers=hdr).status_code == 200
    assert client.post("/api/redraft", json={"text": "tenant to pay rent"}, headers=hdr).status_code == 200
    r = client.post("/api/redraft", json={"text": "tenant to pay rent"}, headers=hdr)
    assert r.status_code == 429 and "demo" in r.json()["detail"]


# ------------------------------------------------------------------ Claude
def test_ai_not_configured(client, key):
    r = client.post("/api/redraft", json={"text": "tenant to pay rent"}, headers=H(key))
    assert r.status_code == 503 and "isn't set up" in r.json()["detail"]
    assert client.get("/api/session", headers=H(key)).json()["ai"] is False


@pytest.mark.parametrize("reply", [("partial clause", True), ("  ", False)])
def test_incomplete_redraft(client, key, claude, monkeypatch, reply):
    monkeypatch.setattr(A.ai, "complete", lambda *args, **kwargs: reply)
    response = client.post("/api/redraft", json={"text": "tenant to pay rent"}, headers=H(key))
    assert response.status_code == 502
    assert "text" not in response.json()


def test_redraft(client, key, claude):
    r = client.post("/api/redraft", json={"text": "tenant to pay 25k rent by 5th", "context": 'Ravi Kumar (the "Tenant")'}, headers=H(key))
    assert r.status_code == 200, r.text
    # Claude's wording, then the rule engine's house style on top (amounts in words and figures)
    assert r.json()["text"] == ("The Tenant shall pay the rent of INR 25,000 (Indian Rupees Twenty-Five Thousand only) "
                                "on or before the 5th day of each month.")
    p = claude[-1]
    prompt = p["messages"][0]["content"][0]["text"]
    assert prompt.startswith("You are a senior advocate") and "tenant to pay 25k rent by 5th" in prompt
    assert p["model"] == "claude-opus-5-5" and p["fallbacks"] == "default" and p["betas"] == ["server-side-fallback-2026-07-01"]
    assert p["output_config"] == {"effort": "high"}
    left = client.get("/api/session", headers=H(key)).json()["ai_left"]
    assert left == 2  # one of three used; tokens recorded against the licence


def test_ask_json_and_errors(client, claude):
    k = make_key(daily=2)
    r = client.post("/api/ask", json={"prompt": "Review. Reply with ONLY JSON", "json": True}, headers=H(k)).json()
    assert r["data"][0]["replacement"] == "reasonable efforts"
    assert client.post("/api/ask", json={"prompt": "REFUSE this"}, headers=H(k)).status_code == 422
    r = client.post("/api/ask", json={"prompt": "hello"}, headers=H(k))
    assert r.status_code == 429 and "limit" in r.json()["detail"]  # two a day on this licence


def test_desktop_ai_service_still_served(client, claude):
    k = make_key()
    assert client.get("/v1/status", headers=H(k)).json()["daily_limit"] == 3
    assert client.post("/v1/ask", json={"prompt": "hello"}, headers=H(k)).json()["text"] == "Plain answer."


# ------------------------------------------------------------------ admin
def test_admin(client, monkeypatch):
    assert client.get("/admin").status_code == 404  # off unless ADMIN_PASSWORD is set
    monkeypatch.setenv("ADMIN_PASSWORD", "s3cret-pass")
    assert client.get("/admin").status_code == 200
    assert client.get("/api/admin/licences", headers={"X-Admin-Password": "wrong"}).status_code == 401
    hdr = {"X-Admin-Password": "s3cret-pass"}
    k = client.post("/api/admin/licences", json={"name": "Nair & Associates", "daily": 50}, headers=hdr).json()["key"]
    assert k.startswith("INK-")
    assert client.post("/api/proofread", json={"text": "ok."}, headers=H(k)).status_code == 200
    lic = [x for x in client.get("/api/admin/licences", headers=hdr).json()["licences"] if x["name"] == "Nair & Associates"][0]
    assert client.post(f"/api/admin/licences/{lic['id']}/revoke", headers=hdr).status_code == 200
    assert client.post("/api/proofread", json={"text": "ok."}, headers=H(k)).status_code == 401
