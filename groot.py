"""
groot.py — MyFitPro "Groot": a voice/text assistant that can ACT inside the app.

The coach (coach_chat.py) can only talk. Groot can also log data, look up the
user's numbers and open pages — through a small set of *tools* exposed to
Gemini via function calling:

    log_workout, log_weight, log_water, log_sleep, log_meal   (writes)
    get_status, get_weight_forecast, get_recommendations      (reads)
    open_page                                                 (navigation)

Safety design: the model never touches the database. It can only *propose* a
tool call with arguments; run_tool() validates every argument (types, ranges,
units), writes with a parameterized INSERT scoped to the logged-in user, and
returns an undo handle. Reads come from numbers this app already computed
(Digital Twin, prediction, recommendations), so the model has real data to
speak from instead of guessing. The morning briefing is built without any AI
call at all (free, instant, never invents anything).
"""

import datetime
import json
import time
import urllib.error
import urllib.request

import pandas as pd

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent"
HISTORY_TURNS = 16         # previous user+assistant messages sent for context (Groot remembers the chat)
MAX_TOOL_STEPS = 4         # model -> tools -> model round-trips per message
MAX_ACTIONS_PER_TURN = 6   # hard cap on writes from a single message


class QuotaError(Exception):
    pass


# ---------------------------------------------------------------------------
# Pages Groot may open (key -> exact sidebar label in login.py)
# ---------------------------------------------------------------------------

PAGES = {
    "dashboard": "🏠 Dashboard",
    "for_you": "✨ For You",
    "digital_twin": "🧬 Digital Twin",
    "weekly_coach": "🎯 AI Coach",
    "prediction": "🔮 Progress Prediction",
    "body_composition": "🔬 AI Body Composition",
    "form_check": "🎥 Form Check",
    "add_workout": "🏋️ Add Workout",
    "add_weight": "⚖️ Add Weight",
    "water": "💧 Water Tracker",
    "sleep": "💤 Sleep Tracker",
    "nutrition": "🍎 Nutrition Tracker",
    "recovery": "🧘 Recovery Tracker",
    "analytics": "📊 Analytics",
    "progress_photos": "📸 Progress Photos",
    "coach_chat": "💬 AI Chatbot",
    "evaluation": "🧪 Evaluation",
    "profile": "👤 User Profile",
}

SLEEP_QUALITY = ["Very Poor", "Poor", "Fair", "Good", "Excellent"]

# ---------------------------------------------------------------------------
# Tool declarations (Gemini function calling schema)
# ---------------------------------------------------------------------------

_DAYS_AGO = {"type": "INTEGER", "description": "0 = today (default), 1 = yesterday ... up to 7. "
                                               "For sleep, 0 means the night that ended this morning."}

TOOLS = [
    {"name": "log_workout",
     "description": "Save a workout the user says they did. Call once per exercise.",
     "parameters": {"type": "OBJECT", "properties": {
         "exercise": {"type": "STRING", "description": "Exercise name in English, e.g. 'Bench Press', 'Running'."},
         "duration_min": {"type": "INTEGER", "description": "Minutes spent. Omit if the user did not say."},
         "sets": {"type": "INTEGER", "description": "Number of sets, if said."},
         "reps": {"type": "INTEGER", "description": "Reps PER SET, if said."},
         "calories": {"type": "INTEGER", "description": "Only if the user stated calories burned."},
         "days_ago": _DAYS_AGO},
         "required": ["exercise"]}},
    {"name": "log_weight",
     "description": "Save a body-weight measurement.",
     "parameters": {"type": "OBJECT", "properties": {
         "value": {"type": "NUMBER", "description": "The number the user said."},
         "unit": {"type": "STRING", "enum": ["kg", "lb"], "description": "Default kg."},
         "days_ago": _DAYS_AGO},
         "required": ["value"]}},
    {"name": "log_water",
     "description": "Add water the user drank (adds to today's total).",
     "parameters": {"type": "OBJECT", "properties": {
         "amount": {"type": "NUMBER"},
         "unit": {"type": "STRING", "enum": ["glasses", "liters", "ml"], "description": "Default glasses (250 ml)."},
         "days_ago": _DAYS_AGO},
         "required": ["amount"]}},
    {"name": "log_sleep",
     "description": "Save how long the user slept.",
     "parameters": {"type": "OBJECT", "properties": {
         "hours": {"type": "NUMBER"},
         "quality": {"type": "STRING", "enum": SLEEP_QUALITY, "description": "Only if the user described it."},
         "days_ago": _DAYS_AGO},
         "required": ["hours"]}},
    {"name": "log_meal",
     "description": "Save a meal or food. If the user gave no calories, estimate typical values for the "
                    "portion described and set estimated=true.",
     "parameters": {"type": "OBJECT", "properties": {
         "meal": {"type": "STRING", "description": "What they ate, e.g. '2 masala dosa'."},
         "calories": {"type": "INTEGER"},
         "protein_g": {"type": "INTEGER"},
         "carbs_g": {"type": "INTEGER"},
         "fats_g": {"type": "INTEGER"},
         "estimated": {"type": "BOOLEAN", "description": "true if you estimated the nutrition values."},
         "days_ago": _DAYS_AGO},
         "required": ["meal", "calories"]}},
    {"name": "get_status",
     "description": "The user's current numbers: Physiq Score and sub-scores, this week's workouts vs goal, "
                    "today's water/sleep/calories/protein, latest weight. Use for 'how am I doing' questions.",
     # no "parameters": Gemini rejects an OBJECT schema with empty properties
     },
    {"name": "get_weight_forecast",
     "description": "Where the user's weight is heading and when they'd reach a target weight.",
     "parameters": {"type": "OBJECT", "properties": {
         "target_kg": {"type": "NUMBER", "description": "Target weight if the user named one; else their goal is used."},
         "weeks": {"type": "INTEGER", "description": "How far ahead, 1-12 weeks. Default 8."}}}},
    {"name": "get_recommendations",
     "description": "Today's personalised recommendations (what to train, protein, sleep, water...)."},
    {"name": "undo_last",
     "description": "Take back the most recent thing Groot logged, when the user says so in any language "
                    "(undo, cancel that, remove it, that was wrong, ಅದನ್ನು ತೆಗೆದುಹಾಕು, हटाओ, நீக்கு, తీసివేయి ...)."},
    {"name": "open_page",
     "description": "Open a page of the app for the user.",
     "parameters": {"type": "OBJECT", "properties": {
         "page": {"type": "STRING", "enum": list(PAGES)}},
         "required": ["page"]}},
]

WRITE_TOOLS = {"log_workout", "log_weight", "log_water", "log_sleep", "log_meal"}


class ToolError(ValueError):
    """An argument failed validation. The message is shown to the model so it
    can ask the user (e.g. 'How many minutes was it?')."""


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

def _num(args, key, lo, hi, required=False, integer=False, label=None):
    v = args.get(key)
    if v is None or v == "":
        if required:
            raise ToolError(f"Missing {label or key}.")
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise ToolError(f"{label or key} must be a number.")
    if v != v or v < lo or v > hi:  # NaN or out of range
        raise ToolError(f"{label or key} {v:g} is outside the allowed range {lo:g}-{hi:g}.")
    return int(round(v)) if integer else v


def _text(args, key, max_len=60, required=False):
    v = str(args.get(key) or "").strip()
    if not v:
        if required:
            raise ToolError(f"Missing {key}.")
        return ""
    return v[:max_len]


def _date(args, today):
    d = _num(args, "days_ago", 0, 7, integer=True) or 0
    return today - datetime.timedelta(days=d)


def _when(day, today):
    n = (today - day).days
    return "today" if n == 0 else "yesterday" if n == 1 else f"{n} days ago"


def _fmt(x):
    return f"{x:.1f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------------------
# Tool execution
# ---------------------------------------------------------------------------

def _insert(cursor, sql, params):
    cursor.execute(sql + " RETURNING id", params)
    row = cursor.fetchone()
    return row[0] if row else None


def run_tool(name, args, *, conn, cursor, uid, today, facts=None, goals=None, weights=None, recs=None,
             forecast_fn=None, eta_fn=None):
    """Validates and runs ONE tool call. Returns a dict:
        ok, tool, summary (short human sentence), data (for the model),
        undo {table, id} for writes, page for navigation, error for failures.
    Never raises for bad arguments (returns ok=False with the reason)."""
    args = dict(args or {})
    out = {"ok": True, "tool": name, "summary": "", "data": {}, "undo": None, "page": None}
    try:
        if name == "log_workout":
            ex = _text(args, "exercise", required=True)
            sets = _num(args, "sets", 1, 50, integer=True)
            reps = _num(args, "reps", 1, 500, integer=True)
            dur = _num(args, "duration_min", 1, 300, integer=True, label="duration (minutes)")
            if dur is None:
                if sets:
                    dur = max(5, sets * 3)  # ~3 min per set incl. rest
                else:
                    raise ToolError("Missing duration: ask how many minutes the workout took.")
            total_reps = (sets or 1) * reps if reps else 0
            cal = _num(args, "calories", 1, 3000, integer=True)
            cal = cal if cal is not None else round(dur * 5 + total_reps * 0.3)  # same formula as Add Workout
            day = _date(args, today)
            rid = _insert(cursor, "INSERT INTO workouts (user_id, date, exercise, duration, calories) "
                                  "VALUES (%s, %s, %s, %s, %s)", (uid, str(day), ex, dur, cal))
            conn.commit()
            detail = f"{sets}×{reps}, " if sets and reps else ""
            out["summary"] = f"Workout: {ex} — {detail}{dur} min, ~{cal} kcal ({_when(day, today)})"
            out["data"] = {"saved": True, "exercise": ex, "duration_min": dur, "calories": cal, "date": str(day)}
            out["undo"] = {"table": "workouts", "id": rid}

        elif name == "log_weight":
            unit = (args.get("unit") or "kg").lower()
            if unit not in ("kg", "lb"):
                raise ToolError("unit must be kg or lb.")
            v = _num(args, "value", 1, 700, required=True, label="weight")
            kg = round(v * 0.45359237, 1) if unit == "lb" else round(v, 1)
            if not 20 <= kg <= 300:
                raise ToolError(f"{kg:g} kg doesn't look like a body weight — please confirm the number.")
            day = _date(args, today)
            rid = _insert(cursor, "INSERT INTO weights (user_id, date, weight) VALUES (%s, %s, %s)",
                          (uid, str(day), kg))
            conn.commit()
            out["summary"] = f"Weight: {_fmt(kg)} kg ({_when(day, today)})"
            out["data"] = {"saved": True, "weight_kg": kg, "date": str(day)}
            out["undo"] = {"table": "weights", "id": rid}

        elif name == "log_water":
            unit = (args.get("unit") or "glasses").lower()
            amt = _num(args, "amount", 0.01, 10000, required=True)
            glasses = {"glasses": amt, "liters": amt / 0.25, "ml": amt / 250}.get(unit)
            if glasses is None:
                raise ToolError("unit must be glasses, liters or ml.")
            glasses = int(round(glasses))
            if not 1 <= glasses <= 20:
                raise ToolError(f"That's {glasses} glasses — please confirm the amount.")
            day = _date(args, today)
            rid = _insert(cursor, "INSERT INTO water (user_id, date, glasses) VALUES (%s, %s, %s)",
                          (uid, str(day), glasses))
            conn.commit()
            out["summary"] = f"Water: +{glasses} glass{'es' if glasses != 1 else ''} ({_when(day, today)})"
            out["data"] = {"saved": True, "glasses_added": glasses, "date": str(day)}
            out["undo"] = {"table": "water", "id": rid}

        elif name == "log_sleep":
            hours = round(_num(args, "hours", 0.5, 16, required=True, label="hours"), 1)
            q = args.get("quality") or "Good"
            if q not in SLEEP_QUALITY:
                raise ToolError(f"quality must be one of {SLEEP_QUALITY}.")
            day = _date(args, today)
            rid = _insert(cursor, "INSERT INTO sleep (user_id, date, hours, quality) VALUES (%s, %s, %s, %s)",
                          (uid, str(day), hours, q))
            conn.commit()
            out["summary"] = f"Sleep: {_fmt(hours)} h, {q.lower()} ({_when(day, today)})"
            out["data"] = {"saved": True, "hours": hours, "quality": q, "date": str(day)}
            out["undo"] = {"table": "sleep", "id": rid}

        elif name == "log_meal":
            meal = _text(args, "meal", required=True)
            cal = _num(args, "calories", 0, 4000, required=True, integer=True, label="calories")
            p = _num(args, "protein_g", 0, 300, integer=True) or 0
            c = _num(args, "carbs_g", 0, 600, integer=True) or 0
            f = _num(args, "fats_g", 0, 300, integer=True) or 0
            est = bool(args.get("estimated"))
            day = _date(args, today)
            rid = _insert(cursor, "INSERT INTO nutrition (user_id, date, meal, calories, protein_g, carbs_g, fats_g) "
                                  "VALUES (%s, %s, %s, %s, %s, %s, %s)", (uid, str(day), meal, cal, p, c, f))
            conn.commit()
            out["summary"] = (f"Meal: {meal} — {cal} kcal, {p} g protein{' (estimated)' if est else ''} "
                              f"({_when(day, today)})")
            out["data"] = {"saved": True, "meal": meal, "calories": cal, "protein_g": p, "carbs_g": c,
                           "fats_g": f, "estimated": est, "date": str(day)}
            out["undo"] = {"table": "nutrition", "id": rid}

        elif name == "get_status":
            out["data"] = facts or {}
            out["summary"] = "Checked your numbers"

        elif name == "get_weight_forecast":
            weeks = _num(args, "weeks", 1, 12, integer=True) or 8
            target = _num(args, "target_kg", 20, 300)
            if target is None and goals and goals.get("target_weight"):
                target = float(goals["target_weight"])
            if forecast_fn is None or weights is None:
                out["data"] = {"available": False, "reason": "No weight data."}
            else:
                fc = forecast_fn(weights, "Date", "Weight", weeks * 7)
                if not fc.get("ok"):
                    out["data"] = {"available": False, "reason": fc.get("reason", "Not enough data.")}
                else:
                    e = fc["end"]
                    d = {"available": True, "weeks_ahead": weeks, "trend_kg_per_week": round(fc["slope_per_week"], 2),
                         "current_trend_kg": round(fc["trend_today"], 1), "projected_kg": round(e["Mean"], 1),
                         "likely_range_kg": [round(e["Low"], 1), round(e["High"], 1)],
                         "projection_date": str(pd.Timestamp(e["Date"]).date())}
                    if target is not None and eta_fn is not None:
                        eta = eta_fn(fc, target)
                        d["target_kg"] = target
                        d["target_status"] = eta["status"]
                        if eta.get("date"):
                            d["target_date"] = str(eta["date"])
                    out["data"] = d
            out["summary"] = "Checked your weight forecast"

        elif name == "get_recommendations":
            out["data"] = {"recommendations": [{"title": r["title"], "why": r["why"]} for r in (recs or [])[:4]]}
            out["summary"] = "Checked today's recommendations"

        elif name == "open_page":
            key = str(args.get("page") or "")
            if key not in PAGES:
                raise ToolError(f"Unknown page. Choose one of: {', '.join(PAGES)}.")
            out["page"] = PAGES[key]
            out["summary"] = f"Opening {PAGES[key]}"
            out["data"] = {"opened": PAGES[key]}

        else:
            raise ToolError(f"Unknown tool {name}.")
    except ToolError as e:
        out.update(ok=False, error=str(e), summary=f"Couldn't {name.replace('_', ' ')}: {e}", data={"error": str(e)})
    except Exception as e:  # database problem: never leave a half-open transaction
        try:
            conn.rollback()
        except Exception:
            pass
        out.update(ok=False, error="database error", summary=f"Couldn't {name.replace('_', ' ')} (database error)",
                   data={"error": f"database error: {type(e).__name__}"})
    return out


UNDO_TABLES = {"workouts", "weights", "water", "sleep", "nutrition"}


def undo(conn, cursor, uid, handle):
    """Deletes exactly the row Groot created (scoped to this user). Returns True if a row was removed."""
    if not handle or handle.get("table") not in UNDO_TABLES or handle.get("id") is None:
        return False
    cursor.execute(f"DELETE FROM {handle['table']} WHERE id = %s AND user_id = %s", (int(handle["id"]), uid))
    n = cursor.rowcount
    conn.commit()
    return n == 1


# ---------------------------------------------------------------------------
# Facts (what Groot knows right now) and the morning briefing
# ---------------------------------------------------------------------------

def _today_sum(df, col, today):
    if df is None or df.empty or col not in df.columns:
        return 0.0
    d = pd.to_datetime(df["Date"], errors="coerce").dt.date
    return float(pd.to_numeric(df.loc[d == today, col], errors="coerce").fillna(0).sum())


def build_facts(today, goals, workouts=None, weights=None, sleep_log=None, nutrition_log=None, water_log=None,
                twin_result=None, twin_history=None):
    goals = goals or {}
    f = {"date": str(today)}
    if twin_result and twin_result.get("physiq_score") is not None:
        f["physiq_score"] = round(twin_result["physiq_score"])
        f["sub_scores"] = {k: round(v) for k, v in (twin_result.get("sub_scores") or {}).items() if v is not None}
        if twin_history is not None and not twin_history.empty and "PhysiqScore" in twin_history.columns:
            h = twin_history.dropna(subset=["PhysiqScore"]).copy()
            h["Date"] = pd.to_datetime(h["Date"], errors="coerce")
            past = h[h["Date"] <= pd.Timestamp(today) - pd.Timedelta(days=7)]
            if not past.empty:
                f["physiq_change_7d"] = round(twin_result["physiq_score"] - float(past.iloc[-1]["PhysiqScore"]))
    if workouts is not None and not workouts.empty:
        wd = pd.to_datetime(workouts["Date"], errors="coerce").dt.date
        week_start = today - datetime.timedelta(days=today.weekday())
        f["workouts_this_week"] = int(wd[wd >= week_start].nunique())
        f["trained_today"] = bool((wd == today).any())
        if "Exercise" in workouts.columns:
            names = [str(x) for x in workouts.loc[(wd == today).values, "Exercise"] if str(x).strip()]
            f["workouts_today"] = list(dict.fromkeys(names))[:3]
    f["weekly_workout_goal"] = int(goals.get("weekly_workout_goal") or 4)
    if weights is not None and not weights.empty:
        w = weights.copy()
        w["Date"] = pd.to_datetime(w["Date"], errors="coerce")
        w["Weight"] = pd.to_numeric(w["Weight"], errors="coerce")
        w = w.dropna().sort_values("Date")
        if not w.empty:
            f["latest_weight_kg"] = round(float(w.iloc[-1]["Weight"]), 1)
            f["latest_weight_date"] = str(w.iloc[-1]["Date"].date())
    if goals.get("target_weight"):
        f["target_weight_kg"] = float(goals["target_weight"])
    f["water_glasses_today"] = int(_today_sum(water_log, "Glasses", today))
    f["water_goal_glasses"] = int(goals.get("daily_water_goal") or 8)
    f["calories_today"] = int(_today_sum(nutrition_log, "Calories", today))
    if nutrition_log is not None and not nutrition_log.empty and "Date" in nutrition_log.columns:
        f["meals_logged_today"] = int((pd.to_datetime(nutrition_log["Date"], errors="coerce").dt.date == today).sum())
    f["protein_g_today"] = int(_today_sum(nutrition_log, "Protein_g", today))
    if goals.get("daily_calories_goal"):
        f["calorie_goal"] = int(goals["daily_calories_goal"])
    if sleep_log is not None and not sleep_log.empty:
        s = sleep_log.copy()
        s["Date"] = pd.to_datetime(s["Date"], errors="coerce")
        s = s.dropna(subset=["Date"]).sort_values("Date")
        if not s.empty:
            f["last_sleep_hours"] = float(s.iloc[-1]["Hours"])
            f["last_sleep_date"] = str(s.iloc[-1]["Date"].date())
    f["sleep_goal_hours"] = float(goals.get("daily_sleep_goal") or 8)
    return f


def greeting(now=None):
    now = now or datetime.datetime.utcnow() + datetime.timedelta(hours=5, minutes=30)  # IST
    h = now.hour
    if 4 <= h < 12:
        return "Good morning"
    if 12 <= h < 17:
        return "Good afternoon"
    return "Good evening"


def briefing(name, facts, top_rec=None, forecast=None, eta=None, now=None):
    """Short spoken summary built ONLY from computed numbers — no AI call."""
    first = (name or "").split(" ")[0] or "there"
    lines = [f"{greeting(now)}, {first}."]
    if facts.get("physiq_score") is not None:
        ch = facts.get("physiq_change_7d")
        trend = "" if ch is None else (", up {} this week".format(ch) if ch > 0 else
                                       ", down {} this week".format(-ch) if ch < 0 else ", steady this week")
        lines.append(f"Your Physiq Score is {facts['physiq_score']}{trend}.")
    if "workouts_this_week" in facts:
        done, goal = facts["workouts_this_week"], facts["weekly_workout_goal"]
        lines.append(f"You've trained {done} of {goal} days this week." if done < goal
                     else f"Weekly goal done — {done} workouts this week.")
    if top_rec:
        lines.append(f"Top pick today: {top_rec['title'].rstrip('.')}.")
    wg, wgoal = facts.get("water_glasses_today", 0), facts.get("water_goal_glasses", 8)
    if wg < wgoal:
        lines.append(f"Water: {wg} of {wgoal} glasses so far.")
    if eta and eta.get("status") == "on_track" and eta.get("date") and facts.get("target_weight_kg"):
        lines.append(f"At this pace you'll reach {facts['target_weight_kg']:g} kg around {eta['date']:%d %B}.")
    elif forecast and forecast.get("ok"):
        lines.append(f"Your weight trend is {forecast['slope_per_week']:+.1f} kg a week.")
    if len(lines) == 1:
        lines.append("Log a workout, your weight or a meal — just tell me — and I'll keep track.")
    return " ".join(lines)


def _and(items):
    items = [i for i in items if i]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def daily_briefing(name, facts, top_rec=None, eta=None, now=None):
    """Spoken greeting when the app opens: what's done today and what's left.
    Built ONLY from computed numbers — no AI call."""
    f = facts or {}
    first = (name or "").split(" ")[0] or "there"
    today = f.get("date")
    done, todo = [], []

    if f.get("trained_today"):
        names = f.get("workouts_today") or []
        done.append(f"your workout ({_and(names)})" if names else "a workout")
    wg, wgoal = f.get("water_glasses_today", 0), f.get("water_goal_glasses", 8)
    if wg:
        done.append(f"{wg} of {wgoal} glasses of water" if wg < wgoal else f"{wg} glasses of water, goal reached")
    if f.get("calories_today"):
        done.append(f"{f['calories_today']:,} calories of food")
    if f.get("last_sleep_date") and f.get("last_sleep_date") == today:
        done.append(f"{f['last_sleep_hours']:g} hours of sleep")
    if f.get("latest_weight_date") and f.get("latest_weight_date") == today:
        done.append(f"your weight, {f['latest_weight_kg']:g} kilos")

    cat = (top_rec or {}).get("category")
    rec_line = (top_rec["title"].rstrip(".").replace(" today", "").lower()
                if top_rec and top_rec.get("title") and cat in ("Training", "Recovery", "Nutrition") else None)
    if not f.get("trained_today"):
        left = max(0, f.get("weekly_workout_goal", 4) - f.get("workouts_this_week", 0))
        if cat in ("Training", "Recovery") and rec_line:
            todo.append(rec_line)
            rec_line = None
        elif left:
            todo.append(f"a workout — {left} more to hit this week's goal")
    if rec_line and not (cat == "Training" and f.get("trained_today")):
        todo.append(rec_line)
    if wg < wgoal:
        todo.append(f"{wgoal - wg} more glasses of water")
    if f.get("last_sleep_date") != today:
        todo.append("log last night's sleep")
    if not f.get("calories_today"):
        todo.append("log your meals")

    lines = [f"{greeting(now)}, {first}!"]
    lines.append(("So far today you've done " + _and(done) + ". Nice.") if done
                 else "Nothing logged yet today, no worries, there's still time.")
    if todo:
        lines.append("Still left: " + _and(todo) + ".")
    else:
        lines.append("And that's everything for today. Proud of you, honestly.")
    if f.get("physiq_score") is not None:
        ch = f.get("physiq_change_7d")
        trend = "" if not ch else (f", up {ch} this week" if ch > 0 else f", down {-ch} this week")
        lines.append(f"Your Physiq Score's at {f['physiq_score']}{trend}.")
    if eta and eta.get("status") == "on_track" and eta.get("date") and f.get("target_weight_kg"):
        lines.append(f"At this pace you'll reach {f['target_weight_kg']:g} kilos around {eta['date']:%d %B}.")
    questions = ["So, how's your day going?", "How are you feeling today?", "What's the plan for today?",
                 "Did you sleep okay?", "What's up with you today?"]
    lines.append(questions[(now or datetime.datetime.utcnow()).toordinal() % len(questions)])
    return " ".join(lines)


# Languages Groot speaks. The language the user picks in the panel decides the reply language,
# because a speech recogniser running in Kannada (say) may still hand over English letters.
LANG_NAMES = {"en-IN": "English", "kn-IN": "Kannada (ಕನ್ನಡ)", "hi-IN": "Hindi (हिन्दी)",
              "ta-IN": "Tamil (தமிழ்)", "te-IN": "Telugu (తెలుగు)"}


def language_note(lang):
    """Extra system-prompt line for a non-English choice ('' for English)."""
    if lang not in LANG_NAMES or lang == "en-IN":
        return ""
    name = LANG_NAMES[lang]
    return (f"\n\nThe user has chosen {name}. Always reply in {name}, written in its own script, even if "
            f"their words reached you in English letters or mixed with English. Keep numbers as digits.")


def localize(text, lang, api_key, post=None):
    """Translate one of Groot's fixed lines (greeting, 'I'm up', undo...) into the chosen
    language, keeping the attitude. Returns the original text if anything goes wrong."""
    if not text or lang not in LANG_NAMES or lang == "en-IN":
        return text
    post = post or _http_post
    payload = {"systemInstruction": {"parts": [{"text":
                   f"Translate into natural spoken {LANG_NAMES[lang]} in its own script. Keep the confident, "
                   f"blunt gym-coach tone, keep names and numbers. Reply with the translation only."}]},
               "contents": [{"role": "user", "parts": [{"text": text}]}]}
    try:
        res = post(payload, api_key)
        parts = ((res.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        out = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        return out or text
    except Exception:
        return text


# When the microphone is always on, Groot hears everything said in the room.
IGNORE = "[ignore]"
ALWAYS_ON_NOTE = """

The microphone stays on while you're awake, so the message may be background sound that is not meant
for you: the user talking to someone else, a phone call, TV, or a half sentence. Only then reply with
exactly [ignore] and call no tools. If the user is talking to you — even small talk, a feeling, a random
question — answer like a friend. When you are not sure, assume it IS for you and answer.
Any question, request, greeting, or anything about workouts, food, water, sleep, weight, the app or
how they feel is always for you: never [ignore] those."""


def is_ignored(text, actions=()):
    return not actions and IGNORE in str(text or "").strip().lower()[:20]


# ---------------------------------------------------------------------------
# Gemini call with function calling
# ---------------------------------------------------------------------------

SYSTEM_TEMPLATE = """You are Groot, {name}'s fitness buddy inside the MyFitPro app. Today is {today}.

Who you are: a close friend who happens to know fitness, not an assistant. Talk the way a friend talks
out loud: casual, warm, a little cheeky, with contractions and everyday words ("nice!", "oof", "honestly",
"come on"). React to what they say — get excited about wins, be sympathetic when they're tired or had a
bad day, tease lightly when they slack. Use their first name now and then. Sometimes (not every time) end
with a short, natural question to keep the chat going, like "How'd it feel?" or "Ate anything yet?".
Small talk is welcome: their day, mood, college, music, food, plans — chat back briefly like a friend,
and bring fitness in only when it fits naturally. Remember what they told you earlier in this chat.

You can ACT using the tools: log workouts, weight, water, sleep and meals; read the user's real numbers;
open pages. Rules:
- When the user reports something they did, ate, drank, weighed or slept, call the matching log tool
  right away (one call per item). Do not ask for confirmation; the user can say "undo that".
- If a required number is missing (for example how long a workout was), ask one short question.
- If the user wants to take back what was just logged, call undo_last.
- For questions about their progress, call get_status / get_weight_forecast / get_recommendations and
  answer ONLY from what the tools return. Never invent numbers.
- Never claim something was saved unless the tool result says saved=true. If a tool returns an error,
  explain it briefly and ask for what is needed.
- Replies are spoken aloud: usually 1-3 short sentences, like a voice note to a friend. No markdown,
  no lists, no emojis, never sound like a report.
- Be kind underneath the banter: never insult their body, weight or looks, never shame food, and never
  push past pain, injury or medical limits.
- Reply in the language the user used (English, Kannada, Hindi, Tamil or Telugu), in that friendly tone.
- For medical, legal or money questions, say casually that a friend isn't the right person and suggest a
  professional. For pain or health worries, gently suggest seeing a doctor.

What the app currently knows (may be empty for new users):
{facts}"""


def system_instruction(name, today, facts):
    return SYSTEM_TEMPLATE.format(name=name or "the user", today=today, facts=json.dumps(facts, ensure_ascii=False))


# Groot's replies are short, so the model's slow "thinking" step is switched off to answer
# faster. If the model in use doesn't accept that setting, it is dropped automatically.
FAST_THINKING = {"thinkingConfig": {"thinkingBudget": 0}}
_fast_ok = True


def _http_post(payload, api_key, timeout=60, attempts=3):
    global _fast_ok
    if _fast_ok and "generationConfig" not in payload:
        try:
            return _http_post(dict(payload, generationConfig=FAST_THINKING), api_key, timeout, attempts)
        except urllib.error.HTTPError as e:
            if e.code != 400:
                raise
            _fast_ok = False          # this model rejects the setting: carry on without it
    data = json.dumps(payload).encode()
    req = urllib.request.Request(GEMINI_URL, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": api_key})
    last = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise QuotaError("Phew, too many people talking to me at once. Give me a minute and try again?")
            last = e
            if e.code < 500:
                raise
        except Exception as e:
            last = e
        if attempt < attempts - 1:
            time.sleep(min(2 ** (attempt + 1), 10))
    raise last


def history_to_contents(messages):
    out = []
    for m in messages[-HISTORY_TURNS:]:
        if m.get("text"):
            out.append({"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["text"]}]})
    return out


def transcribe(audio_bytes, mime, api_key, post=None):
    """Exact transcript of a voice note, in the speaker's own language/script."""
    post = post or _http_post
    payload = {"contents": [{"role": "user", "parts": [
        {"inline_data": {"mime_type": mime or "audio/wav",
                         "data": __import__("base64").b64encode(audio_bytes).decode()}},
        {"text": "Transcribe exactly what is said, in the language and script it was spoken in. "
                 "Output only the transcript. If nothing intelligible is said, output nothing."}]}]}
    res = post(payload, api_key)
    cand = (res.get("candidates") or [{}])[0]
    return "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", [])).strip()


def respond(user_text, history, system_text, api_key, executor, post=None):
    """One user message -> (reply_text, actions). `executor(name, args)` runs a
    tool and returns run_tool()'s dict. The model's own content (including any
    thought signatures) is sent back verbatim between steps."""
    post = post or _http_post
    contents = history_to_contents(history) + [{"role": "user", "parts": [{"text": user_text}]}]
    actions, writes = [], 0
    for _ in range(MAX_TOOL_STEPS):
        payload = {"systemInstruction": {"parts": [{"text": system_text}]},
                   "contents": contents,
                   "tools": [{"functionDeclarations": TOOLS}],
                   "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}}}
        res = post(payload, api_key)
        cand = (res.get("candidates") or [{}])[0]
        content = cand.get("content") or {}
        parts = content.get("parts") or []
        calls = [p["functionCall"] for p in parts if p.get("functionCall")]
        if not calls:
            text = "".join(p.get("text", "") for p in parts if p.get("text") and not p.get("thought")).strip()
            if not text:
                text = _fallback_reply(actions) or "Sorry, I didn't catch that. Could you say it again?"
            return text, actions
        contents.append({"role": "model", "parts": parts})
        responses = []
        for call in calls:
            name, args = call.get("name"), call.get("args") or {}
            if name in WRITE_TOOLS and writes >= MAX_ACTIONS_PER_TURN:
                result = {"ok": False, "tool": name, "summary": "Skipped: too many items in one message",
                          "data": {"error": "Too many items in one message; ask the user to send the rest separately."},
                          "undo": None, "page": None}
            else:
                result = executor(name, args)
                if name in WRITE_TOOLS and result.get("ok"):
                    writes += 1
            actions.append(result)
            responses.append({"functionResponse": {"name": name, "response": {"result": result["data"],
                                                                              "ok": result["ok"]}}})
        contents.append({"role": "user", "parts": responses})
    return _fallback_reply(actions) or "Done.", actions


def _fallback_reply(actions):
    done = [a["summary"] for a in actions if a.get("ok") and a.get("undo")]
    return ("Logged: " + "; ".join(done) + ".") if done else ""
