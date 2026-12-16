# Inkling

**Try it: https://ravs0-inkling.static.hf.space** (free, nothing to install; it runs in your browser and nothing you type leaves your computer)

A contract-drafting assistant for Indian lawyers and in-house teams. As you type, Inkling tidies drafting the way a
senior advocate would: "will/must" becomes "shall" only where a party is bound, "Rs 50000" becomes "INR 50,000
(Indian Rupees Fifty Thousand only)", "30 days" becomes "thirty (30) days", defined terms are kept consistent. It
fixes grammar and spelling, leaves everyday messages alone, flags legal risks (s.27 non-competes, s.74 penalties,
s.28 ouster clauses, one-sided arbitrator appointment), formats whole Word documents and fixes PDFs in place.

## What's here

| Folder | What it is |
|---|---|
| `cloud/` | **Inkling Web**: one server that runs the whole product. Customers open a link and sign in with a licence key; nothing to install. Deploys as one container (`cloud/Dockerfile`, `render.yaml`, `fly.toml`). Start with `cloud/README.md`. |
| `desktop/` | **Inkling for Windows**: the tray app that works inside Word, Outlook and Notepad as you type. Built into a single installer by GitHub Actions (`.github/workflows/windows-installer.yml`). See `desktop/README.md`. |
| `desktop/inkling/` | The correction engine both products share: rules (`engine.py`), sentence understanding (`brain.py`, spaCy), grammar (`grammar.py`, Harper in `desktop/native/harper_py`), the neural grammar model with legal guardrails (`gec.py`), document checks (`streamline.py`), PDF fixing (`pdf_fix.py`, `pdfcore.py`). |
| `server/` | The licence-key AI service on its own (now also built into `cloud/`). |
| `web/` | The stand-alone browser editor (no server; rules and Harper run in the page). |
| `pitch/` | Demo videos, voiceover script, storyboard and the investor explainer. |

## Quality, measured

- 78 tuned and 60 unseen test sentences (casual messages, contract duties, grammar, spelling, legal text that must
  not change): 100% and 98% (`desktop/tests/bench/run.py`).
- CoNLL-2014 grammar benchmark: F0.5 0.50, precision 0.62 (rules alone: 0.13) (`desktop/tests/bench/conll.py`).
- 2,079 sentences of clean legal prose processed as a document: 4 automatic changes; uncertain edits are offered as
  suggestions instead (`desktop/tests/bench/corpus_fp.py`).

## Run it on your machine (developers)

```bash
cd desktop && pip install -r requirements.txt && python tools/fetch_gec_model.py
```

```bash
cd desktop && python -m pytest -q tests
```

Customers never do this: they use the web link or the Windows installer.
