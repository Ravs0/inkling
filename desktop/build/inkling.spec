# PyInstaller recipe for Inkling.exe (a folder build: PySide6's LGPL libraries stay separate, replaceable files).
# Run through build.ps1, which also writes service.json, the licence notices, the icon and the version resource.
#
# Voice (faster-whisper speech recognition, the microphone) and the webcam check-in are left out unless the
# environment variable INKLING_VOICE=1 is set (build.ps1 -Voice); they would roughly double the download. The app
# hides those features when the modules are absent (inkling/features.py).
import runpy
import importlib.util
import json
import os

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
VOICE = os.environ.get("INKLING_VOICE") == "1"
MODEL = os.path.join(ROOT, "inkling", "models", "gec-t5-small")


def need(path, what):
    if not os.path.exists(path):
        raise SystemExit(f"Inkling build: {what} is missing ({path}). Run build.ps1, which makes it.")
    return path


# The AI service address must be baked in: without it a customer's copy has no legal redrafting, chat or PDF rewrite.
with open(need(os.path.join(ROOT, "inkling", "service.json"), "service.json"), encoding="utf-8-sig") as f:
    server = json.load(f).get("server", "")
if not server.startswith("https://"):
    raise SystemExit(f"Inkling build: service.json must hold the AI service address (https://...), not {server!r}.")
need(os.path.join(MODEL, "model.bin"), "the neural grammar model (tools/fetch_gec_model.py)")
need(os.path.join(MODEL, "spiece.model"), "the neural grammar model's tokenizer")

workspace = runpy.run_path(os.path.join(ROOT, "..", "extension", "build.py"))
workspace["build"]()
datas = [(str(workspace["OUT"] / name), "workspace") for name in ("index.html", "editor.js", "jszip.min.js")]
datas += [(str(workspace["OUT"] / "assets"), "workspace/assets")]
datas += [
    (os.path.join(ROOT, "inkling", "knowledge"), os.path.join("inkling", "knowledge")),
    (os.path.join(ROOT, "inkling", "drafting_lessons.md"), "inkling"),
    (os.path.join(ROOT, "inkling", "service.json"), "inkling"),
    (need(os.path.join(ROOT, "build", "THIRD_PARTY_NOTICES.txt"), "THIRD_PARTY_NOTICES.txt"), "."),
    (MODEL, os.path.join("inkling", "models", "gec-t5-small")),
]
datas += collect_data_files("spellchecker")  # the offline dictionaries
binaries = collect_dynamic_libs("pypdfium2_raw") + collect_dynamic_libs("pypdfium2")
hidden = ["win32com.client", "pythoncom", "pywintypes", "fontTools.subset", "fontTools.ttLib"]

# Each of these must be installed: a missing one would give customers an app that silently does less.
CHECK_ONLY = ("PySide6", "pypdfium2", "pypdfium2_raw", "spellchecker", "fontTools")  # PyInstaller's hooks collect these
BUNDLE_ALL = ("numpy", "ctranslate2", "sentencepiece", "spacy", "thinc", "en_core_web_sm", "blis", "srsly", "cymem", "preshed", "murmurhash",
           "spacy_legacy", "spacy_loggers", "catalogue", "confection", "wasabi", "weasel", "langcodes", "inkling_harper")
VOICE_PKGS = ("faster_whisper", "sounddevice", "_sounddevice_data", "cv2")
required = CHECK_ONLY + BUNDLE_ALL + (("faster_whisper", "sounddevice", "cv2") if VOICE else ())
missing = [p for p in required if importlib.util.find_spec(p) is None]
if missing:
    raise SystemExit("Inkling build: these packages aren't installed: " + ", ".join(missing))
for pkg in BUNDLE_ALL + (VOICE_PKGS if VOICE else ()):
    if importlib.util.find_spec(pkg) is None:
        continue  # only _sounddevice_data, which some sounddevice wheels don't have
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hidden += h

# spaCy ships data for about seventy languages; Inkling reads English only. Keep spacy/lang/en and the shared modules
# at the top of spacy/lang (char_classes, punctuation, ...); drop the other languages (about 80 MB).
import re as _re
_OTHER_LANG = _re.compile(r"spacy[/\\.]lang[/\\.](?!en(?:[/\\.]|$))[a-z]{2,3}(?:[/\\.]|$)")
datas = [x for x in datas if not _OTHER_LANG.search(x[1].replace("\\", "/") + "/" + os.path.basename(x[0]))]
binaries = [x for x in binaries if not _OTHER_LANG.search(x[1].replace("\\", "/") + "/" + os.path.basename(x[0]))]
hidden = [m for m in hidden if not _OTHER_LANG.search(m + ".")]

excludes = ["fitz", "pymupdf", "torch", "transformers", "tensorflow", "jax", "tkinter", "matplotlib", "IPython", "pytest",
            "PIL", "pandas", "scipy", "maturin", "PyInstaller"]
if not VOICE:
    excludes += ["faster_whisper", "sounddevice", "_sounddevice_data", "cv2", "av", "onnxruntime", "tokenizers", "huggingface_hub"]

a = Analysis([os.path.join(ROOT, "Inkling.pyw")], pathex=[ROOT], binaries=binaries, datas=datas, hiddenimports=hidden,
             excludes=excludes, noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Inkling", console=False, upx=False,
          icon=os.path.join(ROOT, "build", "inkling.ico") if os.path.exists(os.path.join(ROOT, "build", "inkling.ico")) else None,
          version=os.path.join(ROOT, "build", "version.txt") if os.path.exists(os.path.join(ROOT, "build", "version.txt")) else None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Inkling")
