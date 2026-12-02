"""False alarms on clean legal prose: every change the grammar layer would make to Inkling's own lesson texts
(written carefully, so each change counts as a false alarm).   python tests/bench/corpus_fp.py [--show]"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)


def corpus():
    texts = []

    def walk(x):
        if isinstance(x, str):
            if len(x.split()) > 6:
                texts.append(x)
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for f in sorted(glob.glob(os.path.join(ROOT, "inkling", "knowledge", "*.json"))):
        with open(f, encoding="utf-8") as fh:
            walk(json.load(fh))
    with open(os.path.join(ROOT, "inkling", "drafting_lessons.md"), encoding="utf-8") as fh:
        texts += [l for l in fh.read().splitlines() if len(l.split()) > 6]
    return texts


SUGGEST = []
CONTEXT = sys.argv[sys.argv.index("--context") + 1] if "--context" in sys.argv else "auto"


def main():
    from inkling import brain, gec
    brain.load()
    if "--margin" in sys.argv:
        gec.MARGIN = float(sys.argv[sys.argv.index("--margin") + 1])
    n_sent, hits = 0, []
    for t in corpus():
        _, edits = brain.understand(t, context=CONTEXT)
        n_sent += len(brain.sentences(t))
        for e in edits:
            if e.rule == "suggest":
                SUGGEST.append(e)
            elif e.rule != "shall":
                hits.append((e.rule, t[e.start:e.end], e.text, t[max(0, e.start - 40):e.end + 25]))
    print(f"{len(hits)} changes in {n_sent} sentences of clean legal prose ({len(SUGGEST)} suggestions offered, not applied)")
    if "--show" in sys.argv:
        for r, a, b, ctx in hits:
            print(f"  {r:22} {a!r} -> {b!r}   …{ctx}…")
    return len(hits)


if __name__ == "__main__":
    main()
