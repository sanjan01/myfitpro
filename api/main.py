"""MyFitPro mobile API.

A thin FastAPI layer over the same Python modules the Streamlit web app uses
(Digital Twin, prediction, recommendations, Groot, coach, body composition,
form check) and the same PostgreSQL database. The Android/iOS app talks only to
this API; the API is the only thing that holds the database URL and Gemini key.

Run locally:  uvicorn api.main:app --reload   (from the repo root)
Env vars:     DATABASE_URL, GEMINI_API_KEY, JWT_SECRET
"""

import base64
import contextlib
import datetime
import json
import os
import re
import sys
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gemini_fallback  # noqa: F401,E402  (retries busy Gemini calls on a backup model)

import bcrypt  # noqa: E402
import jwt  # noqa: E402
import pandas as pd  # noqa: E402
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import body_composition as bc  # noqa: E402
import coach_chat as coachai  # noqa: E402
import digital_twin as dt  # noqa: E402
import form_analysis as fm  # noqa: E402
import groot  # noqa: E402
import prediction as fcast  # noqa: E402
import recommendations as reco  # noqa: E402

from api import db  # noqa: E402

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
TOKEN_DAYS = 30
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LOG_TABLES = {   # kind -> (table, columns returned)
    "workouts": ("workouts", ["date", "exercise", "duration", "calories"]),
    "weights": ("weights", ["date", "weight"]),
    "sleep": ("sleep", ["date", "hours", "quality"]),
    "water": ("water", ["date", "glasses"]),
    "nutrition": ("nutrition", ["date", "meal", "calories", "protein_g", "carbs_g", "fats_g"]),
}
GOAL_LIMITS = {"target_weight": (30, 250), "height_cm": (100, 230), "weekly_workout_goal": (1, 7),
               "daily_calories_goal": (800, 6000), "daily_water_goal": (1, 30), "daily_sleep_goal": (3, 12)}

@contextlib.asynccontextmanager
async def lifespan(_app):
    if os.environ.get("DATABASE_URL"):
        db.init_schema()
    yield


app = FastAPI(title="MyFitPro API", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def today():
    return datetime.datetime.now(IST).date()


def gemini_key():
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise HTTPException(503, "AI is not configured on the server.")
    return key


def jwt_secret():
    s = os.environ.get("JWT_SECRET")
    if not s or len(s) < 16:
        raise HTTPException(503, "Server is missing JWT_SECRET.")
    return s


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

def make_token(uid):
    exp = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=TOKEN_DAYS)
    return jwt.encode({"sub": str(uid), "exp": exp}, jwt_secret(), algorithm="HS256")


class User(BaseModel):
    id: int
    name: str
    email: str


def current_user(authorization: Optional[str] = Header(None)) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Please sign in.")
    try:
        uid = int(jwt.decode(authorization[7:], jwt_secret(), algorithms=["HS256"])["sub"])
    except Exception:
        raise HTTPException(401, "Your session has expired. Please sign in again.")
    with db.connect() as conn, conn.cursor() as c:
        c.execute("SELECT id, name, email FROM users WHERE id = %s", (uid,))
        row = c.fetchone()
    if not row:
        raise HTTPException(401, "Account not found.")
    return User(id=row[0], name=row[1], email=row[2])


class SignupIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str
    password: str = Field(min_length=6, max_length=128)
    security_answer: str = Field(min_length=1, max_length=80)
    agree_terms: bool


class LoginIn(BaseModel):
    email: str
    password: str


class ResetIn(BaseModel):
    email: str
    security_answer: str
    new_password: str = Field(min_length=6, max_length=128)


def _email(e):
    e = (e or "").strip()
    if not EMAIL_RE.match(e):
        raise HTTPException(422, "Please enter a valid email address.")
    return e


def _session(row):
    return {"token": make_token(row[0]), "user": {"id": row[0], "name": row[1], "email": row[2]}}


@app.post("/auth/signup")
def signup(body: SignupIn):
    if not body.agree_terms:
        raise HTTPException(422, "Please agree to the Privacy Policy and Terms of Service.")
    email = _email(body.email)
    hashed = bcrypt.hashpw(body.password.encode(), bcrypt.gensalt()).decode()
    with db.connect() as conn, conn.cursor() as c:
        c.execute("SELECT 1 FROM users WHERE lower(email) = lower(%s)", (email,))
        if c.fetchone():
            raise HTTPException(409, "That email is already registered. Please sign in.")
        c.execute("INSERT INTO users (name, email, password, security_answer) VALUES (%s, %s, %s, %s) "
                  "RETURNING id, name, email", (body.name.strip(), email, hashed, body.security_answer.strip()))
        row = c.fetchone()
        conn.commit()
    return _session(row)


@app.post("/auth/login")
def login(body: LoginIn):
    with db.connect() as conn, conn.cursor() as c:
        c.execute("SELECT id, name, email, password FROM users WHERE email = %s", (body.email.strip(),))
        row = c.fetchone()
        ok = False
        if row:
            try:
                ok = bcrypt.checkpw(body.password.encode(), row[3].encode())
            except (ValueError, TypeError):
                ok = False
        if not ok:
            raise HTTPException(401, "Invalid email or password.")
        try:
            c.execute("UPDATE users SET last_login = now() WHERE id = %s", (row[0],))
            conn.commit()
        except Exception:
            conn.rollback()
    return _session(row)


@app.post("/auth/reset")
def reset_password(body: ResetIn):
    with db.connect() as conn, conn.cursor() as c:
        c.execute("SELECT security_answer FROM users WHERE email = %s", (body.email.strip(),))
        row = c.fetchone()
        if not row or not row[0] or row[0].strip().lower() != body.security_answer.strip().lower():
            raise HTTPException(400, "Email or security answer doesn't match.")
        c.execute("UPDATE users SET password = %s WHERE email = %s",
                  (bcrypt.hashpw(body.new_password.encode(), bcrypt.gensalt()).decode(), body.email.strip()))
        conn.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Shared state builder: everything the dashboard, Groot and the coach use
# ---------------------------------------------------------------------------

def _num(v, nd=1):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f:   # NaN
        return None
    return round(f, nd)


def streak_days(workouts, ref):
    if workouts is None or workouts.empty:
        return 0
    dates = sorted(set(pd.to_datetime(workouts["Date"], errors="coerce").dropna().dt.date), reverse=True)
    if not dates or dates[0] < ref - datetime.timedelta(days=1):
        return 0
    s = 1
    for a, b in zip(dates, dates[1:]):
        if (a - b).days == 1:
            s += 1
        else:
            break
    return s


class State:
    """The user's logs and everything computed from them, for one request."""

    def __init__(self, conn, user: User, save_snapshot=False):
        self.conn, self.user, self.today = conn, user, today()
        self.data = db.load_user_data(conn, user.id)
        self.goals, self.profile = db.get_settings(conn, user.id)
        self.profile.setdefault("name", user.name)
        d = self.data
        try:
            self.twin = dt.compute_physiq_score(d["workouts"], d["weights"], d["sleep_log"], d["nutrition_log"],
                                                d["recovery_log"], self.goals, self.profile)
            if save_snapshot and self.twin.get("physiq_score") is not None:
                with conn.cursor() as c:
                    dt.save_twin_snapshot(conn, c, user.id, self.twin, date=str(self.today))
        except Exception:
            conn.rollback()
            self.twin = None
        try:
            self.twin_hist = dt.get_twin_history(conn, user.id)
        except Exception:
            conn.rollback()
            self.twin_hist = None
        self.facts = groot.build_facts(self.today, self.goals, d["workouts"], d["weights"], d["sleep_log"],
                                       d["nutrition_log"], d["water_log"], self.twin, self.twin_hist)
        try:
            self.weight_fc = fcast.forecast(d["weights"], "Date", "Weight", 56, today=self.today)
        except Exception:
            self.weight_fc = {"ok": False, "reason": "Couldn't compute a forecast."}
        self.eta = None
        if self.weight_fc.get("ok") and self.goals.get("target_weight"):
            try:
                self.eta = fcast.eta_to_target(self.weight_fc, self.goals["target_weight"], today=self.today)
            except Exception:
                self.eta = None
        self._recs = None

    @property
    def recs(self):
        if self._recs is None:
            d = self.data
            try:
                sore = reco.latest_soreness(self.conn, self.user.id, self.today)
                recs = reco.recommend(self.today, self.profile, self.goals, d["workouts"], d["weights"],
                                      d["sleep_log"], d["nutrition_log"], d["recovery_log"], d["water_log"],
                                      sore, limit=5)
                answered = reco.responses_for_day(self.conn, self.user.id, self.today)
                self._recs = [dict(r, response=answered.get(r["id"])) for r in recs
                              if answered.get(r["id"]) not in ("not_for_me", "done")]
            except Exception:
                self.conn.rollback()
                self._recs = []
        return self._recs

    def run_tool(self, name, args):
        with self.conn.cursor() as c:
            return groot.run_tool(name, args, conn=self.conn, cursor=c, uid=self.user.id, today=self.today,
                                  facts=self.facts, goals=self.goals, weights=self.data["weights"], recs=self.recs,
                                  forecast_fn=fcast.forecast, eta_fn=fcast.eta_to_target)


def eta_json(eta):
    if not eta:
        return None
    out = {"status": eta.get("status"), "days": eta.get("days")}
    if eta.get("date"):
        out["date"] = str(eta["date"])
    return out


def forecast_summary(fc):
    if not fc or not fc.get("ok"):
        return {"ok": False, "reason": (fc or {}).get("reason")}
    e = fc["end"]
    return {"ok": True, "end": {"date": str(pd.Timestamp(e["Date"]).date()), "mean": _num(e["Mean"]),
                                "low": _num(e["Low"]), "high": _num(e["High"])},
            "trend_today": _num(fc["trend_today"]), "slope_per_week": _num(fc["slope_per_week"], 2),
            "n": fc["n"], "stale_days": fc["stale_days"]}


def action_json(a):
    return {"ok": bool(a.get("ok")), "tool": a.get("tool"), "summary": a.get("summary") or "",
            "undo": a.get("undo"), "page": a.get("page"), "error": a.get("error")}


# ---------------------------------------------------------------------------
# Profile, goals, dashboard
# ---------------------------------------------------------------------------

@app.get("/health")
def health():
    return {"ok": True, "time": datetime.datetime.now(IST).isoformat()}


@app.get("/me")
def me(user: User = Depends(current_user)):
    with db.connect() as conn:
        goals, profile = db.get_settings(conn, user.id)
    return {"user": user.model_dump(), "goals": goals, "profile": profile}


class GoalsIn(BaseModel):
    target_weight: Optional[float] = None
    height_cm: Optional[float] = None
    weekly_workout_goal: Optional[int] = None
    daily_calories_goal: Optional[int] = None
    daily_water_goal: Optional[int] = None
    daily_sleep_goal: Optional[float] = None


class ProfileIn(BaseModel):
    age: Optional[int] = Field(None, ge=10, le=100)
    gender: Optional[str] = Field(None, pattern="^(Male|Female|Other)$")
    fitness_level: Optional[str] = Field(None, pattern="^(Beginner|Intermediate|Advanced)$")
    goal: Optional[str] = Field(None, max_length=40)


@app.put("/me/goals")
def update_goals(body: GoalsIn, user: User = Depends(current_user)):
    new = {k: v for k, v in body.model_dump().items() if v is not None}
    for k, v in new.items():
        lo, hi = GOAL_LIMITS[k]
        if not lo <= v <= hi:
            raise HTTPException(422, f"{k.replace('_', ' ')} must be between {lo} and {hi}.")
    with db.connect() as conn:
        goals, _ = db.get_settings(conn, user.id)
        goals.update(new)
        db.save_settings(conn, user.id, goals=goals)
    return {"goals": goals}


@app.put("/me/profile")
def update_profile(body: ProfileIn, user: User = Depends(current_user)):
    with db.connect() as conn:
        _, profile = db.get_settings(conn, user.id)
        profile.update({k: v for k, v in body.model_dump().items() if v is not None})
        profile.pop("name", None)
        db.save_settings(conn, user.id, profile=profile)
    return {"profile": profile}


@app.get("/dashboard")
def dashboard(user: User = Depends(current_user)):
    with db.connect() as conn:
        s = State(conn, user, save_snapshot=True)
        recs = s.recs
        tw = s.twin or {}
        f = s.facts
        return {
            "user": user.model_dump(),
            "date": str(s.today),
            "physiq": {
                "score": _num(tw.get("physiq_score")),
                "sub_scores": {k: _num(v) for k, v in (tw.get("sub_scores") or {}).items()},
                "notes": tw.get("notes") or {},
                "completeness": tw.get("data_completeness"),
                "change_7d": f.get("physiq_change_7d"),
            },
            "today": {k: f.get(k) for k in (
                "water_glasses_today", "water_goal_glasses", "calories_today", "calorie_goal", "protein_g_today",
                "workouts_this_week", "weekly_workout_goal", "trained_today", "workouts_today", "last_sleep_hours",
                "last_sleep_date", "sleep_goal_hours", "latest_weight_kg", "latest_weight_date", "target_weight_kg")},
            "streak": streak_days(s.data["workouts"], s.today),
            "recommendations": recs,
            "forecast": dict(forecast_summary(s.weight_fc), eta=eta_json(s.eta)),
            "briefing": groot.daily_briefing(user.name, f, recs[0] if recs else None, s.eta),
        }


@app.get("/forecast")
def forecast(metric: str = "weight", weeks: int = 8, user: User = Depends(current_user)):
    if metric not in ("weight", "physiq"):
        raise HTTPException(422, "metric must be weight or physiq")
    weeks = max(1, min(weeks, 12))
    with db.connect() as conn:
        s = State(conn, user)
        if metric == "weight":
            fc = fcast.forecast(s.data["weights"], "Date", "Weight", weeks * 7, today=s.today)
        else:
            hist = s.twin_hist if s.twin_hist is not None else pd.DataFrame(columns=["Date", "PhysiqScore"])
            fc = fcast.forecast(hist, "Date", "PhysiqScore", weeks * 7, today=s.today, clamp=(0, 100), min_points=5)
        out = forecast_summary(fc)
        if fc.get("ok"):
            out["history"] = [{"date": str(r.Date.date()), "value": _num(r.Value)} for r in fc["history"].itertuples()]
            out["forecast"] = [{"date": str(r.Date.date()), "mean": _num(r.Mean), "low": _num(r.Low),
                                "high": _num(r.High)} for r in fc["forecast"].itertuples()]
            bt = fc.get("backtest")
            if bt:
                out["backtest"] = {"trend_mae": _num(bt[0], 2), "naive_mae": _num(bt[1], 2), "n": bt[2]}
            if metric == "weight":
                target = s.goals.get("target_weight")
                out["target"] = target
                out["eta"] = eta_json(fcast.eta_to_target(fc, target, today=s.today)) if target else None
        return out


# ---------------------------------------------------------------------------
# Recommendations
# ---------------------------------------------------------------------------

class FeedbackIn(BaseModel):
    response: str = Field(pattern="^(done|helpful|not_for_me)$")


@app.get("/recommendations")
def recommendations(user: User = Depends(current_user)):
    with db.connect() as conn:
        return {"date": str(today()), "recommendations": State(conn, user).recs}


@app.post("/recommendations/{rec_id}/feedback")
def rec_feedback(rec_id: str, body: FeedbackIn, user: User = Depends(current_user)):
    with db.connect() as conn:
        s = State(conn, user)
        rec = next((r for r in s.recs if r["id"] == rec_id), None)
        if rec is None:
            raise HTTPException(404, "That recommendation isn't active today.")
        with conn.cursor() as c:
            reco.save_feedback(conn, c, user.id, s.today, rec, body.response)
    return {"ok": True}


# ---------------------------------------------------------------------------
# Logging (validated by the same code Groot uses) and history
# ---------------------------------------------------------------------------

class LogIn(BaseModel):
    kind: str = Field(pattern="^(workout|weight|water|sleep|meal)$")
    values: dict
    days_ago: int = Field(0, ge=0, le=7)


@app.post("/log")
def log_entry(body: LogIn, user: User = Depends(current_user)):
    args = dict(body.values, days_ago=body.days_ago)
    with db.connect() as conn:
        res = State(conn, user).run_tool(f"log_{body.kind}", args)
    if not res.get("ok"):
        raise HTTPException(422, res.get("error") or res.get("summary") or "Couldn't save that.")
    return action_json(res)


class UndoIn(BaseModel):
    table: str
    id: int


@app.post("/log/undo")
def undo_entry(body: UndoIn, user: User = Depends(current_user)):
    with db.connect() as conn, conn.cursor() as c:
        ok = groot.undo(conn, c, user.id, body.model_dump())
    if not ok:
        raise HTTPException(404, "Nothing to undo.")
    return {"ok": True}


@app.get("/logs/{kind}")
def list_logs(kind: str, limit: int = 30, user: User = Depends(current_user)):
    if kind not in LOG_TABLES:
        raise HTTPException(404, "Unknown log type.")
    table, cols = LOG_TABLES[kind]
    limit = max(1, min(limit, 200))
    with db.connect() as conn, conn.cursor() as c:
        c.execute(f"SELECT id, {', '.join(cols)} FROM {table} WHERE user_id = %s ORDER BY date DESC, id DESC LIMIT %s",
                  (user.id, limit))
        rows = c.fetchall()
    return {"items": [dict(zip(["id"] + cols, r)) for r in rows]}


@app.delete("/logs/{kind}/{entry_id}")
def delete_log(kind: str, entry_id: int, user: User = Depends(current_user)):
    if kind not in LOG_TABLES:
        raise HTTPException(404, "Unknown log type.")
    with db.connect() as conn, conn.cursor() as c:
        c.execute(f"DELETE FROM {LOG_TABLES[kind][0]} WHERE id = %s AND user_id = %s", (entry_id, user.id))
        n = c.rowcount
        conn.commit()
    if n != 1:
        raise HTTPException(404, "Entry not found.")
    return {"ok": True}


# ---------------------------------------------------------------------------
# Groot
# ---------------------------------------------------------------------------

class ChatMsg(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    text: str = Field("", max_length=4000)


class GrootIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    history: List[ChatMsg] = []
    lang: str = "en-IN"
    last_actions: List[dict] = []      # the previous reply's actions, for "undo that"


def _groot_turn(user: User, text, history, lang, last_actions):
    key = gemini_key()
    with db.connect() as conn:
        s = State(conn, user)

        def execute(name, args):
            if name == "undo_last":
                done = [a for a in reversed(last_actions or []) if a.get("ok") and a.get("undo")]
                with conn.cursor() as c:
                    removed = [a for a in done[:1] if groot.undo(conn, c, user.id, a["undo"])]
                if removed:
                    return {"ok": True, "tool": name, "summary": f"Removed: {removed[0]['summary']}",
                            "data": {"removed": removed[0]["summary"]}, "undo": None, "page": None}
                return {"ok": False, "tool": name, "summary": "Nothing to undo",
                        "data": {"error": "There is nothing recent to undo."}, "undo": None, "page": None}
            return s.run_tool(name, args)

        system = groot.system_instruction(user.name, str(s.today), s.facts) + groot.language_note(lang)
        try:
            said, acts = groot.respond(text, [m.model_dump() for m in history], system, key, execute)
        except groot.QuotaError as e:
            said, acts = str(e), []
        except Exception as e:
            print(f"[groot] {type(e).__name__}: {e}", file=sys.stderr)
            said, acts = "Ugh, my connection dropped for a second. Say that again?", []
    return {"heard": text, "reply": said, "actions": [action_json(a) for a in acts]}


@app.post("/groot")
def groot_text(body: GrootIn, user: User = Depends(current_user)):
    return _groot_turn(user, body.text.strip(), body.history, body.lang, body.last_actions)


MAX_AUDIO = 8 * 1024 * 1024
AUDIO_TYPES = {".aac": "audio/aac", ".m4a": "audio/mp4", ".mp4": "audio/mp4", ".mp3": "audio/mpeg",
               ".wav": "audio/wav", ".webm": "audio/webm", ".ogg": "audio/ogg", ".3gp": "audio/3gpp"}


def audio_mime(filename, content_type):
    """The phone may send no type or a generic one; fall back to the file extension."""
    if content_type and content_type.startswith("audio/"):
        return content_type
    ext = Path(filename or "").suffix.lower()
    return AUDIO_TYPES.get(ext, "audio/mp4")


@app.post("/groot/voice")
async def groot_voice(audio: UploadFile = File(...), history: str = Form("[]"), lang: str = Form("en-IN"),
                      last_actions: str = Form("[]"), user: User = Depends(current_user)):
    data = await audio.read()
    if not data:
        raise HTTPException(422, "No audio received.")
    if len(data) > MAX_AUDIO:
        raise HTTPException(413, "That recording is too long.")
    try:
        text = groot.transcribe(data, audio_mime(audio.filename, audio.content_type), gemini_key())
    except Exception as e:
        print(f"[groot.transcribe] {type(e).__name__}: {e}", file=sys.stderr)
        raise HTTPException(502, "Couldn't hear that clearly. Try again?")
    if not text:
        return {"heard": "", "reply": "I didn't catch that. Could you say it again?", "actions": []}
    try:
        hist = [ChatMsg(**m) for m in json.loads(history)][-groot.HISTORY_TURNS:]
        acts = json.loads(last_actions)
    except Exception:
        hist, acts = [], []
    return _groot_turn(user, text, hist, lang, acts)


@app.get("/groot/briefing")
def groot_briefing(user: User = Depends(current_user)):
    with db.connect() as conn:
        s = State(conn, user)
        recs = s.recs
        return {"text": groot.daily_briefing(user.name, s.facts, recs[0] if recs else None, s.eta)}


# ---------------------------------------------------------------------------
# AI coach chat
# ---------------------------------------------------------------------------

class CoachIn(BaseModel):
    text: str = Field("", max_length=4000)
    history: List[ChatMsg] = []
    images: List[str] = []             # base64 JPEG/PNG, at most 3


@app.post("/coach")
def coach(body: CoachIn, user: User = Depends(current_user)):
    if not body.text.strip() and not body.images:
        raise HTTPException(422, "Type a message or attach a photo.")
    if len(body.images) > 3:
        raise HTTPException(422, "At most 3 photos per message.")
    images = []
    for b in body.images:
        try:
            raw = base64.b64decode(b, validate=True)
        except Exception:
            raise HTTPException(422, "A photo couldn't be read.")
        if len(raw) > 6 * 1024 * 1024:
            raise HTTPException(413, "A photo is too large (max 6 MB).")
        images.append((raw, "image/png" if raw[:4] == b"\x89PNG" else "image/jpeg"))
    key = gemini_key()
    with db.connect() as conn:
        s = State(conn, user)
        try:
            forms = fm.get_form_history(conn, user.id)
        except Exception:
            conn.rollback()
            forms = None
        ctx = coachai.build_user_context(s.profile, s.goals, s.data["workouts"], s.data["weights"],
                                         streak_days(s.data["workouts"], s.today), s.twin, s.weight_fc, None, forms,
                                         today=s.today)
    hist = [{"role": m.role, "text": m.text} for m in body.history]
    try:
        reply = coachai.chat_reply(coachai.history_to_contents(hist),
                                   coachai.new_turn_parts(body.text.strip() or None, images),
                                   coachai.system_instruction(user.name, ctx, str(s.today)), key)
    except coachai.QuotaError as e:
        raise HTTPException(429, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        print(f"[coach] {type(e).__name__}: {e}", file=sys.stderr)
        raise HTTPException(502, "Couldn't reach your coach. Try again in a moment.")
    return {"reply": reply, "context": ctx}


# ---------------------------------------------------------------------------
# Physique and form analysis (photos)
# ---------------------------------------------------------------------------

MAX_PHOTO = 8 * 1024 * 1024


async def _read_photo(f: UploadFile):
    data = await f.read()
    if not data:
        raise HTTPException(422, "No photo received.")
    if len(data) > MAX_PHOTO:
        raise HTTPException(413, "That photo is too large (max 8 MB).")
    return data


@app.post("/analyze/physique")
async def analyze_physique(photo: UploadFile = File(...), user: User = Depends(current_user)):
    data = await _read_photo(photo)
    try:
        score, bodyfat, build, text = bc.analyze_photo(data, photo.filename or "photo.jpg", gemini_key())
    except Exception as e:
        print(f"[physique] {type(e).__name__}: {e}", file=sys.stderr)
        raise HTTPException(502, "Couldn't analyse that photo. Try again in a moment.")
    with db.connect() as conn, conn.cursor() as c:
        bc.save_analysis(conn, c, user.id, str(today()), photo.filename or "mobile photo", "photo", score, bodyfat,
                         build, text)
    return {"score": score, "bodyfat_range": bodyfat, "build": build, "analysis": text}


@app.post("/analyze/form")
async def analyze_form(photo: UploadFile = File(...), exercise: str = Form(..., min_length=2, max_length=60),
                       user: User = Depends(current_user)):
    data = await _read_photo(photo)
    try:
        rating, feedback = fm.analyze_form_photo(data, photo.filename or "photo.jpg", exercise, gemini_key())
    except Exception as e:
        print(f"[form] {type(e).__name__}: {e}", file=sys.stderr)
        raise HTTPException(502, "Couldn't check that photo. Try again in a moment.")
    with db.connect() as conn, conn.cursor() as c:
        fm.save_form_check(conn, c, user.id, str(today()), exercise, "photo", rating, feedback)
    return {"rating": rating, "feedback": feedback}


@app.get("/analyze/history")
def analysis_history(user: User = Depends(current_user)):
    with db.connect() as conn, conn.cursor() as c:
        c.execute("SELECT date, score, bodyfat_range, build_note, analysis FROM body_composition_logs "
                  "WHERE user_id = %s ORDER BY id DESC LIMIT 10", (user.id,))
        body = [dict(zip(["date", "score", "bodyfat_range", "build", "analysis"], r)) for r in c.fetchall()]
        c.execute("SELECT date, exercise_name, rating, feedback FROM exercise_form_logs "
                  "WHERE user_id = %s ORDER BY id DESC LIMIT 10", (user.id,))
        form = [dict(zip(["date", "exercise", "rating", "feedback"], r)) for r in c.fetchall()]
    return {"physique": body, "form": form}
