"""Inkling's notebook: recent fixes, selection reviews and settings."""
from __future__ import annotations

import html
import os
import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QScrollArea, QStyleFactory, QTabWidget, QTextEdit,
                               QVBoxLayout, QWidget)

from . import features
from .engine import GROUPS

QSS = """
QWidget#panel { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #d9f5f0,stop:1 #e6eafa); }
QLabel, QCheckBox { color: #173637; font-family: 'Segoe UI'; font-size: 10pt; }
QLabel#title { font-family: 'Georgia'; font-size: 20pt; font-weight: bold; }
QLabel#status { color: #4A6460; }
QLabel.hint, QLabel#hint { color: #4A6460; font-size: 9pt; }
QTabWidget::pane { border: 1px solid #CFDEDA; border-radius: 12px; background: rgba(255,255,255,205); top: -1px; }
QTabBar::tab { background: transparent; padding: 10px 12px; color: #4A6460; font-family: 'Segoe UI'; font-size: 10pt; font-weight: 600; border: 0; }
QTabBar::tab:selected { color: #173637; border-bottom: 3px solid #086C61; }
QPushButton { background: rgba(255,255,255,205); border: 1px solid #BECFCB; border-radius: 7px; padding: 7px 12px; color: #173637; font-family: 'Segoe UI'; }
QPushButton:hover { background: #E4F3EF; }
QPushButton:disabled { color: #A79F8E; border-color: #CFC6B2; }
QPushButton#primary { background: #086C61; color: #FFFFFF; border-color: #173637; }
QPushButton#primary:hover { background: #07564E; }
QPushButton#link { border: 0; background: transparent; color: #086C61; padding: 0; text-align: left; }
QPushButton#link:hover { text-decoration: underline; }
QTextEdit, QLineEdit, QComboBox { background: #FAFCFB; border: 1px solid #CFDEDA; border-radius: 4px; color: #173637; padding: 4px; }
QTextEdit:focus, QLineEdit:focus, QComboBox:focus, QPushButton:focus { border: 1px solid #0C8577; }
QTextEdit { font-family: 'Cambria', 'Georgia'; font-size: 11pt; }
QListWidget { background: transparent; border: 0; }
QListWidget::item { border-bottom: 1px dashed #CFDEDA; }
QListWidget::item:selected { background: transparent; }
QScrollArea { border: 0; background: rgba(255,255,255,205); }
QWidget#sheet { background: rgba(255,255,255,205); }
QLabel { background: transparent; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 2px; }
QScrollBar::handle:vertical { background: #BACDC6; border-radius: 3px; min-height: 28px; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { height: 0; background: none; }
QScrollBar:horizontal { height: 0; }
QCheckBox::indicator { width: 13px; height: 13px; border: 1.5px solid #173637; border-radius: 3px; background: #FAFCFB; }
QCheckBox::indicator:checked { background: #173637; border: 1.5px solid #173637; }
"""


class Panel(QWidget):
    workspace_requested = Signal()
    paste_requested = Signal(str)
    settings_changed = Signal()
    forget_requested = Signal()
    quit_requested = Signal()
    startup_toggled = Signal(bool)
    format_requested = Signal()
    connect_requested = Signal()
    record_toggled = Signal()
    pdf_requested = Signal(str, bool)
    chat_sent = Signal(str)
    listen_toggled = Signal(bool)
    talk_file = Signal(str)

    def __init__(self, cfg, engine, lock):
        super().__init__(None, Qt.Window | Qt.WindowStaysOnTopHint)
        self.cfg, self.engine, self.lock = cfg, engine, lock
        self.setObjectName("panel")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setWindowTitle("Inkling")
        self.setWindowOpacity(0.96)
        fusion = QStyleFactory.create("Fusion")
        if fusion:
            self.setStyle(fusion)
        pal = QPalette()
        for role, col in ((QPalette.Window, "#EDF3F0"), (QPalette.Base, "#FAFCFB"), (QPalette.AlternateBase, "#FFFFFF"),
                          (QPalette.WindowText, "#173637"), (QPalette.Text, "#173637"), (QPalette.Button, "#FFFFFF"),
                          (QPalette.ButtonText, "#173637"), (QPalette.Highlight, "#173637"), (QPalette.HighlightedText, "#FFFFFF"),
                          (QPalette.PlaceholderText, "#8A8170")):
            pal.setColor(role, QColor(col))
        self.setPalette(pal)
        self.setStyleSheet(QSS)
        self.resize(510, 640)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(8)
        head = QHBoxLayout()
        t = QLabel("Inkling")
        t.setObjectName("title")
        head.addWidget(t)
        head.addStretch(1)
        self.status = QLabel()
        self.status.setObjectName("status")
        head.addWidget(self.status)
        workspace = QPushButton("Workspace")
        workspace.setToolTip("Open your local drafts in the browser")
        workspace.setObjectName("primary")
        workspace.clicked.connect(lambda: self.workspace_requested.emit())
        head.addSpacing(10)
        head.addWidget(workspace)
        lay.addLayout(head)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self._build_fixes()
        self._build_review()
        self._build_chat()
        self._build_talk()
        self._build_settings()
        self.refresh_status()

    # ------------------------------------------------------------ fixes
    def _build_fixes(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(10, 10, 10, 10)
        self.fix_hint = QLabel("Fixes made while you type appear here. Press Backspace straight after a fix to undo it.")
        self.fix_hint.setObjectName("hint")
        self.fix_hint.setWordWrap(True)
        v.addWidget(self.fix_hint)
        self.fix_list = QListWidget()
        self.fix_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        v.addWidget(self.fix_list, 1)
        self.tabs.addTab(w, "Fixes")

    def add_fixes(self, fixes, app="", flags=()):
        for f in fixes:
            self._add_row(f"<span style='color:#8A8170;text-decoration:line-through'>{html.escape(f.before)}</span>"
                          f" &rarr; <b>{html.escape(f.after)}</b>", f"{html.escape(f.why)} · {html.escape(app)} · {time.strftime('%H:%M')}", f.key)
        for fl in flags:
            self._add_row(f"<b style='color:#8E2A1E'>{html.escape(fl['title'])}</b>",
                          html.escape(fl["detail"]), None)
        while self.fix_list.count() > 200:
            self.fix_list.takeItem(self.fix_list.count() - 1)

    def _add_row(self, top, sub, key):
        row = QWidget()
        h = QVBoxLayout(row)
        h.setContentsMargins(4, 6, 4, 6)
        h.setSpacing(2)
        a = QLabel(top)
        a.setWordWrap(True)
        a.setTextFormat(Qt.RichText)
        b = QLabel(sub)
        b.setObjectName("hint")
        b.setWordWrap(True)
        h.addWidget(a)
        h.addWidget(b)
        if key:
            btn = QPushButton("Don’t make this fix again")
            btn.setObjectName("link")
            btn.setCursor(Qt.PointingHandCursor)

            def never(_=False, key=key, btn=btn):
                with self.lock:
                    self.engine.ignore.add(key)
                btn.setText("Won’t fix this again")
                btn.setEnabled(False)
                self.settings_changed.emit()
            btn.clicked.connect(never)
            h.addWidget(btn, 0, Qt.AlignLeft)
        item = QListWidgetItem()
        item.setSizeHint(row.sizeHint())
        self.fix_list.insertItem(0, item)
        self.fix_list.setItemWidget(item, row)

    # ------------------------------------------------------------ review
    def _build_review(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(10, 10, 10, 10)
        self.rev_src = QLabel("Select text anywhere (Word, a PDF, a browser, email) and press Ctrl+Alt+I. "
                              "Inkling reads it, corrects it and lists anything legal to check.")
        self.rev_src.setObjectName("hint")
        self.rev_src.setWordWrap(True)
        v.addWidget(self.rev_src)
        prow = QHBoxLayout()
        b_fix = QPushButton("Fix a PDF…")
        b_fix.setToolTip("Corrects the PDF itself in about a second a page, keeping its look. Saves a copy next to it.")
        b_fix.clicked.connect(lambda: self._pick_pdf(False))
        b_law = QPushButton("Legal rewrite of a PDF…")
        b_law.setToolTip("Redrafts it in formal legal language with Claude and re-formats it (about a minute). "
                         "Saves a PDF with the editable Word file inside, plus the Word file.")
        b_law.clicked.connect(lambda: self._pick_pdf(True))
        prow.addWidget(b_fix)
        prow.addWidget(b_law)
        prow.addStretch(1)
        v.addLayout(prow)
        self.rev_text = QTextEdit()
        self.rev_text.setPlaceholderText("The corrected text will appear here.")
        v.addWidget(self.rev_text, 3)
        row = QHBoxLayout()
        self.btn_paste = QPushButton("Paste back over selection")
        self.btn_paste.setObjectName("primary")
        self.btn_paste.clicked.connect(lambda: self.paste_requested.emit(self.rev_text.toPlainText()))
        self.btn_copy = QPushButton("Copy")
        self.btn_copy.clicked.connect(self._copy)
        row.addWidget(self.btn_paste)
        row.addWidget(self.btn_copy)
        row.addStretch(1)
        v.addLayout(row)
        self.rev_notes = QLabel()
        self.rev_notes.setObjectName("sheet")
        self.rev_notes.setWordWrap(True)
        self.rev_notes.setTextFormat(Qt.RichText)
        self.rev_notes.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(self.rev_notes)
        sc.setFrameShape(QFrame.NoFrame)
        v.addWidget(sc, 2)
        self.btn_paste.setEnabled(False)
        self.tabs.addTab(w, "Review")

    def _pick_pdf(self, legal):
        from PySide6.QtWidgets import QFileDialog
        start = os.path.join(os.path.expanduser("~"), "Downloads")
        path, _ = QFileDialog.getOpenFileName(self, "Choose the PDF", start, "PDF files (*.pdf)")
        if path:
            self.pdf_requested.emit(path, legal)

    def _copy(self):
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.clipboard().setText(self.rev_text.toPlainText())
        self.btn_copy.setText("Copied")

    def show_review(self, app, corrected, fixes, flags, can_paste=True):
        self.rev_src.setText(f"From {app or 'the selected text'} · {len(fixes)} fix{'es' if len(fixes) != 1 else ''}, "
                             f"{len(flags)} thing{'s' if len(flags) != 1 else ''} to check. Edit below if you like, then paste it back.")
        self.rev_text.setPlainText(corrected)
        self.btn_copy.setText("Copy")
        self.btn_paste.setEnabled(can_paste)
        sev = {"risk": ("Risk", "#8E2A1E"), "check": ("Check", "#8A5A0C"), "fill": ("Fill in", "#4B3F8F")}
        parts = []
        if flags:
            parts.append("<p style='margin:6px 0 2px'><b>To check</b></p>")
            for f in flags:
                lab, col = sev[f["sev"]]
                quote = f" <i style='color:#4A6460'>“{html.escape(f['match'][:90])}”</i>" if f.get("match") else ""
                parts.append(f"<p style='margin:4px 0'><b style='color:{col}'>{lab}: {html.escape(f['title'])}</b>{quote}<br>"
                             f"<span style='color:#4A4436'>{html.escape(f['detail'])}</span></p>")
        if fixes:
            parts.append("<p style='margin:10px 0 2px'><b>Fixed</b></p>")
            for x in fixes[:80]:
                parts.append(f"<p style='margin:2px 0'><span style='color:#8A8170;text-decoration:line-through'>{html.escape(x.before)}</span>"
                             f" &rarr; <b>{html.escape(x.after)}</b> <span style='color:#4A6460'>· {html.escape(x.why)}</span></p>")
        self.rev_notes.setText("".join(parts) or "<p style='color:#4A6460'>Nothing to change. Nice.</p>")
        self.tabs.setCurrentIndex(1)

    # ------------------------------------------------------------ chat with Inkling
    def _build_chat(self):
        from PySide6.QtWidgets import QTextBrowser
        w = QWidget()
        w.setObjectName("sheet")
        v = QVBoxLayout(w)
        v.setContentsMargins(10, 10, 10, 10)
        self.chat_log = QTextBrowser()
        self.chat_log.setOpenExternalLinks(False)
        self.chat_log.setStyleSheet("QTextBrowser { background: #FAFCFB; border: 1px solid #CFDEDA; border-radius: 12px; padding: 6px; font-size: 10.5pt; }")
        how = ("Talk to me: type here, press <b>Ctrl+Alt+K</b> and speak, or just say <b>“Inkling, …”</b> while I’m listening. "
               if features.voice() else "Talk to me: type here. ")
        self.chat_log.setHtml("<p style='color:#4A6460'>" + how + "Ask me to start a focus session, quiz you on contract law, "
                              "format your document, read your stars, or just chat. (Needs your licence key.)</p>")
        v.addWidget(self.chat_log, 1)
        row = QHBoxLayout()
        self.chat_in = QLineEdit()
        self.chat_in.setPlaceholderText("Say something to Inkling…")
        self.chat_in.returnPressed.connect(self._send_chat)
        send = QPushButton("Send")
        send.setObjectName("primary")
        send.clicked.connect(self._send_chat)
        row.addWidget(self.chat_in, 1)
        row.addWidget(send)
        v.addLayout(row)
        self.tabs.addTab(w, "Chat")

    def _send_chat(self):
        t = self.chat_in.text().strip()
        if t:
            self.chat_in.clear()
            self.chat_sent.emit(t)

    def chat_add(self, who, text):
        if not who:  # internal prompts (timers, webcam) aren't shown as if you'd typed them
            return
        col = "#086C61" if who == "Inkling" else "#173637"
        self.chat_log.append(f"<p style='margin:6px 0'><b style='color:{col}'>{html.escape(who)}:</b> {html.escape(text)}</p>")

    # ------------------------------------------------------------ conversation → contract
    def _build_talk(self):
        w = QWidget()
        w.setObjectName("sheet")
        v = QVBoxLayout(w)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(8)
        if features.voice():
            intro = QLabel("Record your negotiation (or pick an audio or transcript file). Inkling transcribes it, drafts the "
                           "contract you agreed, checks it against Indian law, and opens it in Word with its notes as comments.")
        else:
            intro = QLabel("Pick the transcript of a negotiation (.txt, .vtt, .srt or .docx, e.g. from Teams or Zoom). Inkling drafts "
                           "the contract you agreed, checks it against Indian law, and opens it in Word with its notes as comments.")
        intro.setObjectName("hint")
        intro.setWordWrap(True)
        v.addWidget(intro)
        v.addWidget(QLabel("You (person or company)"))
        self.talk_me = QLineEdit(getattr(self.cfg, "me", ""))
        self.talk_me.setPlaceholderText("e.g. Brightline Analytics Private Limited")
        v.addWidget(self.talk_me)
        v.addWidget(QLabel("The other side"))
        self.talk_them = QLineEdit(getattr(self.cfg, "them", ""))
        self.talk_them.setPlaceholderText("e.g. Meera Iyer")
        v.addWidget(self.talk_them)
        for e in (self.talk_me, self.talk_them):
            e.editingFinished.connect(self._talk_names)
        row = QHBoxLayout()
        self.btn_record = QPushButton("●  Record (Ctrl+Alt+R)")
        self.btn_record.setObjectName("primary")
        self.btn_record.clicked.connect(self.record_toggled.emit)
        self.btn_file = QPushButton("Use a file…" if features.voice() else "Choose a transcript…")
        self.btn_file.clicked.connect(self._pick_file)
        if features.voice():
            row.addWidget(self.btn_record)
        else:
            self.btn_record.hide()
            self.btn_file.setObjectName("primary")
        row.addWidget(self.btn_file)
        row.addStretch(1)
        v.addLayout(row)
        self.talk_status = QLabel("Tell the other side before you record." if features.voice() else "Needs your licence key.")
        self.talk_status.setObjectName("hint")
        self.talk_status.setWordWrap(True)
        v.addWidget(self.talk_status)
        v.addStretch(1)
        self.tabs.addTab(w, "Deals")

    def _talk_names(self):
        self.cfg.me, self.cfg.them = self.talk_me.text().strip(), self.talk_them.text().strip()
        self.settings_changed.emit()

    def _pick_file(self):
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(self, "Conversation audio or transcript", os.path.expanduser("~"),
                                              features.AUDIO_FILTER if features.voice() else features.TRANSCRIPT_FILTER)
        if path:
            self._talk_names()
            self.talk_file.emit(path)

    def set_recording(self, on: bool):
        self.btn_record.setText("■  Stop and draft the contract" if on else "●  Record (Ctrl+Alt+R)")

    # ------------------------------------------------------------ settings
    def _build_settings(self):
        w = QWidget()
        w.setObjectName("sheet")
        v = QVBoxLayout(w)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(6)
        self.chk_typing = QCheckBox("Fix as I type")
        self.chk_typing.setChecked(not self.cfg.paused)
        self.chk_typing.toggled.connect(self._typing)
        v.addWidget(self.chk_typing)
        self.chk_every = QCheckBox("…in every app, not just Word, Outlook, Notepad, WordPad and Google Docs or Word in a browser "
                                   "(chats and personal email will get contract wording too)")
        self.chk_every.setChecked(getattr(self.cfg, "everywhere", False))
        self.chk_every.toggled.connect(lambda b: (setattr(self.cfg, "everywhere", b), self.settings_changed.emit()))
        self.chk_every.setStyleSheet("margin-left:22px")
        v.addWidget(self.chk_every)
        self.chk_roam = QCheckBox("Let the octopus roam freely")
        self.chk_roam.setChecked(self.cfg.roam)
        self.chk_roam.toggled.connect(lambda b: (setattr(self.cfg, "roam", b), self.settings_changed.emit()))
        v.addWidget(self.chk_roam)
        self.chk_notes = QCheckBox("Show handwritten notes beside it")
        self.chk_notes.setChecked(self.cfg.notes)
        self.chk_notes.toggled.connect(lambda b: (setattr(self.cfg, "notes", b), self.settings_changed.emit()))
        v.addWidget(self.chk_notes)
        from .legal_ai import service_url
        ai = "the Inkling AI service" if (service_url() or features.installed()) else "Claude"
        self.chk_legal = QCheckBox("Redraft each finished Word paragraph in formal legal language "
                                   f"(sends the paragraph and nearby text to {ai}; needs your licence key)")
        self.chk_legal.setChecked(getattr(self.cfg, "legal", False))
        self.chk_legal.toggled.connect(lambda b: (setattr(self.cfg, "legal", b), self.settings_changed.emit()))
        v.addWidget(self.chk_legal)
        if service_url():  # sold copies: AI features run through the Inkling AI service with a licence key
            row = QHBoxLayout()
            row.addWidget(QLabel("Licence key"))
            self.licence = QLineEdit(getattr(self.cfg, "licence", ""))
            self.licence.setPlaceholderText("INK-XXXXXX-XXXXXX-XXXXXX-XXXXXX")
            self.licence.editingFinished.connect(lambda: (setattr(self.cfg, "licence", self.licence.text().strip()),
                                                          self.settings_changed.emit()))
            row.addWidget(self.licence, 1)
            self.btn_connect = QPushButton("Check")
            self.btn_connect.clicked.connect(lambda: (setattr(self.cfg, "licence", self.licence.text().strip()),
                                                      self.settings_changed.emit(), self.connect_requested.emit()))
            row.addWidget(self.btn_connect)
            v.addLayout(row)
            self.licence_status = QLabel("Needed for legal redrafting, chat, contract drafting and PDF rewrites. "
                                         "Spelling, grammar, formatting and PDF fixing work without it.")
            self.licence_status.setWordWrap(True)
            self.licence_status.setStyleSheet("color:#5A5850; margin-left:2px")
            v.addWidget(self.licence_status)
        elif features.installed():  # an installed copy built without a service address (the build normally refuses this)
            self.licence_status = QLabel("AI features aren’t set up in this copy. Spelling, grammar, formatting and PDF fixing work.")
            self.licence_status.setWordWrap(True)
            v.addWidget(self.licence_status)
        else:  # developer machine, running from source: the Claude command-line tool
            self.btn_connect = QPushButton("Connect Claude (one-time sign-in for legal redrafting)")
            self.btn_connect.clicked.connect(self.connect_requested.emit)
            v.addWidget(self.btn_connect)
        self.chk_listen = QCheckBox(f"Listen for deals through the microphone (red dot on the octopus; "
                                    f"conversations that mention money are sent to {ai})")
        self.chk_listen.setChecked(getattr(self.cfg, "listen", False))
        self.chk_listen.toggled.connect(self.listen_toggled.emit)
        if features.voice():
            v.addWidget(self.chk_listen)
        self.chk_speak = QCheckBox("Speak replies aloud")
        self.chk_speak.setChecked(getattr(self.cfg, "speak", True))
        self.chk_speak.toggled.connect(lambda b: (setattr(self.cfg, "speak", b), self.settings_changed.emit()))
        v.addWidget(self.chk_speak)
        self.chk_face = QCheckBox("Check in on my mood through the webcam once a day (announced first)")
        self.chk_face.setChecked(getattr(self.cfg, "face", False))
        self.chk_face.toggled.connect(lambda b: (setattr(self.cfg, "face", b), self.settings_changed.emit()))
        if features.webcam():
            v.addWidget(self.chk_face)
        if not (features.voice() and features.webcam()):
            note = QLabel(features.VOICE_MISSING)
            note.setObjectName("hint")
            note.setWordWrap(True)
            v.addWidget(note)
        self.chk_start = QCheckBox("Start Inkling when I sign in to Windows")
        self.chk_start.setChecked(self.cfg.startup)
        self.chk_start.toggled.connect(self.startup_toggled.emit)
        v.addWidget(self.chk_start)
        ink = QHBoxLayout()
        ink.addWidget(QLabel("Ink"))
        self.ink = QComboBox()
        for k, lab in (("iron", "Iron-gall black"), ("sepia", "Sepia"), ("indigo", "Indigo")):
            self.ink.addItem(lab, k)
        self.ink.setCurrentIndex(max(0, self.ink.findData(self.cfg.ink)))
        self.ink.currentIndexChanged.connect(lambda _: (setattr(self.cfg, "ink", self.ink.currentData()), self.settings_changed.emit()))
        ink.addWidget(self.ink, 1)
        v.addLayout(ink)
        lab = QLabel("What to fix")
        lab.setStyleSheet("font-weight:600; margin-top:6px")
        v.addWidget(lab)
        self.group_boxes = {}
        for g, (name, desc) in GROUPS.items():
            c = QCheckBox(name)
            c.setChecked(self.engine.on.get(g, True))
            c.toggled.connect(lambda b, g=g: self._group(g, b))
            v.addWidget(c)
            d = QLabel(desc)
            d.setObjectName("hint")
            d.setWordWrap(True)
            d.setContentsMargins(22, 0, 0, 4)
            v.addWidget(d)
        lab = QLabel("Fix typing in these apps (program names, comma separated)")
        lab.setStyleSheet("font-weight:600; margin-top:6px")
        lab.setWordWrap(True)
        v.addWidget(lab)
        self.apps = QLineEdit(", ".join(sorted(getattr(self.cfg, "apps", ()))))
        self.apps.editingFinished.connect(self._apps)
        v.addWidget(self.apps)
        lab = QLabel("Never fix typing in these apps, even with “every app” on")
        lab.setStyleSheet("font-weight:600; margin-top:6px")
        lab.setWordWrap(True)
        v.addWidget(lab)
        self.excl = QLineEdit(", ".join(sorted(self.cfg.excluded)))
        self.excl.editingFinished.connect(self._excl)
        v.addWidget(self.excl)
        keys = QLabel("<b>Shortcuts</b><br>Ctrl+Alt+I  review the selected text (works on PDFs too)<br>"
                      "Ctrl+Alt+F  format the open Word document, or the selected text elsewhere; on an open PDF, fix the PDF<br>"
                      "Ctrl+Alt+L  redraft the selected text in formal legal language; on an open PDF, a full legal rewrite<br>"
                      "Drop a PDF on the octopus to have it fixed<br>"
                      + ("Ctrl+Alt+R  record a negotiation; press again to draft the contract<br>"
                         "Ctrl+Alt+K  talk to Inkling (or say “Inkling, …” while it listens)<br>" if features.voice() else "")
                      + "Ctrl+Alt+P  pause or resume fixing as you type<br>"
                      "Ctrl+Alt+O  call the octopus to your mouse<br>"
                      "Backspace right after a fix  undo it<br>Drag the octopus to move it; double-click it to make it stay or roam")
        keys.setTextFormat(Qt.RichText)
        keys.setWordWrap(True)
        keys.setStyleSheet("margin-top:6px; color:#3B3A36")
        v.addWidget(keys)
        row = QHBoxLayout()
        b1 = QPushButton("Forget fixes I said no to")
        b1.clicked.connect(self.forget_requested.emit)
        b2 = QPushButton("Quit Inkling")
        b2.clicked.connect(self.quit_requested.emit)
        row.addWidget(b1)
        row.addStretch(1)
        row.addWidget(b2)
        v.addLayout(row)
        v.addStretch(1)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(w)
        self.tabs.addTab(sc, "Settings")

    def _typing(self, on):
        self.cfg.paused = not on
        self.refresh_status()
        self.settings_changed.emit()

    def _group(self, g, on):
        with self.lock:
            self.engine.on[g] = on
        self.settings_changed.emit()

    def set_licence_status(self, text):
        if hasattr(self, "licence_status"):
            self.licence_status.setText(text)

    def _apps(self):
        self.cfg.apps = {x.strip().lower() for x in self.apps.text().split(",") if x.strip()}
        self.settings_changed.emit()

    def _excl(self):
        self.cfg.excluded = {x.strip().lower() for x in self.excl.text().split(",") if x.strip()}
        self.settings_changed.emit()

    def refresh_status(self):
        self.status.setText("Paused" if self.cfg.paused else "Fixing as you type")
        if self.chk_typing.isChecked() == self.cfg.paused:
            self.chk_typing.blockSignals(True)
            self.chk_typing.setChecked(not self.cfg.paused)
            self.chk_typing.blockSignals(False)
