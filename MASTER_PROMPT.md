# MASTER DEVELOPMENT PROMPT — Tamil Farming Assistant (Hackathon Build)

Paste everything below into a fresh Claude Code session. It is the single source of truth.

---

## 0. HOW YOU (CLAUDE CODE) MUST WORK WITH ME

- I am a beginner. Before each major component, explain in simple words what you are building and why.
- **Build ALL phases in section 15 continuously, in order, without stopping for my approval.** After each phase: run its tests, fix failures, commit to git, write a 3-line progress note in `PROGRESS.md`, then move straight to the next phase.
- **Only stop and ask me if you are truly blocked** (e.g., a gated model I have not accepted, a missing password/token, a decision that changes the architecture). Otherwise keep going.
- **Keep a live file `NEEDS_FROM_YOU.md`** at the project root. The moment you discover something only I can do or provide (accept a model licence, download a dataset that needs login, fill a data template, record voice notes, take test photos, free disk space), add it there as a checkbox with exact simple instructions and where to put the file. Print the current list in chat at the start, and every time you add to it. Continue building with clearly labelled placeholder rows (`verified=no`, "SAMPLE") until my real data arrives; when I drop real files in `/data`, re-run the importer.
- Start with Phase 0: check my machine (chip, RAM, free disk — warn me if free disk < 20 GB), then continue.
- **Never use paid APIs or paid AI.** Only open-source models running locally, plus the free no-key services listed in section 5.
- **Never invent facts, doses, prices, scheme rules or deadlines.** Facts come only from the data files in section 7. If a data file is missing, show "data not loaded" — never make values up.
- **Sample/demo data must be clearly labelled** in the UI ("Sample data") and in the file name (`*_sample.csv`).
- Do not claim a model or integration works until you have run it and shown me the output.
- Do not add features that are not in this document. Do not change the architecture without asking me.
- Keep the app working after every phase. Commit to git after every phase.
- Speed: you have about 2 days. Prefer simple working code over perfect code. Never leave the app broken between phases.
- Never hardcode secrets. Use `.env` (in `.gitignore`) and provide `.env.example` with placeholders only.

---

## 1. PROJECT SUMMARY

**What it is:** A Tamil-first farming assistant for Tamil Nadu farmers. It tells a farmer what to grow, what to buy, what to do each day, answers any farming question by voice or text, and guides them step by step through a disaster crop-loss claim.

**Who it is for (one role: Farmer):**
- New farmers: have land, want to start, don't know where to begin.
- Existing farmers: already growing crops, need daily guidance, alerts and answers.

**Problem:** Correct doses, soil data, waiting periods and relief rules exist in government sources but never reach the farmer in a usable form. Farmers rely on pesticide dealers. Existing apps are English-first, need typing, and let AI guess numbers.

**Core principle (say this everywhere):**
> Facts come from government data. Numbers come from code. AI only handles language, reasoning and images. The AI never invents a dose, price, deadline or disease name.

**Hackathon judging (design for this):** Live demo 30%, Innovation & AI use 20%, Impact 20%, UX (Tamil, mobile) 15%, Pitch 15%.

**Demo scope:** Paddy only, 2 districts: Thanjavur and Tirunelveli. One crop done deeply.

---

## 2. HARD CONSTRAINTS

**0. DISK BUDGET — only ~20 GB free on my Mac. This is strict.**
- Check free disk (`df -h ~`) before every download/install. **Never let free space drop below 8 GB** (macOS needs it for swap). If a download would cross that line, stop and add it to `NEEDS_FROM_YOU.md`.
- Check `ollama list` first. Use **only `gemma4:e4b`** (pull it only if missing). Do **not** pull `gemma4:e2b` or any other LLM. If e4b proves too slow/heavy and we must switch, run `ollama rm gemma4:e4b` **before** pulling `gemma4:e2b`.
- Do **not** download: Indic Parler-TTS, bge-m3, Playwright/Chromium, Whisper models larger than `base`, any extra datasets.
- One Python virtual environment only; run `pip cache purge` and `npm cache clean --force` after installs.
- Paddy Doctor: keep only the 5 classes we use × ~100 images each; delete the zip and all other images after extracting.
- Target total new disk use for the whole project: **≤ 8 GB** (excluding gemma4:e4b). Report actual usage in `PROGRESS.md` after Phase 0 and at the end.

1. **Free + open source only.** All AI runs locally on my laptop (MacBook, 16 GB unified memory). Check chip with `uname -m` in Phase 0.
2. **Tamil first, English second.** Every screen in both languages.
3. **Very simple, very usable.** A farmer with little reading or phone experience must be able to use it. See UX rules, section 10. If a feature makes a screen cluttered, simplify it.
4. **Works with weak internet:** schedule, alerts, saved answers and saved audio still show when offline.
5. **Safety rules (section 11) are written in code, not left to the AI.**

---

## 3. APP STRUCTURE

### First launch
One screen, two big buttons: **"தமிழ்"** and **"English"**. Saved; changeable any time from a language button in the top corner.

### Navigation
Bottom bar with **4 tabs**: **My Farm · Ask · Weather · Mandi**.
A **red "Disaster Claim" button** is visible at the top of every tab.

### Independence rules
- **Ask does NOT read My Farm.** It is a standalone chat.
- **Mandi reads only the crop list from My Farm** (to pin "My crops" at the top).
- **Schemes card** (inside My Farm) may use district/crop/acres from My Farm.
- **Disaster Claim** is standalone (asks its own questions).

---

## 4. FEATURE SPECIFICATIONS

### 4.1 My Farm

**Setup (4 screens, big buttons, voice allowed on each):**
1. District → Village (picks village soil row + lat/lon for weather)
2. Crop (one or more; demo: paddy; each crop gets its own card)
3. Acres
4. "Have you already planted?" → **No** = New farmer path · **Yes, ___ days ago** = Existing farmer path

**New farmer path:**
1. **Suitability card** (code decides colour, AI explains in Tamil):
   | Check | Compare | Result |
   |---|---|---|
   | pH | village pH vs crop pH range | OK / slightly off (lime/gypsum) / far off |
   | Salinity EC | village EC vs crop tolerance | OK / warning / not suitable |
   | Soil type | district soil texture vs crop preference | OK / warning |
   | Water | farmer answers: borewell / canal / rain only vs crop need | OK / not suitable |
   | Season | current month vs sowing window | OK / "best sown in…" |
   | N, P, K | low/medium/high | changes fertiliser amount only, never blocks |
   Result: **Green** good fit · **Yellow** possible with fixes (list fixes) · **Red** not recommended + 3 best-scoring alternative crops.
   Label: "Village average soil. Test your own field for exact values."
2. **Shopping list** (only main inputs, no machines): seeds (seed rate × acres), fertiliser **bags** (section 8.2), organic manure / bio-fertilisers (from crop master). **Pesticides are NOT pre-bought**: show "Buy only when the app tells you."
3. **Proceed → schedule from Day 1.**

**Existing farmer path:**
Extra questions: variety (sets duration), sowing/transplant date, method (transplanted/direct-sown), tick list of key tasks already done, optional photo.
**Proceed → Crop status screen:** day + stage with progress bar to harvest; **missed tasks** ("late but still OK this week" / skipped); **next 7 days**; **watch out at this stage** (pests, with "check by photo" button that opens Ask); **still needed** inputs only; soil card; today's price chip.

**Schedule & reminders:** `crop_calendar` + sowing date → dated tasks. Each task has a window (due_from, due_until, late_until) and a weather condition. Catch-up logic: inside window = "do now"; late but allowed = "still OK this week"; too late = skip & adjust.
**Pesticide tasks in schedule:** fixed-input tasks (e.g., seed treatment) show product + amount for the farmer's acres. Pest sprays appear as **check tasks**: "Day 45: check for leaf folder. If damage is above the TNAU threshold → spray [product] at [ml/tank], [N] tanks, wait [N] days before harvest." Buttons: "Problem found" (shows dose card) / "No problem".

**Alerts (top of My Farm + phone notification):** levels Red (urgent), Yellow (task today), Green (info). Each alert card: **🔊 Listen** (saved audio) · **tap card → Investigate screen** (hourly rain/wind chart, why, what to do instead, source) · **🎤 Ask about this** (opens a chat preloaded with this alert's data) · **✅ OK / ⏰ Later**.

**Schemes card (bottom of My Farm):**
- **All schemes:** list with name, benefit, who can apply, documents, last date, where to apply, official link, 🔊 Listen. Filters: subsidy, insurance, loans, machinery, organic. Visible even without setup.
- **Schemes for you:** if My Farm is set up, rule-based match using district/crop/acres + up to 3 quick questions (e.g., owner or tenant) with a "why you qualify" line.

### 4.2 Ask (standalone chat)

- ChatGPT-like chat. **Type or hold-to-speak.**
- **Same language in and out:** spoken/typed Tamil (or Tanglish) → Tamil reply; English → English reply. (Independent of app language setting.)
- **Text streams word by word; voice starts after the first sentence** (sentence-by-sentence TTS queue). **🔊 Replay** (saved audio, instant) and **⏹ Stop** under every answer. Auto-voice ON when the user spoke; Listen button when the user typed. 🔇 mute toggle.
- **Investigates like an expert:** asks only what is missing, **one question at a time, max 3**, remembers what was said earlier in the chat. Shows small step ticks ("✓ Checked photo ✓ Searched TNAU").
- **Asks for a photo when useful** (shows 📷 button) and **must use it** in the answer, naming what it saw.
- **Read-back before any dose or money answer:** "நீங்க கேட்டது: … சரியா?" [✅ Yes] [✏️ Fix].
- **Source under every factual answer.** "Not sure" allowed → points to agriculture officer / Kisan Call Centre 1551.
- Required info per question type:
  | Type | Must know first |
  |---|---|
  | Disease/pest | crop → photo or symptoms → crop age |
  | Pesticide dose | crop → pest → acres → tank size |
  | Fertiliser | crop → acres → crop age |
  | When to spray | crop → place (for weather) |
  | General | nothing |
- **"I bought this, how much do I use?"**: photo of bottle/packet → vision model reads chemical name + strength + formulation from label → ask crop, pest, acres, tank → check approved-use table → **approved:** dose card (ml or g per tank, number of tanks, total, waiting period) · **not approved:** "Don't use it for this. Here is what is approved." · **unreadable:** ask clearer photo or typed name.
- **"My crop looks like this, I don't know what to do"**: ask close-up + whole plant photo + crop age → diagnosis (section 6.4) → answer in this order: what it is & why · what to do today · organic/bio option first · chemical option only if needed with exact dose card · prevention · "send a new photo in 5 days" → if unsure: top 2 possibilities + officer/1551.

### 4.3 Weather

- Today + 7 days for the village: temperature, hourly rain chance, rain mm, wind, humidity, plus farm alert lines.
- Open-Meteo, fetched **per village** at 05:00 daily, refresh every 3 h, re-fetch on app open if cache > 1 h.
- Weather rules (thresholds come from `weather_rules.csv`, marked VERIFY until confirmed from TNAU):
  | Task | Example rule | Alert |
  |---|---|---|
  | Spray | rain prob > 60% within 12 h OR wind > 15 km/h | don't spray; suggest next window |
  | Fertiliser | heavy rain within 24 h | wait |
  | Irrigation | > 10 mm rain expected | skip watering |
  | Harvest | rain in next 3 days | harvest before |
- Blocked task → moved to next suitable day + notification. Daily alerts use **Tamil/English templates + pre-generated audio (no LLM call)**.
- **Demo controls (hidden, long-press logo):** "Simulate rain tomorrow" toggle, "Skip to next day ⏩", "Skip to Day N".

### 4.4 Mandi (sample data)

- Modal/min/max price per quintal; also shown **per kg**.
- **My crops pinned at top** (if My Farm set up): today's price, change vs yesterday, "good day to sell?" line.
- **All crops below:** searchable, filter by district/market. Tap a crop → price in each nearby market, 14-day trend line, min/max/modal.
- Trend ("rising N days") and best-market-after-transport are computed in code. Label everywhere: **"Sample data — production would use Agmarknet/eNAM."**

### 4.5 Disaster Claim (red button)

Conversation, **one question at a time**, speak or type (or tap Yes/No/Don't know). If the farmer spoke, every reply is shown as text **and read aloud in Tamil** (Replay/Stop).
1. **"What happened?"** — farmer explains in own words; AI extracts crop, acres, cause, date.
2. **Only missing questions:** village & district · survey number · date of event · insured under PMFBY (Yes/No/Don't know) · crop loan from bank? Never ask twice.
3. **Guided photos (4):** whole field · damage close-up · field corner with landmark · other damage. AI checks each (blurry? damage visible?) and stores GPS + time.
4. **Report:** one page, Tamil + English, name, village, survey no., crop, acres, cause, date, photos → Download PDF, Share (WhatsApp share sheet).
5. **To-do list** generated by code from `claim_rules.json` (path: insured & < 72 h / insured & late / not insured): each task has ☐ tick (mark completed → moves to bottom with date), 🔊 Listen, **Need help?**, reminders. Includes 72-hour countdown timer, one-tap **Call 14447** with an on-screen script (survey no., crop, acres, date), docket-number field, surveyor-visit reminder, VAO/AAO visit, documents list (chitta/adangal, Aadhaar, bank passbook), relief >33% note showing the latest amount from the data file (never a promised figure).
6. **"Need help?" — "நான் பேசினேன், அவங்க இப்படி சொல்றாங்க"**: farmer speaks/types what an office told them → AI explains simply, says next step, and **updates the to-do list** (adds/edits tasks). Examples to handle: "not insured", "bring adangal", "surveyor will come", "damage below 33%", "call later / no answer", unknown → "Ask the Assistant Agriculture Officer" + script.
- Disclaimer on report and screen: "This is not an official assessment. Only the government survey and insurance surveyor decide payment."

---

## 5. TECHNOLOGY (ALL FREE / OPEN SOURCE)

### 5.1 Stack
| Layer | Choice | Why |
|---|---|---|
| Frontend | React + Vite + TypeScript, Tailwind CSS, shadcn/ui components, lucide-react icons, react-i18next, Zustand, TanStack Query, Recharts, vite-plugin-pwa | Fast, mobile-first PWA, easy i18n |
| Backend | Python 3.11 + FastAPI + Pydantic + SQLModel (SQLite) + APScheduler | Python is needed for the speech/vision models |
| Local LLM runtime | Ollama (localhost:11434) | Free, simple REST API, function calling |
| Streaming | Server-Sent Events (text tokens + sentence audio URLs) | Text and voice together |
| Audio | Browser MediaRecorder → backend ffmpeg → 16 kHz mono WAV | Model input format |
| PDF | Printable HTML report page with bundled Noto Sans Tamil + a "Download PDF" button that uses the browser's own print-to-PDF (`window.print()` with print CSS) | Tamil renders correctly; no extra Chromium download (ReportLab-style libraries break Tamil) |
| Knowledge search | **BM25 keyword search** (`rank_bm25`) over ~30 bilingual knowledge files, plus topic tags (crop, pest_id). The interpreter produces an English query; results return both Tamil and English text | Tiny corpus; no embedding model needed (saves disk and RAM) |
| Fuzzy matching | rapidfuzz | Glossary correction |
| Auth | **None for the hackathon** — single local profile on device. (Later: phone OTP.) | Keep demo simple |
| Hosting | Run locally on laptop; phone connects over same Wi-Fi (or laptop browser in mobile view) | Models are local |

### 5.2 AI models (verify each in Phase 0 and show me it running)
| Job | Model | License / access | Notes & fallback |
|---|---|---|---|
| LLM: understanding, agent/tool calling, replies, vision (label reading, diagnosis double-check) | **Gemma 4 E4B** via Ollama: `ollama pull gemma4:e4b` (needs Ollama ≥ 0.20) | Apache 2.0 | ~9.6 GB. Set `num_ctx` 8192 (default is small). Benchmark it in Tamil in Phase 0 (speed + RAM) and tell me. Switch to `gemma4:e2b` only per the disk rule in section 2 (remove e4b first). |
| Tamil speech → text | **ai4bharat/indic-conformer-600m-multilingual** via `transformers` `AutoModel.from_pretrained(..., trust_remote_code=True)`, call `model(wav, "ta", "ctc")` | MIT. **Gated on Hugging Face** — I must log in and accept terms; use `HF_TOKEN` | 16 kHz mono. Also check the model page note recommending AI4Bharat "Indic-Transcribe"; if it is open and easy to run, compare both and tell me. |
| English speech → text + language detection | **faster-whisper** (`base` only) | MIT | Detect language first; `ta` → IndicConformer, `en` → Whisper. Also: the mic button defaults to the app language, so detection is only a check |
| Tamil text → speech | **facebook/mms-tts-tam** (transformers VITS, small) | CC-BY-NC 4.0 (non-commercial; OK for hackathon — tell me) | Fast; sentence-by-sentence. Fallback: browser `speechSynthesis` |
| English text → speech | `facebook/mms-tts-eng` (small) | CC-BY-NC 4.0 | Fallback: browser `speechSynthesis` |
| Image embeddings (photo match) | **facebook/dinov2-small** | Apache 2.0 | Precompute reference embeddings once |

Not used (disk budget): Indic Parler-TTS, bge-m3, Playwright.

**Memory plan (16 GB RAM, MacBook Air):** load ASR, TTS and DINOv2 lazily; unload any model idle > 5 min; set Ollama `keep_alive` to 10m. Measure and report RAM use and answer time in Phase 0.

### 5.3 Free external services (no key, no cost)
| Service | Use | Note |
|---|---|---|
| Open-Meteo forecast API | weather | free for non-commercial use, no key; cache per village |
| Hugging Face Hub | model downloads | free account; accept gated model terms |

No other external APIs.

---

## 6. AI DESIGN

### 6.1 Speech pipeline
1. Record (hold-to-speak) → upload → ffmpeg 16 kHz mono WAV.
2. faster-whisper language ID → Tamil → IndicConformer; English → faster-whisper transcript.
3. **Glossary correction:** fuzzy-match transcript words against `glossary.csv` local terms (rapidfuzz, threshold 85) → replace with canonical form.
4. **Interpreter (LLM, small prompt):** messy local Tamil/Tanglish → standard Tamil + JSON `{crop, problem, need, acres, tank_l, crop_age_days, place}` (null if unknown). Glossary rows relevant to the text are injected into the prompt.

### 6.2 Ask agent (Gemma 4 function calling)
**Tools (Ask only):** `search_knowledge(query)`, `request_photo(reason)`, `diagnose_photo(image_id, crop)`, `read_label(image_id)`, `calc_dose(crop, pest, chemical, acres, tank_l)`, `calc_fertiliser(crop, acres, crop_age_days)`, `get_weather(place)`, `get_mandi(crop, market?)`, `find_schemes(filters)`.
**System prompt rules (enforce in code too):**
- Reply in the user's language; short sentences; everyday spoken Tamil; keep farmer English words (tank, spray, urea, acre); repeat key numbers.
- Never state a number, dose, price, date or disease that did not come from a tool result.
- Ask at most 3 clarifying questions, one at a time; never ask what the user already said.
- If a photo exists, mention what is visible in it.
- Before dose/money answers, produce a read-back object `{summary}` → UI shows Yes/Fix.
- Always attach `sources[]` from tool results.
- If tools return low confidence or nothing: say not sure + officer/1551.
- Temperature 0.2 for tool steps.

### 6.3 Reply streaming
LLM tokens → SSE to UI; on sentence end (`. ? ! ।` or newline) → TTS → save `audio/{msg_id}_{n}.wav` → SSE event with URL → UI plays queue in order. Replay re-plays saved files.

### 6.4 Photo diagnosis
1. Quality check (blur via Laplacian variance, size, mostly-green/leaf check) → retake prompt.
2. DINOv2 embedding → cosine top-5 against Paddy Doctor reference embeddings → weighted vote.
3. Gemma 4 vision verifier: given the photo + top-3 candidate labels + their TNAU symptom text → must answer one of the candidates or `UNSURE` (JSON).
4. Confidence gate: retrieval and verifier agree & top similarity ≥ threshold (tune in Phase 6) → answer; disagree → one distinguishing question or show top 2; else UNSURE.
5. Show the 3 matching reference photos ("Matched with these verified photos") + TNAU link.

### 6.5 Learning loop (store only)
Save: glossary corrections (heard X → meant Y), alert OK/Later taps, 5-day follow-up photo results. Simple tables; no training needed during the hackathon.

---

## 7. DATA — WHAT, WHERE FROM, HOW TO IMPORT

All data lives in `/data`. Every CSV has a `source_url` column and a `verified` column (`yes` only after a human checked it against the source). Import with `python -m backend.scripts.import_all`, which validates schemas, rejects bad rows, and prints a report. The UI shows "unverified" badges for rows with `verified=no`.

| File | Columns (minimum) | Source (manual collection; no automated scraping) | Demo scope |
|---|---|---|---|
| `crops.csv` | crop_id, name_en, name_ta, variety, duration_days, seed_rate_kg_per_acre, npk_kg_per_ha (n,p,k), ph_min, ph_max, ec_max, soil_pref, water_need, sowing_months, organic_inputs, source_url, verified | TNAU Agritech crop production guide (agritech.tnau.ac.in) | Paddy, 3–4 varieties |
| `crop_calendar.csv` | crop_id, method, task_id, task_en, task_ta, due_from_day, due_until_day, late_until_day, if_missed, weather_condition, input_id, qty_per_acre, unit, is_check_task, pest_id, source_url, verified | TNAU paddy package of practices | ~25 tasks |
| `soil_village.csv` | district, village, lat, lon, n, p, k, ph, ec, oc, n_rating, p_rating, k_rating, year, source_url, verified | Soil Health Card data — Tamil Nadu village-wise dataset (dataful.in/datasets/24086) or soilhealth.dac.gov.in nutrient dashboard | Thanjavur + Tirunelveli villages |
| `district_soil.csv` | district, dominant_texture, notes, source_url, verified | TNAU Agritech soil pages | 2 districts |
| `soil_adjustment.csv` | nutrient, rating, factor, source_url, verified | TNAU soil-test-based fertiliser rules | N, P, K × L/M/H |
| `fertilisers.csv` | product, n_pct, p2o5_pct, k2o_pct, bag_kg | Standard values (Urea 46-0-0 45 kg; DAP 18-46-0 50 kg; MOP 0-0-60 50 kg) | 3–5 products |
| `pesticide_use.csv` | crop_id, pest_id, chemical, formulation, dose_ai_g_per_ha, dose_form_per_ha, unit(ml/g), water_l_per_ha, waiting_days, type(insecticide/fungicide/bio), combination_allowed, source_url, verified | CIB&RC "Major Uses of Pesticides" PDFs (ppqs.gov.in) + TNAU crop-wise approved list (agritech.tnau.ac.in crop_protection PDF). Extract with pdfplumber, then **human-verify every row** | 10–15 paddy rows |
| `pests.csv` | pest_id, crop_id, name_en, name_ta, local_names, type, symptoms_en, symptoms_ta, threshold_text, ipm_bio_options, stage_days_from, stage_days_to, paddy_doctor_label, source_url, verified | TNAU crop protection pages | 8–10 problems |
| `pest_weather_rules.csv` | pest_id, condition (e.g., humidity/temp ranges), alert_en, alert_ta, source_url, verified | TNAU advisories | 3–4 rules |
| `weather_rules.csv` | task_type, rule_json, alert_en, alert_ta, source_url, verified | TNAU guidance (example thresholds marked verified=no) | 4 rules |
| `knowledge/*.md` | one file per topic, front-matter: title, lang, source_url | Manually saved text of ~20–30 TNAU pages (paddy pests, diseases, nutrients, water management, harvest) in Tamil + English | ~30 files → chunk + BM25 index |
| `paddy_doctor/` | images in class folders | Paddy Doctor dataset (paddydoc.github.io; IEEE DataPort; Kaggle "paddy-disease-classification"). Use the small split (~322 MB) | 4–5 classes × ~100 images as references |
| `glossary.csv` | local_term, standard_ta, english, category, region, source, verified | TNAU Tamil pages + collected voice notes | 50–100 rows |
| `mandi_sample.csv` | date, market, district, commodity, variety, min_price, max_price, modal_price | **Generated sample** in Agmarknet format; filename and UI say "sample" | 3 crops × 5 markets × 14 days |
| `markets.csv` | market, district, lat, lon | Manual | 5 markets |
| `schemes.csv` | scheme_id, name_en, name_ta, benefit_en, benefit_ta, category, eligibility_json, documents, last_date, where_to_apply, official_url, verified | Tamil Nadu Agriculture Department / Uzhavan pages, PMFBY | 5 schemes |
| `claim_rules.json` | paths (insured_on_time, insured_late, not_insured), tasks per path (id, text_en, text_ta, help_tips), deadlines_hours (72), helplines ({pmfby: "14447", kcc: "1551"}), relief_threshold_pct (33), latest_relief_note + GO link, sources | PMFBY operational guidelines / insurer claim pages; latest Tamil Nadu relief Government Order | 3 paths |
| `contingency/*.md` | district contingency measures by disaster & crop stage | ICAR-CRIDA District Agriculture Contingency Plans (Thanjavur, Tirunelveli) | 2 districts |
| `i18n/ta.json`, `i18n/en.json` | all UI strings, same keys | Written by us | all screens |
| `test_sets/voice/*.wav + labels.csv` | audio, expected_text, expected_intent, region | Team collects 30 WhatsApp voice notes from 4 regions | 30 clips |
| `test_sets/photos/*.jpg + labels.csv` | image, expected_label | Team's own photos (not from Paddy Doctor) | 20 photos |

**Fonts:** Noto Sans Tamil + Noto Sans (OFL) bundled locally.

Create `/data/README.md` describing every file, how to fill it, and its source. Create **empty templates with headers** for every CSV in Phase 2 so the team can fill them in parallel.

---

## 8. DETERMINISTIC ENGINES (PLAIN CODE, UNIT-TESTED)

8.1 **Dose calculator** (`calc_dose`)
- Reject if (crop, pest, chemical) not in `pesticide_use.csv`.
- `ha = acres × 0.4047`
- `per_litre = dose_form_per_ha / water_l_per_ha`
- `per_tank = per_litre × tank_l` (round to 1 decimal ml/g)
- `total_water = water_l_per_ha × ha`; `tanks = ceil(total_water / tank_l)`; `total_product = dose_form_per_ha × ha`
- Always return `waiting_days`, `source_url`, "use a measuring cup", no mixing unless `combination_allowed`.

8.2 **Fertiliser calculator** (`calc_fertiliser`)
- Recommended N, P₂O₅, K₂O per ha from `crops.csv` × soil factor from `soil_adjustment.csv` (by village rating) × ha.
- `DAP = P2O5 / 0.46`; `N_from_DAP = DAP × 0.18`; `Urea = max(0, N − N_from_DAP) / 0.46`; `MOP = K2O / 0.60`
- Bags = ceil(kg / bag_kg). Split doses per `crop_calendar`.

8.3 **Suitability score** — section 4.1 table; each check returns ok/warn/fail + reason key; overall colour = worst result (fail→red, warn→yellow). Alternatives = run on other crops, top 3.

8.4 **Schedule generator + catch-up** — section 4.1.

8.5 **Weather rules engine** — section 4.3; runs at 05:00 and after each refresh; reschedules blocked tasks.

8.6 **Mandi** — per-kg conversion, consecutive-day trend, best market = modal − transport estimate (distance × ₹/km from config).

8.7 **Scheme matcher** — evaluates `eligibility_json` rules.

8.8 **Claim path engine** — chooses path from answers + hours since event; builds task list from `claim_rules.json`; applies "Need help?" updates via an allowed set of task operations (add/complete/edit) returned by the LLM as JSON and validated in code.

---

## 9. DATABASE (SQLite via SQLModel)

`profile`(id, language, district, village, created_at)
`farm_crop`(id, crop_id, variety, acres, method, sowing_date, water_source, status)
`task_instance`(id, farm_crop_id, task_id, due_date, status[pending/done/skipped/moved], moved_reason)
`alert`(id, level, type, text_key, data_json, audio_path_ta, audio_path_en, created_at, status[new/ok/later])
`chat`(id, created_at) · `message`(id, chat_id, role, text, lang, audio_paths_json, sources_json, created_at)
`photo`(id, path, lat, lon, taken_at, quality_ok, purpose)
`diagnosis`(id, photo_id, top_labels_json, verifier_label, confidence, final_label)
`claim`(id, crop, acres, cause, event_at, district, village, survey_no, insured, loanee, path, docket_no, report_pdf_path, status)
`claim_task`(id, claim_id, task_key, text, status, completed_at, reminder_at)
`glossary_correction`(id, heard, meant, region, created_at)
`weather_cache`(village_key, fetched_at, json)
Reference data (crops, calendar, soil, pesticide_use, pests, schemes, mandi, glossary) loaded from CSV into read-only tables.

---

## 10. UI / UX — SIMPLE AND USABLE (TOP PRIORITY)

**Rules:**
1. One main action per screen. Max 3 buttons visible at once.
2. Big touch targets (min 56 px height), big text (body 18 px, Tamil line-height 1.6), high contrast (WCAG AA).
3. Icons + words on every button. No icon-only buttons except Listen/Mic with labels below.
4. Voice everywhere: 🎤 on every input; 🔊 Listen on every important card.
5. No typing required anywhere: pickers, chips, Yes/No buttons.
6. Plain words, no jargon. Numbers always with units ("16 ml per tank").
7. Every screen has a clear Back. Every destructive action has Undo.
8. Show progress for steps ("Step 2 of 4").
9. Loading states with friendly text ("Checking the photo…"), never a blank screen. Errors in plain words with a retry button.
10. Offline banner when offline; cached data still visible.
11. Mobile-first (360–430 px width); also works on laptop.

**Look:**
- Colours: primary deep green `#1B5E20`, accent paddy gold `#F9A825`, background warm off-white `#FAFAF5`, text `#1C1C1C`; alert red `#C62828`, warning amber `#EF6C00`, success green `#2E7D32`.
- Font: Noto Sans Tamil / Noto Sans. Rounded cards (16 px radius), soft shadows, generous spacing (8 px grid).
- Animations: subtle only (150–200 ms fade/slide; mic pulse while recording; typing dots while thinking).
- Disaster Claim button: red pill at top-right, always visible, never hidden by scroll.

I will polish the design later; make it clean and consistent now.

---

## 11. SAFETY RULES (ENFORCED IN CODE)

1. No numbers/doses/prices/dates from the LLM — only from tool results (validate the final answer: every number must appear in tool outputs; otherwise block and regenerate).
2. Approved uses only; refuse otherwise.
3. Waiting period every time a pesticide is mentioned.
4. No chemical mixing unless allowed in data.
5. Measuring cup, never "caps".
6. Spray only above threshold; IPM/bio options first.
7. Read-back before dose/money answers.
8. "Not sure" path → officer / 1551.
9. Source on every factual answer.
10. Honest limits shown: village soil ≠ field soil; photo ≠ lab test; claim report ≠ official assessment.
11. Unverified data rows show an "unverified" badge.

---

## 12. FOLDER STRUCTURE

```
farm-assistant/
├── frontend/
│   ├── src/
│   │   ├── app/ (routes, layout, BottomNav, ClaimButton)
│   │   ├── features/
│   │   │   ├── language/  ├── myfarm/ (setup, suitability, shopping, schedule, status, alerts, schemes)
│   │   │   ├── ask/ (ChatScreen, MessageBubble, MicButton, PhotoButton, ReadBackCard, DoseCard, AudioQueue)
│   │   │   ├── weather/   ├── mandi/   └── claim/ (ClaimChat, PhotoGuide, ReportView, TodoList, NeedHelp)
│   │   ├── components/ (ui kit: BigButton, Card, ListenButton, StepProgress, OfflineBanner)
│   │   ├── i18n/ (ta.json, en.json, index.ts)
│   │   ├── lib/ (api client, sse, audio recorder, store)
│   │   └── styles/
│   └── public/ (fonts, icons, manifest)
├── backend/
│   ├── app/
│   │   ├── main.py, config.py, db.py
│   │   ├── routers/ (profile, farm, schedule, alerts, ask, speech, photos, weather, mandi, schemes, claim, demo)
│   │   ├── engines/ (dose.py, fertiliser.py, suitability.py, schedule.py, weather_rules.py, mandi.py, schemes.py, claim.py)
│   │   ├── ai/ (llm.py, agent.py, tools.py, interpreter.py, stt.py, tts.py, vision.py, rag.py, glossary.py, guards.py)
│   │   ├── services/ (open_meteo.py, pdf.py, scheduler.py, audio_cache.py)
│   │   └── models/ (SQLModel tables)
│   ├── scripts/ (import_all.py, build_search_index.py, build_photo_index.py, pregen_alert_audio.py, eval_voice.py, eval_photos.py)
│   └── tests/
├── data/ (section 7)
├── .env.example  ├── .gitignore  ├── README.md
```

---

## 13. API ROUTES (backend)

`POST /profile` · `GET /profile`
`POST /farm/crops` · `GET /farm/crops/{id}/suitability` · `GET /farm/crops/{id}/shopping` · `GET /farm/crops/{id}/schedule` · `POST /farm/tasks/{id}/status`
`GET /alerts` · `POST /alerts/{id}/status` · `GET /alerts/{id}/investigate`
`POST /speech/transcribe` (audio → {lang, text, normalized, intent}) · `POST /speech/tts` (text, lang → audio url)
`POST /ask/chats` · `POST /ask/chats/{id}/messages` (SSE stream) · `POST /ask/readback/{id}/confirm`
`POST /photos` (upload + quality) · `POST /photos/{id}/diagnose` · `POST /photos/{id}/read-label`
`GET /weather?village=` · `GET /mandi?crop=&market=` · `GET /schemes` · `GET /schemes/for-me`
`POST /claims` · `POST /claims/{id}/answer` · `POST /claims/{id}/photos` · `POST /claims/{id}/report` · `GET /claims/{id}/tasks` · `POST /claims/{id}/tasks/{tid}/complete` · `POST /claims/{id}/help`
`POST /demo/simulate-rain` · `POST /demo/skip-day` · `POST /demo/reset`

Backend calls all models; frontend never talks to models directly.

---

## 14. CONFIG / SECURITY

`.env.example`:
```
OLLAMA_URL=http://localhost:11434
LLM_MODEL=gemma4:e4b
HF_TOKEN=your_huggingface_token_here
TTS_TA_MODEL=facebook/mms-tts-tam
TTS_EN_MODEL=facebook/mms-tts-eng
ASR_TA_MODEL=ai4bharat/indic-conformer-600m-multilingual
WHISPER_MODEL=base
MIN_FREE_DISK_GB=8
DB_PATH=./data/app.db
DEMO_MODE=true
TRANSPORT_RS_PER_KM=10
```
Input validation with Pydantic on every route; upload limits (image ≤ 8 MB, audio ≤ 60 s); timeouts on every model call (LLM 60 s, ASR 30 s, TTS 20 s, Open-Meteo 10 s) with friendly fallbacks (typed input, browser TTS, cached weather). CORS limited to the frontend origin. Log errors, never log audio content.

---

## 15. DEVELOPMENT PHASES (build all continuously; test and commit after each)

| Phase | Build | Done when (test) |
|---|---|---|
| 0. Setup & model checks | Check machine; install Ollama, Python, Node, ffmpeg; use existing gemma4:e4b (pull only if missing); download IndicConformer, faster-whisper base, MMS-TTS tam/eng, DINOv2-small (I accept gated terms); scripts that run each model once; check free disk ≥ 8 GB after | Gemma 4 answers a Tamil question; IndicConformer transcribes a Tamil clip; MMS-TTS speaks a Tamil sentence; RAM, answer time and disk usage reported in PROGRESS.md |
| 1. Skeleton & design system | Frontend + backend skeleton, language screen, i18n, bottom nav, claim button, UI kit components | All 4 tabs navigable in Tamil & English on a 390 px screen |
| 2. Data layer | DB tables, CSV templates, `/data/README.md`, import script with validation, sample mandi generator | Import report shows rows loaded/rejected; unverified badge works |
| 3. My Farm | Setup flow, suitability, shopping list, schedule, catch-up, crop status, schemes card | Unit tests for engines 8.2–8.4, 8.7 pass; full new & existing farmer flows work |
| 4. Weather & alerts | Open-Meteo client + cache, rules engine, alerts UI (Listen/Investigate/Ask/OK), pre-generated audio, demo controls | Simulate rain → spray task moves + red alert with Tamil audio |
| 5. Ask (core) | STT pipeline, glossary, interpreter, agent + tools, RAG index, SSE streaming + sentence TTS, read-back, replay/stop | Spoken Tamil dose question → clarifying Q → read-back → streamed Tamil text + voice with source; `eval_voice.py` reports accuracy on test set |
| 6. Photos | Quality check, DINOv2 index, verifier, label reader, dose card | `eval_photos.py` on 20 photos reports correct / unsure / wrong |
| 7. Disaster Claim | Claim chat, guided photos, PDF report (Tamil renders correctly), to-do + timer + reminders, Need help updates | Full claim flow in Tamil with voice; PDF opens with correct Tamil |
| 8. Mandi | Sample data screens, My crops pinned, trend, best market | Prices show per kg; "Sample data" label visible |
| 9. Polish & demo | Offline cache, error states, loading states, accessibility pass, demo reset, README | 3-minute demo script runs end-to-end twice without errors |

**If time is short, finish in this priority order (a working core beats many half features):**
1. My Farm (paddy: setup → suitability → shopping list → schedule) + Weather alert with demo controls
2. Ask: typed Tamil/English question → correct dose answer with source (then add voice in, voice out)
3. Disaster Claim: questions → photos → report → to-do list
4. Photo diagnosis
5. Mandi + Schemes
Never start a lower item while a higher one is broken.

**Model switching rule:** every model name comes only from `.env`. If a model is too slow, too large or fails, switching to the fallback must need only a `.env` change, no code changes. Measure answer time in Phase 0; if a Tamil Ask answer takes more than 15 s with `gemma4:e4b`, tell me and switch to `gemma4:e2b` (run `ollama rm gemma4:e4b` first to free disk).

**Demo script (must work):** (1) My Farm new farmer → yellow card → shopping list → schedule. (2) Simulate rain + skip to Day 21 → red alert → Listen. (3) Ask by voice in local Tamil about leaf folder dose → read-back → text + voice answer. (4) Ask with leaf photo → matched references → diagnosis → dose card. (5) Disaster Claim → questions → photos → report → to-do. (6) Mandi → my crop pinned.

---

## 16. REJECTED / OUT OF SCOPE (do not build)

- A "Today" tab (alerts live at the top of My Farm).
- Linking Ask to My Farm data.
- Any paid or closed API (Sarvam, Google Cloud, OpenAI, etc.).
- Pesticides in the new-farmer shopping list.
- Automated scraping of websites (data is collected manually from public pages).
- Promising relief amounts or official damage percentages.
- Login/accounts for the hackathon.
- Crops other than paddy for the demo (tomato only if time remains, as "Could").

---

## 17. FIRST STEP NOW

1. Create `NEEDS_FROM_YOU.md` and `PROGRESS.md` and show me the first version of `NEEDS_FROM_YOU.md`.
2. Run Phase 0 (machine check + model checks). Use a Python virtual environment inside the project. Follow the DISK BUDGET in section 2 strictly.
3. Then build Phases 1 → 9 continuously, testing and committing after each.
4. At the end: run the full demo script twice, list in `PROGRESS.md` which features are fully working, which use SAMPLE data, and anything still pending in `NEEDS_FROM_YOU.md`, and tell me the exact commands to start the app and open it on my phone.
