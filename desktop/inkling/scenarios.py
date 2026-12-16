"""Clause interaction checks: scenarios the drafter probably did not intend.

Each check below reads the time limits a contract sets (when payment is due, when the supplier may
suspend, how long a breach has to be cured, how long a lock-in lasts, how much notice ends the deal),
turns every clause into a rule over a timeline, and then searches day by day for a situation the
clauses allow together but nobody would have agreed to on purpose. The search is exhaustive over the
days that matter, so when it reports a scenario it is a real one under the clauses as read, and the
note shows the day on which it happens.

The idea comes from formal-methods work on statutes (Lexifina, "Detecting novel tax loopholes using
formal methods", December 2026): write each provision as a rule, run one situation through all of
them, and flag any case where the rules disagree with what they were meant to do. Here the "loophole"
is a compliant party who can still be sanctioned, or a promise that can be walked away from.

Pure Python, no solver or other dependency, so it runs in the Windows companion and the cloud editor.
It reads the text as written: a period it cannot parse is left out, so it misses more than it invents.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
WORDS.update({"thirty": 30, "forty": 40, "forty-five": 45, "fifty": 50, "sixty": 60, "seventy": 70,
              "eighty": 80, "ninety": 90, "a": 1, "an": 1})
UNIT_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}

# "thirty (30) days", "30 days", "fifteen days", "one (1) month’s", "11 (eleven) months", "a year"
_NUM = r"(?:\((\d{1,4})\)|(\d{1,4})(?:\s*\([a-z -]+\))?|(" + "|".join(sorted(WORDS, key=len, reverse=True)) + r"))"
PERIOD = re.compile(r"(?:[a-z-]+\s+)?" + _NUM + r"\s*(?:\([a-z -]+\)\s*)?(?:calendar\s+|clear\s+)?(day|week|month|year)s?(?:[’']s?)?\b",
                    re.I)
BUSINESS = re.compile(r"\b(business|working)\s+days?\b", re.I)


def _periods(sentence: str):
    """Every period in a sentence, as (days, start, end). Business days are counted as calendar days x 7/5."""
    out = []
    for m in PERIOD.finditer(sentence):
        n = m.group(1) or m.group(2)
        if n is None:
            w = (m.group(3) or "").lower()
            if w not in WORDS:
                continue
            n = WORDS[w]
        unit = m.group(4).lower()
        days = int(n) * UNIT_DAYS[unit]
        label = f"{int(n)} {unit}{'' if int(n) == 1 else 's'}"
        if BUSINESS.search(sentence[m.start():m.end() + 12]):
            days = -(-days * 7 // 5)
            label = f"{int(n)} business day{'' if int(n) == 1 else 's'}"
        out.append((days, m.start(), m.end(), label))
    return out


def _period_near(sentence: str, after: str | None = None, before: str | None = None):
    """The period that sits next to a phrase: the first one after `after`, or the last one before `before`.
    Returns (days, label) or None."""
    ps = _periods(sentence)
    if not ps:
        return None
    if after:
        m = re.search(after, sentence, re.I)
        if m:
            cand = [p for p in ps if p[1] >= m.start()]
            if cand:
                return cand[0][0], cand[0][3]
    if before:
        m = re.search(before, sentence, re.I)
        if m:
            cand = [p for p in ps if p[2] <= m.end() + 1]
            if cand:
                return cand[-1][0], cand[-1][3]
    return ps[0][0], ps[0][3]


@dataclass
class Provision:
    kind: str          # pay, suspend, terminate_nonpay, interest, cure, lockin, exit
    days: int          # the period, counted in days
    anchor: str        # "invoice" (counted from the invoice date) or "due" (from the payment due date) or ""
    where: str         # "clause 4.2" or a short quote
    text: str
    label: str = ""    # the period as written, e.g. "12 months"
    subject_to_lockin: bool = False


LEAD_NUM = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2})+|\d{1,2})[.)]?\s+(?=\S)")
INVOICE = r"invoice|bill\b|demand"
NONPAY = r"fail\w*\s+to\s+pay|non-?payment|unpaid|not\s+(?:been\s+)?paid|remains?\s+(?:unpaid|outstanding)|overdue|default\w*\s+in\s+(?:the\s+)?payment"
DUE = r"(?:after|from|beyond|past)\s+the\s+(?:due\s+date|date\s+(?:on\s+which\s+)?(?:it|payment)\s+(?:is|was|falls)\s+due)|when\s+due|on\s+the\s+due\s+date"
REFERS_TO_LOCKIN = r"lock-?in|minimum\s+(?:term|period)|after\s+the\s+(?:expiry|end|expiration)\s+of\s+(?:the\s+)?(?:first|initial)|subject\s+to\s+clause"


def _anchor(s: str) -> str:
    if re.search(DUE, s, re.I):
        return "due"
    if re.search(INVOICE, s, re.I):
        return "invoice"
    return ""


def extract(texts, nums=None):
    """Read the time limits out of a document (a list of paragraphs). Returns [Provision]."""
    nums = nums or [""] * len(texts)
    found = []
    for t, n in zip(texts, nums):
        t = t or ""
        m = LEAD_NUM.match(t)
        if m:  # a typed clause number such as "4.2" or "8.1." at the start of the paragraph
            n, t = m.group(1), t[m.end():]
        for s in re.split(r"(?<=[.;])\s+(?=[A-Z(“\"])", t):
            s = s.strip()
            if not s or not _periods(s):
                continue
            where = f"clause {n.rstrip('.')}" if n and re.match(r"\d", n) else "“" + (s if len(s) <= 70 else s[:67] + "…") + "”"
            low = s.lower()

            def add(kind, found_period, anchor="", **kw):
                if found_period and found_period[0] > 0:
                    found.append(Provision(kind, found_period[0], anchor, where, s, found_period[1], **kw))

            is_term = re.search(r"\bterminat", low)
            if re.search(r"\binterest\b", low) and re.search(NONPAY + r"|late|delay", low):
                if not re.search(DUE, s, re.I) and re.search(INVOICE, s, re.I):
                    add("interest", _period_near(s, before=INVOICE), "invoice")
                continue
            if re.search(r"\bsuspend", low) and re.search(NONPAY, low):
                add("suspend", _period_near(s, after=NONPAY), _anchor(s))
                continue
            if is_term and re.search(NONPAY, low):
                add("terminate_nonpay", _period_near(s, before=r"notice"), _anchor(s) or "due")
                continue
            if re.search(r"\b(?:cure[ds]?|remed(?:y|ied|ies))\b", low) and is_term:
                add("cure", _period_near(s, after=r"cure|remed"))
                continue
            if re.search(r"lock-?in|minimum\s+(?:term|period)", low):
                add("lockin", _period_near(s, after=r"lock-?in|minimum"))
                continue
            if is_term and re.search(r"notice", low) and not re.search(r"breach|default|insolven|cure|remed", low):
                add("exit", _period_near(s, before=r"notice"), "",
                    subject_to_lockin=bool(re.search(REFERS_TO_LOCKIN, s, re.I)))
                continue
            if re.search(r"\bpa(?:y|id|yable|yment)\b", low) and re.search(r"\bwithin\b", low) and re.search(INVOICE, low):
                add("pay", _period_near(s, after=r"within"), "invoice")
    return found


# ---------------------------------------------------------------- the search
HORIZON = 800  # days searched; longer than any period these checks compare


def _day_due(pay: Provision) -> int:
    return pay.days


def _trigger_day(p: Provision, due: int) -> int:
    """The day (from the invoice) on which a sanction first becomes available."""
    return p.days + (due if p.anchor == "due" else 0)


def _first(days, test):
    return next((d for d in days if test(d)), None)


def _paid_on_time_but_sanctioned(pay, sanction, verb):
    """Search: is there a payment day that keeps the payer within the payment clause, yet comes after the
    day on which the sanction becomes available?"""
    due = _day_due(pay)
    start = _trigger_day(sanction, due)
    day = _first(range(HORIZON), lambda d: d <= due and d > start)
    if day is None:
        return None
    return _note(f"scenario-{sanction.kind}", "risk", f"Paying on time can still lead to {verb}",
                 f"{_up(pay.where)} allows {pay.label} from the invoice to pay, but {sanction.where} allows "
                 f"{verb} once an invoice is unpaid {sanction.label} after the invoice. A party that pays on "
                 f"day {day} has paid on time and can still face {verb}. Start that count "
                 f"from the due date instead.", sanction.text)


def _interest_before_due(pay, interest):
    due = _day_due(pay)
    day = _first(range(HORIZON), lambda d: interest.days < d <= due)
    if day is None:
        return None
    return _note("scenario-interest", "check", "Interest can run on an invoice that isn’t late yet",
                 f"{_up(pay.where)} allows {pay.label} to pay, but {interest.where} charges interest after "
                 f"{interest.label} from the invoice. A payment on day {day} is on time and still carries "
                 f"interest. Charge interest from the due date.", interest.text)


def _terminated_inside_cure(pay, term, cure):
    """Search: after a missed payment, can the contract end before the general cure period runs out, though the
    payer pays within that period?"""
    due = _day_due(pay) if pay else 0
    notice_day = due + 1
    ends = notice_day + term.days
    day = _first(range(notice_day, HORIZON), lambda d: ends < d <= notice_day + cure.days)
    if day is None:
        return None
    return _note("scenario-cure", "check", "Non-payment ends the contract before the cure period",
                 f"{_up(cure.where)} gives {cure.label} to cure a breach after notice, but {term.where} "
                 f"lets the contract end {term.label} after notice for non-payment. If notice is served on "
                 f"day {notice_day} after the invoice, the contract can end on day {ends} although the payer "
                 f"pays on day {day}, inside the cure period. Say which period applies to non-payment.",
                 term.text)


def _exit_inside_lockin(lock, exit_):
    day = _first(range(1, HORIZON), lambda d: d + exit_.days < lock.days)
    if day is None:
        return None
    return _note("scenario-lockin", "risk", "The notice exit undoes the lock-in",
                 f"{_up(lock.where)} sets a lock-in or minimum term of {lock.label}, but {exit_.where} "
                 f"lets a party end the agreement on {_poss(exit_.label)} notice without saying it waits for the "
                 f"lock-in to end. Notice given on day {day} ends the agreement on day {day + exit_.days}, inside "
                 f"the lock-in. If both are meant, say the notice exit applies only after the lock-in, or state "
                 f"what a party pays for leaving early.", exit_.text)


def _poss(label):
    return label + ("’" if label.endswith("s") else "’s")


def _up(s):
    return s[:1].upper() + s[1:]


def _note(rule, sev, title, detail, match):
    return dict(rule=rule, sev=sev, title=title, detail=detail, match=match[:160], fix=None)


def review(texts, kinds=None, nums=None):
    """Scenario notes for a document (a list of paragraph texts)."""
    if nums is None:
        from .engine import classify
        kinds, nums = classify(texts, [None] * len(texts))
    ps = extract(texts, nums)
    by = {}
    for p in ps:
        by.setdefault(p.kind, []).append(p)
    notes = []
    pay = (by.get("pay") or [None])[0]
    if pay:
        for s in by.get("suspend", []):
            n = _paid_on_time_but_sanctioned(pay, s, "suspension")
            if n:
                notes.append(n)
        for s in by.get("terminate_nonpay", []):
            if s.anchor == "invoice":
                n = _paid_on_time_but_sanctioned(pay, s, "termination")
                if n:
                    notes.append(n)
        for i in by.get("interest", []):
            n = _interest_before_due(pay, i)
            if n:
                notes.append(n)
    for c in by.get("cure", []):
        for t in by.get("terminate_nonpay", []):
            n = _terminated_inside_cure(pay, t, c)
            if n:
                notes.append(n)
    for lock in by.get("lockin", []):
        for e in by.get("exit", []):
            if not e.subject_to_lockin:
                n = _exit_inside_lockin(lock, e)
                if n:
                    notes.append(n)
    return notes
