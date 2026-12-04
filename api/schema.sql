-- Tables the web app (database.py) already creates; used by tests and by a fresh database.

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    security_answer TEXT
);

CREATE TABLE IF NOT EXISTS workouts (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    exercise TEXT,
    duration INTEGER,
    calories INTEGER
);

CREATE TABLE IF NOT EXISTS weights (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    weight REAL
);

CREATE TABLE IF NOT EXISTS sleep (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    hours REAL,
    quality TEXT
);

CREATE TABLE IF NOT EXISTS water (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    glasses INTEGER
);

CREATE TABLE IF NOT EXISTS recovery (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    recovery_score INTEGER,
    notes TEXT,
    soreness TEXT
);

CREATE TABLE IF NOT EXISTS nutrition (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    meal TEXT,
    calories INTEGER,
    protein_g INTEGER,
    carbs_g INTEGER,
    fats_g INTEGER
);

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
);

CREATE TABLE IF NOT EXISTS supplements (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    supplement TEXT,
    dosage TEXT,
    timing TEXT
);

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
);

CREATE TABLE IF NOT EXISTS personal_records (
    id SERIAL PRIMARY KEY,
    user_id INTEGER,
    date TEXT,
    exercise TEXT,
    weight_kg REAL,
    reps INTEGER
);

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
);

CREATE TABLE IF NOT EXISTS body_composition_logs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    photo_label TEXT,
    analysis TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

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
);

CREATE TABLE IF NOT EXISTS exercise_form_logs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    exercise_name TEXT,
    media_type TEXT,
    rating TEXT,
    feedback TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS recommendation_feedback (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    rec_id TEXT NOT NULL,
    category TEXT,
    response TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, date, rec_id)
);

ALTER TABLE users ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT now();
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_login TIMESTAMPTZ;
ALTER TABLE body_composition_logs ADD COLUMN IF NOT EXISTS media_type TEXT DEFAULT 'photo';
ALTER TABLE body_composition_logs ADD COLUMN IF NOT EXISTS score REAL;
ALTER TABLE body_composition_logs ADD COLUMN IF NOT EXISTS bodyfat_range TEXT;
ALTER TABLE body_composition_logs ADD COLUMN IF NOT EXISTS build_note TEXT;
