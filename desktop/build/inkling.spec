# PyInstaller recipe for Inkling.exe (a folder build: PySide6's LGPL libraries stay separate, replaceable files).
# Run through build.ps1, which also writes service.json and the licence notices.
import os
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
datas = [
    (os.path.join(ROOT, "inkling", "knowledge"), os.path.join("inkling", "knowledge")),
    (os.path.join(ROOT, "inkling", "drafting_lessons.md"), "inkling"),
    (os.path.join(ROOT, "inkling", "service.json"), "inkling"),
    (os.path.join(ROOT, "build", "THIRD_PARTY_NOTICES.txt"), "."),
    (os.path.join(ROOT, "inkling", "models"), os.path.join("inkling", "models")),
]
datas += collect_data_files("spellchecker")  # the offline dictionaries
binaries = collect_dynamic_libs("pypdfium2_raw") + collect_dynamic_libs("pypdfium2")
hidden = ["win32com.client", "pythoncom", "pywintypes", "fontTools.subset", "fontTools.ttLib"]
for pkg in ("numpy", "faster_whisper", "ctranslate2", "sounddevice", "_sounddevice_data", "spacy", "thinc", "en_core_web_sm",
            "blis", "srsly", "cymem", "preshed", "murmurhash", "spacy_legacy", "spacy_loggers", "catalogue", "confection",
            "wasabi", "weasel", "langcodes", "inkling_harper", "sentencepiece"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hidden += h
    except Exception:
        pass

a = Analysis([os.path.join(ROOT, "Inkling.pyw")], pathex=[ROOT], binaries=binaries, datas=datas, hiddenimports=hidden,
             excludes=["fitz", "pymupdf", "torch", "transformers", "tensorflow", "jax", "tkinter", "matplotlib", "IPython", "pytest"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Inkling", console=False, upx=False,
          icon=os.path.join(ROOT, "build", "inkling.ico") if os.path.exists(os.path.join(ROOT, "build", "inkling.ico")) else None,
          version=os.path.join(ROOT, "build", "version.txt") if os.path.exists(os.path.join(ROOT, "build", "version.txt")) else None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Inkling")
