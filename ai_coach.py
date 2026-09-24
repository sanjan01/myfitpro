"""
ai_coach.py — MyFitPro Phase 5 (Adaptive AI Coach)

Unlike the existing static "AI Fitness Tips" page (a one-shot prompt with no
memory), this coach looks at the user's own Digital Twin history week over
week, picks whichever sub-score actually needs attention right now, and
proposes a small, concrete goal adjustment when the data supports one. It
only calls Gemini once per calendar week per user (cached in the DB), so a
user can revisit the page all week without burning quota, and can force a
fresh take with "Regenerate".

Nothing here invents data: if there isn't enough logged history to say
anything real, it says so instead of generating filler advice.
"""

import datetime
import json

FOCUS_LABELS = {
    "consistency": "Workout Consistency",
    "body": "Body Composition Progress",
    "recovery": "Recovery & Sleep",
    "nutrition": "Nutrition",
}

COACH_PROMPT_TEMPLATE = """You are an adaptive fitness coach inside a tracking app. Using ONLY the \
real numbers below (never invent additional stats, never mention body-fat percentage, BMI, or any \
number not given here), write this week's focus plan for the user.

Physiq Score: {physiq_score}
Sub-scores (0-100): Consistency={consistency}, Body={body}, Recovery={recovery}, Nutrition={nutrition}
This week's weakest area: {focus_label}
Trend on that area vs last week: {trend_note}
Context notes: {notes_line}
User's stated goal: {user_goal}, fitness level: {fitness_level}
Current streak: {streak} day(s)

Write:
1. One line acknowledging what's actually going well (pick from the notes/sub-scores given — don't \
make something up if nothing stands out).
2. 3-4 bullet points of concrete, doable actions this week specifically targeting "{focus_label}".
3. One short closing line of encouragement.

Rules:
- Do not diagnose or make medical claims.
- Do not invent measurements, calories, or numbers not provided above.
- Keep the whole thing under 130 words.
"""


# ---------------------------------------------------------------------------
# Trend analysis (pure data, no AI)
# ---------------------------------------------------------------------------

def _week_start(d):
    """Monday of the ISO week containing date d, as a date object."""
    return d - datetime.timedelta(days=d.weekday())


def compute_trend_deltas(history):
    """
    Given digital_twin.get_twin_history()'s DataFrame (Date, PhysiqScore,
    Consistency, Body, Recovery, Nutrition), compare this week's average per
    sub-score against last week's average. Returns {key: delta_or_None}.
    A delta of None means there isn't a full previous week to compare against.
    """
    keys = {"consistency": "Consistency", "body": "Body", "recovery": "Recovery", "nutrition": "Nutrition"}
    deltas = {k: None for k in keys}
    if history is None or history.empty:
        return deltas

    h = history.copy()
    h["Date"] = h["Date"].dt.date if hasattr(h["Date"], "dt") else h["Date"]
    today = datetime.date.today()
    this_start = _week_start(today)
    last_start = this_start - datetime.timedelta(days=7)

    this_week = h[h["Date"] >= this_start]
    last_week = h[(h["Date"] >= last_start) & (h["Date"] < this_start)]

    for key, col in keys.items():
        if col not in h.columns:
            continue
        cur = this_week[col].dropna()
        prev = last_week[col].dropna()
        if cur.empty or prev.empty:
            continue
        deltas[key] = round(float(cur.mean()) - float(prev.mean()), 1)
    return deltas


def pick_focus_area(sub_scores, deltas):
    """
    Picks the sub-score most worth attention this week: the lowest current
    score among categories that have data, with a negative trend breaking
    ties toward that category. Returns (key, label) or (None, None) if no
    category has any data yet.
    """
    available = {k: v for k, v in sub_scores.items() if v is not None}
    if not available:
        return None, None
    lowest_score = min(available.values())
    candidates = [k for k, v in available.items() if v == lowest_score]
    if len(candidates) > 1:
        candidates.sort(key=lambda k: (deltas.get(k) if deltas.get(k) is not None else 0))
    focus = candidates[0]
    return focus, FOCUS_LABELS[focus]


def suggest_goal_adjustment(focus, sub_scores, goals, history):
    """
    Rule-based (non-AI) nudge for ONE goal field, only when the data clearly
    supports it. Returns a dict {field, label, current, suggested, reason} or
    None when no confident suggestion applies — never guesses.
    """
    if focus == "consistency":
        score = sub_scores.get("consistency")
        current_goal = int(goals.get("weekly_workout_goal", 5))
        if score is not None and score < 40 and current_goal > 2:
            return {
                "field": "weekly_workout_goal",
                "label": "Weekly Workout Goal",
                "current": current_goal,
                "suggested": current_goal - 1,
                "reason": f"You're hitting {score:.0f}% of a {current_goal}/week goal — dropping to "
                          f"{current_goal - 1}/week keeps momentum without the goal feeling out of reach.",
            }
        if score is not None and score >= 95 and current_goal < 7:
            return {
                "field": "weekly_workout_goal",
                "label": "Weekly Workout Goal",
                "current": current_goal,
                "suggested": current_goal + 1,
                "reason": f"You've been consistently hitting your {current_goal}/week goal — "
                          f"raising it to {current_goal + 1}/week keeps it challenging.",
            }
    if focus == "recovery" and history is not None and not history.empty:
        current_sleep_goal = float(goals.get("daily_sleep_goal", 8))
        score = sub_scores.get("recovery")
        if score is not None and score < 50 and current_sleep_goal > 6:
            return {
                "field": "daily_sleep_goal",
                "label": "Daily Sleep Goal",
                "current": current_sleep_goal,
                "suggested": current_sleep_goal - 1,
                "reason": f"Your logged sleep has been consistently short of an {current_sleep_goal:.0f}h "
                          f"goal — a {current_sleep_goal - 1:.0f}h goal is a more realistic near-term target "
                          f"while you build the habit.",
            }
    return None


# ---------------------------------------------------------------------------
# Gemini call (text-only, with retry/backoff like the app's other AI calls)
# ---------------------------------------------------------------------------

def _call_gemini_text(prompt, api_key, attempts=4):
    import urllib.request
    import urllib.error
    import time

    payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent",
        data=payload,
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    backoffs = [2, 4, 8, 15]
    last_error = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                result = json.loads(r.read())
            return result["candidates"][0]["content"]["parts"][0]["text"]
        except urllib.error.HTTPError as e:
            last_error = e
            if e.code == 503 and attempt < attempts - 1:
                time.sleep(backoffs[min(attempt, len(backoffs) - 1)])
                continue
            raise
        except Exception as e:
            last_error = e
            if attempt < attempts - 1:
                time.sleep(backoffs[min(attempt, len(backoffs) - 1)])
                continue
            raise
    if last_error:
        raise last_error
    raise RuntimeError("Gemini call failed with no response.")


def generate_weekly_plan(twin_result, history, goals, profile, streak, api_key):
    """
    Builds this week's coach plan from real Digital Twin data. Returns a dict:
    {
        "focus_key": str | None, "focus_label": str | None,
        "plan_text": str | None,      # None if not enough data to say anything real
        "suggestion": dict | None,    # from suggest_goal_adjustment, or None
        "insufficient_data": bool,
    }
    Raises whatever _call_gemini_text raises on genuine API failure, so the
    caller can show a friendly retry message.
    """
    if twin_result is None or twin_result.get("physiq_score") is None:
        return {"focus_key": None, "focus_label": None, "plan_text": None,
                "suggestion": None, "insufficient_data": True}

    sub_scores = twin_result["sub_scores"]
    notes = twin_result["notes"]
    deltas = compute_trend_deltas(history)
    focus_key, focus_label = pick_focus_area(sub_scores, deltas)
    if focus_key is None:
        return {"focus_key": None, "focus_label": None, "plan_text": None,
                "suggestion": None, "insufficient_data": True}

    delta = deltas.get(focus_key)
    if delta is None:
        trend_note = "not enough history yet to compare week-over-week"
    elif delta > 0:
        trend_note = f"improved by {delta} points vs last week"
    elif delta < 0:
        trend_note = f"dropped by {abs(delta)} points vs last week"
    else:
        trend_note = "unchanged vs last week"

    notes_line = " ".join(v for v in notes.values() if v) or "No additional notes."
    suggestion = suggest_goal_adjustment(focus_key, sub_scores, goals, history)

    prompt = COACH_PROMPT_TEMPLATE.format(
        physiq_score=twin_result["physiq_score"],
        consistency=sub_scores.get("consistency") if sub_scores.get("consistency") is not None else "no data",
        body=sub_scores.get("body") if sub_scores.get("body") is not None else "no data",
        recovery=sub_scores.get("recovery") if sub_scores.get("recovery") is not None else "no data",
        nutrition=sub_scores.get("nutrition") if sub_scores.get("nutrition") is not None else "no data",
        focus_label=focus_label,
        trend_note=trend_note,
        notes_line=notes_line,
        user_goal=profile.get("goal", "Get Fit"),
        fitness_level=profile.get("fitness_level", "Beginner"),
        streak=streak,
    )
    plan_text = _call_gemini_text(prompt, api_key)
    return {
        "focus_key": focus_key,
        "focus_label": focus_label,
        "plan_text": plan_text,
        "suggestion": suggestion,
        "insufficient_data": False,
    }


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def save_weekly_plan(conn, cursor, uid, week_start, result):
    cursor.execute(
        """
        INSERT INTO ai_coach_log (user_id, week_start, focus_area, plan_text, suggested_field, suggested_value, applied)
        VALUES (%s, %s, %s, %s, %s, %s, FALSE)
        ON CONFLICT (user_id, week_start) DO UPDATE SET
            focus_area = EXCLUDED.focus_area,
            plan_text = EXCLUDED.plan_text,
            suggested_field = EXCLUDED.suggested_field,
            suggested_value = EXCLUDED.suggested_value,
            applied = FALSE
        """,
        (
            uid, week_start, result.get("focus_key"), result.get("plan_text"),
            (result.get("suggestion") or {}).get("field"),
            (result.get("suggestion") or {}).get("suggested"),
        ),
    )
    conn.commit()


def mark_suggestion_applied(conn, cursor, uid, week_start):
    cursor.execute(
        "UPDATE ai_coach_log SET applied = TRUE WHERE user_id = %s AND week_start = %s",
        (uid, week_start),
    )
    conn.commit()


def get_week_plan(conn, uid, week_start):
    import pandas as pd
    df = pd.read_sql_query(
        """
        SELECT focus_area, plan_text, suggested_field, suggested_value, applied
        FROM ai_coach_log WHERE user_id = %s AND week_start = %s
        """,
        conn, params=(uid, week_start),
    )
    if df.empty:
        return None
    df.columns = ["FocusArea", "PlanText", "SuggestedField", "SuggestedValue", "Applied"]
    return df.iloc[0]


def get_plan_history(conn, uid, weeks=8):
    import pandas as pd
    df = pd.read_sql_query(
        """
        SELECT week_start, focus_area, applied FROM ai_coach_log
        WHERE user_id = %s ORDER BY week_start DESC LIMIT %s
        """,
        conn, params=(uid, weeks),
    )
    if df.empty:
        return df
    df.columns = ["WeekStart", "FocusArea", "Applied"]
    return df
