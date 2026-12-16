"""Fast checks for the parts of Inkling that don't need Windows: the correction engine and where it applies.

Run from the desktop folder:  py -3.12 -m pytest tests
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from inkling.engine import Engine  # noqa: E402
from inkling.scope import DEFAULT_APPS, typing_allowed  # noqa: E402


def fixed(text, line_start=True):
    return Engine().fix_typed(text, line_start, True)[0]


@pytest.mark.parametrize("typed, want", [
    ("The client will pay Rs 50000 within 30 days. ",
     "The client shall pay INR 50,000 (Indian Rupees Fifty Thousand only) within thirty (30) days. "),
    ("The lease is null and void. ", "The lease is void. "),
    ("Rent is due prior to the 5th. ", "Rent is due before the 5th. "),
    ("Signed on 03/04/2026 ", "Signed on 3 April 2026 "),
])
def test_drafting_fixes(typed, want):
    assert fixed(typed) == want


def test_questions_keep_will():
    assert fixed("Will you sign it? ") == "Will you sign it? "


def test_ignored_fix_is_not_made_again():
    e = Engine()
    new, fixes = e.fix_typed("The lease is null and void. ", True, True)
    assert fixes
    for f in fixes:
        e.ignore.add(f.key)
    assert e.fix_typed("The lease is null and void. ", True, True)[0] == "The lease is null and void. "


@pytest.mark.parametrize("text, rule", [
    ("The Employee shall not join any competitor for two years after termination of this Agreement.", "s27"),
    ("The Tenant shall pay a penalty of INR 10,000.", "penalty"),
    ("The arbitrator shall be appointed solely by Lender.", "unarb"),
])
def test_legal_flags(text, rule):
    assert rule in {f["rule"] for f in Engine().check(text)}


# ------------------------------------------------------------------ where typing fixes apply
def allowed(exe, title, everywhere=False, excluded=()):
    return typing_allowed(exe, title, everywhere, DEFAULT_APPS, set(excluded))


def test_document_apps_are_fixed():
    assert allowed("WINWORD.EXE", "Payment terms.docx - Word")  # a document title is never mistaken for a sign-in page
    assert allowed("notepad.exe", "*Untitled - Notepad")


def test_browser_only_in_document_editors():
    assert allowed("chrome.exe", "Lease deed - Google Docs")
    assert allowed("msedge.exe", "NDA.docx - Microsoft Word Online")
    assert not allowed("chrome.exe", "WhatsApp")
    assert not allowed("msedge.exe", "Inbox (3) - me@example.com - Gmail")


def test_chat_apps_off_by_default_on_when_everywhere():
    assert not allowed("slack.exe", "general - Slack")
    assert allowed("slack.exe", "general - Slack", everywhere=True)


def test_sign_in_pages_and_excluded_apps_never():
    assert not allowed("chrome.exe", "Sign in - Google Accounts", everywhere=True)
    assert not allowed("chrome.exe", "Enter verification code", everywhere=True)
    assert not allowed("keepass.exe", "Database", everywhere=True, excluded={"keepass.exe"})
    assert not allowed("", "anything", everywhere=True)


@pytest.mark.parametrize("source, expected", [
    ("31/02/2026", "31/02/2026"), ("29/02/1900", "29/02/1900"),
    ("29/02/2000", "29 February 2000"), ("31 Apr 2026", "31 Apr 2026"),
    ("February 29, 2025", "February 29, 2025"), ("29 Feb 2024", "29 February 2024"),
])
def test_calendar_dates(source, expected):
    assert fixed(f"Signed on {source} ") == f"Signed on {expected} "
