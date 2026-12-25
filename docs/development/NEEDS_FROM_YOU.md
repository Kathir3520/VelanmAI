# Things only you can do

Tick each box when done. I keep building with clearly labelled SAMPLE data until your real files arrive.
After you drop real files into `data/`, run: `cd ~/farm-assistant && .venv/bin/python -m backend.scripts.import_all`

## Accounts / models
- [x] IndicConformer licence — already accepted on your Hugging Face account (checked).

## Data
Your real data pack (farm_data_real) is imported. Every row is still `verified=no`, so the app shows "Not yet checked" on it.
- [ ] **Check the doses:** open `data/pesticide_use.csv`, compare each dose and waiting period with the source link, and set `verified=yes` only on rows a person has checked. Then run the importer (command above).
- [ ] **Your village soil values** (skipped for now, as you asked): real Soil Health Card values for your villages → `data/soil_village.csv` (columns as in the file, with lat/lon). **New (Round 3):** you may also fill `block` and `block_ta` (the block / வட்டாரம் name) — then Add crop asks District → Block → Village. Until then the Block step is skipped, and the soil part of the suitability card is **Sample data**.
- [ ] `data/weather_rules.csv` + `data/pest_weather_rules.csv` — still sample; confirm thresholds with TNAU and set `verified=yes`.
- [ ] `data/claim_rules.json` — deadlines, 33 % threshold and helplines come from your pack; the to-do task texts are still sample. Check them against PMFBY guidelines.
- [ ] Mandi prices are sample data (by design for the hackathon).

## Photos / voice for testing
- [x] Paddy Doctor images — used (200 per class, 20 per class held out; the photo search put the right label first for 88 of 100 held-out photos, but with the Gemma check the full answer was 23 correct, 77 "not sure", 0 wrong). Optional: the folder takes 494 MB; the index needs only the 1,000 used photos, so you may delete the rest yourself.
- [ ] (skipped for now, as you asked) 20 of your own paddy leaf photos → `data/test_sets/photos/` + fill `labels.csv` (image, expected_label = a pest_id such as `blast`, `brown_spot`, `bacterial_leaf_blight`, `hispa`, `healthy`). Then `eval_photos` gives correct / unsure / wrong.
- [ ] (skipped for now, as you asked) 30 WhatsApp voice notes (today's voice test used only synthetic robot-voice clips: 8/8 understood, but real farmer voices are needed for a true score) (Tamil farming questions, 4 regions) → convert to `.wav` in `data/test_sets/voice/` + fill `labels.csv` (audio, expected_text, expected_intent, region).
- [ ] 4 photos for the disaster-claim demo (whole field, damage close-up, field corner, other damage).

## Photo diagnosis (Round 4)
- [ ] **Check the disease facts:** open `data/disease/knowledge.json` and compare each entry with its source link (TNAU / ICAR / extension pages). Every entry is `verified=no` until a person checks it.
- [ ] **Real photos from Tamil Nadu fields:** 10–20 of your own photos (tomato, banana, cotton, rice; sick and healthy) → put them in `data/disease/test_sets/mine/` and list them in `labels.csv` (image, expected_label from `data/disease/labels.csv`). The current test used public datasets only.
- [ ] Licences: the PlantVillage classifier is CC BY-SA 4.0 and the photo datasets are CC BY 4.0 (credit the authors if you publish the app; see `backend/scripts/setup_disease_models.py`).

## Round 5
- [ ] **Listen to the new voice** (`~/Downloads/tamil_voice_compare/v2/`, files `ta-IN-PallaviNeural_*` and `app_answer/`). A male voice is also free: set `TTS_TA_NEURAL_VOICE=ta-IN-ValluvarNeural` in `.env`.
- [ ] **The new voice needs internet** (Microsoft Edge read-aloud service, free, no account; not an official paid API, so it could change). Without internet the app uses Vani. Keep Wi-Fi/hotspot on at the demo.
- [ ] **Check the new crop schedules** in `data/crop_calendar.csv` (all `verified=no`). Least sure: maize weeding / earthing-up days, wheat N split, ragi top-dress day, avarai (no TNAU page found).
- [ ] Your planned Tenai crop was deleted during testing at night; I restored it from the backup (same id, date, acres).
## Pesticide doses (Round 4, CIB&RC check)
- [ ] **Rice doses that differ from the official CIB&RC table (as on 30.09.2026).** Your file `data/pesticide_use.csv` was not changed. Please decide each one:
  - Flubendiamide 39.35 % SC: your file 50 ml/ha; CIB&RC lists only Flubendiamide 20 % WG at 125 g/ha for rice.
  - Copper hydroxide 53.8 % DF (2 rows): your file 1500 g/ha; CIB&RC has 61.41 % WG at 1250 g/ha and 77 % WP at 2000 g/ha.
  - Propiconazole 25 % EC, sheath blight: your file 250 ml/ha; CIB&RC 500 ml/ha in 750 L water, waiting 30 days.
  - Not found in CIB&RC: Metarhizium, the two Pseudomonas products, Neem oil, and Edifenphos (CIB&RC spells it "Ediphenphos"; check that row by hand).
- [ ] The CIB&RC table is the government's registration list. Spot-check a few answers in the app against the PDF page it cites.
## Decision
- [x] **Speed:** keep `gemma4:e4b` (decided 18 Dec). Models are kept loaded and warmed up at start instead.

## Before the live demo
- [ ] Close other big apps. The Mac was short on memory today (6 GB swap in use), so the first spoken question after a pause took 7–17 s to turn into text (then under 2 s).

## Optional (disk space)
- [ ] You have about 30 GB free now (checked 18 Dec, after all phases). Ollama also holds `gemma3:12b` (8.2 GB) and `llama3` (4.7 GB) which this project does not use. If you don't need them: `ollama rm gemma3:12b llama3` frees ~13 GB. I will not delete them myself.
