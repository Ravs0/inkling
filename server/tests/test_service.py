"""End to end: the app's client code (desktop/inkling/legal_ai.py) talking to the real server over HTTP,
with Claude replaced by a stand-in so no API key or tokens are used.

    cd server && python -m pytest tests
"""
import os
import socket
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "desktop"))
os.environ["INKLING_DB"] = os.path.join(tempfile.mkdtemp(), "licences.db")

import pytest  # noqa: E402
import uvicorn  # noqa: E402

import inkling_server as srv  # noqa: E402

CALLS = []


class FakeStream:
    def __init__(self, params):
        self.params = params

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        CALLS.append(self.params)
        text = self.params["messages"][0]["content"][-1]["text"]
        refuse = "REFUSE" in text
        return SimpleNamespace(stop_reason="refusal" if refuse else "end_turn",
                               content=[] if refuse else [SimpleNamespace(type="text", text="ECHO: " + text[:40])],
                               usage=SimpleNamespace(input_tokens=100, output_tokens=20))


srv._client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=lambda **p: FakeStream(p))))


@pytest.fixture(scope="module")
def server():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    cfg = uvicorn.Config(srv.app, host="127.0.0.1", port=port, log_level="warning")
    u = uvicorn.Server(cfg)
    t = threading.Thread(target=u.run, daemon=True)
    t.start()
    for _ in range(100):
        if u.started:
            break
        time.sleep(0.05)
    os.environ["INKLING_SERVER"] = f"http://127.0.0.1:{port}"
    yield
    u.should_exit = True


def make_key(daily=3):
    import secrets
    key = "INK-" + secrets.token_hex(8).upper()
    con = srv.db()
    con.execute("INSERT INTO licences VALUES (?, 'test', ?, 1, 'now')", (srv.key_hash(key), daily))
    con.commit()
    con.close()
    return key


def voice(key):
    from inkling.legal_ai import LegalVoice
    return LegalVoice(on_result=lambda *a: None, licence=lambda: key)


def test_redraft_through_the_service(server):
    v = voice(make_key())
    assert v.server and v.cli is None and v.available()
    out = v.redraft("the client will pay within 30 days", "")
    assert out.startswith("ECHO:")
    p = CALLS[-1]
    assert p["model"] == "claude-opus-5-5" and p["fallbacks"] == "default" and p["output_config"]["effort"] == "high"


def test_status_and_daily_limit(server):
    v = voice(make_key(daily=2))
    assert v.check() == "Connected. 0 of 2 AI requests used today."
    v.ask("one", model="sonnet")
    assert CALLS[-1]["model"] == "claude-sonnet-5-5"
    v.ask("two", model="haiku")
    assert CALLS[-1]["model"] == "claude-haiku-5-5" and "fallbacks" not in CALLS[-1]
    with pytest.raises(RuntimeError, match="limit"):
        v.ask("three")


def test_bad_key_and_no_key(server):
    v = voice("INK-NOT-A-REAL-KEY")
    with pytest.raises(RuntimeError, match="isn't valid"):
        v.ask("hello")
    assert v.signed_in is False and not v.available() and v.needs == "licence"
    assert not voice("").available()


def test_photo_is_sent_as_an_image(server, tmp_path):
    img = tmp_path / "face.jpg"
    img.write_bytes(b"\xff\xd8\xff\xe0fakejpeg")
    voice(make_key()).ask("How do I seem?", model="haiku", image=str(img))
    blocks = CALLS[-1]["messages"][0]["content"]
    assert blocks[0]["type"] == "image" and blocks[0]["source"]["media_type"] == "image/jpeg"


def test_refusal_is_an_error_not_an_empty_reply(server):
    with pytest.raises(RuntimeError, match="declined"):
        voice(make_key()).ask("REFUSE this")


def test_nothing_is_logged(server):
    con = srv.db()
    cols = [r[1] for r in con.execute("PRAGMA table_info(usage)")]
    con.close()
    assert cols == ["hash", "day", "requests", "input_tokens", "output_tokens"]  # counts only, never text
