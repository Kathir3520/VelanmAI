# VelanmAI: how the app is built and how every feature works

VelanmAI is a Tamil-first farming assistant. A farmer opens it on a phone, picks Tamil once, and from then on every screen, answer and voice is in Tamil. This document explains the whole app: the technology, the AI models, the outside services, and exactly how each feature reaches its answer.

The same idea runs through every feature, so it comes first:

> **The AI handles language; code and official data handle facts.**
> Gemma (the AI model) reads messy Tamil, explains things and writes friendly sentences. Every number the farmer acts on (pesticide dose, fertiliser amount, rain chance, price, deadline) comes from an official table or a live data source and is calculated by plain code. Code checks every sentence the AI writes before the farmer sees it.

---

## 1. The big picture

```
 Farmer's phone (browser / installed app)
 ┌──────────────────────────────────────────────┐
 │  React app (PWA), Tamil / English screens     │
 │  My Farm · Ask · Weather · Mandi · Schemes ·  │
 │  Claim                                        │
 └───────────────▲──────────────┬───────────────┘
                 │ JSON + live   │ text, voice clips,
                 │ streaming     │ photos
 ┌───────────────┴──────────────▼───────────────┐
 │  FastAPI backend (Python) on our computer     │
 │  ┌──────────┐ ┌───────────┐ ┌──────────────┐  │
 │  │ Ask agent│ │ My Farm   │ │ Claim, Mandi,│  │
 │  │          │ │ services  │ │ Schemes      │  │
 │  └────┬─────┘ └────┬──────┘ └──────┬───────┘  │
 │       │  Engines (plain code, no AI):          │
 │       │  dose · pesticide table · fertiliser · │
 │       │  suitability · schedule · weather rules│
 │       │  · mandi · schemes                     │
 │  ┌────▼───────────────────────────────────┐   │
 │  │ Local AI models                         │   │
 │  │ Gemma 4 (Ollama) · IndicConformer ·     │   │
 │  │ Whisper · DINOv2 · 2 leaf classifiers · │   │
 │  │ Silero VAD                              │   │
 │  └─────────────────────────────────────────┘   │
 │  SQLite database · data files (CSV/JSON/MD)    │
 └───────────────┬───────────────────────────────┘
                 │ free services, no keys
     Open-Meteo (weather) · Edge neural voice (speech out)
```

Everything except the two free web services runs on our own computer (a 16 GB Mac). There is no paid AI service and no API key.

---

## 2. Technology stack

### 2.1 Frontend (what the farmer sees)

| Part | What we use | Why |
|---|---|---|
| Framework | React 19 + TypeScript | Screens built from small reusable parts; types catch mistakes early |
| Build tool | Vite 8 | Fast development server and small production build |
| Styling | Tailwind CSS 4 | Consistent spacing, colours and large tap targets for outdoor use |
| Data loading | TanStack React Query | Caches server data, refreshes the weather every 30 minutes, retries on weak networks |
| App state | Zustand | Small store for things like language and mute |
| Navigation | React Router 7 | Bottom tabs: என் வயல், கேளுங்கள், வானிலை, சந்தை விலை, திட்டங்கள் |
| Languages | i18next + react-i18next | Every word on screen lives in `ta.json` / `en.json` |
| Charts | Recharts | Mandi price trend lines |
| Icons | Lucide | Simple line icons that work for low-literacy users |
| Fonts | Noto Sans + Noto Sans Tamil (bundled) | Tamil renders correctly on every phone, even offline |
| Installable app | vite-plugin-pwa | "Add to home screen"; schedule, alerts, saved answers and saved audio still open with weak internet |

Answers stream into the chat word by word using **Server-Sent Events (SSE)**. The farmer sees the first words while the rest is still being written, and voice clips arrive as each sentence finishes.

### 2.2 Backend (the brain)

| Part | What we use |
|---|---|
| Language | Python 3.11 |
| Web framework | FastAPI + Uvicorn |
| Database | SQLite through SQLModel. Tables: Profile, FarmCrop, TaskInstance, Alert, Chat, Message, Followup, Photo, Diagnosis, Claim, ClaimMessage, ClaimTask, GlossaryCorrection, WeatherCache, AppState, RefRow |
| Background jobs | APScheduler: weather at 05:00 and every 3 hours, claim reminders hourly, idle model unloading every minute |
| Web requests | httpx |
| AI runtime | Ollama (Gemma), PyTorch + Hugging Face Transformers (DINOv2, classifiers), ONNX Runtime (IndicConformer), faster-whisper (English speech) |
| Audio tools | ffmpeg (format, loudness, speed), Silero VAD (removes silence) |
| Voice out | edge-tts (neural voice); macOS `say` and Meta MMS-TTS as offline fallback |
| Search | rank-bm25 (keyword search over our knowledge) |
| Fuzzy matching | rapidfuzz (local Tamil words, product names) |
| Images | Pillow + NumPy (photo quality checks, embeddings) |
| Tests | pytest, 129 tests |

### 2.3 Where every fixed sentence lives

No Tamil sentence is written inside Python code. Questions, read-backs, safety lines, dose lines, weather lines, alert texts and claim texts all come from `frontend/src/i18n/ta.json` and `en.json` (section `bot`). The backend reads them through `backend/app/texts.py`. A test fails if anyone writes a Tamil sentence in code. This keeps the Tamil correct and reviewed, and the screens and the voice always use the same words.

---

## 3. The AI models (all free; all local except the neural voice)

| Job | Model | Where it runs | Notes |
|---|---|---|---|
| Understanding and writing Tamil and English, checking photos, reading labels | **Gemma 4 e4b** (Google, open model) through **Ollama** | Our computer, 9.5 GB, kept in memory | About 22 to 25 tokens (word pieces) per second when warm. Used with strict JSON output and low temperature where facts matter |
| Tamil speech to text | **AI4Bharat IndicConformer 600M multilingual** (RNNT decoder; CTC decoder as fallback) | Our computer (ONNX) | Chosen after comparing 3 Tamil models on 30 FLEURS clips + 10 farm sentences (`tests/voice/MODEL_COMPARE.md`) |
| English speech to text | **Whisper base** via faster-whisper | Our computer (CPU) | With a farm-word hint |
| Silence removal | **Silero VAD** | Our computer | Keeps only the speech part of a clip |
| Text to speech | **Microsoft Edge neural voices**: Tamil `ta-IN-PallaviNeural`, English `en-IN-NeerjaNeural`, 8 % slower | Free web service, no key | Read back by IndicConformer: 2.8 % character errors |
| Offline voice fallback | macOS Tamil voice "Vani" (85 % speed); Meta **MMS-TTS** (`facebook/mms-tts-tam`, `mms-tts-eng`) | Our computer | Used for 60 s when the internet drops, then the neural voice is retried |
| Photo similarity | **DINOv2-small** (Meta) | Our computer | Turns a photo into a 384-number "fingerprint" to find the most similar reference photos |
| Leaf disease classifier 1 | `rodynaemad/plant-disease-dinov2-small` (PlantVillage, 38 classes) | Our computer | Tomato, potato, maize, pepper and more |
| Leaf disease classifier 2 | `wambugu71/crop_leaf_diseases_vit` | Our computer | Rice, maize, potato, wheat, plus an "Invalid" class |

Heavy models load once at start-up and stay warm (`KEEP_LOADED`). Gemma is kept in memory permanently (`keep_alive = -1`), so the first answer has no loading delay.

---

## 4. Outside services and data sources

### 4.1 Live services (free, no API key)

| Service | Used for | How often |
|---|---|---|
| **Open-Meteo forecast API** | Hourly and daily forecast for 8 days: temperature, humidity, rain chance, rain amount, wind, weather code | Cached 30 minutes per village; refreshed at 05:00 and every 3 hours by the scheduler; the Weather screen re-checks every 30 minutes |
| **Open-Meteo geocoding API** | Finding a town the farmer names that is not in our list ("weather in Kodaikanal") | Only when needed |
| **Microsoft Edge neural voice** (edge-tts) | Natural Tamil and English speech | Each answer; clips cached by text |

If the internet drops, the weather shows the last saved forecast with a "cached" badge, and the voice switches to the offline Tamil voice.

### 4.2 Official and research data stored in the app

| Data | Source | Size |
|---|---|---|
| Pesticide uses and doses | **CIB&RC "Major Uses of Pesticides"**, Directorate of PPQS, Govt of India, as on 30.09.2026 (insecticides, fungicides, bio-insecticides, bio-fungicides) | 1,840 rows imported and checked |
| Hand-checked rice doses | TNAU expert system pages for paddy pests | 32 approved (crop, pest, product) rows |
| Crops, seasons, varieties, soil and water needs | TNAU Crop Production Guide | 17 crops |
| Daily crop schedule | TNAU crop guides | 261 calendar tasks, 62 growth stages |
| Rice pests and diseases | TNAU expert system | 9 pests with symptoms, damage thresholds, bio options |
| Leaf diseases of 7 crops | TNAU, ICAR and university pages (`data/disease/knowledge.json`) | 30 labels, each with symptoms, cause, look-alikes, care and source |
| Non-disease problems | `data/disease/conditions.json` | 8: water shortage, waterlogging, nitrogen, potassium, zinc and phosphorus shortage, old leaves, insect chewing |
| Reference leaf photos | PlantDoc (1,476 field photos), cotton dataset (1,163), banana dataset (1,288), Paddy Doctor (200 per rice class indexed, 6,388 on disk) | Used only for photo matching |
| Government schemes | Official scheme sites | PM-KISAN, PMFBY crop insurance, Kisan Credit Card, Soil Health Card, Tamil Nadu Agriculture schemes 2026-27 |
| Village and district soil | Soil health data | 8 villages, 2 districts |
| Weather rules | Agronomy rules for spraying, fertiliser, irrigation, harvest | 4 rules + 3 pest-weather rules |
| Mandi prices | **Sample data** in Agmarknet format, starting from official MSP | 840 rows, marked "sample" on screen |
| Tamil Nadu towns for weather | Open-Meteo geocoding (GeoNames) | 47 towns with Tamil names |
| Local farm words | Our glossary | 122 entries (spoken words → standard Tamil → English) |
| Extra knowledge pages | TNAU pages: paddy basics, rice pests, claim guide, sugarcane, coconut rhinoceros beetle, cattle health, poultry and goat, mushroom, vermicompost, mango flower drop | 180 searchable chunks |

Rows that have not been checked by an expert are marked `verified: no`, and the app shows that.

---

## 5. Ask AI (கேளுங்கள்): how a question becomes an answer

Ask is the main feature. The farmer can **type**, **speak**, or **send a photo**, in Tamil, Tanglish ("nel payirukku urea eppo podanum") or English.

### 5.1 The full journey of one question

```
 Farmer speaks / types / sends photo
        │
        ▼
 (1) Voice → text   (only if spoken)
        │
        ▼
 (2) Clean-up: local words fixed (glossary)
        │
        ▼
 (3) Router (code, ~0.3 s): what kind of question?
        │
   ┌────┼──────┬────────┬────────┬──────────┬──────────┬──────────┐
   ▼    ▼      ▼        ▼        ▼          ▼          ▼          ▼
 Dose Pesticide Fertil- Weather Spray-time Price   Photo     Everything
 (rice) (official iser   (live)  (live +   (sample) diagnosis else
       table)          My Farm)                    (search +
   │    │      │        │        │          │          │      Gemma)
   └────┴──────┴────────┴────────┴──────────┴──────────┴──────────┘
        │
        ▼
 (4) Safety checks on every sentence
        │
        ▼
 (5) Text streams to screen + voice clip per sentence
```

### 5.2 Step 1: voice to text

When the farmer holds or taps the mic:

1. The browser records a short clip (up to 30 s, with a live timer).
2. **ffmpeg** converts it to 16 kHz mono WAV and evens out the loudness.
3. **Silero VAD** cuts the silence at the start and end and long pauses in between. Less than 0.5 s of real speech → "I didn't hear you".
4. The app language decides the engine: Tamil app → **IndicConformer** (it also copes with English farm words mixed into Tamil); English app → **Whisper**.
5. The **glossary** (rapidfuzz, 85 % match) fixes local words the model mishears.
6. **Gemma** reads the transcript once as "a farmer's question that may contain speech errors" and fixes obvious mis-heard words without changing the meaning.
7. If the speech was unclear, the app asks once: "நீங்கள் சொன்னது: …, சரியா?" (You said …, correct?). The text also goes into the input box first, so the farmer can correct it.

### 5.3 Step 2 and 3: understanding the question (router)

`interpreter.route()` decides by **code**, not by the AI, in about 0.3 seconds. It looks for:

- crop names (Tamil, English and Tanglish: நெல் / paddy / nel);
- pest names, including local names;
- pesticide names, matched **by sound** so Tamil spellings like "மோனோகுரோட்டோபாஸ்" find the English product name;
- numbers for acres, tank size and crop age, including Tamil number words;
- words for dose, fertiliser, price, spraying time and weather.

From this it picks one path. Only questions that need a calculation or live data go to a special path. Everything else goes to search + Gemma.

If something essential is missing (for example the acres for a dose), the app asks **one** short question with tap-able answer chips. It never asks more than one question back; other gaps get a sensible default that the read-back shows openly. My Farm fills in what it already knows (the farmer's crop and village).

### 5.4 The answer paths

#### a) Weather ("இன்னைக்கு மழை வருமா?") — live data, written by code

- File: `backend/app/ai/weather_answer.py`.
- Finds the place: a town named in the question (47 Tamil Nadu towns in Tamil and English, the app's villages, or the Open-Meteo geocoder), otherwise the farmer's My Farm village.
- Reads the **live Open-Meteo forecast**, the same cached data as the Weather tab, so Ask and the Weather screen never disagree.
- Understands today, tomorrow, the day after, this week, and "temperature now".
- Writes the answer with **code only** (no AI), so no date or number can be wrong:
  - sky, current temperature and humidity;
  - lowest and highest temperature;
  - rain chance and amount, described with the India Meteorological Department rain words (very light under 2.5 mm, light 2.5–15.5 mm, moderate 15.6–64.4 mm, heavy 64.5 mm or more);
  - wind speed;
  - a line about tomorrow;
  - **farm advice from the same forecast**: whether to spray now and the next good time ("இன்று மாலை 4 மணி"), and whether to put fertiliser now;
  - "Live forecast: Open-Meteo, updated at …".
- Answer time: about 1.5 to 6 seconds.

#### b) When to spray ("நெல்லுக்கு எப்போ பூச்சி மருந்து அடிக்கணும்?")

This is the judges' sample question. It is answered by code in about 2 seconds:

1. **Can I spray now?** The spray rule (`data/weather_rules.csv`) checks the next 12 hours of the live forecast: no spraying if rain chance is above 60 % or wind is above 15 km/h. The answer gives only the real reason ("காற்றில் மருந்து சிதறிப் போகும்" for wind, "மழையில் கழுவிப் போகும்" for rain).
2. **Next good time.** The app checks 7 am and 4 pm slots for the next 6 days and names the first safe one.
3. **What to watch now.** From My Farm it knows the crop's day and stage ("உங்கள் நெல் இன்று 37வது நாள், தூர் கட்டும் பருவம்") and lists the pests active at that stage from `pests.csv`.
4. **Good practice.** Spray only when the pest crosses the damage level, not "just in case"; spray in the morning or evening with mask and gloves.
5. **Offer.** "Tell me the pest or send a leaf photo and I will give the government-approved product and dose."

#### c) Pesticide and dose questions — only from the official list

Two engines, both plain code with no AI:

**Rice dose engine** (`engines/dose.py`, hand-checked TNAU rows):
1. The farmer asks, for example, "இலைச்சுருட்டுப் புழுவுக்கு மருந்து எவ்வளவு? 2 ஏக்கர், 16 லிட்டர் டேங்க்".
2. The app **reads back** what it understood ("நீங்க கேட்டது: நெல், இலைச்சுருட்டுப் புழு, 2 ஏக்கர், 16 லிட்டர் டேங்க். சரியா?") and waits for "yes". No dose is ever shown without this confirmation.
3. It shows **dose cards**: bio options first, then chemicals, each with:
   - amount per tank = (dose per hectare ÷ water per hectare) × tank litres;
   - number of tanks and total product for the acres (1 acre = 0.4047 ha);
   - waiting days before harvest;
   - "use a measuring cup" (advice to measure with a bottle cap is blocked by code);
   - whether mixing is allowed.
   Where the label gives a range, the range is shown and the calculation uses the minimum.

**Official CIB&RC table** (`engines/cib.py`, `ai/pesticide.py`) for every other crop:
- Imported from the four official PDFs by `backend/scripts/import_cib.py`. Each row is checked before it may be used:
  - the product strength must explain the table (active ingredient dose ≈ product dose × strength ÷ 100, within 20 %);
  - water per hectare must be a number for a per-tank amount.
- Result of the checks: 797 rows fully usable, 185 usable but unchecked, 100 without a water volume, 418 shown exactly as printed ("text only", for example seed treatment), 182+ rejected and never used.
- Three kinds of question:
  - "What to spray for fruit borer in tomato?" → the approved products for that crop and pest, bio first.
  - "How much Chlorantraniliprole for tomato fruit borer, 2 acres, 15 litre tank?" → per acre, water, per tank, tanks, total and waiting days.
  - A product not approved for that crop → "இந்தப் பயிருக்கு அனுமதி இல்லை" plus the crops it *is* approved for.
- Unknown or banned products get no dose, only "ask the agriculture officer / 1551".

**Label photo:** a photo of a bottle or packet (with or without words) is read by **Gemma vision**, which returns product name, active ingredient, strength and formulation as JSON ("do not guess"). The ingredient is matched to the official table, and the approved uses are shown. A photo with no leaf colours is tried as a label first.

#### d) Fertiliser ("யூரியா எவ்வளவு போடணும்?")

`engines/fertiliser.py`, plain code. The crop's nutrient need (crops.csv) × the soil factor (low / medium / high N, P, K from the village soil data) × the area, converted into products (DAP covers phosphorus and some nitrogen, urea the rest of the nitrogen, potash (MOP) the potassium) and **bags**. Read-back first, then the amounts, and a line that a soil test gives the exact need.

#### e) Price ("இன்று நெல் விலை என்ன?")

Code reads the mandi table and answers with the top markets, price per quintal and per kg, and the trend. It always starts with "மாதிரி தரவு, உண்மையான விலை அல்ல" (sample data, not the real price), because live Agmarknet/eNAM prices are not connected yet.

#### f) Everything else: search + Gemma (RAG)

For questions like "கரும்பு சாகுபடி எப்படி?", "மாட்டுக்கு கோமாரி நோய் வந்தா என்ன செய்யணும்?", "PM கிசான் பணம் எப்போ வரும்?":

1. **Search (BM25 keyword search)** over 180 chunks: knowledge pages, rice pests, crop facts, the crop calendar, schemes, pesticide uses (without doses), the 30 leaf diseases and the 8 non-disease problems. Tamil words get extra English search hints ("மாடு" → "cattle veterinary foot and mouth disease"), and Tamil words are matched by their first letters so suffixes don't matter. Weak matches (score under 6) are dropped so unrelated pages don't confuse the answer.
2. **One Gemma call** with: the facts found, the last 8 turns of the chat (so follow-up questions work), and a system prompt that says:
   - reply in simple spoken Tamil, like a village agriculture officer;
   - answer in 2 to 4 short sections with headings (பதில், முக்கியக் குறிப்புகள், இப்போது என்ன செய்ய வேண்டும், தடுப்பு முறை …);
   - every number, date, price, scheme amount and chemical name must come from the facts;
   - if the facts don't cover the question (another crop, animals, mushroom, markets …), answer from established Tamil Nadu practice **without** exact amounts, and add a line to confirm with the officer, vet or 1551;
   - never give a pesticide dose (the dose engines do that); mention non-chemical options first;
   - never refuse a farming question; for a non-farming question, say politely that it is a farming helper.
3. For "which crop is best for this season here?", the app's own **suitability engine** (the same one My Farm uses) ranks crops by soil and sowing months, and Gemma only explains the result.
4. For a crop problem described in words ("இலை மஞ்சளா இருக்கு"), Gemma lists the likely causes (including water, nutrients and age, not only disease), what to check in the field to tell them apart, and safe first steps, and the app asks for a leaf photo.
5. If a pest is mentioned that has approved products, a button "<pest> மருந்து எவ்வளவு?" appears and opens the dose flow.

#### g) Photo disease diagnosis — see section 6.

### 5.5 Step 4: safety checks on every sentence Gemma writes

Gemma's answer streams sentence by sentence, and each sentence is checked **before** it is shown:

- **Number guard** (`ai/guards.py`): a number that is not in the facts or in the farmer's own words blocks the sentence. Tamil number words are included. Allowed always: 0, 1, 1551, 14447.
- **Unsafe phrase guard:** "measure with the bottle cap" style advice is blocked.
- If a sentence is blocked, Gemma is asked once more at temperature 0 to continue using only numbers from the facts. If that also fails, the rest of the answer is written from the facts by code.
- If Gemma fails or returns nothing, the app answers from the top search result. If everything fails, the farmer gets "உறுதியாகத் தெரியவில்லை. வேளாண் அலுவலரைக் கேளுங்கள் அல்லது 1551 அழையுங்கள்." The farmer never gets an empty or half reply.

### 5.6 Step 5: the voice of the answer

- `ai/textnorm.py` turns screen text into what a person would say: no bullets, symbols or links; "24–28" → "24 முதல் 28 வரை"; helplines read digit by digit; "/ha" → "ஹெக்டேருக்கு"; "கி.மீ" → "கிலோமீட்டர்"; English units spoken in full.
- Each sentence becomes its own clip, made 3 to 4 at a time with the **Pallavi** neural voice and played in order. The voice starts after the first sentence while the rest is still being written. A short pause is added after each sentence and comma.
- Clips are saved, so "கேளுங்கள்" (Listen) on an old answer plays instantly, even later.

### 5.7 Chats and follow-ups

- Every chat is saved; the drawer lists past chats (rename, delete hides only).
- **Crop health follow-up:** after each answer, Gemma runs in the background (temperature 0, strict JSON) and decides whether the farmer described a crop problem. If yes, two days later My Farm shows "பயிர் இப்போது எப்படி இருக்கு?" with Better / Same / Worse. Reply reopens the same chat. This never slows the answer.

---

## 6. Photo disease diagnosis: how it reads a leaf photo

Supported crops: **rice, tomato, potato, maize, chilli, banana, cotton**: 30 labels (diseases, pests and healthy) plus 8 non-disease problems. Main file: `backend/app/ai/disease.py`.

The rule is that **several independent checks must agree; the app never forces a name.**

### Step 1: photo quality (code, instant)

`vision.quality()` measures:
- size: the shorter side must be at least 300 pixels;
- blur: Laplacian variance must be at least 60 (sharp edges);
- light: average brightness must be above 0.15;
- leaf colour: at least 15 % of pixels must be leaf-coloured (green to yellow-brown, not grey).

A failed check returns a specific retake message ("படம் மங்கலாக உள்ளது, மீண்டும் எடுங்கள்" etc.). A photo with no leaf colours is tried as a pesticide label instead.

### Step 2: three image models vote (all local)

1. **DINOv2-small nearest photos.** The photo is turned into a fingerprint and compared with about 5,000 reference photos of known diseases (PlantDoc field photos, cotton, banana, Paddy Doctor rice). The 7 most similar photos vote for their labels, weighted by similarity. The similarity of the closest photo also tells us whether this looks like any plant we know.
2. **PlantVillage classifier** (DINOv2-based, 38 classes) gives probabilities for tomato, potato, maize, pepper and other classes.
3. **Crop leaf ViT** gives probabilities for rice, maize, potato, wheat, and "Invalid".

Each model's classes are mapped to our 30 labels (`data/disease/labels.csv`). The scores are **fused** with weights 0.5 (nearest photos), 0.25 and 0.25 (classifiers). A classifier votes only for crops it was trained on. These weights were chosen on held-out photos.

If the farmer named the crop ("என் தக்காளி இலை…"), only that crop's labels compete.

### Step 3: Gemma looks at the photo (one call)

Gemma vision gets the photo plus the documented symptoms of the top 3 candidates and of the 8 non-disease problems, and must return JSON:
- is it a plant;
- which crop;
- what is visible (spots, colours, curling, insects);
- which **one** candidate fits, or UNSURE;
- the signs that fit and the signs that don't.

It may choose a non-disease problem (water shortage etc.) only if there are no distinct spots, lesions or mould.

### Step 4: the decision gate (code)

| Situation | What the farmer gets |
|---|---|
| Gemma says not a plant, or closest reference photo similarity under 0.30 (a car scored 0.15, a cup 0.10) | "This is not a plant photo" |
| A plant, but far from every reference (similarity under 0.50, e.g. a coconut leaf 0.42) | "This crop or problem is not in our data" + officer / 1551 |
| Top score at least 0.50, lead over the second at least 0.20, Gemma agrees (or is UNSURE with a very clear score of at least 0.70 on rice, cotton or banana), crops agree | **A name**, with "fairly sure" (score ≥ 0.70) or "likely" |
| Tomato, potato, maize, chilli field photos (hardest) | Gemma must agree explicitly; a documented look-alike in second place with score under 0.70 → "not sure" |
| Gemma sees a non-disease problem and the models don't clearly point to a disease | "This looks like water shortage — not an infection" (always "likely") |
| Anything else | "It may be A or B, not sure" + what to check + officer / 1551 |

Model scores are never shown as "accuracy"; the farmer sees only "fairly sure", "likely" or "not sure".

### Step 5: the answer

- Code writes the first line (crop, suspected problem with its scientific name, how sure).
- Gemma fills the sections **from `knowledge.json` only** (what it is, signs to check, why it happens, how it differs from look-alikes, what to do now, non-chemical first, prevention), with the number guard on every line.
- Code adds the safety lines: chemical caution, "a photo is not a lab test", agriculture officer / KVK / 1551, "send a new photo after 5 days".
- The 3 most similar **reference photos** are shown under the answer, so the farmer can compare.
- For rice, a dose button opens the read-back dose flow. For other crops, follow-up questions like "எந்த மருந்து?" go to the official CIB&RC table.

### How well it works (held-out photos never used as references)

- Image models alone, right label first: cotton 96 %, rice 86 %, banana 68 %, PlantDoc field photos 54 % (right label in the top 3: 100 / 97 / 98 / 83 %).
- Full pipeline with Gemma, 40 photos: **15 confident and right, 0 confident and wrong**, 21 "not sure" (the right label was among the two options in 20 of them), 4 asked for a better photo. All 4 non-plant/unknown test photos got no disease name.
- After adding the non-disease problems: 9 confident and right, still **0 confident and wrong**.
- Known weak spot: tomato/potato/maize/chilli field photos are often "not sure". This is deliberate: a wrong confident answer is worse than "not sure". Real Tamil Nadu farmer photos have not been tested yet.
- Time: 4 to 7 seconds for the photo check, about 17 to 30 seconds for the full written answer.

---

## 7. My Farm (என் வயல்): how it works and where AI is used

My Farm is mostly **plain code over official data**. AI is used only for the "how to do this task" steps and the follow-up classifier, and both are checked by code.

### 7.1 Add a crop: five quick questions

1. **Which crop?** 17 crops, searchable in Tamil, English or Tanglish (a scoring function matches names and local aliases: "nel", "ulundu", "கடலை"). With empty search it shows "best for your land now" first.
2. **Where is the field?** District and village, chosen by the farmer (never pre-selected).
3. **How much land?** Acres or cents.
4. **Sown yet?** Not yet → get a plan first; already sown → start the schedule.
5. **When?** A date, "about 30 days ago", or the crop's stage.

### 7.2 Land report before sowing (suitability engine)

`engines/suitability.py`, plain code with documented thresholds:

| Check | Rule |
|---|---|
| pH | inside the crop's range = good; up to 0.5 outside = needs attention (lime if low, gypsum if high); further = unsuitable |
| Salt (EC) | up to the crop limit = good; up to 1.5 × limit = needs attention (drainage, gypsum); above = unsuitable |
| Soil type | in the crop's preferred soils = good, otherwise needs attention |
| Water | borewell or canal = good; rain only = depends on the crop's water need |
| Season | this month in the crop's sowing months = good, otherwise needs attention |
| N, P, K | shown as low / medium / high information |

The overall colour is the worst check (green / yellow / red). Each chip shows the farmer's value next to the best range, with at most two lines on what to fix. If the crop doesn't fit, 3 alternative crops that fit better are suggested. Soil values come from the village soil data and are labelled as village data, not the farmer's own field.

### 7.3 Shopping list

`services/farm.py → shopping()`: from the crop's calendar and the fertiliser engine, for the farmer's acres:
- seed (with seed treatment and bio-fertiliser where the guide says so), fertilisers (in bags), manure, and other inputs;
- each item marked **must-buy** or **optional**, with its purpose and **when** it is needed ("நாள் 20–25");
- items already used drop off as tasks are done;
- prices are not shown until we have a reliable price source.

### 7.4 Daily schedule (17 crops)

- `engines/schedule.py` turns the crop calendar (261 TNAU-based tasks; days after sowing, or days before harvest like "H-10") into dated tasks from the sowing date.
- Each task has a status: **upcoming**, **do now**, **late but still OK**, or **too late — skip and adjust** (with catch-up advice from the calendar's "if missed" column).
- A day strip shows yesterday, today and the coming days; tap **முடிந்தது** (done) to tick off.
- Pulses get Rhizobium seed treatment and DAP sprays at flowering, groundnut gets gypsum at day 40–45, and so on: each crop has its own plan, not paddy renamed.
- **Weather moves tasks:** the alert rules check each active task against the live forecast. A spray task with rain or wind coming, or a fertiliser task with more than 20 mm of rain in 24 hours, is moved to the next suitable day, and the card says why.

### 7.5 "How to do it" steps (AI, checked by code)

`ai/task_steps.py`. When the farmer taps a task:
1. Gemma gets the task's own facts: the calendar row, amounts already calculated for the farmer's acres, the stage, weather to avoid, the pest's signs, damage threshold and bio options, plus the matching TNAU page.
2. It writes 3 to 6 practical steps in Tamil.
3. Code checks every step: a number not in the facts → dropped; a pesticide name not in the task's facts → dropped; bottle-cap advice → dropped.
4. Too few steps left, or Gemma fails → steps written by code from the data.
5. The steps are saved, so the next tap is instant.

A "problem found" check task opens the dose cards (bio first) from the dose engine.

### 7.6 Alerts bell

`services/alerts.py`, templates only (no AI). Every 3 hours and at 05:00 the scheduler:
- checks every active task against the weather rules → **red** (critical) alerts like "இன்று மருந்து தெளிக்காதீர்கள்: மழை அல்லது பலத்த காற்று வரலாம்", with the new date;
- lists today's tasks with amounts → **yellow** alerts;
- checks pest-favourable weather for the crop's own pests at its current stage (blast: humidity ≥ 90 %, 20–28 °C for 2 days; brown planthopper: ≥ 80 %, 25–30 °C for 3 days; sheath blight: ≥ 90 %, 28–32 °C for 2 days) → **green** information alerts;
- adds claim reminders.

The bell groups them as critical, warning and information, and shakes for critical alerts until the farmer taps OK. Audio for each alert is made in the background, so "Listen" plays instantly.

### 7.7 Follow-up cards

From Ask (section 5.7): "How is the crop now?" cards appear two days after the farmer reported a problem.

---

## 8. Weather tab (வானிலை)

- Data: **Open-Meteo live forecast** for the farmer's village (from the village's coordinates).
- Shows: current temperature and sky, today's rain chance, update time, "What to do today" (the first line of each active weather alert), and a 7-day list with high/low temperature and rain chance.
- Listen button reads it aloud.
- Same 30-minute cache as Ask, so the two always agree.
- Offline: the last forecast with a "cached" badge.

---

## 9. Mandi (சந்தை விலை)

`engines/mandi.py`, plain code:
- price per quintal → per kg;
- trend: rising / falling / steady, counted over consecutive days;
- **best market after transport**: price minus distance × ₹10 per km per quintal, from the farmer's village;
- tabs: My crops / All crops (16), with search in Tamil, English or Tanglish.

The prices are **sample data** in the Agmarknet format, starting from the official MSP (or the MandiPulse all-India average where there is no MSP). Crops with no published price say "price not available yet". The screen marks the data as sample; live Agmarknet / eNAM prices are the next step.

---

## 10. Schemes (திட்டங்கள்)

- 5 schemes: PM-KISAN, PMFBY crop insurance, Kisan Credit Card, Soil Health Card, Tamil Nadu Agriculture Department schemes 2026-27, each with benefit, who can apply, documents and where to apply, in Tamil and English.
- `engines/schemes.py` checks eligibility rules (land owner, crop, district, acres) against the farmer's answers and says "you may qualify because …", "you don't qualify", or "we need one more answer". It never promises eligibility.
- Ask answers scheme questions from the same data.

---

## 11. Crop-loss claim (இழப்பீடு)

`services/claim.py`. **Code decides the questions, the path and every task.** The AI does only two small jobs.

1. The farmer tells what happened once, by voice or text.
2. **Gemma pulls out facts** (crop, acres, cause, date, village). Code checks each fact against the words actually said and reads them back ("புரிந்தது: …").
3. Only missing details are asked, one at a time, with tap answers (ஆம் / இல்லை / தெரியாது).
4. Path chosen by code: insured and within 72 hours → on time; insured and later → late; not insured → other help.
5. **Four guided photos** (whole field from the bund, close-up, field with a landmark, the farmer in the field) with quality check, time and GPS. Gemma vision only advises whether damage is visible; a photo is never rejected for this.
6. A one-page Tamil + English **report** (download as PDF or share). It always says it is not an official assessment and never promises an amount.
7. A **to-do list** from `claim_rules.json` with a 72-hour timer, a "Call 14447" button with a what-to-say script, a docket number field, and tick-off.
8. **"Need help?"**: Gemma only names which situation the farmer means (e.g. "14447 not answering"); code then adds, completes or moves a task from the rules file. Anything unclear → ask the AAO / 1551.
9. Hourly reminders appear on My Farm.

---

## 12. Language, voice and design for farmers

- One tap chooses Tamil or English; everything follows, including the AI's answers and the voice.
- Tamil answers are written "the way a village agriculture officer talks", with common farm words (urea, DAP, tank, spray) kept as farmers say them.
- Large text and tap targets, simple icons, colour used sparingly: green for main actions, amber for warnings, red only for Claim and critical alerts.
- A farmer can do everything by voice: speak the question, hear the answer.

---

## 13. Safety rules built into the app

1. **No AI-written doses.** Pesticide and fertiliser amounts come only from official tables, calculated by code.
2. **Read-back before any dose or fertiliser answer.**
3. **Number guard** on every AI sentence (Ask, photo answers, task steps).
4. **Measuring cup, never bottle cap.**
5. **Waiting days before harvest** shown with every pesticide.
6. **Bio and non-chemical options first.**
7. **"Not sure" is allowed** and always points to the agriculture officer or Kisan Call Centre **1551**.
8. **Sample and unchecked data are labelled.**
9. **Fixed sentences live in reviewed language files**, not in code.
10. **Never an empty reply**: every failure ends with a real, safe answer.

---

## 14. Speed

| Answer type | Typical time (warm) |
|---|---|
| Understanding a clear question (code) | ~0.3 s |
| Weather, spray time, price, dose, fertiliser (code) | 0.1 to 6 s |
| General question with Gemma | first words 5 to 12 s, full answer 8 to 30 s |
| Photo check | 4 to 7 s; full photo answer 17 to 30 s |
| Voice | starts with the first finished sentence |

Speed tricks: code routing instead of an AI call; Gemma and speech models kept in memory; Gemma's fixed instructions kept identical between calls so Ollama reuses its work; voice clips made in parallel; follow-up checks run in the background.

---

## 15. Testing and checking

- **129 automated tests** (pytest): dose maths, the official pesticide table, Tamil product-name matching (no false matches on 825 ordinary Tamil lines), schedules for all 17 crops, suitability, alerts, weather routing and answers, follow-ups, claim flow, and a test that no Tamil sentence is written in code.
- **Photo evaluation** on held-out photos (`backend/scripts/eval_disease.py`).
- **Voice checks**: 3 Tamil speech models compared (`tests/voice/MODEL_COMPARE.md`); both Tamil voices read back by IndicConformer (Pallavi 2.8 %, Vani 2.4 % character errors).
- **Live question runs** through the real app: about 50 Tamil, Tanglish and English questions (weather, spraying, doses, schemes, other crops, animals, greetings, off-topic).
- **Demo check** script runs the main demo steps against the live server.

---

## 16. Honest limits (what is not finished)

- Mandi prices are sample data; live Agmarknet / eNAM is next.
- The natural voice needs internet; without it the app uses the offline Tamil voice.
- Photo diagnosis covers 7 crops and is often "not sure" on tomato, potato, maize and chilli field photos; no real Tamil Nadu farmer photos have been tested yet.
- Most data rows (calendar, knowledge pages) are from TNAU guides but marked "not yet checked by an expert".
- General answers that need Gemma take 8 to 30 seconds on a 16 GB Mac.
- Ask does not yet use the new non-paddy schedules when answering "what should I do next?".
- Some Gemma Tamil answers contain small spelling slips or English words.

---

## 17. Where things are in the code

| Area | Files |
|---|---|
| Ask agent (flow, paths, streaming) | `backend/app/ai/agent.py` |
| Question router and slot reading | `backend/app/ai/interpreter.py`, `glossary.py` |
| Search + Gemma answer | `backend/app/ai/answer.py`, `rag.py`, `llm.py` |
| Weather answers | `backend/app/ai/weather_answer.py`, `services/open_meteo.py`, `engines/weather_rules.py` |
| Safety guards | `backend/app/ai/guards.py` |
| Pesticides | `backend/app/ai/pesticide.py`, `engines/cib.py`, `engines/dose.py`, `scripts/import_cib.py` |
| Photo diagnosis and label reading | `backend/app/ai/disease.py`, `vision.py` |
| Speech in / out | `backend/app/ai/audio.py`, `stt.py`, `tts.py`, `textnorm.py` |
| My Farm | `backend/app/services/farm.py`, `engines/schedule.py`, `suitability.py`, `fertiliser.py`, `ai/task_steps.py` |
| Alerts and follow-ups | `backend/app/services/alerts.py`, `followups.py`, `scheduler.py` |
| Claim | `backend/app/services/claim.py`, `data/claim_rules.json` |
| Mandi, schemes | `engines/mandi.py`, `engines/schemes.py` |
| Screens | `frontend/src/features/*` (ask, myfarm, weather, mandi, schemes, claim, language, about) |
| All fixed texts | `frontend/src/i18n/ta.json`, `en.json` |
| Data | `data/*.csv`, `data/knowledge/*.md`, `data/disease/*`, `data/pesticides/*` |
