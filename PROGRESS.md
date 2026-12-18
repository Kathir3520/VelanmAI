# Progress log

## Phase 0 — Machine & model checks (done)
- Mac: Apple M2 (arm64), 16 GB RAM. Free disk at start 22 GB. Ollama 0.40.21, Python 3.11, Node 25, ffmpeg present.
- Models all ran once (`python -m backend.scripts.check_models`):
  - gemma4:e4b (already installed, 9.4 GB): Tamil question answered correctly. Cold first answer 22.6 s (includes model loading); warm: first word in 0.1–0.5 s, 22–25 tokens/s, a 2-sentence Tamil answer in ~2.5 s. Under the 15 s limit → keeping e4b.
  - IndicConformer 600M (ONNX, CTC): transcribed our Tamil TTS clip almost exactly (இலைச் → எலை) in 1.9 s; load 14 s. Needed torch 2.8 (torch 2.16 removed `torch.jit.load`).
  - faster-whisper base: detected Tamil with p=1.00 in 1.9 s.
  - mms-tts-tam: 5 s of Tamil speech made in 1.1 s.
  - dinov2-small: 384-dim embedding in 1.4 s.
- Memory: Python process with ASR+TTS+Whisper+DINOv2 peaked at 1.4 GB; Gemma uses ~9.4 GB GPU memory. Together they push macOS into swap (swap rose to 5 GB) → models load lazily and unload after 5 min idle.
- Indic-Transcribe (recommended on the IndicConformer page) is gated with a custom licence form and would add GBs of disk → not downloaded; IndicConformer is good enough.
- Disk used by project so far: venv 1.0 GB + models 3.2 GB = ~4.2 GB. Free disk now 14 GB (the rest of the drop is macOS swap, which shrinks again later).

## Phase 1 — Skeleton & design system (done)
- React+Vite+TS+Tailwind PWA (frontend/) and FastAPI (backend/) skeleton; language screen, Tamil/English i18n (key-parity test), 4-tab bottom nav, red Disaster Claim pill, UI kit (BigButton, Card, ListenButton, MicButton, StepProgress, OfflineBanner, badges).
- Tested in the browser at 390 px: all 4 tabs navigable in Tamil and English. shadcn/ui CLI not used — equivalent small components written by hand to avoid extra downloads.

## Phase 2 — Data layer (done)
- All section-9 tables (SQLModel/SQLite) + `RefRow` read-only reference table; `import_all` validates types, required fields, allowed values and positive doses, then prints loaded/rejected/unverified per file (tested: 4 bad rows rejected, 1 good loaded).
- Empty header-only templates for every CSV in `data/`, `data/README.md`, and SAMPLE placeholders in `data/sample/*_sample.*` (all verified=no, used automatically until real files have rows). Sample mandi generator. `GET /data/status` drives the Sample/Unverified badges.

## Phase 3 — My Farm (done)
- Engines with unit tests (14 passing): dose 8.1, fertiliser 8.2 (bags, splits match season total), suitability 8.3 (green/yellow/red + alternatives), schedule + catch-up 8.4, scheme matcher 8.7.
- Screens: 4-step setup (with hold-to-speak voice matching), new-farmer path (suitability card → shopping list → start schedule), existing-farmer path (days ago, method, done tasks → crop status: day/stage/progress, missed, next 7 days, watch-out, still needed, soil card, price chip), check tasks with Problem found → dose sheet (IPM first, tank size, SAMPLE warning), schemes card (all + for you with owner question).
- Browser-tested both flows at 390 px in English and Tamil. Demo village Orathanadu (pH 7.9 SAMPLE) gives the yellow card.

## Phase 4 — Weather & alerts (done)
- Open-Meteo client with per-village SQLite cache (re-fetch if > 1 h; cached copy if offline), jobs at 05:00 + every 3 h. Weather rules engine (unit-tested) moves blocked tasks to the next suitable day; red/yellow/green alerts from templates (no LLM) with pre-generated Tamil+English audio (MMS-TTS; numbers and English words are converted to Tamil words first).
- Alert cards (Listen / tap → Investigate with 48 h chart / Ask about this / OK / Later), browser notification for new red alerts, Weather tab (today, hourly rain chart, 7 days, farm advice). Hidden demo panel (long-press logo): simulate rain, skip day, skip to Day N, reset.
- Tested: Day 21 + simulate rain → basal fertiliser moved to the next dry day + red Tamil alert with audio. In demo mode the forecast is shifted so its first day = the demo date.

## Phase 5 — Ask (done)
- Chat with streaming answers (SSE), Tamil/English voice (hold-to-speak → Whisper language ID → IndicConformer for Tamil; glossary fixes local words), one missing detail asked at a time (max 3, tap chips), read-back "நீங்க கேட்டது… சரியா?" before any dose/fertiliser answer, dose cards, sources with Sample/Unverified badges, Listen/Stop, mute, alert preload (`/ask?alert=`).
- Safety in code: doses, tanks, waiting days, prices and spray windows are written by code from the data files; the AI only writes short advice, and every AI sentence passes a number guard (unknown numbers are blocked, tested with a fake "999 ml"). Unknown chemical names (e.g. monocrotophos) always go to the full interpreter → "not approved, do not use".
- Measured: clear questions understood by code in ~0.3 s; answer starts ~1 s after "Yes" (warm). Voice: 8/8 question types right on SYNTHETIC clips (mean char error 0.09) — real farmer voice notes still needed. 28 tests pass.

## Phase 6 — Photos (done, waiting for reference photos)
- Photo upload with quality check (blurry / too small / too dark / no leaf → retake message), DINOv2-small matching against verified Paddy Doctor photos (`build_photo_index.py`), Gemma 4 vision double-check (must pick a listed candidate or UNSURE), confidence gate: a final diagnosis only when photo match and vision agree; otherwise "may be X or Y, not sure → officer/1551". Label reader: bottle photo → chemical → dose flow (known: dose card; unknown/banned like Monocrotophos: "do not use" + approved option).
- Checked by hand: label read correctly (Chlorantraniliprole 18.5% SC) in ~6 s warm, banned label refused, retake on blurry photo, photo answer honest when matching data is missing, DINOv2 runs offline. 34 tests pass.
- **Not yet scored:** `data/paddy_doctor/` and `data/test_sets/photos/` are empty, so photo matching shows "data not loaded" and `eval_photos.py` has nothing to score. When the photos arrive: run `build_photo_index`, then `eval_photos` and tune `SIM_MIN` in `ai/vision.py`.

## Phase 7 — Disaster Claim (done)
- Claim chat: the farmer tells the story once (voice or text); code picks out crop, acres, cause, date and village, reads them back ("புரிந்தது: …") and asks only what is missing, one question at a time, with tap answers (ஆம் / இல்லை / தெரியாது); a spoken answer gets a spoken reply. Then 4 guided photos (whole field, close-up, corner, other) with quality check, time and GPS; a one-page Tamil+English report (Download PDF = print, Share); a to-do list from `claim_rules.json` with the 72-hour timer (demo clock), Call 14447 + what-to-say script, docket number, tick-off (done tasks move down with date), and "Need help?" which only adds/completes/edits tasks from the rules file (anything unclear → ask AAO / 1551). Daily reminder shows on My Farm alerts. The report always says it is not an official assessment; no relief amount is ever promised.
- Checked: full Tamil flow in the browser at 390 px (story → 4 questions → photos with a blurry retake → report → to-do → "14447 not answering" adds "call again"); spoken answer returns Tamil audio; printed PDF is one A4 page with correct Tamil. Tests now use their own temporary database (no more test rows in `data/app.db`). 39 tests pass.
- Claim rules are still the SAMPLE file (badge shown) until the real PMFBY/relief rules are filled in.

## Phase 8 — Mandi (done)
- Mandi tab: "Sample data — production would use Agmarknet/eNAM." banner and a sample badge on every card; my crops (from My Farm) pinned at the top with price per kg, change vs yesterday, trend ("falling 3 days") and a "good day to sell?" line worked out in code from the trend; all crops below with search and district filter; tap a crop → best market after transport from the farmer's village (₹10/km per quintal, from `.env`), 14-day line chart, min/max/modal per market (per kg and per quintal), Listen.
- Checked in the browser at 390 px in Tamil and English. 40 tests pass.

## Phase 9 — Polish & demo (done)
- Offline: the built app (service worker) keeps schedule, alerts, weather, prices, saved chats, claim to-do, played audio and photos; it shows the saved copy when the internet **or the server** is down (checked with the backend stopped). Fixed: claim timer briefly used the real date instead of the demo clock. README written (start, phone, offline, demo, data, tests, safety).
- `backend/scripts/demo_check.py --times 2` runs the 6-step demo against the live server with the real models: **all 6 steps passed twice** (18 Dec). Voice question timing: cold start (just after a server restart) speech→text 21 s + answer 29 s; warm speech→text 11 s + final answer 8–16 s.
- Disk: project uses ~7.1 GB new (venv 1.0, node_modules 0.3, models 5.8 [IndicConformer 4.8], data 0.04) — within the 8 GB budget, not counting gemma4:e4b. Free disk now 30 GB.

## Known limits / open points
- Warm Tamil answer is 8–16 s, at the 15 s line in the spec; speech→text adds ~11 s. Switching to `gemma4:e2b` is a `.env` change but needs `ollama rm gemma4:e4b` first — waiting for your decision.
- Photo diagnosis can only say "not sure → officer / 1551" until Paddy Doctor reference photos are added (`NEEDS_FROM_YOU.md`). Gemma sometimes misspells "photo" in Tamil (புகைலில்) in that answer.
- All reference data is still the SAMPLE set (badges shown) until your real files arrive.
- Phone microphone/GPS need a secure page: see README "On a phone".

## Next
- Fill the real data files in `NEEDS_FROM_YOU.md`, run `import_all`, then `build_photo_index`, `eval_photos`, `eval_voice` with real clips.
