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
        if cat in ("casual", "keep", "noduty"):
            assert brain.proofread(text).replace("’", "'") == text.replace("’", "'"), text


def test_no_false_alarms_on_clean_legal_prose():
    import corpus_fp
    assert corpus_fp.main() == 0
