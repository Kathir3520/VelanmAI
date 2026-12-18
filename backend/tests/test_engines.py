import math
from datetime import date
import pytest
from backend.app.engines import dose, fertiliser, suitability, schedule, schemes

PEST = [
    {"crop_id": "paddy", "pest_id": "leaf_folder", "chemical": "Chlorantraniliprole", "formulation": "18.5 SC", "dose_form_per_ha": 150,
     "unit": "ml", "water_l_per_ha": 500, "waiting_days": 40, "type": "insecticide", "combination_allowed": "no", "source_url": "u"},
    {"crop_id": "paddy", "pest_id": "blast", "chemical": "Pseudomonas fluorescens", "formulation": "1% WP", "dose_form_per_ha": 1000,
     "unit": "g", "water_l_per_ha": 500, "waiting_days": 0, "type": "bio", "combination_allowed": "no", "source_url": "u"},
    {"crop_id": "paddy", "pest_id": "blast", "chemical": "Tricyclazole", "formulation": "75 WP", "dose_form_per_ha": 300,
     "unit": "g", "water_l_per_ha": 500, "waiting_days": 30, "type": "fungicide", "combination_allowed": "no", "source_url": "u"},
]
FERTS = [{"product": "Urea", "n_pct": 46, "p2o5_pct": 0, "k2o_pct": 0, "bag_kg": 45},
         {"product": "DAP", "n_pct": 18, "p2o5_pct": 46, "k2o_pct": 0, "bag_kg": 50},
         {"product": "MOP", "n_pct": 0, "p2o5_pct": 0, "k2o_pct": 60, "bag_kg": 50}]
PADDY = {"crop_id": "paddy", "name_en": "Paddy", "name_ta": "நெல்", "variety": "CO 51", "npk_n_kg_per_ha": 120, "npk_p_kg_per_ha": 40,
         "npk_k_kg_per_ha": 40, "ph_min": 5.5, "ph_max": 7.5, "ec_max": 3, "soil_pref": ["clay", "clay_loam"], "water_need": "high",
         "sowing_months": ["12", "1"]}


# ---- 8.1 dose
def test_dose_formula_2_acres_16l_tank():
    d = dose.calc_dose(PEST, "paddy", "leaf_folder", "chlorantraniliprole", 2, 16)
    ha = 2 * 0.4047
    assert d["per_tank"] == round(150 / 500 * 16, 1) == 4.8
    assert d["tanks"] == math.ceil(500 * ha / 16) == 26
    assert d["total_product"] == round(150 * ha, 1) == 121.4
    assert d["waiting_days"] == 40 and d["measuring_cup"] and d["mixing_allowed"] is False and d["source_url"] == "u"


def test_dose_rejects_unapproved_and_lists_approved():
    with pytest.raises(dose.DoseError) as e:
        dose.calc_dose(PEST, "paddy", "blast", "chlorantraniliprole", 1, 15)
    assert e.value.code == "not_approved"
    assert [r["chemical"] for r in e.value.approved] == ["Pseudomonas fluorescens", "Tricyclazole"]  # bio first


def test_dose_bad_input():
    with pytest.raises(dose.DoseError):
        dose.calc_dose(PEST, "paddy", "leaf_folder", "chlorantraniliprole", 0, 15)


# ---- 8.2 fertiliser
def test_fertiliser_formula():
    f = fertiliser.calc_fertiliser(PADDY, 1, {"N": 1, "P": 1, "K": 1}, FERTS)
    ha = 0.4047
    n, p, k = 120 * ha, 40 * ha, 40 * ha
    dap = p / 0.46
    urea = (n - dap * 0.18) / 0.46
    mop = k / 0.6
    got = {x["product"]: x for x in f["products"]}
    assert got["DAP"]["kg"] == round(dap, 1) and got["DAP"]["bags"] == math.ceil(dap / 50)
    assert got["Urea"]["kg"] == round(urea, 1) and got["Urea"]["bags"] == math.ceil(urea / 45)
    assert got["MOP"]["kg"] == round(mop, 1)


def test_soil_factor_low_n_increases_urea():
    adj = [{"nutrient": "N", "rating": "L", "factor": 1.25}, {"nutrient": "N", "rating": "M", "factor": 1.0}]
    f = fertiliser.soil_factors(adj, {"N": "L", "P": "M", "K": "M"})
    assert f == {"N": 1.25, "P": 1.0, "K": 1.0}


def test_splits_sum_to_season_total():
    splits = [{"task_id": "b", "n": 25, "p": 100, "k": 50}, {"task_id": "t1", "n": 25, "p": 0, "k": 0},
              {"task_id": "t2", "n": 25, "p": 0, "k": 50}, {"task_id": "t3", "n": 25, "p": 0, "k": 0}]
    s = fertiliser.calc_splits(PADDY, 2, {"N": 1, "P": 1, "K": 1}, splits, FERTS)
    whole = {x["product"]: x["kg"] for x in fertiliser.calc_fertiliser(PADDY, 2, {"N": 1, "P": 1, "K": 1}, FERTS)["products"]}
    tot = {x["product"]: x["kg"] for x in s["total"]}
    for k in whole:
        assert abs(whole[k] - tot[k]) <= 0.3
    assert [p["product"] for p in s["per_task"]["t1"]] == ["Urea"]


# ---- 8.3 suitability
def test_suitability_green_yellow_red():
    soil = {"ph": 7.0, "ec": 1, "n_rating": "L", "p_rating": "M", "k_rating": "M"}
    assert suitability.evaluate(PADDY, soil, "clay", "canal", 12)["colour"] == "green"
    y = suitability.evaluate(PADDY, {**soil, "ph": 7.9}, "clay", "canal", 12)
    assert y["colour"] == "yellow" and y["fixes"] == ["gypsum"]
    assert suitability.evaluate(PADDY, {**soil, "ph": 8.4}, "clay", "canal", 12)["colour"] == "red"
    assert suitability.evaluate(PADDY, soil, "clay", "rain", 12)["colour"] == "red"
    assert suitability.evaluate(PADDY, soil, "clay", "canal", 3)["colour"] == "yellow"  # off season


def test_alternatives_exclude_current_and_red():
    gram = {**PADDY, "crop_id": "blackgram", "name_en": "Black gram", "water_need": "low", "ph_max": 8.5, "soil_pref": ["clay"]}
    alts = suitability.alternatives([PADDY, gram], "paddy", {"ph": 8.4, "ec": 1}, "clay", "rain", 12)
    assert [a["crop_id"] for a in alts] == ["blackgram"]


# ---- 8.4 schedule
CAL = [{"crop_id": "paddy", "method": "transplanted", "task_id": "a", "due_from_day": "10", "due_until_day": "12", "late_until_day": "15", "if_missed": "skip", "stage": "nursery"},
       {"crop_id": "paddy", "method": "transplanted", "task_id": "h", "due_from_day": "H-3", "due_until_day": "H+3", "late_until_day": "H+8", "if_missed": "do_late", "stage": "harvest"}]


def test_schedule_dates_and_harvest_relative():
    t = schedule.build_tasks(CAL, "paddy", "transplanted", 110, date(2026, 1, 1))
    assert t[0]["due_date"] == date(2026, 1, 11) and t[1]["day_from"] == 107 and t[1]["day_late"] == 118


def test_catch_up_states():
    f, u, l = date(2026, 1, 11), date(2026, 1, 13), date(2026, 1, 16)
    assert schedule.classify(f, u, l, "skip", date(2026, 1, 10)) == "upcoming"
    assert schedule.classify(f, u, l, "skip", date(2026, 1, 12)) == "do_now"
    assert schedule.classify(f, u, l, "skip", date(2026, 1, 15)) == "late_ok"
    assert schedule.classify(f, u, l, "skip", date(2026, 1, 20)) == "skipped"
    assert schedule.classify(f, u, l, "do_late", date(2026, 1, 20)) == "skipped"
    assert schedule.classify(f, u, l, "skip", date(2026, 1, 20), "done") == "done"


# ---- 8.7 schemes
def test_scheme_matcher():
    s = {"eligibility_json": {"owner": True, "crops_any": ["paddy"]}}
    assert schemes.match(s, {"crops": ["paddy"]})["eligible"] is None
    assert schemes.match(s, {"crops": ["paddy"], "owner": True})["eligible"] is True
    assert schemes.match(s, {"crops": ["paddy"], "owner": False})["eligible"] is False
    assert schemes.match({"eligibility_json": {"acres_max": 5}}, {"acres": 8})["eligible"] is False
    assert schemes.match({"eligibility_json": {}}, {})["reasons"] == ["all_farmers"]


def test_real_paddy_calendar_fertiliser_matches_npk_per_acre():
    """Data pack check: the paddy calendar's urea/DAP/MOP per acre must supply N 60.7 / P2O5 20.2 / K2O 20.2 kg (±0.5)."""
    from backend.app import refdata
    from backend.app.engines import fertiliser
    from backend.app.services.farm import fert_product
    cal = [r for r in refdata.rows("crop_calendar") if r["crop_id"] == "paddy" and r["method"] == "transplanted"]
    if not any(fert_product(r.get("input_id")) for r in cal):
        import pytest; pytest.skip("real calendar not loaded")
    need = fertiliser.fixed_plan(cal, 1.0, refdata.rows("fertilisers"), fert_product)["need_kg"]
    assert abs(need["N"] - 60.7) <= 0.5 and abs(need["P2O5"] - 20.2) <= 0.5 and abs(need["K2O"] - 20.2) <= 0.5, need
