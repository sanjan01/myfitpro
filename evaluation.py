"""
evaluation.py — MyFitPro Phase 10 (Testing & Evaluation)

Measures how well each PhysiqAI feature works on REAL usage, straight from
the database. Every metric is computed for one user (uid=...) or for the
whole app (uid=None — admin only, since it aggregates everyone's data).

- Progress Prediction: walk-forward backtest on each user's own weight log.
  For every day from the 8th entry on, the model is fitted on everything
  before it and asked to predict it; error is compared with a naive
  "no change" guess, and we check how often the real value fell inside the
  80% likely range (the range should contain it ~80% of the time).
- Recommendations: acceptance rate from Done / Helpful / Not-for-me ratings.
- AI Coach: share of weekly goal suggestions users actually applied.
- Form Check / Body Composition: usage and rating distribution.
- Physiq Score: latest score per user.
"""

import numpy as np
import pandas as pd

import prediction as fcast

MIN_TRAIN_DAYS = 7     # entries needed before a point is predicted
HORIZON_LIMIT = 28     # only score predictions up to 4 weeks ahead


def _q(conn, sql, cols, uid=None, where_uid="user_id"):
    if uid is None:
        df = pd.read_sql_query(sql, conn)
    else:
        joiner = " AND " if " WHERE " in sql.upper() else " WHERE "
        df = pd.read_sql_query(sql + f"{joiner}{where_uid} = %s", conn, params=(uid,))
    df.columns = cols
    return df


# ---------------------------------------------------------------------------
# Progress Prediction: walk-forward backtest
# ---------------------------------------------------------------------------

def walk_forward(weights_df):
    """Backtest on one user's weight log. Returns a list of dicts
    {err, naive_err, inside, gap_days} — one per predicted entry."""
    hist = fcast.daily_series(weights_df, "Date", "Weight", window_days=10_000)
    out = []
    for i in range(MIN_TRAIN_DAYS, len(hist)):
        train, target = hist.iloc[:i], hist.iloc[i]
        gap = int((target["Date"] - train["Date"].max()).days)
        if gap < 1 or gap > HORIZON_LIMIT:
            continue
        fc = fcast.forecast(train, "Date", "Value", horizon_days=gap, today=train["Date"].max(),
                            window_days=90)
        if not fc["ok"]:
            continue
        row = fc["forecast"][fc["forecast"]["Date"] == target["Date"]]
        if row.empty:
            continue
        mean, low, high = float(row["Mean"].iloc[0]), float(row["Low"].iloc[0]), float(row["High"].iloc[0])
        actual = float(target["Value"])
        out.append({"err": abs(actual - mean), "naive_err": abs(actual - float(train["Value"].iloc[-1])),
                    "inside": low <= actual <= high, "gap_days": gap})
    return out


def prediction_metrics(conn, uid=None):
    w = _q(conn, "SELECT user_id, date, weight FROM weights", ["user_id", "Date", "Weight"], uid)
    points, users = [], 0
    for _, g in w.groupby("user_id"):
        p = walk_forward(g)
        if p:
            users += 1
            points.extend(p)
    if not points:
        return {"users": 0, "predictions": 0}
    err = np.array([p["err"] for p in points])
    naive = np.array([p["naive_err"] for p in points])
    return {
        "users": users,
        "predictions": len(points),
        "mae": float(err.mean()),
        "naive_mae": float(naive.mean()),
        "improvement_pct": float((naive.mean() - err.mean()) / naive.mean() * 100) if naive.mean() > 0 else 0.0,
        "coverage": float(np.mean([p["inside"] for p in points])),
        "beat_naive_share": float(np.mean(err < naive)),
    }


# ---------------------------------------------------------------------------
# Other features
# ---------------------------------------------------------------------------

def recommendation_metrics(conn, uid=None):
    df = _q(conn, "SELECT category, response FROM recommendation_feedback", ["category", "response"], uid)
    total = len(df)
    acc = int(df["response"].isin(["done", "helpful"]).sum())
    by_cat = (df.assign(ok=df["response"].isin(["done", "helpful"]))
                .groupby("category")["ok"].agg(["count", "sum"]).reset_index()
                .rename(columns={"count": "rated", "sum": "accepted"}))
    return {"rated": total, "accepted": acc, "acceptance_rate": acc / total if total else None,
            "done": int((df["response"] == "done").sum()), "by_category": by_cat}


def coach_metrics(conn, uid=None):
    df = _q(conn, "SELECT suggested_field, applied FROM ai_coach_log", ["field", "applied"], uid)
    with_s = df[df["field"].notna()]
    return {"plans": len(df), "suggestions": len(with_s),
            "applied": int(with_s["applied"].fillna(False).astype(bool).sum()),
            "applied_rate": (with_s["applied"].fillna(False).astype(bool).mean() if len(with_s) else None)}


def form_metrics(conn, uid=None):
    df = _q(conn, "SELECT rating, media_type FROM exercise_form_logs", ["Rating", "Type"], uid)
    order = ["Good Form", "Minor Issues", "Needs Work", "Unclear"]
    counts = df["Rating"].value_counts().reindex(order, fill_value=0)
    return {"checks": len(df), "by_rating": counts,
            "unclear_rate": (counts["Unclear"] / len(df)) if len(df) else None,
            "videos": int((df["Type"] == "video").sum())}


def body_metrics(conn, uid=None):
    df = _q(conn, "SELECT score, media_type FROM body_composition_logs", ["Score", "Type"], uid)
    s = pd.to_numeric(df["Score"], errors="coerce").dropna()
    return {"analyses": len(df), "scored": len(s), "avg_score": float(s.mean()) if len(s) else None}


def physiq_metrics(conn, uid=None):
    df = _q(conn, "SELECT user_id, date, physiq_score FROM digital_twin", ["user_id", "Date", "Score"], uid)
    df = df.dropna(subset=["Score"])
    if df.empty:
        return {"users": 0, "snapshots": 0}
    latest = df.sort_values("Date").groupby("user_id").tail(1)["Score"].astype(float)
    return {"users": int(df["user_id"].nunique()), "snapshots": len(df),
            "avg_latest": float(latest.mean()), "latest_scores": latest.tolist()}


def all_metrics(conn, uid=None):
    out = {}
    for name, fn in [("prediction", prediction_metrics), ("recommendations", recommendation_metrics),
                     ("coach", coach_metrics), ("form", form_metrics), ("body", body_metrics),
                     ("physiq", physiq_metrics)]:
        try:
            out[name] = fn(conn, uid)
        except Exception as e:  # one broken table must not hide the rest
            out[name] = {"error": str(e)}
    return out


# ---------------------------------------------------------------------------
# Who uses the app (admin only: it lists every account)
# ---------------------------------------------------------------------------
# Every kind of entry a user can make, as (table, label)
ACTIVITY_TABLES = [("workouts", "workouts"), ("weights", "weigh_ins"), ("water", "water"), ("sleep", "sleep"),
                   ("nutrition", "meals"), ("cardio", "cardio"), ("recovery", "recovery"),
                   ("exercise_form_logs", "form_checks"), ("body_composition_logs", "body_scans")]


def _acts_sql():
    return " UNION ALL ".join(f"SELECT user_id, date, '{label}' AS kind FROM {table}"
                              for table, label in ACTIVITY_TABLES)


def user_activity(conn):
    """One row per account: when they signed up / last logged in (if known), their first and
    last day with any entry, how many different days they logged, and entries per type."""
    counts = ", ".join(f"count(*) FILTER (WHERE a.kind = '{label}') AS {label}" for _, label in ACTIVITY_TABLES)
    have = set(pd.read_sql_query("SELECT column_name FROM information_schema.columns "      # not Supabase's auth.users
                                 "WHERE table_schema = current_schema() AND table_name = 'users'", conn)["column_name"])
    created = "u.created_at" if "created_at" in have else "NULL::timestamptz"
    login = "u.last_login" if "last_login" in have else "NULL::timestamptz"
    sql = f"""
        WITH acts AS ({_acts_sql()})
        SELECT u.id, u.name, u.email, {created} AS created_at, {login} AS last_login,
               min(a.date) AS first_active, max(a.date) AS last_active,
               count(DISTINCT a.date) AS active_days, count(a.kind) AS entries, {counts}
        FROM users u LEFT JOIN acts a ON a.user_id = u.id
        GROUP BY u.id, u.name, u.email, 4, 5
        ORDER BY max(a.date) DESC NULLS LAST, u.id"""
    df = pd.read_sql_query(sql, conn)
    for c in ("created_at", "last_login"):
        df[c] = pd.to_datetime(df[c], errors="coerce", utc=True)
    return df


def daily_active(conn, since):
    """Distinct users with at least one entry per day, from `since` (YYYY-MM-DD)."""
    sql = f"WITH acts AS ({_acts_sql()}) SELECT date, count(DISTINCT user_id) AS users FROM acts " \
          f"WHERE date >= %s GROUP BY date ORDER BY date"
    return pd.read_sql_query(sql, conn, params=(str(since),))


def usage_summary(activity, today):
    """Headline numbers from user_activity()."""
    t = pd.Timestamp(today)
    last = pd.to_datetime(activity["last_active"], errors="coerce")
    def active_within(days):
        return int((last >= t - pd.Timedelta(days=days - 1)).sum())
    return {"accounts": int(len(activity)), "ever_logged": int((activity["entries"] > 0).sum()),
            "active_7d": active_within(7), "active_30d": active_within(30),
            "entries": int(activity["entries"].sum()),
            "median_active_days": float(activity.loc[activity["entries"] > 0, "active_days"].median())
                                  if (activity["entries"] > 0).any() else 0.0}
