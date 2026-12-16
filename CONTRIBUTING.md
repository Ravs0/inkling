# Contributing to Inkling

[Home](README.md) · [Report a problem](SUPPORT.md) · [Data handling](docs/privacy.md)

A useful first contribution is a fictional sentence that triggers an incorrect edit. Include the intended output and a similar sentence that should stay unchanged. For documentation changes, check that the button labels still match the version you describe.

## Find the right files

| Task | Source | Check |
| --- | --- | --- |
| Standalone workspace | [web/index.html](web/index.html) | Open the file, edit a sample, reload and export |
| Cloud editor and API | [cloud/static/index.html](cloud/static/index.html), [cloud/app.py](cloud/app.py) | [Cloud tests](cloud/README.md#tests) |
| Selection popup | [extension](extension/README.md) | Build first, then run the handoff and browser checks below |
| Windows companion | [creature.py](desktop/inkling/creature.py), [panel.py](desktop/inkling/panel.py), [app.py](desktop/inkling/app.py) | [Windows setup](desktop/README.md) |
| Python correction rules | [engine.py](desktop/inkling/engine.py) | [Core tests](desktop/tests/test_core.py) |
| AI service | [server](server/README.md) | Use a test service and fictional text |

## Run a small test suite

From the repository root, use Python 3.12 in a virtual environment. These tests exercise the Python rules and application scope without installing the Windows UI or downloading the language models.

**macOS or Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest -q desktop/tests/test_core.py
```

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install pytest
.venv\Scripts\python.exe -m pytest -q desktop/tests/test_core.py
```

## Check the browser experience

[Build the extension](extension/README.md#build-the-files) after every change to the popup or standalone editor. The build copies the shared scripts and styles from `web/assets` and bundles the local Word export library. Edit source files, not the generated folder.

With Node.js 22 or newer, run `node --test extension/handoff.test.js` for simulated selection and draft handoff. For the second check, install Google Chrome and run these commands from the repository root.

```sh
npm install --no-save --package-lock=false playwright
node --test web/tests/rules.test.js extension/handoff.test.js
npx playwright install chromium
node --test extension/installed.test.js
node extension/test.js
node web/tests/drafts.test.js
```

The Chrome test opens local pages. To verify real browser permissions, load the extension, select a fictional clause on a normal webpage and check that **New draft** opens the selected text. Verify that copying a revision leaves the webpage unchanged.

The standalone and hosted editors are separate files. Check both when changing shared behaviour. For a UI change, try keyboard navigation, a narrow viewport, dark mode and reduced motion. Keep important feedback available in text.

## Before a pull request

1. Branch from current `main`. Use a fork if you do not have write access.
2. Add a regression test for a correction change. Include both the example that failed and a case that must remain untouched.
3. Run the relevant checks above and `git diff --check`. Review `git status` for credentials, local data or unrelated files.
4. Describe what changed for users, what you tested and what still needs checking. Use fictional content in screenshots.

For deeper evaluation, see the [drafting cases](desktop/tests/bench/run.py), [grammar benchmark](desktop/tests/bench/conll.py) and [legal corpus check](desktop/tests/bench/corpus_fp.py). Their datasets and dependencies differ from the core tests.
