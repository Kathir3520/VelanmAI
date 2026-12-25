# Real data pack: import instructions (paste this to Claude Code)

The files in `data/` replace the `*_sample.csv` files. Every row has `source_url` and `verified=no`. Keep the `verified=no` flag and show it in the UI as "Source: TNAU / CIB&RC, not yet checked".

## Do this
1. Copy `data/*.csv`, `data/claim_rules.json` and `data/knowledge/*.md` into the project's `data/` folder. Keep the old `*_sample.csv` files in `data/_old_samples/` and don't delete them.
2. Update the importer so it accepts these **extra columns** without failing. Store them; don't drop them:
   - `crops.csv`: `support_level` (full | basic), `ph_source`, `notes`, `aliases` (`;` separated Tanglish/Tamil names for crop search)
   - `crop_stages.csv` (new file): `crop_id, stage_id, stage_en, stage_ta, from_day, to_day, day_basis, is_estimated`
   - `crop_calendar.csv`: `day_basis`. Days are counted from **nursery sowing**. Transplanting happens at about day 20.
   - `pesticide_use.csv`: `dose_form_max_per_ha`, `water_l_max`, `notes`. Where min ≠ max, show the range and calculate with the **min**.
   - `pests.csv` (new columns): `type, symptoms_en, symptoms_ta, etl, favourable_weather, stages, bio_control, cultural_control`
   - `schemes.csv`: `eligibility_rules` is a JSON string
3. Check that the calendar's `input_id` values match the fertiliser IDs (`urea`, `dap`, `mop`). If `fym`, `pseudomonas`, `biofert` or `seed_paddy` are missing from the inputs table, add them as inputs with no nutrient values.
4. Crop search: match `name_en`, `name_ta` and `aliases` with rapidfuzz. Crops with `support_level=basic` get a stage timeline from `crop_stages.csv` plus Ask, but no task calendar.
5. Rows where `type` is `bio_release` (Trichogramma egg cards) are **not sprays**. The dose engine must not calculate a per-tank amount for them. Show the instruction text from `notes` instead.
6. If `waiting_days` is empty, show "waiting period not stated on label – ask Agri officer". Never show 0 days.
7. Index `knowledge/*.md` in BM25 for Ask. Answers must cite the `Source:` line.
8. Run the importer and the existing tests. Add one test: the sum of paddy calendar fertiliser per acre must equal N 60.7 / P2O5 20.2 / K2O 20.2 kg (±0.5).
9. Update `PROGRESS.md`.

## Not in this pack (still sample / still needed)
- Village soil values (`soil_village_sample.csv`): keep the sample, labelled "sample".
- Mandi prices: keep the sample.
- Cotton, sugarcane, sesame, sunflower: not included yet.
