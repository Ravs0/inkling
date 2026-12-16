"""Speaks commands with Windows voices, feeds the audio through the real Listener, and checks that
"Inkling, ..." wakes it (and ordinary speech does not), then sends each heard command to the companion.

Writes tests/wake-report.md.
"""
import os
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import numpy as np  # noqa: E402

from inkling import talk  # noqa: E402
from inkling.companion import Companion  # noqa: E402
from inkling.legal_ai import LegalVoice  # noqa: E402
from inkling.listen import Listener  # noqa: E402

# (voice, [(text, pause after in ms)], push-to-talk first?, expected action or None for "should stay quiet")
CASES = [
    ("Heera", [("Inkling, start a twenty five minute study session on contract law.", 2500)], False, "study_start"),
    ("Ravi", [("Hey Inkling, please format my Word document.", 2500)], False, "format_word"),
    ("David", [("Inkling.", 1500), ("Stop correcting my typing for a while.", 2500)], False, "pause_fixes"),
    ("Heera", [("Okay Inkling, start listening for deals in this meeting.", 2500)], False, "start_listening"),
    ("Ravi", [("We need to buy more ink for the printer before Monday.", 2500)], False, None),
    ("Heera", [("Let's get lunch at one, the canteen has biryani today.", 2500)], False, None),
    ("David", [("Come over here, little one.", 2500)], True, "come_here"),
]


def synth(path, voice_name, lines):
    from conversation_tests import onecore_voices
    import pythoncom
    import win32com.client as wc
    pythoncom.CoInitialize()
    vs = onecore_voices()
    voice = wc.Dispatch("SAPI.SpVoice")
    voice.Voice = next(v for k, v in vs.items() if voice_name in k)
    fmt = wc.Dispatch("SAPI.SpAudioFormat")
    fmt.Type = 18  # 16 kHz, 16-bit, mono
    stream = wc.Dispatch("SAPI.SpFileStream")
    stream.Format = fmt
    stream.Open(path, 3, False)
    voice.AudioOutputStream = stream
    voice.Speak('<silence msec="2000"/>', 8)
    for text, pause in lines:
        voice.Speak(text)
        voice.Speak(f'<silence msec="{pause}"/>', 8)
    stream.Close()


def main():
    ai = LegalVoice(on_result=lambda *a: None)

    class Cfg:
        name = "Nimisha"
        memory: list = []
    comp = Companion(ai, Cfg)
    rows, ok = [], 0
    tmp = tempfile.mkdtemp(prefix="inkling-wake-")
    for i, (vname, lines, ptt, want) in enumerate(CASES):
        path = os.path.join(tmp, f"{i}.wav")
        synth(path, vname, lines)
        audio = talk._read_wav(path)
        rng = np.random.default_rng(i)
        audio = audio + rng.normal(0, 0.002, len(audio))  # a little room noise
        samples = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
        events = []
        lis = Listener(ai, lambda k, d: events.append((k, d)), deals=False, background=False)
        if ptt:
            lis.arm(30)
        t0 = time.time()
        lis.feed(samples)
        while time.time() - t0 < 60 and [t for t in threading.enumerate() if t.name.startswith("Thread") and t.is_alive()]:
            time.sleep(0.3)
        cmds = [d for k, d in events if k == "command"]
        armed = any(k == "armed" and d for k, d in events)
        action, say = "-", ""
        if cmds:
            r = comp.chat(cmds[-1], "said aloud")
            action, say = r["action"], r["say"]
        good = (not cmds) if want is None else (bool(cmds) and action == want)
        ok += good
        heard = " / ".join(text for text, _ in lines)
        rows.append((good, vname, heard, ptt, armed, cmds, action, say))
        print(("PASS" if good else "FAIL"), vname, "| said:", heard, "| command:", cmds, "|", action, "|", say[:90])
    lines = ["# Inkling wake-word and voice-command tests", "",
             "Each line is spoken by a Windows voice into a 16 kHz recording with light room noise, run through the real Listener "
             "(the same code that listens to your microphone), and any command it hears is sent to Inkling's brain.", "",
             f"**{ok}/{len(CASES)} passed.**", "",
             "| | Voice | What was said | Push-to-talk | Heard as command | Action | Inkling replied |", "|---|---|---|---|---|---|---|"]
    for good, vname, heard, ptt, armed, cmds, action, say in rows:
        lines.append(f"| {'✅' if good else '❌'} | {vname} | {heard} | {'yes' if ptt else 'no'} | {' / '.join(cmds) or '(stayed quiet)'} | {action} | {say.replace('|', '/')} |")
    open(os.path.join(ROOT, "tests", "wake-report.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print(f"{ok}/{len(CASES)}")


if __name__ == "__main__":
    main()
