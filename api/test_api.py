"""Mobile API tests against a real PostgreSQL. Gemini is replaced by fakes.

    TEST_DATABASE_URL=postgresql://postgres@/myfit_test?host=/tmp/pg&port=5433 pytest api/test_api.py
"""

import datetime
import os

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_DB, reason="set TEST_DATABASE_URL to a throwaway PostgreSQL database")

if TEST_DB:
    os.environ["DATABASE_URL"] = TEST_DB
os.environ.setdefault("JWT_SECRET", "test-secret-that-is-long-enough")
os.environ.setdefault("GEMINI_API_KEY", "fake")

from fastapi.testclient import TestClient  # noqa: E402

from api import db, main  # noqa: E402


@pytest.fixture(scope="module")
def client():
    db.reset_pool()
    with db.connect() as conn, conn.cursor() as c:
        c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        conn.commit()
    db.init_schema()
    with TestClient(main.app) as cl:
        yield cl


def signup(client, email="a@test.com", name="Sanjan Suresh"):
    r = client.post("/auth/signup", json={"name": name, "email": email, "password": "secret123",
                                          "security_answer": "cricket", "agree_terms": True})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_health(client):
    assert client.get("/health").json()["ok"]


def test_auth_flow(client):
    h = signup(client)
    assert client.get("/me", headers=h).json()["user"]["email"] == "a@test.com"
    # duplicate, wrong password, bad token, terms
    assert client.post("/auth/signup", json={"name": "x", "email": "A@test.com", "password": "secret123",
                                             "security_answer": "x", "agree_terms": True}).status_code == 409
    assert client.post("/auth/login", json={"email": "a@test.com", "password": "nope"}).status_code == 401
    assert client.post("/auth/login", json={"email": "a@test.com", "password": "secret123"}).status_code == 200
    assert client.get("/me", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert client.get("/dashboard").status_code == 401
    assert client.post("/auth/signup", json={"name": "x", "email": "b@test.com", "password": "secret123",
                                             "security_answer": "x", "agree_terms": False}).status_code == 422
    # password reset via security answer
    assert client.post("/auth/reset", json={"email": "a@test.com", "security_answer": "football",
                                            "new_password": "newpass1"}).status_code == 400
    assert client.post("/auth/reset", json={"email": "a@test.com", "security_answer": " Cricket ",
                                            "new_password": "newpass1"}).status_code == 200
    assert client.post("/auth/login", json={"email": "a@test.com", "password": "newpass1"}).status_code == 200


def test_web_app_password_hashes_work(client):
    """Accounts created by the Streamlit app (bcrypt) sign in on mobile."""
    import bcrypt
    with db.connect() as conn, conn.cursor() as c:
        c.execute("INSERT INTO users (name, email, password, security_answer) VALUES (%s,%s,%s,%s)",
                  ("Web User", "web@test.com", bcrypt.hashpw(b"webpass1", bcrypt.gensalt()).decode(), "x"))
        conn.commit()
    r = client.post("/auth/login", json={"email": "web@test.com", "password": "webpass1"})
    assert r.status_code == 200 and r.json()["user"]["name"] == "Web User"


def test_goals_and_profile(client):
    h = signup(client, "g@test.com")
    r = client.put("/me/goals", json={"target_weight": 70, "daily_water_goal": 10}, headers=h)
    assert r.status_code == 200 and r.json()["goals"]["target_weight"] == 70
    assert client.put("/me/goals", json={"weekly_workout_goal": 9}, headers=h).status_code == 422
    assert client.put("/me/profile", json={"age": 22, "fitness_level": "Intermediate"}, headers=h).status_code == 200
    me = client.get("/me", headers=h).json()
    assert me["goals"]["daily_water_goal"] == 10 and me["profile"]["age"] == 22
    assert me["goals"]["height_cm"] == 165          # untouched defaults kept


def test_logging_validation_undo_and_history(client):
    h = signup(client, "l@test.com")
    r = client.post("/log", json={"kind": "water", "values": {"amount": 2}}, headers=h)
    assert r.status_code == 200 and r.json()["undo"]["table"] == "water"
    undo = r.json()["undo"]
    assert client.post("/log", json={"kind": "weight", "values": {"value": 8}}, headers=h).status_code == 422
    assert client.post("/log", json={"kind": "sleep", "values": {"hours": 7.5, "quality": "Good"}},
                       headers=h).status_code == 200
    assert client.post("/log", json={"kind": "meal", "values": {"meal": "2 dosa", "calories": 340, "protein_g": 8}},
                       headers=h).status_code == 200
    assert client.post("/log", json={"kind": "workout", "values": {"exercise": "Bench Press", "duration_min": 30}},
                       headers=h).status_code == 200
    assert len(client.get("/logs/water", headers=h).json()["items"]) == 1
    assert client.post("/log/undo", json=undo, headers=h).status_code == 200
    assert client.get("/logs/water", headers=h).json()["items"] == []
    # another user can't undo or delete my rows
    other = signup(client, "o@test.com")
    meal = client.get("/logs/nutrition", headers=h).json()["items"][0]
    assert client.delete(f"/logs/nutrition/{meal['id']}", headers=other).status_code == 404
    assert client.delete(f"/logs/nutrition/{meal['id']}", headers=h).status_code == 200


def _seed_weights(client, h, start=82.0, days=21, step=-0.1):
    today = main.today()
    with db.connect() as conn, conn.cursor() as c:
        uid = client.get("/me", headers=h).json()["user"]["id"]
        for i in range(days):
            d = today - datetime.timedelta(days=days - 1 - i)
            c.execute("INSERT INTO weights (user_id, date, weight) VALUES (%s,%s,%s)", (uid, str(d), start + step * i))
            if i >= days - 5:     # short sleep lately, so the sleep rule has something to say
                c.execute("INSERT INTO sleep (user_id, date, hours, quality) VALUES (%s,%s,%s,%s)",
                          (uid, str(d), 5.0, "Poor"))
            if i % 2 == 0:
                c.execute("INSERT INTO workouts (user_id, date, exercise, duration, calories) VALUES (%s,%s,%s,%s,%s)",
                          (uid, str(d), "Squat", 40, 250))
        conn.commit()
    return uid


def test_dashboard_forecast_and_recommendations(client):
    h = signup(client, "d@test.com")
    empty = client.get("/dashboard", headers=h).json()
    assert empty["physiq"]["score"] is None and empty["forecast"]["ok"] is False
    _seed_weights(client, h)
    d = client.get("/dashboard", headers=h).json()
    assert d["physiq"]["score"] is not None and 0 <= d["physiq"]["score"] <= 100
    assert d["forecast"]["ok"] and d["forecast"]["slope_per_week"] < 0
    assert d["forecast"]["end"]["low"] <= d["forecast"]["end"]["mean"] <= d["forecast"]["end"]["high"]
    assert isinstance(d["briefing"], str) and "Sanjan" in d["briefing"]
    assert d["streak"] >= 1
    fc = client.get("/forecast?metric=weight&weeks=4", headers=h).json()
    assert fc["ok"] and len(fc["history"]) == 21 and len(fc["forecast"]) >= 28 and fc["eta"]["status"]
    assert client.get("/forecast?metric=height", headers=h).status_code == 422
    recs = client.get("/recommendations", headers=h).json()["recommendations"]
    assert recs and all(r["why"] for r in recs)
    rid = recs[0]["id"]
    assert client.post(f"/recommendations/{rid}/feedback", json={"response": "done"}, headers=h).status_code == 200
    assert rid not in [r["id"] for r in client.get("/recommendations", headers=h).json()["recommendations"]]
    assert client.post("/recommendations/nope/feedback", json={"response": "done"}, headers=h).status_code == 404


def test_groot_logs_through_validated_tools_and_undo(client, monkeypatch):
    h = signup(client, "groot@test.com")
    calls = []

    def fake_post(payload, api_key, timeout=60, attempts=3):
        calls.append(payload)
        last = payload["contents"][-1]
        if any("functionResponse" in p for p in last["parts"]):
            return {"candidates": [{"content": {"parts": [{"text": "Logged two glasses, nice."}]}}]}
        text = last["parts"][0]["text"]
        if "undo" in text:
            return {"candidates": [{"content": {"parts": [{"functionCall": {"name": "undo_last", "args": {}}}]}}]}
        return {"candidates": [{"content": {"parts": [
            {"functionCall": {"name": "log_water", "args": {"amount": 2}}}]}}]}

    monkeypatch.setattr(main.groot, "_http_post", fake_post)
    r = client.post("/groot", json={"text": "I drank 2 glasses of water"}, headers=h).json()
    assert r["reply"] == "Logged two glasses, nice." and r["actions"][0]["ok"]
    assert len(client.get("/logs/water", headers=h).json()["items"]) == 1
    r2 = client.post("/groot", json={"text": "undo that", "last_actions": r["actions"],
                                     "history": [{"role": "user", "text": "I drank 2 glasses of water"},
                                                 {"role": "assistant", "text": r["reply"]}]}, headers=h).json()
    assert r2["actions"][0]["ok"] and client.get("/logs/water", headers=h).json()["items"] == []
    # Kannada choice reaches the system prompt
    client.post("/groot", json={"text": "hi", "lang": "kn-IN"}, headers=h)
    assert "Kannada" in calls[-2]["systemInstruction"]["parts"][0]["text"]


def test_groot_voice(client, monkeypatch):
    h = signup(client, "voice@test.com")
    monkeypatch.setattr(main.groot, "transcribe", lambda data, mime, key: "how am I doing")
    monkeypatch.setattr(main.groot, "_http_post", lambda payload, key, **kw: {
        "candidates": [{"content": {"parts": [{"text": "You're doing great."}]}}]})
    r = client.post("/groot/voice", files={"audio": ("v.m4a", b"fakeaudio", "audio/mp4")}, data={"lang": "en-IN"},
                    headers=h)
    assert r.status_code == 200 and r.json()["heard"] == "how am I doing"
    assert client.post("/groot/voice", files={"audio": ("v.m4a", b"", "audio/mp4")}, headers=h).status_code == 422
    assert main.audio_mime("rec.aac", "application/octet-stream") == "audio/aac"
    assert main.audio_mime("rec.m4a", None) == "audio/mp4"
    assert main.audio_mime("x", "audio/webm") == "audio/webm"


def test_coach_and_analysis(client, monkeypatch):
    h = signup(client, "coach@test.com")
    seen = {}

    def fake_chat(history, parts, system, key, **kw):
        seen["parts"], seen["system"] = parts, system
        return "Eat more protein."

    monkeypatch.setattr(main.coachai, "chat_reply", fake_chat)
    import base64
    img = base64.b64encode(b"\xff\xd8\xff" + b"0" * 100).decode()
    r = client.post("/coach", json={"text": "what should I eat?", "images": [img]}, headers=h)
    assert r.status_code == 200 and r.json()["reply"] == "Eat more protein."
    assert seen["parts"][1]["inline_data"]["mime_type"] == "image/jpeg"
    assert client.post("/coach", json={"text": ""}, headers=h).status_code == 422
    assert client.post("/coach", json={"text": "x", "images": [img] * 4}, headers=h).status_code == 422

    monkeypatch.setattr(main.bc, "analyze_photo", lambda b, n, k: (72, "15-18%", "Athletic", "Good shoulders."))
    monkeypatch.setattr(main.fm, "analyze_form_photo", lambda b, n, ex, k: ("Minor Issues", "Keep your back straight."))
    r = client.post("/analyze/physique", files={"photo": ("p.jpg", b"\xff\xd8\xffdata", "image/jpeg")}, headers=h)
    assert r.status_code == 200 and r.json()["score"] == 72
    r = client.post("/analyze/form", files={"photo": ("p.jpg", b"\xff\xd8\xffdata", "image/jpeg")},
                    data={"exercise": "Squat"}, headers=h)
    assert r.status_code == 200 and r.json()["rating"] == "Minor Issues"
    hist = client.get("/analyze/history", headers=h).json()
    assert hist["physique"][0]["score"] == 72 and hist["form"][0]["exercise"] == "Squat"
