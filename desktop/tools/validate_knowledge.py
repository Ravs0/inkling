"""Checks a lesson file before Inkling uses it.

    python tools/validate_knowledge.py inkling/knowledge/nda.json   (or no argument: every lesson)
Exit code 0 = good. Prints every problem found.
"""
import datetime as dt
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KDIR = os.path.join(ROOT, "inkling", "knowledge")
REQUIRED = {"slug": str, "name": str, "aliases": list, "learned_on": str, "what_it_is": str, "when_used": str,
            "governing_law": list, "essential_variables": list, "sides": dict, "pros_cons": dict, "red_flags": list,
            "required_clauses": list, "drafting_tips": list, "clean_example": str, "cases": list, "reading": list,
            "discussion_notes": list, "quiz": list, "sources": list}
MINIMUM = {"governing_law": 3, "essential_variables": 8, "red_flags": 3, "required_clauses": 3, "drafting_tips": 5,
           "cases": 2, "reading": 3, "quiz": 3, "sources": 3}


def check(path):
    errs = []
    try:
        L = json.load(open(path, encoding="utf-8"))
    except Exception as e:
        return [f"not valid JSON: {e}"]
    for k, t in REQUIRED.items():
        if not isinstance(L.get(k), t):
            errs.append(f"missing or wrong type: {k}")
    if errs:
        return errs
    if L["slug"] != os.path.splitext(os.path.basename(path))[0]:
        errs.append("slug must match the file name")
    try:
        dt.date.fromisoformat(L["learned_on"])
    except ValueError:
        errs.append("learned_on must be YYYY-MM-DD")
    for k, n in MINIMUM.items():
        if len(L[k]) < n:
            errs.append(f"{k}: needs at least {n}, has {len(L[k])}")
    if not L["sides"].get("parties") or len(L["sides"]["parties"]) < 2:
        errs.append("sides.parties needs both sides")
    clean = L["clean_example"]
    for kind in ("red_flags", "required_clauses"):
        ids = set()
        for r in L[kind]:
            for f in ("id", "title", "detail", "pattern", "example"):
                if not r.get(f):
                    errs.append(f"{kind}: an entry is missing '{f}'")
            if r.get("id") in ids:
                errs.append(f"{kind}: duplicate id {r.get('id')}")
            ids.add(r.get("id"))
            try:
                rx = re.compile(r.get("pattern", ""), re.I | re.S)
            except re.error as e:
                errs.append(f"{kind} {r.get('id')}: bad regex: {e}")
                continue
            if r.get("example") and not rx.search(r["example"]):
                errs.append(f"{kind} {r.get('id')}: pattern does not match its own example")
            if kind == "red_flags":
                if r.get("sev") not in ("risk", "check"):
                    errs.append(f"red flag {r.get('id')}: sev must be risk or check")
                if rx.search(clean):
                    errs.append(f"red flag {r.get('id')}: fires on the clean example (too broad)")
            elif not rx.search(clean):
                errs.append(f"required clause {r.get('id')}: not found in the clean example")
    for b in L["reading"]:
        for idea in b.get("key_ideas", []):
            if re.search(r"[\"“][^\"”]{90,}[\"”]", idea):
                errs.append(f"reading '{b.get('title')}': looks like a long quotation; use your own words")
    for d in L["discussion_notes"]:
        if not str(d.get("url", "")).startswith("http"):
            errs.append("discussion note without a URL")
    return errs


def main():
    paths = sys.argv[1:] or [p for p in glob.glob(os.path.join(KDIR, "*.json")) if not os.path.basename(p).startswith(("_", "curriculum"))]
    bad = 0
    for p in paths:
        errs = check(p)
        print(("OK   " if not errs else "FAIL ") + os.path.basename(p))
        for e in errs:
            print("   - " + e)
        bad += bool(errs)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
