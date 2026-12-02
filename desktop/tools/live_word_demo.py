"""Live end-to-end test against the Inkling that is actually running.

Opens a NEW blank document in your running Word (none of your documents are touched), clicks into it,
types messy contract text with real keystrokes at a fast human pace, waits, then prints what Word ends
up containing. The test document is left open, unsaved, so you can look at it.
"""
import ctypes
import ctypes.wintypes as wt
import os
import sys
import time

import win32com.client as wc
import win32gui

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from keys import typ  # noqa: E402  (real-looking keystrokes, not tagged as Inkling's own)

ctypes.windll.user32.SetProcessDPIAware()
TEXT = sys.argv[1] if len(sys.argv) > 1 else ""


def click(x, y):
    u = ctypes.windll.user32
    sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)

    class MI(ctypes.Structure):
        _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("ex", ctypes.c_size_t)]

    class IN(ctypes.Structure):
        _fields_ = [("type", wt.DWORD), ("mi", MI), ("pad", ctypes.c_byte * 8)]
    ax, ay = int(x * 65535 / (sw - 1)), int(y * 65535 / (sh - 1))
    for flags in (0x8001, 0x8002, 0x8004):  # move, left down, left up (absolute)
        i = IN(type=0, mi=MI(ax, ay, 0, flags, 0, 0))
        u.SendInput(1, ctypes.byref(i), ctypes.sizeof(IN))
        time.sleep(0.05)


word = wc.GetActiveObject("Word.Application")
doc = word.Documents.Add()
name = doc.Name
time.sleep(1.5)
hwnd = None
for _ in range(20):
    found = []
    win32gui.EnumWindows(lambda h, _: found.append(h) if win32gui.GetClassName(h) == "OpusApp" and win32gui.GetWindowText(h).startswith(name) else None, None)
    if found:
        hwnd = found[0]
        break
    time.sleep(0.3)
if not hwnd:
    print("ABORT: couldn't find the new document's window")
    sys.exit(1)
from keys import key  # noqa: E402
win32gui.ShowWindow(hwnd, 3)  # maximise
for _ in range(3):
    key(0x87)  # a harmless F24 press makes this script the last input source, which Windows requires
    key(0x87, True)
    time.sleep(0.1)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass
    time.sleep(0.6)
    if ctypes.windll.user32.GetForegroundWindow() == hwnd:
        break
fg = ctypes.windll.user32.GetForegroundWindow()
if fg != hwnd:
    print("ABORT: the new document didn't come to the front:", win32gui.GetWindowText(fg))
    sys.exit(1)
from keys import LostFocus  # noqa: E402
u32 = ctypes.WinDLL("user32")
u32.GetForegroundWindow.restype = wt.HWND
try:
    typ(TEXT, hwnd=hwnd)
except LostFocus:
    print("STOPPED: the test document lost focus, so typing stopped before anything went elsewhere")
wait = float(os.environ.get("WAIT", "4"))  # longer when waiting for Claude's redrafts
last, stable = None, 0
end = time.time() + wait
while time.time() < end:
    time.sleep(3)
    now = doc.Content.Text
    stable = stable + 1 if now == last else 0
    last = now
    if wait > 10 and stable >= 8:  # nothing changed for ~24 s: redrafting has finished
        break
for i in range(1, doc.Paragraphs.Count + 1):
    p = doc.Paragraphs(i)
    rng = p.Range
    print(ascii(rng.Text.rstrip("\r"))[:150], "| font", rng.Font.Name, "| bold", rng.Font.Bold, "| align", p.Format.Alignment)
print("DOC", name)
