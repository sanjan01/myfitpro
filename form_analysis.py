"""
form_analysis.py — MyFitPro Phase 6 (AI Exercise Form Analysis via Computer Vision)

Sends a user's own exercise video or photo to Gemini's vision model for
qualitative technique feedback — the same inline-vision pattern as
body_composition.py's physique analysis, pointed at movement/form instead.

This is explicitly NOT a medical or injury diagnosis, and never invents
precise measurements (no fake joint angles in degrees, no fabricated rep
counts unless clearly countable). It sticks to visible technique cues and
always closes with a reminder that it's not a substitute for a certified
trainer or physical therapist, especially if anything hurts.
"""

import base64
import json
import re
import time
import urllib.request

FORM_PROMPT = """You are a supportive strength & conditioning coach reviewing a user's own \
exercise video or photo of themselves performing "{exercise_name}", uploaded to their private \
fitness-tracking app to get feedback on their technique.

Respond in EXACTLY this format (one line, then a blank line, then your written feedback):
RATING: <one of: Good Form, Minor Issues, Needs Work, Unclear>
<blank line>
<your written feedback>

Use RATING: Unclear if the media doesn't clearly show the person performing this exercise (wrong \
exercise, too blurry/dark, camera angle hides the key joints, etc.) — say so in the feedback instead \
of guessing at form you can't actually see.

For the written feedback, when the exercise IS clearly visible, cover:
1. What looks solid about the technique (be specific to what's visible — don't invent praise)
2. 1-3 concrete, visible technique cues to work on (e.g. "knees tracking inward on the descent", \
"back rounding at the bottom", "range of motion is being cut short") — describe what you SEE, in \
words, never a fabricated exact joint angle in degrees or an invented rep count
3. One safety-relevant note if something looks like it could increase injury risk, framed as "keep an eye on" \
rather than a diagnosis

Rules:
- Do NOT diagnose an injury or give medical advice. You are describing visible technique, not health.
- Never invent a precise number (degrees, exact rep count, cm) that isn't clearly countable/visible.
- Keep the tone encouraging, specific, and non-judgmental.
- Keep the written feedback under 130 words.
"""

_VALID_RATINGS = {"Good Form", "Minor Issues", "Needs Work", "Unclear"}

# Same inline-request cap rationale as body_composition.py: Gemini's inline_data
# path tops out around 20MB total request size; stay well under that.
MAX_VIDEO_BYTES = 15 * 1024 * 1024


def _guess_mime(filename):
    fn = filename.lower()
    if fn.endswith(".png"):
        return "image/png"
    if fn.endswith(".mov"):
        return "video/mov"
    if fn.endswith(".mp4"):
        return "video/mp4"
    if fn.endswith(".webm"):
        return "video/webm"
    return "image/jpeg"


def _parse_response(text):
    """Splits the model's structured reply into (rating:str, feedback_text:str).

    Falls back to ("Unclear", raw_text) if the model didn't follow the format,
    rather than crashing or fabricating a rating.
    """
    rating_m = re.search(r"^RATING:\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
    rating = rating_m.group(1).strip() if rating_m else None
    if rating not in _VALID_RATINGS:
        rating = "Unclear"

    if rating_m:
        feedback = text[rating_m.end():].strip()
    else:
        feedback = text.strip()
    return rating, feedback


def _call_gemini_vision(media_bytes, filename, exercise_name, api_key, attempts=4):
    b64_media = base64.b64encode(media_bytes).decode()
    prompt = FORM_PROMPT.format(exercise_name=exercise_name)
    payload = json.dumps({
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": _guess_mime(filename), "data": b64_media}},
            ]
        }]
    }).encode()

    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent",
        data=payload,
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )

    last_error = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                result = json.loads(r.read())
            raw_text = result["candidates"][0]["content"]["parts"][0]["text"]
            return _parse_response(raw_text)
        except Exception as e:
            last_error = e
            if attempt < attempts - 1:
                time.sleep(min(2 ** (attempt + 1), 15))  # 2s, 4s, 8s, capped at 15s
    raise last_error


def analyze_form_photo(image_bytes, filename, exercise_name, api_key):
    """Returns (rating:str, feedback_text:str) for a single photo."""
    return _call_gemini_vision(image_bytes, filename, exercise_name, api_key)


def analyze_form_video(video_bytes, filename, exercise_name, api_key):
    """Returns (rating:str, feedback_text:str) for a short video.

    Raises ValueError if the clip is too large for an inline request — ask the
    user for a shorter clip rather than silently failing against the API.
    """
    if len(video_bytes) > MAX_VIDEO_BYTES:
        raise ValueError(
            f"That video is {len(video_bytes) / 1_000_000:.1f}MB — please upload a shorter clip "
            f"(under {MAX_VIDEO_BYTES // 1_000_000}MB, a few reps is plenty)."
        )
    return _call_gemini_vision(video_bytes, filename, exercise_name, api_key)


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def save_form_check(conn, cursor, uid, date, exercise_name, media_type, rating, feedback_text):
    cursor.execute(
        """
        INSERT INTO exercise_form_logs (user_id, date, exercise_name, media_type, rating, feedback)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (uid, date, exercise_name, media_type, rating, feedback_text),
    )
    conn.commit()


def get_form_history(conn, uid):
    import pandas as pd
    df = pd.read_sql_query(
        """
        SELECT date, exercise_name, media_type, rating, feedback
        FROM exercise_form_logs WHERE user_id = %s ORDER BY date DESC
        """,
        conn, params=(uid,),
    )
    df.columns = ["Date", "Exercise", "Type", "Rating", "Feedback"]
    return df
