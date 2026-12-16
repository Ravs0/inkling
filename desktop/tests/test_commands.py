"""Synthetic samples exercise the actual listener without recording any audio."""
import sys
from pathlib import Path
from threading import Event

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inkling import listen
from inkling.voice import local_command


def test_local_commands_require_a_complete_match():
    assert local_command("Please pause corrections.")["action"] == "pause_fixes"
    assert local_command("Resume fixing!")["action"] == "resume_fixes"
    assert local_command("Do not pause corrections") is None
    assert local_command("They agreed to resume fixing the equipment") is None
    assert local_command("Redraft the contract") is None


def test_push_to_talk_delivers_once_and_ignores_later_audio(monkeypatch):
    done, events = Event(), []

    def record(kind, data):
        events.append((kind, data))
        if (kind, data) == ("armed", False):
            done.set()

    monkeypatch.setattr(listen.talk, "transcribe_array", lambda audio: "Inkling, pause corrections")
    listener = listen.Listener(None, record, deals=False, wake=False)
    speech = np.full(listen.RATE, 4096, dtype=np.int16)
    pause = np.zeros(int(0.8 * listen.RATE), dtype=np.int16)
    listener.arm()
    listener.feed(speech)
    listener.feed(pause[:listen.FRAME * 2])
    assert events == [("armed", True)]
    listener.feed(pause[listen.FRAME * 2:])
    assert done.wait(2)
    listener.feed(speech)
    listener.feed(pause)
    assert not listener.burst
    assert events == [("armed", True), ("command", "pause corrections"), ("armed", False)]


def test_empty_or_expired_capture_disarms(monkeypatch):
    events = []
    listener = listen.Listener(None, lambda *args: events.append(args), deals=False, wake=False)
    listener.arm(-1)
    listener.feed(np.zeros(listen.FRAME, dtype=np.int16))
    assert events[-1] == ("armed", False)
    monkeypatch.setattr(listen.talk, "transcribe_array", lambda audio: "")
    listener.arm()
    listener._command([np.zeros(listen.FRAME)], True)
    assert events[-1] == ("armed", False)
    listener.stop()
    monkeypatch.setattr(listen.talk, "transcribe_array", lambda audio: "resume corrections")
    listener._command([np.zeros(listen.FRAME)], True)
    assert all(kind != "command" for kind, _ in events)


def test_continuous_noise_expires_push_to_talk():
    events = []
    listener = listen.Listener(None, lambda *args: events.append(args), deals=False, wake=False)
    listener.arm()
    listener.feed(np.full(26 * listen.RATE, 4096, dtype=np.int16))
    assert not listener.burst
    assert events == [("armed", True), ("armed", False)]
