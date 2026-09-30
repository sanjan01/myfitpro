import psycopg2
import streamlit as st

# keepalives_* prevent Supabase's pooler (and NATs/firewalls) from silently
# dropping an idle connection during a long-running local dev session or a
# Streamlit Cloud instance that's been sitting open — without these, the next
# query after a period of inactivity fails with "server closed the connection
# unexpectedly". A dropped connection still requires restarting the app once
# it happens, but this makes it much less likely to happen at all.
conn = psycopg2.connect(
    st.secrets["DATABASE_URL"],
    keepalives=1,
    keepalives_idle=30,
    keepalives_interval=10,
    keepalives_count=5,
)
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
cursor.execute("ALTER TABLE body_composition_logs ADD COLUMN IF NOT EXISTS media_type TEXT DEFAULT 'photo'")
cursor.execute("ALTER TABLE body_composition_logs ADD COLUMN IF NOT EXISTS score REAL")
conn.commit()

cursor.execute("ALTER TABLE body_composition_logs ADD COLUMN IF NOT EXISTS bodyfat_range TEXT")
cursor.execute("ALTER TABLE body_composition_logs ADD COLUMN IF NOT EXISTS build_note TEXT")
conn.commit()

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
