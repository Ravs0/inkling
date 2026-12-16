"""Grammar correction quality on the CoNLL-2014 shared-task test set (1,312 learner-English sentences, two expert
annotators), scored with ERRANT the way research systems are scored: precision, recall and F0.5 on edits.

    python tests/bench/conll.py path/to/official-2014.combined.m2 [--limit N] [--show N]

The data isn't redistributed here: download it from https://www.comp.nus.edu.sg/~nlp/conll14st.html
"""
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def read_m2(path):
    out, cur = [], None
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("S "):
            cur = {"src": line[2:], "edits": {}}
            out.append(cur)
        elif line.startswith("A ") and cur is not None:
            span, etype, cor, _, _, ann = line[2:].split("|||")
            a, b = map(int, span.split())
            if etype == "noop":
                cur["edits"].setdefault(int(ann), set())
                continue
            cur["edits"].setdefault(int(ann), set()).add((a, b, cor))
    return out


BY = {}


def main():
    path = sys.argv[1]
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 0
    mode = sys.argv[sys.argv.index("--mode") + 1] if "--mode" in sys.argv else "brain"
    import errant
    from nltk.tokenize import TreebankWordTokenizer
    from sacremoses import MosesDetokenizer
    from inkling import brain
    from inkling.engine import Engine
    brain.load()
    if "--order" in sys.argv:
        brain.ORDER = sys.argv[sys.argv.index("--order") + 1]
    if "--margin" in sys.argv:
        from inkling import gec as _g2
        _g2.MARGIN = float(sys.argv[sys.argv.index("--margin") + 1])
    if "--beam" in sys.argv:
        from inkling import gec as _g
        _g.BEAM = int(sys.argv[sys.argv.index("--beam") + 1])
    if "--rewrite" in sys.argv:
        from inkling import gec
        gec.REWRITE = float(sys.argv[sys.argv.index("--rewrite") + 1])
    ann = errant.load("en")
    detok, tok = MosesDetokenizer("en"), TreebankWordTokenizer()
    data = read_m2(path)[:limit]
    tp = fp = fn = 0
    shown, t0 = 0, time.time()
    for item in data:
        src = item["src"]
        text = detok.detokenize(src.split())
        eng = Engine()
        if mode == "raw":
            from inkling import gec
            hyp = " ".join(gec.raw([x for _, x in brain.sentences(text)]))
        elif mode == "rules":
            hyp = eng.apply(text, {"typing": False, "doc": True, "skip_groups": brain.DRAFTING_GROUPS}, [])
        else:
            hyp = brain.proofread(text, eng, "auto")
        hyp = hyp.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
        hyp_tok = " ".join(tok.tokenize(hyp)).replace(" n't", " n't")
        hyp_tok = re.sub(r"\s+", " ", hyp_tok)
        o = ann.parse(src, tokenise=False)
        c = ann.parse(hyp_tok, tokenise=False)
        mine = {(e.o_start, e.o_end, e.c_str) for e in ann.annotate(o, c)}
        best = None
        for a, gold in (item["edits"] or {0: set()}).items():
            t, f, n = len(mine & gold), len(mine - gold), len(gold - mine)
            score = (t, -f - n)
            if best is None or score > best[0]:
                best = (score, t, f, n)
        _, t, f, n = best
        tp, fp, fn = tp + t, fp + f, fn + n
        if "--by-rule" in sys.argv and mode == "brain":
            gold_any = set().union(*item["edits"].values()) if item["edits"] else set()
            fx = []
            brain.proofread(text, Engine(), "auto", fx)
            for x in fx:
                key = x.rule.split("|")[0]
                good = any(g[2].lower() == x.after.lower() or (x.after.lower() in g[2].lower().split()) for g in gold_any)
                BY.setdefault(key, [0, 0])[0 if good else 1] += 1
        if show and f and shown < show:
            shown += 1
            print(f"  FP? {text}\n   -> {hyp}")
    p = tp / (tp + fp) if tp + fp else 0
    r = tp / (tp + fn) if tp + fn else 0
    f05 = 1.25 * p * r / (0.25 * p + r) if p + r else 0
    for k, (g, b) in sorted(BY.items(), key=lambda kv: -sum(kv[1])):
        print(f"   {k:28} matches an expert edit {g:4}   doesn't {b:4}")
    print(f"{mode}: {len(data)} sentences, {time.time() - t0:.0f} s  TP {tp} FP {fp} FN {fn}  P {p:.3f} R {r:.3f} F0.5 {f05:.3f}")


if __name__ == "__main__":
    main()
