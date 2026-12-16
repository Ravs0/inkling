"""Inkling's settings (config.json in %APPDATA%\\Inkling). No Qt and no Windows calls, so the self-test can use it."""
from __future__ import annotations

import json
import os

from . import features
from .engine import GROUPS
from .scope import DEFAULT_APPS

DATA = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Inkling")
DEFAULT_EXCLUDED = {"code.exe", "devenv.exe", "windowsterminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
                    "conhost.exe", "idea64.exe", "pycharm64.exe", "keepass.exe", "keepassxc.exe", "1password.exe",
                    "bitwarden.exe", "mstsc.exe"}
KEYS = ("paused", "roam", "notes", "ink", "startup", "pos", "legal", "me", "them", "listen", "name", "memory", "speak", "face",
        "last_checkin", "everywhere", "licence", "welcomed")


class Config:
    path = os.path.join(DATA, "config.json")

    def __init__(self):
        # Defaults for someone who has just installed Inkling: typing fixes on, in document apps only; nothing leaves
        # the computer (legal redrafting, microphone and webcam are opt-in); no talking out loud in the office.
        self.groups = {g: True for g in GROUPS}
        self.ignore: list = []
        self.excluded = set(DEFAULT_EXCLUDED)
        self.apps = set(DEFAULT_APPS)  # fix typing only in these (plus Google Docs / Word tabs in a browser)...
        self.everywhere = False  # ...unless this is on
        self.paused = False
        self.roam = True
        self.notes = True
        self.legal = False  # opt-in: sends finished Word paragraphs to the AI service
        self.me = ""
        self.them = ""
        self.listen = False  # opt-in: microphone
        self.name = ""
        self.memory: list = []
        self.speak = False  # opt-in: replies read aloud
        self.face = False  # opt-in: webcam
        self.licence = ""  # licence key for the Inkling AI service
        self.last_checkin = ""
        self.ink = "iron"
        self.startup = True
        self.pos = None
        self.welcomed = False  # the first-run welcome has been shown

    @classmethod
    def load(cls):
        c = cls()
        try:
            with open(cls.path, encoding="utf-8") as f:
                d = json.load(f)
            c.groups.update(d.get("groups", {}))
            c.ignore = d.get("ignore", [])
            c.excluded = set(d.get("excluded", sorted(DEFAULT_EXCLUDED)))
            c.apps = set(d.get("apps", sorted(DEFAULT_APPS)))
            if "speak" not in d:
                c.speak = True  # settings saved before Dec 2026 had replies read aloud; keep what they had
            if "welcomed" not in d:
                c.welcomed = bool(d.get("licence"))  # existing users who already set Inkling up skip the welcome
            for k in KEYS:
                if k in d:
                    setattr(c, k, d[k])
            if not d.get("autostart_v2"):
                c.startup = True  # 21 Nov 2026: you asked for Inkling to start by itself; on unless you switch it off
            if not d.get("privacy_v1"):
                # Dec 2026: the microphone, webcam and sending paragraphs to Claude became opt-in, and typing fixes
                # moved to document apps only. Older settings files saved the old defaults, so reset them once.
                c.legal = c.listen = c.face = c.everywhere = False
        except (OSError, ValueError):
            pass
        if not features.voice():
            c.listen = False
        if not features.webcam():
            c.face = False
        return c

    def save(self, engine=None):
        if engine is not None:
            self.groups = dict(engine.on)
            self.ignore = sorted(engine.ignore)
        d = {k: getattr(self, k) for k in ("groups", "ignore") + KEYS}
        d["excluded"] = sorted(self.excluded)
        d["apps"] = sorted(self.apps)
        d["autostart_v2"] = True
        d["privacy_v1"] = True
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)
