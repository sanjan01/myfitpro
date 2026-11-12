import streamlit as st
import importlib
import random
import os
import sys


def _reload_changed_modules(names):
    """Streamlit re-runs login.py when it changes but keeps the other project files it already
    imported in memory, so edits to them only appeared after a full restart. Reload any of
    them whose file changed since it was loaded."""
    for name in names:
        mod = sys.modules.get(name)
        path = getattr(mod, "__file__", None)
        if not path or not os.path.exists(path):
            continue
        mtime = os.path.getmtime(path)
        if getattr(mod, "_mfp_mtime", None) is None:
            mod._mfp_mtime = mtime
        elif mtime > mod._mfp_mtime:
            mod = importlib.reload(mod)
            mod._mfp_mtime = mtime


_reload_changed_modules(["prediction", "digital_twin", "recommendations", "evaluation", "ai_coach",
                         "form_analysis", "body_composition", "coach_chat", "groot", "groot_wake", "groot_hud"])

import database
from database import conn, cursor
import pandas as pd
import datetime
import time
import json
import os
import base64
import math
import bcrypt
import razorpay
import plotly.express as px
import plotly.graph_objects as go
import digital_twin as dt
import body_composition as bc
import ai_coach as ac
import form_analysis as fm
import webcam as cam
import prediction as fcast
import coach_chat as coachai
import recommendations as reco
import evaluation as evalm
import groot
import groot_wake
import groot_hud
import sys
PRIVACY_POLICY_TEXT = """
**Last updated:** September 7, 2026

MyFitPro ("we," "us," "our") is a fitness tracking application operated by an individual based in Bengaluru, India.

**Information We Collect:** Account info (name, email, hashed password), and health/fitness data you enter (workouts, weight, sleep, water, nutrition, recovery, measurements, personal records, progress photos).

**How We Use It:** Solely to provide the app's tracking and analytics features. We do not sell your data or use it for advertising.

**Where It's Stored:** A hosted PostgreSQL database via Supabase; the app runs on Streamlit Community Cloud. Passwords are hashed with bcrypt, never stored in plain text.

**Your Rights:** You can delete your account and all associated data anytime via Delete Account in your profile. Contact sonusanjan01@gmail.com for data requests.

**Children:** Not intended for users under 16.

**Full policy:** Contact sonusanjan01@gmail.com for the complete Privacy Policy document.
"""

TERMS_OF_SERVICE_TEXT = """
**Last updated:** September 7, 2026

By creating an account, you agree to these Terms.

**Eligibility:** You must be at least 16 years old.

**Not Medical Advice:** MyFitPro's calculations and suggestions (BMI, calorie estimates, AI tips, etc.) are for informational purposes only, not medical advice. Consult a healthcare professional before starting any fitness or nutrition program.

**Subscriptions:** Paid features are billed via Stripe. You may cancel anytime.

**Acceptable Use:** Don't misuse the Service, access others' accounts, or attempt to disrupt the platform.

**Liability:** The Service is provided "as is." We are not liable for damages arising from use of the Service or reliance on its content.

**Governing Law:** These Terms are governed by the laws of India.

**Full terms:** Contact sonusanjan01@gmail.com for the complete Terms of Service document.
"""

razorpay_client = razorpay.Client(auth=(st.secrets["RAZORPAY_KEY_ID"], st.secrets["RAZORPAY_KEY_SECRET"]))

def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def check_password(password, hashed):
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except:
        return False
def styled_chart(fig, height=350):
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#0A0A0A",
        plot_bgcolor="#111111",
        font_color="#EEEEEE",
        height=height,
        margin=dict(l=20, r=20, t=40, b=20),
        hoverlabel=dict(bgcolor="#1A1A1A", font_color="white"),
        xaxis=dict(gridcolor="#222222"),
        yaxis=dict(gridcolor="#222222"),
    )
    # A plain `if` statement, not a bare `x if c else None` expression: Streamlit "magic"
    # displays bare expressions, which drew every line chart twice and printed "None".
    if fig.data and hasattr(fig.data[0], "line"):
        fig.update_traces(line=dict(color="#FF4B4B", width=3))
    return fig    

st.set_page_config(page_title="MyFitPro", page_icon="🏋️", layout="wide")
CUSTOM_CSS = "<link href='https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700;900&display=swap' rel='stylesheet'><style>* { font-family: 'Poppins', sans-serif !important; } [data-testid='stIconMaterial'], .material-symbols-rounded, .material-icons { font-family: 'Material Symbols Rounded' !important; }* { font-family: 'Poppins', sans-serif !important; } @keyframes fadeIn { from { opacity: 0; transform: translateY(30px); } to { opacity: 1; transform: translateY(0); } } @keyframes glow { 0% { box-shadow: 0 0 5px rgba(255,75,75,0.4); } 50% { box-shadow: 0 0 25px rgba(255,75,75,0.7), 0 0 45px rgba(255,75,75,0.3); } 100% { box-shadow: 0 0 5px rgba(255,75,75,0.4); } } @keyframes selectGlow { 0% { box-shadow: 0 0 8px rgba(255,75,75,0.3); } 50% { box-shadow: 0 0 18px rgba(255,75,75,0.55); } 100% { box-shadow: 0 0 8px rgba(255,75,75,0.3); } } @keyframes pulse { 0% { transform: scale(1); } 50% { transform: scale(1.05); } 100% { transform: scale(1); } } @keyframes shimmer { 0% { background-position: -200% center; } 100% { background-position: 200% center; } } .stApp { background: radial-gradient(ellipse at top, #1a1a1d 0%, #0a0a0c 60%, #050506 100%) !important; animation: fadeIn 0.8s ease-in-out; } h1, h2, h3 { color: #f5f5f5 !important; animation: fadeIn 0.6s ease-in-out; font-weight: 700 !important; letter-spacing: -0.5px; } .stButton > button { background: linear-gradient(135deg, #FF4B4B, #d62828) !important; animation: glow 3s infinite !important; border-radius: 12px !important; font-weight: 600 !important; font-size: 15px !important; color: white !important; border: 1px solid rgba(255,255,255,0.08) !important; transition: all 0.35s cubic-bezier(0.22, 1, 0.36, 1) !important; letter-spacing: 0.3px; } .stButton > button:hover { transform: translateY(-4px) scale(1.02) !important; box-shadow: 0 20px 40px rgba(255,75,75,0.4) !important; } .stTextInput input, .stTextArea textarea, .stNumberInput input, .stDateInput input, .stTimeInput input { background: rgba(26,26,29,0.7) !important; backdrop-filter: blur(10px); border: 1px solid rgba(255,255,255,0.08) !important; border-radius: 12px !important; color: #f0f0f0 !important; transition: all 0.3s ease !important; } .stTextInput input:focus, .stTextArea textarea:focus { border: 1px solid rgba(255,75,75,0.6) !important; box-shadow: 0 0 20px rgba(255,75,75,0.15) !important; } [data-testid='metric-container'] { background: linear-gradient(160deg, rgba(30,30,33,0.7), rgba(15,15,17,0.7)); backdrop-filter: blur(12px); border: 1px solid rgba(255,255,255,0.07); border-radius: 16px; padding: 18px; transition: all 0.35s cubic-bezier(0.22, 1, 0.36, 1); animation: fadeIn 0.8s ease-in-out; } [data-testid='metric-container']:hover { border: 1px solid rgba(255,75,75,0.4); box-shadow: 0 12px 30px rgba(255,75,75,0.15); transform: translateY(-4px); } [data-testid='stSidebar'] { background: linear-gradient(180deg, #08080a, #0f0f12) !important; border-right: 1px solid rgba(255,255,255,0.06) !important; } .stTabs [data-baseweb='tab-list'] { background: rgba(17,17,19,0.6) !important; backdrop-filter: blur(10px); border-radius: 14px !important; padding: 5px !important; border: 1px solid rgba(255,255,255,0.05); } .stTabs [aria-selected='true'] { background: linear-gradient(135deg, #FF4B4B, #d62828) !important; color: white !important; border-radius: 10px !important; box-shadow: 0 6px 18px rgba(255,75,75,0.35) !important; } .stProgress > div > div { background: linear-gradient(90deg, #FF4B4B, #FF8C00) !important; border-radius: 10px !important; } div[data-testid='stExpander'] { background: rgba(17,17,19,0.6) !important; backdrop-filter: blur(10px); border: 1px solid rgba(255,255,255,0.07) !important; border-radius: 14px !important; transition: all 0.3s ease !important; } div[data-testid='stExpander']:hover { border: 1px solid rgba(255,75,75,0.35) !important; } details summary { display: flex !important; align-items: center !important; gap: 8px !important; } details summary p { margin: 0 !important; } [data-testid='stDataFrame'], .stAlert { border-radius: 14px !important; border: 1px solid rgba(255,255,255,0.07) !important; } hr, [data-testid='stDivider'] { border-color: rgba(255,255,255,0.08) !important; } div[data-baseweb='select'] { border-radius: 12px !important; } div[data-baseweb='select'] > div { background: rgba(26,26,29,0.7) !important; border: 1px solid rgba(255,75,75,0.5) !important; border-radius: 12px !important; animation: selectGlow 3s ease-in-out infinite !important; } div[data-baseweb='popover'] { border: 1px solid rgba(255,75,75,0.3) !important; box-shadow: 0 0 25px rgba(255,75,75,0.2) !important; } div[data-baseweb='popover'] li:hover { background: rgba(255,75,75,0.2) !important; } div[role='radiogroup'] label { border: 1px solid rgba(255,75,75,0.25) !important; border-radius: 10px !important; padding: 6px 12px !important; margin: 2px !important; box-shadow: 0 0 10px rgba(255,75,75,0.12) !important; } </style>"
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
# ==========================
# DEMO MODE (for reviewers: open the app with ?demo=1 or click "Try demo")
# ==========================
DEMO_EMAIL = "demo@myfitpro.app"

def seed_demo_data(demo_uid):
    """Fill the demo account with ~6 weeks of realistic sample data (runs once)."""
    import random, datetime as _dt
    cursor.execute("SELECT COUNT(*) FROM weights WHERE user_id=%s", (demo_uid,))
    if cursor.fetchone()[0] > 0:
        return
    rnd = random.Random(42)
    start = _dt.date.today() - _dt.timedelta(days=42)
    plan = [("Bench Press", 50), ("Squats", 55), ("Running", 35), ("Deadlift", 50),
            ("Pull-Ups", 30), ("Cycling", 45)]
    meals = [("Oats + whey", 450, 35, 55, 10), ("Chicken rice bowl", 650, 45, 75, 15),
             ("Paneer roti", 600, 30, 60, 22), ("Eggs + toast", 400, 25, 30, 18)]
    weight = 78.0
    for i in range(43):
        d = str(start + _dt.timedelta(days=i))
        weight += rnd.uniform(-0.25, 0.12)
        if i % 2 == 0:
            cursor.execute("INSERT INTO weights (user_id, date, weight) VALUES (%s, %s, %s)",
                           (demo_uid, d, round(weight, 1)))
        if rnd.random() < 0.7:
            ex, dur = plan[i % len(plan)]
            cursor.execute("INSERT INTO workouts (user_id, date, exercise, duration, calories) VALUES (%s, %s, %s, %s, %s)",
                           (demo_uid, d, ex, dur, dur * 7))
        hrs = round(rnd.uniform(6.0, 8.5), 1)
        q = "Excellent" if hrs >= 8 else "Good" if hrs >= 7 else "Fair"
        cursor.execute("INSERT INTO sleep (user_id, date, hours, quality) VALUES (%s, %s, %s, %s)",
                       (demo_uid, d, hrs, q))
        cursor.execute("INSERT INTO water (user_id, date, glasses) VALUES (%s, %s, %s)",
                       (demo_uid, d, rnd.randint(6, 11)))
        for m in rnd.sample(meals, 3):
            cursor.execute("INSERT INTO nutrition (user_id, date, meal, calories, protein_g, carbs_g, fats_g) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                           (demo_uid, d) + m)
        if i % 3 == 0:
            cursor.execute("INSERT INTO recovery (user_id, date, recovery_score, notes, soreness) VALUES (%s, %s, %s, %s, %s)",
                           (demo_uid, d, rnd.randint(6, 9), "", json.dumps({})))
    conn.commit()

def start_demo():
    try:
        cursor.execute("SELECT * FROM users WHERE email=%s", (DEMO_EMAIL,))
        user = cursor.fetchone()
        if not user:
            # First run: create the demo account with a random password nobody knows
            import secrets
            cursor.execute(
                "INSERT INTO users(name, email, password, security_answer) VALUES (%s, %s, %s, %s)",
                ("Demo User", DEMO_EMAIL, hash_password(secrets.token_urlsafe(24)), None))
            conn.commit()
            cursor.execute("SELECT * FROM users WHERE email=%s", (DEMO_EMAIL,))
            user = cursor.fetchone()
    except Exception as e:
        conn.rollback()
        st.error(f"Demo is unavailable right now: {e}")
        return
    try:
        seed_demo_data(user[0])
    except Exception:
        conn.rollback()  # sample data is optional; still let the visitor in
        return
    st.session_state.logged_in = True
    st.session_state.user_id = user[0]
    st.session_state.user_name = user[1]
    st.session_state.user_email = user[2]
    st.session_state.is_demo = True
    st.rerun()

if st.query_params.get("demo") == "1" and not st.session_state.get("logged_in"):
    start_demo()

def block_in_demo(what="This feature"):
    if st.session_state.get("is_demo"):
        st.info(f"🔒 {what} is disabled in the demo account.")
        return True
    return False

# ==========================
# LOGIN PAGE
# ==========================
if not st.session_state.get("logged_in"):
    col1, col2, col3 = st.columns([1, 1.2, 1])
    with col2:
        st.markdown("""
        <div style='font-size:50px; animation: pulse 2s infinite;'>💪</div>
<div style='text-align:center; padding: 50px 0 30px 0; animation: fadeIn 1s ease-in-out;'>
        <div style='border-radius:15px; animation: pulse 2s infinite; margin-bottom:20px;'>
    <div style='color:#555; font-size:13px; margin-top:8px; letter-spacing:3px; text-transform:uppercase;'>
        Train Hard • Track Smart • Live Fit
    </div>
</div>
""", unsafe_allow_html=True)


        if st.button("👀 Try demo — no sign-up needed", key="demo_btn", use_container_width=True):
            start_demo()

        tab1, tab2 = st.tabs(["🔐 Login", "✨ Sign Up"])

        with tab1:
            st.markdown("<br>", unsafe_allow_html=True)
            with st.form("login_form"):
                login_email = st.text_input("Email Address", placeholder="you@example.com", key="login_email")
                login_password = st.text_input("Password", type="password", placeholder="Enter your password", key="login_password")
                login_submitted = st.form_submit_button("Login →")
            st.markdown("<br>", unsafe_allow_html=True)
            with st.expander("Forgot Password?"):
                fp_email = st.text_input("Your Email", key="fp_email")
                fp_answer = st.text_input("Security Answer: What's your favorite sport?", key="fp_answer")
                fp_new_pw = st.text_input("New Password", type="password", key="fp_new_pw")
                if st.button("Reset Password", key="fp_btn"):
                    cursor.execute("SELECT security_answer FROM users WHERE email=%s", (fp_email,))
                    row = cursor.fetchone()
                    if not row:
                        st.error("No account found with that email.")
                    elif row[0] is None or row[0].strip().lower() != fp_answer.strip().lower():
                        st.error("Incorrect answer.")
                    elif len(fp_new_pw) < 6:
                        st.error("New password must be at least 6 characters.")
                    else:
                        cursor.execute("UPDATE users SET password=%s WHERE email=%s", (hash_password(fp_new_pw), fp_email)) 
                        conn.commit()
                        st.success("✅ Password reset! Please login.")
            if login_submitted:
                if not login_email or not login_password:
                    st.error("Please enter your email and password.")
                else:
                    cursor.execute("SELECT * FROM users WHERE email=%s", (login_email,))
                    user = cursor.fetchone()
                    if user and check_password(login_password, user[3]):
                        st.session_state.logged_in = True
                        st.session_state.user_id = user[0]
                        st.session_state.user_name = user[1]
                        st.session_state.user_email = user[2]
                        try:
                            cursor.execute("UPDATE users SET last_login = now() WHERE id = %s", (user[0],))
                            conn.commit()
                        except Exception:
                            conn.rollback()
                        st.rerun()
                    else:
                        st.error("❌ Invalid email or password.")

        with tab2:
            st.markdown("<br>", unsafe_allow_html=True)
            name = st.text_input("Full Name", placeholder="Your Name", key="signup_name")
            email = st.text_input("Email Address", placeholder="you@example.com", key="signup_email")
            password = st.text_input("Password", type="password", placeholder="Min 6 characters", key="signup_password")
            confirm = st.text_input("Confirm Password", type="password", placeholder="Repeat password", key="confirm_password")
            security_answer = st.text_input("Security Question: What's your favorite sport?", key="signup_security")
            st.markdown("<br>", unsafe_allow_html=True)
            with st.expander("📄 Privacy Policy"):
                st.markdown(PRIVACY_POLICY_TEXT)
            with st.expander("📄 Terms of Service"):
                st.markdown(TERMS_OF_SERVICE_TEXT)
            agree_terms = st.checkbox("I agree to the Privacy Policy and Terms of Service")
            if st.button("Create Account →", key="signup_btn"):
                if not agree_terms:
                    st.error("You must agree to the Privacy Policy and Terms of Service to create an account.")
                elif not name or not email or not password:
                    st.error("Please fill in all fields.")
                elif password != confirm:
                    st.error("Passwords do not match.")
                elif len(password) < 6:
                    st.error("Password must be at least 6 characters.")
                else:
                    try:
                        cursor.execute("INSERT INTO users(name, email, password, security_answer) VALUES (%s, %s, %s, %s)", (name, email, hash_password(password), security_answer)) 
                        conn.commit()
                        st.success("✅ Account created! Please login.")
                    except Exception as e:
                        conn.rollback()
                        st.error(f"Email already registered or error: {e}")

        st.markdown("""<div style='text-align:center; padding:30px 0; color:#333; font-size:12px;'>© 2026 MyFitPro • Built for Champions 🏆</div>""", unsafe_allow_html=True)
    st.stop()

# ==========================
# FULL APP AFTER LOGIN
# ==========================
uid = st.session_state.user_id
uname = st.session_state.user_name
if st.session_state.get("is_demo"):
    st.info("👀 You're exploring a demo account. Sign up to save your own data.")

def load_csv(f):
    try: return pd.read_csv(f)
    except: return pd.DataFrame()

os.makedirs("data", exist_ok=True)

# ---- Loading the user's data -------------------------------------------------
# The database is in another region, so every query costs a network round trip.
# All of the user's logs are fetched in ONE query and kept for this session until
# something is written (conn.version changes), the day changes, or 2 minutes pass.
_DATA_TTL_S = 120
_USER_TABLES = [   # (variable, table, columns, names in the app, text columns)
    ("workouts", "workouts", "date, exercise, duration, calories", ["Date", "Exercise", "Duration", "CaloriesBurned"], {"Date", "Exercise"}),
    ("weights", "weights", "date, weight", ["Date", "Weight"], {"Date"}),
    ("sleep_log", "sleep", "date, hours, quality", ["Date", "Hours", "Quality"], {"Date", "Quality"}),
    ("nutrition_log", "nutrition", "date, meal, calories, protein_g, carbs_g, fats_g",
     ["Date", "Meal", "Calories", "Protein_g", "Carbs_g", "Fats_g"], {"Date", "Meal"}),
    ("measurements_log", "measurements", "date, chest, waist, hips, left_arm, right_arm, neck, left_thigh, right_thigh, calves",
     ["Date", "Chest", "Waist", "Hips", "Left_Arm", "Right_Arm", "Neck", "Left_Thigh", "Right_Thigh", "Calves"], {"Date"}),
    ("supplements_log", "supplements", "date, supplement, dosage, timing", ["Date", "Supplement", "Dosage", "Timing"],
     {"Date", "Supplement", "Dosage", "Timing"}),
    ("cardio_log", "cardio", "date, activity, distance_km, duration_min, calories, avg_speed_kmh, notes",
     ["Date", "Activity", "Distance_km", "Duration_min", "Calories", "Avg_Speed_kmh", "Notes"], {"Date", "Activity", "Notes"}),
    ("recovery_log", "recovery", "date, recovery_score, notes", ["Date", "Recovery_Score", "Notes"], {"Date", "Notes"}),
    ("personal_records", "personal_records", "date, exercise, weight_kg, reps", ["Date", "Exercise", "Weight_kg", "Reps"], {"Date", "Exercise"}),
    ("water_all", "water", "date, glasses", ["Date", "Glasses"], {"Date"}),
]


def cached(name, fn):
    """fn() once per session until data changes (any commit), the day changes or the TTL ends."""
    store = st.session_state.setdefault("_dbcache", {})
    sig = (uid, getattr(conn, "version", 0), str(datetime.date.today()), int(time.time() // _DATA_TTL_S))
    if store.get("_sig") != sig:
        store.clear()
        store["_sig"] = sig
    if name not in store:
        store[name] = fn()
    v = store[name]
    return v.copy() if isinstance(v, (pd.DataFrame, dict, list)) else v


def _load_user_data():
    sql = "SELECT " + ", ".join(
        f"(SELECT coalesce(json_agg(json_build_array({cols}) ORDER BY id), '[]'::json) FROM {table} WHERE user_id = %s)"
        for _, table, cols, _, _ in _USER_TABLES)
    try:
        cursor.execute(sql, (uid,) * len(_USER_TABLES))
        row = cursor.fetchone()
    except Exception:
        row = None
    out = {}
    for i, (var, table, cols, names, text_cols) in enumerate(_USER_TABLES):
        if row is not None:
            df = pd.DataFrame(row[i] or [], columns=names)
            for c in names:
                if c not in text_cols:
                    df[c] = pd.to_numeric(df[c], errors="coerce")
        else:   # fallback: one query per table, as before
            df = pd.read_sql_query(f"SELECT {cols} FROM {table} WHERE user_id = %s ORDER BY id", conn, params=(uid,))
            df.columns = names
        out[var] = df
    return out


_ud = cached("user_data", _load_user_data)
workouts, weights, sleep_log, nutrition_log = (_ud["workouts"].copy(), _ud["weights"].copy(),
                                               _ud["sleep_log"].copy(), _ud["nutrition_log"].copy())
measurements_log, supplements_log, cardio_log = (_ud["measurements_log"].copy(), _ud["supplements_log"].copy(),
                                                 _ud["cardio_log"].copy())
recovery_log, personal_records, water_all = (_ud["recovery_log"].copy(), _ud["personal_records"].copy(),
                                             _ud["water_all"].copy())
def _ensure_cols(df, cols):
    if df is None:
        return pd.DataFrame(columns=cols)
    if len(df.columns) == len(cols):
        df.columns = cols
        return df
    if df.empty:
        return pd.DataFrame(columns=cols)
    return df

workouts = _ensure_cols(workouts, ["Date", "Exercise", "Duration", "CaloriesBurned"])
weights = _ensure_cols(weights, ["Date", "Weight"])
sleep_log = _ensure_cols(sleep_log, ["Date", "Hours", "Quality"])
nutrition_log = _ensure_cols(nutrition_log, ["Date", "Meal", "Calories", "Protein_g", "Carbs_g", "Fats_g"])
measurements_log = _ensure_cols(measurements_log, ["Date", "Chest", "Waist", "Hips", "Left_Arm", "Right_Arm", "Neck", "Left_Thigh", "Right_Thigh", "Calves"])
supplements_log = _ensure_cols(supplements_log, ["Date", "Supplement", "Dosage", "Timing"])
cardio_log = _ensure_cols(cardio_log, ["Date", "Activity", "Distance_km", "Duration_min", "Calories", "Avg_Speed_kmh", "Notes"])
recovery_log = _ensure_cols(recovery_log, ["Date", "Recovery_Score", "Notes"])
personal_records = _ensure_cols(personal_records, ["Date", "Exercise", "Weight_kg", "Reps"])

goals = {"target_weight":75,"height_cm":165,"weekly_workout_goal":5,"daily_calories_goal":2000,"daily_water_goal":8,"daily_sleep_goal":8}
goal_file = f"data/{uid}_goals.json"
if os.path.exists(goal_file):
    try:
        with open(goal_file) as f: goals = json.load(f)
    except (json.JSONDecodeError, ValueError):
        pass

profile = {"name":uname,"age":25,"fitness_level":"Beginner","goal":"Get Fit","gender":"Male"}
profile_file = f"data/{uid}_profile.json"
if os.path.exists(profile_file):
    try:
        with open(profile_file) as f: profile = json.load(f)
    except (json.JSONDecodeError, ValueError):
        pass

today = datetime.date.today()

# --- Digital Twin: recompute + persist today's Physiq Score snapshot ---
try:
    twin_result = dt.compute_physiq_score(workouts, weights, sleep_log, nutrition_log, recovery_log, goals, profile)
    _twin_sig = (uid, str(today), twin_result.get("physiq_score"),
                 tuple(sorted((twin_result.get("sub_scores") or {}).items())))
    if st.session_state.get("_twin_saved") != _twin_sig:
        dt.save_twin_snapshot(conn, cursor, uid, twin_result)
        st.session_state["_twin_saved"] = _twin_sig
except Exception:
    twin_result = None

if not workouts.empty and "Date" in workouts.columns:
    if pd.to_datetime(workouts["Date"]).dt.date.eq(today).sum() == 0:
        st.toast("Do not forget to log your workout today!")

st.sidebar.markdown(f"""
<div style='text-align:center; padding: 20px 0;'>
    <div style='font-size:28px; font-weight:900; color:#FFFFFF;'>💪 MyFit<span style='color:#FF4B4B;'>Pro</span></div>
    <div style='color:#888; font-size:13px; margin-top:4px;'>👤 {uname}</div>
</div>
""", unsafe_allow_html=True)
st.sidebar.divider()

nav_options = [
    "🏠 Dashboard","✨ For You","🧬 Digital Twin","🎯 AI Coach","🔮 Progress Prediction","🔬 AI Body Composition","🎥 Form Check","⭐ Upgrade to Pro","📊 Analytics","⚡ Quick Log","🏋️ Add Workout","⚖️ Add Weight",
    "💧 Water Tracker","💤 Sleep Tracker","🍎 Nutrition Tracker","🍽️ Meal Planner",
    "🔥 Calories Goal","📉 Calorie Deficit","🧮 Macro Calculator","🎯 Fitness Goals",
    "🏆 Achievements","🏅 Personal Records","📆 Workout Calendar","🗓️ Streak Heatmap",
    "💬 AI Chatbot","🤖 AI Fitness Tips","⚡ HIIT Generator","💪 Exercise Library",
    "🏋️ Split Tracker","🧘 Recovery Tracker","📝 Workout Notes","🔢 1RM Calculator",
    "💉 Body Fat Calculator","📸 Progress Photos","🗓️ Workout Planner","⏱️ Workout Timer",
    "📊 Body Measurements","💊 Supplement Tracker","🏃 Cardio Tracker",
    "📈 Leaderboard","📤 Export Data","🧪 Evaluation","👤 User Profile"
]
if st.session_state.get("nav_select") not in nav_options:
    st.session_state.nav_select = "🏠 Dashboard"
if "nav_history" not in st.session_state:
    st.session_state.nav_history = []
if "nav_redirect" in st.session_state:
    if st.session_state.nav_select != st.session_state.nav_redirect:
        st.session_state.nav_history.append(st.session_state.nav_select)
    st.session_state.nav_select = st.session_state.pop("nav_redirect")
prev_page = st.session_state.nav_select
page = st.sidebar.selectbox("Navigation", nav_options, key="nav_select")
if page != prev_page and (not st.session_state.nav_history or st.session_state.nav_history[-1] != prev_page):
    st.session_state.nav_history.append(prev_page)
st.sidebar.divider()
# Groot lives on the Dashboard and listens there all the time. On the other pages
# this optional switch listens for "Hey Groot …" and hands the command to the Dashboard.
with st.sidebar:
    if st.toggle("🎙️ Hey Groot on other pages", key="groot_handsfree",
                 help="Say “Hey Groot” followed by what you want, e.g. “Hey Groot, I drank two glasses of water”. "
                      "Groot answers from the Dashboard. Works in Chrome or Edge."):
        _gw_lang_name = st.selectbox("Groot listens in", list(groot_wake.WAKE_LANGS), key="groot_wake_lang",
                                     label_visibility="collapsed")
        # On the Dashboard, Groot's own panel is listening; one microphone user at a time
        _gw_val = (groot_wake.listen(lang=groot_wake.WAKE_LANGS[_gw_lang_name], key="groot_wake")
                   if page != "🏠 Dashboard" else None)
        _gw_cmd = groot_wake.new_command(_gw_val, st.session_state.get("groot_last_ts"))
        if _gw_cmd:
            st.session_state.groot_last_ts = _gw_val["ts"]
            st.session_state.groot_pending = _gw_cmd
            st.session_state.nav_redirect = "🏠 Dashboard"
            st.rerun()
    else:
        st.session_state.pop("groot_pending", None)
st.sidebar.divider()
if st.sidebar.button("🚪 Logout"):
    st.session_state.clear()
    st.rerun()
st.sidebar.caption("📈 Progress > Perfection")

def get_streak(df):
    if df.empty or "Date" not in df.columns: return 0
    dates = sorted(pd.to_datetime(df["Date"]).dt.date.unique(), reverse=True)
    t = datetime.date.today()
    if dates[0] < t - datetime.timedelta(days=1): return 0
    s = 1
    for i in range(len(dates)-1):
        if (dates[i]-dates[i+1]).days == 1: s += 1
        else: break
    return s
def call_gemini(prompt):
    import urllib.request, json as j, time
    key = st.secrets["GEMINI_API_KEY"]
    payload = j.dumps({"contents":[{"parts":[{"text":prompt}]}]}).encode()
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent",
        data=payload,
        headers={"Content-Type":"application/json", "x-goog-api-key": key},
        method="POST"
    )
    last_error = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return j.loads(r.read())["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            last_error = e
            time.sleep(2)
    raise last_error
def save_csv(df, filename):
    df.to_csv(filename, index=False)

def download_csv(df, filename):
    b64 = base64.b64encode(df.to_csv(index=False).encode()).decode()
    st.markdown(f'<a href="data:file/csv;base64,{b64}" download="{filename}">📥 Download {filename}</a>', unsafe_allow_html=True)

if page != "🏠 Dashboard":
    back_col, _ = st.columns([1, 6])
    with back_col:
        if st.button("⟵　Back", key="back_btn", use_container_width=True):
            st.session_state.nav_redirect = "🏠 Dashboard"
            st.rerun()
    st.divider()

def render_groot():
    """Groot on the Dashboard: asleep until "Hey Groot", then listens, answers out loud, shows nothing while it works."""
    st.markdown(groot_hud.HIDE_PROCESSING_CSS, unsafe_allow_html=True)
    g_water = water_all.copy()
    try:
        g_hist = cached("twin_hist_90", lambda: dt.get_twin_history(conn, uid))
    except Exception:
        g_hist = None
    facts = groot.build_facts(today, goals, workouts, weights, sleep_log, nutrition_log, g_water, twin_result, g_hist)
    try:
        recs = reco.recommend(today, profile, goals, workouts, weights, sleep_log, nutrition_log, recovery_log,
                              g_water, cached("soreness", lambda: reco.latest_soreness(conn, uid, today)), limit=5)
        answered = cached("answered", lambda: reco.responses_for_day(conn, uid, today))
        recs = [r for r in recs if answered.get(r["id"]) not in ("not_for_me", "done")]
    except Exception:
        recs = []
    try:
        fc = fcast.forecast(weights, "Date", "Weight", 56)
        eta = fcast.eta_to_target(fc, goals["target_weight"]) if fc.get("ok") and goals.get("target_weight") else None
    except Exception:
        eta = None
    msgs = st.session_state.setdefault("groot_messages", [])

    def undo(handle):
        return groot.undo(conn, cursor, uid, handle)

    def execute(name, args):
        if name == "undo_last":                        # "undo that" in any language, via Gemini
            said, acts = groot_hud.undo_last(st.session_state.get("groot_reply"), undo)
            return {"ok": bool(acts), "tool": name, "summary": f"Removed: {acts[0]['summary']}" if acts else said,
                    "data": {"result": said}, "undo": None, "page": None}
        return groot.run_tool(name, args, conn=conn, cursor=cursor, uid=uid, today=today, facts=facts,
                               goals=goals, weights=weights, recs=recs,
                               forecast_fn=fcast.forecast, eta_fn=fcast.eta_to_target)

    def reply(user, text, actions=(), nav=None, lang="en-IN", translate=False):
        """translate=True for Groot's fixed English lines (greeting, 'I'm up', undo...):
        they are put into the chosen language first."""
        if translate and lang != "en-IN":
            try:
                text = groot.localize(text, lang, st.secrets["GEMINI_API_KEY"])
            except Exception:
                pass
        st.session_state.groot_reply = groot_hud.make_reply(user, text, actions, nav=nav, lang=lang,
                                                            synthesize=coachai.synthesize_groot)

    def say(text, lang="en-IN", via="always"):
        prev = st.session_state.get("groot_reply")
        if groot_hud.is_voice_undo(text):
            said, acts = groot_hud.undo_last(prev, undo)
            reply(text, said, acts, lang=lang, translate=True)
            return
        system = groot.system_instruction(uname, str(today), facts) + groot.language_note(lang)
        if via == "always":
            system += groot.ALWAYS_ON_NOTE
        fixed = False
        try:
            said, acts = groot.respond(text, msgs, system, st.secrets["GEMINI_API_KEY"], execute)
        except groot.QuotaError as e:
            said, acts, fixed = str(e), [], True
        except Exception as e:
            print(f"[groot] {type(e).__name__}: {e}", file=sys.stderr)
            said, acts, fixed = "Ugh, my connection dropped for a second. Say that again?", [], True
        if groot.is_ignored(said, acts):
            st.session_state.groot_reply = groot_hud.silent_reply()
            return
        msgs.append({"role": "user", "text": text, "voice": via != "type"})
        msgs.append({"role": "assistant", "text": said, "actions": acts})
        del msgs[:-2 * groot.HISTORY_TURNS]
        nav = [a["page"] for a in acts if a.get("ok") and a.get("page") in nav_options]
        reply(text, said, acts, nav=nav[-1] if nav else None, lang=lang, translate=fixed)

    pending = st.session_state.pop("groot_pending", None)        # "Hey Groot …" said on another page
    if pending:
        st.session_state.groot_awake = True
        say(pending, groot_wake.WAKE_LANGS.get(st.session_state.get("groot_wake_lang"), "en-IN"), via="wake")
        st.rerun()

    last = st.session_state.get("groot_reply")
    stats = groot_hud.hud_stats(facts, streak=get_streak(workouts), eta=eta, weights=weights)
    # Groot is asleep after every sign-in until "Hey Groot" wakes it
    event = groot_hud.show(today=stats["today"], reply=last,
                           awake=st.session_state.get("groot_awake", False), key="groot_hud")
    if last:
        last["fresh"] = False                                   # each reply is spoken once
    cmd = groot_hud.new_event(event, st.session_state.get("groot_hud_ts"))
    if not cmd:
        return
    st.session_state.groot_hud_ts = cmd["ts"]
    lang = cmd.get("lang") or st.session_state.get("groot_lang", "en-IN")
    st.session_state.groot_lang = lang
    if cmd["type"] == "say":
        say(cmd["text"], cmd["lang"], cmd["via"])
    elif cmd["type"] == "wake":
        st.session_state.groot_awake = True
        first_time = not st.session_state.get("groot_greeted")
        st.session_state.groot_greeted = True
        if cmd["text"]:
            say(cmd["text"], cmd["lang"], via="wake")
        elif first_time:                                        # first wake after sign-in: the day summary
            reply(None, groot.daily_briefing(uname, facts, recs[0] if recs else None, eta), lang=lang,
                  translate=True)
        else:
            reply(None, random.choice(["Hey! I'm here. What's up?", "Yo, I'm back. What's going on?",
                                       "Hey hey! Missed me? What's up?"]), lang=lang, translate=True)
    elif cmd["type"] == "sleep":
        st.session_state.groot_awake = False
        if cmd["auto"]:
            st.session_state.groot_reply = groot_hud.silent_reply()
        else:
            reply(None, random.choice(["Alright, catch you later! Just say Hey Groot when you need me.",
                                       "Cool, I'll take a nap. Call me anytime.",
                                       "Okay, talk later!"]), lang=lang, translate=True)
    elif cmd["type"] == "undo" and last and cmd["reply"] == last["id"]:
        said, acts = groot_hud.undo_action(last, cmd["i"], undo)
        reply(None, said, acts, lang=lang, translate=True)
    elif cmd["type"] == "nav" and cmd["page"] in nav_options:
        st.session_state.nav_redirect = cmd["page"]
    st.rerun()


if page == "🏠 Dashboard":
    _dash_head, _dash_groot = st.columns([3, 2], gap="medium")
    with _dash_groot:
        render_groot()
    with _dash_head:
        st.title(f"🏋️ Welcome back, {uname}!")

        # Today's status line
        streak = get_streak(workouts)
        if streak >= 3:
            st.success(f"🔥 You're on a {streak}-day streak — keep it going!")
        elif not workouts.empty and pd.to_datetime(workouts["Date"]).dt.date.max() == today:
            st.info("✅ Workout logged today. Nice work.")
        else:
            st.info("💤 No workout logged today yet — even a short one keeps the streak alive.")

    st.divider()

    # Key metrics row
    col1,col2,col3,col4 = st.columns(4)
    col1.metric("🏋️ Workouts", len(workouts))
    if not weights.empty:
        lat=weights.iloc[-1]["Weight"]; pr=weights.iloc[-2]["Weight"] if len(weights)>1 else lat
        col2.metric("⚖️ Weight", f"{lat} kg", delta=f"{round(lat-pr,1)} kg")
    else: col2.metric("⚖️ Weight","N/A")
    col3.metric("🔥 Calories", int(workouts["CaloriesBurned"].sum()) if not workouts.empty else 0)
    col4.metric("🔥 Streak", f"{streak} Days")

    st.divider()

    # PhysiqAI summary — the AI features at a glance (no API calls: all computed from logs)
    st.subheader("🧠 Your PhysiqAI Summary")
    pa1, pa2, pa3 = st.columns(3)
    with pa1:
        _ps = twin_result.get("physiq_score") if twin_result else None
        st.metric("🧬 Physiq Score", f"{_ps:.0f}/100" if _ps is not None else "—")
        st.caption("Your overall fitness score" if _ps is not None else "Log a few days to unlock it")
        if st.button("View Digital Twin", key="dash_ai_twin", use_container_width=True):
            st.session_state.nav_redirect = "🧬 Digital Twin"; st.rerun()
    with pa2:
        try:
            _dash_water = water_all.copy()
            _dash_recs = reco.recommend(today, profile, goals, workouts, weights, sleep_log, nutrition_log,
                                        recovery_log, _dash_water, cached("soreness", lambda: reco.latest_soreness(conn, uid, today)), limit=6)
            _dash_answered = cached("answered", lambda: reco.responses_for_day(conn, uid, today))
            _dash_recs = [r for r in _dash_recs if _dash_answered.get(r["id"]) not in ("not_for_me", "done")]
        except Exception:
            _dash_recs = []
        st.caption("✨ Top pick today")
        st.markdown(f"**{_dash_recs[0]['title'] if _dash_recs else 'All caught up'}**")
        st.caption(_dash_recs[0]["why"] if _dash_recs else "Nothing pending for today 🎉")
        if st.button("See all For You", key="dash_ai_reco", use_container_width=True):
            st.session_state.nav_redirect = "✨ For You"; st.rerun()
    with pa3:
        try:
            _dash_fc = fcast.forecast(weights, "Date", "Weight", 56)
        except Exception:
            _dash_fc = {"ok": False}
        if _dash_fc.get("ok"):
            st.metric("🔮 Weight in 8 weeks", f"{_dash_fc['end']['Mean']:.1f} kg",
                      delta=f"{_dash_fc['slope_per_week']:+.2f} kg/week", delta_color="off")
            st.caption(f"Likely {_dash_fc['end']['Low']:.1f}–{_dash_fc['end']['High']:.1f} kg")
        else:
            st.metric("🔮 Weight in 8 weeks", "—")
            st.caption("Log weight on a few different days to unlock")
        if st.button("View prediction", key="dash_ai_pred", use_container_width=True):
            st.session_state.nav_redirect = "🔮 Progress Prediction"; st.rerun()

    st.divider()

    # Today's Focus card
    st.subheader("📋 Today's Focus")
    water_today = int(pd.to_numeric(water_all.loc[water_all["Date"] == str(today), "Glasses"], errors="coerce").fillna(0).sum())
    water_goal = goals.get("daily_water_goal", 8)

    fcol1, fcol2, fcol3 = st.columns(3)
    with fcol1:
        st.metric("💧 Water Today", f"{water_today}/{water_goal} glasses")
        st.progress(min(water_today/water_goal, 1.0) if water_goal else 0)
    with fcol2:
        if not sleep_log.empty:
            last_sleep = sleep_log.sort_values("Date").iloc[-1]["Hours"]
            st.metric("💤 Last Night's Sleep", f"{last_sleep} hrs")
        else:
            st.metric("💤 Last Night's Sleep", "No data")
    with fcol3:
        if not recovery_log.empty:
            last_recovery = recovery_log.sort_values("Date").iloc[-1]["Recovery_Score"]
            st.metric("🧘 Recovery Score", f"{last_recovery}/10")
        else:
            st.metric("🧘 Recovery Score", "No data")

    st.divider()

    # Quick actions
    st.subheader("⚡ Quick Actions")
    qa1,qa2,qa3 = st.columns(3)
    with qa1:
        if st.button("🏋️ Log Workout", use_container_width=True):
            st.session_state.nav_redirect = "🏋️ Add Workout"; st.rerun()
    with qa2:
        if st.button("⚖️ Log Weight", use_container_width=True):
            st.session_state.nav_redirect = "⚖️ Add Weight"; st.rerun()
    with qa3:
        if st.button("💧 Log Water", use_container_width=True):
            st.session_state.nav_redirect = "💧 Water Tracker"; st.rerun()

    st.divider()

    # This week progress
    if not workouts.empty:
        workouts["Date"]=pd.to_datetime(workouts["Date"])
        this_week=workouts[workouts["Date"]>=pd.Timestamp.today()-pd.Timedelta(days=6)]
        gd=goals.get("weekly_workout_goal",5); dd=this_week["Date"].dt.date.nunique()
        st.subheader("📅 This Week")
        col_a,col_b,col_c=st.columns(3)
        col_a.metric("Days This Week",f"{dd}/{gd}"); col_b.metric("Duration",f"{int(this_week['Duration'].sum())} min"); col_c.metric("Calories",int(this_week["CaloriesBurned"].sum()))
        st.progress(min(dd/gd,1.0))
        weekly_cal = this_week.groupby(this_week["Date"].dt.date)["CaloriesBurned"].sum().reset_index()
        fig = px.bar(weekly_cal, x="Date", y="CaloriesBurned")
        fig.update_traces(marker_color="#FF4B4B")
        st.plotly_chart(styled_chart(fig, height=280), use_container_width=True, key="chart1")
        st.divider()

    # Weight goal
    if not weights.empty:
        tw=goals.get("target_weight",75); cw=weights.iloc[-1]["Weight"]; h=goals.get("height_cm",165); bmi=cw/(h/100)**2
        col1,col2=st.columns(2)
        with col1:
            st.subheader("🎯 Weight Goal")
            # Progress from the FIRST logged weight toward the target, so it works
            # for losing and gaining (current/target showed 100% for anyone losing).
            sw = float(weights.iloc[0]["Weight"])
            if tw and abs(sw - tw) > 0.05:
                progress_pct = max(0.0, min((sw - cw) / (sw - tw), 1.0))
            else:
                progress_pct = 1.0 if tw and abs(cw - tw) <= 0.5 else 0.0
            st.progress(progress_pct)
            st.write(f"{cw} kg → {tw} kg  •  {round(progress_pct*100)}% there")
        with col2:
            st.subheader("🧮 BMI"); st.metric("BMI",round(bmi,1))
            if bmi<18.5: st.info("Underweight")
            elif bmi<25: st.success("Normal Weight ✅")
            elif bmi<30: st.warning("Overweight")
            else: st.error("Obese")
        st.divider()

    # Trend charts
    col1,col2=st.columns(2)
    with col1:
        if not workouts.empty:
            st.subheader("📈 Calories Burned")
            wc=workouts.copy(); wc["Date"]=pd.to_datetime(wc["Date"])
            cal_daily = wc.groupby(wc["Date"].dt.date)["CaloriesBurned"].sum().reset_index()
            fig = px.line(cal_daily, x="Date", y="CaloriesBurned", markers=True)
            st.plotly_chart(styled_chart(fig), use_container_width=True, key="chart2")
    with col2:
        if not weights.empty:
            st.subheader("📈 Weight")
            weights["Date"]=pd.to_datetime(weights["Date"])
            fig = px.line(weights, x="Date", y="Weight", markers=True)
            st.plotly_chart(styled_chart(fig), use_container_width=True, key="chart3")

    st.divider()

    # Recent activity feed
    st.subheader("🕘 Recent Activity")
    activity = []
    if not workouts.empty:
        for _, row in workouts.sort_values("Date", ascending=False).head(3).iterrows():
            activity.append((row["Date"], f"🏋️ {row['Exercise']} — {row['Duration']} min"))
    if not weights.empty:
        w2 = weights.copy(); w2["Date"]=pd.to_datetime(w2["Date"])
        for _, row in w2.sort_values("Date", ascending=False).head(2).iterrows():
            activity.append((row["Date"], f"⚖️ Logged weight — {row['Weight']} kg"))
    if not sleep_log.empty:
        s2 = sleep_log.copy(); s2["Date"]=pd.to_datetime(s2["Date"])
        for _, row in s2.sort_values("Date", ascending=False).head(2).iterrows():
            activity.append((row["Date"], f"💤 Logged sleep — {row['Hours']} hrs"))
    if activity:
        activity.sort(key=lambda x: x[0], reverse=True)
        for act_date, text in activity[:5]:
            days_ago = (pd.Timestamp.today().normalize() - pd.Timestamp(act_date).normalize()).days
            when = "Today" if days_ago==0 else ("Yesterday" if days_ago==1 else f"{days_ago} days ago")
            st.write(f"{text}  •  _{when}_")
    else:
        st.info("No activity yet — log a workout to get started!")
        st.divider()

    # Personal Records highlight
    if not personal_records.empty:
        st.subheader("🏅 Personal Record Highlight")
        best_pr = personal_records.sort_values("Weight_kg", ascending=False).iloc[0]
        st.markdown(f"""
        <div style='background:linear-gradient(135deg,#1A1A1A,#111111); border:2px solid #FF4B4B; border-radius:14px; padding:20px; text-align:center;'>
            <div style='font-size:14px; color:#888;'>Your Heaviest Lift</div>
            <div style='font-size:28px; font-weight:900; color:#FF4B4B;'>{best_pr['Exercise']}</div>
            <div style='font-size:20px; color:white;'>{best_pr['Weight_kg']} kg × {best_pr['Reps']} reps</div>
        </div>
        """, unsafe_allow_html=True)
        st.divider()

    # Achievements highlight
    tw_ach=len(workouts); streak_ach=get_streak(workouts); tc_ach=int(workouts["CaloriesBurned"].sum()) if not workouts.empty else 0
    badges_unlocked = sum([tw_ach>=1, tw_ach>=10, tw_ach>=50, streak_ach>=3, streak_ach>=7, tc_ach>=500, tc_ach>=5000])
    st.subheader("🏆 Achievements")
    st.info(f"You've unlocked **{badges_unlocked}** badges so far. Visit Achievements to see them all!")
    st.divider()

    # Quick access grid to remaining features
    st.subheader("🔗 Quick Access")
    qa_row1 = st.columns(5)
    qa_links_1 = [
        ("📈 Leaderboard", "📈 Leaderboard"),
        ("👤 Profile", "👤 User Profile"),
        ("📤 Export", "📤 Export Data"),
        ("⏱️ Timer", "⏱️ Workout Timer"),
        ("📝 Notes", "📝 Workout Notes"),
    ]
    for col, (label, target) in zip(qa_row1, qa_links_1):
        with col:
            if st.button(label, use_container_width=True, key=f"qa_{target}"):
                st.session_state.nav_redirect = target; st.rerun()

    qa_row2 = st.columns(5)
    qa_links_2 = [
        ("💬 AI Chat", "💬 AI Chatbot"),
        ("🏅 Records", "🏅 Personal Records"),
        ("🏆 Achievements", "🏆 Achievements"),
        ("🔥 Cal Goal", "🔥 Calories Goal"),
        ("⚡ Quick Log", "⚡ Quick Log"),
    ]
    for col, (label, target) in zip(qa_row2, qa_links_2):
        with col:
            if st.button(label, use_container_width=True, key=f"qa_{target}"):
                st.session_state.nav_redirect = target; st.rerun()
            
elif page == "🔮 Progress Prediction":
    st.header("🔮 Progress Prediction")
    st.caption("Where you're heading if you keep doing what you've been doing — a trend fitted only to your own logged history. "
               "The shaded band is the likely range (80%): it widens the further ahead you look, and when your data is sparse or noisy.")
    horizon_weeks = st.select_slider("Look ahead", options=[4, 8, 12], value=8,
                                     format_func=lambda w: f"{w} weeks", key="pred_horizon")
    horizon_days = horizon_weeks * 7

    def _pred_metrics(fc, unit, decimals=1):
        e = fc["end"]
        c1, c2, c3 = st.columns(3)
        with c1:
            st.metric("Your trend today", f"{fc['trend_today']:.{decimals}f}{unit}")
        with c2:
            st.metric("Change per week", f"{fc['slope_per_week']:+.2f}{unit}")
        with c3:
            st.metric(f"In {horizon_weeks} weeks", f"{e['Mean']:.{decimals}f}{unit}")
        st.caption(f"Likely range in {horizon_weeks} weeks: **{e['Low']:.{decimals}f} – {e['High']:.{decimals}f}{unit}** (80%).")

    def _pred_footnotes(fc, unit):
        if fc["stale_days"] > 14:
            st.caption(f"⏳ Your last entry was {fc['stale_days']} days ago, so the range is wider than it would be with recent data.")
        bt = fc["backtest"]
        if bt:
            trend_mae, naive_mae, n_test = bt
            verdict = "beat" if trend_mae < naive_mae else "did not beat"
            st.caption(f"🧪 Accuracy check: trained on your earlier entries, the trend predicted your last {n_test} "
                       f"within ±{trend_mae:.2f}{unit} on average, and {verdict} simply assuming no change (±{naive_mae:.2f}{unit}).")
        else:
            st.caption("🧪 An accuracy check unlocks once you have 8 days of entries.")
        st.caption(f"Based on {fc['n']} days of entries across {fc['span_days']} days. This is a straight-line projection of your "
                   f"recent trend — real progress usually curves and plateaus, so treat it as a guide, not a promise.")

    tab_pw, tab_pp = st.tabs(["⚖️ Weight", "🧬 Physiq Score"])

    with tab_pw:
        fc_w = fcast.forecast(weights, "Date", "Weight", horizon_days)
        if not fc_w["ok"]:
            st.info(f"⚖️ {fc_w['reason']} Add entries on the '⚖️ Add Weight' page.")
        else:
            target_w = goals.get("target_weight")
            _pred_metrics(fc_w, " kg")
            if target_w:
                tw = float(target_w)
                eta = fcast.eta_to_target(fc_w, tw)
                status = eta["status"]
                if status == "at_target":
                    st.success(f"🎯 You're at your {tw:g} kg target — nice work.")
                elif status == "on_track":
                    d = eta["days"]
                    when = f"~{d} days" if d < 21 else f"~{round(d / 7)} weeks"
                    st.info(f"🎯 At this pace you'd reach {tw:g} kg around **{eta['date']:%d %b %Y}** ({when}).")
                elif status == "too_far":
                    st.info(f"🎯 At this pace, {tw:g} kg is more than two years away — the trend is very gentle.")
                elif status == "flat":
                    st.info(f"🎯 Your weight is holding steady, so there's no date for {tw:g} kg on the current trend.")
                else:
                    st.warning(f"🎯 Your trend is currently moving away from your {tw:g} kg target.")
            rate = fcast.weekly_rate_percent(fc_w)
            if rate > 1.0:
                st.warning(f"Your trend is changing by about {rate:.1f}% of body weight per week — faster than the roughly 0.5–1% "
                           f"per week often suggested for sustainable change. Worth checking with a coach or doctor if that isn't intended.")
            fig_w = fcast.forecast_figure(fc_w, "Weight (kg)", target=target_w, style=styled_chart)
            st.plotly_chart(fig_w, use_container_width=True, key="pred_weight_chart")
            _pred_footnotes(fc_w, " kg")

    with tab_pp:
        try:
            twin_hist = dt.get_twin_history(conn, uid, days=365)
        except Exception:
            twin_hist = pd.DataFrame(columns=["Date", "PhysiqScore"])
        fc_p = fcast.forecast(twin_hist, "Date", "PhysiqScore", horizon_days, clamp=(0, 100), min_points=5)
        if not fc_p["ok"]:
            st.info(f"🧬 {fc_p['reason']} Your Physiq Score is saved once per day you use MyFitPro, so this fills in as you keep logging.")
        else:
            _pred_metrics(fc_p, " pts", decimals=0)
            fig_p = fcast.forecast_figure(fc_p, "Physiq Score", style=styled_chart)
            fig_p.update_yaxes(range=[0, 100])
            st.plotly_chart(fig_p, use_container_width=True, key="pred_physiq_chart")
            _pred_footnotes(fc_p, " pts")

elif page == "✨ For You":
    st.title("✨ For You")
    st.caption("Today's recommendations, built from your own logs. Each one says why — tap a button to tell MyFitPro "
               "whether it helped, and it learns what to show you.")
    _water_all = water_all.copy()
    try:
        _sore = cached("soreness", lambda: reco.latest_soreness(conn, uid, today))
    except Exception:
        _sore = {}
    _recs = reco.recommend(today, profile, goals, workouts, weights, sleep_log, nutrition_log, recovery_log,
                           _water_all, _sore, limit=6)
    try:
        _answered = cached("answered", lambda: reco.responses_for_day(conn, uid, today))
    except Exception:
        _answered = {}
    _show = [r for r in _recs if _answered.get(r["id"]) != "not_for_me"]

    if not _show:
        st.success("You're all caught up for today. 🎉 Check back tomorrow.")
    for r in _show:
        with st.container(border=True):
            done = _answered.get(r["id"]) == "done"
            st.markdown(f"**{'✅ ' if done else ''}{r['title']}**  \n:gray[{r['category']}]")
            st.caption(f"Why: {r['why']}")
            st.write(r["action"])
            if r["detail"]:
                st.markdown("\n".join(f"- {x}" for x in r["detail"]))
            if _answered.get(r["id"]):
                st.caption({"done": "✅ Marked done", "helpful": "👍 Marked helpful"}.get(_answered[r["id"]], ""))
            c1, c2, c3, c4 = st.columns(4)
            for col, resp, label in ((c1, "done", "✅ Done"), (c2, "helpful", "👍 Helpful"), (c3, "not_for_me", "👎 Not for me")):
                with col:
                    if st.button(label, key=f"reco_{r['id']}_{resp}", use_container_width=True):
                        reco.save_feedback(conn, cursor, uid, today, r, resp)
                        st.rerun()
            if r["page"]:
                with c4:
                    if st.button("Open →", key=f"reco_{r['id']}_go", use_container_width=True):
                        st.session_state.nav_redirect = r["page"]
                        st.rerun()

    with st.expander("📊 How useful have these been?"):
        try:
            stats = reco.feedback_stats(conn, uid)
        except Exception:
            stats = {"rated": 0}
        if not stats["rated"]:
            st.caption("Rate a few recommendations and your stats will appear here.")
        else:
            st.metric("Recommendations you found useful", f"{stats['acceptance_rate'] * 100:.0f}%",
                      help="Done + Helpful, out of every recommendation you rated.")
            st.caption(f"{stats['accepted']} of {stats['rated']} rated recommendations.")
            for cat, c in sorted(stats["by_category"].items()):
                st.caption(f"{cat}: {c['accepted']}/{c['rated']} useful")

elif page == "🔬 AI Body Composition":
    st.header("🔬 AI Body Composition")
    st.caption("A visual, AI-assisted read of your own progress photos or videos.")

    real_bmi = None
    if not weights.empty and goals.get("height_cm"):
        try:
            latest_w = float(weights.sort_values("Date").iloc[-1]["Weight"])
            h_m = float(goals["height_cm"]) / 100
            real_bmi = round(latest_w / (h_m ** 2), 1)
        except Exception:
            real_bmi = None

    def _render_bc_result(score, bodyfat, build, text):
        cols = st.columns(3)
        with cols[0]:
            st.metric("Conditioning Score", f"{score}/100" if score is not None else "—")
        with cols[1]:
            st.metric("Est. Body Fat (visual)", bodyfat or "—")
        with cols[2]:
            st.metric("BMI (from your logged data)", real_bmi if real_bmi is not None else "Log height/weight")
        if build:
            st.caption(f"Build: {build}")
        st.caption("Conditioning Score and Body Fat are rough AI visual impressions from this one photo/video — not measurements. BMI above is calculated for real from your logged height and weight, not guessed.")
        if score is not None:
            st.progress(score / 100)
        st.markdown(text)

    tab_photo, tab_video = st.tabs(["📷 Photo", "🎥 Video"])

    with tab_photo:
        pd_dir = f"data/photos_{uid}"
        os.makedirs(pd_dir, exist_ok=True)
        photos = sorted(os.listdir(pd_dir), reverse=True) if os.path.exists(pd_dir) else []

        BC_SAVED, BC_LIVE = "🗂️ Saved progress photo", "📷 Take one now"
        if "bc_preselect_photo" in st.session_state:
            st.session_state["bc_photo_mode"] = BC_SAVED  # came from Progress Photos' Analyze button
        bc_mode = st.radio("Photo source", [BC_SAVED, BC_LIVE], horizontal=True, key="bc_photo_mode", label_visibility="collapsed")

        if bc_mode == BC_LIVE:
            shot = st.camera_input("Take a photo to analyze", key="bc_camera")
            if shot is not None and st.button("🔬 Analyze Photo with AI", use_container_width=True, key="bc_analyze_camera"):
                with st.spinner("Looking at your photo..."):
                    try:
                        score, bodyfat, build, analysis = bc.analyze_photo(shot.getvalue(), "camera.jpg", st.secrets["GEMINI_API_KEY"])
                        st.session_state["bc_last_photo_result"] = (score, bodyfat, build, analysis)
                        bc.save_analysis(conn, cursor, uid, str(today), "live camera photo", "photo", score, bodyfat, build, analysis)
                    except Exception as e:
                        st.error(f"Couldn't analyze that photo: {e}")
            if st.session_state.get("bc_last_photo_result"):
                _render_bc_result(*st.session_state["bc_last_photo_result"])
        elif not photos:
            st.info("No progress photos yet. Switch to '📷 Take one now' above, or upload one on the '📸 Progress Photos' page.")
        else:
            preselect = st.session_state.pop("bc_preselect_photo", None)
            default_index = photos.index(preselect) if preselect in photos else 0
            choice = st.selectbox("Choose a photo to analyze", photos, index=default_index, format_func=lambda p: p.replace("_", " ").replace(".jpg", ""))
            col_img, col_result = st.columns([1, 1.3])
            with col_img:
                st.image(f"{pd_dir}/{choice}", use_container_width=True)
            with col_result:
                if st.button("🔬 Analyze Photo with AI", use_container_width=True, key="bc_analyze_photo"):
                    with st.spinner("Looking at your photo..."):
                        try:
                            with open(f"{pd_dir}/{choice}", "rb") as f:
                                image_bytes = f.read()
                            score, bodyfat, build, analysis = bc.analyze_photo(image_bytes, choice, st.secrets["GEMINI_API_KEY"])
                            st.session_state["bc_last_photo_result"] = (score, bodyfat, build, analysis)
                            bc.save_analysis(conn, cursor, uid, str(today), choice, "photo", score, bodyfat, build, analysis)
                        except Exception as e:
                            st.error(f"Couldn't analyze that photo: {e}")
                if st.session_state.get("bc_last_photo_result"):
                    _render_bc_result(*st.session_state["bc_last_photo_result"])

    with tab_video:
        st.caption(f"Upload or record a short clip (a few seconds, under {bc.MAX_VIDEO_BYTES // 1_000_000}MB) for the same kind of read, from video instead of a still photo.")
        video_bytes, video_name = cam.video_input("bc", upload_label="Upload a progress video")
        if video_bytes:
            if st.button("🔬 Analyze Video with AI", use_container_width=True, key="bc_analyze_video"):
                with st.spinner("Watching your video... this can take a bit longer than a photo."):
                    try:
                        score, bodyfat, build, analysis = bc.analyze_video(video_bytes, video_name, st.secrets["GEMINI_API_KEY"])
                        st.session_state["bc_last_video_result"] = (score, bodyfat, build, analysis)
                        bc.save_analysis(conn, cursor, uid, str(today), video_name, "video", score, bodyfat, build, analysis)
                    except ValueError as e:
                        st.warning(str(e))
                    except Exception as e:
                        st.error(f"Couldn't analyze that video: {e}")
        if st.session_state.get("bc_last_video_result"):
            _render_bc_result(*st.session_state["bc_last_video_result"])

    st.divider()
    st.subheader("Past Analyses")
    try:
        history = bc.get_history(conn, uid)
    except Exception:
        history = None
    if history is None or history.empty:
        st.caption("No saved analyses yet — run one above.")
    else:
        for _, row in history.iterrows():
            icon = "🎥" if row["Type"] == "video" else "📷"
            score_label = f" — {int(row['Score'])}/100" if pd.notna(row["Score"]) else ""
            with st.expander(f"{icon} {row['Date']} — {str(row['Media']).replace('_',' ')}{score_label}"):
                if pd.notna(row["BodyFat"]) and row["BodyFat"]:
                    st.caption(f"Est. body fat (visual): {row['BodyFat']}")
                if pd.notna(row["Build"]) and row["Build"]:
                    st.caption(f"Build: {row['Build']}")
                st.markdown(row["Analysis"])

elif page == "🎥 Form Check":
    st.header("🎥 AI Form Check")
    st.caption("Upload a short clip or photo of a lift and get technique feedback from AI. Not a substitute for a certified trainer — stop and check with one if anything hurts.")

    FORM_EXERCISES = [
        "Squat", "Deadlift", "Bench Press", "Overhead Press", "Barbell Row",
        "Pull-Up", "Push-Up", "Lunge", "Plank", "Romanian Deadlift",
        "Bulgarian Split Squat", "Hip Thrust", "Other",
    ]

    def _rating_badge(rating):
        colors = {"Good Form": "🟢", "Minor Issues": "🟡", "Needs Work": "🟠", "Unclear": "⚪"}
        return f"{colors.get(rating, '⚪')} {rating}"

    def _render_form_result(rating, feedback):
        st.subheader(_rating_badge(rating))
        st.markdown(feedback)
        st.caption("This is AI-assisted visual feedback on technique, not a medical or injury assessment.")

    exercise_choice = st.selectbox("Which exercise is this?", FORM_EXERCISES, key="fm_exercise_select")
    exercise_name = exercise_choice
    if exercise_choice == "Other":
        exercise_name = st.text_input("Exercise name", key="fm_exercise_other") or "this exercise"

    tab_photo, tab_video = st.tabs(["📷 Photo", "🎥 Video"])

    with tab_photo:
        photo_bytes, photo_name = cam.photo_input("fm", upload_label="Upload a photo of yourself mid-rep", camera_label="Snap yourself mid-rep")
        if photo_bytes:
            if st.button("🎥 Analyze My Form", use_container_width=True, key="fm_analyze_photo"):
                with st.spinner("Looking at your technique..."):
                    try:
                        rating, feedback = fm.analyze_form_photo(photo_bytes, photo_name, exercise_name, st.secrets["GEMINI_API_KEY"])
                        st.session_state["fm_last_photo_result"] = (rating, feedback)
                        fm.save_form_check(conn, cursor, uid, str(today), exercise_name, "photo", rating, feedback)
                    except Exception as e:
                        st.error(f"Couldn't analyze that photo: {e}")
        if st.session_state.get("fm_last_photo_result"):
            _render_form_result(*st.session_state["fm_last_photo_result"])

    with tab_video:
        st.caption(f"Upload or record a short clip (a few reps, under {fm.MAX_VIDEO_BYTES // 1_000_000}MB) from a side or 3/4 angle for the clearest read.")
        video_bytes, video_name = cam.video_input("fm", upload_label="Upload a form-check video")
        if video_bytes:
            if st.button("🎥 Analyze My Form", use_container_width=True, key="fm_analyze_video"):
                with st.spinner("Watching your reps... this can take a bit longer than a photo."):
                    try:
                        rating, feedback = fm.analyze_form_video(video_bytes, video_name, exercise_name, st.secrets["GEMINI_API_KEY"])
                        st.session_state["fm_last_video_result"] = (rating, feedback)
                        fm.save_form_check(conn, cursor, uid, str(today), exercise_name, "video", rating, feedback)
                    except ValueError as e:
                        st.warning(str(e))
                    except Exception as e:
                        st.error(f"Couldn't analyze that video: {e}")
        if st.session_state.get("fm_last_video_result"):
            _render_form_result(*st.session_state["fm_last_video_result"])

    st.divider()
    st.subheader("Past Form Checks")
    try:
        fm_history = fm.get_form_history(conn, uid)
    except Exception:
        fm_history = None
    if fm_history is None or fm_history.empty:
        st.caption("No saved form checks yet — run one above.")
    else:
        for _, row in fm_history.iterrows():
            icon = "🎥" if row["Type"] == "video" else "📷"
            with st.expander(f"{icon} {row['Date']} — {row['Exercise']} — {_rating_badge(row['Rating'])}"):
                st.markdown(row["Feedback"])

elif page == "🧬 Digital Twin":
    st.header("🧬 Digital Twin — Physiq Score")
    st.caption("A single score built only from what you've actually logged. It updates every time you use the app.")

    if not twin_result or twin_result.get("physiq_score") is None:
        st.info("Not enough logged data yet to compute a Physiq Score. Log a few workouts, weight entries, sleep, or meals and check back here — the score builds itself from real history, not guesses.")
    else:
        score = twin_result["physiq_score"]
        completeness = twin_result["data_completeness"]

        fig = go.Figure(go.Indicator(
            mode="gauge+number",
            value=score,
            number={"suffix": " / 100"},
            gauge={
                "axis": {"range": [0, 100]},
                "bar": {"color": "#FF4B4B"},
                "steps": [
                    {"range": [0, 40], "color": "#2a1414"},
                    {"range": [40, 70], "color": "#332614"},
                    {"range": [70, 100], "color": "#173318"},
                ],
            },
        ))
        st.plotly_chart(styled_chart(fig, height=280), use_container_width=True)
        st.caption(f"Based on {int(completeness*4)}/4 signal categories with enough logged data ({completeness*100:.0f}% data completeness).")

        st.subheader("Breakdown")
        sub = twin_result["sub_scores"]
        notes = twin_result["notes"]
        labels = {"consistency": "🏋️ Consistency", "body": "⚖️ Body Composition", "recovery": "💤 Recovery & Sleep", "nutrition": "🍎 Nutrition"}
        cols = st.columns(4)
        for col, key in zip(cols, ["consistency", "body", "recovery", "nutrition"]):
            with col:
                val = sub.get(key)
                st.metric(labels[key], f"{val:.0f}" if val is not None else "—")
                st.caption(notes.get(key, ""))

        st.subheader("Trend Over Time")
        history = dt.get_twin_history(conn, uid)
        if history.empty or len(history) < 2:
            st.caption("Come back after a few more days of logging to see your Physiq Score trend.")
        else:
            trend_fig = px.line(history, x="Date", y="PhysiqScore", markers=True)
            st.plotly_chart(styled_chart(trend_fig), use_container_width=True)

        with st.expander("How is this calculated?"):
            st.markdown(
                "- **Consistency (30%)** — workout days logged vs your weekly goal, over the last 4 weeks\n"
                "- **Body Composition (25%)** — real weight movement toward your target\n"
                "- **Recovery & Sleep (25%)** — average sleep hours vs your goal, blended with logged recovery scores\n"
                "- **Nutrition (20%)** — how many days you logged meals, and how close your calories tracked to your goal\n\n"
                "If a category has no data yet, it's left out and the rest are reweighted — the score never fills gaps with assumptions."
            )

elif page == "🎯 AI Coach":
    st.title("🎯 AI Coach")
    st.caption("Adapts every week to your own Digital Twin trends — not a generic tip. Free during beta.")

    week_start = str(ac._week_start(today))
    history_ac = dt.get_twin_history(conn, uid)
    existing_plan = ac.get_week_plan(conn, uid, week_start)

    regenerate = st.button("🔄 Regenerate this week's plan")

    if existing_plan is None or regenerate:
        if twin_result is None or twin_result.get("physiq_score") is None:
            st.info("Log a few workouts, weigh-ins, or meals first — the coach needs at least one signal from your Digital Twin before it can say anything real.")
        else:
            with st.spinner("Reading your trends..."):
                try:
                    streak_ac = get_streak(workouts)
                    result = ac.generate_weekly_plan(twin_result, history_ac, goals, profile, streak_ac, st.secrets["GEMINI_API_KEY"])
                    if result["insufficient_data"]:
                        st.info("Not enough logged data yet to pick a focus area. Keep logging and check back in a few days.")
                    else:
                        ac.save_weekly_plan(conn, cursor, uid, week_start, result)
                        st.rerun()
                except Exception:
                    st.error("Couldn't reach the AI coach right now (the model may be temporarily overloaded). Try again in a minute.")
    else:
        st.subheader(f"This Week's Focus: {ac.FOCUS_LABELS.get(existing_plan['FocusArea'], existing_plan['FocusArea'])}")
        st.markdown(existing_plan["PlanText"])

        if existing_plan["SuggestedField"] and not existing_plan["Applied"]:
            field = existing_plan["SuggestedField"]
            value = existing_plan["SuggestedValue"]
            field_labels = {"weekly_workout_goal": "Weekly Workout Goal", "daily_sleep_goal": "Daily Sleep Goal"}
            display_val = int(value) if field == "weekly_workout_goal" else value
            st.divider()
            st.info(f"💡 Suggested adjustment: **{field_labels.get(field, field)} → {display_val}**")
            col1, col2 = st.columns(2)
            with col1:
                if st.button("✅ Apply this adjustment"):
                    goals[field] = int(value) if field == "weekly_workout_goal" else float(value)
                    with open(goal_file, "w") as f:
                        json.dump(goals, f)
                    ac.mark_suggestion_applied(conn, cursor, uid, week_start)
                    st.success("Goal updated!")
                    st.rerun()
            with col2:
                if st.button("Not now"):
                    ac.mark_suggestion_applied(conn, cursor, uid, week_start)
                    st.rerun()
        elif existing_plan["SuggestedField"] and existing_plan["Applied"]:
            st.caption("✅ You applied this week's suggested adjustment.")

    plan_history = ac.get_plan_history(conn, uid)
    if not plan_history.empty and len(plan_history) > 1:
        with st.expander("📅 Past weekly focus areas"):
            hist_display = plan_history.copy()
            hist_display["FocusArea"] = hist_display["FocusArea"].map(lambda k: ac.FOCUS_LABELS.get(k, k))
            hist_display["Applied"] = hist_display["Applied"].map(lambda a: "✅" if a else "—")
            st.dataframe(hist_display, use_container_width=True, hide_index=True)

elif page == "⭐ Upgrade to Pro":
    st.title("⭐ Upgrade to MyFitPro Pro")
    st.write("Unlock AI Coach, unlimited history, and premium analytics.")
    st.divider()

    price_inr = 299
    if block_in_demo("Payments"):
        pass
    elif st.button(f"💳 Get Payment Link — ₹{price_inr}/month", use_container_width=True):
        payment_link = razorpay_client.payment_link.create({
            "amount": price_inr * 100,
            "currency": "INR",
            "description": "MyFitPro Pro Monthly Subscription",
            "customer": {
                "name": uname,
                "email": st.session_state.get("user_email", "")
            },
            "notify": {"sms": False, "email": False},
            "reminder_enable": False
        })
        st.session_state.razorpay_link_id = payment_link["id"]
        cursor.execute(
            "INSERT INTO subscriptions (user_id, plan, status, razorpay_order_id, created_at) VALUES (%s, %s, %s, %s, %s)",
            (uid, "Pro Monthly", "created", payment_link["id"], str(today))
        )
        conn.commit()
        st.success("✅ Payment link created!")
        st.markdown(f"### [👉 Click here to pay ₹{price_inr}]({payment_link['short_url']})")
        st.caption("This opens Razorpay's secure payment page in a new tab.")

    st.divider()
    if "razorpay_link_id" in st.session_state:
        if st.button("✅ I've completed payment — verify now"):
            try:
                link_id = st.session_state.razorpay_link_id
                link_status = razorpay_client.payment_link.fetch(link_id)
                if link_status["status"] == "paid":
                    cursor.execute("UPDATE subscriptions SET status=%s WHERE razorpay_order_id=%s", ("active", link_id))
                    conn.commit()
                    st.success("✅ You're now a Pro member!")
                    st.balloons()
                else:
                    st.warning(f"Payment status: {link_status['status']}. Complete payment first, then click verify.")
            except Exception as e:
                st.error(f"Verification error: {e}")
                        
elif page == "📊 Analytics":
    st.title("📊 Full Analytics Dashboard")
    tab1,tab2,tab3,tab4,tab5=st.tabs(["🏋️ Workouts","⚖️ Weight","💤 Sleep","🍎 Nutrition","🏃 Cardio"])
    with tab1:
        if not workouts.empty:
            workouts["Date"]=pd.to_datetime(workouts["Date"])
            col1,col2,col3,col4=st.columns(4)
            col1.metric("Total",len(workouts)); col2.metric("Calories",int(workouts["CaloriesBurned"].sum())); col3.metric("Duration",f"{int(workouts['Duration'].sum())} min"); col4.metric("Avg Cal",int(workouts["CaloriesBurned"].mean()))
            daily = workouts.groupby(workouts["Date"].dt.date)["CaloriesBurned"].sum().reset_index()
            fig = px.line(daily, x="Date", y="CaloriesBurned", markers=True)
            st.plotly_chart(styled_chart(fig), use_container_width=True, key="chart4")
            ex_counts = workouts["Exercise"].value_counts().head(10).reset_index()
            ex_counts.columns = ["Exercise","Count"]
            fig2 = px.bar(ex_counts, x="Exercise", y="Count")
            fig2.update_traces(marker_color="#FF4B4B")
            st.plotly_chart(styled_chart(fig2), use_container_width=True, key="chart5")
        else: st.info("No data yet.")
    with tab2:
        if not weights.empty:
            weights["Date"]=pd.to_datetime(weights["Date"])
            col1,col2,col3=st.columns(3)
            col1.metric("Current",f"{weights.iloc[-1]['Weight']} kg"); col2.metric("Highest",f"{weights['Weight'].max()} kg"); col3.metric("Lowest",f"{weights['Weight'].min()} kg")
            fig = px.line(weights, x="Date", y="Weight", markers=True)
            st.plotly_chart(styled_chart(fig), use_container_width=True, key="chart6")
        else: st.info("No data yet.")
    with tab3:
        if not sleep_log.empty:
            sleep_log["Date"]=pd.to_datetime(sleep_log["Date"])
            col1,col2,col3=st.columns(3)
            col1.metric("Avg",f"{round(sleep_log['Hours'].mean(),1)} hrs"); col2.metric("Best",f"{sleep_log['Hours'].max()} hrs"); col3.metric("Worst",f"{sleep_log['Hours'].min()} hrs")
            fig = px.line(sleep_log, x="Date", y="Hours", markers=True)
            st.plotly_chart(styled_chart(fig), use_container_width=True, key="chart7")
        else: st.info("No data yet.")
    with tab4:
        if not nutrition_log.empty:
            nutrition_log["Date"]=pd.to_datetime(nutrition_log["Date"])
            col1,col2,col3=st.columns(3)
            col1.metric("Avg Cal",int(nutrition_log["Calories"].mean())); col2.metric("Avg Protein",f"{int(nutrition_log['Protein_g'].mean())}g"); col3.metric("Avg Carbs",f"{int(nutrition_log['Carbs_g'].mean())}g")
            daily_n = nutrition_log.groupby(nutrition_log["Date"].dt.date)["Calories"].sum().reset_index()
            fig = px.line(daily_n, x="Date", y="Calories", markers=True)
            st.plotly_chart(styled_chart(fig), use_container_width=True, key="chart8")
        else: st.info("No data yet.")
    with tab5:
        if not cardio_log.empty:
            cardio_log["Date"]=pd.to_datetime(cardio_log["Date"])
            col1,col2,col3=st.columns(3)
            col1.metric("Distance",f"{round(cardio_log['Distance_km'].sum(),1)} km"); col2.metric("Sessions",len(cardio_log)); col3.metric("Calories",int(cardio_log["Calories"].sum()))
            fig = px.line(cardio_log, x="Date", y="Distance_km", markers=True)
            st.plotly_chart(styled_chart(fig), use_container_width=True, key="chart9")
        else: st.info("No data yet.")

elif page == "⚡ Quick Log":
    st.title("⚡ Quick Log")
    quick_exercises=["Push-Ups","Pull-Ups","Squats","Running","Cycling","Plank","Burpees","Jumping Jacks","Deadlift","Bench Press"]
    col1,col2,col3,col4=st.columns(4)
    with col1: qe=st.selectbox("Exercise",quick_exercises)
    with col2: qd=st.number_input("Duration (min)",min_value=1,max_value=300,value=30,step=5)
    with col3: qr=st.number_input("Repetitions",min_value=0,step=1)
    with col4: qi=st.selectbox("Intensity",["Low","Medium","High"])
    ec=round({"Low":4,"Medium":7,"High":10}[qi]*qd + qr*0.3)
    st.info(f"Estimated calories: **{ec} kcal** (duration × intensity + reps)")
    if st.button("⚡ Quick Save!",use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Exercise":[qe],"Duration":[qd],"CaloriesBurned":[ec],"Notes":["Quick Log"]})
        try: updated=pd.concat([pd.read_csv(f"data/{uid}_workouts.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv(f"data/{uid}_workouts.csv",index=False)
        st.success(f"✅ {qe} logged! {ec} cal!"); st.balloons()

elif page == "🏋️ Add Workout":
    st.title("🏋️ Add Workout")
    exercise=st.text_input("Exercise Name")
    col1,col2=st.columns(2)
    with col1: duration=st.number_input("Duration (min)",min_value=1,step=1)
    with col2: reps=st.number_input("Repetitions",min_value=0,step=1)
    calories = round(duration * 5 + reps * 0.3)
    st.info(f"🔥 Estimated calories burned: **{calories} kcal** (based on duration + reps)")
    if st.button("💾 Save Workout",use_container_width=True):
        cursor.execute("INSERT INTO workouts (user_id, date, exercise, duration, calories) VALUES (%s, %s, %s, %s, %s)",
            (uid, str(today), exercise, duration, calories)
        )
        conn.commit()
        st.success("✅ Workout Saved!"); st.balloons()

elif page == "⚖️ Add Weight":
    st.title("⚖️ Add Weight")
    weight=st.number_input("Weight (kg)",min_value=1.0,step=0.1)
    if st.button("💾 Save Weight",use_container_width=True):
        cursor.execute("INSERT INTO weights (user_id, date, weight) VALUES (%s, %s, %s)", (uid, str(today), weight))
        conn.commit()
        st.success("✅ Weight Saved!")

elif page == "💧 Water Tracker":
    st.title("💧 Water Intake Tracker")
    dg=goals.get("daily_water_goal",8)
    unit = st.radio("Unit", ["Glasses", "Liters"], horizontal=True)
    if unit == "Glasses":
        water = st.number_input("Glasses today", min_value=0, step=1)
        glasses_equiv = water
    else:
        liters = st.number_input("Liters today", min_value=0.0, step=0.1, format="%.1f")
        glasses_equiv = round(liters / 0.25)
        water = liters
        st.caption(f"≈ {glasses_equiv} glasses")
    if glasses_equiv>0:
        st.progress(min(glasses_equiv/dg,1.0)); st.write(f"**{glasses_equiv}/{dg} glasses — {round((glasses_equiv/dg)*100)}%**")
        if glasses_equiv>=dg: st.success("✅ Goal reached!")
        elif glasses_equiv>=dg*0.5: st.warning("Halfway there!")
        else: st.info("Keep drinking!")
    if st.button("💾 Save",use_container_width=True):
        cursor.execute("INSERT INTO water (user_id, date, glasses) VALUES (%s, %s, %s)", (uid, str(today), glasses_equiv))
        conn.commit()
        if unit == "Glasses":
            st.success(f"✅ Saved {glasses_equiv} glasses!")
        else:
            st.success(f"✅ Saved {liters}L (≈ {glasses_equiv} glasses)!")
    water_log=pd.read_sql_query(
        "SELECT date AS Date, glasses AS Glasses FROM water WHERE user_id = %s",
        conn, params=(uid,)
    )
    water_log = _ensure_cols(water_log, ["Date", "Glasses"])
    if not water_log.empty:
        water_log["Date"]=pd.to_datetime(water_log["Date"])
        fig = px.line(water_log, x="Date", y="Glasses", markers=True)
        st.plotly_chart(styled_chart(fig), use_container_width=True, key="chart10")

elif page == "💤 Sleep Tracker":
    st.title("💤 Sleep Tracker")
    entry_mode = st.radio("Entry method", ["Enter hours directly", "Enter bedtime & wake time"], horizontal=True)
    col1,col2=st.columns(2)
    with col1: sd=st.date_input("Date",value=today)
    if entry_mode == "Enter hours directly":
        with col2: hours=st.number_input("Hours Slept",min_value=0.0,max_value=24.0,step=0.5,value=7.0)
    else:
        col2a,col2b=st.columns(2)
        with col2a: bedtime=st.time_input("Bedtime", value=datetime.time(22,0))
        with col2b: waketime=st.time_input("Wake time", value=datetime.time(6,0))
        bed_dt = datetime.datetime.combine(datetime.date.today(), bedtime)
        wake_dt = datetime.datetime.combine(datetime.date.today(), waketime)
        if wake_dt <= bed_dt:
            wake_dt += datetime.timedelta(days=1)
        hours = round((wake_dt - bed_dt).total_seconds() / 3600, 1)
        st.caption(f"🕒 Calculated: {hours} hours")
    quality=st.select_slider("Sleep Quality",options=["Very Poor","Poor","Fair","Good","Excellent"],value="Good")
    dsg=goals.get("daily_sleep_goal",8)
    if hours>0:
        st.progress(min(hours/dsg,1.0))
        if hours<6: st.error("Less than 6 hours!")
        elif hours<7: st.warning("Slightly under recommended.")
        else: st.success("✅ Great sleep!")
    if st.button("💾 Save Sleep Log",use_container_width=True):
        cursor.execute("INSERT INTO sleep (user_id, date, hours, quality) VALUES (%s, %s, %s, %s)", (uid, str(sd), hours, quality))
        conn.commit()
        st.success("✅ Saved!")
    if not sleep_log.empty:
        sleep_log["Date"]=pd.to_datetime(sleep_log["Date"])
        fig = px.line(sleep_log, x="Date", y="Hours", markers=True)
        st.plotly_chart(styled_chart(fig), use_container_width=True, key="chart11")

elif page == "🍎 Nutrition Tracker":
    st.title("🍎 Daily Nutrition Tracker")
    col1,col2=st.columns(2)
    with col1: mn=st.text_input("Meal/Food"); mc=st.number_input("Calories",min_value=0,step=10)
    with col2: p=st.number_input("Protein (g)",min_value=0,step=1); c=st.number_input("Carbs (g)",min_value=0,step=1); fat=st.number_input("Fats (g)",min_value=0,step=1)
    if st.button("💾 Log Meal",use_container_width=True):
        cursor.execute("INSERT INTO nutrition (user_id, date, meal, calories, protein_g, carbs_g, fats_g) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (uid, str(today), mn, mc, p, c, fat)
        )
        conn.commit()
        st.success("✅ Meal logged!")
    if not nutrition_log.empty:
        tm=nutrition_log[nutrition_log["Date"].astype(str)==str(today)]
        if not tm.empty:
            col1,col2,col3,col4=st.columns(4)
            col1.metric("Calories",int(tm["Calories"].sum())); col2.metric("Protein",f"{int(tm['Protein_g'].sum())}g"); col3.metric("Carbs",f"{int(tm['Carbs_g'].sum())}g"); col4.metric("Fats",f"{int(tm['Fats_g'].sum())}g")
        st.dataframe(nutrition_log,use_container_width=True)

elif page == "🍽️ Meal Planner":
    st.title("🍽️ Meal Planner")
    days=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]; meals=["Breakfast","Lunch","Dinner","Snack"]
    plan={day:{meal:"" for meal in meals} for day in days}
    pf=f"data/{uid}_meal_plan.json"
    if os.path.exists(pf):
        with open(pf) as f: plan=json.load(f)
    sd2=st.selectbox("Select Day",days)
    col1,col2=st.columns(2)
    for i,meal in enumerate(meals):
        with (col1 if i%2==0 else col2): plan[sd2][meal]=st.text_input(meal,value=plan[sd2].get(meal,""))
    if st.button("💾 Save",use_container_width=True):
        with open(pf,"w") as f: json.dump(plan,f)
        st.success("✅ Saved!")
    if st.button("🤖 Generate AI Meal Plan",use_container_width=True):
        with st.spinner("Generating..."):
            try: st.markdown(call_gemini(f"7-day meal plan. Goal: {profile.get('goal')}. {goals.get('daily_calories_goal',2000)} kcal/day. Breakfast, Lunch, Dinner, Snack each day."))
            except Exception as e: st.error(f"Error: {e}")

elif page == "🔥 Calories Goal":
    st.title("🔥 Calories Goal")
    cg=st.number_input("Daily Goal (kcal)",min_value=0,step=50,value=goals.get("daily_calories_goal",2000))
    ct=st.number_input("Consumed Today",min_value=0,step=50)
    if cg>0:
        st.progress(min(ct/cg,1.0))
        col1,col2,col3=st.columns(3)
        col1.metric("Goal",f"{cg} kcal"); col2.metric("Consumed",f"{ct} kcal"); col3.metric("Remaining",f"{max(cg-ct,0)} kcal")
        if ct>cg: st.warning(f"Exceeded by {ct-cg} kcal.")
        else: st.success("Within goal!")

elif page == "📉 Calorie Deficit":
    st.title("📉 Calorie Deficit Tracker")
    cbe=st.number_input("Calories Burned (exercise)",min_value=0,step=50)
    cc=st.number_input("Calories Consumed",min_value=0,step=50)
    wv=float(weights.iloc[-1]["Weight"]) if not weights.empty else 70.0
    hc=goals.get("height_cm",165); av=int(profile.get("age",25)); gv=profile.get("gender","Male")
    bmr=(10*wv+6.25*hc-5*av+5) if gv=="Male" else (10*wv+6.25*hc-5*av-161)
    tdee=bmr*1.55; tb=tdee+cbe; deficit=tb-cc
    col1,col2,col3,col4=st.columns(4)
    col1.metric("BMR",f"{int(bmr)} kcal"); col2.metric("TDEE",f"{int(tdee)} kcal"); col3.metric("Total Burned",f"{int(tb)} kcal")
    if deficit>0:
        col4.metric("Deficit",f"{int(deficit)} kcal"); st.success(f"Deficit: {int(deficit)} kcal!")
        st.info(f"Fat loss: {round(deficit/7700*1000,1)}g today")
    else:
        col4.metric("Surplus",f"{int(abs(deficit))} kcal"); st.warning(f"Surplus: {int(abs(deficit))} kcal.")

elif page == "🧮 Macro Calculator":
    st.title("🧮 Macro Calculator")
    col1,col2=st.columns(2)
    with col1:
        cw=st.number_input("Weight (kg)",min_value=30.0,value=float(weights.iloc[-1]["Weight"]) if not weights.empty else 70.0,step=0.5)
        ch=st.number_input("Height (cm)",min_value=100,value=int(goals.get("height_cm",165)),step=1)
        ca=st.number_input("Age",min_value=10,max_value=100,value=int(profile.get("age",25)),step=1)
    with col2:
        cg2=st.selectbox("Gender",["Male","Female"])
        cal2=st.selectbox("Activity",["Sedentary","Lightly active","Moderately active","Very active","Extra active"])
        cgl=st.selectbox("Goal",["Lose Weight","Maintain Weight","Build Muscle"])
    if st.button("🧮 Calculate",use_container_width=True):
        bmr=(10*cw+6.25*ch-5*ca+5) if cg2=="Male" else (10*cw+6.25*ch-5*ca-161)
        mult={"Sedentary":1.2,"Lightly active":1.375,"Moderately active":1.55,"Very active":1.725,"Extra active":1.9}
        tdee=bmr*mult[cal2]
        kcal=tdee-500 if cgl=="Lose Weight" else (tdee+300 if cgl=="Build Muscle" else tdee)
        pro=cw*2.2; fat2=kcal*0.25/9; carbs=(kcal-pro*4-fat2*9)/4
        col1,col2,col3,col4=st.columns(4)
        col1.metric("Calories",f"{int(kcal)} kcal"); col2.metric("Protein",f"{int(pro)}g"); col3.metric("Carbs",f"{int(carbs)}g"); col4.metric("Fats",f"{int(fat2)}g")
        st.info(f"BMR: {int(bmr)} | TDEE: {int(tdee)}")

elif page == "🎯 Fitness Goals":
    st.title("🎯 Fitness Goals")
    col1,col2=st.columns(2)
    with col1:
        tw=st.number_input("Target Weight (kg)",min_value=30.0,step=0.5,value=float(goals.get("target_weight",75)))
        h_unit = st.radio("Height unit", ["cm", "inches", "ft & in"], horizontal=True, key="height_unit")
        current_cm = int(goals.get("height_cm",165))
        if h_unit == "cm":
            h=st.number_input("Height (cm)",min_value=100,step=1,value=current_cm)
        elif h_unit == "inches":
            h_in=st.number_input("Height (inches)",min_value=39,step=1,value=round(current_cm/2.54))
            h=round(h_in*2.54)
            st.caption(f"≈ {h} cm")
        else:
            total_in = current_cm/2.54
            default_ft = int(total_in//12)
            default_in = round(total_in%12)
            fcol1,fcol2=st.columns(2)
            with fcol1: h_ft=st.number_input("Feet",min_value=3,max_value=8,step=1,value=default_ft)
            with fcol2: h_in_part=st.number_input("Inches",min_value=0,max_value=11,step=1,value=default_in)
            h=round((h_ft*12 + h_in_part)*2.54)
            st.caption(f"≈ {h} cm")
        wg=st.number_input("Weekly Workout Goal",min_value=1,max_value=7,step=1,value=int(goals.get("weekly_workout_goal",5)))
    with col2:
        cg3=st.number_input("Daily Calories Goal",min_value=500,step=50,value=int(goals.get("daily_calories_goal",2000)))
        wtr=st.number_input("Daily Water Goal",min_value=1,max_value=20,step=1,value=int(goals.get("daily_water_goal",8)))
        slp=st.number_input("Daily Sleep Goal",min_value=4,max_value=12,step=1,value=int(goals.get("daily_sleep_goal",8)))
    if st.button("💾 Save Goals",use_container_width=True):
        with open(goal_file,"w") as f: json.dump({"target_weight":tw,"height_cm":h,"weekly_workout_goal":wg,"daily_calories_goal":cg3,"daily_water_goal":wtr,"daily_sleep_goal":slp},f)
        st.success("✅ Goals saved!")

elif page == "🏆 Achievements":
    st.title("🏆 Achievement Badges")
    tw=len(workouts); streak=get_streak(workouts); tc=int(workouts["CaloriesBurned"].sum()) if not workouts.empty else 0; tkm=round(cardio_log["Distance_km"].sum(),1) if not cardio_log.empty else 0
    def badge(icon,title,desc,unlocked):
        color="🟢" if unlocked else "⚫"; status="✅ UNLOCKED" if unlocked else "🔒 Locked"
        st.markdown(f"{color} {icon} **{title}** — {status} — _{desc}_")
    col1,col2=st.columns(2)
    with col1:
        st.subheader("🏋️ Workout Badges")
        badge("🥉","First Rep","Log first workout",tw>=1); badge("🥈","10 Workouts","Complete 10",tw>=10); badge("🥇","50 Workouts","Complete 50",tw>=50)
        badge("🔥","3-Day Streak","3 days",streak>=3); badge("🚀","7-Day Streak","7 days",streak>=7); badge("⚡","30-Day Streak","30 days",streak>=30)
    with col2:
        st.subheader("🔥 Calorie & Cardio")
        badge("🕯️","Calorie Starter","Burn 500 cal",tc>=500); badge("🔥","Calorie Crusher","Burn 5,000",tc>=5000); badge("💪","Calorie Beast","Burn 20,000",tc>=20000)
        badge("🏃","First 5K","Run 5 km",tkm>=5); badge("🏅","10K Club","Run 10 km",tkm>=10); badge("🎽","Half Marathon","Run 21 km",tkm>=21)

elif page == "🏅 Personal Records":
    st.title("🏅 Personal Records")
    col1,col2,col3=st.columns(3)
    with col1: pre=st.text_input("Exercise",placeholder="e.g. Bench Press")
    with col2: prw=st.number_input("Weight (kg)",min_value=0.0,step=0.5)
    with col3: prr=st.number_input("Reps",min_value=1,step=1)
    if st.button("💾 Save PR",use_container_width=True):
        cursor.execute("INSERT INTO personal_records (user_id, date, exercise, weight_kg, reps) VALUES (%s, %s, %s, %s, %s)",
            (uid, str(today), pre, prw, prr)
        )
        conn.commit()
        st.success(f"✅ PR saved!"); st.balloons()
    if not personal_records.empty:
        best=personal_records.sort_values("Weight_kg",ascending=False).groupby("Exercise").first().reset_index()
        st.dataframe(best,use_container_width=True)
    else: st.info("No PRs yet!")

elif page == "📆 Workout Calendar":
    st.title("📆 Workout Calendar")
    if not workouts.empty:
        workouts["Date"]=pd.to_datetime(workouts["Date"])
        wdates=set(workouts["Date"].dt.date.astype(str).tolist())
        now=datetime.date.today()
        month=st.selectbox("Month",list(range(1,13)),index=now.month-1,format_func=lambda x:datetime.date(2024,x,1).strftime("%B"))
        import calendar; cal=calendar.monthcalendar(now.year,month)
        st.subheader(datetime.date(now.year,month,1).strftime("%B %Y"))
        cols=st.columns(7)
        for i,d in enumerate(["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]): cols[i].markdown(f"**{d}**")
        for week in cal:
            cols=st.columns(7)
            for i,day in enumerate(week):
                if day==0: cols[i].write("")
                else:
                    ds=f"{now.year}-{month:02d}-{day:02d}"
                    if ds in wdates: cols[i].success(f"💪{day}")
                    elif datetime.date(now.year,month,day)==now: cols[i].info(f"📍{day}")
                    else: cols[i].write(str(day))
    else: st.info("No workouts yet!")

elif page == "🗓️ Streak Heatmap":
    st.title("🗓️ Streak Heatmap")
    if not workouts.empty:
        workouts["Date"]=pd.to_datetime(workouts["Date"])
        wc=workouts.groupby(workouts["Date"].dt.date).size().reset_index()
        wc.columns=["Date","Count"]; wc["Date"]=pd.to_datetime(wc["Date"])
        end=datetime.date.today(); start=end-datetime.timedelta(weeks=26)
        dr=pd.date_range(start=start,end=end); weeks=[dr[i:i+7] for i in range(0,len(dr),7)]
        cols=st.columns(len(weeks))
        for ci,week in enumerate(weeks):
            with cols[ci]:
                for day in week:
                    dd=day.date(); cnt=wc[wc["Date"].dt.date==dd]["Count"].sum()
                    bg="#FF4B4B" if cnt>0 else "#1A1D24"
                    st.markdown(f"<div style='background:{bg};width:12px;height:12px;margin:1px;border-radius:2px;'></div>",unsafe_allow_html=True)
        st.metric("Active Days",len(wc))
    else: st.info("No workouts yet!")

elif page == "💬 AI Chatbot":
    import streamlit.components.v1 as components
    st.title("💬 AI Coach")
    st.caption("Type, attach a photo 📎 (a meal, a machine, your form), or tap the mic 🎤 — in English, ಕನ್ನಡ, हिन्दी, "
               "தமிழ் or తెలుగు. Answers are based on your own MyFitPro data.")

    # What the coach knows — built from the user's real logs (each source optional)
    try:
        _coach_wfc = fcast.forecast(weights, "Date", "Weight", 56)
    except Exception:
        _coach_wfc = None
    try:
        _coach_plan = ac.get_week_plan(conn, uid, str(ac._week_start(today)))
    except Exception:
        _coach_plan = None
    try:
        _coach_forms = fm.get_form_history(conn, uid)
    except Exception:
        _coach_forms = None
    coach_ctx = coachai.build_user_context(profile, goals, workouts, weights, get_streak(workouts), twin_result,
                                           _coach_wfc, _coach_plan, _coach_forms, today=today)
    with st.expander("🧠 What your coach knows about you"):
        if coach_ctx:
            st.markdown("\n".join(f"- {line}" for line in coach_ctx))
        else:
            st.caption("Nothing logged yet — log workouts, weight, sleep or meals and your coach will use them.")

    coach_msgs = st.session_state.setdefault("coach_messages", [])
    last_reply_idx = max((k for k, m in enumerate(coach_msgs) if m["role"] == "assistant"), default=None)
    for k, m in enumerate(coach_msgs):
        with st.chat_message("user" if m["role"] == "user" else "assistant"):
            for img in m.get("images", []):
                st.image(img, width=220)
            if m.get("voice"):
                st.caption("🎤 Voice message")
            if m.get("text"):
                st.markdown(m["text"])
            if k == last_reply_idx:
                coachai.speak_button(m["text"], f"coach_{k}")

    if coach_msgs and st.button("🗑️ Clear chat", key="coach_clear"):
        st.session_state.coach_messages = []
        st.rerun()

    sent = st.chat_input("Ask your coach…", key="coach_input", accept_file="multiple",
                         file_type=["jpg", "jpeg", "png"], accept_audio=True, max_upload_size=10)
    if sent:
        text = (sent.text or "").strip()
        photos = [cam.normalize_photo(f.getvalue()) for f in (sent.files or [])[:3]]
        audio = sent.audio
        audio_bytes = audio.getvalue() if audio is not None else None
        if text or photos or audio_bytes:
            user_msg = {"role": "user", "text": text, "images": photos, "voice": bool(audio_bytes)}
            with st.chat_message("user"):
                for img in photos:
                    st.image(img, width=220)
                if audio_bytes:
                    st.caption("🎤 Voice message")
                if text:
                    st.markdown(text)
            with st.chat_message("assistant"):
                with st.spinner("Listening..." if audio_bytes else "Thinking..."):
                    try:
                        parts = coachai.new_turn_parts(text, [(b, "image/jpeg") for b in photos], audio_bytes,
                                                       (audio.type if audio is not None and audio.type else "audio/wav"))
                        reply = coachai.chat_reply(coachai.history_to_contents(coach_msgs), parts,
                                                   coachai.system_instruction(uname, coach_ctx, str(today)),
                                                   st.secrets["GEMINI_API_KEY"])
                        if audio_bytes:
                            heard, reply = coachai.parse_voice_reply(reply)
                            if heard and not text:
                                user_msg["text"] = heard
                        coach_msgs.append(user_msg)
                        coach_msgs.append({"role": "assistant", "text": reply})
                        st.rerun()
                    except coachai.QuotaError as e:
                        st.warning(str(e))
                    except Exception as e:
                        st.error(f"Couldn't reach your coach: {e}")

elif page == "🤖 AI Fitness Tips":
    st.title("🤖 AI Fitness Tips")
    ctx=[]
    if not workouts.empty: ctx.append(f"Workouts: {len(workouts)}, streak: {get_streak(workouts)} days.")
    if not weights.empty:
        cw=weights.iloc[-1]["Weight"]; bmi=round(cw/(goals.get("height_cm",165)/100)**2,1)
        ctx.append(f"Weight: {cw} kg, BMI: {bmi}.")
    uc=" ".join(ctx) if ctx else "No data."
    tt=st.selectbox("Tip type",["General Fitness","Weight Loss","Muscle Building","Recovery","Nutrition","Motivation","Weekly Plan"])
    cq=st.text_area("Specific question:")
    if st.button("🤖 Get Tips",use_container_width=True):
        with st.spinner("Getting tips..."):
            try: st.markdown(call_gemini(f"Fitness coach. Data: {uc}. Want: {tt}. {('Question: '+cq) if cq else ''} Give 4-6 bullet points."))
            except Exception as e: st.error(f"Error: {e}")

elif page == "⚡ HIIT Generator":
    st.title("⚡ HIIT Generator")
    col1,col2,col3=st.columns(3)
    with col1: hd=st.selectbox("Duration",["10 min","15 min","20 min","30 min"])
    with col2: hl=st.selectbox("Level",["Beginner","Intermediate","Advanced"])
    with col3: he=st.selectbox("Equipment",["No Equipment","Dumbbells","Full Gym"])
    if st.button("⚡ Generate HIIT!",use_container_width=True):
        with st.spinner("Generating..."):
            try: st.markdown(call_gemini(f"Create a {hd} HIIT workout for {hl} with {he}. Format: Exercise, duration, rest. Include warm-up and cool-down."))
            except Exception as e: st.error(f"Error: {e}")

elif page == "💪 Exercise Library":
    st.title("💪 Exercise Library")
    exs={"Chest":[{"name":"Push-Up","d":"Beginner","e":"None","desc":"Standard push-up."},{"name":"Bench Press","d":"Intermediate","e":"Barbell","desc":"Lower barbell to chest, press up."},{"name":"Chest Fly","d":"Intermediate","e":"Dumbbells","desc":"Arc motion over chest."}],
         "Back":[{"name":"Pull-Up","d":"Intermediate","e":"Bar","desc":"Pull body up until chin clears bar."},{"name":"Deadlift","d":"Advanced","e":"Barbell","desc":"Lift barbell from floor."},{"name":"Bent Over Row","d":"Intermediate","e":"Barbell","desc":"Pull barbell to lower chest."}],
         "Legs":[{"name":"Squat","d":"Beginner","e":"None","desc":"Lower until thighs parallel."},{"name":"Lunges","d":"Beginner","e":"None","desc":"Step forward, lower back knee."},{"name":"Calf Raises","d":"Beginner","e":"None","desc":"Rise on toes."}],
         "Core":[{"name":"Plank","d":"Beginner","e":"None","desc":"Hold push-up position."},{"name":"Crunches","d":"Beginner","e":"None","desc":"Curl upper body toward knees."},{"name":"Mountain Climbers","d":"Intermediate","e":"None","desc":"Drive knees to chest in plank."}],
         "Cardio":[{"name":"Burpees","d":"Advanced","e":"None","desc":"Squat, plank, push-up, jump."},{"name":"Jumping Jacks","d":"Beginner","e":"None","desc":"Jump feet apart, raise arms."},{"name":"High Knees","d":"Beginner","e":"None","desc":"Run in place knees up."}]}
    col1,col2=st.columns(2)
    with col1: mg=st.selectbox("Muscle Group",list(exs.keys()))
    with col2: df2=st.selectbox("Difficulty",["All","Beginner","Intermediate","Advanced"])
    filtered=exs[mg] if df2=="All" else [e for e in exs[mg] if e["d"]==df2]
    for ex in filtered:
        with st.expander(f"💪 {ex['name']} — {ex['d']} | {ex['e']}"): st.write(ex["desc"])

elif page == "🏋️ Split Tracker":
    st.title("🏋️ Workout Split Tracker")
    splits={"Push/Pull/Legs":["Push","Pull","Legs","Rest"],"Upper/Lower":["Upper Body","Lower Body","Rest"],"Bro Split":["Chest","Back","Shoulders","Arms","Legs","Rest"],"Full Body":["Full Body","Rest"]}
    split_type=st.selectbox("Split Type",list(splits.keys()))
    days=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]; options=splits[split_type]
    spf=f"data/{uid}_split.json"
    plan2={day:options[0] for day in days}
    if os.path.exists(spf):
        with open(spf) as f: plan2=json.load(f)
    col1,col2=st.columns(2)
    for i,day in enumerate(days):
        with (col1 if i%2==0 else col2):
            idx=options.index(plan2.get(day,options[0])) if plan2.get(day) in options else 0
            plan2[day]=st.selectbox(day,options,index=idx,key=f"sp_{day}")
    if st.button("💾 Save Split",use_container_width=True):
        with open(spf,"w") as f: json.dump(plan2,f)
        st.success("✅ Split saved!")
    for day,wp in plan2.items(): st.write(f"**{day}:** {'🛌 '+wp if 'Rest' in wp else '💪 '+wp}")

elif page == "🧘 Recovery Tracker":
    st.title("🧘 Recovery Tracker")
    st.write("How are you feeling today?")
    rs=st.slider("Overall Recovery (1 = exhausted, 10 = fully recovered)",1,10,7)

    muscles=["Chest","Back","Shoulders","Biceps","Triceps","Quads","Hamstrings","Calves","Core","Glutes"]
    sore_areas = st.multiselect("Which areas feel sore today? (leave blank if none)", muscles)

    soreness={}
    if sore_areas:
        st.write("Rate the soreness in each area:")
        for m in sore_areas:
            soreness[m] = st.select_slider(m, options=["Mild","Moderate","Sore","Very Sore"], value="Moderate")

    rn=st.text_area("Notes (optional)")
    if st.button("💾 Save Recovery",use_container_width=True):
        cursor.execute("INSERT INTO recovery (user_id, date, recovery_score, notes, soreness) VALUES (%s, %s, %s, %s, %s)",
            (uid, str(today), rs, rn, json.dumps(soreness))
        )
        conn.commit()
        st.success("✅ Recovery logged!")

    if soreness:
        st.divider()
        st.write("**Today's soreness:**")
        colors={"Mild":"🟢","Moderate":"🟡","Sore":"🟠","Very Sore":"🔴"}
        for m,level in soreness.items():
            st.write(f"{colors[level]} **{m}:** {level}")

    if not recovery_log.empty:
        recovery_log["Date"]=pd.to_datetime(recovery_log["Date"])
        fig = px.line(recovery_log, x="Date", y="Recovery_Score", markers=True)
        st.plotly_chart(styled_chart(fig), use_container_width=True, key="chart12")

elif page == "📝 Workout Notes":
    st.title("📝 Workout Notes")
    nd2=st.date_input("Date",value=today); nt=st.text_input("Title"); nc=st.text_area("Notes",height=150)
    nm=st.select_slider("Mood",options=["Terrible","Bad","Okay","Good","Amazing"],value="Good"); ne=st.slider("Energy (1-10)",1,10,7)
    if st.button("💾 Save Note",use_container_width=True):
        ndf=pd.DataFrame({"Date":[nd2],"Title":[nt],"Notes":[nc],"Mood":[nm],"Energy":[ne]})
        try: updated=pd.concat([pd.read_csv(f"data/{uid}_notes.csv"),ndf],ignore_index=True)
        except: updated=ndf
        updated.to_csv(f"data/{uid}_notes.csv",index=False); st.success("✅ Note saved!")
    try:
        nts=pd.read_csv(f"data/{uid}_notes.csv")
        for _,row in nts.sort_values("Date",ascending=False).head(10).iterrows():
            with st.expander(f"📝 {row['Date']} — {row.get('Title','Note')}"): st.write(row.get("Notes","")); st.write(f"Mood: {row.get('Mood','—')} | Energy: {row.get('Energy','—')}/10")
    except: st.info("No notes yet.")

elif page == "🔢 1RM Calculator":
    st.title("🔢 One Rep Max Calculator")
    col1,col2=st.columns(2)
    with col1: ln=st.text_input("Exercise",placeholder="e.g. Bench Press"); lw=st.number_input("Weight (kg)",min_value=1.0,step=0.5,value=60.0)
    with col2: lr=st.number_input("Reps",min_value=1,max_value=30,step=1,value=8); fm=st.selectbox("Formula",["Epley","Brzycki","Average"])
    if st.button("🔢 Calculate 1RM",use_container_width=True):
        ep=lw*(1+lr/30); br=lw*(36/(37-lr))
        orm=ep if fm=="Epley" else (br if fm=="Brzycki" else (ep+br)/2)
        st.metric(f"Estimated 1RM ({ln})",f"{round(orm,1)} kg")
        pcts=[100,95,90,85,80,75,70]; reps2=[1,2,3,4,6,8,10]
        st.dataframe(pd.DataFrame({"% of 1RM":pcts,"Weight (kg)":[round(orm*p/100,1) for p in pcts],"Target Reps":reps2}),use_container_width=True)

elif page == "💉 Body Fat Calculator":
    st.title("💉 Body Fat Calculator")
    gender=st.selectbox("Gender",["Male","Female"]); hbf=st.number_input("Height (cm)",min_value=100,value=int(goals.get("height_cm",165)))
    wbf=st.number_input("Waist (cm)",min_value=40.0,step=0.5,value=80.0); nbf=st.number_input("Neck (cm)",min_value=20.0,step=0.5,value=38.0)
    hip=0
    if gender=="Female": hip=st.number_input("Hip (cm)",min_value=50.0,step=0.5,value=95.0)
    if st.button("💉 Calculate",use_container_width=True):
        bf=495/(1.0324-0.19077*math.log10(wbf-nbf)+0.15456*math.log10(hbf))-450 if gender=="Male" else 495/(1.29579-0.35004*math.log10(wbf+hip-nbf)+0.22100*math.log10(hbf))-450
        st.metric("Body Fat",f"{round(bf,1)}%")
        wv=float(weights.iloc[-1]["Weight"]) if not weights.empty else 70
        col1,col2=st.columns(2); col1.metric("Lean Mass",f"{round(wv*(1-bf/100),1)} kg"); col2.metric("Fat Mass",f"{round(wv*(bf/100),1)} kg")

elif page == "📸 Progress Photos":
    st.title("📸 Progress Photos")
    st.caption("Upload a photo or take one with your camera — the angle (Front/Back/Side) is detected automatically.")
    pd_dir=f"data/photos_{uid}"; os.makedirs(pd_dir,exist_ok=True)
    phd=st.date_input("Date",value=today)
    image_bytes, image_name = cam.photo_input("pp", upload_label="Upload Photo", camera_label="Take a progress photo")
    if image_bytes and st.button("💾 Save Photo",use_container_width=True):
        with st.spinner("Detecting angle..."):
            try:
                detected = bc.classify_photo_angle(image_bytes, image_name, st.secrets["GEMINI_API_KEY"])
            except Exception:
                detected = "Unclear"
        safe_label = detected.replace(" ", "_")
        base_path = f"{pd_dir}/{phd}_{safe_label}.jpg"
        save_path = base_path
        n = 2
        while os.path.exists(save_path):  # avoid silently overwriting same date+angle
            save_path = f"{pd_dir}/{phd}_{safe_label}_{n}.jpg"
            n += 1
        with open(save_path, "wb") as f:
            f.write(image_bytes)
        st.success(f"✅ Photo saved — detected as: {detected}")

    if os.path.exists(pd_dir):
        photos=sorted(os.listdir(pd_dir),reverse=True)
        if photos:
            cols=st.columns(3)
            for i,ph in enumerate(photos):
                with cols[i%3]:
                    st.image(f"{pd_dir}/{ph}",caption=ph.replace("_"," ").replace(".jpg",""),use_container_width=True)
                    b1, b2 = st.columns(2)
                    with b1:
                        if st.button("🔬 Analyze", key=f"pp_analyze_{ph}", use_container_width=True):
                            st.session_state["bc_preselect_photo"] = ph
                            st.session_state.nav_redirect = "🔬 AI Body Composition"
                            st.rerun()
                    with b2:
                        if st.button("🗑️ Delete", key=f"pp_delete_{ph}", use_container_width=True):
                            os.remove(f"{pd_dir}/{ph}")
                            st.rerun()
        else: st.info("No photos yet.")

elif page == "🗓️ Workout Planner":
    st.title("🗓️ Workout Planner")
    days=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
    wpf=f"data/{uid}_workout_plan.json"
    plan3={day:"" for day in days}
    if os.path.exists(wpf):
        with open(wpf) as f: plan3=json.load(f)
    col1,col2=st.columns(2)
    for i,day in enumerate(days):
        with (col1 if i%2==0 else col2): plan3[day]=st.text_input(day,value=plan3.get(day,""),placeholder="e.g. Chest & Triceps")
    if st.button("💾 Save",use_container_width=True):
        with open(wpf,"w") as f: json.dump(plan3,f)
        st.success("✅ Saved!")
    for day,wp in plan3.items(): st.write(f"**{day}:** {'💪 '+wp if wp else '🛌 Rest Day'}")
    if st.button("🤖 Generate AI Plan",use_container_width=True):
        with st.spinner("Generating..."):
            try: st.markdown(call_gemini(f"7-day workout plan for {profile.get('fitness_level','Beginner')}, goal: {profile.get('goal')}. One line per day."))
            except Exception as e: st.error(f"Error: {e}")

elif page == "⏱️ Workout Timer":
    st.title("⏱️ Workout Timer")
    col1,col2,col3=st.columns(3)
    with col1: mins=st.number_input("Minutes",min_value=0,max_value=120,value=0,step=1)
    with col2: secs=st.number_input("Seconds",min_value=0,max_value=59,value=30,step=5)
    with col3: tt=st.selectbox("Type",["Countdown","Rest Timer","HIIT"])
    st.markdown(f"<div style='text-align:center;padding:30px;background:#1A1D24;border-radius:15px;'><h1 style='font-size:80px;color:#FF4B4B;'>{int(mins):02d}:{int(secs):02d}</h1><p style='color:#888;'>{tt} Timer</p></div>",unsafe_allow_html=True)
    col1,col2,col3,col4=st.columns(4); col1.metric("Rest","30 sec"); col2.metric("Set","45 sec"); col3.metric("HIIT Work","20 sec"); col4.metric("HIIT Rest","10 sec")

elif page == "📊 Body Measurements":
    st.title("📊 Body Measurements")
    unit = st.radio("Unit", ["cm", "inches"], horizontal=True)
    step = 0.5 if unit=="cm" else 0.2
    label = f"({unit})"
    col1,col2,col3=st.columns(3)
    with col1:
        chest_in=st.number_input(f"Chest {label}",min_value=0.0,step=step)
        waist_in=st.number_input(f"Waist {label}",min_value=0.0,step=step)
        hips_in=st.number_input(f"Hips {label}",min_value=0.0,step=step)
    with col2:
        la_in=st.number_input(f"Left Arm {label}",min_value=0.0,step=step)
        ra_in=st.number_input(f"Right Arm {label}",min_value=0.0,step=step)
        neck2_in=st.number_input(f"Neck {label}",min_value=0.0,step=step)
    with col3:
        lt_in=st.number_input(f"Left Thigh {label}",min_value=0.0,step=step)
        rt_in=st.number_input(f"Right Thigh {label}",min_value=0.0,step=step)
        calves_in=st.number_input(f"Calves {label}",min_value=0.0,step=step)

    to_cm = (lambda v: v) if unit=="cm" else (lambda v: round(v*2.54,1))
    chest,waist,hips,la,ra,neck2,lt,rt,calves = [to_cm(v) for v in [chest_in,waist_in,hips_in,la_in,ra_in,neck2_in,lt_in,rt_in,calves_in]]

    if unit=="inches":
        st.caption(f"≈ Chest {chest}cm, Waist {waist}cm, Hips {hips}cm")

    if st.button("💾 Save",use_container_width=True):
        cursor.execute("INSERT INTO measurements (user_id, date, chest, waist, hips, left_arm, right_arm, neck, left_thigh, right_thigh, calves) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (uid, str(today), chest, waist, hips, la, ra, neck2, lt, rt, calves)
        )
        conn.commit()
        st.success("✅ Saved!")

    if not measurements_log.empty:
        chart_unit = st.radio("Chart unit", ["cm", "inches"], horizontal=True, key="meas_chart_unit")
        m=st.selectbox("Chart",["Chest","Waist","Hips","Left_Arm","Right_Arm"])
        measurements_log["Date"]=pd.to_datetime(measurements_log["Date"])
        chart_df = measurements_log.copy()
        if chart_unit=="inches":
            chart_df[m] = round(chart_df[m]/2.54, 1)
        fig = px.line(chart_df, x="Date", y=m, markers=True)
        st.plotly_chart(styled_chart(fig), use_container_width=True, key="chart13")

elif page == "💊 Supplement Tracker":
    st.title("💊 Supplement Tracker")
    col1,col2,col3=st.columns(3)
    with col1: sn=st.text_input("Supplement",placeholder="e.g. Whey Protein")
    with col2: sd3=st.text_input("Dosage",placeholder="e.g. 30g")
    with col3: st2=st.selectbox("When",["Morning","Pre-Workout","Post-Workout","Evening","With Meal"])
    if st.button("💾 Log",use_container_width=True):
        cursor.execute("INSERT INTO supplements (user_id, date, supplement, dosage, timing) VALUES (%s, %s, %s, %s, %s)",
            (uid, str(today), sn, sd3, st2)
        )
        conn.commit()
        st.success("✅ Logged!")
    if not supplements_log.empty: st.dataframe(supplements_log,use_container_width=True)
elif page == "🏃 Cardio Tracker":
    st.title("🏃 Cardio Tracker")
    col1,col2=st.columns(2)
    with col1: ct=st.selectbox("Activity",["Running","Cycling","Swimming","Walking","Jump Rope","Rowing","Other"]); dist=st.number_input("Distance (km)",min_value=0.0,step=0.1)
    with col2:
        dur_unit = st.radio("Duration unit", ["Minutes", "Hours"], horizontal=True)
        if dur_unit == "Minutes":
            cdur=st.number_input("Duration (min)",min_value=1,step=1)
        else:
            cdur_hr=st.number_input("Duration (hours)",min_value=0.1,step=0.1,format="%.1f")
            cdur=round(cdur_hr*60)
            st.caption(f"≈ {cdur} minutes")
        ccal=st.number_input("Calories",min_value=0,step=1)
    cnotes=st.text_input("Notes")
    if st.button("💾 Save",use_container_width=True):
        spd=round(dist/(cdur/60),2) if cdur>0 and dist>0 else 0
        cursor.execute("INSERT INTO cardio (user_id, date, activity, distance_km, duration_min, calories, avg_speed_kmh, notes) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (uid, str(today), ct, dist, cdur, ccal, spd, cnotes)
        )
        conn.commit()
        st.success(f"✅ {ct} saved!")
    if not cardio_log.empty:
        col1,col2,col3=st.columns(3)
        col1.metric("Total Distance",f"{round(cardio_log['Distance_km'].sum(),1)} km"); col2.metric("Sessions",len(cardio_log)); col3.metric("Calories",int(cardio_log["Calories"].sum()))
        st.dataframe(cardio_log,use_container_width=True)

elif page == "📈 Leaderboard":
    st.title("📈 Personal Leaderboard")
    if not workouts.empty:
        workouts["Date"]=pd.to_datetime(workouts["Date"]); workouts["Week"]=workouts["Date"].dt.strftime("%Y-W%V")
        weekly=workouts.groupby("Week").agg(Workouts=("Exercise","count"),Calories=("CaloriesBurned","sum"),Duration=("Duration","sum")).reset_index()
        col1,col2,col3=st.columns(3); medals=["🥇","🥈","🥉","4️⃣","5️⃣"]
        with col1:
            st.subheader("🔥 Most Calories")
            for i,row in weekly.sort_values("Calories",ascending=False).head(5).reset_index(drop=True).iterrows(): st.write(f"{medals[i]} {row['Week']}: **{int(row['Calories'])} kcal**")
        with col2:
            st.subheader("🏋️ Most Workouts")
            for i,row in weekly.sort_values("Workouts",ascending=False).head(5).reset_index(drop=True).iterrows(): st.write(f"{medals[i]} {row['Week']}: **{int(row['Workouts'])}**")
        with col3:
            st.subheader("⏱️ Most Duration")
            for i,row in weekly.sort_values("Duration",ascending=False).head(5).reset_index(drop=True).iterrows(): st.write(f"{medals[i]} {row['Week']}: **{int(row['Duration'])} min**")
        fig = px.bar(weekly, x="Week", y="Calories")
        fig.update_traces(marker_color="#FF4B4B")
        st.plotly_chart(styled_chart(fig), use_container_width=True, key="chart14")
    else: st.info("Log workouts to see leaderboard!")

elif page == "📤 Export Data":
    st.title("📤 Export Data")
    col1,col2=st.columns(2)
    with col1:
        for label,df,fname in [("🏋️ Workouts",workouts,"workouts.csv"),("⚖️ Weight",weights,"weight.csv"),("💤 Sleep",sleep_log,"sleep.csv")]:
            st.subheader(label)
            if not df.empty: download_csv(df,fname); st.dataframe(df.tail(3),use_container_width=True)
            else: st.info("No data.")
    with col2:
        for label,df,fname in [("🍎 Nutrition",nutrition_log,"nutrition.csv"),("🏃 Cardio",cardio_log,"cardio.csv"),("📊 Measurements",measurements_log,"measurements.csv")]:
            st.subheader(label)
            if not df.empty: download_csv(df,fname); st.dataframe(df.tail(3),use_container_width=True)
            else: st.info("No data.")

elif page == "🧪 Evaluation":
    st.title("🧪 PhysiqAI Evaluation")
    st.caption("How well each AI feature works — measured on real usage straight from the database, not on demo data.")
    _admins = [e.strip().lower() for e in str(st.secrets.get("ADMIN_EMAILS", "sonusanjan01@gmail.com")).split(",") if e.strip()]
    _is_admin = str(st.session_state.get("user_email", "")).lower() in _admins
    _scope = "My data"
    if _is_admin:
        _scope = st.radio("Scope", ["My data", "All users (admin)"], horizontal=True, key="eval_scope")
    _uid = None if _scope.startswith("All") else uid
    with st.spinner("Running the evaluation..."):
        M = evalm.all_metrics(conn, _uid)

    if _is_admin and _uid is None:
        # Who uses the app — every account, so admins only
        st.subheader("👥 Who uses MyFitPro")
        try:
            _tracking = database.ensure_user_columns()      # retried here if start-up couldn't add them
            _act = evalm.user_activity(conn)
            _sum = evalm.usage_summary(_act, today)
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Accounts", _sum["accounts"])
            c2.metric("Logged anything", _sum["ever_logged"])
            c3.metric("Active last 7 days", _sum["active_7d"])
            c4.metric("Active last 30 days", _sum["active_30d"])
            st.caption(f"{_sum['entries']:,} entries in total. A typical user logged on "
                       f"{_sum['median_active_days']:.0f} different days. 'Active' means at least one entry "
                       f"(workout, weight, water, sleep, meal, cardio, recovery, form check or body scan).")
            _dau = evalm.daily_active(conn, today - datetime.timedelta(days=29))
            if not _dau.empty:
                _fig = px.bar(_dau, x="date", y="users", labels={"date": "", "users": "Users who logged"})
                _fig.update_traces(marker_color="#FF4B4B")
                st.plotly_chart(styled_chart(_fig, height=240), use_container_width=True, key="eval_dau_chart")
            _show_cols = ["name", "email", "created_at", "last_login", "first_active", "last_active", "active_days",
                          "entries"] + [label for _, label in evalm.ACTIVITY_TABLES]
            _tbl = _act[_show_cols].copy()
            for _c in ("created_at", "last_login"):
                _tbl[_c] = _tbl[_c].dt.tz_convert("Asia/Kolkata").dt.strftime("%Y-%m-%d %H:%M").fillna("—")
            _tbl = _tbl.rename(columns={"name": "Name", "email": "Email", "created_at": "Signed up",
                                        "last_login": "Last login", "first_active": "First entry",
                                        "last_active": "Last entry", "active_days": "Days active",
                                        "entries": "Entries", "workouts": "Workouts", "weigh_ins": "Weigh-ins",
                                        "water": "Water", "sleep": "Sleep", "meals": "Meals", "cardio": "Cardio",
                                        "recovery": "Recovery", "form_checks": "Form checks", "body_scans": "Body scans"})
            st.dataframe(_tbl, use_container_width=True, hide_index=True)
            st.download_button("⬇️ Download as CSV", _tbl.to_csv(index=False).encode("utf-8"),
                               file_name=f"myfitpro_users_{today}.csv", mime="text/csv", key="eval_users_csv")
            st.caption("Only admins see this. Sign-up and last-login times are recorded from now on; "
                       "older accounts show “—”." + ("" if _tracking else
                       " (Tracking starts once the database update goes through — another copy of the app, "
                       "such as the live site, is still using the users table. It retries automatically.)"))
        except Exception as e:
            st.error(f"Couldn't load the user list: {e}")

    def _pct(x):
        return "—" if x is None else f"{x * 100:.0f}%"

    st.subheader("🔮 Progress Prediction — walk-forward backtest")
    p = M["prediction"]
    if p.get("error"):
        st.error(p["error"])
    elif not p.get("predictions"):
        st.info("Needs at least 8 days of weight entries to backtest. Log weight on a few more days.")
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("Within the 80% range", _pct(p["coverage"]), help="Should be close to 80% if the ranges are honest.")
        c2.metric("Average error", f"{p['mae']:.2f} kg", delta=f"{p['improvement_pct']:.0f}% better than 'no change'",
                  delta_color="normal" if p["improvement_pct"] >= 0 else "inverse")
        c3.metric("Predictions tested", p["predictions"])
        st.caption(f"Each weigh-in from the 8th on was predicted using only the entries before it, then compared with "
                   f"what actually happened ({p['users']} user(s)). The 'no change' baseline just repeats the last "
                   f"weight (error {p['naive_mae']:.2f} kg).")

    st.subheader("✨ Recommendations")
    r = M["recommendations"]
    if r.get("error"):
        st.error(r["error"])
    elif not r["rated"]:
        st.info("No ratings yet — rate recommendations on the ✨ For You page.")
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("Found useful", _pct(r["acceptance_rate"]), help="Done + Helpful, out of all rated.")
        c2.metric("Marked done", r["done"])
        c3.metric("Ratings", r["rated"])
        bc = r["by_category"].copy()
        bc["Useful"] = (bc["accepted"] / bc["rated"] * 100).round(0).astype(int).astype(str) + "%"
        st.dataframe(bc.rename(columns={"category": "Category", "rated": "Rated", "accepted": "Useful (n)"}),
                     hide_index=True, use_container_width=True)

    c_left, c_right = st.columns(2)
    with c_left:
        st.subheader("🎯 AI Coach")
        c = M["coach"]
        if c.get("error"):
            st.error(c["error"])
        else:
            st.metric("Goal suggestions applied", _pct(c["applied_rate"]))
            st.caption(f"{c['applied']} of {c['suggestions']} suggestions applied, across {c['plans']} weekly plans.")
    with c_right:
        st.subheader("🧬 Physiq Score")
        ph = M["physiq"]
        if ph.get("error"):
            st.error(ph["error"])
        elif not ph["users"]:
            st.caption("No snapshots yet.")
        else:
            st.metric("Average latest score" if _uid is None else "Latest score", f"{ph['avg_latest']:.0f}/100")
            st.caption(f"{ph['snapshots']} daily snapshots from {ph['users']} user(s).")

    c_left, c_right = st.columns(2)
    with c_left:
        st.subheader("🎥 Form Check")
        f = M["form"]
        if f.get("error"):
            st.error(f["error"])
        elif not f["checks"]:
            st.caption("No form checks yet.")
        else:
            fig = px.bar(x=f["by_rating"].index, y=f["by_rating"].values, labels={"x": "", "y": "Checks"})
            st.plotly_chart(styled_chart(fig, height=260), use_container_width=True, key="eval_form_chart")
            st.caption(f"{f['checks']} checks ({f['videos']} video). 'Unclear' rate {_pct(f['unclear_rate'])} — how "
                       f"often the AI declined to judge rather than guess.")
    with c_right:
        st.subheader("🔬 Body Composition")
        b = M["body"]
        if b.get("error"):
            st.error(b["error"])
        else:
            st.metric("Analyses run", b["analyses"])
            if b["avg_score"] is not None:
                st.caption(f"Average Conditioning Score {b['avg_score']:.0f}/100 across {b['scored']} scored analyses.")

    with st.expander("🧫 Offline validation (simulated data, before launch)"):
        st.markdown(
            "- **Prediction ranges:** on 3,000 simulated users, the 80% likely range contained the true value "
            "**79.9%** of the time (4 weeks ahead).\n"
            "- **Walk-forward backtest:** on 40 simulated users (1,160 predictions), coverage **80.7%** and error "
            "**24% lower** than the 'no change' baseline.\n"
            "- **Automated tests:** every feature has tests in the project's `tests/` folder — "
            "run them with `python -m pytest tests`.")

elif page == "👤 User Profile":
    st.title("👤 User Profile")
    st.write(f"**Name:** {uname} | **Email:** {st.session_state.get('user_email','')}")
    st.divider()
    col1,col2=st.columns(2)
    with col1:
        age=st.number_input("Age",min_value=10,max_value=100,value=int(profile.get("age",25)))
        gender=st.selectbox("Gender",["Male","Female"],index=0 if profile.get("gender","Male")=="Male" else 1)
    with col2:
        fl=st.selectbox("Fitness Level",["Beginner","Intermediate","Advanced","Athlete"],index=["Beginner","Intermediate","Advanced","Athlete"].index(profile.get("fitness_level","Beginner")))
        goal=st.selectbox("Goal",["Get Fit","Lose Weight","Build Muscle","Improve Endurance","Stay Healthy"],index=["Get Fit","Lose Weight","Build Muscle","Improve Endurance","Stay Healthy"].index(profile.get("goal","Get Fit")))
    if st.button("💾 Save Profile",use_container_width=True):
        with open(profile_file,"w") as f: json.dump({"name":uname,"age":age,"gender":gender,"fitness_level":fl,"goal":goal},f)
        st.success("✅ Profile saved!")
    st.divider()
    with st.expander("🔒 Change Password"):
      if not block_in_demo("Changing the password"):
        old_pw = st.text_input("Current Password", type="password", key="cp_old")
        new_pw = st.text_input("New Password", type="password", key="cp_new")
        confirm_pw = st.text_input("Confirm New Password", type="password", key="cp_confirm")
        if st.button("Update Password", key="cp_btn"):
            cursor.execute("SELECT password FROM users WHERE id=%s", (uid,))
            stored = cursor.fetchone()[0]
            if not check_password(old_pw, stored):
                st.error("Current password is incorrect.")
            elif new_pw != confirm_pw:
                st.error("New passwords don't match.")
            elif len(new_pw) < 6:
                st.error("New password must be at least 6 characters.")
            else:
                cursor.execute("UPDATE users SET password=%s WHERE id=%s", (hash_password(new_pw), uid))
                conn.commit()
                st.success("✅ Password updated!")

    with st.expander("⚠️ Delete Account"):
      if not block_in_demo("Deleting the account"):
        st.warning("This permanently deletes your account and all data.")
        del_pw = st.text_input("Enter password to confirm", type="password", key="del_pw")
        if st.button("Delete My Account", key="del_btn"):
            cursor.execute("SELECT password FROM users WHERE id=%s", (uid,))
            stored = cursor.fetchone()[0]
            if not check_password(del_pw, stored):
                st.error("Incorrect password.")
            else:
                cursor.execute("DELETE FROM users WHERE id=%s", (uid,))
                conn.commit()
                st.session_state.clear()
                st.success("Account deleted.")
                st.rerun()
