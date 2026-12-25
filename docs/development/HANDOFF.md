# HANDOFF — Tamil Farming Assistant (உழவன் துணை / Farm Helper)

Written 18 Dec 2026 at the end of a long Claude Code session, so that a **new session on any platform can continue exactly where this one stopped**, without redoing or undoing anything.
Read this file first, then `CLAUDE.md` (rules, loads automatically in Claude Code), `PROGRESS.md` (Round 3 checklist at the top), and `NEEDS_FROM_YOU.md`.

> **First task for the next session: fix Tamil voice input in Ask (section 8).** The owner's latest words: the speech option in Ask still does not recognise what they say in Tamil, so it never puts it in the chat and never answers it.

---

## 1. The idea (what the owner wants)

A **free, offline-friendly, Tamil-first farming helper** for Tamil Nadu farmers with little reading or phone experience, built for a hackathon on one MacBook (Apple Silicon, 16 GB RAM).

- **Tamil first, English second.** Every screen works in both languages.
- **Very simple:** big buttons, one question per screen, a voice (Listen) button everywhere, few words.
- **Safety in code, not in the AI:**
  - the AI never invents doses, prices, dates or scheme rules; every number comes from the data files in `/data`;
  - read-back before any dose answer;
  - waiting period every time a pesticide is named;
  - "measuring cup", never "caps";
  - the field-check threshold first, and non-chemical (IPM/bio) options first;
  - "not sure" → agriculture officer / Kisan call centre 1551;
  - a source on every fact;
  - an "unverified" badge, and "Sample data" labels;
  - honest limits: village soil ≠ your field, a photo ≠ a lab test, the claim report ≠ an official assessment.
- **Only free, local, open-source AI.** Gemma 4 (e4b) through Ollama, IndicConformer for Tamil speech, faster-whisper for English speech, MMS-TTS for Tamil and English voice, DINOv2 for photos. Plus free no-key services: Open-Meteo (weather) and Wikimedia Commons (photos, downloaded once and stored).
  **Paid or closed APIs (Sarvam, Google Cloud, OpenAI…) are listed as REJECTED in the spec.**
- **Works with weak internet:** schedule, alerts, saved answers and saved audio still show offline (PWA cache).
- The full spec is in `MASTER_PROMPT.md`; the Round 2 brief is in `CHANGES_ROUND2.md`; the Round 3 brief came in chat (summarised in section 5).

### Tabs
- **My Farm**
- **Ask**
- **Weather**
- **Mandi** (prices)
- **Schemes**
- the red **Disaster Claim** pill in the top bar
- About / Settings, reached from the top bar

### Demo script (must work)
1. My Farm: new farmer → yellow suitability card → shopping list → schedule.
2. Simulate rain + skip days → red alert → Listen.
3. Ask by voice in Tamil about a leaf folder dose → read-back → text + voice answer with source.
4. Ask with a leaf photo → matched reference photos → diagnosis → dose card.
5. Disaster Claim → story → questions → photos → report → to-do.
6. Mandi → my crop pinned.

`backend/scripts/demo_check.py --times 2` runs all of this against the live servers (it calls `POST /demo/reset` first, which clears the demo farm, chats and claims).

---

## 2. Hard rules (keep them)

- The owner is a **beginner**: explain in simple words.
- **Commit after each section.** Attribution line: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (or your model). **Never push.**
- **Never** run `git reset --hard`, `git checkout -- .` or `git clean`. **Never** delete `data/app.db` or any data file. Copy data files to `data/_old_samples/` before overwriting them.
- **Disk:** never let free space drop below 8 GB (`df -h ~`; about 25 GB free now). Keep **gemma4:e4b**; do not pull e2b or other LLMs.
  - `ollama list` also shows gemma3:12b and llama3, which are older and not used by this app. Do not delete them without asking.
- **Every model name comes from `.env`**, so switching models needs no code change. No secrets in code: use `.env` (gitignored), with placeholders in `.env.example`.
- **Do not add features that are not asked for.** Do not change the architecture without asking.
- **Keep `NEEDS_FROM_YOU.md` current.** Print it in chat whenever you add to it.
- **Type check** with `cd frontend && npx tsc --noEmit -p tsconfig.app.json`. (`-p .` checks nothing.)

---

## 3. How to run (current state)

| What | Command | Where |
|---|---|---|
| Backend | `.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir backend` | http://localhost:8000 |
| Frontend | `npm --prefix frontend run dev` (proxies `/api` → 8000) | http://localhost:5173 |
| Tests | `.venv/bin/pytest -q backend/tests` | **62 pass** |
| Types | `cd frontend && npx tsc --noEmit -p tsconfig.app.json` | clean |
| Ask quality | `.venv/bin/python -m backend.scripts.ask_check` (servers running) | **20/20** |
| Voice through the real UI | `.venv/bin/python -m backend.scripts.voice_ui_check --lang ta` (and `--lang en`) | headless Chrome + fake mic file |
| Tamil speech model comparison | `.venv/bin/python -m backend.scripts.compare_asr` | `tests/voice/MODEL_COMPARE.md` |
| Full demo | `.venv/bin/python -m backend.scripts.demo_check --times 2` | resets demo data first |
| Demo reset | `POST /demo/reset` | never delete app.db while the server runs |

**Running servers and memory**
- Both servers are defined in `.claude/launch.json`. In the Claude desktop app they were started with the preview tools: frontend on 5173, backend on 8000 with `--reload`.
- Editing any backend file restarts the backend, and warm-up reloads Gemma.
- Gemma e4b takes about **9.4 GB of RAM**, so the Mac swaps (5–10 GB). Answers are slower while swapping.
- `ollama stop gemma4:e4b` frees the memory.
- Do not run two heavy model processes at once. A separate Python script that loads the speech models while the server runs **timed out** (section 8).

**Machine**
- macOS on Apple Silicon (arm64), 16 GB RAM.
- Python 3.11 in `.venv`: torch **2.8** (pinned; IndicConformer needs `torch.jit.load`), FastAPI 0.168.
- Node 25. Ollama. ffmpeg.
- `HF_HUB_OFFLINE=1` is the default (models already downloaded).

---

## 4. Technology and architecture

- **Backend:** Python, FastAPI, SQLModel/SQLite (`data/app.db`). A tiny auto-migration in `backend/app/db.py` adds new model columns.
  - Routers in `backend/app/routers/`: ask, speech, farm, profile, weather, alerts, claims, mandi, schemes, demo…
  - Logic in `backend/app/services/` and `backend/app/ai/`.
- **Reference data:** CSV/JSON in `/data`, checked by `backend/app/refschema.py`, loaded by `refdata`. If a real file is empty, the matching `data/sample/*_sample.csv` is used and every row is marked Sample. `data/README.md` describes each file.
- **Frontend:** React + Vite + TypeScript + Tailwind v4, react-router, @tanstack/react-query, zustand store `farm-app` (language, muted, webSpeech), react-i18next with all texts in `frontend/src/i18n/{ta,en}.json`. The backend reads `bot.*` keys from the same files through `texts.T`. Icons are lucide only (no emojis). It is a PWA with an offline cache.
- **AI pieces** (`backend/app/ai/`):
  - `llm.py`: Ollama chat / stream / JSON.
  - `interpreter.py`: code routing (`route()`), fuzzy matching of chemicals, crops and places, Tamil number words. No Gemma here.
  - `agent.py`: the Ask flow.
    - Routes to dose / fertiliser / quick / general.
    - Asks at most 1 clarifying question; defaults are 1 acre and a 15 L tank, shown in the read-back.
    - Read-back before dose and fertiliser answers. Those answers are written by code from the data.
    - General questions go to `answer.py` (BM25 search with `rag.py` → one Gemma call with facts + last 8 turns → stream).
    - A number guard blocks any number that is not in the facts.
    - Empty answer → retry → answer from the facts. A safety net always replies.
    - Foreign-script cleanup; a photo request is added for crop problems.
  - `rag.py`: BM25 index of 90 docs (knowledge pages, pests, crops, pesticide uses), saved in `data/indexes/search.json`. Rebuild with `rag.save_index()`.
  - `audio.py`: probe → ffmpeg 16 kHz mono with loudnorm → silero-VAD trims silence. Under 0.5 s of speech → "I didn't hear you". Max 30 s. The last 30 clips are saved in `data/uploads/voice_debug/` (`.webm` + `.json` with the text and the engine used).
  - `stt.py`: speech to text.
    - Tamil: IndicConformer RNNT (`ASR_TA_ENGINE=conformer`, `ASR_CONFORMER_DECODER=rnnt`), fallback CTC.
    - English: faster-whisper base with a farm-word hint.
    - **The engine is chosen by the app language setting.**
  - `routers/speech.py`: `/speech/transcribe`. Glossary correction for Tamil only, then a Gemma "what did the farmer mean" clean-up (8 s limit; it may not add numbers). If unclear, the app confirms once: "You said: …, correct?".
  - `glossary.py`: local farm words → standard words (`data/glossary.csv`).
  - `tts.py`: MMS-TTS Tamil/English, sentence by sentence (audio is pushed while the text streams).
  - Photos: DINOv2 matcher over Paddy Doctor references (`data/paddy_doctor/`, 5 classes), label reader, dose card.
- **Weather:** Open-Meteo client + cache, rules engine (`data/weather_rules.csv`, `pest_weather_rules.csv`), alerts with pre-generated audio, demo controls (simulate rain, skip days).

---

## 5. History: what was built in each round

### Round 1 (phases 0–9 from MASTER_PROMPT)
- Model checks, skeleton, data layer and importer.
- My Farm engines (suitability, shopping list, schedule, catch-up, schemes).
- Weather alerts, Ask (voice + RAG + tools + read-back), photo diagnosis, Disaster Claim (chat, photos, PDF in Tamil, to-do with 72 h timer, call 14447, Need help).
- Mandi with sample data, offline cache, demo reset, README.

### Round 2 (`CHANGES_ROUND2.md`, commits up to 160902d)
- Real farm data pack imported; Paddy Doctor matcher.
- My Farm starts empty. Add crop flow (search in Tamil / English / Tanglish, acres or cents, planted date / days ago / stage).
- Crop photos from Wikimedia Commons, with credits.
- Crop detail page.
- Crop health follow-ups ("2 days ago you asked about… how is it now?").
- Professional UI pass. 54 tests and demo_check ×2 passed.

### Round 3 (this session; brief given in chat) — commits fbbe5f9 → f274916

**Brief summary:** make the AI excellent. Priority order 1 → 6; 1 and 2 are a must. No extra features. Skip the voice/photo tests B and C.

**1. Ask**
- [x] **1a. "Let me check…" bug.** Root cause: a fixed placeholder was streamed first; when Gemma failed or returned nothing, only the placeholder stayed. Placeholders are removed and replies are never empty (retry → facts fallback → safety net).
- [x] **1b. Speech** (owner's "speech recognition fix" message):
  - each clip is saved and probed; ffmpeg loudnorm + VAD; too-short clips rejected;
  - 3 Tamil models compared on 30 FLEURS clips + 10 farm sentences (table below);
  - IndicConformer RNNT chosen, CTC as fallback; the unused models were deleted (4.7 GB freed);
  - English: Whisper base + hint (WER 33% → 11%);
  - the glossary no longer changes English words;
  - recognised text goes into the input box first (the farmer can correct it), then they press Send;
  - tap-to-start/stop or hold-to-speak, live timer, 30 s max;
  - optional "Better voice (Chrome online speech, needs internet)" in About → Settings, off by default.
- [x] **1c. Ask pipeline:**
  - code routing → BM25 search → one Gemma call → stream;
  - answers in 3–6 short sentences or a short list, in the user's language, one-line source, at most 1 clarifying question;
  - a photo request for crop problems;
  - "best crop for a season" now comes from data (soil colours + sowing months);
  - samba transplant age fixed; stray Korean letters removed.
  - `ask_check.py`: **20/20** (final run).
  - Times: dose/fertiliser answers 1–2 s total; general answers 4–16 s to first words, 7–30 s total.
- [x] **1d. Voice output:** each sentence is spoken as soon as it is complete (the first audio played at 5.0 s while the text was still streaming until 6.1 s). Stop works; Listen replays saved audio, also after reopening a chat.
- [x] **1e. Chat history drawer** (menu button):
  - New chat; past chats with title (first question or renamed) and Today / Yesterday / date;
  - tap to open; long-press, ⋯ or right-click to Rename or Delete. Delete only hides the chat (`deleted` flag; data kept).
  - API: `GET /ask/chats`, `PATCH /ask/chats/{id}`, `DELETE /ask/chats/{id}`.

**2. My Farm** (commit 39a405b)
- Alerts are one line each (icon + short sentence + chevron); tap to expand (Listen / OK / Later / Ask / Details); at most 3, then "See all (n)".
- Add crop now asks for the place every time, pre-filled from the saved profile, with a search box (Tamil or English): District → **Block** → Village.
  - **No block names exist in any data file**, so the Block step appears only when `soil_village.csv` rows have the new optional `block` / `block_ta` columns. Nothing is invented.
  - Then acres → already sown? → date.
- The crop page is now a **day planner** (`frontend/src/features/myfarm/DayPlanner.tsx`):
  - small line: crop · stage · "Day 37 of 112";
  - swipeable date strip (Today, Tomorrow, Wed 24…) from sowing to harvest;
  - task cards with a 56 px photo by task type (9 real Wikimedia Commons photos in `frontend/public/tasks/`, credits in `CREDITS.md`), one-line title ("Urea – 2 bags (66 kg)"), one short line, tick box, speaker; tap shows why + source + unverified badge;
  - a day with no task shows "No work today. Check the field for pests.";
  - missed tasks at the top of Today in amber with one line of catch-up advice;
  - long "check the field" windows show only on their first day and on Today.
- Schemes moved to their own bottom tab (5 tabs). The Claim pill is kept. The Listen button gained an icon-only form.

**3. Weather** (commit 1180ac5)
- Village (Tamil name), big temperature + icon, condition, rain chance today.
- "What to do today": at most 2 lines (the first sentence of each weather-rule advice).
- 7 one-line days. The hourly chart and the long advice were removed.

**4. Disaster Claim** (commit a0ff6eb)
- The opening screen is "What happened to your crop?" with a big mic and a text box (speech goes into the box first).
- One Gemma pass extracts crop / cause / date / acres / place; each value is checked against the farmer's words → read-back "Understood: …" → only the missing questions, one at a time, in story order → photos → report → to-do. This logic was unchanged except the order.
- A double-tap send guard was added.

**5. Soil import:** SKIPPED. The folders `tn_district_soil/` and `village_soil_12_districts/` were not found anywhere on the disk.

**6. Finish:** partly done.
- [x] Tests pass (62), type check is clean, `ask_check` is 20/20, README is updated.
- [ ] Not yet run after the Round 3 changes: `voice_ui_check` (ta + en) and `demo_check --times 2`.
- [ ] Not yet committed: `README.md` + this file. Commit them if git status shows them modified.

### Tamil speech comparison (Round 3 measurements)

| Engine | FLEURS WER | FLEURS CER | Speed per 10 s of audio | Farm sentences WER | Farm sentences CER |
|---|---|---|---|---|---|
| **IndicConformer RNNT (chosen)** | **26.9%** | **13.1%** | 1.0 s | **22.6%** | **3.4%** |
| IndicConformer CTC (fallback) | 29.2% | 13.5% | 1.2 s | 24.5% | 3.6% |
| vasista22 whisper-tamil-medium | 30.3% | 14.1% | 24.5 s | 30.2% | 6.2% |
| whisper-large-v3-turbo (mlx) | 62.6% | 20.0% | 1.6 s | 56.6% | 11.7% |

- Through the real UI (headless Chrome with a fake mic): 10 Tamil sentences gave WER 22.6%, CER 4.4%, 4/10 exact. Text appears in the box 4–6 s after stopping.
- **Important:** the test sentences were *synthetic* (MMS-TTS voice, formal Tamil) plus FLEURS (read speech). There was **no test with real conversational, Chennai or regional Tamil from a real person.**

---

## 6. Important files (quick map)

```
backend/app/ai/        agent.py (Ask flow) · answer.py (search-then-answer) · interpreter.py (routing) · rag.py · llm.py
                       stt.py · audio.py · tts.py · glossary.py · tools.py
backend/app/routers/   ask.py (chats, messages SSE stream, chat list/rename/delete) · speech.py (/speech/transcribe)
                       farm.py · profile.py · weather.py · claims.py · demo.py …
backend/app/services/  farm.py (schedule, catch-up) · claim.py (story, slots, report, tasks) · alerts.py …
backend/scripts/       ask_check.py · voice_ui_check.py · compare_asr.py · demo_check.py · build_search_index …
backend/tests/         62 tests (test_round3_ask_voice.py = Round 3)
frontend/src/components/   MicButton.tsx (tap/hold, timer, Web Speech option) · ListenButton.tsx · ui.tsx · DoseCard.tsx
frontend/src/features/     ask/ChatScreen.tsx, ChatDrawer.tsx · myfarm/DayPlanner.tsx, PlacePicker.tsx, AddCropFlow.tsx, CropDetail.tsx,
                           AlertsList.tsx · weather/WeatherScreen.tsx · claim/ClaimChat.tsx … · schemes/SchemesScreen.tsx
data/                  CSV/JSON reference data (+ data/sample/*_sample.*), app.db, uploads/voice_debug/
tests/voice/           fleurs/ (30 clips), farm/ (10 Tamil wavs), farm_en/ (5), MODEL_COMPARE.md, results/
.env / .env.example    model names: OLLAMA model, ASR_TA_ENGINE=conformer, ASR_CONFORMER_DECODER=rnnt,
                       ASR_TA_FALLBACK=conformer_ctc, ASR_EN_ENGINE=faster_whisper, VOICE_DEBUG=1 …
```

---

## 7. What is still weak (honest list)

1. **Tamil voice in Ask does not work for the owner** (section 8). This is the top problem.
2. Answer speed: general questions take 4–16 s to first words because Gemma e4b on 16 GB RAM swaps. Dose answers are instant.
3. Speech is tested only with synthetic and read Tamil, not with real casual, regional or Tanglish speech.
4. After speech, a Gemma clean-up step adds about 2.5 s before the text reaches the box.
5. A source label can be odd for "what is" questions (e.g. a pesticide-use page listed as the source for "what is sheath blight"), because the top search hit is used.
6. Place data is sample only (2 districts, a few villages, no blocks). Soil packs are missing.
7. `voice_ui_check` and `demo_check ×2` have not been rerun since the Round 3 UI changes.

---

## 8. NEXT TASK (do this first): make Tamil voice input in Ask really work

### What the owner reports
When they speak Tamil in Ask, the app does not recognise what they said, does not put it in the chat, and does not answer.

### What this session found (evidence, not yet fixed)
- The saved real clips in `data/uploads/voice_debug/` (`20261218-215517-*.webm/.json` and `20261218-215532-*`) were recorded by the owner. Both are codec **AAC** (not opus).
- Both went to the **English** engine (`"engine": "faster_whisper"`), because the **app language was English**. Results:
  - "Bamakkam." — this was வணக்கம்;
  - "I was born in the middle of my birth…" — Tamil turned into English nonsense.
- **Root cause #1 (certain): `stt._transcribe()` chooses the recogniser from the app language only.** If the app is in English and the farmer speaks Tamil, English Whisper is used.
  - With the app in Tamil, IndicConformer gave good text (e.g. "இன்னைக்கு மருந்து தெளிக்கலாமா").
- **Idea tried but NOT kept and NOT verified:** in English mode, first run `faster_whisper.WhisperModel.detect_language(wav)` (~0.2 s). If Tamil probability > English, switch to the Tamil engine and set `lang="ta"`.
  - The test script timed out, because a second process was loading the models while the server ran.
  - The edit was reverted at the owner's request ("next session, not now").
  - Re-implement it in `backend/app/ai/stt.py` and test it **inside the running server** (e.g. through `/speech/transcribe` with the two saved clips), not in a second process.

### Other things to check while fixing
- **Does text reach the chat?** Speech text goes into the input box first and the farmer must press Send (Round 3 rule). If the owner expected an automatic send, the box may look like "nothing happened".
  - Consider auto-send after a short "You said: … (sending in 3 s, tap to edit)", but ask the owner first.
  - `MicButton` errors show "I didn't hear you" (HTTP 400, too short) or "voice failed". Check the browser console and `/speech/transcribe` in the backend log.
- **AAC/mp4 audio** from Safari/iPhone or the desktop app's browser: `audio.prepare` decodes with ffmpeg, which should work. Verify with the saved AAC clips.
- **Casual Tamil and Tanglish** ("Enakku pasikkuthu", "Idha konjam change panni kudu"). IndicConformer outputs Tamil script; English words inside Tamil speech may come out in Tamil letters. The Gemma "meaning" step and `answer.py` must understand that.
- **Build a real test set.** The owner (or helpers) record 20–30 real conversational sentences: casual, Chennai and other accents, Tanglish, fast speech, background noise. Save them under `tests/voice/real/` with a `labels.tsv`. Run `compare_asr.py` and `voice_ui_check.py` on them. Report WER/CER and whether the meaning is kept, comparing before and after.
  - Add this to `NEEDS_FROM_YOU.md`: only the owner can record real voices.

### The owner's pasted request for this task (summary, to follow in the next session)
- Inspect the project first; explain the current voice pipeline and its problems; propose a plan; then change things.
- Keep the current UI, features and Ollama.
- Prioritise Tamil accuracy:
  - casual, regional and Tanglish speech, fast speech, different speakers;
  - show the recognised text and let the farmer correct it;
  - clear recording, loading and error states;
  - Tamil voice replies.
- API keys only in `.env`, never in the frontend. Correct audio upload, size and format handling; never send incomplete audio.
- A Tamil ASR test suite comparing new vs old. It should feel like talking to a real Tamil-speaking assistant.

### ⚠ Decision the owner must make first: Sarvam AI
The pasted request names **Sarvam AI Saaras v4 API** as the primary option. That conflicts with the project rules:
- `CLAUDE.md` / MASTER_PROMPT section 0 says "Never use paid APIs or paid AI";
- section 16 lists Sarvam by name as **rejected**.

Ask the owner before adding it. If they approve, add it as an **optional** engine:
- e.g. `ASR_TA_ENGINE=sarvam`, with the key in `.env` as `SARVAM_API_KEY=` (placeholder in `.env.example`);
- called only from the backend;
- IndicConformer stays as the free/offline fallback;
- update CLAUDE.md, because the rule changes.

Without approval, stay with IndicConformer (already the open-source option the request names) and fix root cause #1 plus the checks above.

---

## 9. After the voice task (remaining Round 3 work)
1. Rerun the final checks:
   - `voice_ui_check --lang ta` and `--lang en`;
   - `demo_check --times 2` (it resets demo data; that is expected);
   - `pytest`, `ask_check`, and the type check.
2. Commit, and update the PROGRESS Round 3 checklist (item 6).
3. Give the owner a simple report: Ask pass/fail per question, voice accuracy, timings, what is still weak.
4. If the soil folders appear, do section 5: follow `tn_district_soil/SOIL_IMPORT_FOR_CLAUDE_CODE.md`, then `village_soil_12_districts/VILLAGE_SOIL_IMPORT_FOR_CLAUDE_CODE.md`.

## 10. Owner to-do list (`NEEDS_FROM_YOU.md`, current)
- Real village soil values (+ optional `block` / `block_ta` columns) → `data/soil_village.csv`.
- Own leaf photos, voice notes and soil data (set aside for now, as the owner asked).
- **New:** record real conversational Tamil test sentences for the voice task (section 8). Add this item to the file when starting that task.
