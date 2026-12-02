"""Live corrections and formatting inside Microsoft Word, through Word's own automation interface.

Instead of retyping text with simulated keys (fragile in Word), Inkling edits
the document directly:

* A moment after each key you press, it reads the paragraph up to your cursor,
  corrects the finished words, and replaces only the characters that changed.
  Your cursor stays put and Word's Ctrl+Z undoes any fix.
* When you move to a new paragraph (press Enter), it formats the document:
  Times New Roman 12, justified, the title centred, numbered bold headings,
  clauses numbered 1.1 / (a) with hanging indents, and defined terms in bold.
  Only paragraphs that need it are touched, so it stays quick.
"""
from __future__ import annotations

import difflib
import logging
import re
import time

from .engine import Fix

log = logging.getLogger("inkling")

BOUNDARY = set(" .,;:!?)]”’\"'\t")
WORD_DOES_ITSELF = ("q1", "q2", "a1", "a2", "a3", "spell2")  # smart quotes (Word's AutoFormat) and spelling (Word's dictionary, see _spell)
OWN_PREFIX = re.compile(r"^(\d{1,2}\.(\d{1,2})?|\(([a-z]{1,4}|[ivx]{1,6})\)|[A-Z]\.)\t")
LAYOUT = {
    # kind: (alignment, left indent pt, first-line indent pt, bold, caps, size, space before, space after)
    "t": (1, 0, 0, True, True, 14, 0, 18),
    "h": (0, 36, -36, True, True, 12, 12, 6),
    "c": (3, 36, -36, False, False, 12, 0, 6),
    "r": (3, 36, -36, False, False, 12, 0, 6),
    "s": (3, 72, -36, False, False, 12, 0, 4),
    "p": (3, 0, 0, False, False, 12, 0, 6),
    "sig": (0, 0, 0, False, False, 12, 0, 2),
    "e": (3, 0, 0, False, False, 12, 0, 0),
}


def _distance(a, b):
    """Edit distance with transpositions (teh → the counts as one)."""
    prev2, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if prev2 and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[-1]


def _apply_diff(doc, start, old, new):
    """Replace only the changed stretches of `old` (which starts at `start`) so it reads `new`."""
    ops = difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
    for tag, i1, i2, j1, j2 in reversed(ops):
        if tag != "equal":
            doc.Range(start + i1, start + i2).Text = new[j1:j2]


class WordLive:
    def __init__(self, engine, lock, on_fix=None, on_flags=None, word=None):
        self.engine, self.lock = engine, lock
        self.on_fix, self.on_flags = on_fix, on_flags
        self._word = word          # tests pass their own Word instance
        self.applied: dict = {}    # document -> list of (kind, num) last applied per paragraph
        self.based: set = set()    # documents whose base style has been set
        self.last_para = None
        self.last_fix = None
        self.last_snap = None
        self.spell_hist: dict = {}
        self.seen_flags: set = set()

    # ------------------------------------------------------------ plumbing
    def word(self):
        if self._word is not None:
            return self._word
        import win32com.client as wc
        return wc.GetActiveObject("Word.Application")

    def _doc_sel(self):
        w = self.word()
        if w.Documents.Count == 0:
            return None, None, None
        return w, w.ActiveDocument, w.Selection

    # ------------------------------------------------------------ as you type
    def check(self):
        """Fix finished words in the paragraph you're typing. Returns True if the paragraph changed."""
        try:
            w, doc, sel = self._doc_sel()
            if doc is None or sel.Start != sel.End or sel.Information(12):  # skip tables
                return False
            para = sel.Paragraphs(1).Range
            pstart, cur = para.Start, sel.Start
            key = (doc.FullName, pstart, doc.Paragraphs.Count)
            moved = self.last_para is not None and (self.last_para[0] != key[0] or self.last_para[1] != pstart or self.last_para[2] != key[2])
            self.last_para = key
            # Only edit while you've paused: if the cursor or document length changed since the last look,
            # you're still typing, and an edit now would race your keystrokes.
            snap = (doc.FullName, cur, doc.Content.End)
            paused = snap == self.last_snap
            self.last_snap = snap
            if not paused:
                return moved
            pre = doc.Range(pstart, cur).Text if cur > pstart else ""
            # Only finished words count: everything up to the last space or punctuation before the cursor.
            # The word you're in the middle of is left alone until you finish it.
            cut = max((i for i, ch in enumerate(pre) if ch in BOUNDARY), default=-1) + 1
            if cut:
                m = OWN_PREFIX.match(pre)
                base = m.end() if m else 0
                body = pre[base:cut] if cut > base else ""
            if cut and body.strip():
                # Ordinary spelling, using Word's own dictionary (Inkling's rules only know legal words).
                sfix, d = self._spell(w, doc, pstart + base, pstart + cut)
                if sfix:
                    cur += d
                    cut += d
                    if sel.Start < cur:  # only ever move the cursor forward, back to where you were
                        sel.SetRange(cur, cur)
                    pre = doc.Range(pstart, cur).Text
                    body = pre[base:cut]
                    if self.on_fix:
                        self.on_fix(sfix)
                lf = self.last_fix
                if lf and lf["at"] == pstart + base and body.startswith(lf["old"]) and not body.startswith(lf["new"]):
                    # You pressed Ctrl+Z on Inkling's last fix: respect that and don't make it again.
                    with self.lock:
                        for f in lf["fixes"]:
                            self.engine.ignore.add(f.key)
                    self.last_fix = None
                    return moved
                with self.lock:
                    new, fixes = self.engine.fix_typed(body, True, typing=True, skip=WORD_DOES_ITSELF, context="contract", neural=True)
                    flags = self.engine.check(new) if re.search(r"[.;]", body) else []
                if new != body and doc.Range(pstart + base, pstart + cut).Text == body:
                    _apply_diff(doc, pstart + base, body, new)
                    self.last_fix = {"at": pstart + base, "old": body, "new": new, "fixes": fixes}
                    # Word can drop the cursor in front of an edit that touches it; put it back where you were.
                    want = cur + len(new) - len(body)
                    if sel.Start < want:  # only ever move the cursor forward, back to where you were
                        sel.SetRange(want, want)
                    self.last_snap = (doc.FullName, sel.Start, doc.Content.End)
                    if fixes and self.on_fix:
                        self.on_fix(fixes)
                fresh = [f for f in flags if f["sev"] in ("risk", "check") and (f["rule"], f["match"][:40]) not in self.seen_flags]
                for f in fresh:
                    self.seen_flags.add((f["rule"], f["match"][:40]))
                if fresh and self.on_flags:
                    self.on_flags(fresh)
            return moved
        except Exception as e:  # Word busy (a dialog, or mid-keystroke): try again on the next key
            if "rejected" not in str(e).lower():
                log.info("word check skipped: %s", e.__class__.__name__)
            return False

    def _spell(self, w, doc, start, end):
        """Correct misspelt finished words in [start, end) with Word's top suggestion. Returns (fixes, length change)."""
        try:
            errs = doc.Range(start, end).SpellingErrors
            items = [(errs(i).Start, errs(i).Text) for i in range(1, min(errs.Count, 10) + 1)]
        except Exception:
            return [], 0
        fixes, delta, now = [], 0, time.monotonic()
        for s, word in reversed(items):
            t = word.strip()
            # leave names, acronyms, numbers and very short words alone
            if len(t) < 3 or not t.isalpha() or t[0].isupper():
                continue
            key = "wspell|" + t.lower()
            if key in self.engine.ignore:
                continue
            hist = (doc.FullName, s, t.lower())
            if now - self.spell_hist.get(hist, -99) < 60:  # same fix undone and redone: you meant it
                self.engine.ignore.add(key)
                continue
            try:
                sug = w.GetSpellingSuggestions(t)
                best = sug(1).Name if sug.Count else ""
            except Exception:
                best = ""
            if not best or best.lower() == t.lower() or len(best.split()) > 2 or _distance(t.lower(), best.lower()) > 2:
                continue
            rng = doc.Range(s, s + len(t))
            if rng.Text != t:
                continue
            rng.Text = best
            self.spell_hist[hist] = now
            delta += len(best) - len(t)
            fixes.append(Fix("wspell", "spelling", t, best, "Spelling", key))
        return fixes, delta

    # ------------------------------------------------------------ formatting
    def _base_style(self, doc):
        if doc.FullName in self.based:
            return
        st = doc.Styles(-1)  # Normal
        st.Font.Name = "Times New Roman"
        st.Font.Size = 12
        st.ParagraphFormat.Alignment = 3
        st.ParagraphFormat.SpaceAfter = 6
        st.ParagraphFormat.LineSpacingRule = 0  # single
        self.based.add(doc.FullName)

    def format_document(self):
        """Tidy and format every finished paragraph; leaves the one you're typing alone."""
        try:
            w, doc, sel = self._doc_sel()
            if doc is None or doc.Tables.Count:
                return 0
            if self.last_snap != (doc.FullName, sel.Start, doc.Content.End):
                return -1  # you're mid-typing; try again in a moment
            raw = doc.Content.Text.split("\r")
            if raw and raw[-1] == "":
                raw = raw[:-1]
            n = doc.Paragraphs.Count
            if len(raw) != n or n > 1500:
                return 0
            cur_idx = doc.Range(0, sel.Start).Text.count("\r")
            bodies = []
            for t in raw:
                m = OWN_PREFIX.match(t)
                bodies.append(t[m.end():] if m else t)
            with self.lock:
                texts, kinds, nums, fixes = self.engine.process_document(bodies)
            rec = w.UndoRecord
            rec.StartCustomRecord("Inkling formatting")
            try:
                self._base_style(doc)
                applied = self.applied.setdefault(doc.FullName, [])
                touched = 0
                for i in range(n - 1, -1, -1):
                    if i == cur_idx:
                        continue
                    old = raw[i]
                    m = OWN_PREFIX.match(old)
                    cur_prefix = old[:m.end()] if m else ""
                    body, want = old[len(cur_prefix):], texts[i]
                    prefix = (nums[i] + "\t") if nums[i] else ""
                    k = kinds[i]
                    state = (k, nums[i])
                    if body.replace("\t", " ").strip() == want.strip() and cur_prefix == prefix and i < len(applied) and applied[i] == state:
                        continue
                    p = doc.Paragraphs(i + 1)
                    start = p.Range.Start
                    if p.Range.ListFormat.ListType:
                        p.Range.ListFormat.RemoveNumbers()
                        start = p.Range.Start
                    if body.replace("\t", " ").strip() != want.strip():
                        _apply_diff(doc, start + len(cur_prefix), body, want)
                    if cur_prefix != prefix:
                        doc.Range(start, start + len(cur_prefix)).Text = prefix
                    self._layout(doc, doc.Paragraphs(i + 1), k, prefix + want)
                    while len(applied) <= i:
                        applied.append(None)
                    applied[i] = state
                    touched += 1
                # the paragraph you're on inherits formatting from the one above (e.g. a bold heading):
                # give a fresh empty paragraph plain clause formatting instead
                if cur_idx < n and not raw[cur_idx].strip():
                    prev = next((kinds[j] for j in range(cur_idx - 1, -1, -1) if kinds[j] != "e"), "p")
                    nk = "sig" if prev == "sig" else ("p" if prev in ("t", "p") else ("s" if prev == "s" else "c"))
                    self._layout(doc, doc.Paragraphs(cur_idx + 1), nk, "")
                del applied[n:]
                # remember the finished paragraphs, for redrafting in legal language
                self.finished = [(texts[i], kinds[i], nums[i]) for i in range(n) if i != cur_idx]
                self.context = "\n".join(texts)
            finally:
                rec.EndCustomRecord()
            return touched
        except Exception as e:
            if "rejected" not in str(e).lower():
                log.info("word format skipped: %s", e.__class__.__name__)
            return 0

    # ------------------------------------------------------------ legal redrafting
    def redraft_candidates(self, done: set):
        """Finished clauses worth redrafting: body text, clause number, and a key to avoid repeats."""
        from .legal_ai import digest
        out = []
        for text, kind, num in getattr(self, "finished", []):
            if kind in ("c", "p", "r", "s") and len(text.split()) >= 6 and "[" not in text[:1]:
                key = digest(text)
                if key not in done:
                    out.append({"text": text, "num": num, "key": key, "context": getattr(self, "context", "")})
        return out

    def apply_redraft(self, old: str, new: str):
        """Swap a finished paragraph's wording for the redraft. Returns 'ok', 'busy' (you're typing) or 'gone'."""
        try:
            w, doc, sel = self._doc_sel()
            if doc is None:
                return "gone"
            if self.last_snap != (doc.FullName, sel.Start, doc.Content.End):
                return "busy"
            cur_idx = doc.Range(0, sel.Start).Text.count("\r")
            raw = doc.Content.Text.split("\r")
            target = " ".join(old.split())
            for i, t in enumerate(raw):
                m = OWN_PREFIX.match(t)
                body = t[m.end():] if m else t
                if i != cur_idx and " ".join(body.split()) == target:
                    p = doc.Paragraphs(i + 1)
                    start = p.Range.Start + (m.end() if m else 0)
                    rec = w.UndoRecord
                    rec.StartCustomRecord("Inkling: legal wording")
                    try:
                        _apply_diff(doc, start, body, new)
                        full = (t[:m.end()] if m else "") + new
                        for mm in re.finditer(r"“[A-Z][^“”]{0,60}”", full):
                            doc.Range(p.Range.Start + mm.start(), p.Range.Start + mm.end()).Font.Bold = True
                    finally:
                        rec.EndCustomRecord()
                    self.last_snap = (doc.FullName, sel.Start, doc.Content.End)
                    return "ok"
            return "gone"
        except Exception as e:
            log.info("legal redraft not applied: %s", e.__class__.__name__)
            return "busy"

    @staticmethod
    def _layout(doc, p, k, full):
        align, left, first, bold, caps, size, before, after = LAYOUT.get(k, LAYOUT["p"])
        f = p.Format
        f.Alignment, f.LeftIndent, f.FirstLineIndent = align, left, first
        f.SpaceBefore, f.SpaceAfter = before, after
        f.KeepWithNext = k == "h"
        r = p.Range
        r.Font.Name = "Times New Roman"
        r.Font.Bold, r.Font.AllCaps, r.Font.Size = bold, caps, size
        if not bold and full:
            start = p.Range.Start
            for m in re.finditer(r"“[A-Z][^“”]{0,60}”", full):
                doc.Range(start + m.start(), start + m.end()).Font.Bold = True
            if k == "sig":
                m = re.match(r"[A-Z][A-Za-z ]{1,24}:", full)
                if m:
                    doc.Range(start, start + m.end()).Font.Bold = True
