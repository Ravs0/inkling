"""Where Inkling may fix typing.

By default it works only in apps where people write contracts (Word, Outlook, Notepad, WordPad) and in
browser tabs showing Google Docs or Word for the web, so chats and personal email are left alone. "Fix
as I type in every app" in Settings lifts that. Browser pages that look like a sign-in are skipped,
and so are password boxes (checked in winio.password_focus). Pure Python, so it can be tested on its own.
"""
from __future__ import annotations

import re

DEFAULT_APPS = {"winword.exe", "outlook.exe", "olk.exe", "notepad.exe", "wordpad.exe"}
BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "arc.exe"}
# Browser tab titles that mean a document editor: "Lease – Google Docs", "Lease.docx - Microsoft Word Online", "Lease.docx | Word".
DOC_TITLES = re.compile(r"(google docs|word online|microsoft word|\bword$|\| word\b|- word\b|onlyoffice|zoho writer)", re.I)
SIGN_IN = re.compile(r"(sign[ -]?in|log[ -]?in|password|passcode|\botp\b|verification code|two[- ]step|2fa|captcha)", re.I)


def typing_allowed(exe: str, title: str, everywhere: bool, apps, excluded) -> bool:
    """Should Inkling fix typing in this window?"""
    exe = (exe or "").lower()
    title = title or ""
    if not exe or exe in excluded:
        return False
    if exe in apps:
        return True  # a desktop app you chose; its window title is a document name, so don't read meaning into it
    if SIGN_IN.search(title):
        return False  # a sign-in or verification page in a browser (or any other app)
    if everywhere:
        return True
    return exe in BROWSERS and bool(DOC_TITLES.search(title.strip()))
