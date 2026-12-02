"""Exercises word_live on a private, invisible Word instance (never the user's open Word), then closes it unsaved."""
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pythoncom
import win32com.client as wc

from inkling.engine import Engine
from inkling.word_live import WordLive

pythoncom.CoInitialize()
word = wc.DispatchEx("Word.Application")
word.Visible = False
word.DisplayAlerts = 0
doc = word.Documents.Add()
fixed = []
live = WordLive(Engine(), threading.Lock(), on_fix=lambda f: fixed.extend(f), on_flags=lambda f: fixed.append(("FLAG", f[0]["title"])), word=word)
paras = [
    "service agreement",
    'This agreement is made on 01/04/2026 at Mumbai between Brightline Analytics Private Limited (the "Client") and Meera Iyer (the "Consultant").',
    "Payment",
    "the client will pay Rs 50000 within 30 days of reciept of an invoice, and this is null and void.",
    "Non-compete",
    "the consultant shall not work for any competitor for 2 years after termination.",
]
try:
    sel = word.Selection
    import random
    random.seed(4)
    for i, p in enumerate(paras):
        for ch in p + " ":
            sel.TypeText(ch)
            if random.random() < 0.22:  # checks fire at random moments, usually mid-word, like real typing
                live.check()
        live.check()
        if i < len(paras) - 1:
            sel.TypeParagraph()
            live.check()
            live.format_document()
    sel.TypeParagraph()
    live.format_document()
    for i in range(1, doc.Paragraphs.Count + 1):
        p = doc.Paragraphs(i)
        r = p.Range
        print(f"{r.Text.rstrip()!r:110.110} | font={r.Font.Name} bold={r.Font.Bold} caps={r.Font.AllCaps} align={p.Format.Alignment} indent={p.Format.LeftIndent}")
    print("fixes:", len([f for f in fixed if not isinstance(f, tuple)]), "flags:", [f for f in fixed if isinstance(f, tuple)])
finally:
    doc.Close(SaveChanges=0)
    word.Quit(SaveChanges=0)
