import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import datetime
import sys
import unittest

import numpy as np
import pandas as pd

import prediction as pr

TODAY = pd.Timestamp("2026-10-01")


def weight_log(days=60, start=82.0, per_week=-0.5, noise=0.4, every=2, seed=0, end=TODAY):
    rng = np.random.default_rng(seed)
    dates = pd.date_range(end - pd.Timedelta(days=days), end, freq=f"{every}D")
    t = (dates - dates[0]).days.to_numpy()
    w = start + per_week / 7 * t + rng.normal(0, noise, len(t))
    return pd.DataFrame({"Date": dates.strftime("%Y-%m-%d"), "Weight": w})


class TTable(unittest.TestCase):
    def test_table_matches_scipy_exactly_or_conservatively(self):
        try:
            from scipy import stats
        except ImportError:
            self.skipTest("scipy not installed (only needed for this check)")
        for df in range(1, 200):
            exact = stats.t.ppf(0.90, df)
            mine = pr.t80(df)
            self.assertGreaterEqual(mine + 1e-3, exact, f"df={df} too narrow")   # never narrower
            self.assertLess(mine - exact, 0.02, f"df={df} too loose")             # barely wider
        for df in [1, 2, 3, 5, 10, 20, 30, 60, 120]:
            self.assertAlmostEqual(pr.t80(df), stats.t.ppf(0.90, df), places=3)


class Forecast(unittest.TestCase):
    def test_recovers_true_slope(self):
        fc = pr.forecast(weight_log(per_week=-0.5, noise=0.3), "Date", "Weight", 56, today=TODAY)
        self.assertTrue(fc["ok"])
        self.assertAlmostEqual(fc["slope_per_week"], -0.5, delta=0.08)

    def test_band_contains_mean_and_widens_with_distance(self):
        fc = pr.forecast(weight_log(), "Date", "Weight", 84, today=TODAY)
        f = fc["forecast"]
        self.assertTrue((f["Low"] <= f["Mean"]).all() and (f["Mean"] <= f["High"]).all())
        widths = (f["High"] - f["Low"]).to_numpy()
        self.assertTrue(np.all(np.diff(widths) >= -1e-9))   # never narrows going forward
        self.assertGreater(widths[-1], widths[0])

    def test_80_percent_interval_has_about_80_percent_coverage(self):
        # Monte Carlo: true process is linear + noise; check how often the real
        # future value at the horizon lands inside the predicted band.
        rng = np.random.default_rng(42)
        hits, sims = 0, 2000
        for i in range(sims):
            pw = rng.uniform(-1, 1)
            df = weight_log(days=40, per_week=pw, noise=0.5, every=2, seed=10_000 + i)
            fc = pr.forecast(df, "Date", "Weight", 28, today=TODAY)
            day0 = TODAY - pd.Timedelta(days=40)
            horizon_t = (fc["end"]["Date"] - day0).days
            truth = 82.0 + pw / 7 * horizon_t + rng.normal(0, 0.5)
            hits += fc["end"]["Low"] <= truth <= fc["end"]["High"]
        coverage = hits / sims
        self.assertGreater(coverage, 0.77, coverage)
        self.assertLess(coverage, 0.83, coverage)

    def test_refuses_with_too_few_days(self):
        df = weight_log(days=4, every=2)  # 3 points
        fc = pr.forecast(df, "Date", "Weight", 28, today=TODAY)
        self.assertFalse(fc["ok"])
        self.assertIn("1 more day", fc["reason"])

    def test_refuses_when_span_is_too_short(self):
        df = pd.DataFrame({"Date": pd.date_range("2026-09-27", periods=5).strftime("%Y-%m-%d"),
                           "Weight": [80, 80.2, 79.9, 80.1, 80]})
        fc = pr.forecast(df, "Date", "Weight", 28, today=TODAY)
        self.assertFalse(fc["ok"])
        self.assertIn("only cover 4 days", fc["reason"])

    def test_same_day_entries_are_averaged(self):
        df = pd.DataFrame({"Date": ["2026-09-01", "2026-09-01", "2026-09-05", "2026-09-10", "2026-09-15"],
                           "Weight": [80, 82, 80, 79, 78]})
        h = pr.daily_series(df, "Date", "Weight")
        self.assertEqual(len(h), 4)
        self.assertEqual(h.iloc[0]["Value"], 81)

    def test_empty_and_garbage_inputs_dont_crash(self):
        for df in [None, pd.DataFrame(), pd.DataFrame(columns=["Date", "Weight"]),
                   pd.DataFrame({"Date": ["x", None], "Weight": ["abc", None]})]:
            fc = pr.forecast(df, "Date", "Weight", 28, today=TODAY)
            self.assertFalse(fc["ok"])

    def test_old_data_outside_window_is_ignored(self):
        old = pd.DataFrame({"Date": ["2025-01-01", "2025-01-10"], "Weight": [120, 119]})
        recent = weight_log(days=30)
        h = pr.daily_series(pd.concat([old, recent]), "Date", "Weight", window_days=90)
        self.assertTrue((h["Date"] >= TODAY - pd.Timedelta(days=90)).all())

    def test_stale_data_gives_wider_band(self):
        fresh = pr.forecast(weight_log(end=TODAY), "Date", "Weight", 28, today=TODAY)
        stale = pr.forecast(weight_log(end=TODAY - pd.Timedelta(days=45)), "Date", "Weight", 28, today=TODAY)
        self.assertEqual(stale["stale_days"], 45)
        w = lambda fc: fc["end"]["High"] - fc["end"]["Low"]
        self.assertGreater(w(stale), w(fresh))

    def test_physiq_clamped_to_0_100(self):
        df = pd.DataFrame({"Date": pd.date_range("2026-09-01", periods=20, freq="D"),
                           "PhysiqScore": np.linspace(70, 98, 20)})
        fc = pr.forecast(df, "Date", "PhysiqScore", 84, today=TODAY, clamp=(0, 100), min_points=5)
        f = fc["forecast"]
        self.assertLessEqual(f[["Mean", "Low", "High"]].to_numpy().max(), 100)
        self.assertGreaterEqual(f[["Mean", "Low", "High"]].to_numpy().min(), 0)


class Backtest(unittest.TestCase):
    def test_trend_beats_naive_on_trending_data(self):
        fc = pr.forecast(weight_log(per_week=-0.8, noise=0.2, days=60), "Date", "Weight", 28, today=TODAY)
        trend_mae, naive_mae, n_test = fc["backtest"]
        self.assertLess(trend_mae, naive_mae)
        self.assertGreaterEqual(n_test, 1)

    def test_backtest_skipped_with_little_data(self):
        fc = pr.forecast(weight_log(days=12, every=2), "Date", "Weight", 28, today=TODAY)  # 7 points
        self.assertIsNone(fc["backtest"])


class ETA(unittest.TestCase):
    def fc(self, per_week, start=82.0):
        return pr.forecast(weight_log(per_week=per_week, noise=0.0, start=start), "Date", "Weight", 56, today=TODAY)

    def test_on_track_date_is_correct(self):
        fc = self.fc(-0.5)  # noiseless: exactly -0.5 kg/week
        eta = pr.eta_to_target(fc, fc["trend_today"] - 2.0, today=TODAY)
        self.assertEqual(eta["status"], "on_track")
        self.assertEqual(eta["days"], 28)
        self.assertEqual(eta["date"], (TODAY + pd.Timedelta(days=28)).date())

    def test_moving_away(self):
        fc = self.fc(+0.5)
        self.assertEqual(pr.eta_to_target(fc, fc["trend_today"] - 5, today=TODAY)["status"], "moving_away")

    def test_flat(self):
        fc = self.fc(0.0)
        self.assertEqual(pr.eta_to_target(fc, fc["trend_today"] - 5, today=TODAY)["status"], "flat")

    def test_at_target(self):
        fc = self.fc(-0.5)
        self.assertEqual(pr.eta_to_target(fc, fc["trend_today"] + 0.3, today=TODAY)["status"], "at_target")

    def test_too_far(self):
        fc = self.fc(-0.1)
        self.assertEqual(pr.eta_to_target(fc, fc["trend_today"] - 40, today=TODAY)["status"], "too_far")

    def test_weekly_rate_percent(self):
        fc = self.fc(-1.0, start=100.0)
        self.assertAlmostEqual(pr.weekly_rate_percent(fc), 1.0 / fc["trend_today"] * 100, places=6)


class Figure(unittest.TestCase):
    def test_figure_survives_app_style_that_recolors_everything(self):
        def styled_chart(fig, height=350):  # copy of the app helper's behaviour
            fig.update_layout(template="plotly_dark", height=height)
            fig.update_traces(line=dict(color="#FF4B4B", width=3)) if fig.data and hasattr(fig.data[0], "line") else None
            return fig
        fc = pr.forecast(weight_log(), "Date", "Weight", 56, today=TODAY)
        fig = pr.forecast_figure(fc, "Weight (kg)", target=75, style=styled_chart)
        by = {t.name: t for t in fig.data}
        self.assertEqual(by["Your trend"].line.color, "#888888")
        self.assertEqual(by["Projection"].line.dash, "dash")
        self.assertEqual(by["Likely range (80%)"].fillcolor, "rgba(255,75,75,0.15)")
        self.assertEqual(by["Logged"].mode, "markers")
        fig.to_json()  # serializable for Streamlit


if __name__ == "__main__":
    unittest.main()
