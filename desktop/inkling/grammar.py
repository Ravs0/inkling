"""Offline spelling and grammar: no AI, no network, no tokens.

Spelling works like Grammarly's basic checker and Peter Norvig's well-known corrector: a word that isn't in
the dictionary is compared with every dictionary word one edit away (a letter added, dropped, changed or
two letters swapped; two edits for whole documents), and the most common one wins, but only when it
clearly beats the others. The dictionary is pyspellchecker's English word list (MIT licence, frequency
ranked), plus British/Indian spellings, legal vocabulary, the words in Inkling's lessons, and any word a
document itself uses twice. Words under five letters (the quick list in
engine.SPELL covers slips like “teh”), capitalised words (names), acronyms, words with digits, e-mail addresses and
web addresses are never touched.

Grammar is a set of high-precision rules: a/an, "could of", its/it's, their/there, "shall pays",
"in accordance to" and the like, plus advisory flags for passive obligations and very long sentences.
Without pyspellchecker installed the grammar rules still work; only dictionary spelling is skipped.
"""
from __future__ import annotations

import contextvars
import glob
import logging
import os
import re
import threading

log = logging.getLogger("inkling")
HERE = os.path.dirname(os.path.abspath(__file__))


def _case(src: str, t: str) -> str:
    if src.isupper() and len(src) > 1:
        return t.upper()
    if src[:1].isupper():
        return t[:1].upper() + t[1:]
    return t


# ---------------------------------------------------------------- vocabulary
LEGAL_WORDS = """
abatement accrual accrue accrued addendum adjudicate adjudicatory adjudication affidavit aforementioned agreed
allottee allottees amortisation amortise annexure annexures annum apportion apportionment appurtenances appurtenant
arbitrable arbitrability arbitral assessee assignor assignee assignees attestation attesting bailee bailor bona
challan clawback conciliator consignee consignor counterparty counterparties crore crores cum deliverables demise
demised dilapidations donee easement encashment encumbrance encumbrances endeavour endeavours escrow estoppel
executant facie fide forbearance guarantor guarantors handback hereinafter hereinbefore hereto hereunder herewith
hypothecate hypothecated hypothecation impound impounding indemnifier indemnitee indemnitees indemnitor inter alia
interse intestate karta khata khasra lakh lakhs lessor lessors lessee lessees licence licences licensor licensors
licensee licensees licencee lien liens liquidated majeure meruit misclassification mortgagor mortgagee mutandis
mutatis nominee notarial notarise notarised novation obligee obligor obligors onward pawnee pawnor pendens pledgee
pledgor prima promisee promisor proferentem pro quantum rata reskilling relicensing reputational severability
severable signatory signatories stampable sublease sublessee sublet sublicence sublicense subcontractor
subcontractors subrogation sui tenancy transferor transferee transferees undertaking unauthorised unnotified
usufructuary utilisation valorem vendee vendor vendors waiver waivers witnesseth workaround workarounds
ab initio ultra vires res judicata judice mens rea locus standi parte interim novo facto jure habeas corpus
certiorari mandamus obiter dicta dictum ratio decidendi stare decisis caveat emptor quid quo suo motu amicus curiae
lis situs nunc tunc sine die vivos mortis causa ejusdem generis noscitur sociis contra seriatim
paise rupee rupees sarpanch panchayat tehsil tehsildar patwari taluka zila mandi kirana bigha gunta patta
jamabandi tandoor ghee chai
webcam webcams resize resized analytics checkbox textbox inbox online offline email emails website websites
login logout signup username smartphone laptop download downloads upload uploads startup startups fintech
blockchain crypto cryptocurrency ecommerce dashboard dashboards workflow workflows onboarding offboarding
timeline timelines stakeholder stakeholders coworking wifi bluetooth https html json docx pdfs whatsapp
""".split()

BRITISH = """
cheque cheques grey tyre tyres kerb aluminium storey storeys plough sceptical jewellery pyjamas manoeuvre enrol
enrolment fulfil fulfilment instalment instalments skilful wilful wilfully ageing acknowledgement judgement programme
programmes towards whilst amongst learnt spelt spoilt travelled travelling traveller cancelled cancelling labelled
labelling modelled modelling signalled totalled fuelled counselled counselling counsellor counsellors defence
offence pretence licence practise practised practising catalogue dialogue analogue
""".split()
OUR = "color favor honor labor behavior neighbor harbor humor rumor vigor endeavor flavor savor valor vapor odor rigor armor parlor splendor clamor candor".split()
RE_ = "center meter liter theater fiber caliber somber specter saber luster meager".split()


def _british_variants(words):
    """-ize → -ise, -yze → -yse, -or → -our, -er → -re, for every form the dictionary has."""
    out = set()
    for w in words:
        for a, b in (("ize", "ise"), ("ized", "ised"), ("izes", "ises"), ("izing", "ising"), ("ization", "isation"),
                     ("izations", "isations"), ("izer", "iser"), ("yze", "yse"), ("yzed", "ysed"), ("yzing", "ysing")):
            if w.endswith(a) and len(w) > len(a) + 2:
                out.add(w[: -len(a)] + b)
    for base in OUR:
        stem = base[:-2]
        for suf in ("", "s", "ed", "ing", "able", "ite", "ites", "ful", "ers", "er"):
            out.add(stem + "our" + suf)
    for base in RE_:
        out.update({base[:-2] + "re", base[:-2] + "res"})
    return out


class Speller:
    """A lazily loaded, offline dictionary speller."""

    MIN_FREQ = 100  # a correction must be a reasonably common word (or a legal word)

    def __init__(self):
        self.sc = None
        self.ready = False
        self.failed = False
        self.extra: set[str] = set()  # legal / British / lesson words: always known
        # words the current document uses twice or more: kept per context (one per web request, one for the
        # desktop app), so documents checked at the same time on a server never see each other's words
        self._doc = contextvars.ContextVar(f"inkling_doc_words_{id(self)}", default=(frozenset(), 0))
        self.user: set[str] = set()  # words you told it to keep
        self._cache: dict = {}
        self.unsure: dict = {}  # misspellings with two equally likely corrections, for a note instead of a guess
        self._lock = threading.Lock()

    # -- loading
    def load(self):
        with self._lock:
            if self.ready or self.failed:
                return self.ready
            try:
                from spellchecker import SpellChecker
            except ImportError:
                log.info("pyspellchecker isn't installed: dictionary spelling is off (pip install pyspellchecker)")
                self.failed = True
                return False
            sc = SpellChecker(distance=1)
            extra = set(LEGAL_WORDS) | set(BRITISH) | _british_variants(sc.word_frequency.keys())
            try:
                from .engine import SPELL
                extra |= {w for v in SPELL.values() for w in v.split()}
            except Exception:
                pass
            for f in glob.glob(os.path.join(HERE, "knowledge", "*.json")) + [os.path.join(HERE, "drafting_lessons.md")]:
                try:
                    with open(f, encoding="utf-8") as fh:
                        extra |= set(re.findall(r"\b[a-z]{3,}\b", fh.read()))
                except OSError:
                    pass
            try:
                from .engine import SPELL
                extra -= set(SPELL)  # the lessons quote common misspellings; never learn those
            except Exception:
                pass
            self.extra = extra
            self.sc = sc
            self.ready = True
            return True

    def load_async(self):
        threading.Thread(target=self.load, daemon=True, name="inkling-speller").start()

    @property
    def doc_words(self) -> frozenset:
        return self._doc.get()[0]

    @doc_words.setter
    def doc_words(self, words):
        words = frozenset(words)
        self._doc.set((words, hash(words) if words else 0))

    # -- knowledge
    def known(self, w: str) -> bool:
        return w in self.extra or w in self.user or w in self.doc_words or (self.sc is not None and w in self.sc)

    def freq(self, w: str) -> int:
        f = self.sc.word_frequency[w] if self.sc is not None else 0
        return max(f, 1000) if w in self.extra else f  # legal words count as common

    def learn_document(self, text: str):
        """Words used twice or more in a document are taken as intended (names of things, coined terms)."""
        counts: dict = {}
        for w in re.findall(r"\b[a-z]{4,}\b", text):
            counts[w] = counts.get(w, 0) + 1
        self.doc_words = {w for w, n in counts.items() if n >= 2}

    # -- correcting
    def _edits1(self, w):
        letters = "abcdefghijklmnopqrstuvwxyz"
        splits = [(w[:i], w[i:]) for i in range(len(w) + 1)]
        return ({a + b[1:] for a, b in splits if b}
                | {a + b[1] + b[0] + b[2:] for a, b in splits if len(b) > 1}
                | {a + c + b[1:] for a, b in splits if b for c in letters}
                | {a + c + b for a, b in splits for c in letters})

    def correct(self, w: str, deep: bool = False):
        """The confident correction of a lowercase word, or None to leave it alone."""
        if not self.ready or len(w) < 5 or not w.isalpha() or not w.islower() or self.known(w):
            return None
        key = (w, deep, self._doc.get()[1])  # the answer can depend on the document's own words
        if key in self._cache:
            return self._cache[key]
        if len(self._cache) > 50_000:  # a long-running server: keep memory bounded
            self._cache.clear()
        e1 = self._edits1(w)
        cands = {c for c in e1 if self.known(c)}
        if not cands and deep and len(w) >= 6:
            cands = {c2 for c in e1 for c2 in self._edits1(c) if len(c2) >= 4 and self.known(c2)}
        best = None
        if cands:
            ranked = sorted(cands, key=self.freq, reverse=True)
            top = self.freq(ranked[0])
            second = self.freq(ranked[1]) if len(ranked) > 1 else 0
            if top >= self.MIN_FREQ and top >= 5 * max(second, 1):
                best = ranked[0]
            elif top >= self.MIN_FREQ:
                # a close call ("arbitraton": arbitration or arbitrator?) needs the meaning: don't guess, ask
                self.unsure[w] = [c for c in ranked if self.freq(c) * 5 >= top][:3]
        self._cache[key] = best
        return best


SPELLER = Speller()

# Words that look misspelt to a frequency list but are fine (and common contract shorthand).
_SKIP_TOKENS = {"etc", "viz", "ibid", "supra", "infra", "mutatis", "mutandis"}


def _spell_rep(m, ctx):
    w = m.group(0)
    if w in _SKIP_TOKENS:
        return None
    return SPELLER.correct(w, deep=bool(ctx.get("doc")))


# ---------------------------------------------------------------- a / an
AN_EXCEPT = re.compile(r"^(uni(?!nt|mp|nd|nf|nh|nv|ns|nc)|use|usu|usa|uti|ura|uro|eu|ewe|one|once|ubiq|uga|uk)", re.I)
A_EXCEPT = re.compile(r"^(hour|honest|honou?r|heir|herb\b)", re.I)


def _wants_an(word: str):
    w = word.lower()
    if not w[:1].isalpha():
        return None
    if w[0] in "aeiou":
        return not AN_EXCEPT.match(w)
    return bool(A_EXCEPT.match(w))


def _a_an(m, ctx):
    art, nxt = m.group(1), m.group(2)
    if nxt.isupper() and len(nxt) > 1:  # acronyms ("an NDA", "a SEBI") depend on how they're read: leave them
        return None
    if art[0] == "A":  # capital A: only at the start of a sentence ("Schedule A and" must stay)
        before = m.string[:m.start()].rstrip()
        if before and before[-1] not in ".!?:;“\"(":
            return None
    an = _wants_an(nxt)
    if an is None or (art.lower() == "an") == an:
        return None
    return _case(art, "an" if an else "a") + m.group(0)[len(art):]


# ---------------------------------------------------------------- modal + verb-s ("shall pays")
VERB_BASES = set("""
pay repay refund discharge settle disclose provide deliver indemnify keep maintain perform ensure comply notify return
submit bear reimburse supply procure obtain execute sign register deposit transfer assign vacate hand use occupy
permit allow give take make carry hold remain continue cease stop commence begin start terminate renew extend
inform intimate furnish issue raise invoice collect deduct withhold account report record retain protect insure
repair restore replace remove inspect access enter sublet charge apply accept reject approve consent agree
undertake represent warrant confirm acknowledge release waive exercise enforce defend cooperate assist attend
complete supervise manage operate employ engage appoint nominate act do have be get send receive accrue survive
""".split())


def _modal_s(m, ctx):
    modal, neg, word = m.group(1), m.group(2) or "", m.group(3)
    lw = word.lower()
    if lw == "has":
        return f"{modal} {neg}{_case(word, 'have')}"
    for base in ((lw[:-3] + "y") if lw.endswith("ies") else None, lw[:-2] if lw.endswith("es") else None, lw[:-1]):
        if base and base in VERB_BASES:
            return f"{modal} {neg}{_case(word, base)}"
    return None


# ---------------------------------------------------------------- rules
# (group, id, pattern, replacement, why, flags) — engine.py turns these into Rules.
RULES = [
    ("grammar", "a-an", r"(?<![(\w’'])\b(an?|An?)\s+(?![)])([A-Za-z][\w’'-]*)", _a_an, "“a” or “an” to match the sound that follows", 0),
    ("grammar", "modal-of", r"\b(could|should|would|must|might|may)\s+of\b",
     lambda m, c: m.group(1) + " have", "“could have”, not “could of”", re.I),
    ("grammar", "its-own", r"\bit[’']s\s+(own|behalf|obligations?|rights?|duties|terms|discretion|affiliates?|employees|"
     r"subsidiar(?:y|ies)|successors|assigns|officers|directors|agents|business|property|assets|liabilit(?:y|ies)|sole)\b",
     lambda m, c: _case(m.group(0), "its") + " " + m.group(1), "“its” (belonging to it) has no apostrophe", re.I),
    ("grammar", "its-is", r"\b(I|i)ts\s+(a|an|the|not|been)\b",
     lambda m, c: m.group(1) + "t " + ("has " if m.group(2).lower() == "been" else "is ") + m.group(2),
     "“it is” (or “it has”) here, written out in full", 0),
    ("grammar", "their-is", r"\b([Tt])heir\s+(is|are|was|were|shall be|will be|may be|has been|have been)\b",
     lambda m, c: m.group(1) + "here " + m.group(2), "“there is”, not “their is”", 0),
    ("grammar", "there-own", r"\b([Tt])here\s+(own|respective|obligations|rights|duties|employees|behalf|successors)\b",
     lambda m, c: m.group(1) + "heir " + m.group(2), "“their” (belonging to them)", 0),
    ("grammar", "modal-s", r"\b(shall|will|may|must|can|should|would|could|might)\s+(not\s+)?([A-Za-z]{2,}s)\b",
     _modal_s, "After “shall”, “may” and the like, the verb takes its plain form", re.I),
    ("grammar", "i-cap", r"(?<![\w(’'.-])i(?=\s|[’'](?:m|ve|ll|d)\b)", "I", "“I” is always a capital", 0),
    ("grammar", "accord-to", r"\bin accordance to\b", lambda m, c: _case(m.group(0), "in accordance with"), "“in accordance with”", re.I),
    ("grammar", "pursuant-with", r"\bpursuant with\b", lambda m, c: _case(m.group(0), "pursuant to"), "“pursuant to”", re.I),
    ("grammar", "regards-to", r"\bwith regards to\b", lambda m, c: _case(m.group(0), "with regard to"), "“with regard to”", re.I),
    ("grammar", "irregardless", r"\birregardless\b", lambda m, c: _case(m.group(0), "regardless"), "“regardless”", re.I),
    ("grammar", "comprised-of", r"\b(is|are)\s+comprised\s+of\b",
     lambda m, c: ("comprises" if m.group(1).lower() == "is" else "comprise"), "“comprises” (the whole comprises its parts)", re.I),
    ("grammar", "dbl-punct", r"([,;:])\1+|(?<![.\d])\.\.(?![.\d])|\s*,\s*(?=\.)|,\s*(?=[;:])",
     lambda m, c: m.group(1) if m.group(1) else ("." if ".." in m.group(0) else ""), "Doubled punctuation", 0),
    ("spelling", "spell2", r"(?<![\w’'@/.\\-])[a-z]{5,}(?![\w’'@/\\]|\.[a-z])", _spell_rep, "Spelling", 0),
]

# Extra spellings for the quick list in engine.SPELL (common slips the dictionary might rank oddly).
MORE_SPELL = dict(alot="a lot", definately="definitely", wich="which", becuase="because", beleive="believe",
                  truely="truly", enviroment="environment", acheive="achieve", tommorow="tomorrow", tomorow="tomorrow",
                  publically="publicly", commited="committed", commiting="committing", forseeable="foreseeable",
                  foreseable="foreseeable", inadvertantly="inadvertently", irrelevent="irrelevant", refering="referring",
                  transfering="transferring", occurance="occurrence", recieveing="receiving")


# ---------------------------------------------------------------- advisory flags (not changed automatically)
def _long_sentence(t):
    for s in re.split(r"(?<=[.!?;])\s+", t):
        if len(s.split()) > 60:
            return " ".join(s.split()[:12]) + " …"
    return None


def _unsure_spelling(t):
    for w in re.findall(r"\b[a-z]{5,}\b", t):
        if SPELLER.ready and not SPELLER.known(w):
            SPELLER.correct(w, deep=True)
            if w in SPELLER.unsure:
                return f"{w}: {' or '.join(SPELLER.unsure[w])}?"
    return None


FLAGS = [
    dict(id="passive", sev="check",
         re=r"\bshall be (?:paid|made|provided|delivered|given|issued|returned|deposited|borne|maintained|performed|"
            r"submitted|sent|kept|reimbursed|refunded|furnished|obtained|executed|registered)\b(?![^.;]{0,60}\bby\b)",
         title="Who must do this?",
         detail="A passive obligation (“shall be paid”) doesn’t say who is bound. Name the party: “the Client shall pay …”."),
    dict(id="unsure-spell", sev="check", test=_unsure_spelling, title="Which word did you mean?",
         detail="This looks misspelt, and two words fit equally well. Pick the right one."),
    dict(id="long", sev="check", test=_long_sentence, title="Very long sentence",
         detail="Over sixty words. Consider splitting it, or breaking it into (a), (b), (c) sub-clauses."),
]
