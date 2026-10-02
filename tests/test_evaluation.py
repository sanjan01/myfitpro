"""Phase 10 — offline evaluation of PhysiqAI.

Runs without Supabase: simulated users whose true weight trend is known are
loaded into an in-memory SQLite database, and evaluation.py is asked to
measure the Progress Prediction model with a walk-forward backtest
(the model only ever sees data from before the day it predicts).

    python -m pytest tests -v          # or: python -m unittest discover tests
"""
import datetime
import os
import sqlite3
import sys
import unittest
import warnings

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import evaluation as ev  # noqa: E402

warnings.filterwarnings("ignore", message=".*SQLAlchemy.*")


def simulated_db(n_users=40, seed=11):
    """40 users, each a linear weight trend + 0.4 kg daily noise, logging every
    2 days for 70 days, plus one user with too little data and some app usage."""
    conn = sqlite3.connect(":memory:")
    c = conn.cursor()
    c.executescript("""
        CREATE TABLE weights (user_id INT, date TEXT, weight REAL);
        CREATE TABLE recommendation_feedback (user_id INT, date TEXT, rec_id TEXT, category TEXT, response TEXT);
        CREATE TABLE ai_coach_log (user_id INT, week_start TEXT, suggested_field TEXT, applied BOOLEAN);
        CREATE TABLE exercise_form_logs (user_id INT, rating TEXT, media_type TEXT);
        CREATE TABLE body_composition_logs (user_id INT, score REAL, media_type TEXT);
        CREATE TABLE digital_twin (user_id INT, date TEXT, physiq_score REAL);
    """)
    rng = np.random.default_rng(seed)
    start = datetime.date(2026, 6, 1)
    for uid in range(1, n_users + 1):
        slope = rng.uniform(-0.8, 0.8) / 7          # -0.8 .. +0.8 kg per week
        for k in range(36):
            day = start + datetime.timedelta(days=2 * k)
            c.execute("INSERT INTO weights VALUES (?,?,?)", (uid, str(day), 80 + slope * 2 * k + rng.normal(0, 0.4)))
    for k in range(3):                               # user with only 3 entries
        c.execute("INSERT INTO weights VALUES (999,?,70)", (str(start + datetime.timedelta(days=k)),))
    c.executemany("INSERT INTO recommendation_feedback VALUES (?,?,?,?,?)", [
        (1, "2026-10-02", "protein", "Nutrition", "done"), (1, "2026-10-02", "sleep", "Recovery", "helpful"),
        (1, "2026-10-02", "train_legs", "Training", "done"), (1, "2026-10-02", "water", "Habits", "not_for_me"),
        (2, "2026-10-02", "protein", "Nutrition", "not_for_me"), (2, "2026-10-02", "sleep", "Recovery", "not_for_me")])
    c.executemany("INSERT INTO ai_coach_log VALUES (?,?,?,?)", [
        (1, "2026-09-21", "weekly_workout_goal", 1), (1, "2026-09-28", "daily_sleep_goal", 0), (2, "2026-09-28", None, 0)])
    c.executemany("INSERT INTO exercise_form_logs VALUES (?,?,?)", [
        (1, "Good Form", "video"), (1, "Minor Issues", "photo"), (2, "Unclear", "photo"), (2, "Good Form", "video")])
    c.executemany("INSERT INTO body_composition_logs VALUES (?,?,?)", [(1, 60, "photo"), (1, None, "photo"), (2, 80, "photo")])
    c.executemany("INSERT INTO digital_twin VALUES (?,?,?)", [
        (1, "2026-09-30", 50), (1, "2026-10-01", 60), (2, "2026-10-01", 70)])
    conn.commit()
    return conn


class PredictionEvaluation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = simulated_db()
        cls.m = ev.prediction_metrics(cls.conn)

    def test_users_with_too_little_data_are_excluded(self):
        self.assertEqual(self.m["users"], 40)
        self.assertGreater(self.m["predictions"], 40 * 25)

    def test_80_percent_range_is_calibrated(self):
        # An honest 80% range should contain the real value about 80% of the time.
        self.assertGreater(self.m["coverage"], 0.74)
        self.assertLess(self.m["coverage"], 0.88)

    def test_model_beats_naive_no_change_guess(self):
        self.assertLess(self.m["mae"], self.m["naive_mae"])
        self.assertGreater(self.m["improvement_pct"], 10)
        print(f"\n  [eval] {self.m['predictions']} walk-forward predictions on 40 simulated users: "
              f"coverage {self.m['coverage']:.1%}, MAE {self.m['mae']:.2f} kg vs naive "
              f"{self.m['naive_mae']:.2f} kg ({self.m['improvement_pct']:.0f}% better)")

    def test_walk_forward_never_peeks_at_the_future(self):
        # A sudden jump on the final day can't be anticipated; if the model had
        # seen the future, its last prediction would sit close to the jump.
        days = pd.date_range("2026-06-01", periods=20, freq="2D")
        pts = ev.walk_forward(pd.DataFrame({"Date": days, "Weight": [80.0] * 19 + [90.0]}))
        self.assertGreater(pts[-1]["err"], 9)
        self.assertFalse(pts[-1]["inside"])

    def test_too_few_entries_gives_no_points(self):
        days = pd.date_range("2026-06-01", periods=5, freq="D")
        self.assertEqual(ev.walk_forward(pd.DataFrame({"Date": days, "Weight": [70.0] * 5})), [])


class FeatureUsageMetrics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = simulated_db(n_users=2)

    def test_recommendation_acceptance(self):
        m = ev.recommendation_metrics(self.conn)
        self.assertEqual((m["rated"], m["accepted"], m["done"]), (6, 3, 2))
        self.assertAlmostEqual(m["acceptance_rate"], 0.5)

    def test_coach_applied_rate(self):
        m = ev.coach_metrics(self.conn)
        self.assertEqual((m["plans"], m["suggestions"], m["applied"]), (3, 2, 1))
        self.assertAlmostEqual(m["applied_rate"], 0.5)

    def test_form_body_physiq(self):
        f = ev.form_metrics(self.conn)
        self.assertEqual((f["checks"], int(f["by_rating"]["Good Form"]), f["videos"]), (4, 2, 2))
        self.assertAlmostEqual(f["unclear_rate"], 0.25)
        b = ev.body_metrics(self.conn)
        self.assertEqual((b["analyses"], b["scored"], b["avg_score"]), (3, 2, 70.0))
        p = ev.physiq_metrics(self.conn)
        self.assertEqual(sorted(p["latest_scores"]), [60.0, 70.0])   # latest per user, not first

    def test_all_metrics_survives_a_missing_table(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE weights (user_id INT, date TEXT, weight REAL)")
        m = ev.all_metrics(conn)
        self.assertEqual(m["prediction"], {"users": 0, "predictions": 0})
        self.assertIn("error", m["form"])                # broken section reported, others still computed


if __name__ == "__main__":
    unittest.main(verbosity=2)
