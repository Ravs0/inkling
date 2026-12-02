"""Inkling's speaking voice (Windows' Indian-English voices, on their own thread so nothing else waits)."""
from __future__ import annotations

import logging
import queue
import re
import threading

log = logging.getLogger("inkling")


class Voice:
    def __init__(self, name="Heera"):
        self.name = name
        self.q: queue.Queue = queue.Queue()
        self.on_speaking = None  # callback(bool)
        threading.Thread(target=self._run, daemon=True, name="inkling-voice").start()

    def say(self, text: str):
        text = re.sub(r"[*_#`]", "", text or "").strip()
        if text:
            while not self.q.empty():  # newest thought wins
                try:
                    self.q.get_nowait()
                except queue.Empty:
                    break
            self.q.put(text)

    def _run(self):
        import pythoncom
        import win32com.client as wc
        pythoncom.CoInitialize()
        voice = wc.Dispatch("SAPI.SpVoice")
        try:
            cat = wc.Dispatch("SAPI.SpObjectTokenCategory")
            cat.SetId(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices", False)
            toks = cat.EnumerateTokens()
            for i in range(toks.Count):
                if self.name in toks.Item(i).GetDescription():
                    voice.Voice = toks.Item(i)
                    break
        except Exception as e:
            log.info("voice selection failed, using the default voice: %s", e)
        voice.Rate = 1
        while True:
            text = self.q.get()
            try:
                if self.on_speaking:
                    self.on_speaking(True)
                safe = text.replace("&", "and").replace("<", "").replace(">", "")
                voice.Speak(f'<pitch middle="+3">{safe}</pitch>', 8)  # a touch brighter than the stock voice
            except Exception as e:
                log.info("speaking failed: %s", e)
            finally:
                if self.on_speaking:
                    self.on_speaking(False)
