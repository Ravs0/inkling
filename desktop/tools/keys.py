"""Real-looking keystrokes for tests (not tagged as Inkling's own input, so Inkling treats them like your typing)."""
import ctypes
import ctypes.wintypes as wt
import os
import time

u = ctypes.WinDLL("user32")
u.GetForegroundWindow.restype = wt.HWND
DELAY = float(os.environ.get("TYPE_DELAY", "0.08"))


class KI(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("ex", ctypes.c_size_t)]


class MI(ctypes.Structure):
    _fields_ = [("a", wt.LONG), ("b", wt.LONG), ("c", wt.DWORD), ("d", wt.DWORD), ("e", wt.DWORD), ("f", ctypes.c_size_t)]


class U(ctypes.Union):
    _fields_ = [("ki", KI), ("mi", MI)]


class IN(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", U)]


def key(vk, up=False):
    i = IN(type=1)
    i.ki = KI(vk, u.MapVirtualKeyW(vk, 0), 2 if up else 0, 0, 0)
    arr = (IN * 1)(i)
    u.SendInput(1, arr, ctypes.sizeof(IN))


def tap(vk, mods=()):
    for m in mods:
        key(m)
    key(vk)
    key(vk, True)
    for m in reversed(mods):
        key(m, True)
    time.sleep(DELAY)


class LostFocus(Exception):
    pass


def typ(s, hwnd=None, pause_after=".\n", pause=0.9):
    """Type s. If hwnd is given, stop the moment that window isn't in front (so nothing lands in another app).
    Pauses briefly after sentences and lines, the way people do."""
    for ch in s:
        if hwnd and u.GetForegroundWindow() != hwnd:
            raise LostFocus()
        if ch == "\n":
            tap(0x0D)
            time.sleep(pause)
            continue
        r = u.VkKeyScanW(ord(ch))
        vk, sh = r & 0xFF, (r >> 8) & 1
        tap(vk, (0x10,) if sh else ())
        if ch in pause_after:
            time.sleep(pause)
