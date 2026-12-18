# Data files — what they are and how to fill them

**Rule:** facts come only from these files. The AI never makes up a dose, price, date or disease.

- Every CSV row needs a `source_url` (the exact page or PDF the value came from).
- Set `verified=yes` **only** after a person has checked the value against that source. Rows with `verified=no` show an "Unverified" badge in the app.
- Text that contains a comma must be inside double quotes, e.g. `"rain, wind"`.
- Lists inside one cell use `;` (semicolon), e.g. `clay;clay_loam`.

**How the app chooses files:** if `data/<file>.csv` has at least one data row, the app uses it. If it only has the header row, the app uses the SAMPLE file `data/sample/<file>_sample.csv` and shows a "Sample data" label. SAMPLE files are placeholders written by the developer from memory of TNAU pages. They are **not verified**, so do not use them in a real field.

**After you add or change any file, run:**
```
cd ~/farm-assistant && .venv/bin/python -m backend.scripts.import_all
```
It prints, for each file, how many rows were loaded, rejected (with the reason and line number) and unverified. Then restart the backend.

| File | What it holds | Where to get it | How many rows |
|---|---|---|---|
| `crops.csv` | One row per crop **variety**: duration, seed rate (kg/acre), N-P-K (kg/ha), pH range, EC max (dS/m), preferred soils (`clay;clay_loam;…`), water need (`high/medium/low`), sowing months (`6;7`), nursery days, organic inputs (`Name|தமிழ் பெயர்|qty per acre|unit;…`) | TNAU Agritech rice crop production page | Paddy 3–4 varieties + 5–6 other crops (used as alternatives) |
| `crop_calendar.csv` | Tasks with day windows from sowing. `due_from_day`, `due_until_day`, `late_until_day` are days after sowing, or `H-10` = 10 days before harvest. `if_missed` = `skip` or `do_late`. `weather_condition` = `spray/fertiliser/irrigation/harvest/none`. `input_id` = `fert_basal/fert_top1/fert_top2/fert_top3` (computed by the fertiliser calculator) or a fixed input with `qty_per_acre` and `unit` (`g_per_kg_seed` is multiplied by the seed amount). Check tasks: `is_check_task=yes` + `pest_id` | TNAU paddy package of practices | ~25 per method |
| `soil_village.csv` | Village soil: N, P, K (kg/ha), pH, EC, OC, ratings `L/M/H`, lat/lon; optional `block`, `block_ta` (when filled, Add crop asks District → Block → Village) | Soil Health Card Tamil Nadu village data (dataful.in/datasets/24086) or soilhealth.dac.gov.in | Thanjavur + Tirunelveli villages |
| `district_soil.csv` | Dominant soil texture per district | TNAU soils of Tamil Nadu | 2 |
| `soil_adjustment.csv` | Fertiliser factor by soil rating (e.g. N, L → 1.25) | TNAU soil-test-based recommendation | 9 |
| `fertilisers.csv` | Nutrient % and bag size (Urea 46-0-0 45 kg; DAP 18-46-0 50 kg; MOP 0-0-60 50 kg) | Fertiliser bags / FCO | 3–5 |
| `pesticide_use.csv` | Approved uses: crop + pest + chemical + formulation, dose of product per ha, `unit` (`ml`/`g`), water litres per ha, waiting days before harvest, `type` (`insecticide/fungicide/bactericide/bio`), `combination_allowed` | CIB&RC "Major Uses of Pesticides" (ppqs.gov.in) + TNAU crop protection. **Check every row by hand.** | 10–15 |
| `pests.csv` | Pest/disease: Tamil & English names, local names (`;`), symptoms, TNAU threshold text, IPM/bio options, crop days when it appears, Paddy Doctor folder name | TNAU crop protection pages | 8–10 |
| `pest_weather_rules.csv` | Weather that favours a pest: `{"humidity_min":90,"temp_min":20,"temp_max":28,"days":2}` | TNAU advisories | 3–4 |
| `weather_rules.csv` | Task blocking rules: `{"rain_prob_gt":60,"within_hours":12,"wind_kmh_gt":15}` or `{"rain_mm_gt":10,"within_hours":24}` | TNAU guidance | 4 |
| `glossary.csv` | Local word → standard Tamil → English (fixes speech recognition) | TNAU Tamil pages + your voice notes | 50–100 |
| `markets.csv` | Market name, district, lat/lon | Manual | 5 |
| `schemes.csv` | Scheme details. `eligibility_json` examples: `{"owner": true}`, `{"crops_any": ["paddy"]}`, `{"acres_max": 5}`, `{"districts_any": ["Thanjavur"]}`. Leave `last_date` empty if you are not sure — the app then says "see official page" | TN Agriculture Dept / Uzhavan / PMFBY | 5 |
| `claim_rules.json` | Disaster-claim tasks and paths. Copy `sample/claim_rules_sample.json`, check every task, set `"verified": true`, and add the latest relief note and G.O. link | PMFBY Operational Guidelines; latest TN relief G.O. | 3 paths |
| `mandi_sample.csv` (in `sample/`) | Generated SAMPLE prices in Agmarknet format. Make new ones with `.venv/bin/python -m backend.scripts.make_mandi_sample` | Generated — always shown as sample | 3 crops × 5 markets × 14 days |
| `knowledge/*.md` | One TNAU page per file (Tamil or English) for the Ask search. Start the file with:<br>`---`<br>`title: Leaf folder management`<br>`lang: en`<br>`source_url: https://agritech.tnau.ac.in/...`<br>`---` | Copy the text of TNAU pages by hand | ~30 |
| `contingency/*.md` | District contingency plan text (same header as knowledge) | ICAR-CRIDA district contingency plans | 2 |
| `paddy_doctor/<label>/*.jpg` | Reference photos for photo diagnosis. Folders: `normal`, `blast`, `brown_spot`, `bacterial_leaf_blight`, `hispa` (or `tungro`, `dead_heart`) | Kaggle "paddy-disease-classification" | ~100 per folder |
| `test_sets/voice/` | `.wav` voice notes + `labels.csv` (audio, expected_text, expected_intent, region) | Your team | 30 |
| `test_sets/photos/` | Your own paddy photos + `labels.csv` (image, expected_label) | Your team | 20 |

After adding knowledge files, run `.venv/bin/python -m backend.scripts.build_search_index`.
After adding Paddy Doctor images, run `.venv/bin/python -m backend.scripts.build_photo_index`.
