"""Inkling desktop: the octopus, the typing hook, hotkeys and the tray icon."""
from __future__ import annotations

from pathlib import Path
import logging
import os
import sys
import threading
import time

from PySide6.QtCore import QUrl, QMimeData, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QDesktopServices, QAction, QColor, QCursor, QGuiApplication, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import features
from .voice import local_command
from . import winio as win
from .config import DATA, Config
from .creature import Note, Octopus
from .engine import Engine
from .panel import Panel
from .tracker import Tracker

os.makedirs(DATA, exist_ok=True)
log = logging.getLogger("inkling")

HK_REVIEW, HK_FORMAT, HK_PAUSE, HK_SUMMON, HK_LEGAL, HK_RECORD, HK_TALK = 1, 2, 3, 4, 5, 6, 7
CA = win.MOD_CONTROL | win.MOD_ALT
HOTKEYS = {HK_REVIEW: (CA, ord("I")), HK_FORMAT: (CA, ord("F")), HK_PAUSE: (CA, ord("P")), HK_SUMMON: (CA, ord("O")), HK_LEGAL: (CA, ord("L"))}
if features.voice():  # without voice, leave Ctrl+Alt+R and Ctrl+Alt+K free for other programs
    HOTKEYS.update({HK_RECORD: (CA, ord("R")), HK_TALK: (CA, ord("K"))})


class Bridge(QObject):
    ev = Signal(str, object)


def to_logical(pt):
    """Convert a physical-pixel point from Win32 into Qt's logical coordinates."""
    if not pt:
        return None
    x, y, h = pt
    for s in QGuiApplication.screens():
        g, d = s.geometry(), s.devicePixelRatio()
        if g.x() <= x < g.x() + g.width() * d and g.y() <= y < g.y() + g.height() * d:
            return g.x() + (x - g.x()) / d, g.y() + (y - g.y()) / d, h / d
    d = QGuiApplication.primaryScreen().devicePixelRatio()
    return x / d, y / d, h / d


def tray_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    ink = QColor(30, 32, 48)
    p.setBrush(QColor(250, 247, 239))
    p.setPen(QPen(ink, 3))
    p.drawEllipse(QRectF(19, 4, 26, 32))
    p.setBrush(ink)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(23, 30, 6, 2.4), 1, 1)
    p.drawRoundedRect(QRectF(35, 30, 6, 2.4), 1, 1)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(ink, 3, Qt.SolidLine, Qt.RoundCap))
    for k in range(5):
        x = 20 + k * 6
        path = QPainterPath(QPointF(x, 36))
        bend = (k - 2) * 5
        path.cubicTo(x + bend, 46, x + bend * 1.6 - 4, 54, x + bend * 1.4 + 2, 60)
        p.drawPath(path)
    p.end()
    return QIcon(pm)


class Inkling(QObject):
    def __init__(self, app: QApplication):
        super().__init__()
        self.app = app
        self.cfg = Config.load()
        self.engine = Engine(on=dict(self.cfg.groups), ignore=set(self.cfg.ignore))
        self.lock = threading.Lock()
        self.bridge = Bridge()
        self.bridge.ev.connect(self.handle)
        self.octo = Octopus(self.cfg)
        self.note = Note(self.cfg)
        self.panel = Panel(self.cfg, self.engine, self.lock)
        self.octo.on_tick = lambda: self.note.follow(self.octo.px, self.octo.py)
        self.octo.clicked.connect(self.open_panel)
        self.octo.menu_requested.connect(lambda pt: self.menu.popup(pt))
        self.octo.moved_by_user.connect(self.on_moved)
        self.panel.workspace_requested.connect(self.open_workspace)
        self.panel.paste_requested.connect(self.paste_back)
        self.panel.settings_changed.connect(self.save_soon)
        self.panel.forget_requested.connect(self.forget)
        self.panel.quit_requested.connect(self.quit)
        self.panel.startup_toggled.connect(self.set_startup)
        self.panel.connect_requested.connect(self.connect_claude)
        self.panel.record_toggled.connect(self.toggle_record)
        self.panel.chat_sent.connect(lambda t: self.talk_to(t))
        self.panel.listen_toggled.connect(lambda on: self.set_listen(on))
        self.panel.talk_file.connect(self.draft_from)
        self.panel.pdf_requested.connect(self.fix_pdf_file)
        self.octo.pdf_dropped.connect(lambda p: self.fix_pdf_file(p, False))
        self.tracker = Tracker(self.engine, self.lock, self.cfg, lambda k, d: self.bridge.ev.emit(k, d))
        self.hooks = win.HookThread(self.tracker.on_key, self.tracker.on_mouse,
                                    lambda hid: self.bridge.ev.emit("hotkey", hid), HOTKEYS)
        self.target_hwnd = None
        self.saved_clip = None
        self.queued_flag = None
        self._seen_apps: set = set()
        self._save_timer = QTimer(self, singleShot=True, interval=800, timeout=self.save)
        from .legal_ai import LegalVoice
        self.legal = LegalVoice(on_result=lambda job, text: self.bridge.ev.emit("legal", {"job": job, "text": text}),
                                on_status=lambda st: self.bridge.ev.emit("legal_status", st),
                                licence=lambda: (self.cfg.licence or "").strip())
        self.redrafted: set = set()
        self.recorder = None
        self.listener = None
        from .companion import Companion
        from .voice import Voice
        self.companion = Companion(self.legal, self.cfg)
        self.voice = Voice()
        self.voice.on_speaking = lambda on: self.bridge.ev.emit("speaking", on)
        self.study_end = None
        self._study_timer = QTimer(self, singleShot=True, timeout=self._study_done)
        self._study_half = QTimer(self, singleShot=True, timeout=self._study_halfway)
        self._chatting = False
        self._told_signin = False
        from .word_live import WordLive
        self.word = WordLive(self.engine, self.lock, on_fix=self._word_fixed, on_flags=self._word_flags)
        self._word_check = QTimer(self, singleShot=True, interval=140, timeout=self._run_word_check)
        self._word_format = QTimer(self, singleShot=True, interval=450, timeout=self._run_word_format)
        self._build_tray()

    # ------------------------------------------------------------ lifecycle
    def watchdog(self):
        self._ticks = getattr(self, "_ticks", 0) + 1
        if not self.hooks.hook_alive():
            self.hooks.request_reinstall()
        elif self._ticks % 30 == 0 and self.hooks.idle_for() > 3:
            # Windows can stop sending keys to a hook after sleep or unlock without removing it;
            # refresh it every couple of minutes while you're not typing.
            self.hooks.request_reinstall(quiet=True)
        self.hooks.probe()

    def poll_word(self):
        """While Word is the active window, check it directly. This doesn't depend on the keyboard hook."""
        if self.cfg.paused:
            return
        fg = win.foreground()
        if not fg or win.window_class(fg) != "OpusApp":
            return
        if "winword.exe (polling)" not in self._seen_apps:
            self._seen_apps.add("winword.exe (polling)")
            log.info("watching Word directly")
        if self.word.check():
            self._word_format.start()

    def start(self):
        from . import brain
        brain.load_async()  # dictionary, sentence parser and Harper, a second or two; typing uses the rules until then
        self.hooks.start()
        self.hooks.ready.wait(3)
        self._watch = QTimer(self, interval=4000, timeout=self.watchdog)
        self._watch.start()
        self._word_poll = QTimer(self, interval=350, timeout=self.poll_word)
        self._word_poll.start()
        if self.cfg.startup:
            self.set_startup(True)
        if self.cfg.listen:
            QTimer.singleShot(3000, lambda: self.set_listen(True, quiet=True))  # keeps the Startup-folder shortcut in place so Inkling opens by itself at sign-in
        self.octo.show()
        if self.cfg.pos and not self.cfg.roam:
            self.octo.px, self.octo.py = self.cfg.pos
            self.octo.mode = "stay"
        if not self.cfg.welcomed:
            QTimer.singleShot(600, self.show_welcome)
        else:
            QTimer.singleShot(900, self.say_hello)

    def say_hello(self):
        msg = "Hello. I’ll tidy your contracts as you type in Word, Outlook, Notepad and Google Docs."
        if self.cfg.paused:
            msg = "Hello. Fixing as you type is off; switch it on in Settings or with Ctrl+Alt+P."
        if self.hooks.failed_hotkeys:
            msg += " (Some Ctrl+Alt shortcuts are taken by another program.)"
        self.note.say([(msg, "")], "Click me for fixes and settings. Select text and press Ctrl+Alt+I to review it.", "info", 7)

    def show_welcome(self):
        """First run: what Inkling does, the licence key (or skip) and the typing-fixes switch."""
        from .welcome import Welcome
        self._welcome = Welcome(self.cfg, ask_licence=bool(self.legal.server))
        self._welcome.chosen.connect(self._welcomed)
        self._welcome.show()
        self._welcome.raise_()
        self._welcome.activateWindow()

    def _welcomed(self, choice):
        self.cfg.welcomed = True
        if choice["startup"] != bool(self.cfg.startup):
            self.panel.chk_start.setChecked(choice["startup"])  # adds or removes the Startup-folder shortcut
        if choice["typing"] == bool(self.cfg.paused):
            self.pause_action.setChecked(not choice["typing"])
        self.save_soon()
        if choice["licence"]:
            self.cfg.licence = choice["licence"]
            if hasattr(self.panel, "licence"):
                self.panel.licence.setText(choice["licence"])
            self.connect_claude()  # checks the key with the service and says whether it worked
        else:
            self.say_hello()

    def quit(self):
        self.save()
        self.hooks.stop()
        self.tray.hide()
        self.app.quit()

    def save_soon(self):
        self.panel.refresh_status()
        self.pause_action.setChecked(self.cfg.paused)
        self.roam_action.setChecked(self.cfg.roam)
        self._save_timer.start()

    def save(self):
        try:
            with self.lock:
                self.cfg.save(self.engine)
        except OSError:
            log.exception("could not save settings")

    # ------------------------------------------------------------ tray + menu
    def _build_tray(self):
        self.menu = QMenu()
        self.menu.addAction("Open Inkling", self.open_panel)
        self.menu.addAction("Review selected text   Ctrl+Alt+I", lambda: self.handle("hotkey", HK_REVIEW))
        self.menu.addAction("Open local workspace", self.open_workspace)
        self.menu.addAction("Redraft selection with AI   Ctrl+Alt+L", lambda: self.handle("hotkey", HK_LEGAL))
        self.menu.addAction("Format document   Ctrl+Alt+F", lambda: self.handle("hotkey", HK_FORMAT))
        self.menu.addSeparator()
        self.pause_action = QAction("Pause fixing as I type", self.menu, checkable=True, checked=self.cfg.paused)
        self.pause_action.toggled.connect(self.set_paused)
        self.menu.addAction(self.pause_action)
        self.roam_action = QAction("Roam freely", self.menu, checkable=True, checked=self.cfg.roam)
        self.roam_action.toggled.connect(self.set_roam)
        self.menu.addAction(self.roam_action)
        self.menu.addAction("Call it to my mouse   Ctrl+Alt+O", lambda: self.handle("hotkey", HK_SUMMON))
        self.listen_action = QAction("Listen for deals automatically", self.menu, checkable=True, checked=self.cfg.listen)
        self.listen_action.toggled.connect(self.set_listen)
        if features.voice():
            self.menu.addAction(self.listen_action)
        self.hide_action = QAction("Hide the octopus", self.menu, checkable=True)
        self.hide_action.toggled.connect(lambda h: self.octo.setVisible(not h))
        self.menu.addAction(self.hide_action)
        self.menu.addSeparator()
        self.menu.addAction("Quit Inkling", self.quit)
        self.tray = QSystemTrayIcon(tray_icon(), self)
        self.tray.setToolTip("Inkling")
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda r: self.open_panel() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

    def set_paused(self, paused):
        self.cfg.paused = paused
        self.octo.set_mood("sleepy" if paused else "happy", 3)
        self.tracker.reset()
        self.save_soon()
        self.note.say([("Paused." if paused else "Back on.", "")],
                      "I won’t change anything you type." if paused else "Fixing as you type again.", "info", 3)

    def set_roam(self, roam):
        self.cfg.roam = roam
        self.octo.mode = "wander" if roam else "stay"
        self.octo.until = 0 if roam else 1e12
        self.save_soon()

    def on_moved(self, dragged):
        if not dragged:
            self.note.say([("Roaming again." if self.cfg.roam else "I’ll stay here.", "")], "Double-click me to switch.", "info", 3)
        self.cfg.pos = [self.octo.px, self.octo.py]
        self.save_soon()

    def open_workspace(self):
        if getattr(sys, "frozen", False):
            page = Path(sys._MEIPASS) / "workspace" / "index.html"
        else:
            page = Path(__file__).resolve().parents[2] / "build" / "inkling-extension" / "index.html"
        if not page.is_file() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(page))):
            self.note.say([("Workspace unavailable.", "")], "Check your installation and default browser.", "risk", 5)

    def open_panel(self):
        if self.octo.mood == "neutral":
            self.octo.set_mood("happy", 2)
        self.panel.show()
        self.panel.raise_()
        self.panel.activateWindow()

    def forget(self):
        with self.lock:
            self.engine.ignore.clear()
        self.save_soon()
        self.note.say([("Clean slate.", "")], "I’ll make those fixes again.", "info", 3)

    def set_startup(self, on):
        path = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup\Inkling.lnk")
        try:
            if on:
                if not os.path.exists(path):
                    log.info("added Inkling to the Startup folder: it will open by itself when you sign in")
                import win32com.client as wc
                sc = wc.Dispatch("WScript.Shell").CreateShortCut(path)
                if getattr(sys, "frozen", False):  # the installed app: Inkling.exe
                    sc.TargetPath = sys.executable
                    sc.WorkingDirectory = os.path.dirname(sys.executable)
                else:  # running from source
                    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Inkling.pyw")
                    sc.TargetPath = pyw if os.path.exists(pyw) else sys.executable
                    sc.Arguments = f'"{script}"'
                    sc.WorkingDirectory = os.path.dirname(script)
                sc.Description = "Inkling contract companion"
                sc.save()
            elif os.path.exists(path):
                os.remove(path)
            self.cfg.startup = on
        except Exception:
            log.exception("startup shortcut failed")
        self.save_soon()

    # ------------------------------------------------------------ events from the hook
    def handle(self, kind, data):
        try:
            getattr(self, "on_" + kind)(data)
        except Exception:
            log.exception("handling %s failed", kind)

    # ------------------------------------------------------------ Word, edited directly
    def on_word_key(self, data):
        if not getattr(self, "_hello_done", False):
            self._hello_done = True
            QTimer.singleShot(1500, self.daily_hello)
        if "winword.exe" not in self._seen_apps:
            self._seen_apps.add("winword.exe")
            log.info("seeing typing in winword.exe (direct editing)")
        if not self._word_check.isActive():
            self._word_check.start()
        if data and data.get("enter"):
            self._word_format.start()

    def _run_word_check(self):
        if self.word.check():
            self._word_format.start()

    def _run_word_format(self):
        n = self.word.format_document()
        if n == -1:
            self._word_format.start()
            return
        self._queue_redrafts()
        if n:
            log.info("formatted %d paragraph(s) in Word", n)

    def _word_fixed(self, fixes):
        self.on_fix({"fixes": fixes, "flags": [], "caret": win.caret_pos(), "app": "winword.exe"})

    def _word_flags(self, flags):
        self.on_flag({"flags": flags, "caret": win.caret_pos(), "app": "winword.exe"})

    # ------------------------------------------------------------ legal language (Claude)
    def _queue_redrafts(self):
        if not self.cfg.legal or self.cfg.paused or not self.legal.available():
            return
        for job in self.word.redraft_candidates(self.redrafted)[:3]:
            job["where"] = "word"
            if self.legal.submit(job):
                self.redrafted.add(job["key"])

    def on_legal(self, data):
        job, text = data["job"], data["text"]
        if not text:
            if job.get("where") == "word":
                self.redrafted.discard(job["key"])
            elif job.get("where") == "selection":
                self.note.say([("Couldn’t redraft that.", "")], "Claude didn’t answer. Try again in a moment.", "info", 4)
            return
        if job.get("where") == "selection":
            self.paste_back(text)
            self.panel.show_review(job.get("app", ""), text, [], [], can_paste=True)
            self.note.say([("Redrafted in legal language.", "")], "Ctrl+Z in that app undoes it.", "info", 5)
            return
        from .legal_ai import digest
        if " ".join(text.split()) == " ".join(job["text"].split()):
            return
        state = self.word.apply_redraft(job["text"], text)
        if state == "busy":  # you're typing: try again shortly
            QTimer.singleShot(1500, lambda: self.on_legal(data))
            return
        if state == "ok":
            self.redrafted.add(digest(text))
            log.info("redrafted a paragraph in legal language in Word")
            label = f"Clause {job['num']}" if job.get("num") else "That paragraph"
            self.note.say([(f"{label}, redrafted.", "")], "Formal legal wording. Ctrl+Z in Word puts yours back.", "info", 5)
            self.octo.set_mood("proud", 4)
            self.panel.add_fixes([], "winword.exe", [{"title": f"{label} redrafted in legal language", "detail": text}])

    # ------------------------------------------------------------ conversation → contract
    # ------------------------------------------------------------ hands-free listening
    def no_voice(self):
        self.note.say([("Voice isn’t part of this version.", "")], features.VOICE_MISSING, "info", 8)

    def set_listen(self, on, quiet=False):
        if on and not features.voice():
            on = False
            if not quiet:
                self.no_voice()
        from .listen import Listener
        self.cfg.listen = on
        if self.listen_action.isChecked() != on:
            self.listen_action.blockSignals(True)
            self.listen_action.setChecked(on)
            self.listen_action.blockSignals(False)
        if on and not self.listener:
            try:
                self.listener = Listener(self.legal, lambda k, d: self.bridge.ev.emit("heard", (k, d)), me_name=lambda: self.cfg.me)
                self.listener.start()
                self.octo.listening = True
                log.info("listening for deals")
                if not quiet:
                    self.note.say([("Listening for deals.", "")], "The red dot shows when I hear speech. Tell people you’re recording.", "info", 6)
            except Exception as e:
                self.listener = None
                log.info("couldn't start listening: %s", e)
                self.note.say([("I can’t reach the microphone.", "")], "Check Windows Settings › Privacy › Microphone.", "risk", 7)
        elif not on and self.listener:
            self.listener.stop()
            self.listener = None
            self.octo.listening = self.octo.hearing = False
            log.info("stopped listening")
        self.save_soon()

    def on_heard(self, ev):
        kind, data = ev
        if kind == "hearing":
            self.octo.hearing = bool(data)
        elif kind == "checking":
            self.panel.talk_status.setText("A conversation just ended with money talk in it. Checking whether it was a deal…")
        elif kind == "no_deal":
            log.info("conversation ended, no deal")
        elif kind == "deal":
            log.info("heard a deal: %s", data.get("type", ""))
            self.note.say([("I heard a deal.", "bold")], (data.get("summary") or "") + " Drafting the contract now…", "info", 9)
            self.octo.set_mood("excited", 6)
            c = QCursor.pos()
            self.octo.summon(c.x(), c.y())
        elif kind == "drafted":
            self.on_talk_done(data)
        elif kind == "error":
            log.info("listening: %s", data)
        elif kind == "armed":
            if data:
                self.octo.set_mood("focused", 10)
                self.note.say([("I’m listening…", "")], "Go ahead.", "info", 6)
            elif getattr(self, "_ptt_only", False) and self.listener and not self.cfg.listen:
                self.listener.stop()
                self.listener = None
                self.octo.listening = self._ptt_only = False
        elif kind == "command":
            log.info("voice command heard")
            result = local_command(data)
            if result:
                self.on_reply(result)
            else:
                self.talk_to(data, "said aloud")

    # ------------------------------------------------------------ the companion: chat, voice, study, mood
    def on_speaking(self, on):
        self.octo.speaking = bool(on)

    def push_to_talk(self):
        """Ctrl+Alt+K: say something to Inkling."""
        if not features.voice():
            self.no_voice()
            return
        if not self.listener:
            from .listen import Listener
            try:
                self.listener = Listener(self.legal, lambda k, d: self.bridge.ev.emit("heard", (k, d)), me_name=lambda: self.cfg.me, deals=False, wake=False)
                self.listener.start()
                self.octo.listening = self._ptt_only = True
            except Exception as e:
                self.listener = None
                log.info("microphone unavailable: %s", e)
                self.note.say([("I can’t reach the microphone.", "")], "Type to me in my notebook instead (click me → Chat).", "risk", 6)
                return
        self.listener.arm(12.0)

    def talk_to(self, text, context=""):
        """Send something to Inkling's brain on a worker thread; the reply comes back as a 'reply' event."""
        text = (text or "").strip()
        if not text:
            return
        if not self.legal.available():
            self.on_legal_status(self.legal.needs)
            return
        self.panel.chat_add("You" if not text.startswith("[") else "", text)
        self.octo.set_mood("thinking", 20)

        def work():
            r = self.companion.chat(text, context)
            self.bridge.ev.emit("reply", r)
        threading.Thread(target=work, daemon=True, name="inkling-chat").start()

    def on_reply(self, r):
        say = r.get("say", "")
        self.octo.set_mood(r.get("mood", "neutral"), 9)
        self.panel.chat_add("Inkling", say)
        if say:
            self.note.say([(say, "")], "", "info", max(5, min(14, len(say) / 14)))
            if self.cfg.speak:
                self.voice.say(say)
        self.save_soon()
        act, args = r.get("action", "none"), r.get("args") or {}
        log.info("companion action: %s", act)
        try:
            if act == "start_listening":
                self.set_listen(True, quiet=True)
            elif act == "stop_listening":
                self.set_listen(False, quiet=True)
            elif act == "pause_fixes":
                self.pause_action.setChecked(True)
            elif act == "resume_fixes":
                self.pause_action.setChecked(False)
            elif act == "format_word":
                self.format()
            elif act == "review_selection":
                self.review()
            elif act == "redraft_selection":
                self.legal_selection()
            elif act == "record_start" and not (self.recorder and self.recorder.recording):
                self.toggle_record()
            elif act == "record_stop" and self.recorder and self.recorder.recording:
                self.toggle_record()
            elif act == "study_start":
                self.start_study(int(args.get("minutes") or 25), str(args.get("subject") or ""))
            elif act == "study_stop":
                self.stop_study()
            elif act == "read_face":
                self.check_mood(ask_first=False)
            elif act in ("fix_pdf", "rewrite_pdf"):
                self.pdf_from_window(None, legal=act == "rewrite_pdf")
            elif act == "open_notes":
                self.open_panel()
            elif act == "come_here":
                c = QCursor.pos()
                self.octo.summon(c.x(), c.y())
            elif act == "go_away":
                self.octo.hide()
                QTimer.singleShot(10 * 60 * 1000, self.octo.show)
        except Exception:
            log.exception("companion action failed")

    def start_study(self, minutes, subject=""):
        minutes = max(1, min(180, minutes))
        self.study_end = time.time() + minutes * 60
        self.study_subject = subject
        self._study_timer.start(minutes * 60 * 1000)
        if minutes >= 10:
            self._study_half.start(minutes * 30 * 1000)
        self.octo.set_mood("focused", minutes * 60)
        self.panel.talk_status.setText(f"Focus session: {minutes} minutes" + (f" on {subject}" if subject else "") + ".")
        log.info("study session started: %d min", minutes)

    def stop_study(self):
        self._study_timer.stop()
        self._study_half.stop()
        self.study_end = None
        self.octo.set_mood("happy", 4)

    def _study_halfway(self):
        self.talk_to(f"[Halfway through a focus session{' on ' + self.study_subject if self.study_subject else ''}. Give one short line of encouragement.]", "study timer")

    def _study_done(self):
        self.study_end = None
        self.talk_to(f"[The focus session{' on ' + self.study_subject if self.study_subject else ''} just ended. Celebrate briefly and suggest a five-minute break.]", "study timer")

    def check_mood(self, ask_first=True):
        """Peek once through the webcam (announced first), then react kindly."""
        if not self.cfg.face or not features.webcam():
            return
        self.note.say([("Say cheese…", "")], "Peeking through your webcam in 3 seconds to see how you’re doing. (Switch this off in Settings.)", "info", 5)
        self.octo.set_mood("happy", 5)

        def work():
            time.sleep(3)
            r = self.companion.read_face()
            self.bridge.ev.emit("face", r)
        threading.Thread(target=work, daemon=True, name="inkling-face").start()

    def on_face(self, r):
        log.info("mood check: %s", r.get("mood"))
        if r.get("mood") == "unknown":
            self.note.say([("I couldn’t see you.", "")], r.get("note", ""), "info", 4)
            return
        self.talk_to(f"[I just looked through the webcam. {self.cfg.name or 'They'} seem {r.get('mood')} with {r.get('energy')} energy ({r.get('note', '')}). "
                     "React like a kind friend; if they seem low or tired, cheer them up, and offer their horoscope if you know their sign.]", "webcam check-in")

    def daily_hello(self):
        """The first time each day you start working, say hello and (if allowed) check in on your mood."""
        import datetime as _dt
        today = _dt.date.today().isoformat()
        if self.cfg.last_checkin == today or _dt.datetime.now().hour < 6:
            return
        self.cfg.last_checkin = today
        self.save_soon()
        if not self.legal.available():
            return
        from . import knowledge
        L = knowledge.learned_today()
        if L:
            QTimer.singleShot(25000 if self.cfg.face else 0, lambda: self.talk_to(
                f"[You studied a new contract type this morning: {L['name']}. Tell the user in two lines the single most useful thing "
                "you learned and offer a quick quiz.]", "daily lesson"))
        if self.cfg.face:
            self.check_mood()
        elif not L:
            self.talk_to("[The user just started working for the day. Greet them warmly in one or two lines.]", "daily hello")

    def toggle_record(self):
        from . import talk
        if not features.voice() and not (self.recorder and self.recorder.recording):
            self.no_voice()
            return
        if self.listener:  # one microphone user at a time
            self.set_listen(False, quiet=True)
            self._resume_listen = True
        if self.recorder and self.recorder.recording:
            path = self.recorder.stop()
            self.panel.set_recording(False)
            log.info("recorded a negotiation (%d s)", int(time.time() - self.recorder.started))
            self.draft_from(path)
            if getattr(self, "_resume_listen", False):
                self._resume_listen = False
                self.set_listen(True, quiet=True)
            return
        try:
            self.recorder = talk.Recorder()
            self.recorder.start()
        except Exception as e:
            log.info("recording failed: %s", e)
            self.note.say([("I can’t reach the microphone.", "")], "Check Windows’ microphone privacy settings, or use an audio file instead.", "risk", 7)
            return
        self.panel.set_recording(True)
        self.panel.talk_status.setText("Recording… press Ctrl+Alt+R (or Stop) when you’ve reached agreement.")
        self.note.say([("Listening.", "")], "Tell the other side you’re recording. Ctrl+Alt+R again when you’re done.", "info", 6)

    def draft_from(self, source):
        if not self.legal.available():
            self.on_legal_status(self.legal.needs)
            return
        if source.lower().endswith(features.AUDIO_EXT) and not features.voice():
            self.note.say([("I can’t transcribe audio in this version.", "")], "Use a transcript file (.txt, .vtt, .srt or .docx) instead.", "info", 7)
            return
        me = (self.cfg.me or "").strip() or "the first party"
        them = (self.cfg.them or "").strip() or "the other party"
        status = lambda s: self.bridge.ev.emit("talk_status", s)

        def work():
            from . import talk
            try:
                status("Transcribing the conversation… (about a third of its length)")
                tr = talk.transcribe(source) if source.lower().endswith(features.AUDIO_EXT) else talk.read_transcript_file(source)
                status("Drafting the contract you agreed… (two to four minutes)")
                d = talk.draft(self.legal, tr, me, them)
                status("Checking it against Indian law…")
                try:
                    rv = talk.review(self.legal, talk.contract_text(d.get("paragraphs", [])), tr, me)
                except Exception:
                    rv = None
                self.bridge.ev.emit("talk_done", {"draft": d, "review": rv, "transcript": tr})
            except Exception as e:
                log.info("conversation drafting failed: %s", e)
                status("That didn’t work: " + str(e)[:160])
        threading.Thread(target=work, daemon=True, name="inkling-talk").start()
        self.note.say([("On it.", "")], "I’ll open the contract in Word when it’s ready. You can keep working.", "info", 6)

    def on_talk_status(self, s):
        self.panel.talk_status.setText(s)

    def on_talk_done(self, data):
        from . import talk
        try:
            path = talk.write_word(data["draft"], data["review"])
        except Exception as e:
            log.info("writing the contract to Word failed: %s", e)
            self.panel.talk_status.setText("Couldn’t open Word to write the contract. Is a Word dialog open?")
            return
        n = len((data["review"] or {}).get("issues", []))
        self.panel.talk_status.setText(f"Done. Saved to {path}")
        log.info("drafted a contract from a conversation: %s", os.path.basename(path))
        self.note.say([(data["draft"].get("title") or "Contract", "bold"), (" is ready in Word.", "")],
                      f"{n} legal note{'s' if n != 1 else ''} as comments. Blanks in [brackets] need filling in.", "info", 9)

    def connect_claude(self):
        if self.legal.server:  # customers: check the licence key against the Inkling AI service
            self.legal.connect()
            self._told_signin = False
            self.panel.set_licence_status("Checking…")
            threading.Thread(target=lambda: self.bridge.ev.emit("licence_checked", self.legal.check()), daemon=True).start()
            return
        if features.installed():  # an installed copy built without a service address: nothing the customer can do
            self.note.say([("AI features aren’t set up in this copy.", "")], "Spelling, grammar, formatting and PDF fixing still work.", "risk", 7)
            return
        if self.legal.connect():  # developer machine: the Claude command-line tool
            self._told_signin = False
            self.note.say([("Sign in once in the window that opened.", "")], "Type /login, finish in your browser, then close that window.", "info", 10)
        else:
            self.note.say([("Claude isn’t installed here.", "")], "Install the Claude desktop app, then try again.", "risk", 6)

    def on_licence_checked(self, text):
        self.panel.set_licence_status(text)
        ok = text.startswith("Connected")
        self.note.say([("Licence key accepted." if ok else "That licence key didn’t work.", "")], text, "info" if ok else "risk", 7)

    def on_legal_status(self, st):
        if st == "licence" and not self._told_signin:
            self._told_signin = True
            self.note.say([("Enter your licence key", "")], "For legal redrafting, chat and PDF rewrites. Click me → Settings → Licence key.", "risk", 9)
        if st == "none" and not self._told_signin:
            self._told_signin = True
            self.note.say([("AI features aren’t set up in this copy.", "")], "Spelling, grammar, formatting and PDF fixing still work.", "risk", 7)
        if st == "signin" and not self._told_signin:
            self._told_signin = True
            self.note.say([("Connect Claude once", "")], "So I can redraft in proper legal language. Click me → Settings → Connect Claude.", "risk", 9)

    def legal_selection(self):
        if not self.legal.available():
            self.on_legal_status(self.legal.needs)
            return
        hwnd = win.foreground()
        exe, _ = win.window_exe(hwnd)
        if self._pdf_window(hwnd, exe):
            self.pdf_from_window(hwnd, legal=True)
            return

        def got(text):
            if not text or not text.strip():
                self.note.say([("Select some text first.", "")], "Then press Ctrl+Alt+L to redraft it in legal language.", "info", 5)
                return
            self.note.say([("Redrafting…", "")], "In formal legal language. This takes a few seconds.", "info", 6)
            self.legal.submit({"where": "selection", "text": text, "key": "sel" + str(time.time()), "app": exe.replace(".exe", "")})
        self.grab_selection(got)

    def on_typing(self, data):
        if not getattr(self, "_hello_done", False):
            self._hello_done = True
            QTimer.singleShot(1500, self.daily_hello)
        app = self.tracker.app
        if app not in self._seen_apps:  # logs which apps it sees typing in, never what is typed
            self._seen_apps.add(app)
            log.info("seeing typing in %s", app or "unknown app")
        self.octo.keep_company(to_logical(data.get("caret")))

    def on_fix(self, data):
        fixes, flags = data["fixes"], data.get("flags", [])
        log.info("made %d fix(es), %d flag(s) in %s", len(fixes), len(flags), data.get("app", ""))
        caret = to_logical(data.get("caret")) or self._mouse_caret()
        self.panel.add_fixes(fixes, data.get("app", ""), flags)
        self.octo.go_to_caret(caret)
        if fixes:
            best = sorted(fixes, key=lambda f: {"drafting": 0, "terms": 1, "money": 1, "numbers": 2, "dates": 2,
                                                  "spelling": 2, "plain": 3}.get(f.group, 5))[0]
            more = f" · and {len(fixes) - 1} more" if len(fixes) > 1 else ""
            undo = "Ctrl+Z in Word to undo." if data.get("app") == "winword.exe" else "Backspace to undo."
            self.note.say([(best.before, "strike"), ("  →  ", ""), (best.after, "bold")], best.why + more + ". " + undo)
            self.octo.set_mood("proud", 3)
        if flags:
            f = flags[0]
            def explain_flag():
                self.octo.set_mood("concerned" if f["sev"] == "risk" else "thinking", 5)
                self.note.say([(f["title"], "")], f["detail"], "risk" if f["sev"] == "risk" else "info", 7)

            QTimer.singleShot(2600 if fixes else 0, explain_flag)

    def on_flag(self, data):
        f = sorted(data["flags"], key=lambda x: x["sev"] != "risk")[0]
        log.info("raised %d warning(s) in %s", len(data["flags"]), data.get("app", ""))
        self.panel.add_fixes([], data.get("app", ""), data["flags"])
        self.octo.go_to_caret(to_logical(data.get("caret")) or self._mouse_caret())
        self.octo.set_mood("concerned" if f["sev"] == "risk" else "thinking", 5)
        self.note.say([(f["title"], "")], f["detail"], "risk" if f["sev"] == "risk" else "info", 7)

    def on_reverted(self, data):
        self.octo.set_mood("thinking", 2)
        self.note.say([("Kept yours.", "")], "I won’t change that again.", "info", 2.5)
        self.save_soon()

    def on_hotkey(self, hid):
        if hid == HK_PAUSE:
            self.pause_action.setChecked(not self.cfg.paused)
        elif hid == HK_SUMMON:
            c = QCursor.pos()
            self.octo.summon(c.x(), c.y())
        elif hid == HK_REVIEW:
            self.review()
        elif hid == HK_FORMAT:
            self.format()
        elif hid == HK_LEGAL:
            self.legal_selection()
        elif hid == HK_RECORD:
            self.toggle_record()
        elif hid == HK_TALK:
            self.push_to_talk()

    def _mouse_caret(self):
        c = QCursor.pos()
        return (c.x(), c.y(), 18)

    # ------------------------------------------------------------ clipboard
    def _save_clip(self):
        md = QGuiApplication.clipboard().mimeData()
        copy = QMimeData()
        if md is not None:
            for f in md.formats():
                copy.setData(f, md.data(f))
        return copy

    def _restore_clip(self, saved):
        if saved is not None:
            QGuiApplication.clipboard().setMimeData(saved)

    def grab_selection(self, then):
        """Copy whatever is selected in the foreground app, hand the text to `then`, and put your clipboard back."""
        self.target_hwnd = win.foreground()
        saved = self._save_clip()
        seq = win.clip_seq()
        win.release_modifiers()
        win.ctrl_combo(0x43)
        started = time.monotonic()

        def poll():
            if win.clip_seq() != seq:
                text = QGuiApplication.clipboard().text()
                QTimer.singleShot(200, lambda: self._restore_clip(saved))
                then(text)
            elif time.monotonic() - started > 1.2:
                then(None)
            else:
                QTimer.singleShot(30, poll)
        QTimer.singleShot(60, poll)

    def paste_back(self, text):
        hwnd = self.target_hwnd
        if not hwnd:
            return
        saved = self._save_clip()
        QGuiApplication.clipboard().setText(text)
        win.set_foreground(hwnd)

        def go():
            win.ctrl_combo(0x56)
            QTimer.singleShot(600, lambda: self._restore_clip(saved))
            self.note.say([("Pasted back.", "")], "Ctrl+Z in that app undoes it.", "info", 3)
        QTimer.singleShot(180, go)

    # ------------------------------------------------------------ review and format
    def review(self):
        hwnd = win.foreground()
        exe, pid = win.window_exe(hwnd)
        if pid == win.OWN_PID:
            self.open_panel()
            return
        c = QCursor.pos()
        self.octo.summon(c.x(), c.y())

        def got(text):
            if not text or not text.strip():
                self.note.say([("Select some text first.", "")], "Then press Ctrl+Alt+I again. Works in Word, PDFs, browsers and email.", "info", 5)
                return
            with self.lock:
                keep = self.engine.on.get("structure", True)
                self.engine.on["structure"] = False
                try:
                    texts, kinds, nums, fixes = self.engine.process_document(text.splitlines())
                finally:
                    self.engine.on["structure"] = keep
                flags = self.engine.check_document("\n".join(texts))
            corrected = "\n".join(texts)
            readonly = exe in ("acrord32.exe", "acrobat.exe", "sumatrapdf.exe", "foxitpdfreader.exe")
            self.panel.show_review(exe.replace(".exe", ""), corrected, fixes, flags, can_paste=not readonly)
            self.open_panel()
            risks = sum(1 for f in flags if f["sev"] == "risk")
            self.note.say([(f"{len(fixes)} fixes, {len(flags)} to check", "")],
                          (f"{risks} legal risk{'s' if risks != 1 else ''}. " if risks else "") + "Details are in my notebook.",
                          "risk" if risks else "info", 5)
        self.grab_selection(got)

    def format(self):
        hwnd = win.foreground()
        exe, pid = win.window_exe(hwnd)
        if pid == win.OWN_PID:
            return
        if self._pdf_window(hwnd, exe):
            self.pdf_from_window(hwnd, legal=False)
            return
        c = QCursor.pos()
        self.octo.summon(c.x(), c.y())
        if win.window_class(hwnd) == "OpusApp":
            self.note.say([("Formatting your document…", "")], "Numbering, headings, fixes. One Ctrl+Z undoes it all.", "info", 3)
            QTimer.singleShot(60, self._format_word)
            return

        def got(text):
            if not text or not text.strip():
                self.note.say([("Select the contract text first.", "")], "In Word I format the whole document; elsewhere I format what you select.", "info", 5)
                return
            with self.lock:
                texts, kinds, nums, fixes = self.engine.process_document(text.splitlines())
                out = self.engine.as_plain(texts, kinds, nums)
            self.paste_back(out)
            self.note.say([("Formatted the selection.", "")], f"{len(fixes)} fixes, clauses numbered. Ctrl+Z undoes it.", "info", 4)
        self.grab_selection(got)

    # ------------------------------------------------------------ PDFs
    def _pdf_window(self, hwnd, exe):
        from .pdf_fix import is_pdf_window
        try:
            return is_pdf_window(exe, win.window_title(hwnd))
        except Exception:
            return False

    def pdf_from_window(self, hwnd, legal=False):
        """Fix the PDF that is open in the viewer in front (worked out from its title), or ask which one."""
        from . import pdf_fix
        path = None
        if hwnd:
            try:
                path = pdf_fix.pdf_in_window(win.window_title(hwnd))
            except Exception:
                log.info("couldn't work out the open PDF", exc_info=True)
        if not path:
            from PySide6.QtWidgets import QFileDialog
            guess = pdf_fix.newest_recent_pdf() or os.path.join(os.path.expanduser("~"), "Downloads")
            path, _ = QFileDialog.getOpenFileName(None, "Which PDF should I fix?", guess, "PDF files (*.pdf)")
        if path:
            self.fix_pdf_file(path, legal)

    def fix_pdf_file(self, path, legal=False):
        name = os.path.basename(path)
        if legal and not self.legal.available():
            self.on_legal_status(self.legal.needs)
            return
        c = QCursor.pos()
        self.octo.summon(c.x(), c.y())
        self.octo.set_mood("focused", 90 if legal else 15)
        if legal:
            self.note.say([(f"Rewriting {name}…", "")], "Formal legal language, then a clean layout. About a minute.", "info", 10)
        else:
            self.note.say([(f"Fixing {name}…", "")], "A second or two a page. Your original stays as it is.", "info", 5)

        def work():
            from . import pdf_fix
            try:
                if legal:
                    r = pdf_fix.rewrite_pdf(path, self.engine, self.lock, ai=self.legal,
                                            progress=lambda s: self.bridge.ev.emit("pdf_progress", s))
                else:
                    r = pdf_fix.fix_pdf(path, self.engine, self.lock)
                r.update(legal=legal, name=name)
                self.bridge.ev.emit("pdf_done", r)
            except Exception as e:
                log.info("pdf fix failed: %s", e.__class__.__name__)
                self.bridge.ev.emit("pdf_done", {"error": str(e), "name": name})
        threading.Thread(target=work, daemon=True, name="inkling-pdf").start()

    def on_pdf_progress(self, s):
        self.note.say([(s, "")], "", "info", 40)

    def on_pdf_done(self, r):
        if r.get("error"):
            self.octo.set_mood("concerned", 5)
            self.note.say([(f"I couldn’t fix {r['name']}.", "")], r["error"][:160], "risk", 8)
            return
        try:
            os.startfile(r["out"])
        except OSError:
            pass
        self.octo.set_mood("proud", 5)
        where = os.path.dirname(r["out"])
        if r.get("legal"):
            log.info("pdf rewritten: %d paragraphs redrafted in %.0f s", r.get("redrafted", 0), r["seconds"])
            self.note.say([("Rewritten.", "bold")], f"{r.get('redrafted', 0)} paragraphs redrafted and the layout tidied. "
                          f"Saved as “{os.path.basename(r['out'])}” (the Word file is inside it, and next to it) in {where}.", "info", 12)
        else:
            risks = sum(1 for f in r["flags"] if f["sev"] == "risk")
            log.info("pdf fixed: %d fixes in %d paragraphs, %.1f s", len(r["fixes"]), r["blocks"], r["seconds"])
            extra = f" {len(r['noted'])} didn’t fit and are left as comments." if r.get("noted") else ""
            self.note.say([(f"{len(r['fixes'])} fixes in {r['seconds']:.1f} s.", "bold")],
                          f"Saved as “{os.path.basename(r['out'])}” in {where}. "
                          + (f"{risks} legal risk{'s' if risks != 1 else ''} highlighted in red. " if risks else "")
                          + extra + " Want it redrafted in legal language? Press Ctrl+Alt+L on it.", "risk" if risks else "info", 12)

    def _format_word(self):
        from .word_format import format_active_document
        try:
            msg = format_active_document(self.engine, self.lock)
            self.note.say([("Done.", "")], msg, "info", 7)
        except Exception:
            log.exception("word format failed")
            self.note.say([("Word didn’t let me in.", "")], "Make sure a document is open and not in a dialog, then try again.", "risk", 6)


def main():
    logging.basicConfig(filename=os.path.join(DATA, "inkling.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8", force=True)
    if not win.single_instance():
        return
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Inkling")
    ink = Inkling(app)
    ink.start()
    code = app.exec()
    ink.save()
    sys.exit(code)
