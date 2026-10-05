"""Groot: tool validation, the function-calling loop (mocked Gemini), undo, facts and briefing.
Runs anywhere — the database and the API are faked."""
import datetime
import os
import sys
import unittest

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import groot as gr  # noqa: E402

TODAY = datetime.date(2026, 10, 5)


class FakeCursor:
    def __init__(self):
        self.calls, self.next_id, self.rowcount, self.fail = [], 100, 0, False

    def execute(self, sql, params=()):
        if self.fail:
            raise RuntimeError("db down")
        self.calls.append((" ".join(sql.split()), params))
        self.rowcount = 1

    def fetchone(self):
        self.next_id += 1
        return (self.next_id,)


class FakeConn:
    def __init__(self):
        self.commits = self.rollbacks = 0

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def run(name, args, **kw):
    cur, conn = kw.pop("cursor", FakeCursor()), kw.pop("conn", FakeConn())
    return gr.run_tool(name, args, conn=conn, cursor=cur, uid=7, today=TODAY, **kw), cur, conn


class Writes(unittest.TestCase):
    def test_workout_with_sets_and_reps_estimates_duration_and_calories(self):
        r, cur, conn = run("log_workout", {"exercise": "Bench Press", "sets": 3, "reps": 10})
        self.assertTrue(r["ok"])
        sql, params = cur.calls[0]
        self.assertIn("INSERT INTO workouts", sql); self.assertIn("RETURNING id", sql)
        self.assertEqual(params, (7, "2026-10-05", "Bench Press", 9, round(9 * 5 + 30 * 0.3)))
        self.assertEqual(r["undo"], {"table": "workouts", "id": 101})
        self.assertEqual(conn.commits, 1)
        self.assertIn("3×10", r["summary"])

    def test_workout_without_duration_or_sets_asks(self):
        r, cur, _ = run("log_workout", {"exercise": "Running"})
        self.assertFalse(r["ok"]); self.assertIn("how many minutes", r["error"])
        self.assertEqual(cur.calls, [])  # nothing written

    def test_workout_stated_calories_and_yesterday(self):
        r, cur, _ = run("log_workout", {"exercise": "Cycling", "duration_min": 40, "calories": 350, "days_ago": 1})
        self.assertEqual(cur.calls[0][1], (7, "2026-10-04", "Cycling", 40, 350))
        self.assertIn("yesterday", r["summary"])

    def test_weight_kg_and_lb(self):
        r, cur, _ = run("log_weight", {"value": 79.25})
        self.assertEqual(cur.calls[0][1], (7, "2026-10-05", 79.2))  # round(79.25,1) banker's -> 79.2
        r, cur, _ = run("log_weight", {"value": 176, "unit": "lb"})
        self.assertEqual(cur.calls[0][1][2], 79.8)

    def test_weight_implausible_rejected(self):
        for v in (7.9, 0, -5, 850, "abc"):
            r, cur, _ = run("log_weight", {"value": v})
            self.assertFalse(r["ok"], v); self.assertEqual(cur.calls, [])

    def test_water_units(self):
        for args, glasses in [({"amount": 2}, 2), ({"amount": 1, "unit": "liters"}, 4),
                              ({"amount": 500, "unit": "ml"}, 2), ({"amount": 1.5, "unit": "liters"}, 6)]:
            r, cur, _ = run("log_water", args)
            self.assertTrue(r["ok"], args); self.assertEqual(cur.calls[0][1][2], glasses, args)

    def test_water_out_of_range(self):
        for args in ({"amount": 30}, {"amount": 50, "unit": "ml"}, {"amount": 2, "unit": "cups"}):
            r, cur, _ = run("log_water", args)
            self.assertFalse(r["ok"], args); self.assertEqual(cur.calls, [])

    def test_sleep(self):
        r, cur, _ = run("log_sleep", {"hours": 6.5})
        self.assertEqual(cur.calls[0][1], (7, "2026-10-05", 6.5, "Good"))
        r, cur, _ = run("log_sleep", {"hours": 7, "quality": "Poor"})
        self.assertEqual(cur.calls[0][1][3], "Poor")
        for bad in ({"hours": 20}, {"hours": 7, "quality": "amazing"}, {}):
            r, cur, _ = run("log_sleep", bad)
            self.assertFalse(r["ok"], bad)

    def test_meal_estimated_and_defaults(self):
        r, cur, _ = run("log_meal", {"meal": "2 masala dosa", "calories": 520, "protein_g": 12, "estimated": True})
        self.assertEqual(cur.calls[0][1], (7, "2026-10-05", "2 masala dosa", 520, 12, 0, 0))
        self.assertIn("estimated", r["summary"])
        r, cur, _ = run("log_meal", {"meal": "apple"})
        self.assertFalse(r["ok"])  # calories required

    def test_days_ago_bounds(self):
        r, _, _ = run("log_weight", {"value": 80, "days_ago": 30})
        self.assertFalse(r["ok"])

    def test_long_text_truncated(self):
        r, cur, _ = run("log_workout", {"exercise": "x" * 200, "duration_min": 10})
        self.assertEqual(len(cur.calls[0][1][2]), 60)

    def test_db_error_rolls_back(self):
        cur = FakeCursor(); cur.fail = True; conn = FakeConn()
        r, _, _ = run("log_weight", {"value": 80}, cursor=cur, conn=conn)
        self.assertFalse(r["ok"]); self.assertEqual(conn.rollbacks, 1)


class ReadsAndNav(unittest.TestCase):
    def test_open_page(self):
        r, _, _ = run("open_page", {"page": "form_check"})
        self.assertEqual(r["page"], "🎥 Form Check")
        r, _, _ = run("open_page", {"page": "settings"})
        self.assertFalse(r["ok"]); self.assertIsNone(r["page"])

    def test_every_page_is_a_real_sidebar_label(self):
        # keep in sync with nav_options in login.py
        src = open(os.path.join(ROOT, "login.py"), encoding="utf-8").read() if os.path.exists(
            os.path.join(ROOT, "login.py")) else None
        if src is None:
            self.skipTest("login.py not next to tests")
        for label in gr.PAGES.values():
            self.assertIn(f'"{label}"', src, label)

    def test_status_and_recs(self):
        r, _, _ = run("get_status", {}, facts={"physiq_score": 72})
        self.assertEqual(r["data"], {"physiq_score": 72})
        recs = [{"title": f"T{i}", "why": "w"} for i in range(6)]
        r, _, _ = run("get_recommendations", {}, recs=recs)
        self.assertEqual(len(r["data"]["recommendations"]), 4)

    def test_forecast(self):
        fc = {"ok": True, "end": {"Date": pd.Timestamp("2026-11-30"), "Mean": 77.3, "Low": 76.8, "High": 77.9},
              "slope_per_week": -0.29, "trend_today": 79.6}
        seen = {}

        def ffn(df, d, v, h):
            seen["h"] = h; return fc

        r, _, _ = run("get_weight_forecast", {"weeks": 8}, goals={"target_weight": 76}, weights=pd.DataFrame(),
                      forecast_fn=ffn, eta_fn=lambda f, t: {"status": "on_track", "date": datetime.date(2026, 12, 29)})
        self.assertEqual(seen["h"], 56)
        self.assertEqual(r["data"]["projected_kg"], 77.3)
        self.assertEqual(r["data"]["target_date"], "2026-12-29")
        r, _, _ = run("get_weight_forecast", {}, weights=pd.DataFrame(), forecast_fn=lambda *a: {"ok": False, "reason": "Log 3 more days"})
        self.assertFalse(r["data"]["available"])


class Undo(unittest.TestCase):
    def test_undo_scoped_and_whitelisted(self):
        cur, conn = FakeCursor(), FakeConn()
        self.assertTrue(gr.undo(conn, cur, 7, {"table": "water", "id": 5}))
        self.assertEqual(cur.calls[0], ("DELETE FROM water WHERE id = %s AND user_id = %s", (5, 7)))
        cur2 = FakeCursor()
        self.assertFalse(gr.undo(conn, cur2, 7, {"table": "users", "id": 1}))
        self.assertFalse(gr.undo(conn, cur2, 7, {"table": "water; DROP TABLE users", "id": 1}))
        self.assertFalse(gr.undo(conn, cur2, 7, None))
        self.assertEqual(cur2.calls, [])


def fc_resp(*calls, text=None):
    parts = [{"functionCall": {"name": n, "args": a}} for n, a in calls]
    if text:
        parts.append({"text": text})
    return {"candidates": [{"content": {"role": "model", "parts": parts}}]}


def text_resp(t, thought=None):
    parts = ([{"text": thought, "thought": True}] if thought else []) + [{"text": t}]
    return {"candidates": [{"content": {"role": "model", "parts": parts}}]}


class Loop(unittest.TestCase):
    def scripted(self, *responses):
        payloads = []
        it = iter(responses)

        def post(payload, key):
            payloads.append(payload); return next(it)
        return post, payloads

    def test_log_then_reply(self):
        post, payloads = self.scripted(
            fc_resp(("log_workout", {"exercise": "Bench Press", "sets": 3, "reps": 10}), ("log_water", {"amount": 2})),
            text_resp("Logged bench press and 2 glasses of water.", thought="thinking..."))
        executed = []

        def ex(name, args):
            executed.append(name)
            return {"ok": True, "tool": name, "summary": name, "data": {"saved": True}, "undo": {"table": "x", "id": 1}, "page": None}
        reply, actions = gr.respond("did 3x10 bench, drank 2 glasses", [], "sys", "k", ex, post=post)
        self.assertEqual(executed, ["log_workout", "log_water"])
        self.assertEqual(reply, "Logged bench press and 2 glasses of water.")  # thought part excluded
        self.assertEqual(len(actions), 2)
        # tools declared, model content echoed back verbatim, function responses returned
        self.assertEqual(payloads[0]["tools"][0]["functionDeclarations"], gr.TOOLS)
        second = payloads[1]["contents"]
        self.assertEqual(second[-2]["role"], "model")
        self.assertIn("functionCall", second[-2]["parts"][0])
        self.assertEqual([p["functionResponse"]["name"] for p in second[-1]["parts"]], ["log_workout", "log_water"])

    def test_plain_answer_no_tools(self):
        post, _ = self.scripted(text_resp("Squats work your legs."))
        reply, actions = gr.respond("what do squats work", [], "s", "k", lambda n, a: None, post=post)
        self.assertEqual((reply, actions), ("Squats work your legs.", []))

    def test_write_cap(self):
        many = [("log_water", {"amount": 1})] * 9
        post, _ = self.scripted(fc_resp(*many), text_resp("ok"))
        calls = []

        def ex(n, a):
            calls.append(n)
            return {"ok": True, "tool": n, "summary": n, "data": {}, "undo": {"table": "water", "id": 1}, "page": None}
        _, actions = gr.respond("x", [], "s", "k", ex, post=post)
        self.assertEqual(len(calls), gr.MAX_ACTIONS_PER_TURN)
        self.assertEqual(sum(not a["ok"] for a in actions), 9 - gr.MAX_ACTIONS_PER_TURN)

    def test_step_limit_and_fallback(self):
        post, _ = self.scripted(*[fc_resp(("log_water", {"amount": 1}))] * gr.MAX_TOOL_STEPS)
        ex = lambda n, a: {"ok": True, "tool": n, "summary": "Water: +1 glass (today)", "data": {}, "undo": {"table": "water", "id": 1}, "page": None}
        reply, actions = gr.respond("x", [], "s", "k", ex, post=post)
        self.assertEqual(len(actions), gr.MAX_TOOL_STEPS)
        self.assertTrue(reply.startswith("Logged: Water: +1 glass"))

    def test_empty_answer_fallback(self):
        post, _ = self.scripted({"candidates": [{"content": {"parts": []}}]})
        reply, _ = gr.respond("x", [], "s", "k", None, post=post)
        self.assertIn("didn't catch", reply)

    def test_history_only_text_and_limited(self):
        hist = [{"role": "user", "text": f"m{i}"} for i in range(20)] + [{"role": "assistant", "text": "a"}, {"role": "user", "text": ""}]
        c = gr.history_to_contents(hist)
        self.assertLessEqual(len(c), gr.HISTORY_TURNS)
        self.assertEqual(c[-1], {"role": "model", "parts": [{"text": "a"}]})

    def test_transcribe(self):
        seen = {}

        def post(p, k):
            seen["p"] = p; return text_resp(" ನಾನು ಎರಡು ಗ್ಲಾಸ್ ನೀರು ಕುಡಿದೆ ")
        t = gr.transcribe(b"RIFF....", "audio/wav", "k", post=post)
        self.assertEqual(t, "ನಾನು ಎರಡು ಗ್ಲಾಸ್ ನೀರು ಕುಡಿದೆ")
        self.assertEqual(seen["p"]["contents"][0]["parts"][0]["inline_data"]["mime_type"], "audio/wav")

    def test_tool_schemas_well_formed(self):
        for t in gr.TOOLS:
            if "parameters" in t:
                self.assertEqual(t["parameters"]["type"], "OBJECT")
                self.assertTrue(t["parameters"]["properties"], t["name"])  # no empty OBJECT schemas
                for req in t["parameters"].get("required", []):
                    self.assertIn(req, t["parameters"]["properties"])


class FactsAndBriefing(unittest.TestCase):
    def setUp(self):
        d = lambda n: str(TODAY - datetime.timedelta(days=n))
        self.workouts = pd.DataFrame({"Date": [d(0), d(1), d(9)], "Exercise": ["a", "b", "c"]})
        self.weights = pd.DataFrame({"Date": [d(10), d(2)], "Weight": [80.0, 79.4]})
        self.water = pd.DataFrame({"Date": [d(0), d(0), d(1)], "Glasses": [2, 3, 8]})
        self.nut = pd.DataFrame({"Date": [d(0), d(0)], "Calories": [500, 700], "Protein_g": [20, 35]})
        self.sleep = pd.DataFrame({"Date": [d(1), d(0)], "Hours": [7.0, 6.5]})
        self.hist = pd.DataFrame({"Date": [d(8), d(1)], "PhysiqScore": [66.0, 71.0]})
        self.twin = {"physiq_score": 72.4, "sub_scores": {"consistency": 88, "body": None}}

    def facts(self):
        return gr.build_facts(TODAY, {"weekly_workout_goal": 4, "target_weight": 76, "daily_water_goal": 8},
                              self.workouts, self.weights, self.sleep, self.nut, self.water, self.twin, self.hist)

    def test_facts(self):
        f = self.facts()
        self.assertEqual(f["physiq_score"], 72); self.assertEqual(f["physiq_change_7d"], 6)
        self.assertEqual(f["sub_scores"], {"consistency": 88})
        self.assertEqual(f["workouts_this_week"], 1)  # 5 Oct is a Monday: yesterday was last week
        self.assertEqual(f["water_glasses_today"], 5)
        self.assertEqual((f["calories_today"], f["protein_g_today"]), (1200, 55))
        self.assertEqual(f["latest_weight_kg"], 79.4); self.assertEqual(f["last_sleep_hours"], 6.5)

    def test_facts_empty_user(self):
        f = gr.build_facts(TODAY, {})
        self.assertEqual(f["water_glasses_today"], 0)
        self.assertNotIn("physiq_score", f)

    def test_briefing(self):
        f = self.facts()
        b = gr.briefing("Sanjan Suresh", f, {"title": "Train Shoulders today"},
                        eta={"status": "on_track", "date": datetime.date(2026, 12, 29)},
                        now=datetime.datetime(2026, 10, 5, 8, 0))
        self.assertTrue(b.startswith("Good morning, Sanjan."))
        for bit in ("Physiq Score is 72, up 6 this week", "Top pick today: Train Shoulders today.",
                    "Water: 5 of 8 glasses", "76 kg around 29 December"):
            self.assertIn(bit, b)

    def test_briefing_new_user(self):
        b = gr.briefing("", gr.build_facts(TODAY, {}), now=datetime.datetime(2026, 10, 5, 21, 0))
        self.assertTrue(b.startswith("Good evening, there."))

    def test_greeting(self):
        g = lambda h: gr.greeting(datetime.datetime(2026, 1, 1, h))
        self.assertEqual((g(6), g(13), g(19), g(2)), ("Good morning", "Good afternoon", "Good evening", "Good evening"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
