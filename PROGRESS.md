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

## ⏸ PAUSED — 17 Dec 2026 (night)
**Done:** Phases 0–5 (setup, skeleton, data layer, My Farm, weather + alerts, Ask with voice). All committed; 28 tests pass; app runs.
**Stopped exactly at:** the start of Phase 6 (photos). I had only read the spec (section 6.4) and checked that `gemma4:e4b` can see images (Ollama lists "vision"). No Phase 6 code written yet. `backend/app/ai/vision.py` is still a stub (photo questions say "not built yet"), and the chat's 📷 button posts to `/photos`, which doesn't exist yet, so it shows a friendly "could not send the photo" message.
**Next 3 steps:**
1. `POST /photos` (save upload + quality check: blur via Laplacian, size, mostly-green) and `routers/photos.py` with `/photos/{id}/diagnose` and `/photos/{id}/read-label`.
2. `ai/vision.py`: DINOv2-small index from `data/paddy_doctor/` (`scripts/build_photo_index.py`; show "photo data not loaded" until the images arrive), Gemma vision verifier (one candidate or UNSURE), label reader (photo of a bottle → chemical → dose flow); fill `looks_like_label_request`, `diagnose_for_chat` and `read_label_for_chat` used by `agent.handle`.
3. `scripts/eval_photos.py` (correct / unsure / wrong on `data/test_sets/photos`), browser test of photo → matches → dose card, then commit Phase 6 and go on to Phase 7 (Disaster Claim).
