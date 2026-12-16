# Inkling: demo voiceover, live-pitch script and storyboard

Everything below describes what the recording actually shows. The video (`video/inkling-demo.mp4`, 87.6 s) is a
live screen recording of the Inkling web editor; captions are an overlay added for the video, and nothing on screen
is staged or edited. Timestamps come from `video/timeline.json`; if you regenerate the video they move by a second
or so, so re-check them there.

## 1. Voiceover, 90 seconds (matched to `video/inkling-demo.mp4`)

About 210 words at a calm pace. Each block starts on the timestamp shown.

**[0:00] Title card**
Inkling is a drafting assistant for Indian contracts. This is the real product, recorded as it was typed.

**[0:04] Rough rent clause**
A lawyer types a leave and licence agreement the way people actually type: lower case, "will pay", "Rs 50000",
"30 days notice", a typo. Inkling redrafts as she goes. The date is read day-first. "Licensee" is picked up as a
defined term and capitalised everywhere. "Will pay" and "must give" become "shall", because the Licensee is
being bound. Fifty thousand rupees is written the Indian way, in words and figures.

**[0:30] Everyday sentence**
"I will call you tomorrow" binds nobody, so nothing changes.

**[0:37] Condition**
"If the Buyer will not pay" is a condition, not a duty. "Will" stays.

**[0:46] Non-compete**
A non-compete that runs after the contract ends is generally void in India under section 27 of the Contract
Act. Inkling says so, with the reason, under "To check".

**[1:00] Fixes panel and undo**
Every change is listed with what changed and why. And if she prefers her own wording, one Ctrl+Z puts it back,
and Inkling will not make that change again.

**[1:23] Closing card**
Inkling. It drafts the way a senior advocate would, while you type. Try it free at ravs0-inkling.static.hf.space.

## 2. Storyboard

| Time | On screen | Caption on screen | Voiceover |
|---|---|---|---|
| 0:00–0:04 | Title card: "Inkling. A drafting assistant for Indian contracts." Note that this is a live recording. | — | "Inkling is a drafting assistant for Indian contracts. This is the real product, recorded as it was typed." |
| 0:04–0:10 | Blank page. Typed: "leave and licence agreement" → centred title in capitals. Then "This agreement is made on 01/05/2026 between Asha Rao (the "Licensor") and Vikram Shah (the "Licensee")." | Type a rough draft. Inkling redrafts it as you type. | "A lawyer types a leave and licence agreement the way people actually type…" |
| 0:10–0:16 | As it is typed: "01/05/2026" → "1 May 2026"; "This agreement" → "This Agreement"; straight quotes → curly; the defined terms shown in bold. | Dates read day-first · defined terms picked up and capitalised | "The date is read day-first. 'Licensee' is picked up as a defined term…" |
| 0:16–0:30 | Typed: "the licensee will pay a monthly licence fee of Rs 50000 by the 5th of each month, and the licensee must give 30 days notice before vacating the premisses." Becomes: "The Licensee shall pay a monthly licence fee of INR 50,000 (Indian Rupees Fifty Thousand only) by the 5th of each month, and the Licensee shall give thirty (30) days' notice before vacating the premises." Each fix flashes green; the octopus shows the latest fix and its reason; the Fixes panel fills on the right. | "shall" for a party's duty · INR in words and figures · thirty (30) days | "'Will pay' and 'must give' become 'shall', because the Licensee is being bound. Fifty thousand rupees is written the Indian way, in words and figures." |
| 0:30–0:37 | Typed: "I will call you tomorrow about the draft." Nothing changes. | An everyday sentence is not contract language. Nothing is changed. | "'I will call you tomorrow' binds nobody, so nothing changes." |
| 0:37–0:46 | Typed: "If the Buyer will not pay, the Seller may cancel the order." Nothing changes. | A condition binds no one, so "will" stays. "Shall" is only for duties. | "'If the Buyer will not pay' is a condition, not a duty. 'Will' stays." |
| 0:46–0:54 | Typed: "the licensee shall not run any competing business for 2 years after termination of this agreement." Fixed to "The Licensee … two (2) years … this Agreement". The sentence gets a red wavy underline and the octopus shows a red note: "Non-compete after the contract ends". | Now a non-compete that runs after the contract ends… | "A non-compete that runs after the contract ends is generally void in India under section 27 of the Contract Act." |
| 0:54–1:00 | Pointer clicks "To check" (1). The card: RISK · Non-compete after the contract ends · the quoted clause · "Restraints that apply after the contract ends are generally void in India (s.27, Indian Contract Act, 1872). Limit the restriction to the term, and rely on confidentiality and non-solicitation afterwards." | …is generally void in India (s.27, Indian Contract Act). It goes to To check. | "Inkling says so, with the reason, under 'To check'." |
| 1:00–1:10 | Pointer clicks "Fixes". Typed: "The Licensee shall pay the electricity bill within 7 days " → "seven (7) days"; the new card appears at the top of the Fixes panel. | Every change is listed with what changed and why. | "Every change is listed with what changed and why." |
| 1:10–1:23 | Ctrl+Z: "seven (7) days" goes back to "7 days"; the octopus says "Undone. I won't change that again."; the card greys out with "Kept your original." Typing continues "of receiving it." and "7 days" is left alone. The Fixes panel scrolls through all 17 changes and back. | Prefer your wording? Ctrl+Z undoes a fix, and Inkling won't repeat it. | "And if she prefers her own wording, one Ctrl+Z puts it back, and Inkling will not make that change again." |
| 1:23–1:28 | Closing card: drafts the way a senior Indian advocate would; tells a duty from a condition or a chat message; flags legal risk under Indian law; explains every change, every change can be undone; "Try it free: ravs0-inkling.static.hf.space". | — | "Inkling. It drafts the way a senior advocate would, while you type. Try it free at ravs0-inkling.static.hf.space." |

Second clip (`video/inkling-pdf-demo.mp4`, 30 s, server version: built, not online yet):

| Time | On screen | Caption on screen |
|---|---|---|
| 0:00–0:04 | Title card: "Fix a PDF". | — |
| 0:04–0:08 | Hosted editor. Pointer clicks "Upload a contract" and picks `leave-and-licence.pdf`. | A rough licence agreement PDF: Rs 45000, 01/04/2026, "will pay", "a interest"… |
| 0:08–0:15 | Result: 13 fixes, 5 to check, under a second (the time shown is the server's own measurement). The list of changes with reasons; the legal points to check. | Back in about a second: every change listed, and the legal points to check. |
| 0:15–0:16 | Pointer clicks "Download leave-and-licence (Inkling).pdf". | Download the corrected PDF. |
| 0:16–0:26 | Before and after, page 1, side by side (rendered from the original and from the downloaded file). Same layout, fonts and clause numbers; "INR 45,000 (Indian Rupees Forty-Five Thousand only)", "1 April 2026", "an interest free", "thirty (30) days"; the table amounts become "INR 45,000" and "INR 2,00,000". Yellow highlights are PDF comments. | Same layout and fonts. Only paragraphs that needed a fix are re-set. / Table amounts stay as figures. Points to check become PDF comments. |
| 0:26–0:30 | Closing card. | — |

Voiceover for the PDF clip, if used (about 60 words): "Most contracts arrive as PDFs. Upload one and Inkling corrects it in place, in about a second: the same
fonts, the same clause numbers, the same table. Amounts, dates, 'shall', defined terms, grammar. The points a
lawyer should look at before signing come back as comments in the PDF itself, not as a separate report."

## 3. Live pitch, about 3 minutes

Spoken alongside the 90-second video (play it at the marked point). About 430 words.

**The problem (0:00–0:35)**
Every contract in India goes through the same clean-up. A junior associate or an in-house counsel types a draft
fast, and then someone more senior spends an hour making it read like a contract: "will" to "shall" where a
party is bound, amounts as "INR 1,50,000 (Indian Rupees One Lakh Fifty Thousand only)", dates day-first, defined
terms capitalised, "null and void" cut to "void". Then they check the things that actually lose cases: a
non-compete after termination, which section 27 makes void; a "penalty" clause, which section 74 cuts down; a
sole arbitrator picked by one side, which the Supreme Court struck down in Perkins Eastman; no seat of
arbitration. That review is slow, it depends on who is doing it, and the general writing tools get it wrong:
they turn "I will call you" into "I shall call you", or they ignore drafting altogether.

**What Inkling does (0:35–0:45)**
Inkling does that clean-up while you type, and tells you what to check. Let me show you.

**[Play the 90-second video] (0:45–2:15)**

**How it works (2:15–2:40)**
Three things make this work. First, it reads each sentence before touching it: it parses who is doing what, so
"shall" goes only where a party is bound. It left "If the Buyer will not pay" alone. Second, the grammar runs on
the lawyer's own computer: our rules, an Indian-English and legal dictionary, Automattic's Harper grammar engine,
and a small neural grammar model fenced in by legal guardrails. It never touches numbers, names, defined terms or
"shall" and "may", and in legal sentences anything it is unsure of becomes a suggestion, not a change. Third,
Indian law: the risk checks and a library of lessons on contract types, so it knows what an NDA or a leave and
licence agreement should contain.

**Proof (2:40–2:55)**
We measure it. On 2,079 sentences of carefully written legal prose processed as a whole document, it made 4
automatic changes; everything else it was unsure about became a suggestion. On the standard research benchmark
for grammar correction, CoNLL-2014, its precision is 0.62. Nothing leaves the computer unless the lawyer asks
for an AI redraft.

**Where it runs, and the ask (2:55–3:10)**
You can try it now at ravs0-inkling.static.hf.space: the web editor, free, in your browser. It also works as a
Windows app inside Word, Outlook and PDFs; a server version that fixes uploaded Word files and PDFs is built and
tested, and goes online next. Optional AI redrafting uses Claude through our own server, paid
by licence key. [The ask: amount, use of funds, milestones — fill in.]

### Notes for the founder

- Say "generally void" for s.27, as the product does; the courts allow restraints during the term and narrow
  exceptions (sale of goodwill).
- Keep the numbers exactly as in `how-it-works.html`, with their caveats. Do not say "100% accurate": the 100% is
  on the sentences the rules were tuned on; on unseen sentences we measured 59 of 60 (98%).
- The PDF clip is from the server version, which is built but not online yet; say so if you show it. The free
  link (ravs0-inkling.static.hf.space) has everything in the main video, but not PDF or Word upload.
- Share the free link with investors after the meeting: the editor opens with a sample contract already tidied.
