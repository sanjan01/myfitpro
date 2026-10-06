"""Hands-free "Hey Groot".

A small browser component (groot_listener/index.html) keeps the microphone
open with the browser's own speech recognition (Chrome / Edge), waits for the
wake word "Hey Groot" and sends back only what was said after it, e.g.
"Hey Groot, I drank two glasses of water" -> "I drank two glasses of water".

Nothing is recorded or stored by MyFitPro until the wake word is heard; the
browser's speech service does the listening.
"""
import os

import streamlit.components.v1 as components

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "groot_listener")
_listener = components.declare_component("groot_listener", path=_DIR)

# Language the browser listens in (Groot itself answers in whatever language you use)
WAKE_LANGS = {
    "English (India)": "en-IN",
    "ಕನ್ನಡ": "kn-IN",
    "हिन्दी": "hi-IN",
    "தமிழ்": "ta-IN",
    "తెలుగు": "te-IN",
}


def listen(lang="en-IN", key="groot_wake", active=True):
    """Render the listener. Returns None, or the last command heard as
    {"text": str, "ts": int (ms, unique per command), "lang": str}."""
    if lang not in WAKE_LANGS.values():
        lang = "en-IN"
    return _listener(lang=lang, active=bool(active), key=key, default=None)


def new_command(value, last_ts):
    """The command text if `value` is a command we haven't handled yet, else None."""
    if not isinstance(value, dict):
        return None
    ts = value.get("ts")
    text = str(value.get("text") or "").strip()
    if ts is None or ts == last_ts or not text:
        return None
    return text[:500]
