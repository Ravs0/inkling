"""Watches what you type in the apps scope.py allows and corrects it at each word boundary.

Runs inside the keyboard hook. It keeps a short buffer of the current line,
and when you finish a word it runs the engine. If something should change, it
swallows your key, erases the changed tail with Backspace and types the fixed
text plus your key. Clicking, arrow keys or switching windows clear the buffer,
so it never edits text it hasn't seen you type.
"""
from __future__ import annotations

import threading
import time

from . import scope
from . import winio as win

BOUNDARY = set(" .,;:!?)]”’\"'")
NAV = {0x09, 0x1B, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E}
DIRECT_APPS = {"winword.exe"}
MODS = {0x10, 0x11, 0x12, 0x14, 0x5B, 0x5C, 0x90, 0x91, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5}


def _common_prefix(a: str, b: str) -> int:
    n = min(len(a), len(b))
    i = 0
    while i < n and a[i] == b[i]:
        i += 1
    return i


class Tracker:
    def __init__(self, engine, lock: threading.Lock, cfg, notify):
        self.engine, self.lock, self.cfg, self.notify = engine, lock, cfg, notify
        self.buf = ""
        self.line_start = False
        self.hwnd = None
        self.skip = False
        self.app = ""
        self.pid = 0
        self.title = None
        self.last = None
        self.seen_flags: set = set()
        self._typing_at = 0.0

    def reset(self, line_start=False):
        self.buf, self.line_start, self.last = "", line_start, None

    def on_mouse(self):
        self.reset(False)

    def on_key(self, vk: int, scan: int, flags: int) -> bool:
        fg = win.foreground()
        if fg != self.hwnd:
            self.hwnd = fg
            self.reset(False)
            self.app, self.pid = win.window_exe(fg)
            self.title = None
        title = win.window_title(fg)
        if title != self.title:  # a new window, or a browser switching tabs
            self.title = title
            skip = self.pid == win.OWN_PID or not scope.typing_allowed(
                self.app, title, getattr(self.cfg, "everywhere", False), getattr(self.cfg, "apps", scope.DEFAULT_APPS), self.cfg.excluded)
            if skip != self.skip:
                self.reset(False)
            self.skip = skip
        if self.cfg.paused or self.skip or vk in MODS:
            return False
        if self.app in DIRECT_APPS:
            # Word is edited directly through its automation interface (word_live.py), not by retyping.
            self.notify("word_key", {"enter": vk == win.VK_RETURN})
            return False
        if win.password_focus():
            self.reset(False)  # never keep or touch what goes into a password box
            return False
        ctrl, alt = win.down(win.VK_CONTROL), win.down(win.VK_MENU)
        if vk == win.VK_BACK:
            if ctrl or alt:
                self.reset()
                return False
            if self.last is not None:
                return self._revert()
            self.buf = self.buf[:-1]
            return False
        if vk in NAV:
            self.reset(False)
            return False
        if vk == win.VK_RETURN:
            if ctrl or alt:
                self.reset()
                return False
            swallowed = self._boundary("\n")
            self.reset(True)
            return swallowed
        if win.down(win.VK_LWIN) or win.down(win.VK_RWIN) or (ctrl and not alt):
            self.reset()
            return False
        ch = win.char_from_vk(vk, scan)
        if len(ch) != 1 or not ch.isprintable():
            if alt and not ctrl:
                self.reset()
            return False
        if ch in BOUNDARY and not (ch in ".,:" and self.buf[-1:].isdigit()):
            return self._boundary(ch)
        self.buf += ch
        self.last = None
        now = time.monotonic()
        if now - self._typing_at > 1.5:
            self._typing_at = now
            self.notify("typing", {"caret": win.caret_pos()})
        if len(self.buf) > 400:
            self.buf = self.buf[-300:]
            self.line_start = False
        return False

    def _boundary(self, ch: str) -> bool:
        typing = ch != "\n"
        full = self.buf + (ch if typing else "")
        if not full.strip():
            self.buf = full
            return False
        with self.lock:
            new, fixes = self.engine.fix_typed(full, self.line_start, typing)
            flags = self.engine.check(new) if ch in ".;\n" else []
        fresh = [f for f in flags if f["sev"] in ("risk", "check") and (f["rule"], f["match"][:40]) not in self.seen_flags]
        for f in fresh:
            self.seen_flags.add((f["rule"], f["match"][:40]))
        if new == full:
            self.buf, self.last = full, None
            if fresh:
                self.notify("flag", {"flags": fresh, "caret": win.caret_pos(), "app": self.app})
            return False
        have = self.buf  # what the app shows now; the boundary key hasn't reached it yet
        p = _common_prefix(have, new)
        win.replace_typed(len(have) - p, new[p:], enter=not typing)
        self.last = {"old": full, "new": new, "fixes": fixes} if (typing and fixes) else None
        self.buf = new if typing else ""
        if fixes or fresh:
            self.notify("fix", {"fixes": fixes, "flags": fresh, "caret": win.caret_pos(), "app": self.app})
        return True

    def _revert(self) -> bool:
        """Backspace straight after a fix puts your original text back and remembers not to change it."""
        last, self.last = self.last, None
        cur, old = last["new"], last["old"]
        p = _common_prefix(cur, old)
        win.replace_typed(len(cur) - p, old[p:])
        with self.lock:
            for f in last["fixes"]:
                self.engine.ignore.add(f.key)
        self.buf = old
        self.notify("reverted", {"fixes": last["fixes"], "caret": win.caret_pos()})
        return True
