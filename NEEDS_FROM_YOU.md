# Things only you can do

Tick each box when done. I keep building with clearly labelled SAMPLE data until your real files arrive.
After you drop real files into `data/`, run: `cd ~/farm-assistant && .venv/bin/python -m backend.scripts.import_all`

## Accounts / models
- [x] IndicConformer licence — already accepted on your Hugging Face account (checked).

## Data you collect (templates with headers are in `data/`, see `data/README.md`)
Every row needs the `source_url` it came from. Put `verified=yes` only after a person checked the number against that source.
- [ ] `data/pesticide_use.csv` — 10–15 paddy rows from CIB&RC "Major Uses of Pesticides" + TNAU crop protection PDF. **Every dose must be checked by a person.**
- [ ] `data/crops.csv` — paddy varieties, seed rate, NPK per hectare, pH range etc. from TNAU Agritech paddy page.
- [ ] `data/crop_calendar.csv` — about 25 paddy tasks with day windows from the TNAU package of practices.
- [ ] `data/soil_village.csv` — real Soil Health Card village values for Thanjavur and Tirunelveli (dataful.in dataset 24086 or soilhealth.dac.gov.in). Needs lat/lon for each village.
- [ ] `data/pests.csv` — 8–10 paddy pests/diseases with TNAU threshold text and Tamil names.
- [ ] `data/weather_rules.csv` + `data/pest_weather_rules.csv` — confirm thresholds with TNAU and set `verified=yes`.
- [ ] `data/schemes.csv` — 5 real schemes with last dates and official links.
- [ ] `data/claim_rules.json` — check against PMFBY guidelines; add latest Tamil Nadu relief G.O. note + link.
- [ ] `data/knowledge/*.md` — copy the text of ~20–30 TNAU pages (Tamil + English), one topic per file, with `source_url` at the top.
- [ ] `data/contingency/*.md` — ICAR-CRIDA contingency plans for Thanjavur and Tirunelveli.
- [ ] `data/glossary.csv` — 50–100 local farming words (local word → standard Tamil → English).

## Photos / voice for testing
- [ ] **Paddy Doctor images — needed for photo diagnosis (all phases are built; this is the biggest gap)** (needs a Kaggle login): download "paddy-disease-classification" from Kaggle, then copy **only** these folders, ~100 images each, into `data/paddy_doctor/<folder>/`: `normal`, `blast`, `brown_spot`, `bacterial_leaf_blight`, `hispa` (or `tungro`). Delete the zip afterwards (disk space!). Then run `.venv/bin/python -m backend.scripts.build_photo_index` (or ask me to).
- [ ] 20 of your own paddy leaf photos → `data/test_sets/photos/` + fill `labels.csv` (image, expected_label = a pest_id such as `blast`, `brown_spot`, `bacterial_leaf_blight`, `hispa`, `healthy`). Then `eval_photos` gives correct / unsure / wrong.
- [ ] 30 WhatsApp voice notes (today's voice test used only synthetic robot-voice clips: 8/8 understood, but real farmer voices are needed for a true score) (Tamil farming questions, 4 regions) → convert to `.wav` in `data/test_sets/voice/` + fill `labels.csv` (audio, expected_text, expected_intent, region).
- [ ] 4 photos for the disaster-claim demo (whole field, damage close-up, field corner, other damage).

## Decision
- [ ] **Speed:** a warm Tamil answer takes 8–16 s with `gemma4:e4b` (the spec's line is 15 s), plus ~11 s for speech→text. Keep e4b (better Tamil) or switch to `gemma4:e2b` (faster)? Switching deletes e4b first (`ollama rm gemma4:e4b`), so I will only do it if you say so.

## Optional (disk space)
- [ ] You have about 30 GB free now (checked 18 Dec, after all phases). Ollama also holds `gemma3:12b` (8.2 GB) and `llama3` (4.7 GB) which this project does not use. If you don't need them: `ollama rm gemma3:12b llama3` frees ~13 GB. I will not delete them myself.
