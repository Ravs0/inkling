"""Case studies: realistic contract mistakes, typed the way a person types, checked against what Inkling should produce.

Each case is run twice:
  1. Typing anywhere: the same step-by-step correction Inkling does in any app, word by word.
  2. Word: typed one character at a time into a private, hidden Word document (never your open Word),
     with Inkling's checks firing at random moments, then closed without saving.
Results go to ../case-studies.md.

Run:  python tools/case_studies.py          (both)
      python tools/case_studies.py --quick  (skip Word)
"""
import os
import random
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from inkling.engine import Engine  # noqa: E402

BOUND = set(" .,;:!?)]”’\"'")
PRE = 'This Agreement is made at Mumbai between Brightline Analytics Private Limited (the "Client") and Meera Iyer (the "Consultant").'
CASES = [
    dict(name="Service fees", tests="“shall”, Indian money format, numbers in words, spelling, defined terms",
         setup=[PRE], text="the client will pay Rs 1,50,000/- within 30 days of reciept of a valid invoice.",
         expect=["The Client shall pay", "INR 1,50,000 (Indian Rupees One Lakh Fifty Thousand only)", "thirty (30) days", "receipt"], flags=[]),
    dict(name="Lease rent and deposit", tests="money in lakh, day-first dates, months in words",
         setup=[], text="the tenant must pay monthly rent of Rs 25000 on or before 05/06/2026 and a security deposit of Rs 2 lakh for a period of 36 months.",
         expect=["The tenant shall pay", "INR 25,000 (Indian Rupees Twenty-Five Thousand only)", "5 June 2026", "INR 2,00,000 (Indian Rupees Two Lakh only)", "thirty-six (36) months"], flags=[]),
    dict(name="Loan interest", tests="US dollars in words, percentages, doublets, high-interest warning",
         setup=[], text="the borrower will repay the loan of $50,000 with interest at 36% per annum, and any and all disputes go to the courts at Delhi.",
         expect=["The borrower shall repay", "USD 50,000 (US Dollars Fifty Thousand only)", "thirty-six per cent (36%) per annum", "all disputes"], flags=["interest"]),
    dict(name="Confidentiality", tests="doublets “each and every” and “null and void”, years in words",
         setup=[], text="the recipient will not disclose confidential information each and every time for 2 years, and this obligation is null and void if the information becomes public.",
         expect=["The recipient shall not disclose", "each time", "two (2) years", "is void"], flags=[]),
    dict(name="Employee non-compete", tests="warning: restraint after the contract ends is void (s.27)",
         setup=[], text="the employee shall not work for any competitor for 1 year after termination of employment.",
         expect=["one (1) year"], flags=["s27"]),
    dict(name="Delay penalty", tests="warning: penalty clauses (s.74), money format",
         setup=[], text="if the supplier delays delivery, a penalty of Rs 10000 per day shall apply.",
         expect=["INR 10,000 (Indian Rupees Ten Thousand only)"], flags=["penalty"]),
    dict(name="One-sided arbitrator", tests="warning: one party can't appoint the sole arbitrator",
         setup=[], text="any dispute shall be referred to a sole arbitrator appointed by the Company.",
         expect=["Any dispute shall be referred"], flags=["unarb"]),
    dict(name="Plain English and typos", tests="prior to → before, misspellings, repeated words",
         setup=[], text="prior to the commencment date, the vendor shall procede in accordance with the agreemnet and the the purchase order.",
         expect=["Before the commencement date", "proceed", "agreement and the purchase order"], flags=[]),
    dict(name="Notice and dates", tests="days’ notice, with effect from → from, day-first dates",
         setup=[], text="either party may terminate by giving 3 months written notice with effect from 15/08/2026.",
         expect=["three (3) months’ written notice", "from 15 August 2026"], flags=[]),
    dict(name="Minor and court bar", tests="warnings: a minor can’t contract (s.11); barring courts is void (s.28)",
         setup=[], text="the seller, aged 16 years, waives the right to approach any court for any claim.",
         expect=["The seller"], flags=["minor", "ouster"]),
    dict(name="Licence royalty", tests="defined terms learned from the opening paragraph, percentages",
         setup=['This Licence Agreement is made between Sitara Media LLP (the "Licensor") and Northwind Books (the "Licensee").'],
         text="the licensee will pay the licensor a royalty of 5% of net sales.",
         expect=["The Licensee shall pay the Licensor", "five per cent (5%)"], flags=[]),
    dict(name="Vague distribution duty", tests="warnings: “best efforts” and “and/or”",
         setup=[], text="the distributor shall use best efforts to promote and/or sell the products.",
         expect=["The distributor shall use"], flags=["best", "andor"]),
]


def type_anywhere(case):
    """Word-by-word correction, as Inkling does while you type in any app."""
    e = Engine()
    for p in case["setup"]:
        e.learn_terms(p)
    buf, flags = "", set()
    for ch in case["text"] + " ":
        buf += ch
        if ch in BOUND:
            buf, _ = e.fix_typed(buf, True, typing=True)
            for f in e.check(buf):
                flags.add(f["rule"])
    return buf.strip(), flags


def type_in_word(word, case):
    from inkling.word_live import WordLive
    doc = word.Documents.Add()
    flags = set()
    live = WordLive(Engine(), threading.Lock(), on_fix=lambda f: None,
                    on_flags=lambda fl: flags.update(x["rule"] for x in fl), word=word)
    sel = word.Selection
    rnd = random.Random(len(case["text"]))
    settle = lambda: (live.check(), live.check())  # a pause: Inkling edits only once you stop typing for a moment
    try:
        for p in case["setup"]:
            sel.TypeText(p)
            sel.TypeParagraph()
            settle()
            live.format_document()
        for ch in case["text"] + " ":
            sel.TypeText(ch)
            if rnd.random() < 0.25:
                live.check()  # mid-typing: must not edit
            if ch in ".,":
                settle()
        settle()
        sel.TypeParagraph()
        settle()
        live.format_document()
        paras = [doc.Paragraphs(i).Range.Text.rstrip("\r") for i in range(1, doc.Paragraphs.Count + 1)]
        body = next((t for t in reversed(paras) if t.strip()), "")
        return body.split("\t", 1)[-1].strip(), flags
    finally:
        doc.Close(SaveChanges=0)


def judge(out, flags, case):
    missing = [x for x in case["expect"] if x not in out]
    missing_flags = [f for f in case["flags"] if f not in flags]
    return not missing and not missing_flags, missing, missing_flags


def main():
    quick = "--quick" in sys.argv
    word = None
    if not quick:
        import pythoncom
        import win32com.client as wc
        pythoncom.CoInitialize()
        word = wc.DispatchEx("Word.Application")  # a private instance; your open Word is never touched
        word.Visible = False
        word.DisplayAlerts = 0
    rows, details, passed = [], [], [0, 0]
    try:
        for i, c in enumerate(CASES, 1):
            a_out, a_flags = type_anywhere(c)
            a_ok, a_miss, a_mf = judge(a_out, a_flags, c)
            passed[0] += a_ok
            if word is not None:
                w_out, w_flags = type_in_word(word, c)
                w_ok, w_miss, w_mf = judge(w_out, w_flags, c)
                passed[1] += w_ok
            else:
                w_out, w_ok, w_miss, w_mf = "", None, [], []
            mark = lambda ok: "—" if ok is None else ("PASS" if ok else "FAIL")
            rows.append(f"| {i} | {c['name']} | {c['tests']} | {mark(a_ok)} | {mark(w_ok)} |")
            d = [f"### {i}. {c['name']}", "", f"**Typed:** {c['text']}", "", f"**Inkling, any app:** {a_out}"]
            if w_out:
                d += ["", f"**Inkling in Word:** {w_out}"]
            want = ", ".join(c["flags"]) or "none"
            d += ["", f"**Warnings expected:** {want} · **raised:** {', '.join(sorted(a_flags)) or 'none'}"]
            for label, miss, mf in (("any app", a_miss, a_mf), ("Word", w_miss, w_mf)):
                if miss or mf:
                    d += ["", f"**Missing ({label}):** {'; '.join(miss + ['warning ' + f for f in mf])}"]
            details.append("\n".join(d))
            print(f"{i:2}. {c['name']:<26} any app: {mark(a_ok):4}  Word: {mark(w_ok)}")
    finally:
        if word is not None:
            word.Quit(SaveChanges=0)
    n = len(CASES)
    head = [f"# Inkling case studies", "", f"Run {time.strftime('%d %B %Y, %H:%M')}. "
            f"Any app: {passed[0]}/{n} passed." + ("" if quick else f" Word: {passed[1]}/{n} passed."), "",
            "| # | Case | What it tests | Any app | Word |", "|---|---|---|---|---|"]
    with open(os.path.join(ROOT, "case-studies.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(head + rows) + "\n\n" + "\n\n".join(details) + "\n")
    print(f"\nAny app: {passed[0]}/{n}" + ("" if quick else f"   Word: {passed[1]}/{n}"))


if __name__ == "__main__":
    main()
