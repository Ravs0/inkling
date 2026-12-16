"""Offline spelling, grammar, document streamlining and the .docx tidy tool (no AI involved).

Run from the desktop folder:  py -3.12 -m pytest tests
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

import pytest  # noqa: E402

from inkling import streamline  # noqa: E402
from inkling.engine import Engine  # noqa: E402
from inkling.grammar import SPELLER  # noqa: E402

SPELLER.load()


def typed(text):
    return Engine().fix_typed(text, True, True)[0]


@pytest.mark.parametrize("before, after", [
    ("The Tenant shall maintian the premises ", "The Tenant shall maintain the premises "),
    ("It is an independant contractor ", "It is an independent contractor "),
    ("The Consultant shall provides the services ", "The Consultant shall provide the services "),
    ("The Party shall has the right ", "The Party shall have the right "),
    ("This is a hourly rate and an unique code ", "This is an hourly rate and a unique code "),
    ("He could of paid ", "He could have paid "),
    ("The Company and it's affiliates ", "The Company and its affiliates "),
    ("Their is no penalty ", "There is no penalty "),
    ("Payment in accordance to the plan ", "Payment in accordance with the plan "),
    ("i agree to the terms ", "I agree to the terms "),
    ("Pay the fee,, then sign ", "Pay the fee, then sign "),
])
def test_spelling_and_grammar(before, after):
    assert typed(before) == after


@pytest.mark.parametrize("text", [
    "The Licensor grants the Licensee a licence for an initial term of one year ",
    "A one-time fee and an hourly rate apply to a European subcontractor or a university ",
    "The agreement was void ab initio and the act was ultra vires ",
    "The Company may monitor the webcam used for onboarding and analytics ",
    "Annexure A and Schedule B form part of it ",
    "The Party may access the premises and shall process the data ",
    "It is an NDA between the Parties ",
    "Clause (i) applies and sub-clause (a) does not ",
    "The Client shall organise a review of its programme ",
])
def test_correct_text_is_left_alone(text):
    assert typed(text) == text


def test_names_and_acronyms_are_never_respelt():
    assert typed("Signed by Ravindranath Kulkarnee for SEBI ") == "Signed by Ravindranath Kulkarnee for SEBI "


def test_short_slips_still_fixed_from_quick_list():
    assert typed("teh Tenant ") == "The Tenant "


def test_document_words_used_twice_are_trusted():
    e = Engine()
    e.on["structure"] = False
    texts = e.process_document(["The quizbot sends questions.", "The quizbot keeps scores."])[0]
    assert all("quizbot" in t for t in texts)


# ------------------------------------------------------------------ streamlining (lexide's checks, as rules)
def test_one_spelling_convention():
    out, changes = streamline.unify_spelling(["The Client shall organise and authorise it.", "The organization is authorized."])
    assert changes and out == ["The Client shall organise and authorise it.", "The organisation is authorised."]


def test_check_is_not_turned_into_cheque():
    out, _ = streamline.unify_spelling(["Pay by cheque and favour the Lessor.", "Check the favor and the color."])
    assert "Check" in out[1]


def test_review_notes():
    texts = ["SERVICE AGREEMENT", "Definitions", "“Deliverables” means the reports.", "“Fee” means the fee.",
             "Payment", "The Client shall pay the Fee within thirty (30) days of each invoice under clause 9.",
             "The Client shall pay the Fee within thirty (30) days of each invoice under this clause.", "Notices"]
    rules = {n["rule"] for n in streamline.review(texts)}
    assert {"redundant", "xref", "empty", "def-unused"} <= rules


def test_whole_document_flags_passive_and_long():
    e = Engine()
    flags = {f["rule"] for f in e.check_document("Fees shall be paid monthly.\n" + "word " * 70 + ".")}
    assert {"passive", "long"} <= flags


# ------------------------------------------------------------------ the .docx tool
def test_tidy_docx(tmp_path):
    docx = pytest.importorskip("docx")
    import tidy_document
    d = docx.Document()
    d.add_paragraph("service agreement")
    d.add_paragraph('This agreement is between Acme (the "Client") and Ravi (the "Consultant").')
    d.add_paragraph("Payment")
    p = d.add_paragraph("The client will pay Rs 50000 to an ")
    p.add_run("independant contractor").italic = True
    p.add_run(" within 30 days.")
    d.add_paragraph("Either party may terminate it.", style="List Number")
    src = tmp_path / "Deal.docx"
    d.save(src)
    out, report, fixes, flags = tidy_document.tidy(str(src))
    doc = docx.Document(out)
    texts = [p.text for p in doc.paragraphs]
    assert texts[0] == "Service agreement" and doc.paragraphs[0].runs[0].bold
    assert texts[3] == ("1.1\tThe Client shall pay INR 50,000 (Indian Rupees Fifty Thousand only) to an "
                        "independent contractor within thirty (30) days.")
    assert any(r.italic and r.text == "independent contractor" for r in doc.paragraphs[3].runs)
    assert any(r.bold and r.text == "“Client”" for r in doc.paragraphs[1].runs)
    assert doc.paragraphs[4].style.name == "Normal" and texts[4].startswith("1.2\t")
    assert os.path.exists(report) and "No AI was used" in open(report, encoding="utf-8").read()
