"""PDF fixing on pdfium + Inkling's own typesetter (no PyMuPDF). Fixtures are LibreOffice-made contracts.

Run from the desktop folder:  py -3.12 -m pytest tests
"""
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import pypdfium2 as pdfium  # noqa: E402
import pypdfium2.raw as R  # noqa: E402

from inkling.engine import Engine  # noqa: E402
from inkling.pdf_fix import fix_pdf, pdf_contents  # noqa: E402
from inkling.pdfcore import Pdf, Rect  # noqa: E402

FIX = os.path.join(HERE, "fixtures")


def text(path):
    """The text in reading order (top to bottom, left to right on each page)."""
    d, out = Pdf(path), []
    for p in d:
        lines = [l for b in p.get_dict()["blocks"] for l in b.get("lines", [])]
        lines.sort(key=lambda l: (round(l["bbox"][3] / 4), l["bbox"][0]))
        out += ["".join(s["text"] for s in l["spans"]) for l in lines]
    d.close()
    return " ".join(" ".join(out).split())


def collisions(path):
    d, bad = Pdf(path), 0
    for p in d:
        rects = [Rect(l["bbox"]) for b in p.get_dict()["blocks"] for l in b.get("lines", [])]
        for i, a in enumerate(rects):
            for b in rects[i + 1:]:
                if min(a.x1, b.x1) - max(a.x0, b.x0) > 3 and min(a.y1, b.y1) - max(a.y0, b.y0) > 3:
                    bad += 1
    d.close()
    return bad


def test_fix_lease(tmp_path):
    out = str(tmp_path / "out.pdf")
    r = fix_pdf(os.path.join(FIX, "leave-and-licence.pdf"), Engine(), threading.Lock(), out=out)
    t = text(out)
    for want in ["made on 1 April 2026", "The Licensee shall pay a monthly licence fee of INR 45,000 (Indian Rupees Forty-Five Thousand only)",
                 "an interest free security deposit of INR 2,00,000 (Indian Rupees Two Lakh only), refundable",
                 "thirty (30) days’ notice", "laws of India", "USE OF THE PREMISES"]:
        assert want in t, want
    assert "Monthly fee INR 45,000 Deposit INR 2,00,000" in t  # table cells keep figures
    assert "CONFIDENTIAL – Draft for discussion" in t and "Page 1" in t  # header and footer untouched
    assert collisions(out) == 0
    d = pdfium.PdfDocument(out)
    assert sum(R.FPDFPage_GetAnnotCount(d[i].raw) for i in range(len(d))) >= 1
    assert r["blocks"] >= 6 and not r["noted"]


def test_growth_flows_onto_a_new_page(tmp_path):
    out = str(tmp_path / "out.pdf")
    r = fix_pdf(os.path.join(FIX, "loan-overflow.pdf"), Engine(), threading.Lock(), out=out, annotate=False)
    assert r["added_pages"] == 1 and len(pdfium.PdfDocument(out)) == 3
    t = text(out)
    assert t.count("The borrower shall repay INR 1,50,000 (Indian Rupees One Lakh Fifty Thousand only)") == 24
    for n in range(1, 25):
        assert f"{n}. The borrower shall repay" in t
    assert collisions(out) == 0


def test_pdf_contents_reads_paragraphs_and_table():
    items = pdf_contents(os.path.join(FIX, "leave-and-licence.pdf"))
    tables = [v for k, v in items if k == "table"]
    assert tables and tables[0][0] == ["Item", "Amount"]
    assert any(k == "p" and v.startswith("2.1 The licensee will pay") for k, v in items)
