# VelanmAI

**A Tamil-first farming assistant that runs entirely on a laptop.**

VelanmAI helps small farmers in Tamil Nadu plan their crop, ask questions by voice in everyday Tamil, diagnose a leaf from a photo, follow the weather, and file a crop-loss claim. Every AI model is free and open, and runs locally. No paid APIs, no accounts.

Core idea: **the AI handles language, while code and official data handle facts.** The model (Gemma 4) understands messy spoken Tamil and writes friendly answers. Every number a farmer acts on (dose, fertiliser amount, rain chance, price, deadline) comes from a data table or a live source, is calculated by code, and is checked before it is shown.

`Python 3.11` · `FastAPI` · `React + TypeScript` · `Ollama (Gemma 4 e4b)` · `IndicConformer` · `PWA, works offline`

---

## Screenshots

| My Farm | Day planner | Task steps | Ask (live weather) |
|:---:|:---:|:---:|:---:|
| <img src="docs/screenshots/02_my_farm.jpg" width="200"> | <img src="docs/screenshots/03_day_planner.jpg" width="200"> | <img src="docs/screenshots/04_task_steps.jpg" width="200"> | <img src="docs/screenshots/05_ask_weather.jpg" width="200"> |

| Ask (leaf photo) | Weather | Mandi prices | Government schemes |
|:---:|:---:|:---:|:---:|
| <img src="docs/screenshots/06_ask_photo.jpg" width="200"> | <img src="docs/screenshots/07_weather.jpg" width="200"> | <img src="docs/screenshots/08_mandi.jpg" width="200"> | <img src="docs/screenshots/09_schemes.jpg" width="200"> |

| Crop-loss claim | English: My Farm | English: Day planner | English: Ask |
|:---:|:---:|:---:|:---:|
| <img src="docs/screenshots/10_claim.jpg" width="200"> | <img src="docs/screenshots/11_my_farm_en.jpg" width="200"> | <img src="docs/screenshots/12_day_planner_en.jpg" width="200"> | <img src="docs/screenshots/13_ask_en.jpg" width="200"> |

---

## Features

| Screen | What it does |
|---|---|
| **My Farm** | Add a crop in five short questions (crop, place, land size, sown or not, date). It then gives a land suitability report, a shopping list and a day-by-day plan for 17 crops. Each task has a photo, a tick box, a voice button and step-by-step instructions. Missed tasks come with catch-up advice, and weather alerts move spray tasks automatically. |
| **Ask** | Voice or text questions in Tamil, Tanglish or English. It handles live weather for any Tamil Nadu town, spray timing, pesticide doses from the official approved list (with a read-back before any dose), fertiliser amounts and general farming questions. Leaf-photo diagnosis and pesticide label reading are included. Answers are spoken sentence by sentence. Chat history works like a messaging app. |
| **Weather** | Village forecast (Open-Meteo): today, at most two lines of farm advice, and 7 days. |
| **Mandi** | Prices per kg with the farmer's crop pinned, the trend, and the best market after transport. Uses clearly labelled sample data. |
| **Schemes** | Government schemes the farmer may qualify for, with documents needed and official links. |
| **Crop-loss claim** | The farmer tells the story by voice. The app reads back what it understood and asks only what is missing. It then guides four photos, builds a Tamil and English PDF report, and gives a to-do list with the 72-hour insurance deadline and a call script for 14447. |

---

## How it works

```mermaid
flowchart LR
    A[Phone browser<br/>React PWA, Tamil / English] -- text, voice, photos --> B[FastAPI backend]
    B -- streamed answer + audio --> A
    B --> R{Router<br/>code, no AI}
    R -- dose / fertiliser / weather / price --> C[Code + data tables<br/>official pesticide list, TNAU guides, Open-Meteo]
    R -- general question --> S[BM25 search over<br/>knowledge pages] --> G[Gemma 4 via Ollama]
    R -- photo --> V[DINOv2 + 2 leaf classifiers<br/>+ Gemma vision]
    G --> K[Safety check<br/>every number must exist in the data]
    C --> K
    V --> K
    K --> T[Text to speech<br/>sentence by sentence]
```

**One spoken question, step by step:**

1. **Voice to text.** The audio is converted with ffmpeg (16 kHz, normalised), and silence is removed with Silero VAD. IndicConformer then turns Tamil speech into text, or faster-whisper does the same for English. The text appears in the input box so the farmer can correct it.
2. **Understanding.** Local farm words are mapped to standard terms using a glossary. A code router (no AI call, about 0.3 s) decides what kind of question it is.
3. **Answer.** Doses, fertiliser, weather and prices are written by code from the data. Other questions search the app's own knowledge pages, and Gemma writes a short answer from those facts only.
4. **Safety check.** Any sentence containing a number that is not in the data is replaced with a sentence written by code. The checks also add waiting periods for pesticides, block chemical mixing that the data does not allow, and send uncertain cases to the agriculture officer or helpline 1551.
5. **Voice.** Each finished sentence is spoken while the rest is still being written.

**Safety rules enforced in code:**
- the AI never supplies numbers;
- only approved pesticide uses, always with the waiting period;
- field-check threshold and non-chemical options first;
- a read-back before any dose;
- a "measuring cup", never "caps";
- an "unverified" badge on unchecked data, and "Sample data" labels;
- honest limits: village soil is not your field, a photo is not a lab test, the claim report is not an official assessment.

The full technical write-up is in [docs/VelanmAI_How_It_Works.md](docs/VelanmAI_How_It_Works.md).

---

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS v4, TanStack Query, Zustand, react-i18next, PWA (offline cache) |
| Backend | Python 3.11, FastAPI, SQLModel / SQLite, Server-Sent Events streaming, APScheduler |
| Language model | Gemma 4 e4b through Ollama |
| Speech to text | AI4Bharat IndicConformer 600M (Tamil), faster-whisper base (English, language detection), Silero VAD |
| Text to speech | Edge neural voices (free, online), with offline fallback to the macOS Tamil voice and Meta MMS-TTS |
| Vision | DINOv2-small photo matching, two open leaf-disease classifiers, Gemma vision check |
| Search | BM25 (rank-bm25), RapidFuzz for Tamil and Tanglish name matching |
| Data | TNAU agriculture guides, the CIB&RC approved pesticide list, Open-Meteo, Paddy Doctor and PlantDoc photo sets |

---

## Getting started

### Requirements

- macOS on Apple Silicon with 16 GB RAM. Other systems may work but have not been tested.
- About 20 GB of free disk for the models.
- [Python 3.11](https://www.python.org/downloads/), [Node.js 20+](https://nodejs.org/), [ffmpeg](https://ffmpeg.org/) (`brew install ffmpeg`), [Ollama](https://ollama.com/download) and Google Chrome.

The AI models are **not stored in this repository** because they are too large for git. They are downloaded once from their official sources in steps 3 and 4.

### Setup

```bash
# 1. Get the code
git clone https://github.com/<your-account>/<repo-name>.git
cd <repo-name>

# 2. Python and frontend dependencies
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt
npm --prefix frontend install
cp .env.example .env

# 3. Language model (about 9.5 GB)
ollama pull gemma4:e4b

# 4. Speech, voice and photo models (about 3 GB).
#    IndicConformer is gated: accept its terms once at
#    https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual and log in first.
.venv/bin/hf auth login
.venv/bin/python -m backend.scripts.download_models
.venv/bin/python -m backend.scripts.setup_disease_models      # leaf-disease models + reference photos

# 5. Load the reference data into the local database
.venv/bin/python -m backend.scripts.import_all
.venv/bin/python -m backend.scripts.build_disease_index
```

Rice photo matching also uses the [Paddy Doctor](https://www.kaggle.com/competitions/paddy-disease-classification) dataset, which needs a Kaggle login. This step is optional. Put the five class folders in `data/paddy_doctor/`, then run `.venv/bin/python -m backend.scripts.build_photo_index`.

### Run

```bash
zsh start_app.sh
```

This starts Ollama, the backend (port 8000) and the frontend (port 5173). Open **http://localhost:5173** in Chrome. The first start warms the models up for about 20 seconds.

To use it on a phone on the same Wi-Fi, open `http://<your-mac-ip>:5173`. The microphone and GPS need a secure page; for testing on Android, add that address under `chrome://flags/#unsafely-treat-insecure-origin-as-secure`.

### Configuration

All model names and options live in `.env` (template: [.env.example](.env.example)). You can switch any model by editing `.env` alone, without changing code.

---

## Testing

```bash
.venv/bin/pytest -q backend/tests                                # 129 tests
cd frontend && npx tsc --noEmit -p tsconfig.app.json             # type check
.venv/bin/python -m backend.scripts.ask_check                    # 20 real questions, Tamil + English (servers running)
.venv/bin/python -m backend.scripts.demo_check --times 2         # full demo run (resets demo data)
```

**Measured results:**

| Check | Result |
|---|---|
| Ask question set (10 questions in Tamil and English) | 20 / 20 correct |
| Tamil speech, 30 FLEURS clips | 26.9 % word error, 13.1 % character error, about 1 s per 10 s of audio ([comparison](tests/voice/MODEL_COMPARE.md)) |
| Leaf photos, held-out set | 15 confident and right, 0 confident and wrong (the rest are marked "not sure" or ask for a better photo) |
| Answer speed (warm) | dose, weather, price 0.1–6 s; general Gemma answers start in 5–12 s |

---

## Project structure

```
backend/
  app/
    ai/          router, Ask agent, search, safety checks, speech, voice, photo diagnosis
    routers/     HTTP API (ask, speech, farm, weather, alerts, claims, mandi, schemes, demo)
    services/    schedules, suitability, alerts, claim logic
  scripts/       setup, data import, model checks, evaluation
  tests/         pytest suite
frontend/
  src/features/  my farm, ask, weather, mandi, schemes, claim
  src/i18n/      every on-screen sentence in Tamil and English
data/            reference data (CSV / JSON), sample data in data/sample/
docs/            technical write-up, screenshots, development notes
tests/voice/     speech test clips and the model comparison
```

---

## Limitations

- Mandi prices are sample data. A live Agmarknet / eNAM feed is planned.
- Most knowledge rows come from TNAU guides but have not yet been checked by an expert, so they show an "unverified" badge.
- Speech recognition has been tested on read Tamil and synthetic farm sentences. It has not yet been tested on real conversational or regional Tamil.
- General answers that need Gemma take 8–30 seconds on a 16 GB laptop.
- The natural voice needs internet; without it, the offline Tamil voice is used.

## Credits

Built for a hackathon. Thanks to the open models and data that made it possible:
- Gemma (Google), IndicConformer (AI4Bharat), Whisper (OpenAI, via faster-whisper), MMS-TTS and DINOv2 (Meta), Silero VAD;
- TNAU Agritech Portal, CIB&RC, Open-Meteo, Paddy Doctor, PlantDoc;
- photos from Wikimedia Commons (credits in `frontend/public/crops/CREDITS.md` and `frontend/public/tasks/CREDITS.md`).
