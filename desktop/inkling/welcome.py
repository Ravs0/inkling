"""The first-run welcome: what Inkling does, the licence key (or skip), and the switch for typing fixes."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QStyleFactory, QVBoxLayout, QWidget

from .panel import QSS

INTRO = ("I’m a small ink octopus who helps with contracts.<br><br>"
         "<b>As you type</b> in Word, Outlook, Notepad and Google Docs, I fix spelling, grammar and drafting: "
         "“will” to “shall” where a party has a duty, amounts as INR 1,50,000 (Indian Rupees One Lakh Fifty Thousand only), "
         "thirty (30) days, dates and defined terms. Press Backspace straight after a fix to undo it.<br><br>"
         "<b>Ctrl+Alt+F</b> formats the open Word document. <b>Ctrl+Alt+I</b> reviews any text you select. "
         "<b>Drop a PDF on me</b> and I fix it, keeping its look.<br><br>"
         "All of that works on this computer, without the internet.")


class Welcome(QWidget):
    """Emits `chosen` once, with {"typing": bool, "startup": bool, "licence": str} ("" = skipped)."""
    chosen = Signal(dict)

    def __init__(self, cfg, ask_licence: bool):
        super().__init__(None, Qt.Window | Qt.WindowStaysOnTopHint)
        self.cfg, self._sent = cfg, False
        self.setObjectName("panel")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setWindowTitle("Welcome to Inkling")
        fusion = QStyleFactory.create("Fusion")
        if fusion:
            self.setStyle(fusion)
        self.setStyleSheet(QSS)
        self.setMinimumWidth(460)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 16, 22, 18)
        v.setSpacing(10)
        t = QLabel("Welcome to Inkling")
        t.setObjectName("title")
        v.addWidget(t)
        intro = QLabel(INTRO)
        intro.setTextFormat(Qt.RichText)
        intro.setWordWrap(True)
        v.addWidget(intro)

        self.chk_typing = QCheckBox("Fix my typing as I type (Word, Outlook, Notepad, Google Docs)")
        self.chk_typing.setChecked(not cfg.paused)
        v.addWidget(self.chk_typing)
        hint = QLabel("You can switch this off any time: Ctrl+Alt+P, the Inkling icon by the clock, or Settings.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        hint.setContentsMargins(22, 0, 0, 0)
        v.addWidget(hint)
        self.chk_start = QCheckBox("Start Inkling when I sign in to Windows")
        self.chk_start.setChecked(bool(cfg.startup))
        v.addWidget(self.chk_start)

        self.licence = None
        buttons = QHBoxLayout()
        if ask_licence:
            lab = QLabel("<b>Licence key</b> (in your purchase email). It unlocks legal redrafting in formal language, "
                         "chat, drafting a contract from a conversation, and PDF rewrites, which use the Inkling AI service.")
            lab.setTextFormat(Qt.RichText)
            lab.setWordWrap(True)
            lab.setStyleSheet("margin-top:6px")
            v.addWidget(lab)
            self.licence = QLineEdit(cfg.licence or "")
            self.licence.setPlaceholderText("INK-XXXXXX-XXXXXX-XXXXXX-XXXXXX")
            self.licence.returnPressed.connect(self._activate)
            v.addWidget(self.licence)
            skip = QPushButton("Skip: use offline features")
            skip.clicked.connect(lambda: self._finish(""))
            go = QPushButton("Activate")
            go.setObjectName("primary")
            go.setDefault(True)
            go.clicked.connect(self._activate)
            buttons.addWidget(skip)
            buttons.addStretch(1)
            buttons.addWidget(go)
            later = QLabel("You can enter it later: click the octopus, then Settings.")
            later.setObjectName("hint")
            v.addWidget(later)
        else:
            go = QPushButton("Start")
            go.setObjectName("primary")
            go.setDefault(True)
            go.clicked.connect(lambda: self._finish(""))
            buttons.addStretch(1)
            buttons.addWidget(go)
        v.addLayout(buttons)

    def _activate(self):
        key = self.licence.text().strip() if self.licence is not None else ""
        if not key:
            self.licence.setFocus()
            self.licence.setPlaceholderText("Paste your licence key here, or choose Skip")
            return
        self._finish(key)

    def _finish(self, licence: str):
        if not self._sent:
            self._sent = True
            self.chosen.emit({"typing": self.chk_typing.isChecked(), "startup": self.chk_start.isChecked(), "licence": licence})
        self.close()

    def closeEvent(self, e):  # closing the window counts as "skip", keeping the switches as they are
        if not self._sent:
            self._sent = True
            self.chosen.emit({"typing": self.chk_typing.isChecked(), "startup": self.chk_start.isChecked(), "licence": ""})
        super().closeEvent(e)
