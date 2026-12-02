"""Tidy and format the open Microsoft Word document in one undoable step."""
from __future__ import annotations

import difflib
import re

WD_IN_TABLE = 12
LAYOUT = {
    # kind: (alignment, left indent pt, first-line indent pt, bold, caps, size, space before, space after)
    "t": (1, 0, 0, True, True, 14, 0, 18),
    "h": (0, 36, -36, True, True, 12, 12, 6),
    "c": (3, 36, -36, False, False, 12, 0, 6),
    "r": (3, 36, -36, False, False, 12, 0, 6),
    "s": (3, 72, -36, False, False, 12, 0, 4),
    "p": (3, 0, 0, False, False, 12, 0, 6),
    "sig": (0, 0, 0, False, False, 12, 0, 2),
    "e": (0, 0, 0, False, False, 12, 0, 0),
}


def word_is_foreground(win_class: str) -> bool:
    return win_class == "OpusApp"


def format_active_document(engine, lock) -> str:
    import win32com.client as wc

    word = wc.GetActiveObject("Word.Application")
    return format_document(word, word.ActiveDocument, engine, lock)


def format_document(word, doc, engine, lock) -> str:
    paras = doc.Paragraphs
    n = paras.Count
    if n > 4000:
        return "This document is too long to format in one go (over 4,000 paragraphs)."
    items = []
    for i in range(1, n + 1):
        r = paras(i).Range
        tb = bool(r.Information(WD_IN_TABLE))
        items.append((r.Text.rstrip("\r\x07\x0b"), tb))
    with lock:
        texts, kinds, nums, fixes = engine.process_document([("" if tb else t) for t, tb in items])
    rec = word.UndoRecord
    rec.StartCustomRecord("Inkling: tidy and format")
    word.ScreenUpdating = False
    changed = 0
    try:
        doc.Content.Font.Name = "Times New Roman"
        for idx in range(n - 1, -1, -1):
            old, tb = items[idx]
            if tb:
                continue
            p = paras(idx + 1)
            if p.Range.ListFormat.ListType:
                p.Range.ListFormat.RemoveNumbers()
            start = p.Range.Start
            new, k, num = texts[idx], kinds[idx], nums[idx]
            if old != new:
                changed += 1
                ops = difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
                for tag, i1, i2, j1, j2 in reversed(ops):
                    if tag != "equal":
                        doc.Range(start + i1, start + i2).Text = new[j1:j2]
            if num:
                doc.Range(start, start).InsertBefore(num + "\t")
            p = paras(idx + 1)
            rng = p.Range
            align, left, first, bold, caps, size, before, after = LAYOUT.get(k, LAYOUT["p"])
            f = p.Format
            f.Alignment, f.LeftIndent, f.FirstLineIndent = align, left, first
            f.SpaceBefore, f.SpaceAfter = before, after
            f.KeepWithNext = k == "h"
            rng.Font.Bold, rng.Font.AllCaps, rng.Font.Size = bold, caps, size
            if not bold:
                full = (num + "\t" if num else "") + new
                for m in re.finditer(r"“[A-Z][^“”]{0,60}”", full):
                    doc.Range(start + m.start(), start + m.end()).Font.Bold = True
                if k == "sig":
                    m = re.match(r"[A-Z][A-Za-z ]{1,24}:", full)
                    if m:
                        doc.Range(start, start + m.end()).Font.Bold = True
    finally:
        word.ScreenUpdating = True
        rec.EndCustomRecord()
    flags = engine.check_document("\n".join(texts))
    return (f"Formatted {n} paragraphs and made {len(fixes)} fixes in “{doc.Name}”. "
            f"{len(flags)} thing{'s' if len(flags) != 1 else ''} to check. Ctrl+Z in Word undoes it all.")
