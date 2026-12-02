"""Inkling's correction engine.

Rules that tidy contract text (Indian drafting conventions), legal checks that
flag risky wording, and the clause structure used when formatting a whole
document. Pure Python, no Windows or Qt code, so it can be tested on its own.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import grammar, streamline

GROUPS = {
    "spelling": ("Spelling", "Misspellings, checked against an offline English dictionary with legal and British words"),
    "grammar": ("Grammar", "a/an, could of → could have, its/it’s, their/there, shall pays → shall pay"),
    "drafting": ("Drafting", "“shall” for duties, doublets, “said”, days’ notice"),
    "plain": ("Plain English", "prior to → before, in the event that → if"),
    "numbers": ("Numbers", "30 days → thirty (30) days; 18% → eighteen per cent (18%)"),
    "money": ("Money", "Rs 150000 → INR 1,50,000 (Indian Rupees One Lakh Fifty Thousand only)"),
    "dates": ("Dates", "01/04/2026 → 1 April 2026 (day first)"),
    "terms": ("Defined terms", "the client → the Client once “Client” is defined"),
    "typography": ("Typography", "Curly quotes, spacing, capitals"),
    "structure": ("Structure", "Numbering, headings and full stops when formatting a document"),
}


@dataclass
class Fix:
    rule: str
    group: str
    before: str
    after: str
    why: str
    key: str
    para: int = -1


# ---------------------------------------------------------------- number words
ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
        "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def w99(n: int) -> str:
    if n < 20:
        return ONES[n]
    return TENS[n // 10] + ("-" + ONES[n % 10] if n % 10 else "")


def w999(n: int, use_and: bool = True) -> str:
    h, r = divmod(n, 100)
    parts = []
    if h:
        parts.append(ONES[h] + " hundred")
    if r:
        parts.append(("and " if h and use_and else "") + w99(r))
    return " ".join(parts) or "zero"


def num_words(x: str) -> str:
    i, _, d = x.partition(".")
    s = w999(int(i))
    if d:
        s += " point " + " ".join(ONES[int(c)] for c in d)
    return s


def title_case(s: str) -> str:
    return re.sub(r"(^|[\s-])([a-z])", lambda m: m.group(1) + m.group(2).upper(), s)


def words_in(n: int) -> str:
    if n == 0:
        return "zero"
    out = []
    cr, n = divmod(n, 10_000_000)
    if cr:
        out.append((words_in(cr) if cr > 999 else w999(cr, False)) + " crore")
    lk, n = divmod(n, 100_000)
    if lk:
        out.append(w99(lk) + " lakh")
    th, n = divmod(n, 1000)
    if th:
        out.append(w99(th) + " thousand")
    if n:
        out.append(w999(n, False))
    return " ".join(out)


def words_west(n: int) -> str:
    if n == 0:
        return "zero"
    out = []
    for v, name in ((10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand")):
        q, n = divmod(n, v)
        if q:
            out.append(w999(q, False) + " " + name)
    if n:
        out.append(w999(n, False))
    return " ".join(out)


def fmt_in(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head = re.sub(r"\B(?=(\d{2})+(?!\d))", ",", s[:-3])
    return head + "," + s[-3:]


def fmt_west(n: int) -> str:
    return f"{n:,}"


def match_case(src: str, t: str) -> str:
    if len(src) > 1 and src == src.upper() and re.search(r"[A-Z]", src):
        return t.upper()
    if src[:1].isupper():
        return t[:1].upper() + t[1:]
    return t


def plural(t: str) -> str:
    if re.search(r"[^aeiou]y$", t, re.I):
        return t[:-1] + "ies"
    if t.lower().endswith("s"):
        return t
    return t + "s"


# ---------------------------------------------------------------- rules
class Rule:
    __slots__ = ("group", "id", "re", "rep", "why", "quiet")

    def __init__(self, group, rid, pattern, rep, why, quiet=False, flags=0):
        self.group, self.id, self.why, self.quiet = group, rid, why, quiet
        self.re = re.compile(pattern, flags) if isinstance(pattern, str) else pattern
        self.rep = rep


SPELL = dict(recieve="receive", recieved="received", recieving="receiving", reciept="receipt", reciepts="receipts",
    recievable="receivable", seperate="separate", seperately="separately", occured="occurred", occurence="occurrence",
    comission="commission", commision="commission", liason="liaison", aggreement="agreement", agreemnet="agreement",
    agrement="agreement", agreeement="agreement", aggrement="agreement", arbitation="arbitration", arbitraion="arbitration",
    arbritration="arbitration", arbitator="arbitrator", arbitrater="arbitrator", jurisdication="jurisdiction",
    juristiction="jurisdiction", jurisdicton="jurisdiction", priviledge="privilege", privelege="privilege",
    garantee="guarantee", guarentee="guarantee", gaurantee="guarantee", indemnfy="indemnify", indemify="indemnify",
    indemnifiy="indemnify", indeminity="indemnity", indemnty="indemnity", idemnity="indemnity",
    confidentialty="confidentiality", confidentality="confidentiality", confidental="confidential",
    confidencial="confidential", termiante="terminate", terminaton="termination", teh="the", adn="and", shal="shall",
    parites="parties", partys="parties", thier="their", accross="across", untill="until", begining="beginning",
    succesor="successor", sucessor="successor", successer="successor", succesors="successors",
    notwithstading="notwithstanding", notwithstandng="notwithstanding", nothwithstanding="notwithstanding",
    herinafter="hereinafter", hereinafer="hereinafter", hereinfter="hereinafter", herby="hereby", therof="thereof",
    wherby="whereby", aquire="acquire", accomodate="accommodate", acommodate="accommodate", calender="calendar",
    existance="existence", foriegn="foreign", goverment="government", goverened="governed", independant="independent",
    maintainance="maintenance", maintenence="maintenance", neccessary="necessary", necesary="necessary", payed="paid",
    posession="possession", possesion="possession", refered="referred", relevent="relevant",
    reimbursment="reimbursement", renumeration="remuneration", responsibilty="responsibility",
    transfered="transferred", warrenty="warranty", waranty="warranty", warrenties="warranties", lisence="licence",
    liabilty="liability", liablity="liability", obligaton="obligation", perfomance="performance",
    performence="performance", commencment="commencement", ammendment="amendment", amendmant="amendment",
    ammend="amend", assigment="assignment", asignment="assignment", breech="breach", consequental="consequential",
    damges="damages", entitiled="entitled", procede="proceed", proceedure="procedure", severablity="severability",
    subcontracter="subcontractor", tennant="tenant", wittness="witness", witnes="witness", wheras="whereas",
    wherease="whereas", signitory="signatory", signatary="signatory", representive="representative",
    represenative="representative", beneficary="beneficiary", benificiary="beneficiary",
    consideraton="consideration", adress="address", buisness="business", bussiness="business", busines="business",
    comittee="committee", commitee="committee", mortage="mortgage", morgage="mortgage", premisses="premises",
    premesis="premises", propery="property", proprty="property", supercede="supersede", superceded="superseded",
    supercedes="supersedes", tribunel="tribunal", writting="writing", writen="written", excercise="exercise",
    excercised="exercised", enforcable="enforceable", unenforcable="unenforceable", compensaton="compensation",
    deposite="deposit", occassion="occasion", permision="permission", reasonbale="reasonable",
    resolutoin="resolution", **grammar.MORE_SPELL)

ABBR = {"i.e", "e.g", "viz", "etc", "no", "nos", "rs", "sr", "cl", "s", "ss", "art", "vs", "v", "co", "ltd", "pvt",
        "inc", "u/s", "para", "sec", "w.e.f", "p.a", "approx", "dr", "mr", "mrs", "ms", "smt", "shri", "st", "sq",
        "ft", "m/s"}

DOUBLETS = [("null and void", "void"), ("each and every", "each"), ("any and all", "all"),
            ("by and between", "between"), ("unless and until", "until"), ("made and entered into", "made"),
            ("true and correct", "accurate"), ("save and except", "except"), ("first and foremost", "first"),
            ("over and above", "in addition to"), ("authorize and empower", "authorise"), ("aid and abet", "help")]
PLAIN = [("in the event that", "if"), ("prior to", "before"), ("subsequent to", "after"), ("in order to", "to"),
         ("at this point in time", "now"), ("for the duration of", "during"), ("shall have the right to", "may"),
         ("shall be entitled to", "may"), ("with effect from", "from"), ("in lieu of", "instead of"),
         ("by virtue of", "under")]
VERBS = ("pay|repay|refund|discharge|settle|disclose|provide|deliver|indemnify|keep|maintain|perform|ensure|comply|notify|return|not|submit|bear|reimburse|"
         "furnish|execute|procure|refrain|use|obtain|give|make|remain|be responsible|be liable|hold|protect|observe|"
         "vacate|hand over|repair|allow|permit|supply|complete|treat|inform|cooperate|co-operate|assist|retain|"
         "deposit|transfer|sign|register|immediately|promptly")
UNIT = r"(business days?|working days?|calendar days?|days?|weeks?|months?|years?|hours?|minutes?)"


def _money_ok(m: re.Match, ctx) -> bool:
    """While typing, wait until the word after an amount is typed, so “Rs 5 lakh” isn't converted at “Rs 5 ”."""
    if not ctx.get("typing"):
        return True
    rest = m.string[m.end():]
    return bool(re.match(r"(\s*[.,;:)]|\s+\S)", rest))


def _inr(m: re.Match, ctx):
    if not _money_ok(m, ctx):
        return None
    try:
        v = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    if m.group(2):
        v *= 1e7 if m.group(2).lower().startswith("cr") else 1e5
    v = round(v, 2)
    rs = int(v)
    ps = round((v - rs) * 100)
    if rs > 10**13:
        return None
    if ctx.get("figures"):  # tables and schedules: figures only
        return f"INR {fmt_in(rs)}{'.%02d' % ps if ps else ''}"
    words = "Indian Rupees " + title_case(words_in(rs))
    if ps:
        words += " and " + title_case(w99(ps)) + " Paise"
    return f"INR {fmt_in(rs)}{'.%02d' % ps if ps else ''} ({words} only)"


def _usd(m: re.Match, ctx):
    if not _money_ok(m, ctx):
        return None
    try:
        v = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    if m.group(2):
        v *= 1e6 if m.group(2).lower().startswith("m") else 1e3
    v = round(v, 2)
    d = int(v)
    c = round((v - d) * 100)
    if ctx.get("figures"):
        return f"USD {fmt_west(d)}{'.%02d' % c if c else ''}"
    words = "US Dollars " + title_case(words_west(d))
    if c:
        words += " and " + title_case(w99(c)) + " Cents"
    return f"USD {fmt_west(d)}{'.%02d' % c if c else ''} ({words} only)"


def _dmy(m: re.Match, ctx):
    d, mo = int(m.group(1)), int(m.group(2))
    if not (1 <= d <= 31 and 1 <= mo <= 12):
        return None
    return f"{d} {MONTHS[mo - 1]} {m.group(3)}"


def _dmon(m: re.Match, ctx):
    i = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"].index(m.group(2)[:3].lower())
    return f"{int(m.group(1))} {MONTHS[i]} {m.group(3)}"


def _cap_sentence(m: re.Match, ctx):
    before = m.string[:m.start()]
    tok = (re.search(r"(\S+)$", before) or [None, ""])[1].lower().lstrip("(“\"‘'")
    if tok in ABBR or re.fullmatch(r"[a-z]", tok) or re.search(r"\d$", tok):
        return None
    return m.group(1) + m.group(2).upper()


def _static_rules() -> list[Rule]:
    R: list[Rule] = []
    add = lambda *a, **k: R.append(Rule(*a, **k))
    spell_re = r"\b(" + "|".join(sorted(SPELL, key=len, reverse=True)) + r")\b"
    add("spelling", "spell", spell_re, lambda m, c: match_case(m.group(0), SPELL[m.group(0).lower()]), "Spelling", flags=re.I)
    add("spelling", "proper", r"\b(india|indian|rbi|sebi|gst|llp)\b",
        lambda m, c: {"india": "India", "indian": "Indian"}.get(m.group(0), m.group(0).upper()), "Proper noun or acronym")
    # dictionary spelling, then grammar (grammar.py: offline rules, no AI)
    for g, rid, pat, rep, why, fl in grammar.RULES:
        add(g, rid, pat, rep, why, flags=fl)
    # spacing (quiet)
    add("typography", "sp2", r"(\S) {2,}(?=\S)", r"\g<1> ", "Extra spaces", quiet=True)
    add("typography", "spp", r"(\S) +([,;:!?])(?!\d)", r"\g<1>\g<2>", "Space before punctuation", quiet=True)
    add("typography", "spc", r",(?=[A-Za-z(“\"])", ", ", "Space after comma", quiet=True)
    add("typography", "spd", r"([a-z]{2,})\.(?=[A-Z][a-z])", r"\g<1>. ", "Space after full stop", quiet=True)
    add("typography", "rep", r"\b([A-Za-z]+)\s+\1\b",
        lambda m, c: None if m.group(1).lower() in ("that", "had") else m.group(1), "Repeated word", flags=re.I)
    add("typography", "ie", r"\b(i\.e|e\.g)(?![.\w])", r"\g<1>.", "Abbreviation needs its full stop", flags=re.I)
    # drafting
    for a, b in DOUBLETS:
        add("drafting", "dbl-" + b, r"\b" + a + r"\b", (lambda b: lambda m, c: match_case(m.group(0), b))(b),
            f"Legal doublet: “{b}” says it once", flags=re.I)
    add("drafting", "said", r"\b(the|this|that) said\b", r"\g<1>", "“Said” as an adjective is archaic; “the” is enough", flags=re.I)
    add("drafting", "shall", r"\b(will|must)\s+(" + VERBS + r")\b",
        lambda m, c: match_case(m.group(1), "shall") + " " + m.group(2), "Use “shall” for a party’s obligation", flags=re.I)
    add("drafting", "essence", r"\btime is of essence\b", lambda m, c: match_case(m.group(0), "time is of the essence"),
        "Standard phrase is “time is of the essence”", flags=re.I)
    add("drafting", "incl", r"\bincluding,? but not limited to,?", lambda m, c: match_case(m.group(0), "including without limitation"),
        "One consistent form for non-exhaustive lists", flags=re.I)
    add("drafting", "daysnotice", r"\b(days|months|weeks)\s+((?:prior |advance |written |prior written |advance written )?)notice\b",
        r"\g<1>’ \g<2>notice", "Possessive: “days’ notice”", flags=re.I)
    for a, b in PLAIN:
        add("plain", "pl-" + b, r"\b" + a + r"\b", (lambda b: lambda m, c: match_case(m.group(0), b))(b),
            f"Plain English: “{b}”", flags=re.I)
    # numbers
    add("numbers", "num", r"(?<![(\d,.₹$/-])\b(\d{1,3})\s+" + UNIT + r"\b",
        lambda m, c: f"{num_words(m.group(1))} ({int(m.group(1))}) {m.group(2)}", "Write numbers in words and figures", flags=re.I)
    add("numbers", "pct", r"(?<![(\d.])\b(\d{1,3}(?:\.\d{1,2})?)\s?(%|percent\b|per cent\b)(?!\))",
        lambda m, c: f"{num_words(m.group(1))} per cent ({m.group(1)}%)", "Write percentages in words and figures", flags=re.I)
    # money
    add("money", "inr", r"(?:\b(?:Rs\.?|INR|Rupees)|₹)\s?(\d(?:[\d,]*\d)?(?:\.\d{1,2})?)(?!\d|,\d|\.\d)(?:\s?/-|\s?-/)?(?:\s*(lakhs?|lacs?|crores?)\b)?(?!\s*\((?:Indian|Rupees))",
        _inr, "Indian amounts: INR, lakh grouping, and the sum in words", flags=re.I)
    add("money", "usd", r"(?:\bUSD|\bUS\$|\$)\s?(\d(?:[\d,]*\d)?(?:\.\d{1,2})?)(?!\d|,\d|\.\d)(?:\s*(million|thousand|k)\b)?(?!\s*\((?:US|United))",
        _usd, "Amounts in figures and words", flags=re.I)
    # dates
    add("dates", "dmy", r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b", _dmy, "Spelled-out date, read day first. Backspace if you meant month/day")
    add("dates", "dmon", r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\.?,?\s+(\d{4})\b", _dmon, "Full month name", flags=re.I)
    add("dates", "mdy", r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b",
        lambda m, c: f"{int(m.group(2))} {m.group(1)} {m.group(3)}", "Day-first date")
    # (defined-term rules are inserted here)
    add("typography", "q1", r"(^|[\s(\[{—–\-/])\"", "\\g<1>“", "Curly quotes", quiet=True)
    add("typography", "q2", r"\"", "”", "Curly quotes", quiet=True)
    add("typography", "a1", r"(\w)'(\w)", r"\g<1>’\g<2>", "Apostrophe", quiet=True)
    add("typography", "a2", r"(^|[\s(\[{])'", "\\g<1>‘", "Quotes", quiet=True)
    add("typography", "a3", r"'", "’", "Quotes", quiet=True)
    add("typography", "cap", r"([.?!][”’)]?\s+)([a-z])", _cap_sentence, "Capital letter to start a sentence")
    return R


# ---------------------------------------------------------------- legal checks
def _s27(t):
    m = re.search(r"[^.]*\b(shall not|will not|must not|agrees not to|undertakes not to)\b[^.]*?\b(after|following|post|from the date of)\b[^.]{0,40}?\b(termination|expiry|cessation|leaving)\b[^.]*", t, re.I)
    if m and re.search(r"compet|work (for|with)|employ|engage|business|similar services", m.group(0), re.I):
        return m.group(0).strip()
    return None


def _interest(t):
    for m in re.finditer(r"(\d{1,3}(?:\.\d+)?)\s*(?:%|per cent)\)?[^.]{0,30}?\b(per annum|p\.a\.|interest)", t, re.I):
        if float(m.group(1)) > 24:
            return m.group(0)
    return None


FLAGS = [
    dict(id="s27", sev="risk", test=_s27, title="Non-compete after the contract ends",
         detail="Restraints that apply after the contract ends are generally void in India (s.27, Indian Contract Act, 1872). Limit it to the term; rely on confidentiality and non-solicitation afterwards."),
    dict(id="penalty", sev="check", re=r"\bpenalt(?:y|ies)\b", title="“Penalty” wording",
         detail="Courts award only reasonable compensation up to the stated sum (s.74). Call it liquidated damages and describe it as a genuine pre-estimate of loss.", fix="liquidated damages"),
    dict(id="interest", sev="check", test=_interest, title="Very high interest rate",
         detail="A rate this high can be read as penal and cut down (s.74). Late-payment rates of 12–18% a year are easier to defend."),
    dict(id="best", sev="check", re=r"\bbest (?:efforts|endeavours|endeavors)\b", title="“Best efforts” is unclear",
         detail="Indian courts have not settled what “best efforts” demands. “Reasonable efforts”, with the steps listed, is easier to enforce.", fix="reasonable efforts"),
    dict(id="andor", sev="check", re=r"\band/or\b", title="“and/or” is ambiguous", detail="Write “A or B, or both” so each reading is spelled out."),
    dict(id="etc", sev="check", re=r"\betc\.?(?=[\s,;)]|$)", title="“etc.” leaves the list open",
         detail="List every item, or say “including without limitation” before an example list."),
    dict(id="ouster", sev="risk", re=r"\b(?:shall not|cannot|may not|waives? (?:the|its|any|all) rights? to)\b[^.]{0,40}\b(?:approach|move|file|initiate|sue|institute)\b[^.]{0,60}\b(?:court|courts|legal proceedings|suit)\b",
         title="Bars a party from going to court", detail="Clauses that absolutely stop a party enforcing its rights in court are void (s.28). Referring disputes to arbitration is the permitted route."),
    dict(id="limit", sev="check", re=r"\b(?:claims?|rights?)\b[^.]{0,80}\b(?:barred|extinguished|forfeited|waived)\b[^.]{0,60}\bwithin\b[^.]*",
         title="Shortens the time to make a claim", detail="A clause that extinguishes rights after a period shorter than the limitation period is void (s.28(b)). Use a notice requirement instead."),
    dict(id="minor", sev="risk", re=r"\b(?:a minor|minor child|aged?\s+(?:about\s+)?(?:[a-z-]+\s+\()?(?:1[0-7]|[1-9])\)?\s+years)\b",
         title="A party may be a minor", detail="An agreement with a minor is void (s.11; Mohori Bibee v. Dharmodas Ghose). A guardian must act, and only for the minor’s benefit."),
    dict(id="oral", sev="check", re=r"\bamend\w*[^.]{0,60}\b(?:orally|verbally|oral)\b", title="Oral amendments",
         detail="Require amendments in writing signed by both Parties."),
    dict(id="unilat", sev="check", re=r"\bterminate\b[^.]{0,80}\b(?:at any time without (?:any )?(?:notice|cause|reason)|without (?:any )?(?:prior )?notice)\b",
         title="Termination without notice", detail="State a notice period, or limit immediate termination to defined breaches."),
    dict(id="unarb", sev="risk", re=r"\barbitrator[^.]{0,60}?\b(?:appointed|nominated)\s+(?:solely\s+|unilaterally\s+|only\s+)?by\s+(?:the\s+)?(?!mutual|both|Parties|parties|agreement|consent)[A-Z][A-Za-z]+",
         title="One side appoints the arbitrator", detail="A sole arbitrator picked by one party alone is not permitted (Perkins Eastman, 2019; CORE v. ECI-SPIC, 2024). Appoint by mutual agreement.", case=True),
    dict(id="fill", sev="fill", re=r"\[[^\]\n]{0,40}\]|_{4,}|\bTBD\b|\bXX+\b", title="Blank to fill in", detail="Replace this placeholder before signing.", case=True),
]
FLAGS += grammar.FLAGS
for _f in FLAGS:
    if "re" in _f:
        _f["cre"] = re.compile(_f["re"], 0 if _f.get("case") else re.I)

SEAT = dict(id="seat", sev="risk", title="No seat of arbitration",
            detail="Name the seat; it decides which court supervises the arbitration (BGS SGS Soma v. NHPC, 2019). A “venue” alone is not enough.",
            add="The seat of arbitration shall be [City] and the language of arbitration shall be English.")

# ---------------------------------------------------------------- structure
MARKER = re.compile(r"^\s*(?:(\d{1,2}(?:\.\d{1,2})+)\.?\s+|(\d{1,2})[.)]\s+|\(([a-z]{1,4})\)\s+|([a-z])[.)]\s+|([A-Z])\.\s+(?=[A-Z])|[•\-–*·]\s+)")
HEAD_RE = re.compile(r"^(definitions?|definitions and interpretation|interpretation|recitals?|background|term|duration|scope( of (work|services))?|services|deliverables|payment( terms)?|fees|fees and payment|consideration|price|rent|deposit|security deposit|confidentiality|termination|term and termination|indemnit(y|ies)|limitation of liability|liability|force majeure|governing law|governing law and jurisdiction|jurisdiction|dispute resolution|arbitration|notices?|miscellaneous|general( provisions)?|assignment|severability|entire agreement|amendments?|amendment and waiver|waiver|representations( and warranties)?|warranties|intellectual property( rights)?|non[- ]?solicitation|non[- ]?compete|non[- ]?competition|obligations( of (the )?[a-z ]+)?|maintenance|insurance|taxes|stamp duty|counterparts|data protection|compliance|audit|delivery|acceptance|warranty|effective date|exclusivity|sub-?contracting|relationship of( the)? parties|survival|costs|publicity|anti-?bribery|schedule \d+)(\s+(and|&)\s+[a-z ]{2,30})?\s*:?$", re.I)
TITLE_RE = re.compile(r"\b(agreement|contract|deed|lease|memorandum|mou|undertaking|indenture|licen[cs]e|bond|letter|power of attorney|terms|policy|declaration|affidavit|will|nda)\b", re.I)


def looks_title(t):
    return len(t) <= 90 and not re.search(r"[.;:,]$", t) and len(t.split()) <= 10 and bool(TITLE_RE.search(t))


def looks_heading(t, seen_heading):
    if len(t) > 70 or re.search(r"[.;,]$", t):
        return False
    words = t.split()
    if len(words) > 8:
        return False
    if HEAD_RE.match(t):
        return True
    if re.fullmatch(r"(between|and|by|of|to|or|witnesseth)", t, re.I):
        return False
    letters = re.sub(r"[^A-Za-z]", "", t)
    if seen_heading and len(letters) >= 3 and letters == letters.upper():
        return True
    sig = [w for w in words if re.match(r"[A-Za-z]{4,}", w)]
    return seen_heading and len(words) <= 5 and bool(sig) and all(w[0].isupper() for w in sig) and not t.endswith(":")


def alpha(n):
    s = ""
    while n > 0:
        n -= 1
        s = chr(97 + n % 26) + s
        n //= 26
    return s


def classify(paras, sets):
    """Return (kinds, nums). kinds: t title, h heading, c clause, s sub-clause, r recital, p preamble, sig, e empty."""
    kinds, nums = [], []
    h = c = s = r = 0
    seen_heading = recitals = in_sig = seen_text = False
    for t, k in zip((p.strip() for p in paras), sets):
        if re.match(r"in witness whereof", t, re.I):
            in_sig = True
        if not k:
            if not t:
                k = "e"
            elif not seen_text and looks_title(t):
                k = "t"
            elif in_sig:
                k = "sig"
            elif re.match(r"whereas\b", t, re.I):
                k = "r"
            elif re.match(r"now,?\s+(therefore|this)", t, re.I):
                k = "p"
            elif re.match(r"(\([a-z]{1,4}\)|[•\-–*·])\s", t):
                k = "s"
            elif looks_heading(t, seen_heading):
                k = "h"
            else:
                k = "sig" if in_sig else ("p" if not seen_heading else ("r" if recitals else "c"))
        num = ""
        if k == "h":
            seen_heading = True
            recitals = bool(re.match(r"(recitals?|background|preamble|whereas)\b", t, re.I))
            if not recitals:
                h += 1
                c = s = 0
                num = f"{h}."
        if k == "c":
            c += 1
            s = 0
            num = f"{h}.{c}" if h else f"{c}."
        elif k == "r":
            r += 1
            num = chr(65 + (r - 1) % 26) + "."
        elif k == "s":
            s += 1
            num = f"({alpha(s)})"
        kinds.append(k)
        nums.append(num)
        if t:
            seen_text = True
    return kinds, nums


# ---------------------------------------------------------------- engine
@dataclass
class Engine:
    on: dict = field(default_factory=lambda: {g: True for g in GROUPS})
    ignore: set = field(default_factory=set)
    terms: set = field(default_factory=set)

    suggestions: list = field(default_factory=list)  # grammar suggestions from the neural model, for the writer to decide

    def __post_init__(self):
        self._static = _static_rules()
        self._term_at = next(i for i, r in enumerate(self._static) if r.id == "q1")
        self._term_rules: list[Rule] = []
        self._term_key = ""

    # -- defined terms
    def learn_terms(self, text: str):
        for m in re.finditer(r"[“\"]([A-Z][A-Za-z0-9&\-]*(?:\s+[A-Z][A-Za-z0-9&\-]*){0,4})[”\"]", text):
            if len(m.group(1)) > 2:
                self.terms.add(m.group(1))
        if re.search(r"\bthis Agreement\b", text):
            self.terms.add("Agreement")
        key = "|".join(sorted(self.terms))
        if key == self._term_key:
            return
        self._term_key = key
        det = r"(this|the|such|each|either|both|other|neither|these|those|that)"
        rules = []
        for T in self.terms:
            P = plural(T)
            forms = re.escape(T) if T == P else re.escape(T) + "|" + re.escape(P)
            multi = " " in T
            pat = (r"(?<![“\"])\b(" + forms + r")\b") if multi else (r"\b" + det + r"\s+(" + forms + r")\b(?![”\"])")

            def rep(m, c, T=T, P=P, multi=multi):
                w = m.group(1) if multi else m.group(2)
                canon = T if w.lower() == T.lower() else P
                if w == canon or (w.isupper() and len(w) > 1):  # all capitals: a heading, leave it as set
                    return None
                return canon if multi else m.group(1) + " " + canon
            rules.append(Rule("terms", "term-" + T, pat, rep, f"“{T}” is a defined term", flags=re.I))
        self._term_rules = rules

    def rules(self):
        return self._static[:self._term_at] + self._term_rules + self._static[self._term_at:]

    # -- core
    def apply(self, s: str, ctx: dict, fixes: list) -> str:
        skip = ctx.get("skip") or ()
        only, skip_groups = ctx.get("only"), ctx.get("skip_groups") or ()
        for r in self.rules():
            if not self.on.get(r.group, True) or r.id in skip or r.group in skip_groups or (only and r.group not in only):
                continue

            def sub(m, r=r):
                src = m.group(0)
                out = r.rep(m, ctx) if callable(r.rep) else m.expand(r.rep)
                if out is None or out == src:
                    return src
                key = r.id + "|" + src.strip().lower()
                if key in self.ignore:
                    return src
                if not r.quiet:
                    fixes.append(Fix(r.id, r.group, src.strip(), out.strip(), r.why, key))
                return out
            s = r.re.sub(sub, s)
        return s

    def fix_typed(self, buf: str, line_start: bool, typing: bool = True, skip=(), context: str = "auto", neural: bool = False):
        """Correct the text typed so far on this line. Returns (new_text, fixes).
        `skip` names rules to leave out (Word does its own smart quotes). `context`: "contract" in a contract
        editor (Word), "auto" elsewhere (each sentence is judged on its own: messages get no drafting fixes).
        Mid-sentence only context-free fixes run (spelling, typography); when the sentence ends, it is read as
        a whole (brain.py) and gets grammar and, if it is contract language, drafting fixes."""
        from . import brain
        self.learn_terms(buf)
        fixes: list[Fix] = []
        ended = (not typing) or bool(re.search(r"[.;?!:][”’\")]?\s*$", buf))
        if ended:
            new = brain.proofread(buf, self, context, fixes, skip=skip, wait=False, neural=neural)
        else:
            new = self.apply(buf, {"typing": typing, "skip": skip, "skip_groups": brain.DRAFTING_GROUPS}, fixes)
        if line_start and self.on.get("typography"):
            m = re.match(r"(\s*[“\"‘(]?)([a-z])", new)
            if m and re.search(r"\s", new[m.end():]) and ("bcap|" + new.split(" ")[0].lower()) not in self.ignore:
                new = m.group(1) + m.group(2).upper() + new[m.end():]
                w = new.split(" ")[0]
                fixes.append(Fix("bcap", "typography", w.lower(), w, "Capital letter to start a paragraph", "bcap|" + w.lower()))
        return new, fixes

    def check(self, text: str):
        """Legal checks on a piece of text. Returns a list of flag dicts."""
        out = []
        for f in FLAGS:
            if "test" in f:
                v = f["test"](text)
                if v:
                    out.append(dict(rule=f["id"], sev=f["sev"], title=f["title"], detail=f["detail"], match=v, fix=f.get("fix")))
            else:
                for m in f["cre"].finditer(text):
                    out.append(dict(rule=f["id"], sev=f["sev"], title=f["title"], detail=f["detail"], match=m.group(0), fix=f.get("fix")))
        return out

    def check_document(self, text: str):
        flags = self.check(text) + list(self.suggestions)
        try:
            flags += streamline.review(text.split("\n"))
        except Exception:
            pass
        if re.search(r"arbitrat", text, re.I) and not re.search(r"\bseat\b", text, re.I):
            m = re.search(r"[^.\n]*arbitrat[^.\n]*\.?", text, re.I)
            flags.append(dict(rule="seat", sev="risk", title=SEAT["title"], detail=SEAT["detail"], match=m.group(0).strip() if m else "", fix=None, add=SEAT["add"]))
        try:
            from . import knowledge
            flags += knowledge.check(text)
        except Exception:
            pass
        order = {"risk": 0, "check": 1, "fill": 2}
        flags.sort(key=lambda f: order.get(f["sev"], 1))
        return flags

    # -- whole documents
    def process_document(self, paras: list[str]):
        """Tidy and structure a list of paragraphs. Returns (texts, kinds, nums, fixes)."""
        from . import brain
        paras = [p.replace(" ", " ").replace("\t", " ").rstrip() for p in paras]
        if self.on.get("spelling"):
            grammar.SPELLER.load()
            grammar.SPELLER.learn_document("\n".join(paras))
        first = next((p for p in paras if p.strip()), "")
        if looks_title(first.strip()) and re.search(r"\bagreement\b", first, re.I):
            self.terms.add("Agreement")
            self._term_key = ""
        self.learn_terms("\n".join(paras))
        n = len(paras)
        sets: list = [None] * n
        out, fixes = [], []
        in_sig = False
        for i, t in enumerate(paras):
            if re.match(r"\s*in witness whereof", t, re.I):
                in_sig = True
            if in_sig:
                sets[i] = "sig"
            elif self.on.get("structure"):
                m = MARKER.match(t)
                if m:
                    sets[i] = ("s" if len(m.group(1).split(".")) >= 3 else "c") if m.group(1) else "h" if m.group(2) else "r" if m.group(5) else "s"
                    t = t[m.end():]
            f: list[Fix] = []
            t = brain.proofread(t, self, "contract", f)
            if self.on.get("typography") and sets[i] not in ("s", "sig"):
                m = re.match(r"(\s*[“\"‘(]?)([a-z])", t)
                if m:
                    t = m.group(1) + m.group(2).upper() + t[m.end():]
            for x in f:
                x.para = i
            fixes += f
            out.append(t.strip())
        if self.on.get("spelling"):
            out, changes = streamline.unify_spelling(out)
            for i, old, new in changes:
                fixes.append(Fix("unify", "spelling", old, new, "One spelling convention for the whole document", "unify|" + old.lower(), i))
        kinds, nums = classify(out, sets)
        if self.on.get("structure"):
            changed = False
            for i, t in enumerate(out):
                if sets[i] == "h" and (len(t) > 70 or (re.search(r"[.;]$", t) and len(t.split()) > 6)):
                    sets[i] = "c"
                    changed = True
            if changed:
                kinds, nums = classify(out, sets)
            for i, t in enumerate(out):
                k = kinds[i]
                if k == "h" and re.search(r"[.:;]$", t):
                    out[i] = t[:-1]
                elif k in ("c", "r", "s") and re.search(r"[A-Za-z0-9)”’\]]$", t):
                    nxt = next((j for j in range(i + 1, n) if out[j].strip()), None)
                    end = ";" if k == "s" and nxt is not None and kinds[nxt] == "s" else "."
                    out[i] = t + end
                    lw = t.split()[-1]
                    fixes.append(Fix("stop", "structure", lw, lw + end, "Clauses end with a full stop", "stop|" + str(i), i))
        else:
            kinds, nums = classify(out, [None] * n)
            nums = [""] * n
        return out, kinds, nums, fixes

    @staticmethod
    def as_plain(texts, kinds, nums) -> str:
        lines = []
        for t, k, n in zip(texts, kinds, nums):
            if k == "t":
                lines.append(t.upper())
            elif k == "h":
                lines.append((n + "\t" if n else "") + t.upper())
            elif k == "s":
                lines.append("\t" + n + "\t" + t)
            elif n:
                lines.append(n + "\t" + t)
            else:
                lines.append(t)
        return "\n".join(lines)
