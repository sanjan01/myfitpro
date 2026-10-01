"""
prediction.py — MyFitPro Phase 7 (Progress Prediction Engine)

Projects a user's weight and Physiq Score forward using ONLY their own logged
history. The model is deliberately simple and explainable:

- Ordinary least-squares linear regression on the recent window (default 90
  days before the latest entry), one point per day (same-day entries averaged).
- An 80% prediction interval, which widens with distance from the data:
      half_width = t(0.90, n-2) * s * sqrt(1 + 1/n + (x0 - x_mean)^2 / Sxx)
  so a forecast far beyond the data, or built on noisy/stale data, honestly
  shows a wide "likely range" instead of a falsely precise number.
- A holdout backtest: refit on the first 75% of the history, predict the last
  25%, and compare its error (MAE) against a naive "no change" baseline — so
  the app can say whether the trend model actually beats just assuming
  nothing changes.

It refuses to forecast (returns ok=False with a plain-language reason) when
there isn't enough data spread across enough days to support a trend.
"""

import datetime
import math

import numpy as np
import pandas as pd

# One-sided 0.90 quantiles of Student's t (=> two-sided 80% interval), by
# degrees of freedom. Lookups between listed df use the next-LOWER df, which
# gives a slightly wider (more conservative) interval. Values from standard
# t-tables; avoids a scipy dependency.
_T80 = {
    1: 3.078, 2: 1.886, 3: 1.638, 4: 1.533, 5: 1.476, 6: 1.440, 7: 1.415,
    8: 1.397, 9: 1.383, 10: 1.372, 11: 1.363, 12: 1.356, 13: 1.350, 14: 1.345,
    15: 1.341, 16: 1.337, 17: 1.333, 18: 1.330, 19: 1.328, 20: 1.325,
    25: 1.316, 30: 1.310, 40: 1.303, 60: 1.296, 120: 1.289,
}


def t80(df):
    if df < 1:
        raise ValueError("need at least 1 degree of freedom")
    if df > 120:
        return _T80[120]  # conservative: exact value is between 1.282 and 1.289 here
    usable = [k for k in _T80 if k <= df]
    return _T80[max(usable)]


def daily_series(df, date_col, value_col, window_days=90):
    """One row per day (same-day values averaged), sorted, numeric, limited to
    the `window_days` before the most recent entry. Columns: Date, Value."""
    if df is None or df.empty or date_col not in df.columns or value_col not in df.columns:
        return pd.DataFrame(columns=["Date", "Value"])
    d = pd.DataFrame({
        "Date": pd.to_datetime(df[date_col], errors="coerce"),
        "Value": pd.to_numeric(df[value_col], errors="coerce"),
    }).dropna()
    if d.empty:
        return pd.DataFrame(columns=["Date", "Value"])
    d = d.groupby(d["Date"].dt.normalize())["Value"].mean().reset_index().sort_values("Date")
    cutoff = d["Date"].max() - pd.Timedelta(days=window_days)
    return d[d["Date"] >= cutoff].reset_index(drop=True)


def _fit(x, y):
    n = len(x)
    xbar, ybar = float(x.mean()), float(y.mean())
    sxx = float(((x - xbar) ** 2).sum())
    slope = float(((x - xbar) * (y - ybar)).sum() / sxx)
    intercept = ybar - slope * xbar
    resid = y - (intercept + slope * x)
    sse = float((resid ** 2).sum())
    s = math.sqrt(sse / (n - 2)) if n > 2 else 0.0
    ss_tot = float(((y - ybar) ** 2).sum())
    r2 = 1.0 - sse / ss_tot if ss_tot > 0 else 1.0
    return {"slope": slope, "intercept": intercept, "s": s, "xbar": xbar, "sxx": sxx, "n": n, "r2": r2}


def _predict(model, x0):
    x0 = np.asarray(x0, dtype=float)
    mean = model["intercept"] + model["slope"] * x0
    if model["n"] > 2:
        half = t80(model["n"] - 2) * model["s"] * np.sqrt(
            1 + 1 / model["n"] + (x0 - model["xbar"]) ** 2 / model["sxx"])
    else:
        half = np.zeros_like(x0)
    return mean, mean - half, mean + half


def _backtest(x, y):
    """Fit on the first 75% of points, predict the rest. Returns
    (trend_mae, naive_mae, n_test) or None if there's too little data."""
    n = len(x)
    if n < 8:
        return None
    split = int(round(n * 0.75))
    xtr, ytr, xte, yte = x[:split], y[:split], x[split:], y[split:]
    if len(xtr) < 4 or len(xte) < 1 or (xtr.max() - xtr.min()) < 7:
        return None
    model = _fit(xtr, ytr)
    pred, _, _ = _predict(model, xte)
    trend_mae = float(np.abs(yte - pred).mean())
    naive_mae = float(np.abs(yte - ytr[-1]).mean())
    return trend_mae, naive_mae, len(xte)


def forecast(df, date_col, value_col, horizon_days, today=None, window_days=90,
             min_points=4, min_span_days=7, clamp=None):
    """Projects the series `horizon_days` past `today`.

    Returns a dict. If ok is False, `reason` explains why in plain language and
    nothing else should be shown as a prediction. If ok is True it contains:
      history (Date, Value), fitted (Date, Value) over the history range,
      forecast (Date, Mean, Low, High) daily from the day after the last entry
      to today + horizon, end {Mean, Low, High} at the horizon, trend_today,
      slope_per_week, r2, n, span_days, last_date, stale_days, backtest.
    """
    today = pd.Timestamp(today or datetime.date.today()).normalize()
    hist = daily_series(df, date_col, value_col, window_days)
    n = len(hist)
    if n < min_points:
        need = min_points - n
        return {"ok": False, "reason": f"Log {need} more day{'s' if need != 1 else ''} of data to unlock a prediction "
                                       f"(it needs at least {min_points} different days to see a trend)."}
    span = int((hist["Date"].max() - hist["Date"].min()).days)
    if span < min_span_days:
        return {"ok": False, "reason": f"Your entries only cover {span} day{'s' if span != 1 else ''}. Keep logging — a "
                                       f"prediction needs data spread over at least {min_span_days} days."}

    origin = hist["Date"].min()
    x = ((hist["Date"] - origin).dt.days).to_numpy(dtype=float)
    y = hist["Value"].to_numpy(dtype=float)
    model = _fit(x, y)

    last_date = hist["Date"].max()
    end_date = today + pd.Timedelta(days=horizon_days)
    if end_date <= last_date:
        end_date = last_date + pd.Timedelta(days=horizon_days)
    fdates = pd.date_range(last_date + pd.Timedelta(days=1), end_date, freq="D")
    fx = ((fdates - origin).days).to_numpy(dtype=float)
    mean, low, high = _predict(model, fx)

    hx = x
    fitted_vals = model["intercept"] + model["slope"] * hx
    trend_today = float(model["intercept"] + model["slope"] * (today - origin).days)

    if clamp is not None:
        lo_c, hi_c = clamp
        mean, low, high = (np.clip(a, lo_c, hi_c) for a in (mean, low, high))
        fitted_vals = np.clip(fitted_vals, lo_c, hi_c)
        trend_today = float(np.clip(trend_today, lo_c, hi_c))

    fc = pd.DataFrame({"Date": fdates, "Mean": mean, "Low": low, "High": high})
    end_row = fc.iloc[-1]
    return {
        "ok": True,
        "history": hist,
        "fitted": pd.DataFrame({"Date": hist["Date"], "Value": fitted_vals}),
        "forecast": fc,
        "end": {"Date": end_row["Date"], "Mean": float(end_row["Mean"]),
                "Low": float(end_row["Low"]), "High": float(end_row["High"])},
        "trend_today": trend_today,
        "slope_per_week": model["slope"] * 7,
        "r2": model["r2"],
        "n": n,
        "span_days": span,
        "last_date": last_date,
        "stale_days": int((today - last_date).days),
        "backtest": _backtest(x, y),
    }


def eta_to_target(fc, target, today=None, tolerance=0.5, max_days=730):
    """When the current trend reaches `target`. Returns a dict with `status`:
    at_target | on_track (with date, days) | too_far (days) | flat | moving_away."""
    today = pd.Timestamp(today or datetime.date.today()).normalize()
    current = fc["trend_today"]
    gap = float(target) - current
    if abs(gap) <= tolerance:
        return {"status": "at_target"}
    per_day = fc["slope_per_week"] / 7
    if abs(fc["slope_per_week"]) < 0.05:
        return {"status": "flat"}
    if (gap > 0) != (per_day > 0):
        return {"status": "moving_away"}
    days = gap / per_day
    if days > max_days:
        return {"status": "too_far", "days": int(days)}
    return {"status": "on_track", "days": int(round(days)),
            "date": (today + pd.Timedelta(days=int(round(days)))).date()}


def weekly_rate_percent(fc):
    """Trend change per week as a % of the current trend value (for weight)."""
    if fc["trend_today"] == 0:
        return 0.0
    return abs(fc["slope_per_week"]) / abs(fc["trend_today"]) * 100


# ---------------------------------------------------------------------------
# Chart
# ---------------------------------------------------------------------------

def forecast_figure(fc, y_title, target=None, style=None):
    """Plotly figure: logged points, fitted trend, projection, and the 80%
    likely-range band. `style` (e.g. the app's styled_chart) is applied FIRST,
    then series colors are set, because styled_chart recolors every line."""
    import plotly.graph_objects as go

    f, h, fit = fc["forecast"], fc["history"], fc["fitted"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=f["Date"], y=f["High"], mode="lines", name="_band_high",
                             showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=f["Date"], y=f["Low"], mode="lines", name="Likely range (80%)",
                             fill="tonexty", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=fit["Date"], y=fit["Value"], mode="lines", name="Your trend"))
    fig.add_trace(go.Scatter(x=f["Date"], y=f["Mean"], mode="lines", name="Projection",
                             hovertemplate="%{x|%d %b}: %{y:.1f}<extra>Projection</extra>"))
    fig.add_trace(go.Scatter(x=h["Date"], y=h["Value"], mode="markers", name="Logged",
                             hovertemplate="%{x|%d %b}: %{y:.1f}<extra>Logged</extra>"))
    if target is not None:
        fig.add_hline(y=float(target), line_dash="dot", line_color="#4CAF50",
                      annotation_text=f"Target {float(target):g}", annotation_position="top left")

    if style is not None:
        fig = style(fig)

    colors = {
        "_band_high": dict(line=dict(color="rgba(255,75,75,0)", width=0)),
        "Likely range (80%)": dict(line=dict(color="rgba(255,75,75,0)", width=0),
                                   fillcolor="rgba(255,75,75,0.15)"),
        "Your trend": dict(line=dict(color="#888888", width=2)),
        "Projection": dict(line=dict(color="#FF4B4B", width=3, dash="dash")),
        "Logged": dict(marker=dict(color="#EEEEEE", size=7)),
    }
    for name, props in colors.items():
        fig.update_traces(selector=dict(name=name), **props)
    fig.update_layout(yaxis_title=y_title, xaxis_title=None,
                      legend=dict(orientation="h", yanchor="top", y=-0.15, x=0))
    return fig
