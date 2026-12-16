"""A day of conversations, heard hands-free.

Eight conversations (corporate, two ordinary people, friends; five with a deal, three without) are spoken
with three voices into ONE continuous recording, separated by silence, exactly as a microphone would hear
them. The recording is fed through Inkling's real Listener: it must split the day into conversations,
draft contracts for the five deals, and stay quiet for the three that aren't deals.
Results: tests/listening-report.md; contracts in tests/out-listen/.
"""
import json
import os
import re
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
OUT = os.path.join(ROOT, "tests", "out-listen")
os.makedirs(OUT, exist_ok=True)

from inkling import talk  # noqa: E402
from inkling.engine import Engine  # noqa: E402
from inkling.legal_ai import LegalVoice  # noqa: E402
from inkling.listen import Listener  # noqa: E402

A, B, C = "A", "B", "C"
DAY = []


def conv(kind, title, deal, lines, facts=(), law=()):
    DAY.append(dict(kind=kind, title=title, deal=deal, lines=lines, facts=list(facts), law=list(law)))


conv("Friends", "Cricket and movie chat (no deal)", False, [
    (A, "Bro, did you watch the match last night? Kohli was unreal."),
    (B, "Yaar, I was at the stadium! Tickets cost me three thousand rupees each, total daylight robbery."),
    (A, "Three thousand? I paid fifteen hundred for the last one. Prices have gone crazy."),
    (B, "Totally. Anyway, are we watching the new Shah Rukh movie on Saturday?"),
    (A, "Yes, book it, I'll pay you back for my ticket, it's like four hundred."),
    (B, "Done, chill. Let's get biryani after."),
])
conv("Corporate", "Managed IT services for a bank", True, [
    (A, "Good afternoon. I'm Rajesh Iyer, head of procurement at Unity Cooperative Bank. With me is Farah, our chief information security officer."),
    (B, "Thank you, Rajesh. Vikram Sethi, sales director at Nexgen Infotech. We'd like to run your branch IT support and network monitoring."),
    (A, "Your proposal says five lakh rupees a month. We were expecting closer to four."),
    (B, "For twenty four by seven monitoring of eighty branches, we can come down to four lakh fifty thousand a month plus GST."),
    (A, "Four fifty works, for a three year term."),
    (C, "From a security side, all bank data stays in India, and we need audit rights for us and for the Reserve Bank."),
    (B, "Agreed. Data stays in India, and you and RBI can audit us with reasonable notice."),
    (C, "Uptime must be ninety nine point five percent a month."),
    (B, "Ninety nine point five. If we miss it, a service credit of five percent of the monthly fee for each half percent below, capped at twenty percent."),
    (A, "Fine. And we can end the contract for convenience with ninety days' notice."),
    (B, "Ninety days' notice is acceptable. Payment within thirty days of invoice."),
    (A, "Thirty days. We have a deal."),
], [("INR 4,50,000 a month", ["4,50,000", "four lakh fifty thousand"]), ("Three-year term", ["three (3) years", "thirty-six (36) months"]),
    ("99.5% uptime", ["99.5"]), ("Service credit 5% per 0.5%", ["5%", "five per cent"]), ("Credits capped at 20%", ["20%", "twenty per cent"]),
    ("Data stays in India", ["india"]), ("90 days' termination for convenience", ["ninety (90) days"]), ("Paid within 30 days", ["thirty (30) days"])],
   [("RBI outsourcing and audit rules applied", ["reserve bank", "rbi"])])
conv("Two ordinary people", "Carpenter's quote, no agreement (no deal)", False, [
    (A, "Bhaiya, how much for a wardrobe in the bedroom, eight feet wide?"),
    (B, "With good plywood and laminate, around sixty five thousand rupees."),
    (A, "Sixty five is a lot. Another carpenter said fifty."),
    (B, "He'll use cheaper wood. I can do sixty, not less."),
    (A, "Let me think about it and discuss with my wife. I'll call you next week."),
    (B, "Okay sir, call me whenever."),
])
conv("Friends", "Food-truck loan between friends", True, [
    (A, "Arre Sameer, how's the food truck plan going?"),
    (B, "Bro, it's almost there. I just need fifty thousand rupees for the new tandoor and the gas connection."),
    (A, "Fifty thousand? I can lend you that, yaar."),
    (B, "Seriously? I'll pay interest, whatever you want."),
    (A, "No interest, we're friends. Just pay it back by thirtieth June twenty twenty seven."),
    (B, "Done. I'll pay in three instalments, April, May and June."),
    (A, "Perfect. I'll transfer it to your account on Monday."),
    (B, "And free kebabs for life, bro. Thanks Karan."),
], [("Loan of INR 50,000", ["50,000", "fifty thousand"]), ("No interest", ["no interest", "interest-free", "free of interest", "without interest"]),
    ("Repaid by 30 June 2027", ["30 june 2027"]), ("Three instalments", ["three (3)"])],
   [("Friendly loan framed lawfully (written acknowledgement, no penalty)", ["acknowledg", "limitation", "section 25", "s.25", "consideration"])])
conv("Corporate", "Team planning a client presentation (no deal)", False, [
    (A, "Neha, for the Sharma account pitch on Thursday, can you update the budget slide?"),
    (B, "Sure. Their marketing budget is about two crore for the year, so we should propose forty lakh for digital."),
    (A, "Good. Put the case study from last quarter in, and the twelve percent growth number."),
    (B, "Will do. I'll send you the draft by tomorrow evening."),
    (A, "Great, thanks."),
])
conv("Two ordinary people", "Neighbours selling a used car", True, [
    (A, "Mr Reddy, I heard you're selling the white Swift."),
    (B, "Yes, it's a twenty twenty one model, forty two thousand kilometres. I'm asking three lakh fifty thousand."),
    (A, "Three fifty is high. Similar ones are three lakh online."),
    (B, "It's single owner, full service history. Three lakh twenty thousand, final."),
    (A, "Three twenty, okay. I'll give twenty thousand rupees as token today, the balance when the RC is transferred."),
    (B, "Fine. I'll clear the pending challans before transfer and sign forms twenty nine and thirty."),
    (A, "And I take it as it is, after my mechanic checks it on Saturday."),
    (B, "As is. Handover on Sunday with both keys and the insurance papers."),
], [("Price INR 3,20,000", ["3,20,000", "three lakh twenty thousand"]), ("Token INR 20,000", ["20,000", "twenty thousand"]),
    ("Balance on RC transfer", ["registration certificate", "rc"]), ("Seller clears challans", ["challan"]), ("Sold as is", ["as is", "as-is"]),
    ("Two keys and insurance", ["insurance"])],
   [("Motor Vehicles Act transfer (Forms 29 and 30)", ["form 29", "motor vehicles act"])])
conv("Friends", "Friend photographs a sister's engagement", True, [
    (A, "Aisha, you're still doing photography, right? My sister's engagement is on fifth January in Pune."),
    (B, "Of course! Congrats to her. For a full day I usually charge sixty thousand."),
    (A, "Can you do a friend price? Our budget is thirty five."),
    (B, "For you, forty thousand. Fifty percent advance."),
    (A, "Forty works. How many photos do we get?"),
    (B, "Three hundred edited photos within three weeks. Raw files are not included."),
    (A, "Fine. We'll cover your travel and stay."),
    (B, "Deal. And I can use a few pictures on my Instagram?"),
    (A, "Only with my sister's okay first."),
    (B, "Of course."),
], [("Fee INR 40,000", ["40,000", "forty thousand"]), ("50% advance", ["50%", "fifty per cent"]), ("300 edited photos", ["three hundred (300)", "300"]),
    ("Delivered within 3 weeks", ["three (3) weeks", "twenty-one (21) days"]), ("Raw files excluded", ["raw"]), ("Travel and stay paid", ["travel"]),
    ("Instagram use only with consent", ["consent", "approval", "permission"])],
   [("Copyright and use of the photos addressed", ["copyright"])])
conv("Two ordinary people", "Paying-guest room", True, [
    (A, "Aunty, I'm Tanya. I saw your notice about the paying guest room near the metro."),
    (B, "Yes beta. The room is twelve thousand a month including breakfast and dinner."),
    (A, "Can you do eleven thousand? I'm a student."),
    (B, "Twelve, but I won't take a deposit of two months, only one month's rent."),
    (A, "Okay, twelve thousand and one month deposit. I'd like to move in on first December twenty twenty six."),
    (B, "Fine. One month notice if you want to leave. No visitors after ten at night."),
    (A, "Agreed. Is Wi-Fi included?"),
    (B, "Wi-Fi included, electricity too."),
], [("INR 12,000 a month", ["12,000", "twelve thousand"]), ("Meals included", ["breakfast", "meal"]), ("One month's deposit", ["one (1) month"]),
    ("Move in 1 December 2026", ["1 december 2026"]), ("No visitors after 10 pm", ["10", "ten"]), ("Wi-Fi and electricity included", ["wi-fi", "wifi", "internet"])],
   [("Licence, not tenancy", ["licen", "no tenancy", "not create"])])


def make_day(path):
    from conversation_tests import onecore_voices
    import win32com.client as wc
    vs = onecore_voices()
    pick = {A: next(v for k, v in vs.items() if "Ravi" in k), B: next(v for k, v in vs.items() if "Heera" in k),
            C: next(v for k, v in vs.items() if "David" in k)}
    voice = wc.Dispatch("SAPI.SpVoice")
    fmt = wc.Dispatch("SAPI.SpAudioFormat")
    fmt.Type = 18
    stream = wc.Dispatch("SAPI.SpFileStream")
    stream.Format = fmt
    stream.Open(path, 3, False)
    voice.AudioOutputStream = stream
    for c in DAY:
        for who, text in c["lines"]:
            voice.Voice = pick[who]
            voice.Speak(text)
            voice.Speak('<silence msec="700"/>', 8)
        voice.Speak('<silence msec="15000"/>', 8)  # a quiet stretch between conversations
    stream.Close()


def main():
    day = os.path.join(OUT, "day.wav")
    make_day(day)
    audio = talk._read_wav(day)
    print(f"day recording: {len(audio) / 16000 / 60:.1f} minutes, {len(DAY)} conversations")
    events = []
    ai = LegalVoice(on_result=lambda j, t: None)
    lis = Listener(ai, lambda k, d: events.append((time.time(), k, d)), end_silence=10.0, min_seconds=15.0, keep_audio=False, background=False)
    samples = (audio * 32767).astype(np.int16)
    t0 = time.time()
    lis.feed(samples)
    lis.flush()
    print(f"listened and judged in {int(time.time() - t0)} s")
    outcomes = [(k, d) for _, k, d in events if k in ("no_deal", "drafted", "error")]
    for k, d in outcomes:
        print(" ->", k, (d if isinstance(d, str) else d.get("deal", {}).get("summary", ""))[:120])

    # match each conversation (in order) to an outcome
    import pythoncom
    import win32com.client as wc
    pythoncom.CoInitialize()
    word = wc.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    rows, det_ok, fact_ok, fact_n = [], 0, 0, 0
    try:
        for c, (k, d) in zip(DAY, outcomes + [("missing", None)] * max(0, len(DAY) - len(outcomes))):
            got_deal = k == "drafted"
            right = got_deal == c["deal"]
            det_ok += right
            line = f"## {c['kind']}: {c['title']}\n\n- {'✅' if right else '❌'} Expected {'a contract' if c['deal'] else 'no contract'}; Inkling {'drafted one' if got_deal else 'stayed quiet (' + str(d)[:120] + ')'}\n"
            if got_deal:
                path = talk.write_word(d["draft"], d["review"], save_dir=OUT, word=word, visible=False)
                word.Documents.Close(SaveChanges=0)
                txt = re.sub(r"\s+", " ", talk.contract_text(d["draft"].get("paragraphs", [])).replace("’", "'").replace("“", '"').replace("”", '"')).lower()
                every = txt + " " + json.dumps(d.get("review") or {}, ensure_ascii=False).lower() + " " + " ".join(d["draft"].get("changes", [])).lower()
                for label, alts in c["facts"]:
                    ok = any(a.lower() in txt for a in alts)
                    fact_ok, fact_n = fact_ok + ok, fact_n + 1
                    line += f"- {'✅' if ok else '❌'} {label}\n"
                for label, alts in c["law"]:
                    ok = any(a.lower() in every for a in alts)
                    fact_ok, fact_n = fact_ok + ok, fact_n + 1
                    line += f"- {'✅' if ok else '❌'} Law: {label}\n"
                line += f"\n**Heard:** {d['deal'].get('summary', '')} · [contract]({os.path.basename(path)})\n"
                line += f"\n**Legal check:** {(d.get('review') or {}).get('verdict', '')}\n"
            elif c["facts"]:
                fact_n += len(c["facts"]) + len(c["law"])
            rows.append(line)
            print(f"{'OK ' if right else 'BAD'} {c['kind']:<20} {c['title']}")
    finally:
        word.Quit(SaveChanges=0)
    head = (f"# A day of conversations, heard hands-free\n\nRun {time.strftime('%d %B %Y, %H:%M')}. "
            f"Deal spotting: {det_ok}/{len(DAY)} right. Contract terms and law checks: {fact_ok}/{fact_n}.\n\n")
    with open(os.path.join(ROOT, "tests", "listening-report.md"), "w", encoding="utf-8") as f:
        f.write(head + "\n".join(rows))
    print(f"\nDeal spotting {det_ok}/{len(DAY)}   contract checks {fact_ok}/{fact_n}")


if __name__ == "__main__":
    main()
