"""Windows plumbing: global keyboard/mouse hooks, hotkeys, synthetic typing, caret and window info."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import os
import queue
import threading
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
log = logging.getLogger("inkling")

MARK = 0x494E4B      # stamped on input we inject, so our own hook ignores it
MARK_END = 0x494E4C  # closes an injected correction; the hook swallows it
REPLAY = 0x494E4D    # your own keystrokes, held during a correction and replayed after it
PROBE = 0x494E4E     # watchdog probe: proves the hook is still installed
VK_SENTINEL = 0x88   # unassigned key code used for the closing event and probes
WM_REINSTALL = 0x8000 + 7
ULONG_PTR = ctypes.c_size_t
LRESULT = ctypes.c_ssize_t


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("flags", wt.DWORD), ("hwndActive", wt.HWND), ("hwndFocus", wt.HWND),
                ("hwndCapture", wt.HWND), ("hwndMenuOwner", wt.HWND), ("hwndMoveSize", wt.HWND),
                ("hwndCaret", wt.HWND), ("rcCaret", wt.RECT)]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.ToUnicodeEx.argtypes = [wt.UINT, wt.UINT, ctypes.POINTER(ctypes.c_ubyte), wt.LPWSTR, ctypes.c_int, wt.UINT, wt.HKL]
user32.GetKeyboardLayout.argtypes = [wt.DWORD]
user32.GetKeyboardLayout.restype = wt.HKL
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetForegroundWindow.restype = wt.HWND
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetKeyState.argtypes = [ctypes.c_int]
user32.GetKeyState.restype = ctypes.c_short
user32.SendInput.argtypes = [wt.UINT, ctypes.c_void_p, ctypes.c_int]
user32.GetGUIThreadInfo.argtypes = [wt.DWORD, ctypes.POINTER(GUITHREADINFO)]
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.GetClipboardSequenceNumber.restype = wt.DWORD
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
kernel32.CreateMutexW.restype = wt.HANDLE

VK_BACK, VK_TAB, VK_RETURN, VK_SHIFT, VK_CONTROL, VK_MENU, VK_CAPITAL = 0x08, 0x09, 0x0D, 0x10, 0x11, 0x12, 0x14
VK_LWIN, VK_RWIN = 0x5B, 0x5C
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x2, 0x4
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000

OWN_PID = os.getpid()


# ---------------------------------------------------------------- small queries
_MODS = {0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C, 0x10, 0x11, 0x12}
_GENERIC = {0x10: (0x10, 0xA0, 0xA1), 0x11: (0x11, 0xA2, 0xA3), 0x12: (0x12, 0xA4, 0xA5)}
_held_mods: set = set()   # modifier keys down, as the hook has seen them (in logical order)
_hooked = [False]


def down(vk: int) -> bool:
    if _hooked[0] and vk in _MODS:
        return any(v in _held_mods for v in _GENERIC.get(vk, (vk,)))
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def foreground() -> int:
    return user32.GetForegroundWindow() or 0


def window_pid_tid(hwnd):
    pid = wt.DWORD()
    tid = user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value, tid


def window_exe(hwnd) -> tuple[str, int]:
    pid, _ = window_pid_tid(hwnd)
    name = ""
    h = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if h:
        buf = ctypes.create_unicode_buffer(520)
        size = wt.DWORD(520)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            name = os.path.basename(buf.value).lower()
        kernel32.CloseHandle(h)
    return name, pid


def window_title(hwnd) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 2)
    user32.GetWindowTextW(hwnd, buf, n + 2)
    return buf.value


def window_class(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def password_focus() -> bool:
    """True when the keyboard focus in the foreground app is a classic Windows password box (ES_PASSWORD).
    Browser password fields aren't Windows controls; scope.py keeps Inkling off sign-in pages instead."""
    hwnd = foreground()
    if not hwnd:
        return False
    _, tid = window_pid_tid(hwnd)
    gi = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    if not user32.GetGUIThreadInfo(tid, ctypes.byref(gi)) or not gi.hwndFocus:
        return False
    if "edit" not in window_class(gi.hwndFocus).lower():
        return False
    return bool(user32.GetWindowLongPtrW(gi.hwndFocus, -16) & 0x20)  # GWL_STYLE, ES_PASSWORD


def caret_pos():
    """Screen position (physical pixels) of the text caret in the foreground app: (x, y, height) or None."""
    hwnd = foreground()
    if not hwnd:
        return None
    _, tid = window_pid_tid(hwnd)
    gi = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    if not user32.GetGUIThreadInfo(tid, ctypes.byref(gi)) or not gi.hwndCaret:
        return None
    rc = gi.rcCaret
    if rc.bottom - rc.top <= 0:
        return None
    pt = wt.POINT(rc.left, rc.top)
    user32.ClientToScreen(gi.hwndCaret, ctypes.byref(pt))
    return pt.x, pt.y, rc.bottom - rc.top


def clip_seq() -> int:
    return user32.GetClipboardSequenceNumber()


def set_foreground(hwnd) -> bool:
    return bool(user32.SetForegroundWindow(hwnd))


def make_no_activate(hwnd: int):
    """Stop a window stealing focus from the app you're typing in."""
    GWL_EXSTYLE, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW = -20, 0x08000000, 0x80
    style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)


def single_instance(name="Local\\InklingOctopusMutex") -> bool:
    kernel32.CreateMutexW(None, False, name)
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def char_from_vk(vk: int, scan: int) -> str:
    """Translate a key press into the character it types, using the foreground window's keyboard layout."""
    state = (ctypes.c_ubyte * 256)()
    for k in (VK_SHIFT, VK_CONTROL, VK_MENU, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5):  # uses the hook's view of modifiers
        if down(k):
            state[k] = 0x80
    if user32.GetKeyState(VK_CAPITAL) & 1:
        state[VK_CAPITAL] = 1
    _, tid = window_pid_tid(foreground())
    hkl = user32.GetKeyboardLayout(tid)
    buf = ctypes.create_unicode_buffer(8)
    n = user32.ToUnicodeEx(vk, scan, state, buf, 8, 0x4, hkl)  # 0x4: don't disturb dead-key state
    return buf.value[:n] if n > 0 else ""


# ---------------------------------------------------------------- injecting input
def _key(vk, up=False):
    i = INPUT(type=1)
    i.ki = KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP if up else 0, 0, MARK)
    return i


def _uni(unit, up=False):
    i = INPUT(type=1)
    i.ki = KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0), 0, MARK)
    return i


def _send(inputs):
    if not inputs:
        return
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


user32.VkKeyScanExW.argtypes = [wt.WCHAR, wt.HKL]
user32.VkKeyScanExW.restype = ctypes.c_short
user32.MapVirtualKeyExW.argtypes = [wt.UINT, wt.UINT, wt.HKL]
user32.MapVirtualKeyExW.restype = wt.UINT


def _vk(vk, hkl, up=False):
    i = INPUT(type=1)
    i.ki = KEYBDINPUT(vk, user32.MapVirtualKeyExW(vk, 0, hkl), KEYEVENTF_KEYUP if up else 0, 0, MARK)
    return i


def replace_typed(n_back: int, text: str, enter: bool = False):
    """Erase n_back characters before the caret, then type text (and Enter).

    Characters that need no modifier go as real key presses. Anything that
    would need Shift (capitals, brackets, curly quotes, ₹) goes as a Unicode
    'packet', spaced out because apps can misread bursts of them. Inkling never
    presses Shift itself, so it can't leave Shift stuck or trip Sticky Keys.
    A worker thread sends it all at a steady pace while the hook holds your
    own keystrokes and replays them afterwards, in order.
    """
    _, tid = window_pid_tid(foreground())
    hkl = user32.GetKeyboardLayout(tid)
    caps = bool(user32.GetKeyState(VK_CAPITAL) & 1)
    modded = any(down(m) for m in (0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5))
    steps = []
    for _ in range(n_back):
        steps.append(([_vk(VK_BACK, hkl), _vk(VK_BACK, hkl, True)], 0.008))
    for ch in text + ("\n" if enter else ""):
        if ch == "\n":
            steps.append(([_vk(VK_RETURN, hkl), _vk(VK_RETURN, hkl, True)], 0.004))
            continue
        r = user32.VkKeyScanExW(ch, hkl)
        plain = r != -1 and not (r >> 8) & 7 and not modded and not (caps and ch.isalpha())
        if plain:
            vk = r & 0xFF
            steps.append(([_vk(vk, hkl), _vk(vk, hkl, True)], 0.010))
            continue
        data = ch.encode("utf-16-le")
        ev = []
        for j in range(0, len(data), 2):
            unit = int.from_bytes(data[j:j + 2], "little")
            ev += [_uni(unit), _uni(unit, True)]
        steps.append(([], 0.020))
        steps.append((ev, 0.035))
    end = INPUT(type=1)
    end.ki = KEYBDINPUT(VK_SENTINEL, 0, KEYEVENTF_KEYUP, 0, MARK_END)
    steps.append(([end], 0.0))
    _pending[0] += 1
    _sent_at[0] = time.monotonic()
    _queue.put(steps)


def _sender():
    while True:
        steps = _queue.get()
        for inputs, delay in steps:
            _send(inputs)
            if delay:
                time.sleep(delay)


_pending = [0]  # corrections typed but not yet delivered; keystrokes arriving meanwhile are held and replayed
_sent_at = [0.0]
_queue: "queue.Queue" = queue.Queue()
threading.Thread(target=_sender, daemon=True, name="inkling-typist").start()


def release_modifiers():
    seq = [_key(vk, True) for vk in (VK_MENU, 0xA4, 0xA5, VK_SHIFT, 0xA0, 0xA1, VK_LWIN, VK_RWIN, VK_CONTROL, 0xA2, 0xA3) if down(vk)]
    _send(seq)


def ctrl_combo(vk: int):
    _send([_key(VK_CONTROL), _key(vk), _key(vk, True), _key(VK_CONTROL, True)])


# ---------------------------------------------------------------- hooks
class HookThread(threading.Thread):
    """Runs the low-level keyboard and mouse hooks and the global hotkeys on their own message loop."""

    def __init__(self, on_key, on_mouse, on_hotkey, hotkeys: dict):
        super().__init__(daemon=True, name="inkling-hooks")
        self.on_key, self.on_mouse, self.on_hotkey, self.hotkeys = on_key, on_mouse, on_hotkey, hotkeys
        self.tid = 0
        self.ready = threading.Event()
        self.failed_hotkeys: list[int] = []
        self.hk = self.hm = None
        self.probe_sent = 0.0
        self.probe_seen = 0.0
        self.reinstalls = 0
        self.last_key = 0.0

    # Windows silently removes a low-level hook that is ever too slow to answer.
    # The watchdog sends a harmless probe key every few seconds; if the hook
    # doesn't see it, the hook is put back.
    def probe(self):
        i = INPUT(type=1)
        i.ki = KEYBDINPUT(VK_SENTINEL, 0, KEYEVENTF_KEYUP, 0, PROBE)
        arr = (INPUT * 1)(i)
        # If Windows refuses the probe (lock screen, an admin window in front), it proves nothing: don't count it.
        if user32.SendInput(1, arr, ctypes.sizeof(INPUT)) == 1:
            self.probe_sent = time.monotonic()

    def hook_alive(self) -> bool:
        if self.probe_seen >= self.probe_sent or time.monotonic() - self.probe_sent < 1.5:
            self.misses = 0
            return True
        self.misses = getattr(self, "misses", 0) + 1
        return self.misses < 3  # three missed probes in a row (about 12 s) before reinstalling

    def request_reinstall(self, quiet=False):
        if self.tid:
            user32.PostThreadMessageW(self.tid, WM_REINSTALL, 1 if quiet else 0, 0)

    def idle_for(self) -> float:
        return time.monotonic() - self.last_key

    def _install(self, quiet=False):
        hmod = kernel32.GetModuleHandleW(None)
        for h in (self.hk, self.hm):
            if h:
                user32.UnhookWindowsHookEx(h)
        self.hk = user32.SetWindowsHookExW(13, self._kbproc, hmod, 0)
        self.hm = user32.SetWindowsHookExW(14, self._msproc, hmod, 0)
        if not self.hk:
            log.error("keyboard hook failed: %s", ctypes.get_last_error())
        _hooked[0] = bool(self.hk)
        _held_mods.clear()
        _pending[0] = 0
        if not quiet:
            log.info("keyboard hook installed: %s, mouse hook: %s", bool(self.hk), bool(self.hm))

    def _kb(self, code, wp, lp):
        if code != 0:
            return user32.CallNextHookEx(None, code, wp, lp)
        k = KBDLLHOOKSTRUCT.from_address(lp)
        extra = k.dwExtraInfo
        if extra == PROBE:
            self.probe_seen = time.monotonic()
            return 1
        if extra == MARK_END:
            _pending[0] = max(0, _pending[0] - 1)
            return 1
        if extra in (MARK, REPLAY):
            return user32.CallNextHookEx(None, code, wp, lp)
        self.last_key = time.monotonic()
        is_down = wp in (0x100, 0x104)
        if k.vkCode in _MODS:
            (_held_mods.add if is_down else _held_mods.discard)(k.vkCode)
        if _pending[0] > 0 and time.monotonic() - _sent_at[0] > 2.5:
            _pending[0] = 0  # never hold keys for long, whatever happened to a correction
        swallow = False
        if is_down:
            try:
                swallow = self.on_key(k.vkCode, k.scanCode, k.flags)
            except Exception:
                log.exception("key handler failed")
        if swallow:
            return 1
        if _pending[0] > 0:
            # A correction is still being typed: deliver this key behind it, in order.
            i = INPUT(type=1)
            i.ki = KEYBDINPUT(k.vkCode, k.scanCode, (0 if is_down else KEYEVENTF_KEYUP) | (k.flags & 1), 0, REPLAY)
            end = INPUT(type=1)
            end.ki = KEYBDINPUT(VK_SENTINEL, 0, KEYEVENTF_KEYUP, 0, MARK_END)
            _pending[0] += 1
            _sent_at[0] = time.monotonic()
            _queue.put([([i], 0.008), ([end], 0.0)])
            return 1
        return user32.CallNextHookEx(None, code, wp, lp)

    def _ms(self, code, wp, lp):
        if code == 0 and wp in (0x201, 0x204, 0x207):
            m = MSLLHOOKSTRUCT.from_address(lp)
            if m.dwExtraInfo != MARK:
                try:
                    self.on_mouse()
                except Exception:
                    log.exception("mouse handler failed")
        return user32.CallNextHookEx(None, code, wp, lp)

    def run(self):
        self.tid = kernel32.GetCurrentThreadId()
        self._kbproc, self._msproc = HOOKPROC(self._kb), HOOKPROC(self._ms)
        self._install()
        for hid, (mods, vk) in self.hotkeys.items():
            if not user32.RegisterHotKey(None, hid, mods | MOD_NOREPEAT, vk):
                self.failed_hotkeys.append(hid)
        if self.failed_hotkeys:
            log.warning("hotkeys already taken by another program: %s", self.failed_hotkeys)
        self.ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:  # WM_HOTKEY
                try:
                    self.on_hotkey(int(msg.wParam))
                except Exception:
                    log.exception("hotkey handler failed")
            elif msg.message == WM_REINSTALL:
                if msg.wParam:
                    if _pending[0] == 0:
                        self._install(quiet=True)
                    continue
                self.reinstalls += 1
                if self.reinstalls <= 3 or self.reinstalls % 50 == 0:
                    log.warning("keyboard hook not answering (sleep, lock screen or a slow moment); reinstalling (%d)", self.reinstalls)
                self._install(quiet=True)
        for hid in self.hotkeys:
            user32.UnregisterHotKey(None, hid)
        for h in (self.hk, self.hm):
            if h:
                user32.UnhookWindowsHookEx(h)

    def stop(self):
        if self.tid:
            user32.PostThreadMessageW(self.tid, 0x0012, 0, 0)  # WM_QUIT
