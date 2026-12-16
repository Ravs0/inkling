"""`Inkling.exe --self-test`: proves a built copy has everything it needs (dictionary, lessons, pdfium, fonts, the
sentence parser, Harper, the neural grammar model, Qt and its platform plugin, every module, the AI service address),
without showing any window. Exit code 0 = fine. The details go to self-test.log in the data folder."""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import traceback


def run(log_path: str | None = None) -> int:
    lines, ok = [], True

    def check(name, fn):
        nonlocal ok
        try:
            lines.append(f"ok    {name}: {fn()}")
        except Exception:
            ok = False
            lines.append(f"FAIL  {name}:\n{traceback.format_exc()}")

    def spelling():
        from .grammar import SPELLER
        assert SPELLER.load(), "dictionary missing"
        assert SPELLER.correct("recieving") == "receiving"
        return f"{len(SPELLER.extra):,} extra words"

    def engine():
        from .engine import Engine
        new = Engine().fix_typed("the client will pay Rs 50000 within 30 days. ", True, True)[0]
        assert new.startswith("The client shall pay INR 50,000 (Indian Rupees Fifty Thousand only) within thirty (30) days"), new
        return new.strip()

    def lessons():
        from . import knowledge
        n = len(knowledge.lessons())
        assert n, "no lessons bundled"
        return f"{n} lessons"

    def pdf():
        from .engine import Engine
        from .pdf_fix import fix_pdf
        from .pdfcore import FontSet, Pdf, Rect, layout
        d = tempfile.mkdtemp()
        src, out = os.path.join(d, "t.pdf"), os.path.join(d, "t (Inkling).pdf")
        doc = Pdf()
        fonts = FontSet(("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"))
        text = [("1.1 the client will pay Rs 150000 within 30 days of the invoice date, and any and all disputes go to court.", (False, False))]
        doc.need_chars(fonts, text)
        page = doc.new_page(0, 595, 842)
        laid = layout(text, fonts, 475, 11, 1.3, "justify")
        page.draw_laid(laid, Rect(60, 80, 535, 80 + laid.height), fonts, 0)
        doc.save(src)
        r = fix_pdf(src, Engine(), threading.Lock(), out=out)
        t = Pdf(out).text()
        assert "INR 1,50,000" in t, t
        return f"{len(r['fixes'])} fixes in {r['seconds']:.2f} s"

    def service():
        from .features import installed
        from .legal_ai import LegalVoice, service_url
        url = service_url()
        if installed():  # a customer's copy must use the hosted service, never the developer's Claude command-line tool
            assert url.startswith("https://"), f"no https AI service address in service.json: {url!r}"
            ai = LegalVoice(on_result=lambda job, text: None)
            assert ai.cli is None and ai.needs == "licence", "developer AI fallback is switched on"
        return url or "none configured (running from source)"

    def modules():
        import importlib
        names = ["brain", "companion", "config", "engine", "features", "gec", "grammar", "knowledge", "legal_ai", "pdf_fix",
                 "pdfcore", "scope", "streamline", "talk"]
        if sys.platform == "win32":  # these talk to Windows itself
            names += ["winio", "tracker", "word_live", "word_format", "voice", "creature", "app"]
            import pythoncom  # noqa: F401  (pywin32: Word, the Startup shortcut, Windows voices)
            import win32com.client  # noqa: F401
        for n in names:
            importlib.import_module("inkling." + n)
        from . import features
        return f"{len(names)} modules; voice {'included' if features.voice() else 'not included'}, " \
               f"webcam {'included' if features.webcam() else 'not included'}"

    def find_plugin(name):
        from PySide6.QtCore import QLibraryInfo
        for root in filter(None, [QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath), getattr(sys, "_MEIPASS", "")]):
            for d, _, files in os.walk(root):
                if name in files and os.path.basename(d) == "platforms":
                    return os.path.join(d, name)
        return None

    def qt():
        from PySide6 import __version__ as pyside
        from PySide6.QtWidgets import QApplication
        plugin = {"win32": "qwindows.dll", "darwin": "libqcocoa.dylib"}.get(sys.platform, "libqxcb.so")
        found = find_plugin(plugin)
        assert found, f"Qt platform plugin {plugin} missing: the app could not open any window"
        offscreen = "qoffscreen.dll" if sys.platform == "win32" else "libqoffscreen.so" if sys.platform != "darwin" else "libqoffscreen.dylib"
        if find_plugin(offscreen):
            os.environ["QT_QPA_PLATFORM"] = "offscreen"  # build the windows without showing them
        app = QApplication.instance() or QApplication(["Inkling"])
        from .config import Config
        from .engine import Engine
        from .panel import Panel
        from .welcome import Welcome
        cfg = Config()
        Panel(cfg, Engine(), threading.Lock())
        Welcome(cfg, ask_licence=True)
        return f"PySide6 {pyside}, {app.platformName()}, {os.path.relpath(found, getattr(sys, '_MEIPASS', os.path.dirname(found)))}"

    def understanding():
        from . import brain
        brain.load()
        assert brain._nlp is not None, "sentence parser missing: " + brain.load_error
        assert brain._harper is not None, "Harper grammar engine missing"
        from . import gec
        assert gec.available(), "neural grammar model missing: " + gec.load_error
        n = brain.proofread("The tenant pay rent on 5th of every month and he not maintain the flat properly.")
        assert "pays" in n and "does not maintain" in n, n
        a = brain.proofread("The parties agrees that the Tenant will pay the rent.", context="contract")
        b = brain.proofread("I will call you tomorrow.", context="auto")
        assert a == "The parties agree that the Tenant shall pay the rent.", a
        assert b == "I will call you tomorrow.", b
        return a

    for name, fn in (("spelling", spelling), ("understanding", understanding), ("engine", engine), ("lessons", lessons), ("pdf", pdf),
                     ("ai service", service), ("modules", modules), ("windows", qt)):
        check(name, fn)
    lines.insert(0, "Inkling self-test: " + ("PASSED" if ok else "FAILED"))
    report = "\n".join(lines)
    if log_path:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(report + "\n")
    if sys.stdout:
        try:
            print(report)
        except Exception:
            pass
    return 0 if ok else 1
