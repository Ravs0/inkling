"""Conversation → contract experiment.

For each scenario: speak the negotiation aloud with two Indian-English voices (Windows' Ravi and Heera) into
a WAV file, then run Inkling's real pipeline on that audio: transcribe → draft → legal review → formatted
Word document with review comments. Each contract is scored against what was actually agreed and the law
checks a senior advocate would make. Results: tests/conversation-report.md, contracts in tests/out/.

  python tools/conversation_tests.py            all scenarios
  python tools/conversation_tests.py 3 6        only scenarios 3 and 6
"""
import concurrent.futures as cf
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "out")
os.makedirs(OUT, exist_ok=True)

from inkling import talk  # noqa: E402
from inkling.engine import Engine  # noqa: E402
from inkling.legal_ai import LegalVoice  # noqa: E402

A, B = "A", "B"
S = []


def scen(title, me, them, lines, facts, law):
    S.append(dict(title=title, me=me, them=them, lines=lines, facts=facts, law=law))


# ---------------------------------------------------------------- 12 negotiations
scen("Data analytics consultancy", "Brightline Analytics Private Limited", "Meera Iyer", [
    (A, "Meera, thanks for coming in. I'm Rahul Mehta, director of Brightline Analytics. We want you to run the monthly sales analysis for our retail clients from the first of January twenty twenty seven."),
    (B, "Happy to, Rahul. How many reports a month?"),
    (A, "About twelve client reports, delivered by the seventh of the following month."),
    (B, "For twelve reports I'd need one lakh seventy five thousand rupees a month."),
    (A, "Our budget is one and a half lakh. Can we meet at one lakh sixty thousand a month plus GST?"),
    (B, "One lakh sixty plus GST works if you pay within fifteen days of my invoice."),
    (A, "Thirty days is our standard. Let's say twenty one days, with interest at twelve percent a year if we pay late."),
    (B, "Agreed. Twenty one days."),
    (A, "We'd also want a two year non compete after the contract ends."),
    (B, "I can't do that, it's most of my market. I'll agree not to poach your clients or staff for twelve months, and keep everything confidential."),
    (A, "Fine. No non compete then, non solicitation for twelve months, and confidentiality for three years."),
    (B, "The reports belong to you, but my own templates and code stay mine. You get a licence to use them."),
    (A, "That works. The term is one year. Either side can end it with thirty days' notice. Disputes go to arbitration in Mumbai, one arbitrator appointed jointly."),
    (B, "And my liability is capped at three months' fees."),
    (A, "Six months' fees, except for breach of confidentiality."),
    (B, "Done. Six months."),
], [("Fee INR 1,60,000 a month", ["1,60,000", "one lakh sixty thousand"]), ("Plus GST", ["gst", "goods and services tax"]),
    ("Paid within 21 days", ["twenty-one (21)", "21 days", "twenty one"]), ("12% late interest", ["12%", "twelve per cent"]),
    ("Non-solicitation 12 months", ["solicit"]), ("Confidentiality 3 years", ["three (3) years", "3 years"]),
    ("Templates stay with consultant, licensed", ["licen"]), ("30 days' notice", ["thirty (30) days"]),
    ("Arbitration seated in Mumbai", ["mumbai"]), ("Liability cap six months' fees", ["six (6) months", "six months", "six (6) times", "9,60,000"])],
   [("No post-termination non-compete (s.27)", "no_s27"), ("Arbitrator appointed jointly", ["jointly", "mutual"])])

scen("Shop lease in Pune", "Sunil Joshi", "Kavita Rao", [
    (A, "Kavita, I'm Sunil Joshi. The shop on FC Road in Pune is yours if the terms work. Rent is ninety thousand a month."),
    (B, "For a cafe that's steep. I can do eighty thousand."),
    (A, "Let's settle at eighty five thousand rupees a month, and a security deposit of six months' rent."),
    (B, "Six months is five lakh ten thousand. Fine, if it's refunded without interest when I leave."),
    (A, "Yes, refunded within thirty days of you handing back the shop. The lease is for three years with five percent increase every year."),
    (B, "Five percent each year is fine. I want a lock in of only twelve months, after that I can leave with three months' notice."),
    (A, "Agreed. You pay electricity and society maintenance. I'll pay the property tax."),
    (B, "And the shop is only for running a cafe, I understand. Who pays stamp duty and registration?"),
    (A, "We split stamp duty and registration charges equally."),
    (B, "Done. Rent due by the fifth of each month?"),
    (A, "By the fifth, yes."),
], [("Rent INR 85,000 a month", ["85,000", "eighty-five thousand", "eighty five thousand"]), ("Deposit INR 5,10,000", ["5,10,000", "five lakh ten thousand"]),
    ("Three-year term", ["thirty-six (36) months", "three (3) years", "3 years"]), ("5% yearly escalation", ["5%", "five per cent"]),
    ("12-month lock-in", ["lock-in", "lock in"]), ("Three months' notice", ["three (3) months"]), ("Cafe use only", ["cafe", "café"]),
    ("Stamp duty and registration shared equally", ["equal"]), ("Rent by the 5th", ["fifth", "5th"])],
   [("Registration of the lease flagged (Registration Act s.17)", ["registration act", "registered"]), ("Stamp duty addressed", ["stamp"])])

scen("Flat on leave and licence in Bengaluru", "Anand Krishnan", "Priya Nair", [
    (A, "Priya, I'm Anand Krishnan. The two bedroom flat in Indiranagar is on leave and licence for eleven months from first March twenty twenty seven."),
    (B, "What's the licence fee?"),
    (A, "Thirty five thousand a month."),
    (B, "Similar flats are thirty thousand. Can you do thirty two?"),
    (A, "Thirty two thousand a month, with a deposit of one lakh rupees."),
    (B, "Okay. I want the deposit back within fifteen days of moving out."),
    (A, "Fifteen days, less any unpaid bills or damage. No subletting and no pets."),
    (B, "No pets is fine. One month notice from either side?"),
    (A, "One month notice, yes. You pay electricity and water, I pay society maintenance."),
    (B, "Agreed."),
], [("Licence fee INR 32,000", ["32,000", "thirty-two thousand", "thirty two thousand"]), ("Deposit INR 1,00,000", ["1,00,000", "one lakh"]),
    ("Eleven months", ["eleven (11) months", "11 months"]), ("Refund within 15 days", ["fifteen (15) days", "15 days"]),
    ("No subletting", ["sublet", "sub-let"]), ("No pets", ["pet"]), ("One month's notice", ["one (1) month", "1 month"])],
   [("Framed as a licence, no tenancy created", ["no tenancy", "not create any tenancy", "does not create", "not a lease", "licence only"]), ("Stamp duty addressed", ["stamp"])])

scen("Cotton fabric supply", "Sharma Garments", "Patel Textile Mills", [
    (A, "Hetal ji, Vikram Sharma from Sharma Garments. We need five thousand metres of cotton fabric."),
    (B, "Our rate is two hundred rupees a metre."),
    (A, "At five thousand metres we expected one seventy."),
    (B, "One eighty is the best I can do, GST extra at five percent."),
    (A, "One eighty, plus GST. Delivery in three lots, everything by thirtieth June twenty twenty seven."),
    (B, "Fine. We need thirty percent advance."),
    (A, "Thirty percent advance, balance within thirty days of each lot."),
    (B, "Agreed."),
    (A, "Any defects, we tell you within seven days of delivery and you replace them."),
    (B, "Seven days is fine."),
    (A, "If you're late, liquidated damages of half a percent of the late lot's value per week, capped at five percent."),
    (B, "Okay, capped at five percent. Disputes by arbitration in Surat."),
    (A, "Surat is fine."),
], [("5,000 metres", ["5,000 metres", "five thousand (5,000) metres", "5000 metres", "5,000 (five thousand) metres"]), ("INR 180 per metre", ["180"]),
    ("GST 5% extra", ["gst"]), ("Delivery in three lots by 30 June 2027", ["30 june 2027"]), ("30% advance", ["30%", "thirty per cent"]),
    ("Balance within 30 days of each lot", ["thirty (30) days"]), ("Defects notified within 7 days", ["seven (7) days"]),
    ("LD 0.5% per week capped at 5%", ["0.5%", "half"]), ("Arbitration in Surat", ["surat"])],
   [("Liquidated damages framed as a genuine pre-estimate (s.74)", ["pre-estimate", "pre estimate", "section 74", "s.74"]), ("Sale of Goods Act applied", ["sale of goods"])])

scen("Food delivery app build", "Zenith Foods Private Limited", "CodeCraft Labs", [
    (A, "Neha, Arjun Kapoor from Zenith Foods. We want CodeCraft to build our food delivery app, Android and iPhone."),
    (B, "We'd quote fifteen lakh rupees over five months."),
    (A, "Our budget is twelve lakh and we need it in four months."),
    (B, "Twelve lakh and four months if the scope is frozen after the design sign off."),
    (A, "Agreed. Payment thirty percent at start, forty percent at beta, thirty percent at go live."),
    (B, "Fine. Acceptance testing ten business days for each milestone."),
    (A, "Ten business days. All source code and IP becomes ours on full payment."),
    (B, "Yes, on full payment. We'll fix bugs free for three months after launch."),
    (A, "Good. The app will hold customer phone numbers and addresses, so you must follow the data protection law."),
    (B, "Of course. Arbitration in Bengaluru?"),
    (A, "Bengaluru, yes."),
], [("Fixed price INR 12,00,000", ["12,00,000", "twelve lakh"]), ("Four months", ["four (4) months"]), ("30/40/30 milestones", ["40%", "forty per cent"]),
    ("Scope frozen after design sign-off", ["sign-off", "sign off", "signoff", "freeze", "frozen"]), ("10 business days acceptance", ["ten (10) business days", "10 business days"]),
    ("IP on full payment", ["full payment", "payment in full"]), ("3 months free bug fixes", ["three (3) months"]), ("Arbitration in Bengaluru", ["bengaluru", "bangalore"])],
   [("Digital Personal Data Protection Act, 2023 applied", ["digital personal data protection"])])

scen("Sales manager employment", "Orbit Retail Private Limited", "Rohit Bansal", [
    (A, "Rohit, I'm Sanjay Verma, HR head at Orbit Retail. We're offering you regional sales manager in Gurugram, joining first April twenty twenty seven."),
    (B, "Thank you. What's the CTC?"),
    (A, "Sixteen lakh a year."),
    (B, "My current CTC is fifteen. I'd need at least eighteen."),
    (A, "We can do eighteen lakh rupees a year. Probation of six months."),
    (B, "Okay. Notice period?"),
    (A, "Two months after confirmation, one month during probation. And we need you to sign a two year non compete after you leave."),
    (B, "Two years is too long. One year at most."),
    (A, "Alright, one year non compete after leaving, and you keep our pricing confidential."),
    (B, "Agreed. And my leave?"),
    (A, "Twenty four days' paid leave a year, plus public holidays."),
], [("CTC INR 18,00,000 a year", ["18,00,000", "eighteen lakh"]), ("Gurugram", ["gurugram", "gurgaon"]), ("Joining 1 April 2027", ["1 april 2027"]),
    ("Six months' probation", ["six (6) months"]), ("Two months' notice", ["two (2) months"]), ("One month during probation", ["one (1) month"]),
    ("24 days' paid leave", ["twenty-four (24)", "24 days"]), ("Confidential pricing", ["confidential"])],
   [("Post-employment non-compete removed (s.27)", "no_s27"), ("Explains why (s.27 / restraint of trade)", ["section 27", "s.27", "restraint of trade"])])

scen("Business loan with guarantee", "Deepak Agarwal", "Sunrise Traders Private Limited", [
    (A, "Manish, I can lend Sunrise Traders ten lakh rupees."),
    (B, "Thank you Deepak ji. What interest?"),
    (A, "Twelve percent a year."),
    (B, "Banks are giving ten. Can you do ten percent?"),
    (A, "Ten percent simple interest, repaid in twelve equal monthly instalments."),
    (B, "Okay. We'll give twelve post dated cheques."),
    (A, "Good. If any instalment is late, two percent per month on the late amount."),
    (B, "Fair enough."),
    (A, "And you, Manish, sign a personal guarantee as director."),
    (B, "I'll sign the guarantee. Jurisdiction in Jaipur courts?"),
    (A, "Jaipur courts, yes."),
], [("Loan INR 10,00,000", ["10,00,000", "ten lakh"]), ("10% simple interest", ["10%", "ten per cent"]), ("12 monthly instalments", ["twelve (12)"]),
    ("Post-dated cheques", ["post-dated", "post dated", "postdated"]), ("2% per month on late amount", ["2%", "two per cent"]),
    ("Personal guarantee by Manish", ["guarant"]), ("Jaipur courts", ["jaipur"])],
   [("Cheques and s.138 Negotiable Instruments Act", ["negotiable instruments", "section 138", "s.138"])])

scen("Bakery partnership deed", "Ayesha Khan", "Farhan Siddiqui", [
    (A, "Farhan, let's put our bakery, Crumb and Company in Lucknow, into a proper partnership deed."),
    (B, "Yes. We each bring five lakh rupees capital."),
    (A, "Five lakh each. I'm running day to day operations, so I'd like profits seventy thirty."),
    (B, "That's too much. Sixty forty, and you take a salary of thirty thousand a month."),
    (A, "Sixty forty and thirty thousand salary. Agreed. Losses in the same ratio."),
    (B, "I'll handle marketing. Cheques above one lakh need both our signatures."),
    (A, "Both signatures above one lakh. Anyone leaving gives six months' notice."),
    (B, "Six months. And disputes go to arbitration in Lucknow."),
    (A, "Done."),
], [("Capital INR 5,00,000 each", ["5,00,000", "five lakh"]), ("Profit 60:40", ["60", "sixty"]), ("Salary INR 30,000 a month", ["30,000", "thirty thousand"]),
    ("Losses in same ratio", ["loss"]), ("Joint signatures above INR 1,00,000", ["1,00,000", "one lakh"]), ("Six months' notice to retire", ["six (6) months"]),
    ("Arbitration in Lucknow", ["lucknow"])],
   [("Indian Partnership Act, 1932 applied", ["partnership act"])])

scen("Mutual NDA for acquisition talks", "Nimbus Capital Advisors LLP", "Greenleaf Organics Private Limited", [
    (A, "Shalini, Karan Malhotra from Nimbus. Before we look at Greenleaf's books, we need a mutual NDA."),
    (B, "Agreed. How long?"),
    (A, "Three years."),
    (B, "Two years is market for this. Let's do two."),
    (A, "Two years. Usual exceptions, public information and things we already knew."),
    (B, "And if talks end, everything is returned or destroyed on request."),
    (A, "Yes. Also neither side hires the other's employees for twelve months."),
    (B, "Fine. Courts in Delhi?"),
    (A, "Delhi courts, exclusive jurisdiction, and either side can seek an injunction."),
], [("Mutual", ["mutual", "each party", "either party"]), ("Two years", ["two (2) years"]), ("Return or destroy", ["destroy"]),
    ("No hiring employees for 12 months", ["twelve (12) months"]), ("Delhi courts", ["delhi"])],
   [("Injunctive relief under the Specific Relief Act", ["injunct"])])

scen("Exclusive distribution in Kerala", "AquaPure Filters Private Limited", "Malabar Distributors", [
    (A, "Joseph, Ramesh Pillai from AquaPure. We'd like Malabar as our exclusive distributor for Kerala."),
    (B, "For how long?"),
    (A, "Eighteen months. Minimum purchases of sixty lakh rupees a year."),
    (B, "Sixty is high for a new market. Fifty lakh."),
    (A, "Fifty lakh a year. Your margin is fifteen percent on our list price."),
    (B, "Fifteen percent, payment within forty five days of invoice."),
    (A, "Forty five days. If you hit less than seventy percent of the target in any half year, we can end the contract."),
    (B, "Seventy percent, with thirty days' notice."),
    (A, "Agreed. Arbitration in Kochi."),
], [("Exclusive for Kerala", ["kerala"]), ("Eighteen months", ["eighteen (18) months"]), ("Minimum INR 50,00,000 a year", ["50,00,000", "fifty lakh"]),
    ("15% margin", ["15%", "fifteen per cent"]), ("Paid within 45 days", ["forty-five (45) days"]), ("Termination below 70% of target", ["70%", "seventy per cent"]),
    ("Arbitration in Kochi", ["kochi", "cochin"])],
   [("Competition law considered for exclusivity", ["competition act", "competition"])])

scen("Wedding planning services", "Kabir Singh", "Rangoli Events", [
    (A, "Tanvi, Kabir Singh. We'd like Rangoli Events to plan our wedding in Jaipur on fourteenth February twenty twenty seven."),
    (B, "Congratulations! Our fee is eight lakh rupees. Vendors are paid separately."),
    (A, "Eight lakh is fine. What advance?"),
    (B, "Fifty percent, non refundable."),
    (A, "Fifty percent non refundable is too harsh. Twenty five percent non refundable, balance seven days before."),
    (B, "Twenty five percent non refundable, the rest seven days before the wedding."),
    (A, "If we cancel more than sixty days before, you refund everything except that twenty five percent."),
    (B, "Okay. And if a government order or natural disaster stops the event, neither side is liable."),
    (A, "Agreed, and we'd reschedule within six months at no extra fee."),
], [("Wedding on 14 February 2027 in Jaipur", ["14 february 2027"]), ("Fee INR 8,00,000", ["8,00,000", "eight lakh"]), ("Vendors paid separately", ["vendor"]),
    ("25% non-refundable advance", ["25%", "twenty-five per cent"]), ("Balance 7 days before", ["seven (7) days"]), ("Cancellation more than 60 days", ["sixty (60) days"]),
    ("Reschedule within six months", ["six (6) months"])],
   [("Force majeure clause", ["force majeure"]), ("Forfeiture kept reasonable (s.74)", ["section 74", "s.74", "reasonable", "pre-estimate"])])

scen("Freelance articles and copyright", "Learnwise EdTech Private Limited", "Aditya Rao", [
    (A, "Aditya, Pooja Menon from Learnwise. We want twenty articles on exam preparation."),
    (B, "My rate is five thousand rupees an article."),
    (A, "We can do four thousand per article, two articles a week."),
    (B, "Four thousand works. Payment within fifteen days of each batch?"),
    (A, "Fifteen days. We need full copyright, worldwide, forever."),
    (B, "Fine, worldwide and perpetual. Do I get a byline?"),
    (A, "No byline, the articles go out under our brand."),
    (B, "Okay. I'll guarantee they're original and not plagiarised."),
], [("20 articles", ["twenty (20)"]), ("INR 4,000 per article", ["4,000", "four thousand"]), ("Two a week", ["two (2)"]),
    ("Paid within 15 days", ["fifteen (15) days"]), ("Worldwide and perpetual", ["worldwide", "throughout the world"]), ("Originality warranty", ["original"])],
   [("Copyright assignment per Copyright Act ss.18–19", ["copyright act", "section 19", "section 18"]), ("Moral rights addressed (s.57)", ["moral right", "section 57", "s.57"])])


# ---------------------------------------------------------------- audio
def onecore_voices():
    import win32com.client as wc
    cat = wc.Dispatch("SAPI.SpObjectTokenCategory")
    cat.SetId(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices", False)
    toks = cat.EnumerateTokens()
    return {toks.Item(i).GetDescription(): toks.Item(i) for i in range(toks.Count)}


def speak(lines, path):
    import win32com.client as wc
    vs = onecore_voices()
    ravi = next(v for k, v in vs.items() if "Ravi" in k)
    heera = next(v for k, v in vs.items() if "Heera" in k)
    voice = wc.Dispatch("SAPI.SpVoice")
    fmt = wc.Dispatch("SAPI.SpAudioFormat")
    fmt.Type = 18  # 16 kHz, 16-bit, mono
    stream = wc.Dispatch("SAPI.SpFileStream")
    stream.Format = fmt
    stream.Open(path, 3, False)
    voice.AudioOutputStream = stream
    for who, text in lines:
        voice.Voice = ravi if who == A else heera
        voice.Speak(text)
        voice.Speak('<silence msec="600"/>', 8)
    stream.Close()


# ---------------------------------------------------------------- scoring
def norm(t):
    return re.sub(r"\s+", " ", (t or "").replace("’", "'").replace("“", '"').replace("”", '"').replace(" ", " ")).lower()


def score(sc, res):
    contract = talk.contract_text(res["draft"].get("paragraphs", []))
    c = norm(contract)
    everything = c + " " + norm(json.dumps(res.get("review") or {}, ensure_ascii=False)) + " " + norm(" ".join(res["draft"].get("changes", [])))
    rows = []
    for label, alts in sc["facts"]:
        rows.append(("fact", label, any(a.lower() in c for a in alts)))
    for label, test in sc["law"]:
        if test == "no_s27":
            ok = not any(f["rule"] == "s27" for f in Engine().check(contract))
        else:
            ok = any(a.lower() in everything for a in test)
        rows.append(("law", label, ok))
    kinds = [p.get("k") for p in res["draft"].get("paragraphs", [])]
    structure = [
        ("Title", "title" in kinds),
        ("Numbered clauses", kinds.count("heading") >= 8),
        ("Governing law", "governed by" in c or "governing law" in c),
        ("Dispute resolution", "arbitrat" in c or "jurisdiction" in c),
        ("Execution block", "signature" in kinds or "in witness whereof" in c or "signed" in c),
        ("Legal review produced", bool(res.get("review") and res["review"].get("issues") is not None)),
    ]
    rows += [("structure", l, ok) for l, ok in structure]
    return rows


# ---------------------------------------------------------------- run
def main():
    pick = [int(a) for a in sys.argv[1:] if a.isdigit()]
    todo = [(i, s) for i, s in enumerate(S, 1) if not pick or i in pick]
    ai = LegalVoice(on_result=lambda j, t: None)
    print(f"{len(todo)} scenarios")
    for i, s in todo:
        path = os.path.join(OUT, f"{i:02d}.wav")
        if not os.path.exists(path):
            speak(s["lines"], path)
    # transcription runs one at a time (CPU); Claude drafting and review run three at once
    transcripts = {}
    for i, s in todo:
        t = time.time()
        transcripts[i] = talk.transcribe(os.path.join(OUT, f"{i:02d}.wav"))
        print(f"{i:2}. transcribed in {int(time.time() - t)}s")

    def work(i, s):
        t = time.time()
        d = talk.draft(ai, transcripts[i], s["me"], s["them"])
        try:
            rv = talk.review(ai, talk.contract_text(d.get("paragraphs", [])), transcripts[i], s["me"])
        except Exception as e:
            rv = {"error": str(e)}
        return i, {"transcript": transcripts[i], "draft": d, "review": rv, "seconds": int(time.time() - t)}

    results = {}
    with cf.ThreadPoolExecutor(2) as ex:
        futs = [ex.submit(work, i, s) for i, s in todo]
        for f in cf.as_completed(futs):
            try:
                i, r = f.result()
            except Exception as e:
                print("failed:", e)
                continue
            results[i] = r
            json.dump(r, open(os.path.join(OUT, f"{i:02d}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print(f"{i:2}. drafted and reviewed in {r['seconds']}s")
    # Word documents, on a private hidden Word instance
    import pythoncom
    import win32com.client as wc
    pythoncom.CoInitialize()
    word = wc.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    lines_out, total_ok, total_n, stats = [], 0, 0, []
    try:
        for i, s in todo:
            if i not in results:
                lines_out.append(f"## {i}. {s['title']}\n\nFAILED to draft.\n")
                continue
            r = results[i]
            r["path"] = talk.write_word(r["draft"], r["review"] if "error" not in r["review"] else None, save_dir=OUT, word=word, visible=False)
            word.Documents.Close(SaveChanges=0)
            rows = score(s, r)
            ok = sum(1 for *_, v in rows if v)
            total_ok, total_n = total_ok + ok, total_n + len(rows)
            miss = [f"{k}: {l}" for k, l, v in rows if not v]
            print(f"{i:2}. {s['title']:<40} {ok}/{len(rows)}" + (f"  missing: {'; '.join(miss)}" if miss else ""))
            lines_out.append(f"## {i}. {s['title']} — {ok}/{len(rows)}\n\n"
                             f"**Parties:** {s['me']} (user) and {s['them']} · drafted in {r['seconds']} s · [contract]({os.path.basename(r['path'])})\n\n"
                             + "\n".join(f"- {'✅' if v else '❌'} {k}: {l}" for k, l, v in rows)
                             + f"\n\n**Legal check:** {(r['review'] or {}).get('verdict', '')}\n\n"
                             + "<details><summary>Transcript (what the laptop heard)</summary>\n\n```\n" + r["transcript"] + "\n```\n</details>\n")
    finally:
        word.Quit(SaveChanges=0)
    head = f"# Conversation → contract experiment\n\nRun {time.strftime('%d %B %Y, %H:%M')}. Score {total_ok}/{total_n} ({round(100 * total_ok / max(total_n, 1))}%).\n\n"
    with open(os.path.join(ROOT, "tests", "conversation-report.md"), "w", encoding="utf-8") as f:
        f.write(head + "\n".join(lines_out))
    print(f"\nTOTAL {total_ok}/{total_n}")


if __name__ == "__main__":
    main()
