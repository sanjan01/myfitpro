# MyFitPro: PhysiqAI — Testing & Evaluation (Phase 10)

This document explains how each PhysiqAI feature is tested and how its quality
is measured. Live numbers for real users are on the **🧪 Evaluation** page
inside the app; the offline numbers below can be reproduced by anyone with:

```bash
pip install -r requirements.txt pytest
python -m pytest tests -v -s
```

## 1. What is measured

| Feature | Metric | How it is computed |
|---|---|---|
| Progress Prediction (Phase 7) | MAE (kg), improvement over a naive "no change" guess, 80% range coverage | Walk-forward backtest on each user's own weight log |
| Smart Recommendations (Phase 9) | Acceptance rate = (Done + Helpful) / all ratings, per category | User feedback buttons on the ✨ For You page |
| Adaptive AI Coach (Phase 5) | Share of weekly goal suggestions the user applied | `ai_coach_log.applied` |
| Form Check (Phase 6) | Rating distribution, "Unclear" rate, photo vs video | `exercise_form_logs` |
| Body Composition (Phase 4) | Number of analyses, average score | `body_composition_logs` |
| Digital Twin (Phase 3) | Latest Physiq Score per user | `digital_twin` |

All metrics live in `evaluation.py`. A normal user sees their own numbers; the
admin (emails listed in the `ADMIN_EMAILS` secret) can switch to app-wide
numbers, because those aggregate everyone's data.

## 2. Prediction evaluation method

The forecast is evaluated with a **walk-forward backtest**, which mirrors how
the app is used in real life:

1. Take a user's weight log in date order.
2. From the 8th entry on, fit the model on *only the entries before* that day
   and predict that day (up to 28 days ahead).
3. Compare the prediction with what the user actually logged.

Three numbers come out of it:

- **MAE** — average absolute error in kg.
- **Naive baseline** — the error of simply guessing "same as last time".
  A useful model must beat this.
- **Coverage** — how often the real value fell inside the 80% likely range.
  An honest 80% range should hold the real value about 80% of the time; much
  lower means the app is over-confident, much higher means the range is too
  wide to be useful.

A dedicated test (`test_walk_forward_never_peeks_at_the_future`) puts a sudden
10 kg jump on the last day and checks the model *misses* it — proof that no
future data leaks into training.

## 3. Offline results (simulated users, known ground truth)

40 simulated users, each with a true weight trend between −0.8 and +0.8 kg per
week plus 0.4 kg of day-to-day noise, logging every 2 days for 70 days:

| Metric | Result |
|---|---|
| Walk-forward predictions | 1,160 |
| Model MAE | **0.36 kg** |
| Naive "no change" MAE | 0.47 kg |
| Improvement over naive | **24%** |
| 80% range coverage | **80.7%** (target ≈ 80%) |

The model beats the baseline and its uncertainty range is well calibrated.

## 4. Test suite

### In this repository (`tests/`, 197 tests, run anywhere)

| File | Tests | Covers |
|---|---|---|
| `test_ai_coach.py` | 14 | Weekly plan generation, goal suggestions, Gemini error handling |
| `test_form_analysis.py` | 14 | Form Check prompts, rating parsing, retries |
| `test_coach_chat.py` | 21 | Multimodal chat, attachments, quota errors, safe read-aloud (2 browser tests skip without Playwright) |
| `test_prediction.py` | 20 | Regression, prediction intervals, holdout backtest, edge cases |
| `test_recommendations.py` | 26 | Every recommendation rule, explanations, ranking, feedback stats |
| `test_evaluation.py` | 9 | Walk-forward backtest, calibration, no-future-peeking, usage metrics |
| `test_groot.py` | 30 | Groot: argument validation and units, write cap, tool-calling loop (mocked Gemini), undo safety, briefing |
| `test_speech.py` | 6 | Read aloud audio: voice per language (en/kn/hi/ta/te), engine fallback, length cap |
| `test_read_aloud.py` | 8 | Browser read-aloud quirks in Edge/Chrome (skip without Playwright) |
| `test_groot_hud.py` | 38 | Groot on the Dashboard: asleep until “Hey Groot” after each sign-in, then listening, goes back to sleep on request or after 5 quiet minutes, nothing shown while it works, background talk ignored, never hears its own voice, greeting, undo, opens pages after speaking, deep-voice fallback, day-summary briefing (15 browser tests skip without Playwright) |
| `test_groot_wake.py` | 11 | “Hey Groot” wake word: mis-heard variants, ignoring everyday words, wake-then-command, ignoring Groot's own voice, restart, blocked microphone (9 browser tests skip without Playwright) |

### Integration tests run during development (150 more)

These need a local PostgreSQL 16, ffmpeg and a headless browser, so they were
run in the development environment rather than shipped in `tests/`:

- Real database layer: table creation, self-healing reconnect after a dropped
  connection, rollback after a bad query (13 tests).
- `evaluation.py` against a real PostgreSQL database, including per-user
  vs app-wide scoping (7 tests).
- Every new page rendered headlessly from the real `login.py` with Streamlit's
  `AppTest` — AI Coach, Form Check, Progress Prediction, ✨ For You,
  Dashboard summary and 🧪 Evaluation (40 tests), plus the live camera / phone
  upload widget (10 tests).
- Groot's Dashboard panel on the real `login.py` and PostgreSQL: the greeting lists what is done and
  what is left; a spoken sentence writes the real row and “undo that” deletes exactly that row;
  background talk is ignored without a trace; pages open only after Groot has spoken; “Hey Groot” on
  another page is answered from the Dashboard; failures are spoken plainly; Groot sleeps until woken; Kannada and Hindi replies, greeting and undo (15 tests).
- End to end in real Chromium with a live Streamlit server: while Groot works, no element fades, no
  spinner and no “Running…” appear; the reply is shown and spoken (2 runs).
- Read aloud on the real AI Coach page, including a Kannada reply (2 tests).
- Every one of the 43 pages renders without an error (43 tests).
- Speed: a Dashboard click that writes nothing makes no database queries, and a fresh load makes 5 instead of about 20 (2 tests).
- Admin user list: accounts, activity counts and daily active users match the database; only admins see it; sign-in time is recorded; start-up does not hang when another copy of the app holds a table lock (4 tests).
- Phone media handling: rotated iPhone videos, large-video shrinking with
  libx264, 30-second cap, EXIF-rotated photos, corrupt files (12 tests).

**Total: 347 tests, all passing.**

## 5. Bugs found by testing

| Found by | Problem | Fix |
|---|---|---|
| Physiq Score test | Recovery (logged 1–10) mixed with a 0–100 scale, dragging the score down | Scale 1–10 values ×10 |
| Live app error | `psycopg2.InterfaceError: cursor already closed` after Supabase dropped idle connections | Self-healing connection wrapper that reconnects and retries once |
| Page test | Duplicate Streamlit widget keys on Form Check | Unique keys |
| Phone video test | Duplicate frames and slow rotation on iPhone videos | Integer frame slots; reformat before rotate |
| Prediction test | Range too narrow for very long logs | Correct t-value table for large samples |
| Dashboard test | Confusing recommendation text for brand-new users | Friendly first-workout message |

## 6. Limitations

- The offline prediction numbers use simulated users; real-user numbers depend
  on how regularly people log and appear on the 🧪 Evaluation page.
- Gemini-based features (AI Coach, Form Check, Body Composition, chat) are
  tested with mocked API responses; their real quality is measured through
  user behaviour (applied suggestions, "Unclear" rate) rather than accuracy
  against labelled data.
- Recommendation acceptance is self-reported by users through feedback buttons.
