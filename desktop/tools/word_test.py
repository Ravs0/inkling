"""Types into a new, unsaved Word document with real-looking keystrokes, reads it back, closes it without saving."""
import os, subprocess, sys, time
import win32com.client as wc
word = wc.Dispatch('Word.Application'); word.Visible = True
doc = word.Documents.Add(); time.sleep(1.5)
doc.Activate(); word.Activate()
import win32gui, win32con, ctypes
hwnd = win32gui.FindWindow('OpusApp', None)
ctypes.windll.user32.keybd_event(0x12, 0, 0, 0); ctypes.windll.user32.keybd_event(0x12, 0, 2, 0)
win32gui.ShowWindow(hwnd, win32con.SW_SHOWMAXIMIZED); win32gui.SetForegroundWindow(hwnd); time.sleep(1.0)
r = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), 'type_test.py'), sys.argv[1], '--word'], capture_output=True, text=True)
time.sleep(0.5)
print(repr(doc.Content.Text))
print(r.stdout.strip()[:200], r.stderr.strip()[-300:])
doc.Close(SaveChanges=0)
