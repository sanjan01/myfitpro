import threading

import psycopg2
import streamlit as st

# ---------------------------------------------------------------------------
# Self-healing database connection
#
# The app shares one Postgres connection for its whole lifetime. If that
# connection drops (laptop sleep, Wi-Fi blip, Supabase's pooler recycling an
# idle connection), psycopg2 raises "server closed the connection
# unexpectedly" once and then "cursor already closed" on every query after
# that — until the app is restarted. `conn` and `cursor` below are drop-in
# stand-ins that reconnect and retry the query instead, so every other module
# can keep using `conn` / `cursor` exactly as before.
#
# They also fix two shared-connection hazards:
# - Each thread (each Streamlit script run) gets its own real cursor, so two
#   users' queries running at the same moment can't read each other's results.
# - After a failed SQL statement the connection is rolled back, so one bad
#   query can't leave the shared connection stuck in "current transaction is
#   aborted" for every user.
#
# keepalives_* still help prevent idle drops in the first place.
# ---------------------------------------------------------------------------

_CONNECT_KWARGS = dict(keepalives=1, keepalives_idle=30, keepalives_interval=10, keepalives_count=5)
_DROP_ERRORS = (psycopg2.OperationalError, psycopg2.InterfaceError)


class _SelfHealingConnection:
    def __init__(self, dsn):
        self._dsn = dsn
        self._lock = threading.RLock()
        self._conn = None
        self.reconnects = 0
        self.version = 0      # bumped on every commit: lets the app cache reads until something is written
        self._open()

    def _open(self):
        self._conn = psycopg2.connect(self._dsn, **_CONNECT_KWARGS)
        # Autocommit: a SELECT doesn't leave a transaction open. Before, the shared connection sat
        # "idle in transaction" holding table locks between clicks (which blocked schema updates
        # from another copy of the app) and every transaction cost an extra BEGIN round trip.
        # Each write in the app is a single statement followed by commit(), so nothing relied on it.
        self._conn.autocommit = True

    def raw(self):
        """The live psycopg2 connection, reopened first if it has closed."""
        with self._lock:
            if self._conn is None or self._conn.closed:
                self._open()
                self.reconnects += 1
            return self._conn

    def replace_if_dead(self, dead):
        """Reopen after `dead` failed — unless another thread already did."""
        with self._lock:
            if self._conn is dead or self._conn is None or self._conn.closed:
                try:
                    self._conn.close()
                except Exception:
                    pass
                self._open()
                self.reconnects += 1
            return self._conn

    def cursor(self, *args, **kwargs):
        # pandas.read_sql_query(sql, conn) calls conn.cursor(); hand it a
        # self-healing cursor too, so DataFrame reads survive a drop as well.
        return _SelfHealingCursor(self)

    def commit(self):
        out = self.raw().commit()
        self.version += 1
        return out

    def rollback(self):
        with self._lock:
            c = self._conn
            if c is None or c.closed:
                return None  # nothing to roll back; next query reconnects
            try:
                return c.rollback()
            except _DROP_ERRORS:
                return None

    def __getattr__(self, name):
        return getattr(self.raw(), name)


class _SelfHealingCursor:
    """Behaves like a psycopg2 cursor. Keeps one real cursor per thread, and
    if the connection has died, reconnects and retries the statement once.
    Retrying is safe: the app commits explicitly, and a dropped connection's
    uncommitted work was already rolled back by the server."""

    def __init__(self, owner):
        self._owner = owner
        self._local = threading.local()

    def _real(self):
        loc = self._local
        live = self._owner.raw()
        cur = getattr(loc, "cur", None)
        if cur is None or cur.closed or getattr(loc, "conn", None) is not live:
            loc.cur, loc.conn = live.cursor(), live
        return loc.cur

    def execute(self, query, vars=None):
        cur = self._real()
        used = self._local.conn
        try:
            return cur.execute(query, vars)
        except _DROP_ERRORS:
            if not used.closed:   # connection still alive: a genuine SQL error
                self._owner.rollback()
                raise
            self._owner.replace_if_dead(used)
            return self._real().execute(query, vars)   # one retry on a fresh connection
        except psycopg2.Error:
            self._owner.rollback()   # don't leave the shared connection in an aborted transaction
            raise

    def __iter__(self):
        return iter(self._real())

    def __getattr__(self, name):
        return getattr(self._real(), name)


conn = _SelfHealingConnection(st.secrets["DATABASE_URL"])
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    security_answer TEXT
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS workouts (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    exercise TEXT,
    duration INTEGER,
    calories INTEGER
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS weights (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    weight REAL
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS sleep (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    hours REAL,
    quality TEXT
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS water (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    glasses INTEGER
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS recovery (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    recovery_score INTEGER,
    notes TEXT,
    soreness TEXT
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS nutrition (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    meal TEXT,
    calories INTEGER,
    protein_g INTEGER,
    carbs_g INTEGER,
    fats_g INTEGER
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS measurements (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    chest REAL,
    waist REAL,
    hips REAL,
    left_arm REAL,
    right_arm REAL,
    neck REAL,
    left_thigh REAL,
    right_thigh REAL,
    calves REAL
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS supplements (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    supplement TEXT,
    dosage TEXT,
    timing TEXT
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS cardio (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    activity TEXT,
    distance_km REAL,
    duration_min INTEGER,
    calories INTEGER,
    avg_speed_kmh REAL,
    notes TEXT
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS personal_records (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    exercise TEXT,
    weight_kg REAL,
    reps INTEGER
)
""")
conn.commit()
cursor.execute("""
CREATE TABLE IF NOT EXISTS digital_twin (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    physiq_score REAL,
    consistency_score REAL,
    body_score REAL,
    recovery_score REAL,
    nutrition_score REAL,
    breakdown TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, date)
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS body_composition_logs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    photo_label TEXT,
    analysis TEXT,
    created_at TIMESTAMP DEFAULT NOW()
)
""")
conn.commit()

# Added for video support + Conditioning Score (kept as ADD COLUMN IF NOT EXISTS
# so this is safe to run against a table that already exists from an earlier version).
def _add_column_once(table, column, ddl, extra=()):
    """Add a column only if it is missing. ALTER TABLE needs an exclusive lock, which another running
    copy of the app can hold, so give up after 3 s instead of hanging (it is retried later).
    Returns True if the column exists afterwards."""
    try:
        # current_schema(): Supabase also has an auth.users table (with its own created_at)
        cursor.execute("SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() "
                       "AND table_name = %s AND column_name = %s", (table, column))
        if cursor.fetchone():
            return True
        cursor.execute("BEGIN")
        cursor.execute("SET LOCAL lock_timeout = '3s'")
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {ddl}")
        for stmt in extra:
            cursor.execute(stmt)
        cursor.execute("COMMIT")
        conn.version += 1
        return True
    except Exception:
        try:
            cursor.execute("ROLLBACK")
        except Exception:
            pass
        return False


def ensure_user_columns():
    """Sign-up and last-login columns on users (older accounts stay empty). True when both exist."""
    a = _add_column_once("users", "created_at", "TIMESTAMPTZ", ["ALTER TABLE users ALTER COLUMN created_at SET DEFAULT now()"])
    b = _add_column_once("users", "last_login", "TIMESTAMPTZ")
    return a and b


# When each account was created and last signed in (older accounts: unknown, left empty)
ensure_user_columns()

_add_column_once("body_composition_logs", "media_type", "TEXT DEFAULT 'photo'")
_add_column_once("body_composition_logs", "score", "REAL")
_add_column_once("body_composition_logs", "bodyfat_range", "TEXT")
_add_column_once("body_composition_logs", "build_note", "TEXT")

cursor.execute("""
CREATE TABLE IF NOT EXISTS ai_coach_log (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    week_start TEXT NOT NULL,
    focus_area TEXT,
    plan_text TEXT,
    suggested_field TEXT,
    suggested_value REAL,
    applied BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, week_start)
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS exercise_form_logs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    exercise_name TEXT,
    media_type TEXT,
    rating TEXT,
    feedback TEXT,
    created_at TIMESTAMP DEFAULT NOW()
)
""")
conn.commit()

cursor.execute("""
CREATE TABLE IF NOT EXISTS recommendation_feedback (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    rec_id TEXT NOT NULL,
    category TEXT,
    response TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, date, rec_id)
)
""")
conn.commit()
