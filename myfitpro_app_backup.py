import os

code = '''import streamlit as st
import pandas as pd
import datetime
import json
import os
import base64
import math

st.set_page_config(page_title="FitTrack Pro", page_icon="🏋️", layout="wide")

def load_csv(f):
    try: return pd.read_csv(f)
    except: return pd.DataFrame()

workouts = load_csv("workouts.csv")
weights = load_csv("weight_log.csv")
sleep_log = load_csv("sleep_log.csv")
nutrition_log = load_csv("nutrition_log.csv")
measurements_log = load_csv("measurements_log.csv")
supplements_log = load_csv("supplements_log.csv")
cardio_log = load_csv("cardio_log.csv")
recovery_log = load_csv("recovery_log.csv")
personal_records = load_csv("personal_records.csv")

goals = {"target_weight":75,"height_cm":165,"weekly_workout_goal":5,"daily_calories_goal":2000,"daily_water_goal":8,"daily_sleep_goal":8}
if os.path.exists("fitness_goals.json"):
    with open("fitness_goals.json") as f: goals = json.load(f)

profile = {"name":"Athlete","age":25,"fitness_level":"Beginner","goal":"Get Fit","gender":"Male"}
if os.path.exists("profile.json"):
    with open("profile.json") as f: profile = json.load(f)

today = datetime.date.today()
if not workouts.empty:
    if pd.to_datetime(workouts["Date"]).dt.date.eq(today).sum() == 0:
        st.toast("Do not forget to log your workout today!")

st.sidebar.image("https://img.icons8.com/emoji/96/person-lifting-weights.png", width=60)
st.sidebar.title("FitTrack Pro")
st.sidebar.caption(f"👤 {profile.get(chr(110)+chr(97)+chr(109)+chr(101), chr(65)+chr(116)+chr(104)+chr(108)+chr(101)+chr(116)+chr(101))}")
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

def download_csv(df, filename):
    b64 = base64.b64encode(df.to_csv(index=False).encode()).decode()
    st.markdown(f\'<a href="data:file/csv;base64,{b64}" download="{filename}">📥 Download {filename}</a>\', unsafe_allow_html=True)

if page == "🏠 Dashboard":
    name = profile.get("name","Athlete")
    st.title(f"🏋️ Welcome back, {name}!")
    st.caption("Track workouts • Monitor progress • Build discipline")
    col1,col2,col3,col4,col5 = st.columns(5)
    col1.metric("🏋️ Workouts", len(workouts))
    if not weights.empty:
        lat = weights.iloc[-1]["Weight"]
        pr = weights.iloc[-2]["Weight"] if len(weights)>1 else lat
        col2.metric("⚖️ Weight", f"{lat} kg", delta=f"{round(lat-pr,1)} kg")
    else: col2.metric("⚖️ Weight","N/A")
    col3.metric("🔥 Calories", int(workouts["CaloriesBurned"].sum()) if not workouts.empty else 0)
    col4.metric("🔥 Streak", f"{get_streak(workouts)} Days")
    col5.metric("🏃 Distance", f"{round(cardio_log['Distance_km'].sum(),1)} km" if not cardio_log.empty else "0 km")
    st.divider()
    if not workouts.empty:
        workouts["Date"] = pd.to_datetime(workouts["Date"])
        this_week = workouts[workouts["Date"] >= pd.Timestamp.today()-pd.Timedelta(days=6)]
        gd = goals.get("weekly_workout_goal",5)
        dd = this_week["Date"].dt.date.nunique()
        col_a,col_b,col_c = st.columns(3)
        col_a.metric("Days This Week", f"{dd}/{gd}")
        col_b.metric("Duration", f"{int(this_week['Duration'].sum())} min")
        col_c.metric("Calories", int(this_week["CaloriesBurned"].sum()))
        st.progress(min(dd/gd,1.0))
        st.bar_chart(this_week.groupby(this_week["Date"].dt.date)["CaloriesBurned"].sum())
    st.divider()
    if not weights.empty:
        tw = goals.get("target_weight",75); cw = weights.iloc[-1]["Weight"]; h = goals.get("height_cm",165)
        bmi = cw/(h/100)**2
        col1,col2 = st.columns(2)
        with col1:
            st.subheader("🎯 Weight Goal")
            st.progress(min(cw/tw,1.0)); st.write(f"{cw} kg → {tw} kg")
        with col2:
            st.subheader("🧮 BMI")
            st.metric("BMI", round(bmi,1))
            if bmi<18.5: st.info("Underweight")
            elif bmi<25: st.success("Normal Weight ✅")
            elif bmi<30: st.warning("Overweight")
            else: st.error("Obese")
    st.divider()
    col1,col2 = st.columns(2)
    with col1:
        if not workouts.empty:
            st.subheader("📈 Calories Burned")
            wc = workouts.copy(); wc["Date"]=pd.to_datetime(wc["Date"])
            st.line_chart(wc.groupby(wc["Date"].dt.date)["CaloriesBurned"].sum())
    with col2:
        if not weights.empty:
            st.subheader("📈 Weight")
            weights["Date"]=pd.to_datetime(weights["Date"])
            st.line_chart(weights, x="Date", y="Weight")

elif page == "📊 Analytics":
    st.title("📊 Full Analytics Dashboard")
    tab1,tab2,tab3,tab4,tab5 = st.tabs(["🏋️ Workouts","⚖️ Weight","💤 Sleep","🍎 Nutrition","🏃 Cardio"])
    with tab1:
        if not workouts.empty:
            workouts["Date"]=pd.to_datetime(workouts["Date"])
            col1,col2,col3,col4=st.columns(4)
            col1.metric("Total",len(workouts)); col2.metric("Calories",int(workouts["CaloriesBurned"].sum()))
            col3.metric("Duration",f"{int(workouts['Duration'].sum())} min"); col4.metric("Avg Cal",int(workouts["CaloriesBurned"].mean()))
            st.line_chart(workouts.groupby(workouts["Date"].dt.date)["CaloriesBurned"].sum())
            st.bar_chart(workouts["Exercise"].value_counts().head(10))
        else: st.info("No data yet.")
    with tab2:
        if not weights.empty:
            weights["Date"]=pd.to_datetime(weights["Date"])
            col1,col2,col3=st.columns(3)
            col1.metric("Current",f"{weights.iloc[-1]['Weight']} kg"); col2.metric("Highest",f"{weights['Weight'].max()} kg"); col3.metric("Lowest",f"{weights['Weight'].min()} kg")
            st.line_chart(weights,x="Date",y="Weight")
        else: st.info("No data yet.")
    with tab3:
        if not sleep_log.empty:
            sleep_log["Date"]=pd.to_datetime(sleep_log["Date"])
            col1,col2,col3=st.columns(3)
            col1.metric("Avg",f"{round(sleep_log['Hours'].mean(),1)} hrs"); col2.metric("Best",f"{sleep_log['Hours'].max()} hrs"); col3.metric("Worst",f"{sleep_log['Hours'].min()} hrs")
            st.line_chart(sleep_log,x="Date",y="Hours"); st.bar_chart(sleep_log["Quality"].value_counts())
        else: st.info("No data yet.")
    with tab4:
        if not nutrition_log.empty:
            nutrition_log["Date"]=pd.to_datetime(nutrition_log["Date"])
            col1,col2,col3=st.columns(3)
            col1.metric("Avg Cal",int(nutrition_log["Calories"].mean())); col2.metric("Avg Protein",f"{int(nutrition_log['Protein_g'].mean())}g"); col3.metric("Avg Carbs",f"{int(nutrition_log['Carbs_g'].mean())}g")
            st.line_chart(nutrition_log.groupby(nutrition_log["Date"].dt.date)["Calories"].sum())
        else: st.info("No data yet.")
    with tab5:
        if not cardio_log.empty:
            cardio_log["Date"]=pd.to_datetime(cardio_log["Date"])
            col1,col2,col3=st.columns(3)
            col1.metric("Distance",f"{round(cardio_log['Distance_km'].sum(),1)} km"); col2.metric("Sessions",len(cardio_log)); col3.metric("Calories",int(cardio_log["Calories"].sum()))
            st.line_chart(cardio_log,x="Date",y="Distance_km"); st.bar_chart(cardio_log["Activity"].value_counts())
        else: st.info("No data yet.")

elif page == "⚡ Quick Log":
    st.title("⚡ Quick Log")
    st.write("Log your workout in seconds!")
    quick_exercises=["Push-Ups","Pull-Ups","Squats","Running","Cycling","Plank","Burpees","Jumping Jacks","Deadlift","Bench Press"]
    col1,col2,col3=st.columns(3)
    with col1: qe=st.selectbox("Exercise",quick_exercises)
    with col2: qd=st.number_input("Duration (min)",min_value=1,max_value=300,value=30,step=5)
    with col3: qi=st.selectbox("Intensity",["Low","Medium","High"])
    ec={"Low":4,"Medium":7,"High":10}[qi]*qd
    st.info(f"Estimated calories: **{ec} kcal**")
    if st.button("⚡ Quick Save!", use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Exercise":[qe],"Duration":[qd],"CaloriesBurned":[ec],"Notes":["Quick Log"]})
        try: updated=pd.concat([pd.read_csv("workouts.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv("workouts.csv",index=False)
        st.success(f"✅ {qe} logged! {ec} cal!"); st.balloons()

elif page == "🏋️ Add Workout":
    st.title("🏋️ Add Workout")
    exercise=st.text_input("Exercise Name")
    notes=st.text_area("Notes (optional)",height=80)
    col1,col2=st.columns(2)
    with col1: duration=st.number_input("Duration (min)",min_value=1,step=1)
    with col2: calories=st.number_input("Calories Burned",min_value=0,step=1)
    if st.button("💾 Save Workout",use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Exercise":[exercise],"Duration":[duration],"CaloriesBurned":[calories],"Notes":[notes]})
        try: updated=pd.concat([pd.read_csv("workouts.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv("workouts.csv",index=False)
        st.success("✅ Workout Saved!"); st.balloons()

elif page == "⚖️ Add Weight":
    st.title("⚖️ Add Weight")
    weight=st.number_input("Weight (kg)",min_value=1.0,step=0.1)
    if st.button("💾 Save Weight",use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Weight":[weight]})
        try: updated=pd.concat([pd.read_csv("weight_log.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv("weight_log.csv",index=False); st.success("✅ Weight Saved!")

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
        try: updated=pd.concat([pd.read_csv("sleep_log.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv("sleep_log.csv",index=False); st.success("✅ Sleep log saved!")
    if not sleep_log.empty:
        sleep_log["Date"]=pd.to_datetime(sleep_log["Date"])
        st.line_chart(sleep_log,x="Date",y="Hours"); st.dataframe(sleep_log,use_container_width=True)

elif page == "🍎 Nutrition Tracker":
    st.title("🍎 Daily Nutrition Tracker")
    col1,col2=st.columns(2)
    with col1: mn=st.text_input("Meal/Food"); mc=st.number_input("Calories",min_value=0,step=10)
    with col2: p=st.number_input("Protein (g)",min_value=0,step=1); c=st.number_input("Carbs (g)",min_value=0,step=1); fat=st.number_input("Fats (g)",min_value=0,step=1)
    if st.button("💾 Log Meal",use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Meal":[mn],"Calories":[mc],"Protein_g":[p],"Carbs_g":[c],"Fats_g":[fat]})
        try: updated=pd.concat([pd.read_csv("nutrition_log.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv("nutrition_log.csv",index=False); st.success("✅ Meal logged!")
    if not nutrition_log.empty:
        tm=nutrition_log[nutrition_log["Date"].astype(str)==str(today)]
        if not tm.empty:
            col1,col2,col3,col4=st.columns(4)
            col1.metric("Calories",int(tm["Calories"].sum())); col2.metric("Protein",f"{int(tm['Protein_g'].sum())}g"); col3.metric("Carbs",f"{int(tm['Carbs_g'].sum())}g"); col4.metric("Fats",f"{int(tm['Fats_g'].sum())}g")
            st.progress(min(tm["Calories"].sum()/goals.get("daily_calories_goal",2000),1.0))
        st.dataframe(nutrition_log,use_container_width=True)

elif page == "🍽️ Meal Planner":
    st.title("🍽️ Meal Planner")
    days=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]; meals=["Breakfast","Lunch","Dinner","Snack"]
    plan={day:{meal:"" for meal in meals} for day in days}
    if os.path.exists("meal_plan.json"):
        with open("meal_plan.json") as f: plan=json.load(f)
    sd=st.selectbox("Select Day",days)
    col1,col2=st.columns(2)
    for i,meal in enumerate(meals):
        with (col1 if i%2==0 else col2): plan[sd][meal]=st.text_input(meal,value=plan[sd].get(meal,""))
    if st.button("💾 Save",use_container_width=True):
        with open("meal_plan.json","w") as f: json.dump(plan,f)
        st.success("✅ Saved!")
    st.divider()
    for day in days:
        with st.expander(f"📅 {day}"):
            for meal in meals: st.write(f"**{meal}:** {plan[day].get(meal,'—') or '—'}")
    st.divider()
    if st.button("🤖 Generate AI Meal Plan",use_container_width=True):
        prompt=f"Create a 7-day meal plan. Goal: {profile.get('goal')}. Calories: {goals.get('daily_calories_goal',2000)}/day. Include Breakfast, Lunch, Dinner, Snack each day."
        with st.spinner("Generating..."):
            try: st.markdown(call_gemini(prompt))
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
    st.divider()
    col1,col2,col3,col4=st.columns(4)
    col1.metric("BMR",f"{int(bmr)} kcal"); col2.metric("TDEE",f"{int(tdee)} kcal"); col3.metric("Total Burned",f"{int(tb)} kcal")
    if deficit>0:
        col4.metric("Deficit",f"{int(deficit)} kcal"); st.success(f"You are in a deficit of {int(deficit)} kcal!")
        st.info(f"Estimated fat loss: {round(deficit/7700*1000,1)}g today")
    else:
        col4.metric("Surplus",f"{int(abs(deficit))} kcal"); st.warning(f"You are in a surplus of {int(abs(deficit))} kcal.")

elif page == "🧮 Macro Calculator":
    st.title("🧮 Macro Calculator")
    col1,col2=st.columns(2)
    with col1:
        cw=st.number_input("Weight (kg)",min_value=30.0,value=float(weights.iloc[-1]["Weight"]) if not weights.empty else 70.0,step=0.5)
        ch=st.number_input("Height (cm)",min_value=100,value=int(goals.get("height_cm",165)),step=1)
        ca=st.number_input("Age",min_value=10,max_value=100,value=int(profile.get("age",25)),step=1)
    with col2:
        cg=st.selectbox("Gender",["Male","Female"])
        cal=st.selectbox("Activity",["Sedentary","Lightly active","Moderately active","Very active","Extra active"])
        cgl=st.selectbox("Goal",["Lose Weight","Maintain Weight","Build Muscle"])
    if st.button("🧮 Calculate",use_container_width=True):
        bmr=(10*cw+6.25*ch-5*ca+5) if cg=="Male" else (10*cw+6.25*ch-5*ca-161)
        mult={"Sedentary":1.2,"Lightly active":1.375,"Moderately active":1.55,"Very active":1.725,"Extra active":1.9}
        tdee=bmr*mult[cal]
        kcal=tdee-500 if cgl=="Lose Weight" else (tdee+300 if cgl=="Build Muscle" else tdee)
        pro=cw*2.2; fat=kcal*0.25/9; carbs=(kcal-pro*4-fat*9)/4
        st.divider()
        col1,col2,col3,col4=st.columns(4)
        col1.metric("Calories",f"{int(kcal)} kcal"); col2.metric("Protein",f"{int(pro)}g"); col3.metric("Carbs",f"{int(carbs)}g"); col4.metric("Fats",f"{int(fat)}g")
        st.info(f"BMR: {int(bmr)} | TDEE: {int(tdee)}")

elif page == "🎯 Fitness Goals":
    st.title("🎯 Fitness Goals")
    col1,col2=st.columns(2)
    with col1:
        tw=st.number_input("Target Weight (kg)",min_value=30.0,step=0.5,value=float(goals.get("target_weight",75)))
        h=st.number_input("Height (cm)",min_value=100,step=1,value=int(goals.get("height_cm",165)))
        wg=st.number_input("Weekly Workout Goal",min_value=1,max_value=7,step=1,value=int(goals.get("weekly_workout_goal",5)))
    with col2:
        cg=st.number_input("Daily Calories Goal",min_value=500,step=50,value=int(goals.get("daily_calories_goal",2000)))
        wtr=st.number_input("Daily Water Goal (glasses)",min_value=1,max_value=20,step=1,value=int(goals.get("daily_water_goal",8)))
        slp=st.number_input("Daily Sleep Goal (hours)",min_value=4,max_value=12,step=1,value=int(goals.get("daily_sleep_goal",8)))
    if st.button("💾 Save Goals",use_container_width=True):
        with open("fitness_goals.json","w") as f: json.dump({"target_weight":tw,"height_cm":h,"weekly_workout_goal":wg,"daily_calories_goal":cg,"daily_water_goal":wtr,"daily_sleep_goal":slp},f)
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
        badge("💥","Centurion","Complete 100",tw>=100); badge("🔥","3-Day Streak","3 days",streak>=3); badge("🚀","7-Day Streak","7 days",streak>=7); badge("⚡","30-Day Streak","30 days",streak>=30)
    with col2:
        st.subheader("🔥 Calorie & Cardio")
        badge("🕯️","Calorie Starter","Burn 500 cal",tc>=500); badge("🔥","Calorie Crusher","Burn 5,000",tc>=5000); badge("💪","Calorie Beast","Burn 20,000",tc>=20000); badge("🌟","Calorie Legend","Burn 50,000",tc>=50000)
        badge("🏃","First 5K","Run 5 km",tkm>=5); badge("🏅","10K Club","Run 10 km",tkm>=10); badge("🎽","Half Marathon","Run 21 km",tkm>=21); badge("🏆","Marathon","Run 42 km",tkm>=42)

elif page == "🏅 Personal Records":
    st.title("🏅 Personal Records")
    col1,col2,col3=st.columns(3)
    with col1: pre=st.text_input("Exercise",placeholder="e.g. Bench Press")
    with col2: prw=st.number_input("Weight (kg)",min_value=0.0,step=0.5)
    with col3: prr=st.number_input("Reps",min_value=1,step=1)
    if st.button("💾 Save PR",use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Exercise":[pre],"Weight_kg":[prw],"Reps":[prr]})
        try: updated=pd.concat([pd.read_csv("personal_records.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv("personal_records.csv",index=False); st.success(f"✅ PR: {pre} {prw}kg x {prr}!"); st.balloons()
    if not personal_records.empty:
        st.subheader("🏆 Best PRs")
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
        st.metric("Total Workout Days",len(wdates))
    else: st.info("No workouts yet!")

elif page == "🗓️ Streak Heatmap":
    st.title("🗓️ Activity Streak Heatmap")
    if not workouts.empty:
        workouts["Date"]=pd.to_datetime(workouts["Date"])
        wc=workouts.groupby(workouts["Date"].dt.date).size().reset_index()
        wc.columns=["Date","Count"]; wc["Date"]=pd.to_datetime(wc["Date"])
        end=datetime.date.today(); start=end-datetime.timedelta(weeks=26)
        dr=pd.date_range(start=start,end=end)
        weeks=[dr[i:i+7] for i in range(0,len(dr),7)]
        st.subheader("Last 26 Weeks (green = workout day)")
        cols=st.columns(len(weeks))
        for ci,week in enumerate(weeks):
            with cols[ci]:
                for day in week:
                    dd=day.date()
                    cnt=wc[wc["Date"].dt.date==dd]["Count"].sum()
                    bg="#00FFB3" if cnt>0 else "#1A1D24"
                    st.markdown(f"<div style=\'background:{bg};width:12px;height:12px;margin:1px;border-radius:2px;\'></div>",unsafe_allow_html=True)
        st.metric("Active Days (6 months)",len(wc))
    else: st.info("No workouts yet!")

elif page == "💬 AI Chatbot":
    st.title("💬 AI Fitness Chatbot")
    if "messages" not in st.session_state: st.session_state.messages=[]
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]): st.markdown(msg["content"])
    if prompt:=st.chat_input("Ask me anything about fitness..."):
        st.session_state.messages.append({"role":"user","content":prompt})
        with st.chat_message("user"): st.markdown(prompt)
        ctx=f"User: {profile.get('name')}, {profile.get('age')} yrs, goal: {profile.get('goal')}, level: {profile.get('fitness_level')}."
        if not workouts.empty: ctx+=f" Workouts: {len(workouts)}, streak: {get_streak(workouts)} days."
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                try:
                    resp=call_gemini(f"You are a friendly fitness coach. {ctx} User says: {prompt}. Reply helpfully in 2-4 sentences.")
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
    cq=st.text_area("Specific question (optional):")
    if st.button("🤖 Get Tips",use_container_width=True):
        p=f"Fitness coach. Data: {uc}. Want: {tt}. {('Question: '+cq) if cq else ''} Give 4-6 bullet points."
        with st.spinner("Getting tips..."):
            try: st.success("Your tips:"); st.markdown(call_gemini(p))
            except Exception as e: st.error(f"Error: {e}")

elif page == "⚡ HIIT Generator":
    st.title("⚡ HIIT Generator")
    col1,col2,col3=st.columns(3)
    with col1: hd=st.selectbox("Duration",["10 min","15 min","20 min","30 min"])
    with col2: hl=st.selectbox("Level",["Beginner","Intermediate","Advanced"])
    with col3: he=st.selectbox("Equipment",["No Equipment","Dumbbells","Resistance Bands","Full Gym"])
    if st.button("⚡ Generate HIIT!",use_container_width=True):
        p=f"Create a {hd} HIIT workout for {hl} with {he}. Format: Exercise, duration, rest. Include warm-up and cool-down."
        with st.spinner("Generating..."):
            try: st.success("Your HIIT workout:"); st.markdown(call_gemini(p))
            except Exception as e: st.error(f"Error: {e}")

elif page == "💪 Exercise Library":
    st.title("💪 Exercise Library")
    exs={"Chest":[{"name":"Push-Up","d":"Beginner","e":"None","desc":"Standard push-up, chest/shoulders/triceps."},{"name":"Bench Press","d":"Intermediate","e":"Barbell","desc":"Lower barbell to chest, press back up."},{"name":"Chest Fly","d":"Intermediate","e":"Dumbbells","desc":"Arc motion bringing dumbbells over chest."}],
         "Back":[{"name":"Pull-Up","d":"Intermediate","e":"Bar","desc":"Pull body up until chin clears bar."},{"name":"Deadlift","d":"Advanced","e":"Barbell","desc":"Lift barbell from floor to hips."},{"name":"Bent Over Row","d":"Intermediate","e":"Barbell","desc":"Pull barbell to lower chest."}],
         "Legs":[{"name":"Squat","d":"Beginner","e":"None","desc":"Lower until thighs parallel to floor."},{"name":"Lunges","d":"Beginner","e":"None","desc":"Step forward, lower back knee."},{"name":"Calf Raises","d":"Beginner","e":"None","desc":"Rise on toes, lower back down."}],
         "Shoulders":[{"name":"Overhead Press","d":"Intermediate","e":"Barbell","desc":"Press from shoulder height overhead."},{"name":"Lateral Raise","d":"Beginner","e":"Dumbbells","desc":"Raise to sides until parallel."}],
         "Core":[{"name":"Plank","d":"Beginner","e":"None","desc":"Hold push-up position, engage core."},{"name":"Crunches","d":"Beginner","e":"None","desc":"Curl upper body toward knees."},{"name":"Mountain Climbers","d":"Intermediate","e":"None","desc":"Drive knees to chest rapidly in plank."}],
         "Cardio":[{"name":"Jumping Jacks","d":"Beginner","e":"None","desc":"Jump feet apart, raise arms."},{"name":"Burpees","d":"Advanced","e":"None","desc":"Squat, plank, push-up, jump up."},{"name":"High Knees","d":"Beginner","e":"None","desc":"Run in place, knees up high."}]}
    col1,col2=st.columns(2)
    with col1: mg=st.selectbox("Muscle Group",list(exs.keys()))
    with col2: df2=st.selectbox("Difficulty",["All","Beginner","Intermediate","Advanced"])
    filtered=exs[mg] if df2=="All" else [e for e in exs[mg] if e["d"]==df2]
    for ex in filtered:
        with st.expander(f"💪 {ex['name']} — {ex['d']} | {ex['e']}"): st.write(ex["desc"])

elif page == "🏋️ Split Tracker":
    st.title("🏋️ Workout Split Tracker")
    splits={"Push/Pull/Legs":["Push (Chest/Shoulders/Triceps)","Pull (Back/Biceps)","Legs","Rest"],"Upper/Lower":["Upper Body","Lower Body","Rest"],"Bro Split":["Chest","Back","Shoulders","Arms","Legs","Cardio","Rest"],"Full Body":["Full Body","Rest"]}
    st=st if True else None
    split_type=st.selectbox("Split Type",list(splits.keys()))
    days=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]; options=splits[split_type]
    plan={day:options[0] for day in days}
    if os.path.exists("split_plan.json"):
        with open("split_plan.json") as f: plan=json.load(f)
    col1,col2=st.columns(2)
    for i,day in enumerate(days):
        with (col1 if i%2==0 else col2):
            idx=options.index(plan.get(day,options[0])) if plan.get(day) in options else 0
            plan[day]=st.selectbox(day,options,index=idx,key=f"sp_{day}")
    if st.button("💾 Save Split",use_container_width=True):
        with open("split_plan.json","w") as f: json.dump(plan,f)
        st.success("✅ Split saved!")
    st.divider()
    for day,wp in plan.items(): st.write(f"**{day}:** {'🛌 '+wp if 'Rest' in wp else '💪 '+wp}")

elif page == "🧘 Recovery Tracker":
    st.title("🧘 Recovery Tracker")
    muscles=["Chest","Back","Shoulders","Biceps","Triceps","Quads","Hamstrings","Calves","Core","Glutes"]
    soreness={}
    col1,col2=st.columns(2)
    for i,m in enumerate(muscles):
        with (col1 if i%2==0 else col2): soreness[m]=st.slider(m,1,5,1)
    rs=st.slider("Overall Recovery (1-10)",1,10,7); rn=st.text_area("Notes",placeholder="How are you feeling?")
    if st.button("💾 Save Recovery",use_container_width=True):
        row={"Date":today,"Recovery_Score":rs,"Notes":rn}; row.update(soreness)
        nd=pd.DataFrame([row])
        try: updated=pd.concat([pd.read_csv("recovery_log.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv("recovery_log.csv",index=False); st.success("✅ Recovery logged!")
    st.divider()
    st.subheader("Today Soreness")
    for m,score in soreness.items():
        color="🟢" if score<=2 else ("🟡" if score<=3 else "🔴")
        st.write(f"{color} **{m}:** {'▓'*score}{'░'*(5-score)} ({score}/5)")
    if not recovery_log.empty:
        recovery_log["Date"]=pd.to_datetime(recovery_log["Date"])
        st.line_chart(recovery_log,x="Date",y="Recovery_Score")

elif page == "📝 Workout Notes":
    st.title("📝 Workout Notes")
    nd=st.date_input("Date",value=today); nt=st.text_input("Title",placeholder="e.g. Leg Day PR!")
    nc=st.text_area("Notes",height=150); nm=st.select_slider("Mood",options=["Terrible","Bad","Okay","Good","Amazing"],value="Good"); ne=st.slider("Energy (1-10)",1,10,7)
    if st.button("💾 Save Note",use_container_width=True):
        ndf=pd.DataFrame({"Date":[nd],"Title":[nt],"Notes":[nc],"Mood":[nm],"Energy":[ne]})
        try: updated=pd.concat([pd.read_csv("workout_notes.csv"),ndf],ignore_index=True)
        except: updated=ndf
        updated.to_csv("workout_notes.csv",index=False); st.success("✅ Note saved!")
    st.divider()
    try:
        nts=pd.read_csv("workout_notes.csv")
        for _,row in nts.sort_values("Date",ascending=False).head(10).iterrows():
            with st.expander(f"📝 {row['Date']} — {row.get('Title','Note')}"): st.write(row.get("Notes","")); st.write(f"Mood: {row.get('Mood','—')} | Energy: {row.get('Energy','—')}/10")
    except: st.info("No notes yet.")

elif page == "🔢 1RM Calculator":
    st.title("🔢 One Rep Max Calculator")
    col1,col2=st.columns(2)
    with col1: ln=st.text_input("Exercise",placeholder="e.g. Bench Press"); lw=st.number_input("Weight (kg)",min_value=1.0,step=0.5,value=60.0)
    with col2: lr=st.number_input("Reps",min_value=1,max_value=30,step=1,value=8); fm=st.selectbox("Formula",["Epley","Brzycki","Lander","Average"])
    if st.button("🔢 Calculate 1RM",use_container_width=True):
        ep=lw*(1+lr/30); br=lw*(36/(37-lr)); la=(100*lw)/(101.3-2.67123*lr)
        orm=ep if fm=="Epley" else (br if fm=="Brzycki" else (la if fm=="Lander" else (ep+br+la)/3))
        st.metric(f"Estimated 1RM ({ln})",f"{round(orm,1)} kg")
        pcts=[100,95,90,85,80,75,70,65,60]; reps=[1,2,3,4,6,8,10,12,15]
        df_pct=pd.DataFrame({"% of 1RM":pcts,"Weight (kg)":[round(orm*p/100,1) for p in pcts],"Target Reps":reps})
        st.dataframe(df_pct,use_container_width=True)

elif page == "💉 Body Fat Calculator":
    st.title("💉 Body Fat Calculator")
    method=st.selectbox("Method",["Navy Method","BMI Method"])
    if method=="Navy Method":
        gender=st.selectbox("Gender",["Male","Female"]); hbf=st.number_input("Height (cm)",min_value=100,value=int(goals.get("height_cm",165)))
        wbf=st.number_input("Waist (cm)",min_value=40.0,step=0.5,value=80.0); nbf=st.number_input("Neck (cm)",min_value=20.0,step=0.5,value=38.0)
        hip=0
        if gender=="Female": hip=st.number_input("Hip (cm)",min_value=50.0,step=0.5,value=95.0)
        if st.button("💉 Calculate",use_container_width=True):
            bf=495/(1.0324-0.19077*math.log10(wbf-nbf)+0.15456*math.log10(hbf))-450 if gender=="Male" else 495/(1.29579-0.35004*math.log10(wbf+hip-nbf)+0.22100*math.log10(hbf))-450
            st.metric("Body Fat",f"{round(bf,1)}%")
            wv=float(weights.iloc[-1]["Weight"]) if not weights.empty else 70
            col1,col2=st.columns(2); col1.metric("Lean Mass",f"{round(wv*(1-bf/100),1)} kg"); col2.metric("Fat Mass",f"{round(wv*(bf/100),1)} kg")
            cats_m=[(6,"Essential"),(14,"Athletic"),(18,"Fitness"),(25,"Average"),(100,"Obese")]
            cats_f=[(14,"Essential"),(21,"Athletic"),(25,"Fitness"),(32,"Average"),(100,"Obese")]
            cats=cats_m if gender=="Male" else cats_f
            cat=next(c for t,c in cats if bf<t)
            st.info(f"Category: **{cat}**")
    else:
        if not weights.empty:
            wv=float(weights.iloc[-1]["Weight"]); hv=goals.get("height_cm",165); av=int(profile.get("age",25)); gv=profile.get("gender","Male")
            bmi=wv/(hv/100)**2
            bf=1.20*bmi+0.23*av-16.2 if gv=="Male" else 1.20*bmi+0.23*av-5.4
            st.metric("BMI",round(bmi,1)); st.metric("Body Fat",f"{round(bf,1)}%")
        else: st.warning("Log your weight first!")

elif page == "📸 Progress Photos":
    st.title("📸 Progress Photos")
    pd_dir="progress_photos"; os.makedirs(pd_dir,exist_ok=True)
    col1,col2=st.columns(2)
    with col1: phd=st.date_input("Date",value=today)
    with col2: phl=st.selectbox("Label",["Front","Back","Side Left","Side Right"])
    upl=st.file_uploader("Upload Photo",type=["jpg","jpeg","png"])
    if upl and st.button("💾 Save Photo",use_container_width=True):
        with open(f"{pd_dir}/{phd}_{phl.replace(' ','_')}.jpg","wb") as f: f.write(upl.read())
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
    plan={day:"" for day in days}
    if os.path.exists("workout_plan.json"):
        with open("workout_plan.json") as f: plan=json.load(f)
    col1,col2=st.columns(2)
    for i,day in enumerate(days):
        with (col1 if i%2==0 else col2): plan[day]=st.text_input(day,value=plan.get(day,""),placeholder="e.g. Chest & Triceps")
    if st.button("💾 Save",use_container_width=True):
        with open("workout_plan.json","w") as f: json.dump(plan,f)
        st.success("✅ Saved!")
    st.divider()
    for day,wp in plan.items(): st.write(f"**{day}:** {'💪 '+wp if wp else '🛌 Rest Day'}")
    if st.button("🤖 Generate AI Plan",use_container_width=True):
        with st.spinner("Generating..."):
            try: st.markdown(call_gemini(f"7-day plan for {profile.get('fitness_level','Beginner')}, goal: {profile.get('goal')}. One line per day."))
            except Exception as e: st.error(f"Error: {e}")

elif page == "⏱️ Workout Timer":
    st.title("⏱️ Workout Timer")
    col1,col2,col3=st.columns(3)
    with col1: mins=st.number_input("Minutes",min_value=0,max_value=120,value=0,step=1)
    with col2: secs=st.number_input("Seconds",min_value=0,max_value=59,value=30,step=5)
    with col3: tt=st.selectbox("Type",["Countdown","Rest Timer","HIIT"])
    st.markdown(f"<div style=\'text-align:center;padding:30px;background:#1A1D24;border-radius:15px;\'><h1 style=\'font-size:80px;color:#00FFB3;\'>{int(mins):02d}:{int(secs):02d}</h1><p style=\'color:#888;\'>{tt} Timer</p></div>",unsafe_allow_html=True)
    st.info("Use your phone timer for real countdown.")
    col1,col2,col3,col4=st.columns(4); col1.metric("Rest","30 sec"); col2.metric("Set","45 sec"); col3.metric("HIIT Work","20 sec"); col4.metric("HIIT Rest","10 sec")

elif page == "📊 Body Measurements":
    st.title("📊 Body Measurements")
    col1,col2,col3=st.columns(3)
    with col1: chest=st.number_input("Chest (cm)",min_value=0.0,step=0.5); waist=st.number_input("Waist (cm)",min_value=0.0,step=0.5); hips=st.number_input("Hips (cm)",min_value=0.0,step=0.5)
    with col2: la=st.number_input("Left Arm (cm)",min_value=0.0,step=0.5); ra=st.number_input("Right Arm (cm)",min_value=0.0,step=0.5); neck=st.number_input("Neck (cm)",min_value=0.0,step=0.5)
    with col3: lt=st.number_input("Left Thigh (cm)",min_value=0.0,step=0.5); rt=st.number_input("Right Thigh (cm)",min_value=0.0,step=0.5); calves=st.number_input("Calves (cm)",min_value=0.0,step=0.5)
    if st.button("💾 Save",use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Chest":[chest],"Waist":[waist],"Hips":[hips],"Left_Arm":[la],"Right_Arm":[ra],"Neck":[neck],"Left_Thigh":[lt],"Right_Thigh":[rt],"Calves":[calves]})
        try: updated=pd.concat([pd.read_csv("measurements_log.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv("measurements_log.csv",index=False); st.success("✅ Saved!")
    if not measurements_log.empty:
        st.dataframe(measurements_log,use_container_width=True)
        m=st.selectbox("Chart",["Chest","Waist","Hips","Left_Arm","Right_Arm"])
        measurements_log["Date"]=pd.to_datetime(measurements_log["Date"]); st.line_chart(measurements_log,x="Date",y=m)

elif page == "💊 Supplement Tracker":
    st.title("💊 Supplement Tracker")
    col1,col2,col3=st.columns(3)
    with col1: sn=st.text_input("Supplement",placeholder="e.g. Whey Protein")
    with col2: sd=st.text_input("Dosage",placeholder="e.g. 30g")
    with col3: st2=st.selectbox("When",["Morning","Pre-Workout","Post-Workout","Evening","With Meal"])
    if st.button("💾 Log",use_container_width=True):
        nd=pd.DataFrame({"Date":[today],"Supplement":[sn],"Dosage":[sd],"Timing":[st2]})
        try: updated=pd.concat([pd.read_csv("supplements_log.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv("supplements_log.csv",index=False); st.success("✅ Logged!")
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
        try: updated=pd.concat([pd.read_csv("cardio_log.csv"),nd],ignore_index=True)
        except: updated=nd
        updated.to_csv("cardio_log.csv",index=False); st.success(f"✅ {ct} saved! {spd} km/h")
    if not cardio_log.empty:
        col1,col2,col3=st.columns(3)
        col1.metric("Total Distance",f"{round(cardio_log['Distance_km'].sum(),1)} km"); col2.metric("Sessions",len(cardio_log)); col3.metric("Calories",int(cardio_log["Calories"].sum()))
        st.dataframe(cardio_log,use_container_width=True)

elif page == "📈 Leaderboard":
    st.title("📈 Personal Leaderboard")
    if not workouts.empty:
        workouts["Date"]=pd.to_datetime(workouts["Date"]); workouts["Week"]=workouts["Date"].dt.strftime("%Y-W%V")
        weekly=workouts.groupby("Week").agg(Workouts=("Exercise","count"),Calories=("CaloriesBurned","sum"),Duration=("Duration","sum")).reset_index()
        col1,col2,col3=st.columns(3)
        medals=["🥇","🥈","🥉","4️⃣","5️⃣"]
        with col1:
            st.subheader("🔥 Most Calories")
            for i,row in weekly.sort_values("Calories",ascending=False).head(5).reset_index(drop=True).iterrows(): st.write(f"{medals[i]} {row['Week']}: **{int(row['Calories'])} kcal**")
        with col2:
            st.subheader("🏋️ Most Workouts")
            for i,row in weekly.sort_values("Workouts",ascending=False).head(5).reset_index(drop=True).iterrows(): st.write(f"{medals[i]} {row['Week']}: **{int(row['Workouts'])}**")
        with col3:
            st.subheader("⏱️ Most Duration")
            for i,row in weekly.sort_values("Duration",ascending=False).head(5).reset_index(drop=True).iterrows(): st.write(f"{medals[i]} {row['Week']}: **{int(row['Duration'])} min**")
        st.bar_chart(weekly.set_index("Week")["Calories"])
    else: st.info("Log workouts to see leaderboard!")

elif page == "📤 Export Data":
    st.title("📤 Export Data")
    col1,col2=st.columns(2)
    with col1:
        for label,df,fname in [("🏋️ Workouts",workouts,"workouts.csv"),("⚖️ Weight",weights,"weight_log.csv"),("💤 Sleep",sleep_log,"sleep_log.csv")]:
            st.subheader(label)
            if not df.empty: download_csv(df,fname); st.dataframe(df.tail(3),use_container_width=True)
            else: st.info("No data.")
    with col2:
        for label,df,fname in [("🍎 Nutrition",nutrition_log,"nutrition_log.csv"),("🏃 Cardio",cardio_log,"cardio_log.csv"),("📊 Measurements",measurements_log,"measurements_log.csv")]:
            st.subheader(label)
            if not df.empty: download_csv(df,fname); st.dataframe(df.tail(3),use_container_width=True)
            else: st.info("No data.")

elif page == "👤 User Profile":
    st.title("👤 User Profile")
    col1,col2=st.columns(2)
    with col1:
        name=st.text_input("Name",value=profile.get("name",""))
        age=st.number_input("Age",min_value=10,max_value=100,value=int(profile.get("age",25)))
        gender=st.selectbox("Gender",["Male","Female"],index=0 if profile.get("gender","Male")=="Male" else 1)
    with col2:
        fl=st.selectbox("Fitness Level",["Beginner","Intermediate","Advanced","Athlete"],index=["Beginner","Intermediate","Advanced","Athlete"].index(profile.get("fitness_level","Beginner")))
        goal=st.selectbox("Goal",["Get Fit","Lose Weight","Build Muscle","Improve Endurance","Stay Healthy"],index=["Get Fit","Lose Weight","Build Muscle","Improve Endurance","Stay Healthy"].index(profile.get("goal","Get Fit")))
    if st.button("💾 Save Profile",use_container_width=True):
        with open("profile.json","w") as f: json.dump({"name":name,"age":age,"gender":gender,"fitness_level":fl,"goal":goal},f)
        st.success("✅ Profile saved! Restart to see name.")
    st.divider()
    col1,col2,col3,col4,col5=st.columns(5)
    col1.metric("Workouts",len(workouts)); col2.metric("Cardio",len(cardio_log)); col3.metric("Meals",len(nutrition_log)); col4.metric("Sleep",len(sleep_log)); col5.metric("Streak",f"{get_streak(workouts)} days")
'''

with open(r'C:\Users\sonus\fitness-tracker\app.py', 'w', encoding='utf-8') as f:
    f.write(code)

print("Done! Ultimate FitTrack Pro Level 4 written!")
