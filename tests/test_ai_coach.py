import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import datetime
import json
import sys
import types
import unittest
from unittest.mock import patch, MagicMock

import pandas as pd

import ai_coach as ac


def make_history():
    today = datetime.date.today()
    this_start = ac._week_start(today)
    last_start = this_start - datetime.timedelta(days=7)
    rows = [
        {"Date": last_start, "PhysiqScore": 50, "Consistency": 40, "Body": 60, "Recovery": 70, "Nutrition": 55},
        {"Date": last_start + datetime.timedelta(days=2), "PhysiqScore": 52, "Consistency": 42, "Body": 61, "Recovery": 71, "Nutrition": 56},
        {"Date": this_start, "PhysiqScore": 48, "Consistency": 30, "Body": 62, "Recovery": 65, "Nutrition": 58},
        {"Date": this_start + datetime.timedelta(days=1), "PhysiqScore": 47, "Consistency": 28, "Body": 63, "Recovery": 64, "Nutrition": 59},
    ]
    df = pd.DataFrame(rows)
    df["Date"] = pd.to_datetime(df["Date"])
    return df


class TestTrendDeltas(unittest.TestCase):
    def test_computes_deltas_when_two_full_weeks(self):
        history = make_history()
        deltas = ac.compute_trend_deltas(history)
        # consistency: this week avg (30+28)/2=29, last week avg (40+42)/2=41 -> delta -12
        self.assertEqual(deltas["consistency"], -12.0)
        self.assertGreater(deltas["body"], 0)

    def test_empty_history_returns_all_none(self):
        deltas = ac.compute_trend_deltas(pd.DataFrame())
        self.assertTrue(all(v is None for v in deltas.values()))

    def test_none_history(self):
        deltas = ac.compute_trend_deltas(None)
        self.assertTrue(all(v is None for v in deltas.values()))


class TestFocusArea(unittest.TestCase):
    def test_picks_lowest_score(self):
        sub_scores = {"consistency": 29, "body": 63, "recovery": 64, "nutrition": 59}
        deltas = {"consistency": -12, "body": 2, "recovery": -1, "nutrition": 3}
        key, label = ac.pick_focus_area(sub_scores, deltas)
        self.assertEqual(key, "consistency")
        self.assertEqual(label, "Workout Consistency")

    def test_no_data_returns_none(self):
        key, label = ac.pick_focus_area({"consistency": None, "body": None, "recovery": None, "nutrition": None}, {})
        self.assertIsNone(key)
        self.assertIsNone(label)

    def test_tie_break_by_negative_trend(self):
        sub_scores = {"consistency": 50, "body": 50, "recovery": 80, "nutrition": 80}
        deltas = {"consistency": -5, "body": 3}
        key, _ = ac.pick_focus_area(sub_scores, deltas)
        self.assertEqual(key, "consistency")


class TestGoalSuggestion(unittest.TestCase):
    def test_suggests_lowering_workout_goal_when_struggling(self):
        sub_scores = {"consistency": 35}
        goals = {"weekly_workout_goal": 5}
        s = ac.suggest_goal_adjustment("consistency", sub_scores, goals, pd.DataFrame())
        self.assertIsNotNone(s)
        self.assertEqual(s["field"], "weekly_workout_goal")
        self.assertEqual(s["suggested"], 4)

    def test_suggests_raising_workout_goal_when_crushing_it(self):
        sub_scores = {"consistency": 98}
        goals = {"weekly_workout_goal": 4}
        s = ac.suggest_goal_adjustment("consistency", sub_scores, goals, pd.DataFrame())
        self.assertEqual(s["suggested"], 5)

    def test_no_suggestion_when_goal_already_low(self):
        sub_scores = {"consistency": 20}
        goals = {"weekly_workout_goal": 2}
        s = ac.suggest_goal_adjustment("consistency", sub_scores, goals, pd.DataFrame())
        self.assertIsNone(s)

    def test_no_suggestion_for_body_focus(self):
        s = ac.suggest_goal_adjustment("body", {"body": 30}, {}, pd.DataFrame())
        self.assertIsNone(s)


class TestGeminiRetry(unittest.TestCase):
    @patch("time.sleep", return_value=None)
    @patch("urllib.request.urlopen")
    def test_retries_on_503_then_succeeds(self, mock_urlopen, mock_sleep):
        import urllib.error

        good_response = MagicMock()
        good_response.read.return_value = json.dumps(
            {"candidates": [{"content": {"parts": [{"text": "Plan text"}]}}]}
        ).encode()
        good_response.__enter__ = lambda s: good_response
        good_response.__exit__ = lambda s, *a: False

        err = urllib.error.HTTPError("url", 503, "Service Unavailable", {}, None)
        mock_urlopen.side_effect = [err, good_response]

        text = ac._call_gemini_text("prompt", "fake-key")
        self.assertEqual(text, "Plan text")
        self.assertEqual(mock_urlopen.call_count, 2)

    @patch("time.sleep", return_value=None)
    @patch("urllib.request.urlopen")
    def test_raises_after_exhausting_retries(self, mock_urlopen, mock_sleep):
        import urllib.error
        err = urllib.error.HTTPError("url", 503, "Service Unavailable", {}, None)
        mock_urlopen.side_effect = [err, err, err, err]
        with self.assertRaises(urllib.error.HTTPError):
            ac._call_gemini_text("prompt", "fake-key")


class TestGenerateWeeklyPlan(unittest.TestCase):
    def test_insufficient_data_when_no_physiq_score(self):
        result = ac.generate_weekly_plan(
            {"physiq_score": None, "sub_scores": {}, "notes": {}}, pd.DataFrame(), {}, {}, 0, "key"
        )
        self.assertTrue(result["insufficient_data"])
        self.assertIsNone(result["plan_text"])

    @patch("ai_coach._call_gemini_text", return_value="Great plan!")
    def test_builds_plan_with_focus_and_calls_gemini(self, mock_call):
        twin_result = {
            "physiq_score": 55.0,
            "sub_scores": {"consistency": 30, "body": 60, "recovery": 70, "nutrition": 65},
            "notes": {"consistency": "You logged 2/5 days."},
        }
        history = make_history()
        goals = {"weekly_workout_goal": 5}
        profile = {"goal": "Lose Fat", "fitness_level": "Intermediate"}
        result = ac.generate_weekly_plan(twin_result, history, goals, profile, 3, "fake-key")
        self.assertFalse(result["insufficient_data"])
        self.assertEqual(result["focus_key"], "consistency")
        self.assertEqual(result["plan_text"], "Great plan!")
        mock_call.assert_called_once()
        prompt_arg = mock_call.call_args[0][0]
        self.assertIn("Workout Consistency", prompt_arg)
        self.assertIn("55.0", prompt_arg)


if __name__ == "__main__":
    unittest.main()
