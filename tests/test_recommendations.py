import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import sys
import unittest

import pandas as pd

import recommendations as rc

TODAY = pd.Timestamp("2026-10-02")  # a Friday; week starts Mon 28 Sep


def d(days_ago):
    return (TODAY - pd.Timedelta(days=days_ago)).strftime("%Y-%m-%d")


def workouts(*rows):
    return pd.DataFrame([{"Date": d(a), "Exercise": e, "Duration": 45, "CaloriesBurned": 300} for a, e in rows],
                        columns=["Date", "Exercise", "Duration", "CaloriesBurned"])


def ids(recs):
    return [r["id"] for r in recs]


class MuscleMapping(unittest.TestCase):
    def test_common_exercises(self):
        cases = {"Bench Press": ["Chest"], "Push-Up": ["Chest"], "Pull-Up": ["Back"], "Bent Over Row": ["Back"],
                 "Deadlift": ["Back", "Legs"], "Squat": ["Legs"], "Bulgarian Split Squat": ["Legs"],
                 "Overhead Press": ["Shoulders"], "Bicep Curl": ["Arms"], "Tricep Pushdown": ["Arms"],
                 "Plank": ["Core"], "Hip Thrust": ["Legs"], "Lateral Raise": ["Shoulders"], "Lat Pulldown": ["Back"]}
        for ex, groups in cases.items():
            self.assertEqual(rc.muscle_groups(ex), groups, ex)

    def test_unknown_and_empty(self):
        self.assertEqual(rc.muscle_groups("Morning walk"), [])
        self.assertEqual(rc.muscle_groups(None), [])

    def test_recovery_scaling(self):
        self.assertEqual(rc.recovery_score_out_of_100(7), 70)
        self.assertEqual(rc.recovery_score_out_of_100(10), 100)
        self.assertEqual(rc.recovery_score_out_of_100(65), 65)


class Training(unittest.TestCase):
    def test_new_user_gets_onboarding_recs(self):
        recs = rc.recommend(TODAY)
        self.assertIn("log_weight", ids(recs))
        train = [r for r in recs if r["id"].startswith("train_")][0]
        self.assertIn("haven't logged a workout yet", train["why"])
        self.assertNotIn("60 days", train["why"])

    def test_suggests_least_recently_trained_group(self):
        w = workouts((1, "Bench Press"), (2, "Pull-Up"), (3, "Overhead Press"), (4, "Bicep Curl"),
                     (6, "Plank"), (9, "Squat"))
        recs = rc.recommend(TODAY, {"fitness_level": "Intermediate"}, {"weekly_workout_goal": 5}, workouts=w)
        train = [r for r in recs if r["id"].startswith("train_")][0]
        self.assertEqual(train["id"], "train_legs")
        self.assertIn("9 days ago", train["why"])
        self.assertEqual(train["detail"], rc.EXERCISES["Legs"]["Intermediate"])
        self.assertEqual(train["priority"], 85)

    def test_never_trained_group_first(self):
        w = workouts((1, "Bench Press"), (2, "Squat"))
        train = [r for r in rc.recommend(TODAY, goals={"weekly_workout_goal": 5}, workouts=w)
                 if r["id"].startswith("train_")][0]
        self.assertEqual(train["id"], "train_back")
        self.assertIn("not in your last 60 days", train["why"])

    def test_sore_group_is_skipped(self):
        w = workouts((1, "Bench Press"), (2, "Pull-Up"), (3, "Overhead Press"), (4, "Bicep Curl"),
                     (6, "Plank"), (9, "Squat"))
        recs = rc.recommend(TODAY, goals={"weekly_workout_goal": 5}, workouts=w,
                            latest_soreness={"Quads": "Very Sore", "Chest": "Mild"})
        train = [r for r in recs if r["id"].startswith("train_")][0]
        self.assertNotEqual(train["id"], "train_legs")
        self.assertIn("Skipping Legs", train["why"])

    def test_low_recovery_means_rest(self):
        rec_log = pd.DataFrame({"Date": [d(0)], "Recovery_Score": [3], "Notes": [""]})
        recs = rc.recommend(TODAY, workouts=workouts((3, "Squat")), recovery_log=rec_log)
        self.assertEqual(recs[0]["id"], "rest_day")
        self.assertIn("recovery 3/10", recs[0]["why"])
        self.assertFalse(any(r["id"].startswith("train_") for r in recs))

    def test_good_recovery_does_not_force_rest(self):
        rec_log = pd.DataFrame({"Date": [d(0)], "Recovery_Score": [8], "Notes": [""]})
        recs = rc.recommend(TODAY, workouts=workouts((3, "Squat")), recovery_log=rec_log)
        self.assertNotIn("rest_day", ids(recs))

    def test_five_day_streak_means_rest(self):
        w = workouts((1, "Bench Press"), (2, "Squat"), (3, "Pull-Up"), (4, "Plank"), (5, "Overhead Press"))
        recs = rc.recommend(TODAY, goals={"weekly_workout_goal": 7}, workouts=w)
        self.assertEqual(recs[0]["id"], "rest_day")
        self.assertIn("5 days in a row", recs[0]["why"])

    def test_weekly_goal_met(self):
        w = workouts((1, "Bench Press"), (2, "Squat"), (3, "Pull-Up"))  # Thu, Wed, Tue
        recs = rc.recommend(TODAY, goals={"weekly_workout_goal": 3}, workouts=w)
        self.assertIn("goal_met", ids(recs))
        self.assertFalse(any(r["id"].startswith("train_") for r in recs))

    def test_already_trained_today_no_push(self):
        recs = rc.recommend(TODAY, workouts=workouts((0, "Squat")))
        self.assertFalse(any(r["category"] == "Training" for r in recs))

    def test_beginner_exercises_by_default(self):
        train = [r for r in rc.recommend(TODAY, workouts=workouts((2, "Squat"))) if r["id"].startswith("train_")][0]
        self.assertEqual(train["detail"], rc.EXERCISES[train["title"].split()[1]]["Beginner"])


class NutritionSleepWater(unittest.TestCase):
    def nutrition(self, cal, protein, days=4):
        return pd.DataFrame([{"Date": d(i), "Meal": "x", "Calories": cal, "Protein_g": protein,
                              "Carbs_g": 0, "Fats_g": 0} for i in range(days)])

    def weights(self, kg=80):
        return pd.DataFrame({"Date": [d(1)], "Weight": [kg]})

    def test_protein_gap(self):
        recs = rc.recommend(TODAY, weights=self.weights(80), nutrition_log=self.nutrition(2000, 70))
        p = [r for r in recs if r["id"] == "protein"][0]
        self.assertIn("about 58 g", p["title"])       # target 128 g
        self.assertIn("averaged 70 g/day", p["why"])
        self.assertEqual(p["priority"], 75)

    def test_enough_protein_no_rec(self):
        recs = rc.recommend(TODAY, weights=self.weights(80), nutrition_log=self.nutrition(2000, 120))
        self.assertNotIn("protein", ids(recs))

    def test_protein_needs_weight(self):
        recs = rc.recommend(TODAY, nutrition_log=self.nutrition(2000, 40))
        self.assertNotIn("protein", ids(recs))

    def test_calories_over_and_under(self):
        over = rc.recommend(TODAY, goals={"daily_calories_goal": 2000}, nutrition_log=self.nutrition(2600, 150))
        self.assertIn("high", [r for r in over if r["id"] == "calories"][0]["title"])
        under = rc.recommend(TODAY, goals={"daily_calories_goal": 2000}, nutrition_log=self.nutrition(1400, 150))
        self.assertIn("low", [r for r in under if r["id"] == "calories"][0]["title"])
        ok = rc.recommend(TODAY, goals={"daily_calories_goal": 2000}, nutrition_log=self.nutrition(2100, 150))
        self.assertNotIn("calories", ids(ok))

    def test_single_day_of_food_is_not_enough(self):
        recs = rc.recommend(TODAY, weights=self.weights(), goals={"daily_calories_goal": 2000},
                            nutrition_log=self.nutrition(500, 10, days=1))
        self.assertNotIn("protein", ids(recs))
        self.assertNotIn("calories", ids(recs))

    def test_meals_same_day_are_summed(self):
        n = pd.DataFrame([{"Date": d(i), "Meal": m, "Calories": 700, "Protein_g": 45, "Carbs_g": 0, "Fats_g": 0}
                          for i in range(3) for m in ("b", "l", "d")])  # 2100 kcal, 135 g/day
        recs = rc.recommend(TODAY, weights=self.weights(80), goals={"daily_calories_goal": 2000}, nutrition_log=n)
        self.assertNotIn("protein", ids(recs))
        self.assertNotIn("calories", ids(recs))

    def test_short_sleep(self):
        s = pd.DataFrame({"Date": [d(i) for i in range(4)], "Hours": [6, 6, 6.5, 5.5], "Quality": "ok"})
        sl = [r for r in rc.recommend(TODAY, goals={"daily_sleep_goal": 8}, sleep_log=s) if r["id"] == "sleep"][0]
        self.assertIn("6.0 h", sl["why"])
        self.assertEqual(sl["priority"], 80)
        self.assertIn("120 minutes", sl["action"])

    def test_water_only_for_trackers(self):
        self.assertNotIn("water", ids(rc.recommend(TODAY)))
        wl = pd.DataFrame({"Date": [d(1), d(0)], "Glasses": [8, 3]})
        wr = [r for r in rc.recommend(TODAY, goals={"daily_water_goal": 8}, water_log=wl) if r["id"] == "water"][0]
        self.assertIn("5 more glasses", wr["title"])

    def test_stale_weight(self):
        w = pd.DataFrame({"Date": [d(10)], "Weight": [80]})
        r = [x for x in rc.recommend(TODAY, weights=w) if x["id"] == "log_weight"][0]
        self.assertIn("10 days ago", r["why"])


class Ranking(unittest.TestCase):
    def test_sorted_and_limited(self):
        s = pd.DataFrame({"Date": [d(i) for i in range(4)], "Hours": [5, 5, 5, 5], "Quality": "ok"})
        recs = rc.recommend(TODAY, sleep_log=s, limit=2)
        self.assertEqual(len(recs), 2)
        self.assertGreaterEqual(recs[0]["priority"], recs[1]["priority"])

    def test_deterministic(self):
        w = workouts((2, "Squat"), (4, "Bench Press"))
        self.assertEqual(rc.recommend(TODAY, workouts=w), rc.recommend(TODAY, workouts=w))

    def test_garbage_input_does_not_crash(self):
        rc.recommend(TODAY, profile={"fitness_level": "Elite"}, goals={"weekly_workout_goal": None},
                     workouts=pd.DataFrame({"Date": ["bad", None], "Exercise": [None, 5]}),
                     weights=pd.DataFrame({"Date": ["2026-10-01"], "Weight": ["abc"]}),
                     sleep_log=pd.DataFrame({"Date": [d(1)], "Hours": [None]}),
                     recovery_log=pd.DataFrame({"Date": [d(0)], "Recovery_Score": [None]}),
                     latest_soreness={"Elbows": "Very Sore"})

    def test_every_rec_has_a_why_with_a_number(self):
        import re
        s = pd.DataFrame({"Date": [d(i) for i in range(4)], "Hours": [5, 5, 5, 5], "Quality": "ok"})
        n = pd.DataFrame([{"Date": d(i), "Meal": "x", "Calories": 1200, "Protein_g": 40, "Carbs_g": 0, "Fats_g": 0}
                          for i in range(4)])
        recs = rc.recommend(TODAY, goals={"daily_calories_goal": 2200, "weekly_workout_goal": 5},
                            workouts=workouts((6, "Squat")), weights=pd.DataFrame({"Date": [d(1)], "Weight": [75]}),
                            sleep_log=s, nutrition_log=n, limit=10)
        self.assertGreaterEqual(len(recs), 4)
        for r in recs:
            self.assertRegex(r["why"], r"\d", r["id"])


if __name__ == "__main__":
    unittest.main()
