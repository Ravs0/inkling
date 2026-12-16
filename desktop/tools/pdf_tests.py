"""Builds messy contract PDFs three different ways, runs Inkling's fast PDF fixer on them, checks the text,
times it, and renders before/after pictures. Report: tests/pdf-report.md, pictures in tests/pdf/.

    python tools/pdf_tests.py            fast fixer only
    python tools/pdf_tests.py --rewrite  also the Word + Claude rewrite on the first sample
"""
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import pypdfium2 as pdfium  # noqa: E402
import pypdfium2.raw as R  # noqa: E402

from inkling.engine import Engine  # noqa: E402
from inkling import pdf_fix  # noqa: E402
from inkling.pdfcore import FontSet, Pdf, Rect, layout  # noqa: E402

OUT = os.path.join(ROOT, "tests", "pdf")
os.makedirs(OUT, exist_ok=True)

TITLE = "SERVICES AGREEMENT"
INTRO = ('This Services Agreement is made on 05/06/2026 between Arjun Mehta Consulting LLP (the "Consultant") and '
         'Bluefin Retail Private Limited (the "Client").')
CLAUSES = [
    ("1.", "FEES"),
    ("1.1", "the client will pay Rs 1,50,000/- within 30 days of reciept of a valid invoice."),
    ("1.2", "Late payments carry interest at 36% per annum, and any and all disputes about fees go to the courts at Delhi."),
    ("2.", "CONFIDENTIALITY"),
    ("2.1", "the consultant will not disclose confidential information each and every time for 2 years, and this obligation is null and void if the information becomes public."),
    ("3.", "TERM AND TERMINATION"),
    ("3.1", "either party may terminate by giving 3 months written notice with effect from 15/08/2026."),
    ("3.2", "prior to the commencment date, the consultant shall procede in accordance with the agreemnet and the the purchase order."),
    ("4.", "RESTRICTIONS"),
    ("4.1", "the consultant shall not work for any competitor of the client for 1 year after termination of this agreement."),
    ("4.2", "if the consultant delays delivery, a penalty of Rs 10000 per day shall apply."),
    ("5.", "DISPUTES"),
    ("5.1", "any dispute shall be referred to a sole arbitrator appointed by the Client."),
]
EXPECT = ["The Client shall pay INR 1,50,000 (Indian Rupees One Lakh Fifty Thousand only)", "thirty (30) days", "receipt",
          "thirty-six per cent (36%) per annum", "all disputes", "shall not disclose", "each time", "two (2) years", "is void",
          "three (3) months’ written notice", "from 15 August 2026", "Before the commencement date", "proceed",
          "the Agreement and the purchase order", "one (1) year", "INR 10,000 (Indian Rupees Ten Thousand only)", "5 June 2026"]
UNTOUCHED = ["SERVICES AGREEMENT", "Arjun Mehta Consulting LLP", "Bluefin Retail Private Limited", "IN WITNESS WHEREOF"]


def make_word(path):
    """Justified Times New Roman, numbered clauses with hanging indents, made by Word (like most real contracts)."""
    import pythoncom
    import win32com.client as wc
    pythoncom.CoInitialize()
    word = wc.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Add()
        doc.Content.Font.Name = "Times New Roman"
        doc.Content.Font.Size = 12
        rng = doc.Content
        lines = [(TITLE, "t"), (INTRO, "p")] + [(n + "\t" + t, "h" if n.endswith(".") else "c") for n, t in CLAUSES]
        lines += [("IN WITNESS WHEREOF the parties have signed this Agreement on the date first written above.", "p"),
                  ("For the Consultant: ____________________          For the Client: ____________________", "p")]
        rng.Text = "\r".join(t for t, _ in lines)
        for i, (_, k) in enumerate(lines, 1):
            p = doc.Paragraphs(i)
            f = p.Format
            f.SpaceAfter = 8
            if k == "t":
                f.Alignment = 1
                p.Range.Font.Bold = True
                p.Range.Font.Size = 14
            elif k == "h":
                f.Alignment, f.LeftIndent, f.FirstLineIndent = 0, 36, -36
                p.Range.Font.Bold = True
            elif k == "c":
                f.Alignment, f.LeftIndent, f.FirstLineIndent = 3, 36, -36
            else:
                f.Alignment = 3
        doc.ExportAsFixedFormat(path, 17)
        doc.Close(0)
    finally:
        word.Quit(0)


def _write(path, paras, files, size, lh, align, gap):
    """Typeset paragraphs onto A4 pages with Inkling's own typesetter. paras: [(styled runs, size or None, align or None)]."""
    doc = Pdf()
    fonts = FontSet(files)
    for styled, sz, al in paras:
        doc.need_chars(fonts, styled)
    page, y = doc.new_page(0, 595, 842), 60.0
    for styled, sz, al in paras:
        laid = layout(styled, fonts, 475, sz or size, lh, al or align)
        if y + laid.height > 800:
            page, y = doc.new_page(len(doc), 595, 842), 60.0
        page.draw_laid(laid, Rect(60, y, 535, y + laid.height), fonts, 0)
        y += laid.height + gap
    doc.save(path)


def make_arial(path):
    """Left-aligned Arial with bold headings on their own lines, written directly as a PDF (like many web-generated contracts)."""
    n0 = (False, False)
    paras = [([(TITLE, (True, False))], 15, None), ([(INTRO, n0)], None, None)]
    paras += [([(f"{n} {t.title()}.", (True, False))], None, None) if n.endswith(".") else ([(f"{n} {t}", n0)], None, None)
              for n, t in CLAUSES]
    paras.append(([("IN WITNESS WHEREOF the parties have signed this Agreement on the date first written above.", n0)], None, None))
    _write(path, paras, ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"), 10.5, 1.35, "left", 9)


def make_runin(path):
    """Georgia, justified, bold run-in headings inside the paragraph ("1. Fees. The client will pay…")."""
    n0 = (False, False)
    paras, head = [([(TITLE, (True, False))], 14, "center"), ([(INTRO, n0)], None, None)], ""
    for n, t in CLAUSES:
        if n.endswith("."):
            head = t.title()
        else:
            paras.append(([(f"{n} {head}. ", (True, False)), (t, n0)], None, None))
    paras.append(([("IN WITNESS WHEREOF the parties have signed this Agreement on the date first written above.", n0)], None, None))
    _write(path, paras, ("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf"), 10.5, 1.4, "justify", 8)


def make_dense(path):
    """Two full pages from Word: page-number footer, a bordered fee table, no free space at the bottom of page 1."""
    import pythoncom
    import win32com.client as wc
    pythoncom.CoInitialize()
    word = wc.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Add()
        doc.Content.Font.Name = "Times New Roman"
        doc.Content.Font.Size = 12
        sec = doc.Sections(1)
        f = sec.Footers(1).Range
        f.Text = "Page "
        f.Collapse(0)
        f.Fields.Add(f, 33)  # PAGE
        sec.Footers(1).Range.ParagraphFormat.Alignment = 1
        body = [TITLE, INTRO]
        for k in range(3):
            body += [t for n, t in CLAUSES if not n.endswith(".")]
        body.append("The fees are set out in the table below.")
        doc.Content.Text = "\r".join(body)
        for i in range(1, doc.Paragraphs.Count + 1):
            pf = doc.Paragraphs(i).Format
            pf.Alignment = 1 if i == 1 else 3
            pf.SpaceAfter = 10
        end = doc.Content
        end.Collapse(0)
        end.InsertParagraphAfter()
        end = doc.Content
        end.Collapse(0)
        tbl = doc.Tables.Add(end, 3, 2)
        tbl.Borders.Enable = True
        for r, (a, b) in enumerate([("Service", "Fee"), ("Monthly retainer", "Rs 50000 per month"), ("Audit", "Rs 2 lakh once")], 1):
            tbl.Cell(r, 1).Range.Text = a
            tbl.Cell(r, 2).Range.Text = b
        doc.ExportAsFixedFormat(path, 17)
        doc.Close(0)
    finally:
        word.Quit(0)


def overlaps(path):
    """Lines of text that collide with other lines (a sign that something was squeezed in badly)."""
    d = Pdf(path)
    bad = 0
    for p in d:
        lines = []
        for b in p.get_dict()["blocks"]:
            for l in b.get("lines", []):
                if "".join(s["text"] for s in l["spans"]).strip():
                    lines.append(Rect(l["bbox"]))
        for i in range(len(lines)):
            for j in range(i + 1, len(lines)):
                a, b = lines[i], lines[j]
                w, h = min(a.x1, b.x1) - max(a.x0, b.x0), min(a.y1, b.y1) - max(a.y0, b.y0)
                if h > 3 and w > 3:
                    bad += 1
        bad += sum(1 for r in lines if r.y1 > p.H or r.x1 > p.W + 1)
    d.close()
    return bad


def text_of(path):
    d = Pdf(path)
    t = d.text().replace("\u2011", "-").replace("\xa0", " ")
    d.close()
    return " ".join(t.replace("\xad", "").split())


def annot_count(path):
    d = pdfium.PdfDocument(path)
    n = sum(R.FPDFPage_GetAnnotCount(d[i].raw) for i in range(len(d)))
    d.close()
    return n, len(pdfium.PdfDocument(path))


def shot(path, png, zoom=1.4):
    d = pdfium.PdfDocument(path)
    for i in range(len(d)):
        d[i].render(scale=zoom, may_draw_forms=True, draw_annots=True).to_pil().save(png if i == 0 else png.replace(".png", f"-p{i + 1}.png"))
    d.close()


def main():
    rows = []
    dense_keep = ["SERVICES AGREEMENT", "Arjun Mehta Consulting LLP", "Bluefin Retail Private Limited", "Page 1", "Page 2", "Monthly retainer"]
    samples = [("word-tnr", make_word, EXPECT, UNTOUCHED), ("arial-left", make_arial, EXPECT, UNTOUCHED),
               ("georgia-runin", make_runin, EXPECT, UNTOUCHED),
               ("word-dense", make_dense, EXPECT + ["INR 50,000 per month", "INR 2,00,000 once"], dense_keep)]
    for name, maker, expect, keep in samples:
        src = os.path.join(OUT, f"{name}.pdf")
        try:
            maker(src)
        except ImportError:
            print(f"{name}: skipped (needs Microsoft Word on Windows)")
            continue
        eng = Engine()
        lock = threading.Lock()
        r = pdf_fix.fix_pdf(src, eng, lock, out=os.path.join(OUT, f"{name} (Inkling).pdf"))
        after = text_of(r["out"])
        hits = [e for e in expect if e in after]
        miss = [e for e in expect if e not in after]
        lost = [u for u in keep if u not in after]
        annots, pages = annot_count(r["out"])
        bad = overlaps(r["out"])
        shot(src, os.path.join(OUT, f"{name}-before.png"))
        shot(r["out"], os.path.join(OUT, f"{name}-after.png"))
        rows.append((name, r, hits, miss, lost, annots, bad, expect, pages))
        print(f"{name}: {pages} page(s), {r['seconds']:.2f}s, {len(r['fixes'])} fixes in {r['blocks']} paragraphs, moved {r['moved']} page(s), +{r['added_pages']} page(s), "
              f"{len(r['noted'])} left as notes, {len(hits)}/{len(expect)} expected, lost text: {lost or 'none'}, "
              f"colliding lines: {bad}, {annots} comments" + (f"\n   missing: {miss}" if miss else ""))
    rw = None
    if "--rewrite" in sys.argv:
        from inkling.legal_ai import LegalVoice
        ai = LegalVoice(on_result=lambda *a: None)
        src = os.path.join(OUT, "word-tnr.pdf")
        rw = pdf_fix.rewrite_pdf(src, Engine(), threading.Lock(), ai=ai if ai.available() else None, progress=print)
        shot(rw["out"], os.path.join(OUT, "word-tnr-rewrite.png"))
        d = pdfium.PdfDocument(rw["out"])
        rw["embedded"] = [d.get_attachment(i).get_name() for i in range(d.count_attachments())]
        d.close()
        print(f"rewrite: {rw['seconds']:.1f}s, {rw['redrafted']} paragraphs redrafted, attached: {rw['embedded']}")
    lines = ["# PDF fixing tests", "",
             "Messy contracts made as PDFs four ways: Word (Times New Roman, justified, hanging clause numbers), Arial left-aligned, "
             "Georgia justified with bold run-in headings, and a full two-page Word contract with page-number footers and a bordered table. "
             "Inkling's fast fixer corrected each one inside the PDF.", "",
             "| PDF | Pages | Time | Fixes | Paragraphs rewritten | Pages re-flowed | Left as comments | Expected corrections | Other text kept | Colliding lines | Comments |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, r, hits, miss, lost, annots, bad, expect, pages in rows:
        lines.append(f"| {name} | {pages} | {r['seconds']:.2f} s | {len(r['fixes'])} | {r['blocks']} | {r['moved']} | {len(r['noted'])} | "
                     f"{len(hits)}/{len(expect)} | {'yes' if not lost else 'NO: ' + ', '.join(lost)} | {bad} | {annots} |")
    for name, r, hits, miss, lost, annots, bad, expect, pages in rows:
        if miss:
            lines.append(f"\n{name} missing: " + "; ".join(miss))
    if rw:
        lines += ["", f"Word + Claude rewrite of word-tnr.pdf: {rw['seconds']:.0f} s, {rw['redrafted']} paragraphs redrafted, "
                      f"Word file attached inside the PDF: {', '.join(rw['embedded'])}."]
    open(os.path.join(ROOT, "tests", "pdf-report.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
