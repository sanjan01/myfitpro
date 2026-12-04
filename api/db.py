"""Database access for the mobile API.

Uses the same Supabase PostgreSQL database (and the same tables) as the
Streamlit web app, so an account works in both. A small connection pool is
shared by request threads; a connection that has dropped is thrown away and the
query retried once on a fresh one.
"""

import contextlib
import json
import os
import threading
from pathlib import Path

import pandas as pd
import psycopg2
import psycopg2.pool

_POOL = None
_LOCK = threading.Lock()
_DROP_ERRORS = (psycopg2.OperationalError, psycopg2.InterfaceError)
_KW = dict(keepalives=1, keepalives_idle=30, keepalives_interval=10, keepalives_count=5)

DEFAULT_GOALS = {"target_weight": 75, "height_cm": 165, "weekly_workout_goal": 5, "daily_calories_goal": 2000,
                 "daily_water_goal": 8, "daily_sleep_goal": 8}
DEFAULT_PROFILE = {"age": 25, "fitness_level": "Beginner", "goal": "Get Fit", "gender": "Male"}

# (key, table, columns, names the core modules expect, text columns) — same as login.py
USER_TABLES = [
    ("workouts", "workouts", "date, exercise, duration, calories", ["Date", "Exercise", "Duration", "CaloriesBurned"],
     {"Date", "Exercise"}),
    ("weights", "weights", "date, weight", ["Date", "Weight"], {"Date"}),
    ("sleep_log", "sleep", "date, hours, quality", ["Date", "Hours", "Quality"], {"Date", "Quality"}),
    ("nutrition_log", "nutrition", "date, meal, calories, protein_g, carbs_g, fats_g",
     ["Date", "Meal", "Calories", "Protein_g", "Carbs_g", "Fats_g"], {"Date", "Meal"}),
    ("recovery_log", "recovery", "date, recovery_score, notes", ["Date", "Recovery_Score", "Notes"], {"Date", "Notes"}),
    ("water_log", "water", "date, glasses", ["Date", "Glasses"], {"Date"}),
]


def dsn():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


def pool():
    global _POOL
    with _LOCK:
        if _POOL is None:
            _POOL = psycopg2.pool.ThreadedConnectionPool(1, int(os.environ.get("DB_POOL_MAX", "5")), dsn(), **_KW)
        return _POOL


def reset_pool():
    global _POOL
    with _LOCK:
        if _POOL is not None:
            try:
                _POOL.closeall()
            except Exception:
                pass
        _POOL = None


@contextlib.contextmanager
def connect():
    """Yields a live connection; rolls back on error and returns it to the pool."""
    p = pool()
    conn = p.getconn()
    if conn.closed:
        p.putconn(conn, close=True)
        conn = p.getconn()
    try:
        with conn.cursor() as c:          # cheap liveness check: Supabase recycles idle connections
            c.execute("SELECT 1")
    except _DROP_ERRORS:
        p.putconn(conn, close=True)
        conn = p.getconn()
    broken = False
    try:
        yield conn
    except _DROP_ERRORS:
        broken = True
        raise
    except Exception:
        try:
            conn.rollback()
        except Exception:
            broken = True
        raise
    finally:
        p.putconn(conn, close=broken or conn.closed)


def init_schema():
    """Create the tables if they are missing (a no-op on the live database) plus the
    mobile API's own user_settings table (goals and profile, stored in the database
    instead of the web app's per-server JSON files)."""
    sql = "\n".join(l for l in Path(__file__).with_name("schema.sql").read_text().splitlines()
                    if not l.strip().startswith("--"))
    with connect() as conn, conn.cursor() as c:
        c.execute("SET LOCAL lock_timeout = '3s'")
        for stmt in [s.strip() for s in sql.split(";") if s.strip()]:
            try:
                c.execute(stmt)
            except psycopg2.Error:
                conn.rollback()           # e.g. a lock held by the running web app: carry on
        c.execute("""
            CREATE TABLE IF NOT EXISTS user_settings (
                user_id INTEGER PRIMARY KEY,
                goals JSONB,
                profile JSONB,
                updated_at TIMESTAMPTZ DEFAULT now()
            )""")
        conn.commit()


def load_user_data(conn, uid):
    """All of a user's logs in ONE round trip, as the DataFrames the core modules expect."""
    sql = "SELECT " + ", ".join(
        f"(SELECT coalesce(json_agg(json_build_array({cols}) ORDER BY id), '[]'::json) FROM {table} WHERE user_id = %s)"
        for _, table, cols, _, _ in USER_TABLES)
    with conn.cursor() as c:
        c.execute(sql, (uid,) * len(USER_TABLES))
        row = c.fetchone()
    out = {}
    for i, (key, _, _, names, text_cols) in enumerate(USER_TABLES):
        df = pd.DataFrame(row[i] or [], columns=names)
        for col in names:
            if col not in text_cols:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        out[key] = df
    return out


def get_settings(conn, uid):
    with conn.cursor() as c:
        c.execute("SELECT goals, profile FROM user_settings WHERE user_id = %s", (uid,))
        row = c.fetchone()
    goals = dict(DEFAULT_GOALS, **((row[0] if row else None) or {}))
    profile = dict(DEFAULT_PROFILE, **((row[1] if row else None) or {}))
    return goals, profile


def save_settings(conn, uid, goals=None, profile=None):
    with conn.cursor() as c:
        c.execute("""
            INSERT INTO user_settings (user_id, goals, profile) VALUES (%s, %s, %s)
            ON CONFLICT (user_id) DO UPDATE SET
                goals = COALESCE(EXCLUDED.goals, user_settings.goals),
                profile = COALESCE(EXCLUDED.profile, user_settings.profile),
                updated_at = now()""",
                  (uid, json.dumps(goals) if goals is not None else None,
                   json.dumps(profile) if profile is not None else None))
    conn.commit()
