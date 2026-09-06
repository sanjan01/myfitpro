with open(r'C:\Users\sonus\OneDrive\Desktop\MyFitPro\login.py', 'w', encoding='utf-8') as f:
    f.write('''import streamlit as st
from database import conn, cursor
import pandas as pd
import datetime
import json
import os
import base64
import math

st.set_page_config(page_title="MyFitPro", page_icon="🏋️", layout="wide")

st.markdown("""
<style>
#MainMenu, footer, header {visibility: hidden;}
.stApp { background: #0A0A0A; }
.stTextInput input { background: #1A1A1A !important; border: 1px solid #333 !important; border-radius: 8px !important; color: #FFFFFF !important; }
.stTextInput input:focus { border: 1px solid #FF4B4B !important; }
.stButton > button { background: #FF4B4B !important; color: white !important; border: none !important; border-radius: 8px !important; font-size: 16px !important; font-weight: 700 !important; width: 100% !important; }
.stButton > button:hover { background: #FF2B2B !important; box-shadow: 0 8px 25px rgba(255,75,75,0.4) !important; }
.stTabs [data-baseweb="tab-list"] { background: #1A1A1A !important; border-radius: 10px !important; padding: 4px !important; }
.stTabs [aria-selected="true"] { background: #FF4B4B !important; color: white !important; border-radius: 8px !important; }
.stTextInput label { color: #AAAAAA !important; }
</style>
""", unsafe_allow_html=True)

# ==========================
# LOGIN PAGE
# ==========================
if not st.session_state.get("logged_in"):
    col1, col2, col3 = st.columns([1, 1.2, 1])
    with col2:
        st.markdown("""
        <div style='text-align:center; padding: 40px 0 30px 0;'>
            <div style='font-size:42px; font-weight:900; color:#FFFFFF;'>💪 MyFit<span style='color:#FF4B4B;'>Pro</span></div>
            <div style='color:#666; font-size:14px; margin-top:6px;'>Train hard. Track smart. Live fit.</div>
        </div>
        """, unsafe_allow_html=True)

        tab1, tab2 = st.tabs(["🔐 Login", "✨ Sign Up"])

        with tab1:
            st.markdown("<br>", unsafe_allow_html=True)
            login_email = st.text_input("Email Address", placeholder="you@example.com", key="login_email")
            login_password = st.text_input("Password", type="password", placeholder="Enter your password", key="login_password")
            st.markdown("<br>", unsafe_allow_html=True)
            if st.button("Login →", key="login_btn"):
                if not login_email or not login_password:
                    st.error("Please enter your email and password.")
                else:
                    cursor.execute("SELECT * FROM users WHERE email=? AND password=?", (login_email, login_password))
                    user = cursor.fetchone()
                    if user:
                        st.session_state.logged_in = True
                        st.session_state.user_id = user[0]
                        st.session_state.user_name = user[1]
                        st.session_state.user_email = user[2]
                        st.rerun()
                    else:
                        st.error("❌ Invalid email or password.")

        with tab2:
            st.markdown("<br>", unsafe_allow_html=True)
            name = st.text_input("Full Name", placeholder="Your Name", key="signup_name")
            email = st.text_input("Email Address", placeholder="you@example.com", key="signup_email")
            password = st.text_input("Password", type="password", placeholder="Min 6 characters", key="signup_password")
            confirm = st.text_input("Confirm Password", type="password", placeholder="Repeat password", key="confirm_password")
            st.markdown("<br>", unsafe_allow_html=True)
            if st.button("Create Account →", key="signup_btn"):
                if not name or not email or not password:
                    st.error("Please fill in all fields.")
                elif password != confirm:
                    st.error("Passwords do not match.")
                elif len(password) < 6:
                    st.error("Password must be at least 6 characters.")
                else:
                    try:
                        cursor.execute("INSERT INTO users(name, email, password) VALUES (?, ?, ?)", (name, email, password))
                        conn.commit()
                        st.success("✅ Account created! Please login.")
                    except:
                        st.error("Email already registered.")

        st.markdown("""<div style='text-align:center; padding:30px 0; color:#333; font-size:12px;'>© 2026 MyFitPro • Built for Champions 🏆</div>""", unsafe_allow_html=True)
    st.stop()

# ==========================
# FULL APP AFTER LOGIN
# ==========================
uid = st.session_state.user_id
uname = st.session_state.user_name

def load_csv(f):
    try: return pd.read_csv(f)
    except: return pd.DataFrame()

os.makedirs("data", exist_ok=True)

workouts = load_csv(f"data/{uid}_workouts.csv")
weights = load_csv(f"data/{uid}_weights.csv")
sleep_log = load_csv(f"data/{uid}_sleep.csv")
nutrition_log = load_csv(f"data/{uid}_nutrition.csv")
measurements_log = load_csv(f"data/{uid}_measurements.csv")
supplements_log = load_csv(f"data/{uid}_supplements.csv")
cardio_log = load_csv(f"data/{uid}_cardio.csv")
recovery_log = load_csv(f"data/{uid}_recovery.csv")
personal_records = load_csv(f"data/{uid}_records.csv")

goals = {"target_weight":75,"height_cm":165,"weekly_workout_goal":5,"daily_calories_goal":2000,"daily_water_goal":8,"daily_sleep_goal":8}
goal_file = f"data/{uid}_goals.json"
if os.path.exists(goal_file):
    with open(goal_file) as f: goals = json.load(f)

profile = {"name":uname,"age":25,"fitness_level":"Beginner","goal":"Get Fit","gender":"Male"}
profile_file = f"data/{uid}_profile.json"
if os.path.exists(profile_file):
    with open(profile_file) as f: profile = json.load(f)

today = datetime.date.today()

if not workouts.empty:
    if pd.to_datetime(workouts["Date"]).dt.date.eq(today).sum() == 0:
        st.toast("Do not forget to log your workout today!")

st.sidebar.markdown(f"""
<div style='text-align:center; padding: 20px 0;'>
    <div style='font-size:28px; font-weight:900; color:#FFFFFF;'>💪 MyFit<span style='color:#FF4B4B;'>Pro</span></div>
    <div style='color:#888; font-size:13px; margin-top:4px;'>👤 {uname}</div>
</div>
""", unsafe_allow_html=True)
st.sidebar.divider()

page = st.sidebar.selectbox("Navigation", [
    "🏠 Dashboard","📊 Analytics","⚡ Quick Log","🏋️ Add Workout","⚖️ Add Weight",
    "💧 Water Tracker","💤 Sleep Tracker","🍎 Nutrition Tracker","🍽️ Meal Planner",
    "🔥 Calories Goal","📉 Calorie Deficit","🧮 Macro Calculator","🎯 Fitness Goals",
    "🏆 Achievements","🏅 Personal Records","📆 Workout Calendar","🗓️ Streak Heatmap",
    "💬 AI Chatbot","🤖 AI Fitness Tips","⚡ HIIT Generator","💪 Exercise Library",
    "🏋️ Split Tracker","🧘 Recovery Tracker","📝 Workout Notes","🔢 1RM Calculator",
    "💉 Body Fat Calculator","📸 Progress Photos","🗓️ Workout Planner","⏱️ Workout Timer",
    "📊 Body Measurements","💊 Supplement Tracker","🏃 Cardio Tracker",
    "📈 Leaderboard","📤 Export Data","👤 User Profile"
])

st.sidebar.divider()
if st.sidebar.button("🚪 Logout"):
    st.session_state.clear()
    st.rerun()
st.sidebar.caption("💪 Consistency beats motivation")

def get_streak(df):
    if df.empty: return 0
    dates = sorted(pd.to_datetime(df["Date"]).dt.date.unique(), reverse=True)
    t = datetime.date.today()
    if dates[0] < t - datetime.timedelta(days=1): return 0
    s = 1
    for i in range(len(dates)-1):
        if (dates[i]-dates[i+1]).days == 1: s += 1
        else: break
    return s

def call_gemini(prompt):
    import urllib.request, json as j
    key = st.secrets["GEMINI_API_KEY"]
    payload = j.dumps({"contents":[{"parts":[{"text":prompt}]}]}).encode()
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={key}", data=payload, headers={"Content-Type":"application/json"}, method="POST")
    with urllib.request.urlopen(req) as r:
        return j.loads(r.read())["candidates"][0]["content"]["parts"][0]["text"]

def save_csv(df, filename):
    df.to_csv(filename, index=False)

def download_csv(df, filename):
    b64 = base64.b64encode(df.to_csv(index=False).encode()).decode()
    st.markdown(f\'<a href="data:file/csv;base64,{b64}" download="{filename}">📥 Download {filename}</a>\', unsafe_allow_html=True)

if page == "🏠 Dashboard":
    st.title(f"🏋️ Welcome back, {uname}!")
    st.caption("Track workouts • Monitor progress • Build discipline")
    col1,col2,col3,col4,col5 = st.columns(5)
    col1.metric("🏋️ Workouts", len(workouts))
    if not weights.empty:
        lat=weights.iloc[-1]["Weight"]; pr=weights.iloc[-2]["Weight"] if len(weights)>1 else lat
        col2.metric("⚖️ Weight", f"{lat} kg", delta=f"{round(lat-pr,1)} kg")
    else: col2.metric("⚖️ Weight","N/A")
    col3.metric("🔥 Calories", int(workouts["CaloriesBurned"].sum()) if not workouts.empty else 0)
    col4.metric("🔥 Streak", f"{get_streak(workouts)} Days")
    col5.metric("🏃 Distance", f"{round(cardio_log[\'Distance_km\'].sum(),1)} km" if not cardio_log.empty else "0 km")
    st.divider()
    if not workouts.empty:
        workouts["Date"]=pd.to_datetime(workouts["Date"])
        this_week=workouts[workouts["Date"]>=pd.Timestamp.today()-pd.Timedelta(days=6)]
        gd=goals.get("weekly_workout_goal",5); dd=this_week["Date"].dt.date.nunique()
        col_a,col_b,col_c=st.columns(3)
        col_a.metric("Days This Week",f"{dd}/{gd}"); col_b.metric("Duration",f"{int(this_week[\'Duration\'].sum())} min"); col_c.metric("Calories",int(this_week["CaloriesBurned"].sum()))
        st.progress(min(dd/gd,1.0))
        st.bar_chart(this_week.groupby(this_week["Date"].dt.date)["CaloriesBurned"].sum())
    st.divider()
    if not weights.empty:
        tw=goals.get("target_weight",75); cw=weights.iloc[-1]["Weight"]; h=goals.get("height_cm",165); bmi=cw/(h/100)**2
        col1,col2=st.columns(2)
        with col1:
            st.subheader("🎯 Weight Goal"); st.progress(min(cw/tw,1.0)); st.write(f"{cw} kg → {tw} kg")
        with col2:
            st.subheader("🧮 BMI"); st.metric("BMI",round(bmi,1))
            if bmi<18.5: st.info("Underweight")
            elif bmi<25: st.success("Normal Weight ✅")
            elif bmi<30: st.warning("Overweight")
            else: st.error("Obese")
    st.divider()
    col1,col2=st.columns(2)
    with col1:
        if not workouts.empty:
            st.subheader("📈 Calories Burned"); wc=workouts.copy(); wc["Date"]=pd.to_datetime(wc["Date"])
            st.line_chart(wc.groupby(wc["Date"].dt.date)["CaloriesBurned"].sum())
    with col2:
        if not weights.empty:
            st.subheader("📈 Weight"); weights["Date"]=pd.to_datetime(weights["Date"]); st.line_chart(weights,x="Date",y="Weight")

elif page == "📊 Analytics":
    st.title("📊 Full Analytics Dashboard")
    tab1,tab2,tab3,tab4,tab5=st.tabs(["🏋️ Workouts","⚖️ Weight","💤 Sleep","🍎 Nutrition","🏃 Cardio"])
    with tab1:
        if not workouts.empty:
            workouts["Date"]=pd.to_datetime(workouts["Date"])
            col1,col2,col3,col4=st.columns(4)
            col1.metric("Total",len(workouts)); col2.metric("Calories",int(workouts["CaloriesBurned"].sum())); col3.metric("Duration",f"{int(workouts[\'Duration\'].sum())} min"); col4.metric("Avg Cal",int(workouts["CaloriesBurned"].mean()))
            st.line_chart(workouts.groupby(workouts["Date"].dt.date)["CaloriesBurned"].sum())
            st.bar_chart(workouts["Exercise"].value_counts().head(10))
        else: st.info("No data yet.")
    with tab2:
        if not weights.empty:
            weights["Date"]=pd.to_datetime(weights["Date"])
            col1,col2,col3=st.columns(3)
            col1.metric("Current",f"{weights.iloc[-1][\'Weight\']} kg"); col2.metric("Highest",f"{weights[\'Weight\'].max()} kg"); col3.metric("Lowest",f"{weights[\'Weight\'].min()} kg")
            st.line_chart(weights,x="Date",y="Weight")
        else: st.info("No data yet.")
    with tab3:
        if not sleep_log.empty:
            sleep_log["Date"]=pd.to_datetime(sleep_log["Date"])
            col1,col2,col3=st.columns(3)
            col1.metric("Avg",f"{round(sleep_log[\'Hours\'].mean(),1)} hrs"); col2.metric("Best",f"{sleep_log[\'Hours\'].max()} hrs"); col3.metric("Worst",f"{sleep_log[\'Hours\'].min()} hrs")
            st.line_chart(sleep_log,x="Date",y="Hours")
        else: st.info("No data yet.")
    with tab4:
        if not nutrition_log.empty:
            nutrition_log["Date"]=pd.to_datetime(nutrition_log["Date"])
            col1,col2,col3=st.columns(3)
            col1.metric("Avg Cal",int(nutrition_log["Calories"].mean())); col2.metric("Avg Protein",f"{int(nutrition_log[\'Protein_g\'].mean())}g"); col3.metric("Avg Carbs",f"{int(nutrition_log[\'Carbs_g\'].mean())}g")
            st.line_chart(nutrition_log.groupby(nutrition_log["Date"].dt.date)["Calories"].sum())
        else: st.info("No data yet.")
    with tab5:
        if not cardio_log.empty:
            cardio_log["Date"]=pd.to_datetime(cardio_log["Date"])
            col1,col2,col3=st.columns(3)
            col1.metric("Distance",f"{round(cardio_log[\'Distance_km\'].sum(),1)} km"); col2.metric("Sessions",len(cardio_log)); col3.metric("Calories",int(cardio_log["Calories"].sum()))
            st.line_chart(cardio_log,x="Date",y="Distance_km")
        else: st.info("No data yet.")

elif page == "⚡ Quick Log":
    st.title("⚡ Quick Log")
    quick_exercises=["Push-Ups","Pull-Ups","Squats","Running","Cycling","Plank","Burpees","Jumping Jacks","Deadlift","Bench Press"]
    col1,col2,col3=st.columns(3)
    with col1: qe=st.selectbox("Exercise",quick_exercises)
    with col2: qd=st.number_input("Duration (min)",min_value=1,max_value=300,value=30,step=5)
    with col3: qi=st.selectbox("Intensity",["Low","Medium","High"])
    ec={"Low":4,"Medium":7,"High":10}[qi]*qd
    st.info(f"Estimated calories: **{ec} kcal**")
    if st.button("⚡ Quick Save!",use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Exercise":[qe],"Duration":[qd],"CaloriesBurned":[ec],"Notes":["Quick Log"]})
        try: updated=pd.concat([pd.read_csv(f"data/{uid}_workouts.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv(f"data/{uid}_workouts.csv",index=False)
        st.success(f"✅ {qe} logged! {ec} cal!"); st.balloons()

elif page == "🏋️ Add Workout":
    st.title("🏋️ Add Workout")
    exercise=st.text_input("Exercise Name"); notes=st.text_area("Notes",height=80)
    col1,col2=st.columns(2)
    with col1: duration=st.number_input("Duration (min)",min_value=1,step=1)
    with col2: calories=st.number_input("Calories Burned",min_value=0,step=1)
    if st.button("💾 Save Workout",use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Exercise":[exercise],"Duration":[duration],"CaloriesBurned":[calories],"Notes":[notes]})
        try: updated=pd.concat([pd.read_csv(f"data/{uid}_workouts.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv(f"data/{uid}_workouts.csv",index=False)
        st.success("✅ Workout Saved!"); st.balloons()

elif page == "⚖️ Add Weight":
    st.title("⚖️ Add Weight")
    weight=st.number_input("Weight (kg)",min_value=1.0,step=0.1)
    if st.button("💾 Save Weight",use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Weight":[weight]})
        try: updated=pd.concat([pd.read_csv(f"data/{uid}_weights.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv(f"data/{uid}_weights.csv",index=False); st.success("✅ Weight Saved!")

elif page == "💧 Water Tracker":
    st.title("💧 Water Intake Tracker")
    dg=goals.get("daily_water_goal",8); water=st.number_input("Glasses today",min_value=0,step=1)
    if water>0:
        st.progress(min(water/dg,1.0)); st.write(f"**{water}/{dg} glasses — {round((water/dg)*100)}%**")
        if water>=dg: st.success("✅ Goal reached!")
        elif water>=dg*0.5: st.warning("Halfway there!")
        else: st.info("Keep drinking!")
    if st.button("💾 Save",use_container_width=True): st.success(f"✅ Saved {water} glasses!")

elif page == "💤 Sleep Tracker":
    st.title("💤 Sleep Tracker")
    col1,col2=st.columns(2)
    with col1: sd=st.date_input("Date",value=today)
    with col2: hours=st.number_input("Hours Slept",min_value=0.0,max_value=24.0,step=0.5,value=7.0)
    quality=st.select_slider("Sleep Quality",options=["Very Poor","Poor","Fair","Good","Excellent"],value="Good")
    dsg=goals.get("daily_sleep_goal",8)
    if hours>0:
        st.progress(min(hours/dsg,1.0))
        if hours<6: st.error("Less than 6 hours!")
        elif hours<7: st.warning("Slightly under recommended.")
        else: st.success("✅ Great sleep!")
    if st.button("💾 Save Sleep Log",use_container_width=True):
        nd=pd.DataFrame({"Date":[sd],"Hours":[hours],"Quality":[quality]})
        try: updated=pd.concat([pd.read_csv(f"data/{uid}_sleep.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv(f"data/{uid}_sleep.csv",index=False); st.success("✅ Saved!")
    if not sleep_log.empty:
        sleep_log["Date"]=pd.to_datetime(sleep_log["Date"]); st.line_chart(sleep_log,x="Date",y="Hours")

elif page == "🍎 Nutrition Tracker":
    st.title("🍎 Daily Nutrition Tracker")
    col1,col2=st.columns(2)
    with col1: mn=st.text_input("Meal/Food"); mc=st.number_input("Calories",min_value=0,step=10)
    with col2: p=st.number_input("Protein (g)",min_value=0,step=1); c=st.number_input("Carbs (g)",min_value=0,step=1); fat=st.number_input("Fats (g)",min_value=0,step=1)
    if st.button("💾 Log Meal",use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Meal":[mn],"Calories":[mc],"Protein_g":[p],"Carbs_g":[c],"Fats_g":[fat]})
        try: updated=pd.concat([pd.read_csv(f"data/{uid}_nutrition.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv(f"data/{uid}_nutrition.csv",index=False); st.success("✅ Meal logged!")
    if not nutrition_log.empty:
        tm=nutrition_log[nutrition_log["Date"].astype(str)==str(today)]
        if not tm.empty:
            col1,col2,col3,col4=st.columns(4)
            col1.metric("Calories",int(tm["Calories"].sum())); col2.metric("Protein",f"{int(tm[\'Protein_g\'].sum())}g"); col3.metric("Carbs",f"{int(tm[\'Carbs_g\'].sum())}g"); col4.metric("Fats",f"{int(tm[\'Fats_g\'].sum())}g")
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
            try: st.markdown(call_gemini(f"7-day meal plan. Goal: {profile.get(\'goal\')}. {goals.get(\'daily_calories_goal\',2000)} kcal/day. Breakfast, Lunch, Dinner, Snack each day."))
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
        h=st.number_input("Height (cm)",min_value=100,step=1,value=int(goals.get("height_cm",165)))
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
        nd=pd.DataFrame({"Date":[today],"Exercise":[pre],"Weight_kg":[prw],"Reps":[prr]})
        try: updated=pd.concat([pd.read_csv(f"data/{uid}_records.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv(f"data/{uid}_records.csv",index=False); st.success(f"✅ PR saved!"); st.balloons()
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
                    st.markdown(f"<div style=\'background:{bg};width:12px;height:12px;margin:1px;border-radius:2px;\'></div>",unsafe_allow_html=True)
        st.metric("Active Days",len(wc))
    else: st.info("No workouts yet!")

elif page == "💬 AI Chatbot":
    st.title("💬 AI Fitness Chatbot")
    if "messages" not in st.session_state: st.session_state.messages=[]
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]): st.markdown(msg["content"])
    if prompt:=st.chat_input("Ask me anything about fitness..."):
        st.session_state.messages.append({"role":"user","content":prompt})
        with st.chat_message("user"): st.markdown(prompt)
        ctx=f"User: {uname}, goal: {profile.get(\'goal\')}."
        if not workouts.empty: ctx+=f" Workouts: {len(workouts)}, streak: {get_streak(workouts)} days."
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                try:
                    resp=call_gemini(f"You are a friendly fitness coach. {ctx} User says: {prompt}. Reply in 2-4 sentences.")
                    st.markdown(resp); st.session_state.messages.append({"role":"assistant","content":resp})
                except Exception as e: st.error(f"Error: {e}")
    if st.button("🗑️ Clear Chat"): st.session_state.messages=[]; st.rerun()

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
            try: st.markdown(call_gemini(f"Fitness coach. Data: {uc}. Want: {tt}. {(\'Question: \'+cq) if cq else \'\'} Give 4-6 bullet points."))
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
        with st.expander(f"💪 {ex[\'name\']} — {ex[\'d\']} | {ex[\'e\']}"): st.write(ex["desc"])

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
    for day,wp in plan2.items(): st.write(f"**{day}:** {\'🛌 \'+wp if \'Rest\' in wp else \'💪 \'+wp}")

elif page == "🧘 Recovery Tracker":
    st.title("🧘 Recovery Tracker")
    muscles=["Chest","Back","Shoulders","Biceps","Triceps","Quads","Hamstrings","Calves","Core","Glutes"]
    soreness={}
    col1,col2=st.columns(2)
    for i,m in enumerate(muscles):
        with (col1 if i%2==0 else col2): soreness[m]=st.slider(m,1,5,1)
    rs=st.slider("Overall Recovery (1-10)",1,10,7); rn=st.text_area("Notes")
    if st.button("💾 Save Recovery",use_container_width=True):
        row={"Date":today,"Recovery_Score":rs,"Notes":rn}; row.update(soreness)
        nd=pd.DataFrame([row])
        try: updated=pd.concat([pd.read_csv(f"data/{uid}_recovery.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv(f"data/{uid}_recovery.csv",index=False); st.success("✅ Recovery logged!")
    for m,score in soreness.items():
        color="🟢" if score<=2 else ("🟡" if score<=3 else "🔴")
        st.write(f"{color} **{m}:** {\'▓\'*score}{\'░\'*(5-score)}")
    if not recovery_log.empty:
        recovery_log["Date"]=pd.to_datetime(recovery_log["Date"]); st.line_chart(recovery_log,x="Date",y="Recovery_Score")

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
            with st.expander(f"📝 {row[\'Date\']} — {row.get(\'Title\',\'Note\')}"): st.write(row.get("Notes","")); st.write(f"Mood: {row.get(\'Mood\',\'—\')} | Energy: {row.get(\'Energy\',\'—\')}/10")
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
    pd_dir=f"data/photos_{uid}"; os.makedirs(pd_dir,exist_ok=True)
    col1,col2=st.columns(2)
    with col1: phd=st.date_input("Date",value=today)
    with col2: phl=st.selectbox("Label",["Front","Back","Side Left","Side Right"])
    upl=st.file_uploader("Upload Photo",type=["jpg","jpeg","png"])
    if upl and st.button("💾 Save Photo",use_container_width=True):
        with open(f"{pd_dir}/{phd}_{phl.replace(\' \',\'_\')}.jpg","wb") as f: f.write(upl.read())
        st.success("✅ Photo saved!")
    if os.path.exists(pd_dir):
        photos=sorted(os.listdir(pd_dir),reverse=True)
        if photos:
            cols=st.columns(3)
            for i,ph in enumerate(photos):
                with cols[i%3]: st.image(f"{pd_dir}/{ph}",caption=ph.replace("_"," ").replace(".jpg",""),use_container_width=True)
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
    for day,wp in plan3.items(): st.write(f"**{day}:** {\'💪 \'+wp if wp else \'🛌 Rest Day\'}")
    if st.button("🤖 Generate AI Plan",use_container_width=True):
        with st.spinner("Generating..."):
            try: st.markdown(call_gemini(f"7-day workout plan for {profile.get(\'fitness_level\',\'Beginner\')}, goal: {profile.get(\'goal\')}. One line per day."))
            except Exception as e: st.error(f"Error: {e}")

elif page == "⏱️ Workout Timer":
    st.title("⏱️ Workout Timer")
    col1,col2,col3=st.columns(3)
    with col1: mins=st.number_input("Minutes",min_value=0,max_value=120,value=0,step=1)
    with col2: secs=st.number_input("Seconds",min_value=0,max_value=59,value=30,step=5)
    with col3: tt=st.selectbox("Type",["Countdown","Rest Timer","HIIT"])
    st.markdown(f"<div style=\'text-align:center;padding:30px;background:#1A1D24;border-radius:15px;\'><h1 style=\'font-size:80px;color:#FF4B4B;\'>{int(mins):02d}:{int(secs):02d}</h1><p style=\'color:#888;\'>{tt} Timer</p></div>",unsafe_allow_html=True)
    col1,col2,col3,col4=st.columns(4); col1.metric("Rest","30 sec"); col2.metric("Set","45 sec"); col3.metric("HIIT Work","20 sec"); col4.metric("HIIT Rest","10 sec")

elif page == "📊 Body Measurements":
    st.title("📊 Body Measurements")
    col1,col2,col3=st.columns(3)
    with col1: chest=st.number_input("Chest (cm)",min_value=0.0,step=0.5); waist=st.number_input("Waist (cm)",min_value=0.0,step=0.5); hips=st.number_input("Hips (cm)",min_value=0.0,step=0.5)
    with col2: la=st.number_input("Left Arm (cm)",min_value=0.0,step=0.5); ra=st.number_input("Right Arm (cm)",min_value=0.0,step=0.5); neck2=st.number_input("Neck (cm)",min_value=0.0,step=0.5)
    with col3: lt=st.number_input("Left Thigh (cm)",min_value=0.0,step=0.5); rt=st.number_input("Right Thigh (cm)",min_value=0.0,step=0.5); calves=st.number_input("Calves (cm)",min_value=0.0,step=0.5)
    if st.button("💾 Save",use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Chest":[chest],"Waist":[waist],"Hips":[hips],"Left_Arm":[la],"Right_Arm":[ra],"Neck":[neck2],"Left_Thigh":[lt],"Right_Thigh":[rt],"Calves":[calves]})
        try: updated=pd.concat([pd.read_csv(f"data/{uid}_measurements.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv(f"data/{uid}_measurements.csv",index=False); st.success("✅ Saved!")
    if not measurements_log.empty:
        m=st.selectbox("Chart",["Chest","Waist","Hips","Left_Arm","Right_Arm"])
        measurements_log["Date"]=pd.to_datetime(measurements_log["Date"]); st.line_chart(measurements_log,x="Date",y=m)

elif page == "💊 Supplement Tracker":
    st.title("💊 Supplement Tracker")
    col1,col2,col3=st.columns(3)
    with col1: sn=st.text_input("Supplement",placeholder="e.g. Whey Protein")
    with col2: sd3=st.text_input("Dosage",placeholder="e.g. 30g")
    with col3: st2=st.selectbox("When",["Morning","Pre-Workout","Post-Workout","Evening","With Meal"])
    if st.button("💾 Log",use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Supplement":[sn],"Dosage":[sd3],"Timing":[st2]})
        try: updated=pd.concat([pd.read_csv(f"data/{uid}_supplements.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv(f"data/{uid}_supplements.csv",index=False); st.success("✅ Logged!")
    if not supplements_log.empty: st.dataframe(supplements_log,use_container_width=True)

elif page == "🏃 Cardio Tracker":
    st.title("🏃 Cardio Tracker")
    col1,col2=st.columns(2)
    with col1: ct=st.selectbox("Activity",["Running","Cycling","Swimming","Walking","Jump Rope","Rowing","Other"]); dist=st.number_input("Distance (km)",min_value=0.0,step=0.1)
    with col2: cdur=st.number_input("Duration (min)",min_value=1,step=1); ccal=st.number_input("Calories",min_value=0,step=1)
    cnotes=st.text_input("Notes")
    if st.button("💾 Save",use_container_width=True):
        spd=round(dist/(cdur/60),2) if cdur>0 and dist>0 else 0
        nd=pd.DataFrame({"Date":[today],"Activity":[ct],"Distance_km":[dist],"Duration_min":[cdur],"Calories":[ccal],"Avg_Speed_kmh":[spd],"Notes":[cnotes]})
        try: updated=pd.concat([pd.read_csv(f"data/{uid}_cardio.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv(f"data/{uid}_cardio.csv",index=False); st.success(f"✅ {ct} saved!")
    if not cardio_log.empty:
        col1,col2,col3=st.columns(3)
        col1.metric("Total Distance",f"{round(cardio_log[\'Distance_km\'].sum(),1)} km"); col2.metric("Sessions",len(cardio_log)); col3.metric("Calories",int(cardio_log["Calories"].sum()))
        st.dataframe(cardio_log,use_container_width=True)

elif page == "📈 Leaderboard":
    st.title("📈 Personal Leaderboard")
    if not workouts.empty:
        workouts["Date"]=pd.to_datetime(workouts["Date"]); workouts["Week"]=workouts["Date"].dt.strftime("%Y-W%V")
        weekly=workouts.groupby("Week").agg(Workouts=("Exercise","count"),Calories=("CaloriesBurned","sum"),Duration=("Duration","sum")).reset_index()
        col1,col2,col3=st.columns(3); medals=["🥇","🥈","🥉","4️⃣","5️⃣"]
        with col1:
            st.subheader("🔥 Most Calories")
            for i,row in weekly.sort_values("Calories",ascending=False).head(5).reset_index(drop=True).iterrows(): st.write(f"{medals[i]} {row[\'Week\']}: **{int(row[\'Calories\'])} kcal**")
        with col2:
            st.subheader("🏋️ Most Workouts")
            for i,row in weekly.sort_values("Workouts",ascending=False).head(5).reset_index(drop=True).iterrows(): st.write(f"{medals[i]} {row[\'Week\']}: **{int(row[\'Workouts\'])}**")
        with col3:
            st.subheader("⏱️ Most Duration")
            for i,row in weekly.sort_values("Duration",ascending=False).head(5).reset_index(drop=True).iterrows(): st.write(f"{medals[i]} {row[\'Week\']}: **{int(row[\'Duration\'])} min**")
        st.bar_chart(weekly.set_index("Week")["Calories"])
    else: st.info("Log workouts to see leaderboard!")

elif page == "📤 Export Data":
    st.title("📤 Export Data")
    col1,col2=st.columns(2)
    with col1:
        for label,df,fname in [("🏋️ Workouts",workouts,f"data/{uid}_workouts.csv"),("⚖️ Weight",weights,f"data/{uid}_weights.csv"),("💤 Sleep",sleep_log,f"data/{uid}_sleep.csv")]:
            st.subheader(label)
            if not df.empty: download_csv(df,fname); st.dataframe(df.tail(3),use_container_width=True)
            else: st.info("No data.")
    with col2:
        for label,df,fname in [("🍎 Nutrition",nutrition_log,f"data/{uid}_nutrition.csv"),("🏃 Cardio",cardio_log,f"data/{uid}_cardio.csv"),("📊 Measurements",measurements_log,f"data/{uid}_measurements.csv")]:
            st.subheader(label)
            if not df.empty: download_csv(df,fname); st.dataframe(df.tail(3),use_container_width=True)
            else: st.info("No data.")

elif page == "👤 User Profile":
    st.title("👤 User Profile")
    st.write(f"**Name:** {uname} | **Email:** {st.session_state.get(\'user_email\',\'\')}")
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
    col1,col2,col3,col4,col5=st.columns(5)
    col1.metric("Workouts",len(workouts)); col2.metric("Cardio",len(cardio_log)); col3.metric("Meals",len(nutrition_log)); col4.metric("Sleep",len(sleep_log)); col5.metric("Streak",f"{get_streak(workouts)} days")
    st.divider()
    if st.button("🚪 Logout",use_container_width=True):
        st.session_state.clear(); st.rerun()
''')
print("Done! Full MyFitPro with 35 pages written to login.py!")
