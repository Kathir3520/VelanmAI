# CLAUDE.md — Tamil Farming Assistant

This file loads automatically in every Claude Code session. The full spec is in `docs/development/MASTER_PROMPT.md` (originally `MASTER_PROMPT_Claude_Code.md`). Build notes live in `docs/development/` (moved there 26 Dec so the repo root stays clean for GitHub).
Before working, read `docs/development/PROGRESS.md` (what is done + where we stopped) and `docs/development/NEEDS_FROM_YOU.md` (what only the user can provide). `docs/development/HANDOFF.md` has the Round 3 hand-off.

Quick facts for this machine/project:
- Run: backend `.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir backend`, frontend `npm --prefix frontend run dev` (port 5173, proxies `/api` → 8000). Both are in `.claude/launch.json`.
- Tests: `.venv/bin/pytest -q backend/tests`; frontend types: `cd frontend && npx tsc --noEmit -p tsconfig.app.json` (`-p .` checks nothing: tsconfig.json only has references)
- Demo state reset: `POST /demo/reset` (don't delete `data/app.db` while the server runs).
- torch is pinned to 2.8 (IndicConformer needs `torch.jit.load`). `HF_HUB_OFFLINE=1` is the default.

**Owner decisions in Round 4 (19 Dec; these override the copied rules below where they differ):**
- Free only (no paid APIs, no Sarvam). The Tamil reply voice is the Mac's built-in "Vani" voice (free, offline, not open-source), 85 % speed (`TTS_TA_ENGINE=mac_say` in `.env`; `mms` switches back).
- Ask answers show no "Source / ஆதாரம்" line (sources are still saved; dose cards keep their source + unverified label).
- The owner approves each task before work starts; commit after each task, never push. Tracker: `docs/development/PROGRESS.md` (Round 4 section).

The rules below are copied word for word from docs/development/MASTER_PROMPT.md (sections 0, 2, 11, 15, 16).

---

## 0. HOW YOU (CLAUDE CODE) MUST WORK WITH ME

- I am a beginner. Before each major component, explain in simple words what you are building and why.
- **Build ALL phases in section 15 continuously, in order, without stopping for my approval.** After each phase: run its tests, fix failures, commit to git, write a 3-line progress note in `PROGRESS.md`, then move straight to the next phase.
- **Only stop and ask me if you are truly blocked** (e.g., a gated model I have not accepted, a missing password/token, a decision that changes the architecture). Otherwise keep going.
- **Keep a live file `NEEDS_FROM_YOU.md`** (now at `docs/development/NEEDS_FROM_YOU.md`). The moment you discover something only I can do or provide (accept a model licence, download a dataset that needs login, fill a data template, record voice notes, take test photos, free disk space), add it there as a checkbox with exact simple instructions and where to put the file. Print the current list in chat at the start, and every time you add to it. Continue building with clearly labelled placeholder rows (`verified=no`, "SAMPLE") until my real data arrives; when I drop real files in `/data`, re-run the importer.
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

