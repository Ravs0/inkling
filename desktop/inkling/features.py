"""Which optional parts this copy of Inkling has.

The standard installer leaves out voice (speech recognition with faster-whisper, the microphone) and the webcam
check-in, which together would roughly double the download. These functions say whether a part is present without
importing it, so start-up stays fast and the app can hide what it can't do.
"""
from __future__ import annotations

import functools
import importlib.util
import sys


def _has(*modules: str) -> bool:
    for m in modules:
        try:
            if importlib.util.find_spec(m) is None:
                return False
        except (ImportError, ValueError):
            return False
    return True


@functools.lru_cache(maxsize=None)
def voice() -> bool:
    """Speech recognition and the microphone: listening for deals, recording negotiations, talking to Inkling."""
    return _has("faster_whisper", "sounddevice")


@functools.lru_cache(maxsize=None)
def webcam() -> bool:
    """The once-a-day mood check-in through the webcam."""
    return _has("cv2")


def installed() -> bool:
    """True in the installed app (Inkling.exe), False when running from source."""
    return bool(getattr(sys, "frozen", False))


VOICE_MISSING = ("Voice features (listening for deals, recording a negotiation, talking to Inkling aloud) and the webcam "
                 "check-in aren’t part of this version. You can still draft a contract from a transcript file in Deals.")
TRANSCRIPT_FILTER = "Transcript (*.txt *.vtt *.srt *.docx)"
AUDIO_FILTER = "Audio or transcript (*.wav *.mp3 *.m4a *.mp4 *.ogg *.flac *.webm *.txt *.vtt *.srt *.docx)"
AUDIO_EXT = (".wav", ".mp3", ".m4a", ".mp4", ".ogg", ".flac", ".webm")
