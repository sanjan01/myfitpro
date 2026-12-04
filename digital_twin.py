"""
digital_twin.py — MyFitPro Phase 2 (Digital Twin Creation) + Phase 3 (Physiq Score)

A "digital twin" here is a persistent, continuously-updating snapshot of a user's
fitness state, computed only from data they actually logged. Each time the app
runs, we recompute today's snapshot and upsert it into the digital_twin table
(one row per user per day), so the twin has real history to show trends against —
not just a live number.

The Physiq Score is a 0-100 composite of four sub-scores. Every sub-score
degrades gracefully to "not enough data yet" (returns None + a note) rather
than guessing, so the score never claims more than the logs support.
"""

import datetime
import json

import pandas as pd


# ---------------------------------------------------------------------------
# Sub-score calculators
# ---------------------------------------------------------------------------

def _to_dates(df, col="Date"):
    if df is None or df.empty or col not in df.columns:
        return pd.Series([], dtype="datetime64[ns]")
    return pd.to_datetime(df[col], errors="coerce").dropna()


def consistency_score(workouts, goals, days=28):
    """% of the weekly workout goal actually hit, averaged over the last `days`."""
    dates = _to_dates(workouts)
    if dates.empty:
        return None, "No workouts logged yet."
    today = pd.Timestamp(datetime.date.today())
    window = dates[dates >= today - pd.Timedelta(days=days)]
    weeks = max(days / 7, 1)
    weekly_goal = max(int(goals.get("weekly_workout_goal", 5)), 1)
    unique_workout_days = window.dt.date.nunique()
    expected = weekly_goal * weeks
    score = round(min(unique_workout_days / expected, 1.0) * 100, 1)
    note = f"{unique_workout_days} workout day(s) logged in the last {days} days vs a goal of {weekly_goal}/week."
    return score, note


def body_composition_score(weights, goals, days=30):
    """Rewards real movement toward the user's stated target weight."""
    dates = _to_dates(weights)
    if dates.empty or len(weights.dropna(subset=["Weight"])) < 2:
        return None, "Need at least two logged weight entries to measure a trend."
    w = weights.copy()
    w["Date"] = pd.to_datetime(w["Date"], errors="coerce")
    w = w.dropna(subset=["Date", "Weight"]).sort_values("Date")
    today = pd.Timestamp(datetime.date.today())
    window = w[w["Date"] >= today - pd.Timedelta(days=days)]
    if len(window) < 2:
        window = w.tail(2)  # fall back to whatever history exists
    start_w = float(window.iloc[0]["Weight"])
    latest_w = float(window.iloc[-1]["Weight"])
    target_w = goals.get("target_weight")
    if not target_w:
        # No goal set — score reflects logging consistency only, capped at 60
        # since we can't judge direction without a target.
        return 60.0, "No target weight set, so this only reflects that you're tracking weight regularly."
    target_w = float(target_w)
    if abs(start_w - target_w) < 0.1:
        return 100.0, "Already at target weight."
    progress = (start_w - latest_w) / (start_w - target_w) if start_w != target_w else 0
    score = round(max(0, min(progress, 1.2)) * 100, 1)
    score = min(score, 100.0)
    direction = "toward" if progress > 0 else "away from"
    note = f"Weight moved from {start_w:.1f}kg to {latest_w:.1f}kg {direction} your {target_w:.1f}kg target."
    return score, note


def recovery_sleep_score(sleep_log, recovery_log, goals, days=7):
    """Blends sleep-goal adherence with logged recovery scores, whichever exist."""
    sub_scores = []
    notes = []

    s_dates = _to_dates(sleep_log)
    if not s_dates.empty:
        s = sleep_log.copy()
        s["Date"] = pd.to_datetime(s["Date"], errors="coerce")
        today = pd.Timestamp(datetime.date.today())
        window = s[s["Date"] >= today - pd.Timedelta(days=days)].dropna(subset=["Hours"])
        if not window.empty:
            avg_hours = window["Hours"].astype(float).mean()
            sleep_goal = float(goals.get("daily_sleep_goal", 8))
            sleep_pct = round(min(avg_hours / sleep_goal, 1.15) * 100, 1)
            sub_scores.append(float(min(sleep_pct, 100.0)))
            notes.append(f"Averaging {avg_hours:.1f}h sleep/night in the last {days} days vs an {sleep_goal:.0f}h goal.")

    r_dates = _to_dates(recovery_log)
    if not r_dates.empty:
        r = recovery_log.copy()
        r["Date"] = pd.to_datetime(r["Date"], errors="coerce")
        today = pd.Timestamp(datetime.date.today())
        window = r[r["Date"] >= today - pd.Timedelta(days=days)].dropna(subset=["Recovery_Score"])
        if not window.empty:
            # The Recovery Tracker slider saves 1-10; scale those to 0-100
            # (values above 10 are treated as already out of 100).
            vals = window["Recovery_Score"].astype(float)
            avg_recovery = vals.where(vals > 10, vals * 10).mean()
            sub_scores.append(float(min(max(avg_recovery, 0), 100.0)))
            notes.append(f"Average self-rated recovery of {avg_recovery / 10:.1f}/10 in the last {days} days.")

    if not sub_scores:
        return None, "No sleep or recovery entries logged yet."
    return float(round(sum(sub_scores) / len(sub_scores), 1)), " ".join(notes)


def nutrition_score(nutrition_log, goals, days=7):
    """Rewards both logging frequency and staying near the daily calorie goal."""
    dates = _to_dates(nutrition_log)
    if dates.empty:
        return None, "No nutrition entries logged yet."
    n = nutrition_log.copy()
    n["Date"] = pd.to_datetime(n["Date"], errors="coerce")
    today = pd.Timestamp(datetime.date.today())
    window = n[n["Date"] > today - pd.Timedelta(days=days)]   # the last `days` days, today included
    logged_days = window["Date"].dt.date.nunique()
    logging_pct = min(logged_days / days, 1.0) * 100

    goal_pct = None
    if not window.empty and "Calories" in window.columns:
        daily_totals = window.groupby(window["Date"].dt.date)["Calories"].sum()
        daily_totals = daily_totals[daily_totals > 0]
        if not daily_totals.empty:
            avg_cal = daily_totals.mean()
            cal_goal = float(goals.get("daily_calories_goal", 2000))
            deviation = abs(avg_cal - cal_goal) / cal_goal
            goal_pct = float(max(0, 100 - deviation * 150))  # 0% deviation -> 100, ~67% deviation -> 0

    if goal_pct is None:
        score = float(round(logging_pct, 1))
        note = f"Nutrition logged on {logged_days}/{days} days; not enough calorie data yet to score goal adherence."
    else:
        score = float(round(logging_pct * 0.5 + goal_pct * 0.5, 1))
        note = f"Nutrition logged on {logged_days}/{days} days, averaging close to your calorie goal." if goal_pct > 70 \
            else f"Nutrition logged on {logged_days}/{days} days; average calories are drifting from your goal."
    return score, note


# ---------------------------------------------------------------------------
# Composite Physiq Score
# ---------------------------------------------------------------------------

WEIGHTS = {
    "consistency": 0.30,
    "body": 0.25,
    "recovery": 0.25,
    "nutrition": 0.20,
}


def compute_physiq_score(workouts, weights, sleep_log, nutrition_log, recovery_log, goals, profile=None):
    """
    Returns a dict:
    {
        "physiq_score": float | None,   # None if there is truly no data at all
        "sub_scores": {"consistency": .., "body": .., "recovery": .., "nutrition": ..},
        "notes": {"consistency": "...", "body": "...", "recovery": "...", "nutrition": "..."},
        "data_completeness": float,     # fraction of sub-scores that had enough data
    }
    Missing sub-scores are excluded and the remaining weights are renormalized,
    so an early-stage user with only workout logs still gets an honest score
    from what exists, rather than a fabricated 0 or 100 for the rest.
    """
    consistency, c_note = consistency_score(workouts, goals)
    body, b_note = body_composition_score(weights, goals)
    recovery, r_note = recovery_sleep_score(sleep_log, recovery_log, goals)
    nutrition, n_note = nutrition_score(nutrition_log, goals)

    raw = {"consistency": consistency, "body": body, "recovery": recovery, "nutrition": nutrition}
    notes = {"consistency": c_note, "body": b_note, "recovery": r_note, "nutrition": n_note}

    available = {k: v for k, v in raw.items() if v is not None}
    if not available:
        return {
            "physiq_score": None,
            "sub_scores": raw,
            "notes": notes,
            "data_completeness": 0.0,
        }

    total_weight = sum(WEIGHTS[k] for k in available)
    physiq_score = sum(available[k] * WEIGHTS[k] for k in available) / total_weight
    physiq_score = round(physiq_score, 1)

    return {
        "physiq_score": physiq_score,
        "sub_scores": raw,
        "notes": notes,
        "data_completeness": round(len(available) / 4, 2),
    }


# ---------------------------------------------------------------------------
# Persistence (Supabase / Postgres via the app's existing conn/cursor)
# ---------------------------------------------------------------------------

def save_twin_snapshot(conn, cursor, uid, result, date=None):
    """Upsert today's snapshot. Safe to call every time the app loads."""
    date = date or datetime.date.today().isoformat()
    sub = result["sub_scores"]
    cursor.execute(
        """
        INSERT INTO digital_twin (user_id, date, physiq_score, consistency_score, body_score, recovery_score, nutrition_score, breakdown)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (user_id, date) DO UPDATE SET
            physiq_score = EXCLUDED.physiq_score,
            consistency_score = EXCLUDED.consistency_score,
            body_score = EXCLUDED.body_score,
            recovery_score = EXCLUDED.recovery_score,
            nutrition_score = EXCLUDED.nutrition_score,
            breakdown = EXCLUDED.breakdown
        """,
        (
            uid, date, result["physiq_score"],
            sub.get("consistency"), sub.get("body"), sub.get("recovery"), sub.get("nutrition"),
            json.dumps(result["notes"]),
        ),
    )
    conn.commit()


def get_twin_history(conn, uid, days=90):
    """Historical snapshots for trend charts, most recent last."""
    df = pd.read_sql_query(
        """
        SELECT date, physiq_score, consistency_score, body_score, recovery_score, nutrition_score
        FROM digital_twin
        WHERE user_id = %s
        ORDER BY date ASC
        """,
        conn, params=(uid,),
    )
    # Postgres lowercases unquoted column aliases, so set names positionally
    # rather than relying on "AS Date" casing surviving the round trip.
    df.columns = ["Date", "PhysiqScore", "Consistency", "Body", "Recovery", "Nutrition"]
    if df.empty:
        return df
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    cutoff = pd.Timestamp(datetime.date.today()) - pd.Timedelta(days=days)
    return df[df["Date"] >= cutoff]


def get_latest_twin(conn, uid):
    df = pd.read_sql_query(
        """
        SELECT date, physiq_score, consistency_score, body_score, recovery_score, nutrition_score, breakdown
        FROM digital_twin
        WHERE user_id = %s
        ORDER BY date DESC
        LIMIT 1
        """,
        conn, params=(uid,),
    )
    if df.empty:
        return None
    df.columns = ["Date", "PhysiqScore", "Consistency", "Body", "Recovery", "Nutrition", "Breakdown"]
    return df.iloc[0]
