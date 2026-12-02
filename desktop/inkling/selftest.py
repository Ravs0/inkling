"""`Inkling.exe --self-test`: proves a built copy has everything it needs (dictionary, lessons, pdfium, fonts),
without opening any window. Exit code 0 = fine. The details go to self-test.log in the data folder."""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import traceback


def run(log_path: str | None = None) -> int:
    lines, ok = [], True

    def check(name, fn):
        nonlocal ok
        try:
            lines.append(f"ok    {name}: {fn()}")
        except Exception:
            ok = False
            lines.append(f"FAIL  {name}:\n{traceback.format_exc()}")

    def spelling():
        from .grammar import SPELLER
        assert SPELLER.load(), "dictionary missing"
        assert SPELLER.correct("recieving") == "receiving"
        return f"{len(SPELLER.extra):,} extra words"

    def engine():
        from .engine import Engine
        new = Engine().fix_typed("the client will pay Rs 50000 within 30 days. ", True, True)[0]
        assert new.startswith("The client shall pay INR 50,000 (Indian Rupees Fifty Thousand only) within thirty (30) days"), new
        return new.strip()

    def lessons():
        from . import knowledge
        n = len(knowledge.lessons())
        assert n, "no lessons bundled"
        return f"{n} lessons"

    def pdf():
        from .engine import Engine
        from .pdf_fix import fix_pdf
        from .pdfcore import FontSet, Pdf, Rect, layout
        d = tempfile.mkdtemp()
        src, out = os.path.join(d, "t.pdf"), os.path.join(d, "t (Inkling).pdf")
        doc = Pdf()
        fonts = FontSet(("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"))
        text = [("1.1 the client will pay Rs 150000 within 30 days of the invoice date, and any and all disputes go to court.", (False, False))]
        doc.need_chars(fonts, text)
        page = doc.new_page(0, 595, 842)
        laid = layout(text, fonts, 475, 11, 1.3, "justify")
        page.draw_laid(laid, Rect(60, 80, 535, 80 + laid.height), fonts, 0)
        doc.save(src)
        r = fix_pdf(src, Engine(), threading.Lock(), out=out)
        t = Pdf(out).text()
        assert "INR 1,50,000" in t, t
        return f"{len(r['fixes'])} fixes in {r['seconds']:.2f} s"

    def service():
        from .legal_ai import service_url
        return service_url() or "none configured (developer build)"

    def understanding():
        from . import brain
        brain.load()
        assert brain._nlp is not None, "sentence parser missing: " + brain.load_error
        assert brain._harper is not None, "Harper grammar engine missing"
        from . import gec
        assert gec.available(), "neural grammar model missing: " + gec.load_error
        n = brain.proofread("The tenant pay rent on 5th of every month and he not maintain the flat properly.")
        assert "pays" in n and "does not maintain" in n, n
        a = brain.proofread("The parties agrees that the Tenant will pay the rent.", context="contract")
        b = brain.proofread("I will call you tomorrow.", context="auto")
        assert a == "The parties agree that the Tenant shall pay the rent.", a
        assert b == "I will call you tomorrow.", b
        return a

    for name, fn in (("spelling", spelling), ("understanding", understanding), ("engine", engine), ("lessons", lessons), ("pdf", pdf), ("ai service", service)):
        check(name, fn)
    lines.insert(0, "Inkling self-test: " + ("PASSED" if ok else "FAILED"))
    report = "\n".join(lines)
    if log_path:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(report + "\n")
    if sys.stdout:
        try:
            print(report)
        except Exception:
            pass
    return 0 if ok else 1
