"""Inkling's understanding of a sentence, so corrections fit what the writer means.

The rule engine (engine.py) matches patterns; on its own it turns "I will pay you back" into "I shall pay you
back". This module reads each sentence first:

1. What kind of sentence is it? Contract language ("The Tenant will pay the rent") gets drafting fixes
   (shall, words and figures, INR amounts, dates, defined terms); an everyday message ("I will call you at 5")
   gets only spelling and grammar.
2. Who is bound? Following Kenneth Adams's "has a duty" test (A Manual of Style for Contract Drafting), "will"
   or "must" becomes "shall" only when the subject is a party and the sentence imposes a duty on it: not in
   "if" clauses, not in questions, not for "will be liable", "will accrue" or "This Agreement will terminate".
   The sentence is parsed with spaCy (MIT licence, explosion/spaCy) to find the subject of each verb.
3. Grammar: subject-verb agreement from the parse ("the parties agrees", "the documents was", "each of the
   parties have", "there is many issues"), and Harper's grammar rules (Automattic/harper, Apache-2.0, compiled
   into native/harper_py) for the rest: a/an, could of, its/it's, their/they're, then/than, did signed,
   discussed about, is been, and more. Harper's own spell-checker is not used: Inkling's (grammar.py) knows
   Indian names, legal Latin and British spelling.

Everything runs on this computer. Without spaCy or Harper installed, Inkling falls back to its rules alone.
"""
from __future__ import annotations

import logging
import re
import threading
import traceback

log = logging.getLogger("inkling")

# ------------------------------------------------------------------ optional engines (load lazily, in the background)
_nlp = None
_harper = None  # True once Harper's checker is running (it may only be used on the thread that made it: _harper_pool)
_harper_pool = None  # one worker thread that owns the Harper checker; every lint goes through it
_harper_local = threading.local()
_nlp_lock = threading.Lock()  # one parse at a time: spaCy pipelines aren't documented as thread-safe
_load_lock = threading.Lock()
_loaded = False
load_error = ""


def load():
    global _nlp, _harper, _harper_pool, _loaded, load_error
    with _load_lock:
        if _loaded:
            return
        from .grammar import SPELLER
        SPELLER.load()
        from . import gec
        gec.load()
        try:
            import spacy
            try:
                import en_core_web_sm
                _nlp = en_core_web_sm.load(disable=["ner"])
            except ImportError:
                _nlp = spacy.load("en_core_web_sm", disable=["ner"])
        except Exception as e:  # not installed: rules only
            load_error = f"{e.__class__.__name__}: {e}"
            load_error += "\n" + traceback.format_exc()
            log.info("sentence parsing unavailable (%s): rules only", load_error)
        try:
            import inkling_harper
            from concurrent.futures import ThreadPoolExecutor
            from .grammar import LEGAL_WORDS, BRITISH
            # the compiled checker is "unsendable": calling it from any thread but its creator's panics, so it
            # lives on one worker thread and every caller (keyboard, document, web request) hands work to it
            pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="inkling-harper")

            def make():  # held in the worker's thread-local storage, so it is also dropped on that thread
                _harper_local.checker = inkling_harper.Checker("indian", sorted(set(LEGAL_WORDS) | set(BRITISH)))
            pool.submit(make).result()
            _harper, _harper_pool = True, pool
        except Exception as e:
            log.info("Harper grammar unavailable (%s)", e.__class__.__name__)
        _loaded = True


def load_async():
    threading.Thread(target=load, daemon=True, name="inkling-brain").start()


def ready():
    return _loaded


def parse(text):
    """spaCy's parse of a piece of text (None without spaCy). Safe to call from any thread."""
    if _nlp is None:
        return None
    with _nlp_lock:
        return _nlp(text)


# ------------------------------------------------------------------ 1. what kind of sentence
ROLES = """party parties tenant tenants landlord landlords lessee lessees lessor lessors licensee licensees licensor licensors
client clients consultant consultants contractor contractors subcontractor company companies employee employees employer
employers borrower borrowers lender lenders buyer buyers seller sellers purchaser purchasers vendor vendors distributor
distributors supplier suppliers customer customers guarantor guarantors owner owners developer developers agent agents
principal franchisee franchisor investor investors promoter promoters shareholder shareholders director directors bank
service provider recipient recipients discloser disclosing receiving assignor assignee transferor transferee mortgagor
mortgagee pledgor pledgee allottee allottees member members partner partners trustee trustees beneficiary beneficiaries
consignor consignee manufacturer licensee contractee operator user users subscriber subscribers""".split()
ROLE_SET = set(ROLES)
LEGAL_MARK = re.compile(r"\b(this (agreement|deed|lease|contract|licence|license|mou|memorandum)|hereby|herein|hereof|hereto|"
                        r"thereof|therein|pursuant|notwithstanding|indemnif\w*|arbitrat\w*|clause \d|sub-clause|schedule [a-z0-9]|"
                        r"in witness whereof|whereas|shall|per annum|inr \d|governed by)\b", re.I)
LEGAL_WORDS_RE = re.compile(r"\b(agreement|contract|deed|lease|licen[cs]e|clause|premises|rent|deposit|indemnit\w*|liabilit\w*|liable|"
                            r"arbitrat\w*|breach\w*|terminat\w*|void|voidable|consideration|covenant\w*|warrant\w*|obligation\w*|"
                            r"executed|stamp duty|registration|jurisdiction|dispute\w*|default|invoice\w*|instalment\w*|"
                            r"lock-in|notice period|force majeure|confidential\w*|non-compete|signed)\b", re.I)
AMOUNT = re.compile(r"(\b(rs\.?|inr|usd)\s?\d|₹\s?\d|\bwithin \d+ (business |working )?(days|months|weeks)\b|\d+ ?%)", re.I)
CASUAL = re.compile(r"\b(i|i'm|i’m|me|my|we|we're|we’re|us|our|you|your|you're|you’re|thanks|thank you|pls|please|lol|hi|hey|"
                    r"hello|cheers|regards|kindly|asap|btw|ok|okay|tomorrow|tonight|today|says|told|mentioned)\b|[!?]|:\)|:\(", re.I)


def kind(sentence: str, terms=(), context="auto") -> str:
    """'contract' or 'casual'. context: 'contract' (a contract being drafted), 'casual', or 'auto' (judge each sentence)."""
    if context == "casual":
        return "casual"
    score = 0
    words = re.findall(r"[A-Za-z][A-Za-z’'-]*", sentence)
    for w in words:
        lw = w.lower()
        if lw in ROLE_SET:
            score += 2 if w[0].isupper() else 1
    if LEGAL_MARK.search(sentence):
        score += 2
    score += min(3, len(LEGAL_WORDS_RE.findall(sentence)))
    if AMOUNT.search(sentence):
        score += 1
    if any(re.search(r"\b" + re.escape(t) + r"\b", sentence) for t in terms if len(t) > 2):
        score += 2
    casual = len(CASUAL.findall(sentence))
    score -= 2 * casual
    threshold = 0 if context == "contract" else 2
    return "contract" if score >= threshold else "casual"


# ------------------------------------------------------------------ helpers
IRREG_3SG = {"be": "is", "have": "has", "do": "does", "go": "goes"}
COLLECTIVE_OK = set()  # Indian and American formal usage: "the bank has", "the company is"
SINGULAR_PRON = {"he", "she", "it", "this", "that", "each", "every", "either", "neither", "everyone", "everybody", "anyone",
                 "anybody", "someone", "somebody", "nobody", "no one", "one", "everything", "nothing", "something"}
PLURAL_PRON = {"we", "they", "these", "those", "you", "both", "many", "several", "few"}


def _case(src, t):
    if src.isupper() and len(src) > 1:
        return t.upper()
    return t[:1].upper() + t[1:] if src[:1].isupper() else t


def third_singular(lemma: str) -> str:
    if lemma in IRREG_3SG:
        return IRREG_3SG[lemma]
    if re.search(r"(s|sh|ch|x|z|o)$", lemma):
        return lemma + "es"
    if re.search(r"[^aeiou]y$", lemma):
        return lemma[:-1] + "ies"
    return lemma + "s"


def base_from_3sg(word: str) -> str:
    w = word.lower()
    rev = {v: k for k, v in IRREG_3SG.items()}
    if w in rev:
        return "are" if w == "is" else rev[w]
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if re.search(r"(sses|shes|ches|xes|zes|oes)$", w):
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def _plural_noun(w: str) -> str:
    from .engine import plural
    return plural(w)


def subject_number(subj):
    """'sing', 'plur' or None (not sure) for a subject token."""
    low = subj.lower_
    if low in ("who", "which", "that", "what") and subj.tag_ in ("WP", "WDT"):
        return None
    if any(c.dep_ == "nummod" for c in subj.children):
        return None
    conj = [c for c in subj.children if c.dep_ == "conj"]
    ccs = [c.lower_ for c in subj.children if c.dep_ == "cc"] + [c.lower_ for x in conj for c in x.children if c.dep_ == "cc"]
    pre = [c.lower_ for c in subj.children if c.dep_ == "preconj"]
    if conj:
        if "and" in ccs and "neither" not in pre and "either" not in pre:
            return "plur"
        if any(c in ("or", "nor") for c in ccs):
            return subject_number(conj[-1])
        return None
    if low in SINGULAR_PRON:
        return "sing"
    if low in PLURAL_PRON or low == "i":
        return "plur"  # "I" and "you" take the plural present form ("I agree", "you were" handled apart)
    if subj.tag_ in ("NNS", "NNPS"):
        return "plur"
    if subj.tag_ in ("NN", "NNP"):
        return "sing"
    return None


# ------------------------------------------------------------------ 2 & 3. parse-based edits
class Edit:
    def __init__(self, start, end, text, rule, why, priority=128):
        self.start, self.end, self.text, self.rule, self.why, self.priority = start, end, text, rule, why, priority


CONDITION = {"if", "unless", "where", "when", "whenever", "until", "before", "after", "once", "provided", "in case", "whether"}
NOT_DUTIES = {"be", "accrue", "terminate", "expire", "apply", "continue", "survive", "remain", "lapse", "prevail", "govern",
              "constitute", "mean", "include", "become", "occur", "happen", "cease", "commence", "begin", "end", "vest",
              "rank", "bind", "benefit", "operate", "need", "like", "love", "want", "see", "know", "think", "feel", "seem"}


def _in_condition(tok):
    t = tok
    for _ in range(6):
        if any(c.dep_ == "mark" and c.lower_ in CONDITION for c in t.children):
            return True
        if t.dep_ in ("advcl", "csubj") and any(c.lower_ in CONDITION for c in t.children):
            return True
        if t.head is t:
            return False
        if t.dep_ not in ("conj", "xcomp", "ccomp", "advcl", "relcl"):
            return False
        t = t.head
    return False


def _is_party(subj, terms):
    head = subj.lower_
    if head in ROLE_SET or subj.lemma_.lower() in ROLE_SET:
        return True
    if subj.text in terms or any(f"{c.text} {subj.text}" in terms for c in subj.children if c.dep_ == "compound"):
        return True
    if head in ("each", "either", "neither") and any(c.lower_ in ("party", "parties") for c in subj.subtree):
        return True
    return False


def shall_edits(doc, terms, kind_):
    """will/must -> shall where a party is being bound."""
    out = []
    if kind_ != "contract" or doc.text.rstrip().endswith("?"):
        return out
    for tok in doc:
        if tok.lower_ not in ("will", "must") or tok.tag_ != "MD":
            continue
        verb = tok.head
        if verb.pos_ not in ("VERB", "AUX") or verb.lemma_.lower() in NOT_DUTIES or verb.lower_ in NOT_DUTIES:
            continue
        subj = next((c for c in verb.children if c.dep_ in ("nsubj", "nsubjpass")), None)
        if subj is None and verb.dep_ == "conj":
            subj = next((c for c in verb.head.children if c.dep_ in ("nsubj", "nsubjpass")), None)
        if subj is None or subj.dep_ == "nsubjpass" or subj.lower_ in ("i", "we", "you", "it", "they", "he", "she"):
            continue
        if not _is_party(subj, terms) or _in_condition(verb):
            continue
        out.append(Edit(tok.idx, tok.idx + len(tok.text), _case(tok.text, "shall"), "shall",
                        "Use “shall” for a party’s obligation"))
    return out


MASS = {"data", "information", "staff", "personnel", "police", "equipment", "news", "media", "series", "means", "species",
        "headquarters", "premises", "proceeds", "damages", "particulars", "arrears",
        "money", "evidence", "advice", "furniture", "machinery", "software", "consideration", "compensation"}
AUX_FORMS = {"is", "are", "was", "were", "has", "have", "does", "do", "am"}
BETWEEN_OK = {"not", "also", "always", "never", "now", "already", "duly", "jointly", "hereby", "still", "only", "n't"}


def _clear_subject(subj, fin):
    """True when the subject phrase ends right before the verb and is an ordinary word (the parse can be trusted)."""
    gap = [t for t in fin.doc[subj.right_edge.i + 1:fin.i]]
    if any(t.lower_ not in BETWEEN_OK for t in gap):
        return False
    if not subj.text.isalpha() or subj.lower_ in MASS:
        return False
    phrase = " ".join(t.lower_ for t in subj.subtree)
    if any(w in phrase for w in ("rather than", "as well as", "along with", "together with", "in addition to", "instead of")):
        return False  # "a concession rather than a surcharge is": the verb follows the first noun
    if subj.i > 0 and fin.doc[subj.i - 1].text in ("“", '"', "'", "‘"):
        return False  # a quoted defined term: “Services” means …
    if subj.tag_ in ("NNP", "NNPS") and subj.lower_ not in ROLE_SET and subj.lower_ != "i":
        return False  # names of things (Tamil Nadu, Bombay High Court) are left alone
    if not fin.text.isalpha() and fin.text not in ("n't",):
        return False
    return True


def agreement_edits(doc):
    out = []
    for verb in doc:
        if verb.dep_ not in ("ROOT", "conj", "ccomp", "advcl", "relcl", "xcomp") and verb.pos_ not in ("VERB", "AUX"):
            continue
        subj = next((c for c in verb.children if c.dep_ in ("nsubj", "nsubjpass", "expl")), None)
        if subj is None:
            continue
        if subj.dep_ == "expl":  # "There is many issues"
            attr = next((c for c in verb.children if c.dep_ in ("attr", "nsubj")), None)
            if attr is not None and verb.lower_ in ("is", "are", "was", "were") and not any(c.dep_ == "nummod" for c in attr.children):
                want = {"plur": {"is": "are", "was": "were"}, "sing": {"are": "is", "were": "was"}}
                n = subject_number(attr)
                rep = want.get(n or "", {}).get(verb.lower_)
                if rep and not any(c.lower_ in ("a", "an", "one") and c.dep_ == "det" for c in attr.children if n == "plur"):
                    out.append(Edit(verb.idx, verb.idx + len(verb.text), _case(verb.text, rep), "agree-there",
                                    "The verb agrees with what comes after “there”"))
            continue
        # "This are the final terms" -> "These are"
        if subj.lower_ in ("this", "that") and subj.tag_ == "DT" and verb.lower_ in ("are", "were"):
            out.append(Edit(subj.idx, subj.idx + len(subj.text), _case(subj.text, "these" if subj.lower_ == "this" else "those"),
                            "agree-this", "“These” goes with a plural"))
            continue
        n = subject_number(subj)
        subjects = [c for c in verb.children if c.dep_ in ("nsubj", "nsubjpass")]
        if len(subjects) > 1 and any(c.dep_ == "cc" and c.lower_ == "and" for c in subjects[0].children):
            n = "plur"  # "The landlord and the tenant has agreed": the wrong verb makes the parser see two subjects
            subj = subjects[0]
        if n is None:
            continue
        # the finite word: the first auxiliary, or the verb itself
        auxes = sorted([c for c in verb.children if c.dep_ in ("aux", "auxpass") and c.i < verb.i], key=lambda t: t.i)
        fin = auxes[0] if auxes else verb
        if fin.i < subj.i or fin.lower_ in ("need", "dare", "must", "shall", "will", "may", "can"):
            continue  # questions, inversions and modals: leave them
        if not _clear_subject(subjects[-1] if len(subjects) > 1 else subj, fin):
            continue
        lexical = fin.lower_ not in AUX_FORMS
        if lexical and not (subj.lower_ in ROLE_SET or subj.tag_ == "PRP" or subj.lower_ in SINGULAR_PRON | PLURAL_PRON):
            continue  # "data changes hands", "s.42 lets a court": ordinary verbs only after a pronoun or a party
        has_and = any(t.lower_ == "and" for t in subj.subtree) or len(subjects) > 1
        compound_ok = all(any(c.dep_ in ("det", "poss") for c in x.children) for x in [subj] + [c for c in subj.conjuncts])
        w, low = fin.text, fin.lower_
        rep = None
        if subj.lower_ == "i":
            rep = {"is": "am", "are": "am", "were": "was"}.get(low)
        elif subj.lower_ == "you":
            rep = {"is": "are", "was": "were", "has": "have", "does": "do"}.get(low)
        elif n == "plur":
            if low == "was":
                rep = "were"
            elif fin.tag_ == "VBZ" and fin.lower_ not in ("'s", "’s"):
                rep = base_from_3sg(low)
        elif n == "sing":
            if low == "were" and fin.dep_ != "aux":
                rep = "was"
            elif (fin.tag_ == "VBP" or (fin.tag_ == "VB" and fin is verb and not auxes and fin.dep_ == "ROOT"
                                        and not any(c.dep_ in ("aux", "mark") for c in fin.children))) \
                    and low not in ("'re", "’re", "'ve", "’ve"):
                lemma = {"are": "be", "have": "have", "do": "do"}.get(low, low)
                rep = third_singular(lemma)
        if rep and rep != low and has_and and (n == "sing" or not compound_ok):
            rep = None  # "the nature and character of possession is": one idea, or not sure which; leave it
        if rep and rep != low:
            out.append(Edit(fin.idx, fin.idx + len(w), _case(w, rep), "agree", "The verb must agree with its subject"))
    # "both party" -> "both parties"
    for t in doc:
        if t.tag_ == "NN" and any(c.lower_ == "both" and c.dep_ in ("det", "predet", "preconj") for c in t.children) \
                and not any(c.dep_ == "cc" for c in t.children):
            out.append(Edit(t.idx, t.idx + len(t.text), _plural_noun(t.text), "both-plural", "“Both” takes a plural"))
    # "you're email" -> "your email"; "whose going" -> "who's going"
    for i, t in enumerate(doc[:-1]):
        nx = doc[i + 1]
        if t.lower_ == "you" and nx.lower_ in ("'re", "’re") and i + 2 < len(doc) and doc[i + 2].tag_ in ("NN", "NNS") \
                and doc[i + 2].dep_ != "attr":
            out.append(Edit(t.idx, nx.idx + len(nx.text), _case(t.text, "your"), "your", "“your” (belonging to you)"))
        if t.lower_ == "whose" and (nx.tag_ in ("VBG", "VBN") or nx.lower_ in ("been", "going", "gone", "not")):
            out.append(Edit(t.idx, t.idx + len(t.text), _case(t.text, "who's"), "whos", "“who’s” = who is"))
    return out


# Harper rule families Inkling takes; spelling and style suggestions are left out on purpose
HARPER_KINDS = {"Agreement", "Grammar", "Eggcorn", "Malapropism", "Repetition", "Usage", "WordChoice", "BoundaryError", "Typo"}
HARPER_SKIP = {"SpellCheck", "SplitWords", "UpdatePlaceNames", "MergeWords", "Damages", "ToTwoToo", "MassNouns",
               "ExpandMemoryShorthands", "WrongNegative", "CompoundNouns", "LetsConfusion", "WillNonLemma", "SentenceCapitalization", "LongSentences", "Spaces", "UnclosedQuotes",
               "CorrectNumberSuffix", "Dashes", "Ellipsis", "NumberSuffixCapitalization", "OxfordComma", "AvoidCurses",
               "ExpandTimeShorthands", "CurrencyPlacement", "PhrasalVerbAsCompoundNoun", "NoOxfordComma", "CommaFixes"}


def harper_edits(text):
    if _harper is None or _harper_pool is None:
        return []
    out = []
    best: dict = {}
    for l in _harper_pool.submit(lambda: _harper_local.checker.lint(text)).result():
        if l["rule"] in HARPER_SKIP or (l["kind"] not in HARPER_KINDS and l["rule"] not in ("ThenThan", "ItsContraction")):
            continue
        reps = [s for s in l["suggestions"] if s[0] in ("replace", "remove")]
        if not reps:
            continue
        kind_, rep = reps[0]
        if l["rule"].startswith("TheirTo"):  # "Their was" is "There was"; "Their going" is "They're going"
            nxt = text[l["end"]:].split()[:1]
            want = "TheirToThere" if nxt and nxt[0].lower() in ("is", "was", "are", "were", "has", "have", "will", "may") else "TheirToTheyre"
            if l["rule"] != want:
                continue
        key = (l["start"], l["end"])
        if key in best and best[key].rule != l["rule"] and l["priority"] >= best[key].priority:
            continue
        best[key] = Edit(l["start"], l["end"], "" if kind_ == "remove" else rep.rstrip(), "h:" + l["rule"], l["message"], l["priority"])
    for e in best.values():
        out.append(e)
    return out


def apply_edits(text, edits):
    """Apply non-overlapping edits (earlier ones in the list win), right to left. Returns (text, applied)."""
    taken, applied = [], []
    for e in edits:
        if any(not (e.end <= a or e.start >= b) for a, b in taken):
            continue
        taken.append((e.start, e.end))
        applied.append(e)
    for e in sorted(applied, key=lambda e: e.start, reverse=True):
        text = text[:e.start] + e.text + text[e.end:]
    return text, sorted(applied, key=lambda e: e.start)


def sentences(text):
    """Split into sentences, keeping their offsets."""
    out, start = [], 0
    for m in re.finditer(r"(?<=[.!?;])[”’\")]?\s+(?=[A-Z“\"(0-9])", text):
        out.append((start, text[start:m.start() + len(m.group(0).rstrip())]))
        start = m.end()
    if start < len(text):
        out.append((start, text[start:]))
    return out


ORDER = "precise-first"  # or "neural-first"


def understand(text, terms=(), context="auto", neural=True, precise=True):
    """Grammar and drafting edits for a piece of text. Returns (kinds per sentence, edits with absolute offsets).
    The precise edits (parse, Harper) come first, so they win where the neural model disagrees."""
    if not _loaded:
        load()
    from . import gec
    from .grammar import LEGAL_WORDS
    sents = sentences(text)
    fixed = gec.raw([s for _, s in sents]) if neural and sents and gec.load() else None
    legal = frozenset(LEGAL_WORDS) | frozenset(t.lower() for t in terms)
    edits, kinds = [], []
    for n, (off, s) in enumerate(sents):
        k = kind(s, terms, context)
        kinds.append((off, off + len(s), k))
        local = []
        if _nlp is not None and precise:
            doc = parse(s)
            local += agreement_edits(doc)
            local += shall_edits(doc, set(terms), k)
        if precise:
            local += harper_edits(s)
        if fixed is not None and fixed[n] != s:
            legalish = k == "contract" or LEGAL_WORDS_RE.search(s) or LEGAL_MARK.search(s) or any(
                w.lower() in legal for w in re.findall(r"[A-Za-z]+", s))
            cands = gec.safe_edits(s, fixed[n], legal, contract=(k == "contract"))
            verbs = None
            for (a, b, rep), gain in zip(cands, gec.gains(s, cands)):
                if gain < gec.MARGIN:
                    continue
                if legalish:
                    # legal writing drops articles and uses singular nouns on purpose ("warrants clear and marketable
                    # title"): there the model may only fix verbs it is sure of; anything else becomes a suggestion
                    if verbs is None:
                        verbs = [(t.idx, t.idx + len(t.text)) for t in parse(s) if t.pos_ in ("VERB", "AUX")] if _nlp else []
                    on_verb = a < b and all(any(x <= a2 < y for x, y in verbs) for a2 in (a, b - 1)) \
                        or (a == b and rep.strip().lower() in ("does", "do", "did", "is", "are", "has", "have", "be", "been"))
                    if not (on_verb and gain >= gec.MARGIN_CONTRACT):
                        local.append(Edit(a, b, rep, "suggest", "Grammar suggestion"))
                        continue
                local.append(Edit(a, b, rep, "neural", "Grammar"))
        for e in local:
            e.start += off
            e.end += off
        edits += local
    return kinds, edits


# ------------------------------------------------------------------ the whole pipeline, for one piece of text
DRAFTING_GROUPS = {"drafting", "numbers", "money", "terms"}  # plain English and clear dates help in any message too


def proofread(text, engine=None, context="auto", fixes=None, skip=(), wait=True, extra=None, neural=None):
    """Spelling, grammar, and (for contract sentences only) drafting fixes. Returns the corrected text.
    wait=False (typing): if the parser is still loading, carry on with the rules rather than hold up the keyboard.
    neural: use the neural grammar model (default: when wait is True; it takes ~50 ms a sentence, too slow for a key).
    extra: more context for the rules (e.g. {"figures": True} inside a table cell)."""
    from .engine import Engine, Fix
    eng = engine or Engine()
    fixes = fixes if fixes is not None else []
    eng.learn_terms(text)
    terms = set(eng.terms)
    base = dict(extra or {}, typing=False, doc=True)
    # 1. spelling first, so the parser sees real words
    if eng.on.get("spelling", True):
        text = eng.apply(text, dict(base, only={"spelling"}, skip=skip), fixes)
    # 2. grammar and duty from understanding the sentence
    if not _loaded and not wait:
        kinds, edits = [(a, a + len(s), kind(s, terms, context)) for a, s in sentences(text)], []
    elif eng.on.get("grammar", True):
        passes = [(False, True), (True, False)] if ORDER == "precise-first" else [(True, False), (False, True)]
        applied = []
        for use_neural, use_precise in passes:  # two passes, each on the result of the one before
            if use_neural and not (wait if neural is None else neural):
                continue
            if use_neural and not wait and not _loaded:
                continue
            kinds, edits = understand(text, terms, context, neural=use_neural, precise=use_precise)
            for e in edits:
                if e.rule == "suggest":  # not applied: offered to the writer in the review and the report
                    ctx = text[max(0, e.start - 25):min(len(text), e.end + 25)]
                    old = text[e.start:e.end]
                    shown = f"“{old.strip()}” → “{e.text.strip()}”" if old.strip() else f"add “{e.text.strip()}”"
                    eng.suggestions.append(dict(rule="suggest", sev="check", title="Grammar suggestion",
                                                detail=f"Consider {shown} (…{ctx.strip()}…).", match=old or ctx, fix=None))
            edits = [e for e in edits if e.rule != "suggest" and e.rule + "|" + text[e.start:e.end].lower() not in eng.ignore
                     and (e.rule != "shall" or eng.on.get("drafting", True))]
            new, done = apply_edits(text, edits)
            for e in done:
                fixes.append(Fix(e.rule, "grammar" if e.rule != "shall" else "drafting", text[e.start:e.end], e.text, e.why,
                                 e.rule + "|" + text[e.start:e.end].lower()))
            applied += done
            text = new
        edits = []
    else:
        kinds, edits = [(a, a + len(s), kind(s, terms, context)) for a, s in sentences(text)], []
    text2, more = apply_edits(text, edits)
    applied = (applied if eng.on.get("grammar", True) and (_loaded or wait) else []) + more
    if applied:  # offsets moved: work out the sentence kinds again on the new text
        kinds = [(off, off + len(s), kind(s, terms, context)) for off, s in sentences(text2)]
    text = text2
    # 3. the rest of the rules, sentence by sentence: drafting rules only where the sentence is contract language
    out, last = [], 0
    for a, b, k in kinds:
        piece = text[a:b]
        skip_groups = {"spelling"} | (DRAFTING_GROUPS if k == "casual" else set())
        # the parse decides "shall" when it ran; otherwise (models still loading) the rule does
        parsed = _nlp is not None and (_loaded or wait) and eng.on.get("grammar", True)
        ctx = dict(base, skip_groups=skip_groups, skip=tuple(skip) + (("shall",) if parsed else ()))
        out.append(text[last:a])
        out.append(eng.apply(piece, ctx, fixes))
        last = b
    out.append(text[last:])
    return "".join(out)
