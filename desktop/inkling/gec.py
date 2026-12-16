"""Neural grammar correction, on this computer: the errors rules can't see.

The model is Unbabel's T5-small grammatical-error-correction model (Apache-2.0; the recipe from Google's "A Simple
Recipe for Multilingual Grammatical Error Correction", Rothe et al. 2021), converted to CTranslate2 int8 (60 MB) by
tools/fetch_gec_model.py. It runs on the CPU in about 50 ms a sentence, never online.

A neural model rewrites freely, and a contract can't afford that. So its output is never used as it is: it is
compared with the original word by word, and only small grammatical edits are kept (verb forms, articles,
prepositions, plurals, pronoun forms, word order of a few function words). Anything touching numbers, names,
defined terms, legal vocabulary or "shall/may/must/will" is thrown away, content words are never dropped, and
if the model changed too much of the sentence, nothing is taken at all.
"""
from __future__ import annotations

import difflib
import logging
import os
import re
import sys
import threading
import traceback
import time
from collections import OrderedDict

log = logging.getLogger("inkling")
HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIRS = [os.path.join(HERE, "models", "gec-t5-small"),
              os.path.join(getattr(sys, "_MEIPASS", HERE), "inkling", "models", "gec-t5-small")]

_tr = None
_sp = None
_lock = threading.Lock()
_tried = False
load_error = ""


def load():
    global _tr, _sp, _tried, load_error
    with _lock:
        if _tried:
            return _tr is not None
        _tried = True
        path = next((p for p in MODEL_DIRS if os.path.exists(os.path.join(p, "model.bin"))), None)
        if path is None:
            load_error = "model not installed (tools/fetch_gec_model.py)"
            return False
        try:
            import ctranslate2
            import sentencepiece
            # For short interactive requests, thread coordination dominates on macOS.
            threads = 1 if sys.platform == "darwin" else max(1, min(4, (os.cpu_count() or 2) // 2))
            _tr = ctranslate2.Translator(path, device="cpu", compute_type="int8",
                                         inter_threads=1, intra_threads=threads)
            _sp = sentencepiece.SentencePieceProcessor(model_file=os.path.join(path, "spiece.model"))
        except Exception as e:
            _tr = None
            load_error = f"{e.__class__.__name__}: {e}"
            load_error += "\n" + traceback.format_exc()
            log.info("neural grammar unavailable: %s", load_error)
        return _tr is not None


def available():
    return _tr is not None


BEAM = 2


# The model's answers are deterministic, and a writer's paragraph is read again each time a sentence in it ends,
# so answers are remembered (most recently used first). Thread-safe: the translator itself is.
_memo: "OrderedDict" = OrderedDict()
_memo_lock = threading.Lock()
MEMO_SIZE = 20_000


def _store(key, value):
    with _memo_lock:
        _memo[key] = value
        _memo.move_to_end(key)
        while len(_memo) > MEMO_SIZE:
            _memo.popitem(last=False)


def raw(sentences, beam=None):
    """The model's corrections, one per sentence (unfiltered)."""
    if not load():
        return list(sentences)
    beam = beam or BEAM
    out, todo = [], {}
    with _memo_lock:
        for s in sentences:
            key = ("raw", s, beam)
            if key in _memo:
                _memo.move_to_end(key)
                out.append(_memo[key])
            else:
                out.append(None)
                todo[s] = None
    if todo:
        got = dict(zip(todo, _batcher.run(list(todo), beam)))
        for s, v in got.items():
            _store(("raw", s, beam), v)
        out = [got[s] if o is None else o for s, o in zip(sentences, out)]
    return out


def _translate(sentences, beam):
    toks = [_sp.encode("gec: " + s, out_type=str)[:180] + ["</s>"] for s in sentences]
    res = _tr.translate_batch(toks, beam_size=beam, max_decoding_length=200, max_batch_size=64)
    return [_sp.decode(r.hypotheses[0]) for r in res]


class _Batcher:
    """Sentences asked for at about the same time (several paragraphs of one document, or several people typing
    on a server) go through the model together: one batch of 24 sentences costs about as much as two alone."""
    WAIT = 0.004  # seconds to wait for company once the model is free

    def __init__(self):
        self.cv = threading.Condition()
        self.queue = []  # (sentences, beam, slot)
        self.busy = False

    def run(self, sentences, beam):
        slot = {"done": False}
        with self.cv:
            self.queue.append((list(sentences), beam, slot))
            while not slot["done"]:
                if not self.busy:  # nobody is running the model: this caller does, for everyone waiting
                    self.busy = True
                    self.cv.release()
                    try:
                        time.sleep(self.WAIT)
                        self._drain()
                    finally:
                        self.cv.acquire()
                        self.busy = False
                        self.cv.notify_all()
                else:
                    self.cv.wait(0.5)
        if "error" in slot:
            raise slot["error"]
        return slot["out"]

    def _drain(self):
        with self.cv:
            jobs, self.queue = self.queue, []
        for beam in {b for _, b, _ in jobs}:
            mine = [j for j in jobs if j[1] == beam]
            uniq = list(dict.fromkeys(s for ss, _, _ in mine for s in ss))
            try:
                got = dict(zip(uniq, _translate(uniq, beam)))
                for ss, _, slot in mine:
                    slot["out"] = [got[s] for s in ss]
            except Exception as e:  # noqa: BLE001  (handed to the callers)
                for _, _, slot in mine:
                    slot["error"] = e
            with self.cv:
                for _, _, slot in mine:
                    slot["done"] = True
                self.cv.notify_all()


_batcher = _Batcher()


# ------------------------------------------------------------------ guardrails
FUNCTION = set("""a an the this that these those to of in on at by for with from into onto about as than then
is are was were be been being am has have had do does did not n't no
he she it they them their there theirs its it's his her him we us our you your i me my mine who whom whose which
and or but nor so if also any some each every all both either neither one ones
can could would should might shall will may must
up out over under after before upon off down""".split())
REWRITE = 0.5  # if the model changed more than this share of the words, it rewrote the sentence: take nothing
MODALS = {"shall", "may", "must", "will", "would", "should", "can", "could", "might", "need", "dare", "ought"}
TOKEN = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?|\d[\d,./]*|[^\w\s]")


def _tokens(s):
    return [(m.group(0), m.start(), m.end()) for m in TOKEN.finditer(s)]


PREPOSITIONS = {"at", "in", "on", "of", "to", "for", "by", "with", "from", "into", "onto", "about", "under", "upon", "as"}
TENSE_PAIRS = {frozenset(p) for p in (("is", "was"), ("are", "were"), ("has", "had"), ("have", "had"), ("does", "did"), ("do", "did"))}


def _lemma(w):
    """The dictionary form of a word (spaCy's lemmatizer when loaded), so "went" and "gone" both give "go"."""
    try:
        from . import brain
        doc = brain.parse(w)
        if doc is not None:
            return doc[0].lemma_.lower()
    except Exception:
        pass
    return w.lower().rstrip("s")


def _similar(a, b):
    """Another form of the same word ("agrees"/"agree", "problem"/"problems", "went"/"gone"), not a different word."""
    if a.lower() == b.lower():
        return True
    return _lemma(a) == _lemma(b)


def _protected(words, legal):
    for w in words:
        lw = w.lower()
        if any(ch.isdigit() for ch in w) or lw in legal or w in ("“", "”", '"', "(", ")", "[", "]"):
            return True
    return False


def safe_edits(orig, new, legal=frozenset(), contract=False):
    """Edits [(start, end, replacement)] on orig that are safe to take from the model's version `new`."""
    a, b = _tokens(orig), _tokens(new)
    wa, wb = [t[0] for t in a], [t[0] for t in b]
    sm = difflib.SequenceMatcher(None, [w.lower() for w in wa], [w.lower() for w in wb], autojunk=False)
    ops = [op for op in sm.get_opcodes() if op[0] != "equal"]
    changed = sum(max(i2 - i1, j2 - j1) for _, i1, i2, j1, j2 in ops)
    if not ops or changed > max(3, REWRITE * len(wa)):
        return []  # nothing, or a rewrite: take none of it
    out = []
    for tag, i1, i2, j1, j2 in ops:
        o, n = wa[i1:i2], wb[j1:j2]
        if len(o) > 3 or len(n) > 3:
            continue
        if _protected(o, legal) or _protected(n, legal):
            continue
        if any(w.lower() in MODALS for w in o) != any(w.lower() in MODALS for w in n):
            continue  # adding or removing shall/may/must/will is a drafting decision, not grammar
        if any(w[0].isupper() and (k + i1) > 0 for k, w in enumerate(o)) and [w.lower() for w in o] != [w.lower() for w in n]:
            continue  # names and defined terms
        if any(w[0].isupper() and w.lower() not in FUNCTION for w in n) and not o:
            continue
        punct_o = [w for w in o if not w[0].isalnum()]
        punct_n = [w for w in n if not w[0].isalnum()]
        if (punct_o or punct_n) and (contract or set(punct_o + punct_n) - {","}):
            continue  # commas in a contract can move meaning; other punctuation is the rules' job
        words_o = [w for w in o if w[0].isalnum()]
        words_n = [w for w in n if w[0].isalnum()]
        if tag == "delete" and any(w.lower() not in FUNCTION for w in words_o):
            continue  # never drop a content word
        if tag == "insert" and any(w.lower() not in FUNCTION for w in words_n):
            continue  # never add a content word
        if tag == "replace":
            content_o = [w for w in words_o if w.lower() not in FUNCTION]
            content_n = [w for w in words_n if w.lower() not in FUNCTION]
            if len(content_o) != len(content_n) or not all(_similar(x, y) for x, y in zip(content_o, content_n)):
                continue  # only another form of the same word ("agrees" -> "agree", "problem" -> "problems")
        lo, ln = [w.lower() for w in words_o], [w.lower() for w in words_n]
        nxt = wa[i2] if i2 < len(wa) else ""
        if (set(lo) | set(ln)) & PREPOSITIONS and nxt[:1].isupper():
            continue  # "seated at Mumbai", "residing at Jaipur": prepositions before names stay as written
        if contract and len(lo) == 1 and len(ln) == 1 and frozenset((lo[0], ln[0])) in TENSE_PAIRS:
            continue  # "This Agreement is made": the tense of a contract is the drafter's choice
        # map back to character offsets in the original, keeping its spacing
        if i1 < i2:
            start, end = a[i1][1], a[i2 - 1][2]
            rep = _join(b[j1:j2])
        else:  # insertion before token i1
            if i1 < len(a):
                start = end = a[i1][1]
                rep = _join(b[j1:j2]) + " "
            else:
                start = end = a[-1][2]
                rep = " " + _join(b[j1:j2])
        if tag == "delete":  # swallow one neighbouring space
            if end < len(orig) and orig[end] == " ":
                end += 1
            elif start > 0 and orig[start - 1] == " ":
                start -= 1
        if start == 0 and rep and orig[:1].isupper():
            rep = rep[:1].upper() + rep[1:]
        out.append((start, end, rep))
    return out


MARGIN = 1.0  # how much more likely (log-probability) a sentence must be with an edit than without it
MARGIN_CONTRACT = 4.0  # contract language: the model learnt on learners' essays, so ask for much more certainty


def gains(sentence, edits):
    """How much more likely the model finds the sentence with each edit alone (log-probability), edit by edit."""
    if not edits or not load():
        return []
    key = ("gains", sentence, tuple(tuple(e) for e in edits))
    with _memo_lock:
        if key in _memo:
            _memo.move_to_end(key)
            return list(_memo[key])
    src = _sp.encode("gec: " + sentence, out_type=str)[:180] + ["</s>"]
    variants = [sentence] + [sentence[:a] + rep + sentence[b:] for a, b, rep in edits]
    res = _tr.score_batch([src] * len(variants), [_sp.encode(v, out_type=str)[:200] for v in variants])
    base = sum(res[0].log_probs)
    out = [sum(r.log_probs) - base for r in res[1:]]
    _store(key, out)
    return list(out)


def confident(sentence, edits, margin=None):
    """Keep only the edits the model is clearly sure about: score the sentence with each edit alone against the
    sentence as written, and keep an edit only if it raises the log-probability by at least MARGIN."""
    if not edits or not load():
        return edits
    src = _sp.encode("gec: " + sentence, out_type=str)[:180] + ["</s>"]
    variants = [sentence] + [sentence[:a] + rep + sentence[b:] for a, b, rep in edits]
    tgts = [_sp.encode(v, out_type=str)[:200] for v in variants]
    res = _tr.score_batch([src] * len(tgts), tgts)
    base = sum(res[0].log_probs)
    need = MARGIN if margin is None else margin
    return [e for e, r in zip(edits, res[1:]) if sum(r.log_probs) - base >= need]


def _join(toks):
    s = ""
    for w, st, en in toks:
        if s and (w[0].isalnum() or w in ("(", "“")) and not s.endswith(("(", "“")):
            s += " "
        s += w
    return s
