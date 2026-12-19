"""Schemas for every reference data file in /data.

Each dataset: file name, column -> type, required columns, allowed values.
Types: str, float, int, yesno, json, list (semicolon separated).
If the real file `data/<file>` has no data rows, the importer falls back to
`data/sample/<stem>_sample.<ext>` and marks every row as sample.
"""

SOURCE = {"source_url": "str", "verified": "yesno"}

DATASETS = {
    "crops": {
        "file": "crops.csv",
        "columns": {"crop_id": "str", "name_en": "str", "name_ta": "str", "variety": "str", "duration_days": "int",
                    "seed_rate_kg_per_acre": "float", "npk_n_kg_per_ha": "float", "npk_p_kg_per_ha": "float",
                    "npk_k_kg_per_ha": "float", "ph_min": "float", "ph_max": "float", "ec_max": "float",
                    "soil_pref": "list", "water_need": "str", "sowing_months": "list", "nursery_days": "int",
                    "organic_inputs": "str", "support_level": "str", "ph_source": "str", "notes": "str", "aliases": "list", **SOURCE},
        "required": ["crop_id", "name_en", "name_ta", "variety", "duration_days", "ph_min", "ph_max", "water_need"],
        "enums": {"water_need": {"high", "medium", "low"}, "support_level": {"full", "basic"}},
    },
    "crop_stages": {
        "file": "crop_stages.csv",
        "columns": {"crop_id": "str", "stage_id": "str", "stage_en": "str", "stage_ta": "str", "from_day": "int", "to_day": "int",
                    "day_basis": "str", "is_estimated": "str", **SOURCE},
        "required": ["crop_id", "stage_id", "stage_en", "stage_ta", "from_day", "to_day"],
    },
    "crop_calendar": {
        "file": "crop_calendar.csv",
        "columns": {"crop_id": "str", "method": "str", "task_id": "str", "task_en": "str", "task_ta": "str",
                    "due_from_day": "str", "due_until_day": "str", "late_until_day": "str", "if_missed": "str",
                    "weather_condition": "str", "input_id": "str", "qty_per_acre": "float", "unit": "str",
                    "is_check_task": "yesno", "pest_id": "str", "stage": "str", "split_n_pct": "float", "split_p_pct": "float", "split_k_pct": "float", "day_basis": "str", **SOURCE},
        "required": ["crop_id", "method", "task_id", "task_en", "task_ta", "due_from_day", "due_until_day", "late_until_day"],
        "enums": {"method": {"transplanted", "direct"},
                  "if_missed": {"skip", "do_late", "do_now", "do_now_reduce_note", "shift_schedule", "note", ""},
                  "weather_condition": {"spray", "fertiliser", "irrigation", "harvest", "none", "", "no_heavy_rain", "no_rain_24h",
                                        "no_rain_48h", "humid_cloudy", "humid_hot"}},
    },
    "soil_village": {
        "file": "soil_village.csv",
        "columns": {"district": "str", "block": "str", "block_ta": "str", "village": "str", "village_ta": "str", "lat": "float", "lon": "float",
                    "n": "float", "p": "float", "k": "float", "ph": "float", "ec": "float", "oc": "float",
                    "n_rating": "str", "p_rating": "str", "k_rating": "str", "year": "int", **SOURCE},
        "required": ["district", "village", "lat", "lon", "ph", "ec", "n_rating", "p_rating", "k_rating"],
        "enums": {"n_rating": {"L", "M", "H"}, "p_rating": {"L", "M", "H"}, "k_rating": {"L", "M", "H"}},
    },
    "district_soil": {
        "file": "district_soil.csv",
        "columns": {"district": "str", "district_ta": "str", "dominant_texture": "str", "notes": "str", **SOURCE},
        "required": ["district", "dominant_texture"],
    },
    "soil_adjustment": {
        "file": "soil_adjustment.csv",
        "columns": {"nutrient": "str", "rating": "str", "factor": "float", **SOURCE},
        "required": ["nutrient", "rating", "factor"],
        "enums": {"nutrient": {"N", "P", "K"}, "rating": {"L", "M", "H"}},
    },
    "fertilisers": {
        "file": "fertilisers.csv",
        "columns": {"product": "str", "name_ta": "str", "n_pct": "float", "p2o5_pct": "float", "k2o_pct": "float",
                    "bag_kg": "float", **SOURCE},
        "required": ["product", "n_pct", "p2o5_pct", "k2o_pct", "bag_kg"],
    },
    "pesticide_use": {
        "file": "pesticide_use.csv",
        "columns": {"crop_id": "str", "pest_id": "str", "chemical": "str", "chemical_ta": "str", "formulation": "str",
                    "dose_ai_g_per_ha": "float", "dose_form_per_ha": "float", "unit": "str", "water_l_per_ha": "float",
                    "waiting_days": "int", "type": "str", "combination_allowed": "yesno",
                    "dose_form_max_per_ha": "float", "water_l_max": "float", "notes": "str", **SOURCE},
        "required": ["crop_id", "pest_id", "chemical", "formulation", "dose_form_per_ha", "unit", "water_l_per_ha", "type"],
        "enums": {"unit": {"ml", "g", "cc"}, "type": {"insecticide", "fungicide", "bactericide", "bio", "chemical", "bio_release"}},
        # 0 is allowed only for instruction-only rows (egg cards, seed treatment) that carry a note instead of a spray dose
        "positive": ["dose_form_per_ha", "water_l_per_ha"], "positive_unless_notes": True,
    },
    "pests": {
        "file": "pests.csv",
        "columns": {"pest_id": "str", "crop_id": "str", "name_en": "str", "name_ta": "str", "local_names": "list",
                    "type": "str", "symptoms_en": "str", "symptoms_ta": "str", "threshold_text": "str",
                    "threshold_text_ta": "str", "ipm_bio_options": "str", "ipm_bio_options_ta": "str",
                    "stage_days_from": "int", "stage_days_to": "int", "paddy_doctor_label": "str",
                    "etl": "str", "favourable_weather": "str", "stages": "list", "bio_control": "str", "cultural_control": "str", **SOURCE},
        "required": ["pest_id", "crop_id", "name_en", "name_ta", "type"],
        "enums": {"type": {"insect", "disease", "healthy"}},
    },
    "pest_weather_rules": {
        "file": "pest_weather_rules.csv",
        "columns": {"pest_id": "str", "condition": "json", "alert_en": "str", "alert_ta": "str", **SOURCE},
        "required": ["pest_id", "condition", "alert_en", "alert_ta"],
    },
    "weather_rules": {
        "file": "weather_rules.csv",
        "columns": {"task_type": "str", "rule_json": "json", "alert_en": "str", "alert_ta": "str",
                    "advice_en": "str", "advice_ta": "str", **SOURCE},
        "required": ["task_type", "rule_json", "alert_en", "alert_ta"],
        "enums": {"task_type": {"spray", "fertiliser", "irrigation", "harvest"}},
    },
    "glossary": {
        "file": "glossary.csv",
        "columns": {"local_term": "str", "standard_ta": "str", "english": "str", "category": "str", "region": "str",
                    "source": "str", "local_word": "str", "variants": "list", "standard_en": "str", "verified": "yesno"},
        "required": ["standard_ta"],
        "also_sample": True,  # real glossary + the team's draft words (kept, labelled sample) — more ways farmers say things
    },
    "mandi": {
        "file": "mandi_sample.csv",
        "columns": {"date": "str", "market": "str", "district": "str", "commodity": "str", "variety": "str",
                    "min_price": "float", "max_price": "float", "modal_price": "float"},
        "required": ["date", "market", "commodity", "min_price", "max_price", "modal_price"],
        "always_sample": True,
    },
    "markets": {
        "file": "markets.csv",
        "columns": {"market": "str", "market_ta": "str", "district": "str", "lat": "float", "lon": "float"},
        "required": ["market", "district", "lat", "lon"],
    },
    "schemes": {
        "file": "schemes.csv",
        "columns": {"scheme_id": "str", "name_en": "str", "name_ta": "str", "benefit_en": "str", "benefit_ta": "str",
                    "category": "str", "eligibility_json": "json", "who_en": "str", "who_ta": "str", "documents": "str",
                    "documents_ta": "str", "last_date": "str", "where_to_apply": "str", "where_to_apply_ta": "str",
                    "official_url": "str", "eligibility_rules": "json", "how_to_apply_en": "str", "source_url": "str", "verified": "yesno"},
        "required": ["scheme_id", "name_en", "name_ta"],
        "enums": {"category": {"subsidy", "insurance", "loans", "machinery", "organic"}},
    },
    "inputs": {
        "file": "inputs.csv",
        "columns": {"input_id": "str", "name_en": "str", "name_ta": "str", "kind": "str", "fertiliser_product": "str", **SOURCE},
        "required": ["input_id", "name_en", "name_ta", "kind"],
        "enums": {"kind": {"fertiliser", "manure", "bio", "seed", "amendment", "foliar"}},
    },
}

JSON_FILES = {"claim_rules": "claim_rules.json"}
