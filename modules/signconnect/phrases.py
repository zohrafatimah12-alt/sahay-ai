"""Phrases for Text to Sign and the Quick Communication board.

Text to Sign only shows demonstrations that really exist: the nine isolated-sign clips from the INCLUDE dataset
(AI4Bharat, CC BY 4.0), each labelled by its dataset folder. Nothing is generated or invented, and there is no
sentence translation: a sentence is split into the phrases that have a clip, and the rest is reported as having none.
"""
import re

from config import settings

# what a typed phrase may look like -> the dataset sign whose clip is shown. Only wordings that mean the same thing.
ALIASES = {
    "hello": "Hello", "how are you": "How are you", "alright": "Alright", "all right": "Alright",
    "thank you": "Thank you", "thanks": "Thank you", "pleased": "Pleased", "good morning": "Good Morning",
    "good afternoon": "Good afternoon", "good evening": "Good evening", "good night": "Good night",
}

QUICK = ["I need help.", "I need water.", "I am hungry.", "I am not feeling well.", "Please call my family.",
         "I need assistance.", "Yes.", "No.", "Thank you.", "Please wait."]


def words(text):
    return re.findall(r"[a-z']+", text.lower())


def plan(text):
    """[(phrase as typed, sign label or None)] in order. Longest alias first, so "good morning" is not just "good"."""
    toks, out, i = words(text), [], 0
    keys = sorted(ALIASES, key=lambda k: -len(k.split()))
    while i < len(toks):
        for k in keys:
            n = len(k.split())
            if toks[i:i + n] == k.split():
                out.append((" ".join(toks[i:i + n]), ALIASES[k]))
                i += n
                break
        else:
            out.append((toks[i], None))
            i += 1
    return out


def clip_for(label):
    for ext in (".mp4", ".mov"):
        p = settings.VIDEOS / f"{label}{ext}"
        if p.exists():
            return p
    return None
