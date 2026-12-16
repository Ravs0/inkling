"""Clause interaction checks (inkling/scenarios.py): each risky pair has a case that must be flagged and a
similar case that must stay quiet.

Run from the repository root:  python -m pytest -q desktop/tests/test_scenarios.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from inkling import scenarios  # noqa: E402
from inkling.engine import Engine  # noqa: E402


def rules(text):
    return [n["rule"] for n in scenarios.review(text.split("\n"))]


SERVICES = """Services Agreement
2.1 This Agreement continues for a minimum term of twelve (12) months.
4.2 The Client shall pay each invoice within thirty (30) days of the invoice date.
5.1 The Supplier may suspend the Services if any invoice remains unpaid fifteen (15) days after the invoice date.
8.1 Either Party may terminate this Agreement for material breach if the breach is not cured within thirty (30) days of written notice.
8.2 The Supplier may terminate this Agreement on fifteen (15) days’ written notice if the Client fails to pay any invoice when due.
8.3 Either Party may terminate this Agreement for convenience on thirty (30) days’ written notice."""


def test_services_agreement_scenarios():
    notes = scenarios.review(SERVICES.split("\n"))
    got = {n["rule"] for n in notes}
    assert got == {"scenario-suspend", "scenario-cure", "scenario-lockin"}
    suspend = next(n for n in notes if n["rule"] == "scenario-suspend")
    assert "clause 4.2" in suspend["detail"].lower() and "day 16" in suspend["detail"]


def test_suspension_counted_from_due_date_is_fine():
    text = SERVICES.replace("fifteen (15) days after the invoice date", "fifteen (15) days after the due date")
    assert "scenario-suspend" not in rules(text)


def test_cure_period_shorter_than_notice_is_fine():
    text = SERVICES.replace("on fifteen (15) days’ written notice", "on forty-five (45) days’ written notice")
    assert "scenario-cure" not in rules(text)


def test_leave_and_licence_lock_in():
    text = ("Leave and Licence Agreement\n"
            "3. The lock-in period of this Agreement shall be eleven (11) months from the Commencement Date.\n"
            "4. Either Party may terminate this Agreement by giving one (1) month’s notice in writing.")
    notes = scenarios.review(text.split("\n"))
    assert [n["rule"] for n in notes] == ["scenario-lockin"]
    assert "1 month’s notice" in notes[0]["detail"]


def test_exit_after_lock_in_is_fine():
    text = ("Leave and Licence Agreement\n"
            "3. The lock-in period of this Agreement shall be eleven (11) months from the Commencement Date.\n"
            "4. After the lock-in period, either Party may terminate this Agreement by giving one (1) month’s notice.")
    assert rules(text) == []


def test_interest_before_due_date():
    text = ("4.2 The Client shall pay each invoice within 45 days of receipt of the invoice.\n"
            "4.3 Late payments carry interest at twelve per cent (12%) per annum after thirty (30) days from the invoice date.")
    assert rules(text) == ["scenario-interest"]
    assert rules(text.replace("after thirty (30) days from the invoice date", "from the due date")) == []


def test_no_periods_no_notes():
    assert rules("The Client shall pay the Fees. The Supplier may suspend the Services for non-payment.") == []


def test_check_document_includes_scenarios():
    flags = Engine().check_document(SERVICES)
    assert any(f["rule"] == "scenario-lockin" for f in flags)


def test_first_day_matches_exhaustive_search_and_has_no_two_year_cap():
    for start in range(48):
        for deadline in range(48):
            expected = next((d for d in range(49) if start < d <= deadline), None)
            assert scenarios._first_after(start, deadline) == expected
    assert scenarios._first_after(1095, 1460) == 1096
    assert scenarios._first_after(1095, 1095) is None


def test_periods_do_not_read_partial_or_conflicting_numbers():
    for token in ("twenty-one", "twenty one", "twenty-one (21)", "21 (twenty one)"):
        assert scenarios._periods(f"within {token} days")[0][0] == 21
    for token in ("thirty (15)", "15 (thirty)", "10–15", "1.5", "10000", "10 business"):
        assert not scenarios._periods(f"within {token} days")
