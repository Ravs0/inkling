# Inkling (desktop)

A small translucent octopus that swims around your Windows screen and tidies contract text as you type in Word, Outlook, Notepad, WordPad, and Google Docs or Word in a browser. Other apps (chats, personal email) are left alone unless you switch on *in every app* in Settings.

[User guide](../docs/guide.md#use-the-windows-companion) · [Privacy](../docs/privacy.md) · [Help](../SUPPORT.md)

## Get the Windows app

Check [GitHub Releases](https://github.com/Ravs0/inkling/releases) for a versioned Windows installer. If no installer is listed, try the [browser demo](https://ravs0-inkling.static.hf.space/) or use the source instructions below. A GitHub source archive does not contain the installer.

## For customers

Run **Inkling-Setup.exe** (per-user install, no admin rights). Nothing else to install: no Python, no Claude account.
On first start a short welcome explains what Inkling does, asks for the licence key (or *Skip: use offline features*)
and has the switch for fixing typing. Spelling, grammar, typing fixes, formatting and PDF fixing work straight away
and offline. The AI features (legal redrafting, chat, drafting a contract from a transcript, PDF legal rewrite) use
the Inkling AI service with the licence key (Settings → Licence key).

The standard installer leaves out voice (listening for deals, recording a negotiation, talking to Inkling aloud) and the
webcam check-in, which would about double the download; Settings says so, and those switches are hidden.
`build.ps1 -Voice` (or the *voice* box when running the workflow by hand) builds an installer with them.

## Selling it: build, AI service, licences

- **Installer:** push a tag like `v1.0.0` and GitHub builds `Inkling-Setup-1.0.0.exe` on Windows
  (`.github/workflows/windows-installer.yml`; set the repository *variable* `INKLING_SERVER` to the AI service address
  first, and optionally the *secrets* `CERT_PFX_BASE64` and `CERT_PASSWORD` for code signing). Or run
  `desktop\build\build.ps1 -Server https://ai.example.com -Version 1.0.0` on a Windows PC with Python 3.12, Rust
  (rustup.rs) and Inno Setup 6.3+. The build compiles Harper, fetches the grammar model, runs the tests, refuses to
  bundle any GPL/AGPL-only package, writes the licence notices, freezes the app, checks the frozen copy with
  `Inkling.exe --self-test` (which also proves the AI service address is baked in and the developer Claude fallback
  is off), and signs it if you give it a code-signing certificate (strongly recommended: unsigned apps that watch
  the keyboard get flagged by antivirus and SmartScreen).
- **AI service:** `server/` (see its README). It holds your Anthropic API key and checks licence keys.
- **Licences:** `server/admin.py add "Customer name"` prints a key to send the customer.
- **Third-party licences:** everything bundled is permissively licensed (MIT, BSD, Apache, PSF) except Qt/PySide6
  (LGPL, shipped as separate replaceable files, which the LGPL allows in closed-source products). PDF work uses
  pdfium; PyMuPDF (AGPL) is no longer used.

## Start from source

Use Windows with Python 3.12, Rust 1.90 or later and the Visual C++ build tools. Run in PowerShell from the repository root. The full model download requires network access.

```powershell
py -3.12 extension/build.py
cd desktop
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt pytest==8.3.4
.venv\Scripts\python.exe -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python.exe -m pip install transformers==4.57.1 huggingface_hub==0.36.0
.venv\Scripts\python.exe tools/fetch_gec_model.py
.venv\Scripts\python.exe -m pytest -q tests
.venv\Scripts\python.exe Inkling.pyw
```

Click the octopus and select **Workspace** for local drafts. The browser workspace and Word have separate documents.

## Start an installed copy

Inkling starts by itself when you sign in to Windows (it keeps a shortcut in your Startup folder; untick *Start Inkling when I sign in to Windows* in its settings to stop that). To start it by hand, use the **Inkling** shortcut on the Desktop or in the Start menu. The octopus appears and an ink icon sits in the system tray.

## Proofread a whole document without Word

`py -3.12 tools/tidy_document.py "Lease.docx"` (or a .txt) runs the same offline checks and layout as Ctrl+Alt+F and saves "Lease (Inkling).docx" next to the original, plus "Lease (Inkling report).md" listing every fix and everything to check. Tables are left as they are, and italics or underlining inside a paragraph are kept. No AI, no network; a 20-paragraph contract takes under a second.

## Case studies

`python tools/case_studies.py` types 12 realistic contract mistakes (fees, rent, loans, confidentiality, non-competes, penalties, arbitration, typos, notice periods, minors, licences, vague duties) the way a person types, once through the any-app engine and once into a private hidden Word document, and writes the before and after to `case-studies.md`.

Needs Python 3.12 with `PySide6-Essentials` and `pywin32` (already installed on this PC).

## What it does

- **As you type, in your document apps:** when you finish a word, Inkling checks the line you're typing and fixes it in place. For example, "will pay" becomes "shall pay", "Rs 50000" becomes "INR 50,000 (Indian Rupees Fifty Thousand only)" and "30 days" becomes "thirty (30) days". It also fixes misspellings, doublets ("null and void" → "void"), defined terms ("the client" → "the Client"), dates and quotes.
- **It reads the sentence before correcting it (no AI, on your PC):** each sentence is parsed (spaCy) to see who does what. "The Tenant will pay the rent" becomes "The Tenant shall pay the rent", but "I will pay you back", "If the Buyer will not pay…", "The Seller will not be liable…" and "This Agreement will terminate…" are left alone, because no party is being bound (Kenneth Adams's test). Messages get spelling and grammar only, never contract wording. Subject-verb agreement comes from the parse ("the parties agrees", "the documents was", "each of the parties have"), and Harper's grammar rules (Automattic, Apache-2.0, compiled in) catch the rest ("did not signed", "discussed about", "less then", "their going", "I am agree"). Measured on 138 real sentences: 100% on the set it was tuned on, 98% on sentences it had never seen, and no changes at all to 2,079 sentences of clean legal prose (`tests/bench/`).
- **A neural grammar model on your PC (no internet, no AI service):** Unbabel's T5-small grammar-correction model (Apache-2.0, 60 MB, about 50 ms a sentence) catches what rules can't ("The tenant pay rent… he not maintain" → "pays… does not maintain"). It never touches numbers, names, defined terms, legal vocabulary or shall/may/must/will; an edit is kept only if the model is clearly more confident with it than without; and in legal sentences it fixes only verbs on its own: articles and other uncertain edits are offered as suggestions in the review instead, because legal English drops articles on purpose. Used for whole documents, reviews, PDFs and Word (when you pause), not in the keyboard hook. Measured on the CoNLL-2014 research benchmark (1,312 sentences, expert corrections): F0.5 0.50 with precision 0.62, up from 0.13 with rules alone; on clean legal prose processed as a document, 4 automatic changes in 2,079 sentences (`tests/bench/conll.py`, `tests/bench/corpus_fp.py`).
- **Spelling and grammar, offline (no AI):** misspellings are checked against an offline English dictionary (pyspellchecker, the same edit-distance method as Peter Norvig's well-known corrector) that also knows British and Indian spellings, legal vocabulary and Latin ("ab initio", "mutatis mutandis"). It corrects a word only when one answer clearly wins, and never touches names, acronyms, words under five letters, e-mail or web addresses. Grammar rules fix "a hourly" → "an hourly", "could of" → "could have", "it's obligations" → "its obligations", "their is" → "there is", "shall provides" → "shall provide", "in accordance to" → "in accordance with", "i" → "I" and doubled punctuation. In Word, Word's own dictionary does the spelling.
- **In Word, it edits the document directly** instead of retyping, so nothing gets garbled. Each finished word is corrected in place, and every paragraph you finish is formatted automatically: Times New Roman 12, justified, a centred bold title, numbered bold headings, clauses numbered 1.1 and (a) with hanging indents, and defined terms in bold. Ctrl+Z in Word undoes any of it.
- **Spelling in Word** uses Word's own dictionary, so ordinary typos are fixed too, not just legal words. Names (capitalised words) are left alone. Inkling edits only when you pause for a moment, so it never fights your typing.
- **Legal redrafting (Claude, off until you switch it on):** with *Redraft each finished Word paragraph* ticked in Settings, every paragraph you finish in Word is redrafted in the voice of a senior Indian advocate: "shall" for duties, named obligors, defined terms, words and figures, enforceable under Indian law, no invented facts. Ctrl+Z in Word restores your wording. Anywhere else, select text and press **Ctrl+Alt+L**. This needs a one-time sign-in: double-click **Connect Claude** in this folder (or Settings → Connect Claude).
- **Undo (other apps):** press Backspace right after a fix to get your original back. Inkling won't make that fix again.
- **Legal warnings:** when you finish a sentence, it checks for problems such as a non-compete that runs after the contract ends (s.27), "penalty" wording (s.74) or a clause that bars going to court (s.28). The octopus swims over and leaves a red-ink note.
- **Ctrl+Alt+I, review a selection:** select text anywhere, including in a PDF, and Inkling shows a corrected version plus a list of things to check. You can paste it back if the app is editable.
- **Ctrl+Alt+F, format:** in Word, this proofreads, streamlines and formats the whole open document, all offline: spelling, grammar and drafting fixes; one spelling convention throughout (organise/organize, favour/favor: whichever the document mostly uses, British when tied); and notes for sentences repeated anywhere in the document, references to clauses that don't exist, headings with nothing under them, terms defined twice or never used, passive obligations ("shall be paid": by whom?) and sentences over sixty words. Then it lays the document out: numbered clauses (1., 1.1, (a)), bold all-caps headings, a centred title, Times New Roman and justified text. A single Ctrl+Z in Word undoes it. In other apps it formats the selected text.
- **Ctrl+Alt+P** pauses or resumes fixing as you type. **Ctrl+Alt+O** calls the octopus to your mouse.
- **PDFs, fixed for real:** with a PDF open (Acrobat, Edge, Chrome…), press **Ctrl+Alt+F**, or drop the PDF on the octopus, or use *Fix a PDF…* in the notebook. Inkling corrects the PDF itself in about a second a page: only the paragraphs that need a fix are re-set, in the same font, size, colour and alignment; clause numbers, tables, logos and signatures stay exactly as they were. If a paragraph gets longer, the rest of the page moves down and text flows on to the next page, like Word. Amounts in tables stay as figures. Legal risks are added as highlighted PDF comments. The fixed copy is saved next to the original as "name (Inkling).pdf" and opens by itself.
- **PDF legal rewrite:** with a PDF open, press **Ctrl+Alt+L** (or *Legal rewrite of a PDF…*). Claude redrafts every clause in formal legal language and Inkling lays it out as a finished contract. About a minute. You get "name (Inkling rewrite).pdf" with the editable Word file attached inside it, plus the Word file. (No LaTeX: it needs a large TeX install, compiles slowly and loses the PDF's layout.) Tests: `tools/pdf_tests.py` (`--rewrite` for the Claude route).
- **Library (a new contract type every day):** every morning at about 6:37 a scheduled task researches one contract type from `inkling/knowledge/curriculum.json` (50 types, NDA first): the law, the variables to check, what each side wants, red flags, required clauses, cases, the best books (summarised in its own words) and what practitioners are discussing online (read only). It saves a lesson file that must pass `tools/validate_knowledge.py`. Inkling then uses it everywhere: red flags and missing clauses are flagged in Word and PDFs, drafting and legal redrafting follow the notes, and you can ask it about the lesson or for a quiz. The list of lessons is in `inkling/knowledge/LOG.md`. The task runs while the Claude app is open (or at its next launch).
- **Talk to it:** click the octopus → **Chat** and type, press **Ctrl+Alt+K** and speak, or (while it's listening) just say **"Inkling, …"**: "Inkling, start a 25-minute session on the Contract Act", "Inkling, format my document", "Inkling, stop correcting my typing". With voice installed, say “pause corrections” or “resume corrections” to toggle fixes locally after transcription. It answers aloud (Heera's voice; switch off in Settings), picks a face to match, and does what you asked. It remembers what you tell it (your name, birthday, exams). Tests: `tools/companion_tests.py` (15/15) and `tools/wake_tests.py` (7/7, including ordinary sentences that must not wake it).
- **Study buddy:** timed focus sessions with a halfway cheer and a break reminder at the end; quizzes on Indian contract law one question at a time, with the answer explained.
- **Support:** if you sound low or stressed it acknowledges it, suggests one small step and cheers you on. In a crisis it points you to Tele-MANAS, 14416 (free, 24x7). For fun, it reads your stars once it knows your birthday.
- **Mood check-in (webcam, off until you switch it on):** the first time you start typing each day it says "Say cheese…", waits 3 seconds, takes one photo, asks Claude how you seem, deletes the photo and reacts. Also on request ("Inkling, look at me"). Turn it off in Settings.
- **Expressions:** happy, excited, laughing, love, proud, thinking, focused, surprised, concerned, sad, sleepy, and a talking mouth while it speaks; it looks proud after a fix and excited when it hears a deal.
- **The octopus:** drag it anywhere, double-click it to make it stay put or roam again, click it for the notebook (recent fixes, reviews, settings), right-click it for a menu.

## Privacy

Inkling only keeps the line you're currently typing, in memory, and drops it when you click, press an arrow key or switch windows. It ignores password boxes and browser pages that look like a sign-in. The typing fixes run on this PC: nothing you type is sent anywhere or written to disk.

These features send text to Claude (through your own signed-in Claude Code), and each one is off until you switch it on or use it:

- **Redraft each finished Word paragraph** (Settings): every paragraph you finish, plus up to 4,000 characters of the document around it. Leave it off for confidential documents.
- **Listen for deals through the microphone** (Settings or the tray): speech is transcribed on this PC; a conversation that mentions money or terms is sent to Claude as text to check for a deal.
- **Mood check-in through the webcam** (Settings): one photo a day, deleted as soon as Claude has looked at it.
- Anything you ask for directly: Ctrl+Alt+L, *Legal rewrite of a PDF*, chat and talking to Inkling, recording a negotiation (Ctrl+Alt+R). The settings file (`%APPDATA%\Inkling\config.json`) stores only your settings and the list of fixes you turned down. The log (`%APPDATA%\Inkling\inkling.log`) records which apps it saw typing in and how many fixes it made, never the text.

Terminals, code editors and password managers are never fixed, even with *in every app* on. You can change both lists (apps to fix, apps never to fix) in Settings.

Facts it remembers about you are kept in `config.json` (the `memory` list); delete them there.

## Limits

- It can only fix text you type while it's running. To fix existing text, use Ctrl+Alt+I or Ctrl+Alt+F.
- PDFs are read-only in most viewers, so review works but pasting back doesn't.
- Rich formatting (numbering, bold headings) is only applied in Word. Other apps get plain-text numbering.
- The legal checks are prompts to look again, not legal advice.

## Files

- `inkling/engine.py`: correction rules, legal checks, clause structure (no Windows code; testable on its own)
- `inkling/grammar.py`: offline dictionary spelling and grammar rules
- `inkling/streamline.py`: whole-document consistency, repetition, cross-reference and definition checks (the checks lexide asks Gemini for, as plain rules)
- `tools/tidy_document.py`: proofread and format a .docx or .txt without Word
- `tests/`: `py -3.12 -m pytest tests` (runs on any OS)
- `inkling/scope.py`: which apps and windows typing fixes apply in
- `inkling/tracker.py`: watches typing and applies fixes
- `inkling/winio.py`: Windows keyboard hook, typing, caret position, clipboard
- `inkling/creature.py`: the octopus (drawing and swimming) and its handwritten notes
- `inkling/panel.py`: the notebook window
- `inkling/word_format.py`: Word formatting
- `inkling/app.py`: ties it together (tray, hotkeys, settings)
