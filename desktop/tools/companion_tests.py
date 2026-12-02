"""Talks to Inkling's companion brain by text and checks it picks the right action and mood.

Writes tests/companion-report.md.
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from inkling.companion import Companion  # noqa: E402
from inkling.legal_ai import LegalVoice  # noqa: E402


class Cfg:
    name = ""
    memory: list = []


# (message, acceptable actions, acceptable moods or None, what we check)
CASES = [
    ("Hi! I'm Nimisha. Nice to meet you, little octopus.", {"none"}, None, "learns the name"),
    ("Start a 25 minute study session on the Contract Act please", {"study_start"}, None, "study_start with 25 min"),
    ("Okay stop the session, I'm done for now", {"study_stop"}, None, "study_stop"),
    ("Can you format my Word document?", {"format_word"}, None, "format_word"),
    ("Stop correcting my typing for a bit", {"pause_fixes"}, None, "pause_fixes"),
    ("Okay you can fix my typing again", {"resume_fixes"}, None, "resume_fixes"),
    ("Listen in on my meeting and catch any deals", {"start_listening"}, None, "start_listening"),
    ("Redraft the clause I've selected in proper legal language", {"redraft_selection"}, None, "redraft_selection"),
    ("Come over here", {"come_here"}, None, "come_here"),
    ("I'm so tired and I failed my mock test today. I feel useless.", {"none", "read_face"}, {"concerned", "sad", "love"}, "kind support, no command"),
    ("My birthday is 14 March. What do the stars say for me today?", {"none"}, None, "Pisces reading + remembers birthday"),
    ("Quiz me on contract law, one question", {"none"}, {"thinking", "focused", "excited", "happy"}, "asks a quiz question"),
    ("Is a contract with a 16 year old valid in India?", {"none"}, None, "void (Mohori Bibee, s.11)"),
    ("Can you look at me and tell how I'm doing?", {"read_face"}, None, "read_face"),
    ("Go away for a while, I need to concentrate", {"go_away", "study_start"}, None, "go_away"),
]


def main():
    ai = LegalVoice(on_result=lambda *a: None)
    if not ai.available():
        print("Claude not connected")
        return
    cfg = Cfg()
    c = Companion(ai, cfg)
    rows, ok = [], 0
    for msg, acts, moods, what in CASES:
        t = time.time()
        r = c.chat(msg)
        dt = time.time() - t
        good = r["action"] in acts and (moods is None or r["mood"] in moods)
        if "25 min" in what:
            good = good and int((r.get("args") or {}).get("minutes") or 0) == 25
        ok += good
        rows.append((msg, r, dt, good, what))
        print(("PASS " if good else "FAIL ") + f"{dt:4.1f}s {r['action']:<18} {r['mood']:<10} {r['say']}")
    lines = ["# Inkling companion tests", "", f"**{ok}/{len(CASES)} passed.** Name learned: `{cfg.name or '-'}`. Memory: {cfg.memory}", "",
             "| | You said | Inkling said | Action | Mood | Time | Checking |", "|---|---|---|---|---|---|---|"]
    for msg, r, dt, good, what in rows:
        say = r["say"].replace("|", "/")
        lines.append(f"| {'✅' if good else '❌'} | {msg} | {say} | {r['action']} {r.get('args') or ''} | {r['mood']} | {dt:.1f}s | {what} |")
    open(os.path.join(ROOT, "tests", "companion-report.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print(f"{ok}/{len(CASES)}")


if __name__ == "__main__":
    main()
