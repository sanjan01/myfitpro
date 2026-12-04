# MyFitPro mobile app (Android, iPhone later)

The phone app for MyFitPro: PhysiqAI. It uses the **same accounts and the same Supabase database**
as the website, through a small API in `../api/` that reuses the web app's Python code
(Physiq Score, forecast, For You tips, Groot, AI coach, physique and form check).

```
Phone app (Expo / React Native)  ──HTTPS──>  MyFitPro API (FastAPI on Render)  ──>  Supabase PostgreSQL
                                                     └── Google Gemini (key stays on the server)
```

Screens: sign in / sign up / reset password · Home (Physiq Score, sub-scores, today, forecast, For You tips,
spoken day summary) · Log (workout, weight, water, sleep, meal, with undo and delete) · Groot (talk or type,
5 languages, logs data, undo) · AI Coach (text + photos) · More: progress prediction chart, physique & form
check, goals & profile.

## 1. Put the API online (once, free)

1. Push this repo to GitHub (it already contains `render.yaml` and `api/`).
2. Go to <https://render.com>, sign in with GitHub, choose **New + → Blueprint**, pick the `myfitpro` repo.
3. Render asks for two secret values. Paste them yourself from `.streamlit/secrets.toml`:
   - `DATABASE_URL` – the same Supabase URL the website uses
   - `GEMINI_API_KEY` – the same Gemini key
   (`JWT_SECRET` is generated automatically.)
4. Wait for the deploy, then open `https://<your-service>.onrender.com/health` – it should say `"ok": true`.
   If Render gave the service a different address than `myfitpro-api.onrender.com`, put that address in
   `eas.json` (both places) and in `mobile/.env` (step 2).

Free Render servers sleep after 15 minutes without use, so the first request after a break takes up to a
minute. The app shows a "waking up" message while that happens.

## 2. Try it on your phone right now (free, no store)

On your laptop (needs Node.js 20+ from <https://nodejs.org>):

```bash
cd mobile
npm install
copy .env.example .env      # Windows (use cp on Mac/Linux); edit the URL if Render's is different
npx expo start
```

On your Android phone install **Expo Go** from the Play Store and scan the QR code. The phone and laptop
should be on the same Wi-Fi (or run `npx expo start --tunnel`).

## 3. Build an installable APK (free)

```bash
cd mobile
npx eas-cli@latest login            # free Expo account
npx eas-cli@latest build -p android --profile preview
```

When it finishes (about 10–20 minutes in Expo's cloud) you get a link to the `.apk`. Open it on any Android
phone to install, or share the link on WhatsApp.

## 4. Google Play Store (later, $25 one-time)

```bash
npx eas-cli@latest build -p android --profile production   # makes an .aab for the Play Store
```

Then create a Google Play Console account, add the app, and upload the `.aab`
(or use `npx eas-cli@latest submit -p android`). You'll need a privacy policy URL and screenshots.

## Developing

```bash
npm run typecheck      # TypeScript
npx expo lint          # ESLint
npx expo start --web   # quick look in a browser (voice uses the browser mic there)
```

API tests (from the repo root, with a throwaway PostgreSQL):

```bash
pip install -r api/requirements.txt pytest httpx
set TEST_DATABASE_URL=postgresql://...   &&  pytest api/test_api.py
```
