# Pitch material

Everything here shows the real product. The videos are screen recordings of Inkling running. Captions, the
title cards and the pointer are overlays added to the page for the video; they do not change the product. The
examples and numbers in the explainer come from running the code in this repository.

| File | What it is |
|---|---|
| `video/inkling-demo.mp4` | 88 s demo, 1920×1080, H.264 (yuv420p, faststart), no audio. A live recording of the web editor (`web/index.html`): a rough rent clause redrafted as it is typed, an everyday sentence left alone, a condition that keeps "will", a post-termination non-compete flagged under s.27, the Fixes panel and one Ctrl+Z. |
| `video/inkling-pdf-demo.mp4` | 30 s clip from the hosted version (`cloud/`, in development in another branch): upload `desktop/tests/fixtures/leave-and-licence.pdf`, see what changed, download the corrected PDF, then the before and after pages side by side. |
| `video/pdf-after-hosted-app.pdf` | The corrected PDF exactly as the hosted app returned it in that recording. |
| `video/stills/*.png` | Full-resolution frames for the deck, captured during the recordings (01 rent clause, 02 "will" kept, 03 non-compete risk, 04 undo, 05 fixes panel, 07 PDF upload result, 08 PDF before/after). |
| `video/timeline.json`, `video/timeline-pdf.json` | When each scene starts in each video, and what the editor actually ended up with (text, fixes, flags). Use these to re-time the script after re-recording. |
| `video/record.js`, `video/record-pdf.js`, `video/overlay.js`, `video/make.sh` | The recording scripts (Playwright driving Chromium, typing at human pace) and the encoder. |
| `script.md` | 90-second voiceover matched to the video, a storyboard (time, on screen, caption, voiceover), and a 3-minute live-pitch version. |
| `how-it-works.html` | One-page explainer for investors, self-contained (screenshots inlined; only Google Fonts load from outside). Light and dark, works at phone width. |
| `how-it-works.src.html`, `build_explainer.py` | Its source, and the script that fills in the examples by running the engine and inlines the screenshots. |

## Regenerate

The demo video and stills (about 2 minutes; needs node with `playwright` and its Chromium, and ffmpeg):

```bash
pitch/video/make.sh
```

It records `/home/user/Inkling/web/index.html` by default; set `INKLING_EDITOR=file:///…/web/index.html` to
record another copy. To also record the PDF clip, start the hosted app and pass its address:

```bash
(cd cloud && DEMO_MODE=1 uvicorn app:app --port 8791) &      # in a checkout that has cloud/
INKLING_APP=http://127.0.0.1:8791/ pitch/video/make.sh
```

The explainer (about a minute; then re-check the numbers below if the engine changed):

```bash
F05=0.50 F05_RULES=0.13 FP_SUGG=… python3 -I pitch/build_explainer.py
```

How the video is made: Playwright opens the editor in Chromium at 1920×1080 and types each character with a
randomised delay. Frames come from Chromium's screencast (the same source Playwright's `recordVideo` uses), kept
as high-quality JPEGs with their real timestamps, resampled to a steady 30 fps and encoded with x264 (CRF 18).
Playwright's own `recordVideo` encodes VP8 at about 1 Mbit/s, which left smudges around text at 1080p.

## Numbers and how to re-run them

From `desktop/`:

| Claim | Command | Result on 9 Dec 2026 |
|---|---|---|
| Tuned sentence set | `python3 -I tests/bench/run.py` | 78/78 (100%) |
| Unseen sentence set | `python3 -I tests/bench/run.py --holdout` | 58/60 (97%). The desktop README says 98%; see the note below. |
| Clean legal prose, as a document | `python3 -I tests/bench/corpus_fp.py --context contract` | see `how-it-works.html` |
| CoNLL-2014 | `python3 -I tests/bench/conll.py official-2014.combined.m2` (and `--mode rules`) | see `how-it-works.html` |
