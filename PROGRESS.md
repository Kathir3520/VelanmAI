# Progress log

## Round 4 (Kiro session, owner approves each task) — tracker
Owner decisions (19 Dec): free / open-source only (no Sarvam or any paid API); commit after each task, never push; spoken words go into the input box first (farmer presses Send); this file is the tracker.
- [x] **R4-1. Day planner: step-by-step "how to do it" + Finished button on every task.** Tap a task → Gemma writes 3–6 steps from the task's own data (amounts for the farmer's acres, stage, weather, pest signs / threshold / bio options) + only that task's TNAU pages (`backend/app/ai/task_steps.py`, `GET /farm/tasks/{id}/steps?lang=`). Code drops any step with a number not in the data, a pesticide name, spraying / weedkiller, "dissolve fertiliser in water", or "bottle cap"; too few left or Gemma down → steps written by code from the data. Saved in AppState after the first time (instant afterwards; demo reset clears it). Steps show an "unverified" note (no "AI" word). Finished button on each card (missed tasks too; tap again = undo; check task finished = "no problem"; future days greyed with "You can mark this from …"). Tests: 7 new (69 pass), types clean, real Gemma 5–10 s first time on 4 task kinds × 2 languages, screenshots at 390 px in ta + en.
  - Weak: Gemma e4b's Tamil steps are sometimes generic or misspelt (e.g. "ரோட்டரி விஇயர்டர்", a filler last step). English steps are better.
- [x] **R4-1b. Tamil voice replies = the Mac's built-in Tamil voice "Vani"** (owner listened to MMS vs Vani and chose Vani at 85 % speed; free and offline but Apple's, not open-source — owner's decision). `.env`: `TTS_TA_ENGINE=mac_say`, `TTS_TA_VOICE=Vani`, `TTS_TA_SPEED=0.85` (`mms` switches back). Slowed with ffmpeg atempo (Vani ignores `say -r`). Pauses from punctuation added by code (Vani ignores full stops): 0.5 s after a sentence / list line, 0.3 s after a comma part. Ask answers: Gemma told to use commas and end every sentence and list line with a full stop; code adds a missing full stop to list lines. If `say` fails → MMS. Old saved answers keep their MMS audio; alert audio regenerated. English voice unchanged (MMS). Tests: 3 new (72 pass). Live: spoken Tamil question → all 8 clips Vani, pauses 0.33 / 0.53 s, first voice 11.7 s.
- [x] **R4-1c. No "Source / ஆதாரம்" line under Ask answers** (owner's decision; overrides spec rule 9 for the Ask chat only). Only `ChatScreen.tsx` changed: the backend still sends and saves sources, dose cards keep their own source + unverified label, My Farm / other screens unchanged. Checked in headless Chrome: Tamil leaf question, English "What is PMFBY?", English dose read-back — no source word on screen; types clean.
- [ ] R4-2. Voice: recognise Tamil even when the app is in English (Whisper language check before choosing the engine). Proven cause: the owner's clip in English mode gave "My name is Nell Pair…"; the same clip through the Tamil engine gave "என்னோட நெல் பயிர் மஞ்சளா இருக்கு". Workaround: switch the app to Tamil.
- [ ] R4-3. Typed problem words (வியாதி, ஆச்சு, vyathi, aachi) → treated as a crop problem (asks for a photo).
- [ ] R4-4. Photo + Tanglish question end-to-end test ("ena vyathi ithuku…" + leaf photo); R4-5 photo answer less cautious (owner decides on numbers).
- [ ] R4-6. Ask answer quality on casual / Tanglish / follow-up questions.
- [ ] R4-7. Final checks (voice_ui_check ta/en, ask_check, pytest, types, demo_check ×2), NEEDS_FROM_YOU, report.
- Known: HANDOFF §8 said the two AAC clips of 18 Dec were the owner's; the owner says they were not.

## Round 3 (AI quality; brief pasted in chat on 18 Dec) — next session: continue from the first unticked item
Priority 1 → 6; 1 and 2 must be done. Soil folders (tn_district_soil/, village_soil_12_districts/) were NOT found on this Mac yet.
- [x] 1a. "Let me check…" root cause found: a fixed "OK, let me check." was streamed first, then 2–3 slow Gemma steps; if one failed or Gemma returned no text, the reply stayed only that line (and the UI kept it on error). Removed all placeholders; empty Gemma output now retries once, then answers from the facts; a safety net always ends with a real reply.
- [x] 1b. Speech fixed (user's "speech recognition first" message): clip saved + probed (data/uploads/voice_debug), ffmpeg 16 kHz mono + loudnorm, silero-vad trimming, < 0.5 s → "I didn't hear you"; 3 Tamil models compared on 30 FLEURS clips + 10 farm sentences (tests/voice/MODEL_COMPARE.md) → IndicConformer RNNT default, CTC fallback; English = Whisper base + farm-word hint; glossary no longer changes English words; Gemma "what did the farmer mean" clean-up; unclear speech → "You said: …, correct?" once; text goes to the input box first; tap or hold mic, live timer, 30 s max; optional "Better voice" (Chrome Web Speech, off by default) in About → Settings.
- [~] 1c. Ask pipeline done: code routing → BM25 search (90 docs: knowledge, pests, crops, pesticide uses) → one Gemma call with facts + last 8 turns → stream. Fixed: samba transplant age (calendar docs now say 'short duration'), best crop for a season from data (best_crops_check: soil colours + sowing months), stray foreign letters removed, photo request always added for crop problems. ask_check run 3: 18/20, both fails then fixed and re-checked (Q6 ta used தண்ணி = water, check word list widened; Q9 ta now paddy + blackgram). Still weak: first words 7–16 s for general questions (Gemma on a swapping 16 GB Mac); dose/fertiliser answers are instant.
- [x] 1d. Voice checked live: for a spoken question each sentence gets its own audio as soon as it is complete (first audio at 5.0 s while text still streams to 6.1 s); Stop button shows while speaking and stops it; Listen on an old answer replays the saved audio (also after reopening the chat).
- [x] 1e. Chat history drawer: menu button → New chat + past chats (title = first question or renamed, Today/Yesterday/date), tap opens, long-press / ⋯ → rename or delete (delete only hides: `deleted` flag, data kept). GET/PATCH/DELETE /ask/chats. Follow-up cards already open their own chat id.
- [x] 2. My Farm (done): one-line alerts (max 3 + See all); Add crop District → Block → Village (searchable, saved, pre-filled) → acres → sown? date; crop page = day planner (date strip, task cards with Commons photo, tick, speaker, why+source, missed in amber, "Day 42 of 112"); Schemes = own bottom tab. Notes: no block names exist in any data file, so the Block step appears only when soil_village.csv rows have the new optional `block`/`block_ta` columns (never invented). Task photos: 9 Wikimedia Commons photos in frontend/public/tasks (credits in CREDITS.md). Long field-check windows show on their first day and on Today only.
- [x] 3. Weather simple: village (Tamil name), big temperature + icon, condition, rain chance today; "What to do today" = first sentence of at most 2 weather-rule advices; 7 one-line days (day, icon, max/min, rain %). Hourly chart, wind/humidity tiles and long advice removed.
- [x] 4. Disaster Claim conversation first: opening screen = "What happened to your crop?" + big mic + text box (spoken text goes into the box first); one Gemma pass extracts crop/cause/date/area/place (each checked against the farmer's words) → read-back "Understood: …" → only missing questions, one at a time, now in story order (crop, cause, date, acres, village, then name, survey no., insured, loan) → photos → report → to-do (72 h timer, 14447 script, Need help) unchanged. Double-tap send guard.
- [-] 5. SKIPPED — folders not found anywhere on the disk (searched / to depth 4 twice). When they appear: Soil data: tn_district_soil/SOIL_IMPORT_FOR_CLAUDE_CODE.md then village_soil_12_districts/VILLAGE_SOIL_IMPORT_FOR_CLAUDE_CODE.md.
- [ ] 6. Finish: tests, ask_check.py, 10 voice recordings (voice_ui_check), demo_check --times 2, commit, simple report.

## Round 2 (from CHANGES_ROUND2.md) — next session: continue from the first unticked item
- [x] 0. Checkpoint commit before round 2
- [x] R2-0. Data packs: farm_data_real imported (old files in data/_old_samples/); Paddy Doctor photo matcher built (soil pack not provided)
- [x] R2-1. My Farm starts empty ("Add crop" only); demo crop only via hidden demo panel (/demo/load-crop)
- [x] R2-2. Add crop flow: search (rapidfuzz, Tamil/English/Tanglish, first letter), best-for-your-land row, place asked once, acres or cents, planted? → date / days ago / stage, sown vs transplanted
- [x] R2-3. Crop cards with real photos (17 Wikimedia Commons photos, 19–58 KB each, credits in frontend/public/crops/CREDITS.md, About page)
- [x] R2-4. Crop detail page: today (tick, Listen, why) / missed + catch-up / next 7 days by day / stage timeline / this crop's alerts; basic crops: timeline + facts + note
- [x] R2-5. Crop health follow-ups: classifier after each answer (background, temp 0, strict JSON), followups table, card on My Farm after 2 demo days, reply into the same chat; demo_check steps 7–8
- [x] R2-6. Professional UI pass (type scale, 1 px borders, lucide icons only, colour rules, compact Claim pill) + 36 screenshots in docs/screenshots/round2/
- [x] R2-7. 54 tests pass, demo_check --times 2 ALL PASSED (8 steps), README demo script + NEEDS_FROM_YOU updated, committed (not pushed)

## Round 2 — R2-7 finish (done)
- 54 backend tests pass; frontend type check passes; `demo_check --times 2`: all 8 steps passed both times.
- Timings (run 1 / run 2): speech→text 2.1 / 3.3 s; Ask turns 0.1–1.6 s to the first words; leaf photo 23 / 42 s; leaf-spot question (2 turns) 28 / 36 s in total; follow-up classifier 1.3–2.4 s in the background. Earlier today speech→text took 7–17 s while the Mac was swapping (6 GB swap, 11 % memory free) — the first voice call after a pause is slow when memory is tight.
- Photo check on the 100 held-out Paddy Doctor photos: the photo search put the right label first for 88/100; the full answer with the Gemma check was 23 correct, 77 "not sure", 0 wrong (Gemma said UNSURE 64 times, 57 of them on a correct match). Safe, but too cautious — the main thing to improve.
- README demo script rewritten for Round 2; NEEDS_FROM_YOU lists the dose check (verified=no), your village soil values, your leaf photos and voice notes (all skipped for now, as asked).

## Round 2 — R2-6 professional UI (done)
- One type scale everywhere (body 15 px, Tamil line-height 1.55, secondary 13, card titles 16, page titles 20, stat numbers max 28), 1 px #E5E7EB borders, 12 px corners, no shadows or gradients, 44 px buttons. All emojis replaced by lucide icons (weather too); one icon line width (1.75), 20 px in cards, 22 px in the tab bar.
- Colours: green only for main buttons, active tab, progress and selected states; amber for warnings (also falling prices); red only for the Claim pill and danger (titles that were red/green are now dark). Claim is a compact red "Claim / இழப்பீடு" pill in the top bar; the app name hides below 380 px so the bar never overlaps. Long alerts are cut to 3 lines and only the first 2 show ("Show N more"). "AI" appears only on the About page.
- Screenshots: 9 screens × 390×844 and 360×800 × Tamil and English (36 JPEGs, made with the installed Chrome in headless mode). Tamil wraps everywhere checked.

## Round 2 — R2-5 crop health follow-ups (done)
- After each Ask answer, Gemma (temperature 0, strict JSON) decides in the background whether the farmer reported a crop problem; price questions skip it. Real runs: "பழுப்பு புள்ளிகள்" / leaf folder / tomato yellowing → problem; price, PM-Kisan, sowing time → not a problem (1.3–2.4 s each, the answer is never slowed). Numbers are stripped from the model's short summary.
- New `followups` table (same chat + crop not repeated within 2 days). Two demo days later a card at the top of My Farm asks "How is the crop now?" with Better / Same / Worse, Reply and Dismiss. Reply opens the same Ask chat with the original problem shown as a grey line; Worse/Same → send a photo + officer / KVK / 1551 (any dose still only through the dose engine), Better → keep checking. Ask still never reads My Farm data.
- Tests: problem → follow-up; general → none; due after 2 skipped days → card; reply → answered; dismiss. demo_check now has 8 steps (new order) and passed.

## Round 2 — R2-4 crop detail page (done)
- Tap a crop card → its page: header (photo, day, stage, days to harvest, Listen), this crop's alerts, Today (tick boxes saved on the server and still shown after ticking), Missed with catch-up advice or "Nothing missed", Next 7 days grouped by date, stage timeline bar (current stage highlighted, estimated stages marked), full schedule on demand.
- Rain/wind-moved tasks say why in words ("Moved to 20 Dec because rain is expected…"). Basic-plan crops (e.g. blackgram) show the timeline, facts from crops.csv with source + "not yet checked" tag, and "Detailed daily plan available for paddy; basic plan for this crop."

## Round 2 — R2-3 crop photos (done)
- 17 real crop photos from Wikimedia Commons (CC0 / CC BY / CC BY-SA / public domain only), found through the free Commons API, each checked by eye (growing plants, no seed piles or drawings), 400 px wide, all under 60 KB (total ~640 KB). Author, licence and link for each are in `frontend/public/crops/CREDITS.md`; a new About page says "Photo: Wikimedia Commons" and links to it. A plain leaf placeholder shows if a photo is missing.
- Crop cards show the photo, Tamil + English names, acres, village, day + stage, progress and the next task with its day.

## Round 2 — R2-1/R2-2 My Farm empty + Add crop (done)
- My Farm opens empty with one "Add crop" button. Add crop asks one thing per screen with a back button: crop (search with live suggestions; "nel", "ulundu", "நெ", "M" and typos like "groundnt" all work), place (only the first time), land (acres or cents, 100 cents = 1 acre), planted or not; then the planned sowing date, or when it was planted (date / days ago / pick the stage; transplanted dates add the nursery days).
- Tasks now show a "why" line (the threshold if the data gives one with a number, otherwise what to look for, otherwise the stage) and catch-up advice for missed tasks from if_missed / late_until_day. Tested in the browser at 390 px; 51 tests pass.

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

## Round 2 — R2-0 data packs (done)
- Real data pack (`farm_data_real/`) copied into `data/` (old samples + empty templates kept in `data/_old_samples/`). Importer keeps every extra column; `backend/app/refadapt.py` fills the fields the engines use from the new column names (ETL → threshold, bio + cultural control → IPM, stages → day range, `owns_land` → owner rule, sowing month text → month numbers). New `crop_stages.csv` and `inputs.csv` (input names only, no nutrient values). Loaded: 17 crops, 61 stages, 29 calendar tasks, 32 pesticide uses, 9 pests, 5 schemes, 97 glossary words (+25 team-draft words kept as sample), 11 knowledge pages (cited by their `Source:` line). Soil, fertiliser %, weather rules, mandi still SAMPLE.
- Dose engine: bio options first; Trichogramma egg cards (`bio_release`) and zero-dose seed-treatment rows are "not a spray" (total for your acres, no per-tank amount); label ranges shown, calculated with the minimum; empty or 0 waiting days → "Waiting period not stated on label – ask Agri officer". Tamil threshold/IPM lines come from the Tamil calendar check tasks / Tamil bio product names in the same data (the pack has no Tamil ETL column); where neither exists the English text is shown. Fertiliser: calendar's fixed kg/acre → new test passes (N 60.7, P2O5 20.2, K2O 20.2 per acre). Claim rules: real deadlines (72 h), documents, photos, relief note + 14447 merged over the sample task list (still labelled sample).
- Photo matcher (DINOv2-small): 200 photos per class in the index, 20 per class held out (`data/test_sets/paddy_doctor_holdout.csv`). Matching alone: 88/100 held-out photos right. A match counts only when 4 of the 5 nearest photos agree AND Gemma's photo check agrees; otherwise "not sure → agriculture officer / 1551". Held-out photos come from the same Paddy Doctor fields, so real farmer photos will do worse — your own test photos are still needed.

## Speed + fixed texts (after Phase 9, 18 Dec)
- Decision: keep `gemma4:e4b` (no switch). Gemma stays loaded (`LLM_KEEP_ALIVE=-1`, Ollama shows "Forever"); speech-to-text and Tamil voice are never unloaded (`KEEP_LOADED`). Warm-up at backend start (~17–25 s: Gemma, interpreter, Tamil voice, one real speech-to-text run — its first run alone takes ~10 s); the app shows "தயாராகிறது…" until done (`GET /health` → `ready`). On this 16 GB Mac macOS still moved the idle speech model to swap (16 s on the next question), so a tiny keep-warm run every 20 s when idle keeps it in memory (now 0.7–3.5 s).
- All fixed sentences (questions, read-backs, photo requests, safety lines, errors, claim and alert texts) now come from `frontend/src/i18n/ta.json` / `en.json` → `bot.*` via `backend/app/texts.py`; a test fails if a Tamil sentence is written in Python. Dose and fertiliser answers are written fully by code (every line is a dose or safety line). Disease answers: code-written first line ("புகைப்படத்தில் … போல் தெரிகிறது") + Gemma explanation + code-written safety lines (officer/1551, new photo in 5 days) — the "புகைலில்" misspelling is gone. Interpreter no longer rewrites the whole question (unused) and its instructions are cached: 5–7 s → 2.5–3.5 s.
- Ask timings (`backend/scripts/ask_latency.py`, warm): first words 0.0–0.9 s on every path; voice starts 0.1–1.0 s (long sentences are spoken in short pieces, clips are sent while Gemma is still working). Real content: code-written answers 0.0–0.4 s; photo first reply 4.7 s; disease 8.3 s, general 12.1 s, photo answer 7.7 s (until then the fixed "சரி, பார்க்கிறேன்." line is shown and spoken). `demo_check --times 2`: all 6 steps passed twice; 45 tests pass.

## Known limits / open points
- Answers Gemma has to understand or explain still need 5–12 s for real content (interpreter ~3 s + Gemma's first sentence ~5 s on 16 GB with e4b).
- Photo diagnosis can only say "not sure → officer / 1551" until `build_photo_index` is run. Paddy Doctor images are now in `data/paddy_doctor/` (5 classes, ~6,400 images, 494 MB — more than the ~100 per class in the spec; not deleted). Not tracked by git.
- General answers sometimes quote odd knowledge text (e.g. "நாள் H-12-H-8", once a cotton passage for a paddy question) — sample knowledge files; check when the real TNAU pages arrive.
- All reference data is still the SAMPLE set (badges shown) until your real files arrive.
- Phone microphone/GPS need a secure page: see README "On a phone".

## Next
- Fill the real data files in `NEEDS_FROM_YOU.md`, run `import_all`, then `build_photo_index`, `eval_photos`, `eval_voice` with real clips.
