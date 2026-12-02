"""Whole-document streamlining, without AI.

The idea comes from lexide (github.com/Ravs0/lexide), which sends a paper to Gemini to (1) split it into
sections, (2) check its style is consistent, (3) find redundant arguments repeated across sections and
(4) check the flow. Here each of those is a plain rule that runs in milliseconds on this PC:

1. Sections: headings and clauses are already recognised by engine.classify.
2. Consistency: one spelling convention for the whole document (organisation/organization,
   authorise/authorize, favour/favor …), chosen by what the document mostly uses, British when tied.
   This is fixed automatically.
3. Redundancy: sentences that appear twice, or nearly twice, anywhere in the document, and paragraphs
   pasted twice in a row. These are flagged for you to delete.
4. Flow and definitions: references to clauses that don't exist, headings with nothing under them, terms
   defined twice, and terms defined but never used.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------- 2. consistent spelling
_PAIRS_BASE = [("organis", "organiz"), ("authoris", "authoriz"), ("recognis", "recogniz"), ("utilis", "utiliz"),
               ("finalis", "finaliz"), ("realis", "realiz"), ("minimis", "minimiz"), ("maximis", "maximiz"),
               ("prioritis", "prioritiz"), ("summaris", "summariz"), ("characteris", "characteriz"),
               ("capitalis", "capitaliz"), ("amortis", "amortiz"), ("categoris", "categoriz"), ("analys", "analyz"),
               ("itemis", "itemiz"), ("standardis", "standardiz"), ("notaris", "notariz"), ("legalis", "legaliz"),
               ("emphasis", "emphasiz"), ("apologis", "apologiz"), ("customis", "customiz")]
_ENDS = ["e", "es", "ed", "ing", "ation", "ations", "er", "ers"]
_OUR = ["favour", "honour", "labour", "behaviour", "neighbour", "endeavour", "colour", "harbour", "rumour", "vigour"]
_WORD_PAIRS = [("centre", "center"), ("centres", "centers"), ("metre", "meter"), ("metres", "meters"),
               ("defence", "defense"), ("offence", "offense"), ("offences", "offenses"), ("cheque", "check"),
               ("cheques", "checks"), ("instalment", "installment"), ("instalments", "installments"),
               ("fulfil", "fulfill"), ("fulfilment", "fulfillment"), ("enrolment", "enrollment"),
               ("travelled", "traveled"), ("cancelled", "canceled"), ("cancelling", "canceling"),
               ("labelled", "labeled"), ("modelled", "modeled"), ("counsellor", "counselor"),
               ("catalogue", "catalog"), ("ageing", "aging"), ("wilful", "willful"), ("skilful", "skillful")]


def _variant_pairs():
    pairs = list(_WORD_PAIRS)
    for gb, us in _PAIRS_BASE:
        for e in _ENDS:
            pairs.append((gb + e, us + e))
    for w in _OUR:
        us = w[:-2] + "r"
        for e in ("", "s", "ed", "ing", "able", "ite", "ites", "ful", "er", "ers"):
            pairs.append((w + e, us + e))
    return [(b, a) for b, a in pairs if b not in ("analyses",)]  # "analyses" is also the plural of "analysis"


PAIRS = _variant_pairs()
# "check" is a common verb; only switch cheque <-> check in the British direction when "cheque" already appears.
_ONE_WAY = {"check", "checks"}


def _case(src, t):
    if src.isupper() and len(src) > 1:
        return t.upper()
    return t[:1].upper() + t[1:] if src[:1].isupper() else t


def unify_spelling(texts):
    """Make British/American spelling consistent across the document. Returns (texts, [(para, old, new)])."""
    blob = "\n".join(texts).lower()
    gb = us = 0
    present = []
    for b, a in PAIRS:
        nb = len(re.findall(r"\b" + b + r"\b", blob))
        na = 0 if a in _ONE_WAY else len(re.findall(r"\b" + a + r"\b", blob))
        if nb or na:
            present.append((b, a, nb, na))
            gb += nb
            us += na
    if not (gb and us):
        return texts, []  # already consistent (or nothing to compare)
    to_gb = gb >= us
    changes, out = [], list(texts)
    for b, a, nb, na in present:
        src, dst = (a, b) if to_gb else (b, a)
        if (na if to_gb else nb) == 0 or src in _ONE_WAY:
            continue
        rx = re.compile(r"\b" + src + r"\b", re.I)
        for i, t in enumerate(out):
            def rep(m, i=i, dst=dst):
                new = _case(m.group(0), dst)
                changes.append((i, m.group(0), new))
                return new
            out[i] = rx.sub(rep, t)
    return out, changes


# ---------------------------------------------------------------- 3. redundancy
def _sentences(t):
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+(?=[A-Z(“\"])", t) if s.strip()]


def _norm(s):
    return re.sub(r"[^a-z0-9 ]+", " ", s.lower()).split()


def _shingles(words, k=3):
    return {" ".join(words[i:i + k]) for i in range(max(1, len(words) - k + 1))}


def redundancy(texts, kinds):
    notes = []
    for i in range(1, len(texts)):
        if texts[i].strip() and texts[i].strip() == texts[i - 1].strip() and kinds[i] not in ("e", "sig"):
            notes.append(_note("dup-para", "Paragraph repeated", "The same paragraph appears twice in a row. Delete one.",
                               texts[i][:80]))
    seen = []  # (para, words, shingles, sentence)
    for i, t in enumerate(texts):
        if kinds[i] in ("t", "h", "e", "sig") or (i and t.strip() == texts[i - 1].strip()):
            continue  # a paragraph pasted twice in a row already has its own note
        for s in _sentences(t):
            w = _norm(s)
            if len(w) < 8:
                continue
            sh = _shingles(w)
            for j, w2, sh2, s2 in seen:
                if j == i and s == s2:
                    continue
                sim = len(sh & sh2) / len(sh | sh2)
                if sim >= 0.75:
                    same = "is repeated" if sim == 1 else "nearly repeats"
                    notes.append(_note("redundant", "Says the same thing twice",
                                       f"This sentence {same} one earlier in the document. Keep one, or cross-refer to it.",
                                       s[:120]))
                    break
            seen.append((i, w, sh, s))
    return notes


# ---------------------------------------------------------------- 4. flow and definitions
def flow(texts, kinds, nums):
    notes = []
    have = {n.rstrip(".") for n in nums if n}
    for i, t in enumerate(texts):
        for m in re.finditer(r"\b[Cc]lauses?\s+(\d{1,2}(?:\.\d{1,2})*)(?!\.\d)", t):
            ref = m.group(1)
            if have and ref not in have and ref.rstrip(".") not in have:
                notes.append(_note("xref", "Reference to a clause that isn’t there",
                                   f"Clause {ref} doesn’t exist in this document (the clauses run "
                                   f"{_span(nums)}). Check the number.", m.group(0)))
    for i, k in enumerate(kinds):
        if k != "h":
            continue
        nxt = next((j for j in range(i + 1, len(kinds)) if kinds[j] != "e"), None)
        if nxt is None or kinds[nxt] in ("h", "sig"):
            notes.append(_note("empty", "Heading with nothing under it",
                               "Add the clause text or remove the heading.", texts[i][:60]))
    return notes


def _span(nums):
    ns = [n.rstrip(".") for n in nums if n and re.match(r"\d", n)]
    return f"{ns[0]} to {ns[-1]}" if ns else "differently"


DEF_RE = re.compile(r"[“\"]([A-Z][A-Za-z0-9&\-]*(?:\s+[A-Z][A-Za-z0-9&\-]*){0,4})[”\"]")


def definitions(texts):
    notes = []
    blob = "\n".join(texts)
    defined = {}
    for i, t in enumerate(texts):
        for m in DEF_RE.finditer(t):
            defined.setdefault(m.group(1), []).append(i)
    for term, where in defined.items():
        if len(where) > 1:
            notes.append(_note("def-twice", "Term defined twice",
                               f"“{term}” is defined in {len(where)} places. Define it once and use it everywhere.", term))
        uses = len(re.findall(r"(?<![“\"])\b" + re.escape(term) + r"s?\b(?![”\"])", blob))
        if uses == 0 and len(term) > 2:
            notes.append(_note("def-unused", "Defined but never used",
                               f"“{term}” is defined but not used again. Use it, or drop the definition.", term))
    return notes


def _note(rule, title, detail, match):
    return dict(rule=rule, sev="check", title=title, detail=detail, match=match, fix=None)


def review(texts, kinds=None, nums=None):
    """All streamlining notes for a document (a list of paragraph texts)."""
    if kinds is None or nums is None:
        from .engine import classify
        kinds, nums = classify(texts, [None] * len(texts))
    return redundancy(texts, kinds) + flow(texts, kinds, nums) + definitions(texts)
