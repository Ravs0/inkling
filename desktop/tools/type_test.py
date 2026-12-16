"""Types into a fresh Notepad tab with real-looking keystrokes, then reads the text back."""
import ctypes, ctypes.wintypes as wt, subprocess, sys, time
import win32clipboard
u = ctypes.WinDLL('user32')
import os
DELAY = float(os.environ.get('TYPE_DELAY', '0.03'))
class KI(ctypes.Structure): _fields_=[('wVk',wt.WORD),('wScan',wt.WORD),('dwFlags',wt.DWORD),('time',wt.DWORD),('ex',ctypes.c_size_t)]
class MI(ctypes.Structure): _fields_=[('a',wt.LONG),('b',wt.LONG),('c',wt.DWORD),('d',wt.DWORD),('e',wt.DWORD),('f',ctypes.c_size_t)]
class U(ctypes.Union): _fields_=[('ki',KI),('mi',MI)]
class IN(ctypes.Structure): _anonymous_=('u',); _fields_=[('type',wt.DWORD),('u',U)]
def key(vk, up=False):
    i=IN(type=1); i.ki=KI(vk, u.MapVirtualKeyW(vk,0), 2 if up else 0, 0, 0); arr=(IN*1)(i); u.SendInput(1, arr, ctypes.sizeof(IN))
def tap(vk, mods=()):
    for m in mods: key(m)
    key(vk); key(vk, True)
    for m in reversed(mods): key(m, True)
    time.sleep(DELAY)
def typ(s):
    for ch in s:
        if ch == '\n': tap(0x0D); continue
        r = u.VkKeyScanW(ord(ch)); vk = r & 0xff; sh = (r >> 8) & 1
        tap(vk, (0x10,) if sh else ())
u.GetForegroundWindow.restype = wt.HWND
def fg_class():
    b = ctypes.create_unicode_buffer(256); u.GetClassNameW(u.GetForegroundWindow(), b, 256); return b.value
WORD = '--word' in sys.argv
if not WORD:
    subprocess.Popen(['notepad.exe']); time.sleep(2.5)
    tap(0x4E, (0x11,)); time.sleep(1.0)   # Ctrl+N: our own new tab
if fg_class() != ('OpusApp' if WORD else 'Notepad'):
    print('ABORT: Notepad not in front:', fg_class()); sys.exit(1)
typ(sys.argv[1].replace('\n', '\n'))
time.sleep(2.0)
if WORD: sys.exit(0)
tap(0x41, (0x11,)); tap(0x43, (0x11,)); time.sleep(0.4)
win32clipboard.OpenClipboard(); txt = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT); win32clipboard.CloseClipboard()
print(repr(txt))
tap(0x2E); time.sleep(0.2); tap(0x57, (0x11,)); time.sleep(0.4)   # clear, close our tab
