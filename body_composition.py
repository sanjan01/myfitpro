"""
body_composition.py — MyFitPro Phase 4 (AI-Based Body Composition & Physique Analysis)

Sends a user's own progress photo OR a short video to Gemini's vision model for a
qualitative, fitness-focused read: visible muscle definition, posture/symmetry
notes, and general training focus suggestions — plus a 0-100 "Conditioning Score"
that's purely a fun, motivational visual-progress indicator.

This is explicitly NOT a body-fat-percentage measurement or medical assessment —
the app already has a formula-based Body Fat Calculator for that, and the
Conditioning Score is never framed as health, attractiveness, or worth. The
prompt is written to keep the output constructive, non-judgmental, and free of
clinical or diagnostic claims.
"""

import base64
import json
import re
import time
import urllib.request

ANALYSIS_PROMPT = """You are a supportive fitness coach reviewing a user's own progress photo or \
short video, which they uploaded to their private fitness-tracking app to check on their training \
progress.

Respond in EXACTLY this format (four lines, then a blank line, then your written read):
SCORE: <a single integer 0-100>
BODYFAT: <a rough visual RANGE like "15-20%", or "Unclear" if not visible>
BUILD: <a short phrase describing build/proportions, e.g. "broad shoulders, narrow waist" — words only, NEVER a number of cm/inches>
BMI: Not available from a photo
<blank line>
<your written read>

The SCORE is a "Conditioning Score" — a rough, fun, motivational visual read of how much visible \
muscle definition/conditioning shows in this specific photo or video, NOT a body-fat percentage, \
NOT a health score, and NOT a judgment of the person's worth or attractiveness. If the media doesn't \
clearly show a person/physique, use SCORE: 0 and say so in the text instead of guessing.

BODYFAT must be a RANGE (never a single fake-precise number like "17.3%") since this is a rough \
visual impression, not a measurement — a trained eye can tell "lean" from "not lean" but not decimal \
precision. If the photo doesn't show enough of the body to judge, say "Unclear" instead of guessing.

BUILD must describe proportions in words only. There is no size reference in a photo, so any specific \
centimeter or inch number for limb length, waist width, etc. would be fabricated — never output one.

BMI cannot be computed from an image at all (it requires actual body weight in kg, which isn't visible \
in a photo) — always output exactly "Not available from a photo" for that line. The app already \
computes real BMI from the user's logged height and weight elsewhere.

For the written read, cover:
1. Visible muscle definition / areas that look like they're responding to training
2. Posture and symmetry observations (if visible)
3. 2-3 general training focus suggestions based on what you can see

Rules:
- Do NOT make medical, diagnostic, or health-condition claims of any kind.
- Keep the tone encouraging and body-positive. Never comment negatively on body size or weight.
- Keep the written read under 150 words.
"""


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
    """Splits the model's structured reply into (score:int|None, bodyfat:str, build:str, body:str).

    Expected shape:
        SCORE: 62
        BODYFAT: 15-20%
        BUILD: broad shoulders, narrow waist
        BMI: Not available from a photo

        <written read>

    Falls back gracefully (all-None / raw text) if the model didn't follow the format,
    rather than crashing or fabricating values.
    """
    score_m = re.search(r"^SCORE:\s*(\d+)", text, re.IGNORECASE | re.MULTILINE)
    bodyfat_m = re.search(r"^BODYFAT:\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
    build_m = re.search(r"^BUILD:\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)

    score = max(0, min(int(score_m.group(1)), 100)) if score_m else None
    bodyfat = bodyfat_m.group(1).strip() if bodyfat_m else None
    build = build_m.group(1).strip() if build_m else None

    # Body text is whatever comes after the last recognized header line + blank line.
    body_match = re.search(r"^BMI:.*?\n+(.*)", text, re.IGNORECASE | re.DOTALL | re.MULTILINE)
    if body_match:
        body = body_match.group(1).strip()
    elif score_m or bodyfat_m or build_m:
        # Some header lines matched but not BMI — take everything after the last header match.
        last_end = max(m.end() for m in (score_m, bodyfat_m, build_m) if m)
        body = text[last_end:].strip()
    else:
        body = text.strip()

    return score, bodyfat, build, body


def _call_gemini_vision(media_bytes, filename, api_key, attempts=4):
    b64_media = base64.b64encode(media_bytes).decode()
    payload = json.dumps({
        "contents": [{
            "parts": [
                {"text": ANALYSIS_PROMPT},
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

    # Gemini returns 503 "model overloaded" fairly often on heavier (video) requests.
    # Retry with backoff the same way the app's existing call_gemini() does for text.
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


def analyze_photo(image_bytes, filename, api_key):
    """Returns (score:int|None, bodyfat:str|None, build:str|None, analysis_text:str) for a photo."""
    return _call_gemini_vision(image_bytes, filename, api_key)


# Inline-request media cap. Gemini's inline_data path (no File API) tops out
# around 20MB total request size; we cap well under that so a short clip
# from a phone still fits after base64 overhead (~33% larger).
MAX_VIDEO_BYTES = 15 * 1024 * 1024


def analyze_video(video_bytes, filename, api_key):
    """Returns (score:int|None, bodyfat:str|None, build:str|None, analysis_text:str) for a video.

    Raises ValueError if the clip is too large for an inline request — ask the
    user for a shorter clip rather than silently failing against the API.
    """
    if len(video_bytes) > MAX_VIDEO_BYTES:
        raise ValueError(
            f"That video is {len(video_bytes) / 1_000_000:.1f}MB — please upload a shorter clip "
            f"(under {MAX_VIDEO_BYTES // 1_000_000}MB, a few seconds is plenty)."
        )
    return _call_gemini_vision(video_bytes, filename, api_key)


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def save_analysis(conn, cursor, uid, date, media_label, media_type, score, bodyfat, build, analysis_text):
    cursor.execute(
        """
        INSERT INTO body_composition_logs (user_id, date, photo_label, media_type, score, bodyfat_range, build_note, analysis)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (uid, date, media_label, media_type, score, bodyfat, build, analysis_text),
    )
    conn.commit()


def get_history(conn, uid):
    import pandas as pd
    df = pd.read_sql_query(
        """
        SELECT date, photo_label, media_type, score, bodyfat_range, build_note, analysis
        FROM body_composition_logs WHERE user_id = %s ORDER BY date DESC
        """,
        conn, params=(uid,),
    )
    df.columns = ["Date", "Media", "Type", "Score", "BodyFat", "Build", "Analysis"]
    return df


# ---------------------------------------------------------------------------
# Photo angle auto-detection (Front / Back / Side Left / Side Right)
# ---------------------------------------------------------------------------

ANGLE_PROMPT = """Look at this photo of a person taken for a fitness progress log. \
Reply with EXACTLY ONE of these words/phrases and nothing else — no punctuation, no explanation:
Front
Back
Side Left
Side Right
Unclear

"Side Left" means the person's LEFT side is facing the camera; "Side Right" means their RIGHT side \
is facing the camera. Use "Unclear" if the photo doesn't clearly show a person from one of these \
angles (e.g. blurry, cropped, or not a person)."""

_VALID_ANGLES = {"Front", "Back", "Side Left", "Side Right", "Unclear"}


def classify_photo_angle(image_bytes, filename, api_key, attempts=3):
    """Returns one of "Front"/"Back"/"Side Left"/"Side Right"/"Unclear".

    Falls back to "Unclear" (never raises) on any parse/format surprise, since this
    is a convenience label, not something worth failing the whole upload over.
    """
    b64_image = base64.b64encode(image_bytes).decode()
    payload = json.dumps({
        "contents": [{
            "parts": [
                {"text": ANGLE_PROMPT},
                {"inline_data": {"mime_type": _guess_mime(filename), "data": b64_image}},
            ]
        }]
    }).encode()
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent",
        data=payload,
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )

    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                result = json.loads(r.read())
            raw = result["candidates"][0]["content"]["parts"][0]["text"].strip()
            return raw if raw in _VALID_ANGLES else "Unclear"
        except Exception:
            if attempt < attempts - 1:
                time.sleep(min(2 ** (attempt + 1), 15))
    # Exhausted all attempts (e.g. Gemini overloaded/rate-limited) — this is a
    # convenience label, not worth failing the whole photo upload over.
    return "Unclear"
