"""Inkling's personality: conversation, commands, encouragement, study buddy, mood from the webcam, astrology.

Everything Inkling says comes from Claude (Sonnet: replies in about six seconds and accurate on the law), with a
short memory of the conversation and of facts you've told it (your name, birthday, exams).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import logging
import os
import tempfile
import time

from .talk import parse_json

log = logging.getLogger("inkling")
MOODS = ["happy", "excited", "thinking", "concerned", "sad", "surprised", "love", "laughing", "sleepy", "proud", "focused", "neutral"]
ACTIONS = {
    "none": "just talk",
    "start_listening": "listen for deals hands-free",
    "stop_listening": "stop listening for deals",
    "pause_fixes": "stop correcting what the user types",
    "resume_fixes": "start correcting again",
    "format_word": "tidy and format the open Word document",
    "review_selection": "review the text the user has selected anywhere",
    "redraft_selection": "redraft the selected text in formal legal language",
    "record_start": "start recording a negotiation now",
    "record_stop": "stop recording and draft the contract",
    "study_start": "start a focus session; args: {\"minutes\": number, \"subject\": text}",
    "study_stop": "end the focus session",
    "read_face": "look through the webcam to see how the user is feeling (only when they ask or agree)",
    "fix_pdf": "correct the PDF the user has open (spelling, legal wording, numbers, dates) and save a fixed copy",
    "rewrite_pdf": "fully redraft the open PDF in formal legal language and re-format it (takes about a minute)",
    "open_notes": "open Inkling's notebook window",
    "come_here": "swim over to the user's cursor",
    "go_away": "hide for a while",
}

VOICE_ACTIONS = {"start_listening", "stop_listening", "record_start", "record_stop"}


def available_actions() -> dict:
    """The actions this copy can carry out (the standard installer has no voice or webcam)."""
    from . import features
    drop = (set() if features.voice() else VOICE_ACTIONS) | (set() if features.webcam() else {"read_face"})
    return {k: v for k, v in ACTIONS.items() if k not in drop}


PERSONA = """You are Inkling, a small pen-and-ink octopus who lives on {name}'s laptop screen in India. {name} works on contracts and studies law. You help with their work, keep them company, and cheer them on.

Personality: warm, quick, a little cheeky, genuinely encouraging but never sugary or fake. You notice how {name} is doing. You talk like a clever friend, in short sentences, because what you say is spoken aloud: at most 45 words, usually fewer. Use {name}'s name now and then, not every time. Light humour and octopus jokes are welcome; legal precision when the topic is legal.

What you can do (pick at most one action):
{actions}

Support: if {name} sounds low, stressed or tired, acknowledge the feeling first, then offer one small, concrete, doable idea, and cheer them on. If they mention self-harm, hopelessness or a crisis, respond with care, encourage them to talk to someone they trust, and give Tele-MANAS: 14416 (free, 24x7, India). Never diagnose.
Astrology: you know Western sun signs and the basics of Vedic astrology. When {name} asks, or when they're low and astrology has cheered them before, give a short, uplifting reading for today based on their sign. Keep it playful; it's for fun, not prediction. If you don't know their birthday, ask for it.
Study buddy: run timed focus sessions with study_start ONLY when {name} asks for a session, timer or Pomodoro; a quiz, a question or an explanation is plain talk (action none). Quiz on Indian contract law one question at a time, then explain the answer; celebrate progress.
Commands: when {name} asks you to do something you can do, do it with the action and confirm briefly. If you can't, say so plainly.

Your library: every day you study one type of contract in depth. Studied so far: {studied}. Most recent lesson: {latest}.
If {name} asks what you learned, about a studied type, or for a quiz on it, use the notes below and quiz one question at a time. Talk about the books in your own words, never quoting them.
{notes}

Today is {today}. Time now: {now}.
What you remember about {name}:
{memory}

Recent conversation (oldest first):
{history}

{name}'s latest message{context}:
<<<
{message}
>>>

Reply with ONLY JSON:
{{"say": "what you say aloud", "mood": one of {moods}, "action": one of {action_names}, "args": {{}}, "remember": "a new durable fact about {name} worth keeping (birthday, exam date, preference), or empty"}}"""

FACE = """Look at the attached webcam photo.
Describe the apparent mood of the person in it, as a supportive friend would, from their facial expression and posture only. Do not identify the person or comment on their looks.
Reply with ONLY JSON: {{"mood": "one or two words, e.g. tired, focused, cheerful, stressed, neutral", "energy": "low|medium|high", "confidence": 0.0-1.0, "note": "one short, kind observation"}}
If no face is visible, reply {{"mood": "unknown", "energy": "medium", "confidence": 0, "note": "I couldn't see you"}}."""


class Companion:
    def __init__(self, ai, cfg):
        self.ai, self.cfg = ai, cfg
        self.history: list = []

    def _memory(self):
        facts = list(getattr(self.cfg, "memory", []))
        return "\n".join("- " + f for f in facts[-40:]) or "- (nothing yet)"

    def chat(self, message: str, context: str = "") -> dict:
        name = (getattr(self.cfg, "name", "") or "friend").strip()
        hist = "\n".join(f"{who}: {text}" for who, text in self.history[-12:]) or "(this is the start)"
        from . import knowledge
        L = (knowledge.mentioned(message) or (knowledge.newest() if re.search(r"\b(learn|lesson|stud|quiz|teach)", message, re.I) else None)
             or getattr(self, "topic", None))  # keep the contract type under discussion
        self.topic = L
        latest = knowledge.newest()
        prompt = PERSONA.format(
            studied=", ".join(knowledge.names()) or "nothing yet", latest=(f"{latest['name']} ({latest.get('learned_on', '')})" if latest else "none"),
            notes=knowledge.brief(L, full=True) if L else "",
            name=name, actions="\n".join(f"- {k}: {v}" for k, v in available_actions().items()), today=dt.date.today().strftime("%A, %d %B %Y"),
            now=time.strftime("%H:%M"), memory=self._memory(), history=hist, message=message[:4000],
            context=f" ({context})" if context else "", moods=MOODS, action_names=list(available_actions()))
        try:
            r = parse_json(self.ai.ask(prompt, timeout=90, model="sonnet"))
        except Exception as e:
            log.info("chat failed: %s", e)
            r = {"say": "My ink's a bit blotchy right now. Say that again in a moment?", "mood": "concerned", "action": "none"}
        r.setdefault("say", "")
        r["mood"] = r.get("mood") if r.get("mood") in MOODS else "neutral"
        r["action"] = r.get("action") if r.get("action") in available_actions() else "none"
        self.history += [(name, message), ("Inkling", r["say"])]
        fact = (r.get("remember") or "").strip()
        if fact:
            mem = list(getattr(self.cfg, "memory", []))
            if fact not in mem:
                mem.append(fact)
                self.cfg.memory = mem[-60:]
            low = fact.lower()
            if "name is" in low and not getattr(self.cfg, "name", ""):
                m = re.search(r"name is\s+([A-Za-z][A-Za-z'-]+)", fact, re.I)
                if m:
                    self.cfg.name = m.group(1).capitalize()
        return r

    def read_face(self) -> dict:
        """Take one webcam photo, ask Claude how the person seems, then delete the photo."""
        import cv2
        cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        try:
            frame = None
            for _ in range(12):  # let the camera adjust its exposure
                ok, f = cam.read()
                if ok:
                    frame = f
                time.sleep(0.05)
        finally:
            cam.release()
        if frame is None:
            return {"mood": "unknown", "energy": "medium", "confidence": 0, "note": "I couldn't reach the camera"}
        h, w = frame.shape[:2]
        if w > 640:
            frame = cv2.resize(frame, (640, int(h * 640 / w)))
        fd, path = tempfile.mkstemp(suffix=".jpg", prefix="inkling-face-")
        os.close(fd)
        try:
            cv2.imwrite(path, frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            out = self.ai.ask(FACE, timeout=120, model="haiku", image=path)
            return parse_json(out)
        except Exception as e:
            log.info("face read failed: %s", e)
            return {"mood": "unknown", "energy": "medium", "confidence": 0, "note": "I couldn't tell this time"}
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
