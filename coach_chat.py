"""
coach_chat.py — MyFitPro Phase 8 (Multimodal AI Coach: text, image, voice)

One conversational coach the user can reach three ways — typing, attaching a
photo, or speaking — that answers from the user's OWN MyFitPro data:

- build_user_context(): a compact, factual summary of what the app knows
  (profile, goals, workouts, weight trend + prediction, Physiq Score, this
  week's AI Coach focus, recent form checks). It's shown to the user in the UI
  too, so it's always clear what the coach is basing answers on.
- chat_reply(): a real multi-turn Gemini call (system instruction + recent
  history + the new turn, which may include inline images and/or audio).
- Voice in: the recording is sent to Gemini as audio; the model returns a
  "YOU SAID:" transcript line followed by the answer (parse_voice_reply()).
- Voice out: read_aloud_html() uses the browser's built-in speech synthesis —
  no extra API calls or quota, works on phones, and picks an Indian-language
  voice from the script of the reply (Kannada / Hindi / Tamil / Telugu).
"""

import base64
import html
import json
import re
import time
import urllib.error
import urllib.request

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent"
OFF_TOPIC_REPLY = "I'm your fitness coach, so I can only help with workouts, nutrition, and fitness questions!"
HISTORY_TURNS = 10  # recent messages sent for context (images are not re-sent)

SYSTEM_TEMPLATE = """You are MyFitPro's AI fitness coach, talking with {name} inside their private fitness-tracking app.

SCOPE: fitness, exercise, workouts, nutrition, sleep, recovery, physique, and the user's own MyFitPro data below. \
For anything else (general chit-chat, coding, news, questions about you, etc.) reply with exactly: "{off_topic}"

PHOTOS the user attaches may show:
- a meal or food label: give rough calorie and protein estimates as RANGES (e.g. "about 450-600 kcal") and say they \
are visual estimates — never a falsely precise number;
- gym equipment: what it is, how to use it, which muscles it works;
- the user mid-exercise: visible technique cues only (no joint angles in degrees, no invented rep counts);
- their physique: encouraging, constructive, never negative about body size, no medical claims.
If a photo isn't fitness-related, say so briefly and offer to help with fitness instead.

VOICE: when the user's message is an audio recording, begin your reply with exactly one line \
"YOU SAID: <what they said, verbatim, in the language they spoke>", then a blank line, then your answer.

LANGUAGE: reply in the same language the user wrote or spoke (e.g. English, Kannada, Hindi, Tamil, Telugu).

DATA: use ONLY the numbers in USER DATA below when talking about their progress. If something isn't there, say you \
don't have it yet and suggest which page to log it on — never guess or invent stats.

SAFETY: no medical diagnoses. For pain, injury, or medical conditions, recommend seeing a doctor or physiotherapist.

LENGTH: concise — 2-5 sentences, or a short list when steps genuinely help.

USER DATA (from their MyFitPro logs, as of {today}):
{context}"""


class QuotaError(Exception):
    """Gemini rate limit / quota exhausted (HTTP 429)."""


# ---------------------------------------------------------------------------
# What the coach knows
# ---------------------------------------------------------------------------

def _fmt(x, nd=1):
    return f"{x:.{nd}f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x)


def build_user_context(profile, goals, workouts=None, weights=None, streak=None, twin_result=None,
                       weight_forecast=None, week_plan=None, form_history=None, today=None):
    """Returns a list of short factual lines. Every input is optional and
    missing data is simply left out (the system prompt tells the model to say
    it doesn't know rather than guess)."""
    import pandas as pd

    lines = []
    p = profile or {}
    bits = [f"goal: {p['goal']}" if p.get("goal") else None,
            f"fitness level: {p['fitness_level']}" if p.get("fitness_level") else None,
            f"age {p['age']}" if p.get("age") else None,
            p.get("gender")]
    bits = [b for b in bits if b]
    if bits:
        lines.append("Profile: " + ", ".join(bits) + ".")

    g = goals or {}
    gbits = []
    if g.get("target_weight"):
        gbits.append(f"target weight {_fmt(float(g['target_weight']))} kg")
    if g.get("weekly_workout_goal"):
        gbits.append(f"{int(g['weekly_workout_goal'])} workouts/week")
    if g.get("daily_calories_goal"):
        gbits.append(f"{int(g['daily_calories_goal'])} kcal/day")
    if g.get("daily_sleep_goal"):
        gbits.append(f"{_fmt(float(g['daily_sleep_goal']))} h sleep/night")
    if g.get("height_cm"):
        gbits.append(f"height {_fmt(float(g['height_cm']))} cm")
    if gbits:
        lines.append("Goals: " + ", ".join(gbits) + ".")

    if workouts is not None and not workouts.empty and "Date" in workouts.columns:
        w = workouts.copy()
        w["Date"] = pd.to_datetime(w["Date"], errors="coerce")
        w = w.dropna(subset=["Date"]).sort_values("Date")
        if not w.empty:
            now = pd.Timestamp(today) if today is not None else pd.Timestamp.today().normalize()
            last7 = w[w["Date"] >= now - pd.Timedelta(days=7)]["Date"].dt.date.nunique()
            last = w.iloc[-1]
            last_txt = f"{last.get('Exercise', 'workout')} on {last['Date']:%d %b}"
            s = f", current streak {streak} day(s)" if streak is not None else ""
            lines.append(f"Workouts: {len(w)} logged in total, {last7} workout day(s) in the last 7 days{s}; "
                         f"most recent: {last_txt}.")

    if weights is not None and not weights.empty and "Weight" in weights.columns:
        ww = weights.copy()
        ww["Date"] = pd.to_datetime(ww["Date"], errors="coerce")
        ww["Weight"] = pd.to_numeric(ww["Weight"], errors="coerce")
        ww = ww.dropna().sort_values("Date")
        if not ww.empty:
            lw = ww.iloc[-1]
            lines.append(f"Latest logged weight: {_fmt(float(lw['Weight']))} kg on {lw['Date']:%d %b %Y}.")
    if weight_forecast and weight_forecast.get("ok"):
        f = weight_forecast
        e = f["end"]
        lines.append(f"Weight trend: {f['slope_per_week']:+.2f} kg/week; projected {e['Mean']:.1f} kg by "
                     f"{e['Date']:%d %b} (likely {e['Low']:.1f}-{e['High']:.1f} kg).")

    if twin_result and twin_result.get("physiq_score") is not None:
        subs = twin_result.get("sub_scores", {})
        parts = [f"{k} {v:.0f}" for k, v in subs.items() if v is not None]
        lines.append(f"Physiq Score: {twin_result['physiq_score']:.0f}/100" +
                     (f" (sub-scores: {', '.join(parts)})." if parts else "."))

    if week_plan is not None:
        try:
            focus = week_plan["FocusArea"]
            if focus:
                lines.append(f"This week's AI Coach focus area: {focus}.")
        except (KeyError, TypeError):
            pass

    if form_history is not None and not form_history.empty:
        recent = form_history.head(3)
        checks = [f"{r['Exercise']} - {r['Rating']} ({r['Date']})" for _, r in recent.iterrows()]
        lines.append("Recent form checks: " + "; ".join(checks) + ".")

    return lines


def system_instruction(name, context_lines, today):
    context = "\n".join(f"- {l}" for l in context_lines) if context_lines else "- (no data logged yet)"
    return SYSTEM_TEMPLATE.format(name=name or "the user", off_topic=OFF_TOPIC_REPLY, today=today, context=context)


# ---------------------------------------------------------------------------
# Gemini call
# ---------------------------------------------------------------------------

def history_to_contents(messages, max_turns=HISTORY_TURNS):
    """Converts stored chat messages to Gemini `contents`. Past photos are not
    re-sent (the model's earlier reply already describes them), which keeps
    every request small and quota-friendly. Starts on a user turn."""
    recent = messages[-max_turns:]
    while recent and recent[0]["role"] != "user":
        recent = recent[1:]
    contents = []
    for m in recent:
        text = m.get("text") or ""
        if m["role"] == "user":
            notes = []
            if m.get("images"):
                notes.append(f"[attached {len(m['images'])} photo(s)]")
            if m.get("voice"):
                notes.append("[spoke this by voice]")
            text = " ".join(notes + [text]).strip() or "[empty message]"
        contents.append({"role": "user" if m["role"] == "user" else "model", "parts": [{"text": text}]})
    return contents


def new_turn_parts(text=None, images=None, audio=None, audio_mime="audio/wav"):
    """images: list of (bytes, mime). audio: bytes or None."""
    parts = []
    if text:
        parts.append({"text": text})
    for data, mime in images or []:
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}})
    if audio:
        parts.append({"inline_data": {"mime_type": audio_mime, "data": base64.b64encode(audio).decode()}})
        if not text:
            parts.append({"text": "(The user asked this by voice — follow the VOICE instruction.)"})
    if not parts:
        raise ValueError("Nothing to send.")
    return parts


def chat_reply(history_contents, parts, system_text, api_key, attempts=4, timeout=60):
    payload = json.dumps({
        "system_instruction": {"parts": [{"text": system_text}]},
        "contents": history_contents + [{"role": "user", "parts": parts}],
    }).encode()
    req = urllib.request.Request(GEMINI_URL, data=payload, method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": api_key})
    last_error = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                result = json.loads(r.read())
            cand = (result.get("candidates") or [{}])[0]
            texts = [p.get("text", "") for p in cand.get("content", {}).get("parts", []) if p.get("text")]
            if not texts:
                reason = cand.get("finishReason") or result.get("promptFeedback", {}).get("blockReason") or "empty"
                raise ValueError(f"The coach couldn't answer that one (reason: {reason}). Try rephrasing.")
            return "".join(texts).strip()
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise QuotaError("The AI is getting a lot of requests right now — please wait a minute and try again.")
            last_error = e
            if e.code < 500:
                raise
        except ValueError:
            raise
        except Exception as e:  # timeouts, connection resets
            last_error = e
        if attempt < attempts - 1:
            time.sleep(min(2 ** (attempt + 1), 15))
    raise last_error


def parse_voice_reply(reply):
    """Splits 'YOU SAID: ...' off the top of a voice reply.
    Returns (transcript or None, answer)."""
    m = re.match(r"\s*\**\s*YOU SAID\s*:\s*\**\s*(.+?)\s*(?:\n\s*\n|\n|$)(.*)", reply, re.IGNORECASE | re.DOTALL)
    if not m:
        return None, reply.strip()
    transcript = m.group(1).strip().strip('"“”').strip()
    answer = m.group(2).strip()
    return (transcript or None), (answer or reply.strip())


# ---------------------------------------------------------------------------
# Voice out (browser speech synthesis)
# ---------------------------------------------------------------------------

_SCRIPTS = [
    (re.compile(r"[ಀ-೿]"), "kn-IN"),   # Kannada
    (re.compile(r"[ऀ-ॿ]"), "hi-IN"),   # Devanagari (Hindi)
    (re.compile(r"[஀-௿]"), "ta-IN"),   # Tamil
    (re.compile(r"[ఀ-౿]"), "te-IN"),   # Telugu
]


def speech_lang(text):
    for pattern, lang in _SCRIPTS:
        if pattern.search(text or ""):
            return lang
    return "en-IN"


def plain_text_for_speech(md):
    t = re.sub(r"```.*?```", " ", md or "", flags=re.S)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[*_`#>|]+", "", t)
    t = re.sub(r"^\s*[-•]\s+", "", t, flags=re.M)
    return re.sub(r"\s+", " ", t).strip()


def read_aloud_html(text, label="🔊 Read aloud"):
    """A self-contained button (for st.components.v1.html) that speaks `text`
    with the browser's speech synthesis. Text is JSON-encoded so quotes,
    newlines, and '</script>' in a reply can't break out of the script.

    Hardened against Chrome/Edge speech quirks: a stuck/paused queue is reset
    (cancel + resume) before speaking; the utterance is kept referenced so it
    can't be garbage-collected mid-speech; long text is split into sentences
    (online voices cut off after ~15 s); local voices are preferred because
    online ones can fail silently; and if speech hasn't started within 4 s (even if the
    browser claims to be 'speaking'), or errors, the button says so instead of sitting on "Stop" in silence."""
    spoken = plain_text_for_speech(text)
    payload = json.dumps(spoken).replace("</", "<\\/")
    lang = json.dumps(speech_lang(spoken))
    lbl = json.dumps(label)
    return f"""
<button id="say" style="background:#1A1A1A;color:#EEE;border:1px solid #333;border-radius:8px;
  padding:6px 14px;font:14px sans-serif;cursor:pointer">{html.escape(label)}</button>
<script>
const text = {payload}, lang = {lang}, LABEL = {lbl};
const btn = document.getElementById("say");
let active = false, timer = null;
window.__mfpUtterances = [];
function done(msg) {{
  active = false; clearTimeout(timer);
  btn.textContent = msg || LABEL;
}}
function pickVoice(s) {{
  const vs = (s.getVoices && s.getVoices()) || [];
  const norm = v => (v.lang || "").replace("_", "-");
  const base = lang.slice(0, 2);
  return vs.find(v => norm(v) === lang && v.localService) || vs.find(v => norm(v) === lang)
      || vs.find(v => norm(v).startsWith(base) && v.localService) || vs.find(v => norm(v).startsWith(base)) || null;
}}
function chunks(t) {{
  if (t.length <= 180) return [t];
  const parts = t.match(/[^.!?।]+[.!?।]*\\s*/g) || [t];
  const out = []; let cur = "";
  for (const p of parts) {{
    if ((cur + p).length > 180 && cur) {{ out.push(cur.trim()); cur = ""; }}
    cur += p;
  }}
  if (cur.trim()) out.push(cur.trim());
  return out;
}}
btn.onclick = () => {{
  const s = window.speechSynthesis;
  if (!s || typeof SpeechSynthesisUtterance === "undefined") {{ done("Speech not supported in this browser"); return; }}
  if (active) {{ s.cancel(); done(); return; }}
  try {{ s.cancel(); if (s.resume) s.resume(); }} catch (e) {{}}
  const voice = pickVoice(s), parts = chunks(text);
  let started = false;
  active = true; btn.textContent = "⏹ Stop";
  parts.forEach((part, i) => {{
    const u = new SpeechSynthesisUtterance(part);
    u.lang = voice ? voice.lang : lang;
    if (voice) u.voice = voice;
    u.volume = 1; u.rate = 1;
    u.onstart = () => {{ started = true; }};
    u.onerror = e => {{ if (e && e.error !== "interrupted" && e.error !== "canceled") done("⚠️ Couldn't speak (" + (e.error || "error") + ") — tap to retry"); }};
    if (i === parts.length - 1) u.onend = () => done();
    window.__mfpUtterances.push(u);
    s.speak(u);
  }});
  timer = setTimeout(() => {{
    if (active && !started) {{ s.cancel(); done("🔇 No sound? Check volume, then tap again"); }}
  }}, 4000);
}};
if (window.speechSynthesis && speechSynthesis.getVoices) speechSynthesis.getVoices();
</script>"""


# ---------------------------------------------------------------------------
# Server-side speech (reliable "Read aloud")
# ---------------------------------------------------------------------------
# The browser's own speech engine (read_aloud_html above) can sit silently in
# some Edge/Chrome setups. These helpers synthesize an MP3 on the server and
# play it with a normal audio player instead. Two free engines, tried in order:
#   1. edge-tts  — Microsoft neural voices, incl. Indian English & languages
#   2. gTTS      — Google Translate's voice
# Results are cached per text so pressing the button again costs nothing.

EDGE_VOICES = {"en-IN": "en-IN-NeerjaNeural", "kn-IN": "kn-IN-SapnaNeural", "hi-IN": "hi-IN-SwaraNeural",
               "ta-IN": "ta-IN-PallaviNeural", "te-IN": "te-IN-ShrutiNeural"}
GTTS_LANGS = {"en-IN": ("en", "co.in"), "kn-IN": ("kn", "com"), "hi-IN": ("hi", "com"),
              "ta-IN": ("ta", "com"), "te-IN": ("te", "com")}
MAX_SPEECH_CHARS = 1500

# Groot speaks with a deep, unhurried male voice: male neural voices, pitched well down and slowed
GROOT_VOICES = {"en-IN": "en-IN-PrabhatNeural", "kn-IN": "kn-IN-GaganNeural", "hi-IN": "hi-IN-MadhurNeural",
                "ta-IN": "ta-IN-ValluvarNeural", "te-IN": "te-IN-MohanNeural"}
GROOT_PITCH = "-12Hz"   # deep, but still a natural, relaxed voice
GROOT_RATE = "+0%"


def _edge_tts(text, lang, timeout=25, voices=None, pitch="+0Hz", rate="+0%"):
    import asyncio
    import edge_tts

    voices = voices or EDGE_VOICES

    async def run():
        audio = bytearray()
        comm = edge_tts.Communicate(text, voices.get(lang, voices["en-IN"]), pitch=pitch, rate=rate)
        async for chunk in comm.stream():
            if chunk.get("type") == "audio":
                audio.extend(chunk["data"])
        return bytes(audio)

    return asyncio.run(asyncio.wait_for(run(), timeout))


def _gtts(text, lang):
    import io
    from gtts import gTTS
    code, tld = GTTS_LANGS.get(lang, GTTS_LANGS["en-IN"])
    buf = io.BytesIO()
    gTTS(text, lang=code, tld=tld).write_to_fp(buf)
    return buf.getvalue()


SPEECH_ENGINES = [("edge-tts", _edge_tts), ("gTTS", _gtts)]


def _edge_tts_groot(text, lang):
    return _edge_tts(text, lang, voices=GROOT_VOICES, pitch=GROOT_PITCH, rate=GROOT_RATE)


# gTTS has only a female voice; the browser deepens it when it is the fallback
GROOT_SPEECH_ENGINES = [("edge-tts", _edge_tts_groot), ("gTTS", _gtts)]


def synthesize_groot(text):
    """Groot's voice. Same result shape as synthesize_speech."""
    return synthesize_speech(text, engines=GROOT_SPEECH_ENGINES)


def synthesize_speech(text, engines=None):
    """Returns (mp3_bytes, engine_name, errors). mp3_bytes is None if every
    engine failed; errors lists 'engine: reason' for each failure."""
    spoken = plain_text_for_speech(text)[:MAX_SPEECH_CHARS]
    if not spoken:
        return None, None, ["nothing to read"]
    lang = speech_lang(spoken)
    errors = []
    for name, fn in (engines if engines is not None else SPEECH_ENGINES):
        try:
            audio = fn(spoken, lang)
            if audio and len(audio) > 200:
                return audio, name, errors
            errors.append(f"{name}: empty audio")
        except Exception as e:  # network blocked, package missing, timeout...
            errors.append(f"{name}: {type(e).__name__}: {str(e)[:120]}")
    return None, None, errors


def speak_button(text, key, label="🔊 Read aloud", auto=False):
    """Streamlit button that plays `text` as server-made audio. The audio stays
    under the button across reruns (cached in session_state by text).
    auto=True plays it straight away without a tap (used for spoken replies)."""
    import hashlib
    import streamlit as st

    h = hashlib.sha1(plain_text_for_speech(text).encode("utf-8")).hexdigest()[:16]
    cache = st.session_state.setdefault("_speech_cache", {})
    if st.button(label, key=f"speak_{key}") or auto:
        if h not in cache:
            with st.spinner("Preparing audio…"):
                audio, engine, errors = synthesize_speech(text)
            cache[h] = {"audio": audio, "engine": engine, "errors": errors, "fresh": True}
        else:
            cache[h]["fresh"] = True
    item = cache.get(h)
    if item:
        if item["audio"]:
            st.audio(item["audio"], format="audio/mp3", autoplay=item.pop("fresh", False))
        else:
            item.pop("fresh", None)
            st.warning("Couldn't create audio right now — check your internet connection and try again.")
            with st.expander("Details"):
                st.caption("; ".join(item["errors"]))
