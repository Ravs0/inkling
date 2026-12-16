"""Proofread and format a whole contract, offline: no Word, no AI, no tokens.

    py -3.12 tools/tidy_document.py "Lease.docx"            → "Lease (Inkling).docx" + "Lease (Inkling report).md"
    py -3.12 tools/tidy_document.py notes.txt --out x.docx

Runs the same engine as Ctrl+Alt+F: spelling (offline dictionary), grammar rules, drafting fixes (shall,
words and figures, INR amounts, dates, defined terms), document-wide streamlining (one spelling convention;
repeated sentences, missing clause references, empty headings and unused definitions flagged), then lays
the document out: Times New Roman 12, justified, centred bold title, numbered bold headings, clauses
1.1 and (a) with hanging indents, defined terms in bold. Tables are left exactly as they are. Formatting
inside a paragraph you didn't need to change (italics, underlining) is kept.
"""
from __future__ import annotations

import argparse
import copy
import difflib
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from docx import Document  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Pt  # noqa: E402

from inkling.engine import Engine  # noqa: E402
from inkling.word_format import LAYOUT  # noqa: E402

ALIGN = {0: WD_ALIGN_PARAGRAPH.LEFT, 1: WD_ALIGN_PARAGRAPH.CENTER, 3: WD_ALIGN_PARAGRAPH.JUSTIFY}
TERM = re.compile(r"“[A-Z][^“”]{0,60}”")


def _font(run, size, bold=None, caps=None):
    f = run.font
    f.name = "Times New Roman"
    rpr = run._r.get_or_add_rPr()
    rpr.get_or_add_rFonts().set(qn("w:eastAsia"), "Times New Roman")
    f.size = Pt(size)
    if bold is not None:
        f.bold = bold
    if caps is not None:
        f.all_caps = caps


def _clear_numbering(p, normal):
    """Inkling writes its own clause numbers, so drop Word's automatic ones (set on the paragraph or by a list style)."""
    ppr = p._p.pPr
    if ppr is not None and ppr.numPr is not None:
        ppr.remove(ppr.numPr)
    if p.style is not None and p.style.name.lower().startswith("list"):
        p.style = normal


def _set_text(p, text, bold_terms):
    """Replace a paragraph's text with new runs, bolding “Defined Terms”."""
    for r in list(p.runs):
        r._r.getparent().remove(r._r)
    pos = 0
    for m in (TERM.finditer(text) if bold_terms else ()):
        if m.start() > pos:
            p.add_run(text[pos:m.start()])
        p.add_run(m.group(0)).bold = True
        pos = m.end()
    if pos < len(text):
        p.add_run(text[pos:])


def _edit_runs(p, old, new):
    """Apply only the changed characters to the existing runs, so italics, underlining and the like survive.
    Returns False if the paragraph's runs don't add up to its text (hyperlinks, fields): rebuild it instead."""
    runs = list(p.runs)
    if "".join(r.text for r in runs) != old:
        return False
    texts = [r.text for r in runs]
    bounds, pos = [], 0
    for t in texts:
        bounds.append((pos, pos + len(t)))
        pos += len(t)
    ops = difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
    for tag, i1, i2, j1, j2 in reversed(ops):
        if tag == "equal":
            continue
        ins = new[j1:j2]
        # the run that holds the first changed character (or, for a pure insertion, the run it follows)
        k = next((n for n, (a, b) in enumerate(bounds) if a <= i1 < b), None)
        if k is None:
            k = next((n for n, (a, b) in enumerate(bounds) if a < i1 <= b), len(runs) - 1)
        for n, (a, b) in enumerate(bounds):
            lo, hi = max(a, i1), min(b, i2)
            if n == k:
                t = texts[n]
                cut = (max(lo, a) - a, (hi - a) if hi > lo else (i1 - a))
                texts[n] = t[:cut[0]] + ins + t[cut[1]:]
            elif hi > lo:
                texts[n] = texts[n][:lo - a] + texts[n][hi - a:]
    for r, t in zip(runs, texts):
        if r.text != t:
            r.text = t
    return "".join(r.text for r in p.runs) == new


def _bold_terms(p):
    """Bold each “Defined Term”, splitting a run around it when needed (the rest keeps its formatting)."""
    for r in list(p.runs):
        ms = list(TERM.finditer(r.text))
        if not ms or r.bold:
            continue
        text, pieces, pos = r.text, [], 0
        for m in ms:
            pieces += [(text[pos:m.start()], False), (m.group(0), True)]
            pos = m.end()
        pieces.append((text[pos:], False))
        anchor = r._r
        r.text = pieces[0][0]
        for t, bold in pieces[1:]:
            if not t:
                continue
            el = copy.deepcopy(r._r)
            anchor.addnext(el)
            anchor = el
            nr = type(r)(el, p)
            nr.text = t
            if bold:
                nr.bold = True
        if not pieces[0][0]:
            r._r.getparent().remove(r._r)


def _prefix(p, s):
    """Put the clause number in front of the existing runs, keeping their formatting."""
    r = p.add_run(s)
    p._p.remove(r._r)
    first = p._p.find(qn("w:r"))
    if first is not None:
        first.addprevious(r._r)
    else:
        p._p.append(r._r)
    return r


def layout(p, kind):
    align, left, first, bold, caps, size, before, after = LAYOUT.get(kind, LAYOUT["p"])
    pf = p.paragraph_format
    pf.alignment = ALIGN.get(align, WD_ALIGN_PARAGRAPH.LEFT)
    pf.left_indent, pf.first_line_indent = Pt(left), Pt(first)
    pf.space_before, pf.space_after = Pt(before), Pt(after)
    pf.keep_with_next = kind == "h"
    for r in p.runs:
        _font(r, size, bold=True if bold else None, caps=caps)


def tidy(src: str, out: str | None = None):
    t0 = time.time()
    base, ext = os.path.splitext(src)
    out = out or f"{base} (Inkling).docx"
    if ext.lower() == ".docx":
        doc = Document(src)
        paras = list(doc.paragraphs)
        old = [p.text for p in paras]
    else:
        with open(src, encoding="utf-8-sig") as f:
            old = f.read().splitlines()
        doc = Document()
        paras = [doc.add_paragraph(t) for t in old]
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Times New Roman", Pt(12)

    eng = Engine()
    texts, kinds, nums, fixes = eng.process_document(old)
    for p, before, new, k, num in zip(paras, old, texts, kinds, nums):
        _clear_numbering(p, normal)
        stripped = before.strip()
        if new != before:
            if not _edit_runs(p, before, new):
                _set_text(p, new, bold_terms=k not in ("t", "h"))
        if k not in ("t", "h"):
            _bold_terms(p)
        if num:
            _prefix(p, num + "\t")
        layout(p, k)
    doc.save(out)

    flags = eng.check_document("\n".join(texts))
    report = out[:-5] + " report.md" if out.endswith(").docx") else os.path.splitext(out)[0] + " report.md"
    report = report.replace(" (Inkling) report.md", " (Inkling report).md")
    with open(report, "w", encoding="utf-8") as f:
        f.write(f"# Inkling report: {os.path.basename(src)}\n\n")
        f.write(f"{len(paras)} paragraphs, {len(fixes)} fixes, {len(flags)} things to check, "
                f"{time.time() - t0:.1f} s. No AI was used.\n\n## Fixed\n\n")
        groups: dict = {}
        for x in fixes:
            groups.setdefault(x.group, []).append(x)
        for g, xs in groups.items():
            f.write(f"### {g.capitalize()} ({len(xs)})\n\n")
            for x in xs:
                where = f"para {x.para + 1}: " if x.para >= 0 else ""
                f.write(f"- {where}{x.before} → {x.after} ({x.why})\n")
            f.write("\n")
        f.write("## To check\n\n")
        for fl in flags:
            m = f" “{fl['match'][:90]}”" if fl.get("match") else ""
            f.write(f"- **{fl['title']}**{m}: {fl['detail']}\n")
    return out, report, fixes, flags


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("file", help=".docx or .txt")
    ap.add_argument("--out", help="output .docx (default: next to the input, with “(Inkling)” added)")
    a = ap.parse_args()
    out, report, fixes, flags = tidy(a.file, a.out)
    print(f"{len(fixes)} fixes, {len(flags)} things to check.\n  {out}\n  {report}")


if __name__ == "__main__":
    main()
