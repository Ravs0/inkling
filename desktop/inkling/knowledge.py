"""Inkling's library: one lesson per contract type (inkling/knowledge/<slug>.json), learned one a day.

A lesson holds what an expert knows about that kind of contract: the law, the variables to look for, what
each side wants, red flags, the clauses it must have, cases, the best books (in Inkling's own words) and
what practitioners are discussing. Inkling uses it when it chats, drafts, redrafts, reviews and checks a
document. Lessons are re-read automatically when a file changes, so no restart is needed.
"""
from __future__ import annotations

import datetime as dt
import glob
import json
import logging
import os
import re

log = logging.getLogger("inkling")
DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge")
_cache = {"key": None, "lessons": []}


def lessons() -> list:
    files = sorted(glob.glob(os.path.join(DIR, "*.json")))
    files = [f for f in files if not os.path.basename(f).startswith("_") and os.path.basename(f) != "curriculum.json"]
    key = tuple((f, os.path.getmtime(f)) for f in files)
    if key != _cache["key"]:
        out = []
        for f in files:
            try:
                with open(f, encoding="utf-8") as fh:
                    L = json.load(fh)
                for r in L.get("red_flags", []) + L.get("required_clauses", []):
                    r["_re"] = re.compile(r["pattern"], re.I | re.S)
                L["_alias_re"] = [re.compile(r"\b" + re.escape(a) + r"(?:s|es)?\b", re.I) for a in [L["name"]] + L.get("aliases", [])]
                out.append(L)
            except Exception as e:
                log.info("lesson %s could not be read: %s", os.path.basename(f), e.__class__.__name__)
        _cache.update(key=key, lessons=out)
    return _cache["lessons"]


def names() -> list:
    return [L["name"] for L in lessons()]


def newest():
    ls = lessons()
    return max(ls, key=lambda L: L.get("learned_on", "")) if ls else None


def detect(text: str, strict=False):
    """Which studied contract type this text is (by its title and opening), or None."""
    head = (text or "")[:1500]
    title = next((ln.strip() for ln in head.splitlines() if ln.strip()), "")
    best, best_score = None, 0
    for L in lessons():
        score = 0
        for rx in L["_alias_re"]:
            if rx.search(title):
                score += 5
            score += min(3, len(rx.findall(head)))
        if score > best_score:
            best, best_score = L, score
    return best if best_score >= (5 if strict else 2) else None


def mentioned(text: str):
    """A studied contract type the user mentions in conversation."""
    for L in lessons():
        if any(rx.search(text or "") for rx in L["_alias_re"]):
            return L
    return None


def brief(L, full=False) -> str:
    """Expert notes on one contract type, compact enough for a prompt."""
    if not L:
        return ""
    lines = [f"EXPERT NOTES: {L['name']} (studied {L.get('learned_on', '')})", L.get("what_it_is", "")]
    if L.get("governing_law"):
        lines.append("Law: " + "; ".join(f"{g['law']}: {g['point']}" for g in L["governing_law"][:10]))
    if L.get("essential_variables"):
        lines.append("Variables to check: " + "; ".join(f"{v['item']} ({v['why']})" for v in L["essential_variables"][:20]))
    pc = L.get("sides") or {}
    for side in pc.get("parties", [])[:2]:
        lines.append(f"{side['name']} wants: " + "; ".join(side.get("wants", [])[:8]))
    if L.get("red_flags"):
        lines.append("Red flags: " + "; ".join(f"{r['title']} – {r['detail']}" for r in L["red_flags"][:10]))
    if L.get("drafting_tips"):
        lines.append("Drafting: " + "; ".join(L["drafting_tips"][:10]))
    if L.get("cases"):
        lines.append("Cases: " + "; ".join(f"{c['name']} ({c.get('citation', '')}): {c['point']}" for c in L["cases"][:8]))
    if full:
        if L.get("pros_cons"):
            lines.append("Pros: " + "; ".join(L["pros_cons"].get("pros", [])) + ". Cons: " + "; ".join(L["pros_cons"].get("cons", [])))
        if L.get("reading"):
            lines.append("Reading: " + "; ".join(f"{b['title']} by {b['author']}: {'; '.join(b.get('key_ideas', [])[:3])}" for b in L["reading"][:5]))
        if L.get("discussion_notes"):
            lines.append("Practitioners say: " + "; ".join(d["insight"] for d in L["discussion_notes"][:5]))
    return "\n".join(x for x in lines if x)


def brief_for(text: str, full=False) -> str:
    return brief(detect(text), full)


def check(text: str) -> list:
    """Type-specific legal checks, in the same shape as the engine's flags."""
    L = detect(text, strict=True)
    if not L:
        return []
    out = []
    for r in L.get("red_flags", []):
        m = r["_re"].search(text)
        if m:
            out.append(dict(rule="k-" + r["id"], sev=r.get("sev", "check"), title=r["title"], detail=f"{r['detail']} ({r.get('law', L['name'])})",
                            match=m.group(0)[:200], fix=None))
    for c in L.get("required_clauses", []):
        if not c["_re"].search(text):
            out.append(dict(rule="k-missing-" + c["id"], sev="check", title=f"Missing: {c['title']}", detail=c["detail"], match="", fix=None))
    return out


def curriculum() -> list:
    try:
        with open(os.path.join(DIR, "curriculum.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def learned_today():
    L = newest()
    return L if L and L.get("learned_on") == dt.date.today().isoformat() else None
