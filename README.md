# உழவன் துணை — Farm Helper (Tamil farming assistant, hackathon build)

A Tamil-first phone web app for paddy farmers in Tamil Nadu. Everything runs **on this Mac** with free, open-source models — no paid APIs.

| Tab | What it does |
|---|---|
| **என் வயல் / My Farm** | Set up a crop → "is it suitable?" card (green/yellow/red) → shopping list → day-by-day schedule. Weather alerts at the top (Listen / Investigate / Ask / OK). |
| **கேளுங்கள் / Ask** | Speak or type a question in Tamil. One question back at a time, read-back before any dose, dose card written by code (never by the AI), waiting period, source link, voice answer. Photo of a leaf or a pesticide label works too. |
| **வானிலை / Weather** | 7-day forecast (Open-Meteo, free) and spray-time advice. |
| **சந்தை விலை / Mandi** | Prices per kg, my crop pinned, trend, best market after transport. **Sample data.** |
| **பேரிடர் இழப்பீடு / Disaster Claim** (red button) | Tell what happened → 4 guided photos → Tamil + English report (PDF) → to-do list with the 72-hour timer, call 14447, "Need help?". |

## Start it

Open two Terminal windows in `~/farm-assistant`:

```bash
.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir backend
```

```bash
npm --prefix frontend run dev
```

Then open **http://localhost:5173** on the Mac (Chrome). Ollama must be running (`ollama serve`, or the Ollama app) with `gemma4:e4b`.

After a start the backend warms up for about 20 s (the app shows "தயாராகிறது…"). Gemma and the speech models then stay loaded (`LLM_KEEP_ALIVE`, `KEEP_LOADED` in `.env`). Speed check: `.venv/bin/python -m backend.scripts.ask_latency`.

### On a phone (same Wi-Fi as the Mac)

1. Find the Mac's address: `ipconfig getifaddr en0` (for example `192.168.1.20`).
2. On the phone open `http://192.168.1.20:5173`.
3. The **microphone and GPS only work on a secure page**. On an Android phone in Chrome: open `chrome://flags/#unsafely-treat-insecure-origin-as-secure`, add `http://192.168.1.20:5173`, set it to *Enabled*, restart Chrome. (On the Mac itself, `localhost` is already secure.)
4. Chrome menu → *Add to Home screen* to install it like an app.

### Offline

Install a built copy to test offline: `npm --prefix frontend run build && npm --prefix frontend run preview` → http://localhost:4173. Screens you opened once (schedule, alerts, weather, prices, saved chats, claim to-do, played audio, photos) still show when the internet or the server is gone.

## Demo

- **Demo controls (hidden):** press and hold the app logo (top left) for 1 second → simulate rain, skip days, skip to day N, reset.
- **Reset everything:** demo panel → Reset (or `curl -X POST localhost:8000/demo/reset`). Don't delete `data/app.db` while the server runs.
- **Check the whole demo script automatically** (it resets the data first):

```bash
.venv/bin/python -m backend.scripts.demo_check --times 2
```

Demo script: (1) My Farm new farmer → yellow card → shopping list → schedule. (2) Simulate rain + skip to Day 21 → red alert → Listen. (3) Ask by voice about leaf folder dose → read-back → text + voice answer. (4) Ask with a leaf photo → diagnosis (or "not sure → officer / 1551") → dose card. (5) Disaster Claim → questions → photos → report → to-do. (6) Mandi → my crop pinned.

## Data

Facts come **only** from the files in `data/` (see `data/README.md`). If a real file is missing, the app uses `data/sample/*_sample.*` and shows a **"Sample data" / "மாதிரி தரவு"** badge; rows not checked by a person show **"unverified"**. After adding real files:

```bash
.venv/bin/python -m backend.scripts.import_all
```

Photo matching needs Paddy Doctor reference photos in `data/paddy_doctor/` then `python -m backend.scripts.build_photo_index`. What only you can provide is listed in `NEEDS_FROM_YOU.md`.

## Tests

```bash
.venv/bin/pytest -q backend/tests
```

```bash
cd frontend && npx tsc --noEmit -p .
```

Evaluation scripts: `backend.scripts.eval_voice` (voice questions), `backend.scripts.eval_photos` (leaf photos).

## Safety (written in code, not left to the AI)

No number reaches the farmer unless it is in the data (every AI sentence is checked; otherwise a code-written sentence is used) · only approved pesticide uses · waiting period every time · measuring cup, never "caps" · threshold + IPM/bio options first · read-back before any dose · "not sure" → agriculture officer / 1551 · source link on every fact · honest limits: village soil ≠ your field, photo ≠ lab test, claim report ≠ official assessment, no relief amount is ever promised.

## Models (all local, names in `.env`)

`gemma4:e4b` via Ollama (understanding, answers, photo check, label reading) · AI4Bharat IndicConformer (Tamil speech-to-text) · faster-whisper base (language detection) · Meta MMS-TTS Tamil/English (voice) · DINOv2-small (photo matching). To switch a model, change `.env` only.

## Layout

`backend/` FastAPI + SQLite (routers, services, engines, ai, scripts, tests) · `frontend/` React + Vite + Tailwind PWA (features per tab, i18n in `src/i18n/ta.json` / `en.json`) · `data/` CSV/JSON data, uploads, audio.
