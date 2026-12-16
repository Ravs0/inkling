"""Guards on how sensible the corrections are (tests/bench): a change that makes Inkling dumber fails the build."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "bench"))

import pytest  # noqa: E402

brain = pytest.importorskip("inkling.brain")


def score(cases):
    from inkling.brain import proofread
    norm = lambda x: x.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')  # noqa: E731
    good, misses = 0, []
    for cat, text, ok in cases:
        out = proofread(text)
        if (norm(out) == norm(text)) if not ok else norm(out) in [norm(o) for o in ok]:
            good += 1
        else:
            misses.append((cat, text, out))
    return good / len(cases), misses


@pytest.fixture(scope="module", autouse=True)
def loaded():
    brain.load()
    if brain._nlp is None or brain._harper is None:
        pytest.skip("spaCy or Harper not installed: " + brain.load_error)


def test_tuned_set():
    import cases
    rate, misses = score(cases.CASES)
    assert rate >= 0.97, misses


def test_unseen_set():
    import holdout
    rate, misses = score(holdout.CASES)
    assert rate >= 0.95, misses


def test_never_contract_ifies_a_message():
    import cases
    import holdout
    for cat, text, ok in cases.CASES + holdout.CASES:
        if cat in ("casual", "noduty"):  # grammar may still be fixed; contract wording must not appear
            out = brain.proofread(text)
            for mark in ("shall", "(Indian Rupees", "INR ", " (1)", " (2)", " (3)", " (5)", " (30)"):
                assert (mark in out) == (mark in text), (text, out)
        if cat == "keep":
            assert brain.proofread(text).replace("’", "'") == text.replace("’", "'"), text


def test_rules_make_no_changes_to_clean_legal_prose():
    import corpus_fp
    from inkling import gec
    was = gec._tr
    gec._tr = None  # the rule layers alone: not one change
    try:
        assert corpus_fp.main() == 0
    finally:
        gec._tr = was


def test_neural_layer_rarely_touches_clean_legal_prose():
    import corpus_fp
    from inkling import gec
    if not gec.available():
        pytest.skip("neural grammar model not installed (tools/fetch_gec_model.py)")
    corpus_fp.CONTEXT = "contract"  # how documents are processed (Word, Ctrl+Alt+F, PDFs)
    assert corpus_fp.main() <= 6  # of 2,079 sentences; uncertain edits become suggestions instead


def test_neural_fixes_what_rules_miss():
    from inkling import gec
    if not gec.available():
        pytest.skip("neural grammar model not installed")
    out = brain.proofread("The tenant pay rent on 5th of every month and he not maintain the flat properly.")
    assert "pays" in out and "does not maintain" in out
