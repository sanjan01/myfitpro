"""Groot on the Dashboard: an always-listening, Siri-style voice assistant.

The panel (groot_hud/index.html) runs in the browser: the orb, listening, and
playing Groot's voice. Groot is asleep after every sign-in and only reacts to
"Hey Groot"; once woken it listens continuously (no wake word needed) until
told to sleep or after 5 quiet minutes. It sends small events back to Python:

    {"type": "wake",  "text": "<said after Hey Groot, may be empty>", "lang": "en-IN", "ts": ...}
    {"type": "say",   "text": "...", "via": "always|wake|type", "lang": "en-IN", "ts": ...}
    {"type": "sleep", "auto": false, "ts": ...}        # "go to sleep", or idle (auto)
    {"type": "undo",  "reply": <id>, "i": <action>, "ts": ...}
    {"type": "nav",   "page": "...", "ts": ...}       # after Groot has finished speaking

Python does the work (Groot's tools, the database, the voice) without showing
anything — no spinners, no "Running…", no greyed-out page — and hands one
reply back. Background talk Groot decides isn't for it gets a silent reply.
"""
import base64
import os
import re
import time

import streamlit.components.v1 as components

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "groot_hud")
_hud = components.declare_component("groot_hud", path=_DIR)

# While Groot works, Streamlit would normally fade the page and show "Running…".
# On the Dashboard both are switched off, so Groot's work stays invisible.
HIDE_PROCESSING_CSS = """<style>
[data-testid="stStatusWidget"]{display:none !important}
[data-stale="true"]{opacity:1 !important;transition:none !important}
</style>"""

EVENT_TYPES = {"say", "wake", "sleep", "undo", "nav"}
MAX_TEXT = 500

_UNDO = re.compile(
    r"^(please\s+)?(undo|cancel|remove|delete|scratch)"
    r"(\s+(that|it|this|last|the\s+last(\s+(one|entry|log|thing))?|my\s+last(\s+(one|entry|log))?))?"
    r"(\s+please)?$")


def show(*, today=0.0, reply=None, awake=False, key="groot_hud"):
    """Render the panel. `today` is the share of today's goals done (0-1); `awake`
    says whether Groot has been woken this session. Returns the latest event (or None)."""
    return _hud(today=float(today or 0), reply=public_reply(reply), awake=bool(awake),
                key=key, default=None)


def public_reply(reply):
    """What the browser gets: no undo handles, and the audio only the first time."""
    if not reply:
        return None
    fresh = bool(reply.get("fresh"))
    return {"id": reply["id"], "user": reply.get("user"), "text": reply.get("text", ""),
            "nav": reply.get("nav"), "lang": reply.get("lang") or "en-IN", "fresh": fresh,
            "silent": bool(reply.get("silent")), "deepen": bool(reply.get("deepen")),
            "audio": reply.get("audio") if fresh else None,
            "actions": [{k: a.get(k) for k in ("summary", "ok", "undoable", "undone")}
                        for a in reply.get("actions", [])]}


def new_event(value, last_ts):
    """A cleaned event if `value` is one we haven't handled yet, else None."""
    if not isinstance(value, dict) or value.get("type") not in EVENT_TYPES:
        return None
    ts = value.get("ts")
    if ts is None or ts == last_ts:
        return None
    ev = {"type": value["type"], "ts": ts}
    if ev["type"] == "say":
        text = str(value.get("text") or "").strip()[:MAX_TEXT]
        if not text:
            return None
        ev.update(text=text, via=str(value.get("via") or "type"), lang=str(value.get("lang") or "en-IN"))
    elif ev["type"] == "wake":
        ev.update(text=str(value.get("text") or "").strip()[:MAX_TEXT], lang=str(value.get("lang") or "en-IN"))
    elif ev["type"] == "sleep":
        ev.update(auto=bool(value.get("auto")), lang=str(value.get("lang") or "en-IN"))
    elif ev["type"] == "undo":
        try:
            ev.update(reply=value["reply"], i=int(value["i"]))
        except (KeyError, TypeError, ValueError):
            return None
    elif ev["type"] == "nav":
        ev["page"] = str(value.get("page") or "")
        if not ev["page"]:
            return None
    return ev


def is_voice_undo(text):
    t = re.sub(r"[.!?,]", " ", str(text or "").lower())
    return bool(_UNDO.match(" ".join(t.split())))


def speech_b64(text, synthesize):
    """Groot's voice as (base64 MP3, engine), or (None, None) — the browser then uses its own voice."""
    try:
        audio, engine, _errors = synthesize(text)
    except Exception:
        return None, None
    return (base64.b64encode(audio).decode("ascii"), engine) if audio else (None, None)


def silent_reply():
    """Groot heard something not meant for it: change nothing, say nothing."""
    return {"id": int(time.time() * 1000), "user": None, "text": "", "actions": [], "nav": None,
            "lang": "en-IN", "fresh": True, "silent": True, "audio": None}


def make_reply(user, text, actions=(), *, nav=None, lang="en-IN", synthesize=None):
    acts = []
    for a in actions or []:
        acts.append({"summary": a.get("summary", ""), "ok": bool(a.get("ok")),
                     "undoable": bool(a.get("ok") and a.get("undo")) and not a.get("undone"),
                     "undone": bool(a.get("undone")), "handle": a.get("undo")})
    audio, engine = speech_b64(text, synthesize) if (synthesize and text) else (None, None)
    return {"id": int(time.time() * 1000), "user": user, "text": text or "", "actions": acts,
            "nav": nav, "lang": lang, "fresh": True, "audio": audio,
            "deepen": engine == "gTTS"}    # only a female voice there: the browser lowers it


def undo_action(reply, i, undo_fn):
    """Undo action i of `reply`. Returns (spoken text, actions for the new reply)."""
    acts = (reply or {}).get("actions") or []
    if not (0 <= i < len(acts)) or not acts[i].get("undoable") or acts[i].get("undone"):
        return "Hmm, there's nothing to undo there.", []
    a = acts[i]
    try:
        ok = undo_fn(a["handle"])
    except Exception:
        ok = False
    if not ok:
        return "Couldn't undo that one, looks like it's already gone.", []
    a["undone"], a["undoable"] = True, False
    return f"No problem, I took it off: {a['summary']}.", [{"summary": a["summary"], "ok": True, "undone": True}]


def undo_last(reply, undo_fn):
    acts = (reply or {}).get("actions") or []
    for i in range(len(acts) - 1, -1, -1):
        if acts[i].get("undoable") and not acts[i].get("undone"):
            return undo_action(reply, i, undo_fn)
    return "Nothing to undo right now, you haven't logged anything with me yet.", []


def _frac(a, b):
    try:
        return max(0.0, min(1.0, float(a) / float(b))) if b else 0.0
    except (TypeError, ValueError):
        return 0.0


def _weight_progress(weights, target):
    if weights is None or getattr(weights, "empty", True) or not target:
        return 0.0
    try:
        w = weights.copy()
        w["Date"] = w["Date"].astype(str)
        w = w.sort_values("Date")
        vals = [float(x) for x in w["Weight"] if x == x]
        start, now = vals[0], vals[-1]
    except Exception:
        return 0.0
    if start == target:
        return 1.0
    return max(0.0, min(1.0, (start - now) / (start - target)))


def hud_stats(facts, streak=0, eta=None, weights=None):
    """The numbers around the orb, all taken from what the app already computed."""
    f = facts or {}
    ps, ch = f.get("physiq_score"), f.get("physiq_change_7d")
    left = [{"key": "physiq", "label": "Physiq Score", "value": ps if ps is not None else "—", "unit": "/100",
             "frac": _frac(ps or 0, 100), "delta": (f"{ch:+d} this week" if ch else None)},
            {"key": "streak", "label": "Training streak", "value": int(streak or 0),
             "unit": "day" if streak == 1 else "days", "frac": _frac(streak or 0, 7), "done": (streak or 0) >= 7}]
    target = f.get("target_weight_kg")
    wlabel = "Weight"
    if target:
        wlabel = f"Target {target:g} kg"
        if eta and eta.get("status") == "on_track" and eta.get("date"):
            try:
                wlabel += f" by {eta['date']:%d %b}"
            except (TypeError, ValueError):
                pass
    left.append({"key": "weight", "label": wlabel,
                 "value": f"{f['latest_weight_kg']:g}" if f.get("latest_weight_kg") else "—", "unit": "kg",
                 "frac": _weight_progress(weights, target)})

    wg, wgoal = f.get("water_glasses_today", 0), f.get("water_goal_glasses", 8)
    wk, wkgoal = f.get("workouts_this_week", 0), f.get("weekly_workout_goal", 4)
    sl, slgoal = f.get("last_sleep_hours"), f.get("sleep_goal_hours", 8)
    cal, calgoal = f.get("calories_today", 0), f.get("calorie_goal")
    right = [{"key": "water", "label": "Glasses of water today", "value": wg, "unit": f"of {wgoal}",
              "frac": _frac(wg, wgoal), "done": wg >= wgoal},
             {"key": "workouts", "label": "Workouts this week", "value": wk, "unit": f"of {wkgoal}",
              "frac": _frac(wk, wkgoal), "done": wk >= wkgoal},
             {"key": "sleep", "label": "Sleep last night", "value": f"{sl:g}" if sl is not None else "—", "unit": "h",
              "frac": _frac(sl or 0, slgoal), "done": (sl or 0) >= slgoal},
             {"key": "calories", "label": f"Calories today of {calgoal:,}" if calgoal else "Calories today",
              "value": f"{cal:,}", "unit": "kcal", "frac": _frac(cal, calgoal) if calgoal else 0.0}]
    parts = [_frac(wg, wgoal), _frac(sl or 0, slgoal), 1.0 if f.get("trained_today") else 0.0]
    if calgoal:
        parts.append(_frac(cal, calgoal))
    return {"left": left, "right": right, "today": round(sum(parts) / len(parts), 3)}
