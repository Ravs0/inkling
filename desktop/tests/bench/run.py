"""Score Inkling's corrections against tests/bench/cases.py.   python tests/bench/run.py [--show]"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
import cases  # noqa: E402
import holdout  # noqa: E402


def correct(text):
    try:
        from inkling.brain import proofread
        return proofread(text)
    except ImportError:  # before the brain existed: the rule engine, whole sentence at once
        from inkling.engine import Engine
        e = Engine()
        return e.fix_typed(text + " ", True, True)[0].rstrip()


def main():
    show = "--show" in sys.argv
    if "--margin" in sys.argv:
        from inkling import gec
        gec.MARGIN = float(sys.argv[sys.argv.index("--margin") + 1])
    CASES = holdout.CASES if "--holdout" in sys.argv else cases.CASES
    from inkling.grammar import SPELLER
    SPELLER.load()
    by_cat, bad = {}, []
    for cat, text, ok in CASES:
        norm = lambda x: x.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')  # noqa: E731
        out = correct(text)
        good = norm(out) == norm(text) if not ok else norm(out) in [norm(o) for o in ok]
        by_cat.setdefault(cat, [0, 0])
        by_cat[cat][0] += good
        by_cat[cat][1] += 1
        if not good:
            bad.append((cat, text, out, ok))
    total = sum(v[0] for v in by_cat.values())
    print(f"overall {total}/{len(CASES)} ({100 * total / len(CASES):.0f}%)")
    for cat, (g, n) in by_cat.items():
        print(f"  {cat:9} {g}/{n}")
    if show:
        for cat, text, out, ok in bad:
            print(f"\n[{cat}] {text}\n   got:  {out}\n   want: {ok[0] if ok else '(unchanged)'}")
    return total


if __name__ == "__main__":
    main()
