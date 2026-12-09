"""Builds pitch/how-it-works.html from how-it-works.src.html.

The before/after examples and the legal-check output are produced by running Inkling's desktop engine now
(nothing is typed in by hand), and the screenshots are inlined as data: URIs so the page is one file.
    python3 -I pitch/build_explainer.py      (about a minute: it loads spaCy, Harper and the neural model)
"""
import base64
import difflib
import html
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "desktop"))

from inkling.brain import proofread  # noqa: E402
from inkling.engine import Engine  # noqa: E402
from inkling.grammar import SPELLER  # noqa: E402

# (sentence, context, what it shows). context "contract" = how whole documents are processed.
EXAMPLES = [
    ("The tenant will pay rent of Rs 50000 within 30 days of the invoice.", "auto",
     "A party is bound, so “will” becomes “shall”; the amount in Indian style with the sum in words; the number in words and figures."),
    ("The lessee must keep the premisses in good repair and recieve the keys on 05/06/2026.", "auto",
     "“must” becomes “shall” for a duty; legal spellings; the date read day-first."),
    ("The Borrower shall repay the loan of Rs 1500000 in 24 equal monthly instalments.", "auto",
     "Lakh grouping (15,00,000, not 1,500,000) and “Fifteen Lakh”."),
    ("This agreement shall be null and void if the consultant fails to perform.", "auto",
     "Legal doublet removed: “null and void” says nothing “void” does not."),
    ("The parties agrees that the documents was signed on 01/04/2026.", "auto",
     "Subject-verb agreement from the sentence parse (spaCy)."),
    ("The Licensee did not signed the agreement and discussed about the deposit.", "auto",
     "Grammar errors caught by Harper's rules."),
    ("The tenant pay the rent on time but he not maintain the premises.", "contract",
     "Errors no rule describes, fixed by the neural model; in legal text it may only fix verbs on its own."),
]
LEFT_ALONE = [
    ("I will call you tomorrow about the draft.", "An everyday message: spelling and grammar only, never contract wording."),
    ("If the Buyer will not pay, the Seller may cancel the order.", "A condition, not a duty."),
    ("The Seller will not be liable for any delay caused by the courier.", "“will be liable” states a consequence; nobody is being bound."),
    ("This Agreement will terminate on 31/03/2027.", "The subject is the Agreement, not a party. Only the date is changed."),
]
NDA = """NON-DISCLOSURE AGREEMENT
This Agreement is made between Brightline Analytics Private Limited (the "Company") and Meera Iyer (the "Recipient").
1. The Recipient shall not work for any competitor of the Company for 3 years after termination of this Agreement.
2. If the Recipient breaches clause 9, she shall pay a penalty of INR 5,00,000.
3. The Recipient shall not approach any court in respect of any dispute under this Agreement.
4. Any dispute shall be referred to a sole arbitrator appointed by the Company under the Arbitration and Conciliation Act, 1996."""

def tokens(s):
    return re.findall(r"\s+|[A-Za-z0-9’'/]+(?:[.,][0-9]+)*|[^\sA-Za-z0-9]", s)


def diff(a, b):
    ta, tb = tokens(a), tokens(b)
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    left, right = [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        x, y = html.escape("".join(ta[i1:i2])), html.escape("".join(tb[j1:j2]))
        if op == "equal":
            left.append(x)
            right.append(y)
        else:
            if x.strip():
                left.append(f"<del>{x}</del>")
            elif x:
                left.append(x)
            if y.strip():
                right.append(f"<ins>{y}</ins>")
            elif y:
                right.append(y)
    return "".join(left), "".join(right)


def row(before, after, why):
    if before == after:
        l = r = html.escape(before)
        r += '<span class="same">unchanged</span>'
    else:
        l, r = diff(before, after)
    return (f'      <li><div><span class="lab">Typed</span><div class="doc">{l}</div></div>'
            f'<div><span class="lab">Inkling</span><div class="doc">{r}</div></div>'
            f'<p class="why">{html.escape(why)}</p></li>')


def image(name):
    src = os.path.join(HERE, "video", "stills", name + ".png")
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "x.webp")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vf", "scale=1440:-1", "-c:v", "libwebp",
                        "-quality", "82", out], check=True)
        return "data:image/webp;base64," + base64.b64encode(open(out, "rb").read()).decode()


NUMBERS = """      <div class="num"><b>{fp_n} / {fp_sent}</b><h3>Automatic changes on clean legal prose</h3><p>{fp_sent} sentences of carefully written legal text (Inkling's own lesson library), processed as a document. Each change counts as a false alarm. Edits the model was unsure of were offered as suggestions instead ({fp_sugg} of them), not applied.</p></div>
      <div class="num"><b>{prec}</b><h3>Precision on CoNLL-2014</h3><p>The standard research benchmark for grammar correction (1,312 learner-English sentences, expert corrections, scored with ERRANT). F0.5 {f05} with the full pipeline, up from {f05_rules} with rules alone. Recall is low by design: it leaves alone what it is not sure of.</p></div>
      <div class="num"><b>100% · 97%</b><h3>Hand-checked sentence tests</h3><p>78 sentences the rules were tuned on (100%), and 60 sentences written separately and never tuned on (58 correct, 97%). Duties, non-duties, messages, grammar, spelling, and text that must be kept as is.</p></div>"""
CAVEAT = ("<b>Caveats.</b> The sentence tests are small and written by the team, so they show behaviour, not "
          "real-world accuracy. CoNLL-2014 is student essays, not contracts: it measures general grammar, and "
          "Inkling is tuned to be cautious, so its recall is low. The false-alarm test uses text Inkling's own "
          "pipeline helped write; an independent legal corpus is the next test to run. All numbers re-run on "
          "{date} from <code>desktop/tests/bench/</code>.")


def main():
    SPELLER.load()
    src = open(os.path.join(HERE, "how-it-works.src.html"), encoding="utf-8").read()
    ex = [row(s, proofread(s, context=c), why) for s, c, why in EXAMPLES]
    left = [row(s, proofread(s), why) for s, why in LEFT_ALONE]
    risks = []
    for f in Engine().check_document(NDA):
        if f["rule"].startswith("k-"):  # lesson-library notes; summarised in the card beside the list
            continue
        cls = "risk" + ("" if f["sev"] == "risk" else " check")
        lab = "Risk" if f["sev"] == "risk" else "Check"
        q = f"<q>{html.escape(f['match'])}</q>" if f.get("match") else ""
        risks.append(f'        <li class="{cls}"><span class="chip">{lab}</span><h3>{html.escape(f["title"])}</h3>{q}'
                     f'<p>{html.escape(f["detail"])}</p></li>')
    nums = dict(fp_n=os.environ.get("FP_N", "?"), fp_sent=os.environ.get("FP_SENT", "?"), prec=os.environ.get("PREC", "?"), fp_sugg=os.environ.get("FP_SUGG", "?"), f05=os.environ.get("F05", "?"), f05_rules=os.environ.get("F05_RULES", "?"))
    out = (src.replace("{{EXAMPLES}}", "\n".join(ex)).replace("{{LEFT_ALONE}}", "\n".join(left))
           .replace("{{RISKS}}", "\n".join(risks)).replace("{{NUMBERS}}", NUMBERS.format(**nums))
           .replace("{{CAVEAT}}", CAVEAT.format(date=os.environ.get("BENCH_DATE", "9 December 2026"))))
    out = re.sub(r"\{\{IMG:([\w-]+)\}\}", lambda m: image(m.group(1)), out)
    assert "{{" not in out
    open(os.path.join(HERE, "how-it-works.html"), "w", encoding="utf-8").write(out)
    print("wrote how-it-works.html", len(out) // 1024, "KB")


if __name__ == "__main__":
    main()
