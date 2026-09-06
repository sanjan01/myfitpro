import streamlit as st
import sqlite3
import pandas as pd
import datetime

# ── Guard: must be logged in ──
if "logged_in" not in st.session_state:
    st.warning("Please login first.")
    st.stop()

st.set_page_config(page_title="MyFitPro", page_icon="🏋️", layout="wide")

# ── Database connection ──
conn = sqlite3.connect("myfitpro.db", check_same_thread=False)
cursor = conn.cursor()

today = datetime.date.today()

# ── Sidebar ──
st.sidebar.title("🏋️ MyFitPro")
st.sidebar.caption(f"👤 {st.session_state.user_name}")
st.sidebar.divider()

page = st.sidebar.selectbox("Navigation", [
    "🏠 Dashboard",
    "🏋️ Add Workout",
    "📆 Workout History",
])

st.sidebar.divider()
if st.sidebar.button("🚪 Logout"):
    for key in ["logged_in", "user_id", "user_name", "user_email"]:
        st.session_state.pop(key, None)
    st.rerun()

# ── Dashboard ──
if page == "🏠 Dashboard":
    st.title(f"Welcome back, {st.session_state.user_name}!")
    cursor.execute("SELECT COUNT(*), COALESCE(SUM(calories),0) FROM workouts WHERE user_id = ?",
                   (st.session_state.user_id,))
    count, total_cal = cursor.fetchone()
    col1, col2 = st.columns(2)
    col1.metric("🏋️ Total Workouts", count)
    col2.metric("🔥 Total Calories", int(total_cal))

# ── Add Workout ──
elif page == "🏋️ Add Workout":
    st.title("🏋️ Add Workout")
    exercise = st.text_input("Exercise Name")
    col1, col2 = st.columns(2)
    with col1:
        duration = st.number_input("Duration (min)", min_value=1, step=1)
    with col2:
        calories = st.number_input("Calories Burned", min_value=0, step=1)
    workout_date = st.date_input("Date", value=today)

    if st.button("💾 Save Workout", use_container_width=True):
        if not exercise.strip():
            st.error("Please enter an exercise name.")
        else:
            cursor.execute(
                "INSERT INTO workouts (user_id, date, exercise, duration, calories) VALUES (?, ?, ?, ?, ?)",
                (st.session_state.user_id, str(workout_date), exercise, duration, calories)
            )
            conn.commit()
            st.success(f"✅ {exercise} saved!")
            st.balloons()

# ── Workout History ──
elif page == "📆 Workout History":
    st.title("📆 Workout History")
    df = pd.read_sql_query(
        "SELECT date AS Date, exercise AS Exercise, duration AS 'Duration (min)', calories AS Calories FROM workouts WHERE user_id = ? ORDER BY date DESC",
        conn, params=(st.session_state.user_id,)
    )
    if df.empty:
        st.info("No workouts logged yet. Add one from the sidebar!")
    else:
        st.dataframe(df, use_container_width=True)