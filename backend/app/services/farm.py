"""My Farm logic that glues reference data + engines together."""
import json
from datetime import date, timedelta
from sqlmodel import Session, select
from .. import refdata, clock
from ..db import engine
from ..models.tables import Profile, FarmCrop, TaskInstance
from ..engines import fertiliser, suitability, schedule
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]

def fert_product(input_id):
    """crop_calendar.input_id -> fertilisers.csv product name (via inputs.csv), or None if not a fertiliser."""
    r = refdata.input_row(input_id)
    return r.get("fertiliser_product") if r and r.get("kind") == "fertiliser" else None


def input_names(input_id):
    r = refdata.input_row(input_id)
    return (r["name_en"], r["name_ta"]) if r else (input_id, input_id)
UNIT_TA = {"kg": "கிலோ", "g": "கிராம்", "ml": "மி.லி", "l": "லிட்டர்"}


def get_profile(s: Session) -> Profile | None:
    return s.get(Profile, 1)


def crop_row(crop_id, variety=None):
    rows = refdata.where("crops", crop_id=crop_id)
    if variety:
        rows = [r for r in rows if r["variety"] == variety] or rows
    return rows[0] if rows else None


def soil_rows(district, village):
    return refdata.one("soil_village", district=district, village=village), refdata.one("district_soil", district=district)


def ratings(soil):
    return {"N": soil.get("n_rating"), "P": soil.get("p_rating"), "K": soil.get("k_rating")} if soil else {}


def pest_crop(crop_id):
    """pests.csv / pesticide_use.csv crop id: Samba is long-duration paddy and shares paddy's pest and dose data."""
    return "paddy" if crop_id == "paddy_samba" else crop_id


def pest_days(pest, crop_id):
    """Day window when a pest matters for this crop: pests.csv days, or (Samba) the same stage names on Samba's own stage days."""
    if pest.get("crop_id") == crop_id or not pest.get("stages"):
        return pest.get("stage_days_from") or 0, pest.get("stage_days_to") or 999
    st = [r for r in refdata.stages(crop_id) if r["stage_id"] in pest["stages"]]
    return (min(r["from_day"] for r in st), max(r["to_day"] for r in st)) if st else (0, 999)


def calendar_methods(crop_id):
    return sorted({r["method"] for r in refdata.rows("crop_calendar") if r["crop_id"] == crop_id})


def resolve_method(crop_id, method=None):
    """The calendar method to use for a crop. The add-crop form has no method field (FarmCrop.method defaults to
    'transplanted'), so a crop whose calendar has only another method (e.g. maize 'direct') uses that one."""
    methods = calendar_methods(crop_id)
    if not methods or method in methods:
        return method or "transplanted"
    crop = crop_row(crop_id) or {}
    prefer = "transplanted" if (crop.get("nursery_days") or 0) > 0 else "direct"
    return prefer if prefer in methods else methods[0]


def calendar(crop_id, method):
    m = resolve_method(crop_id, method)
    return [r for r in refdata.rows("crop_calendar") if r["crop_id"] == crop_id and r["method"] == m]


def fert_plan(fc: FarmCrop, profile: Profile):
    crop = crop_row(fc.crop_id, fc.variety)
    soil, _ = soil_rows(profile.district, profile.village)
    factors = fertiliser.soil_factors(refdata.rows("soil_adjustment"), ratings(soil))
    ferts = refdata.rows("fertilisers")
    cal = calendar(fc.crop_id, fc.method)
    if crop and ferts and any(fert_product(r.get("input_id")) for r in cal):
        # real calendar: fixed kg per acre per task (no soil adjustment — the soil values are still sample)
        return fertiliser.fixed_plan(cal, fc.acres, ferts, fert_product)
    splits = [{"task_id": r["task_id"], "n": r.get("split_n_pct") or 0, "p": r.get("split_p_pct") or 0, "k": r.get("split_k_pct") or 0}
              for r in calendar(fc.crop_id, fc.method) if (r.get("input_id") or "").startswith("fert_")]
    if not crop or not ferts:
        return None
    return fertiliser.calc_splits(crop, fc.acres, factors, splits, ferts)


def merge_inputs(items):
    """Add up the same input across tasks; fertiliser bags from fertilisers.csv; big kg -> tonnes."""
    import math
    bag = {f["product"]: f["bag_kg"] for f in refdata.rows("fertilisers")}
    need = {}
    for i in items:
        cur = need.setdefault(i["name_en"], {k: v for k, v in i.items() if k not in ("bags", "bag_kg")} | {"qty": 0})
        cur["qty"] += i["qty"] * (1000 if i["unit"] == "t" else 1)
        if i["unit"] == "t":
            cur["unit"] = "kg"
    for v in need.values():
        if v["name_en"] in bag and v["unit"] == "kg":
            v["bag_kg"] = bag[v["name_en"]]
            v["bags"] = math.ceil(round(v["qty"] / v["bag_kg"], 6))
        if v["unit"] == "kg" and v["qty"] >= 1000 and "bags" not in v:
            v["qty"], v["unit"] = v["qty"] / 1000, "t"
        v["qty"] = round(v["qty"], 2 if v["unit"] == "t" or v["qty"] < 1 else 1)
    return list(need.values())


def task_inputs(row, fc: FarmCrop, crop, plan):
    iid = row.get("input_id")
    if not iid:
        return []
    if iid.startswith("fert_") or fert_product(iid):
        return [{"name_en": p["product"], "name_ta": p["name_ta"], "qty": p["kg"], "unit": "kg", "bags": p["bags"], "bag_kg": p["bag_kg"]}
                for p in (plan or {}).get("per_task", {}).get(row["task_id"], [])]
    qty, unit = row.get("qty_per_acre"), row.get("unit") or ""
    if qty is None:
        return []
    if unit == "g_per_kg_seed":
        seed_kg = (crop.get("seed_rate_kg_per_acre") or 0) * fc.acres
        total, unit = qty * seed_kg, "g"
    else:
        total = qty * fc.acres
    en, ta = input_names(iid)
    return [{"name_en": en, "name_ta": ta, "qty": round(total, 2 if total < 1 else 1), "unit": unit}]   # 0.24 kg stays 0.24


def create_tasks(s: Session, fc: FarmCrop, done_ids=()):
    for t in s.exec(select(TaskInstance).where(TaskInstance.farm_crop_id == fc.id)):
        s.delete(t)
    crop = crop_row(fc.crop_id, fc.variety)
    method = resolve_method(fc.crop_id, fc.method)
    for t in schedule.build_tasks(calendar(fc.crop_id, method), fc.crop_id, method, crop["duration_days"], fc.sowing_date):
        s.add(TaskInstance(farm_crop_id=fc.id, task_id=t["task_id"], due_date=t["due_date"], due_until=t["due_until"],
                           late_until=t["late_until"], status="done" if t["task_id"] in done_ids else "pending"))
    s.commit()


def task_view(ti: TaskInstance, fc: FarmCrop, crop, plan, today):
    row = next((r for r in calendar(fc.crop_id, fc.method) if r["task_id"] == ti.task_id), None)
    if not row:
        return None
    st = schedule.classify(ti.due_date, ti.due_until, ti.late_until, row.get("if_missed"), today,
                           "pending" if ti.status == "moved" else ti.status)
    v = {"id": ti.id, "task_id": ti.task_id, "text_en": row["task_en"], "text_ta": row["task_ta"], "status": st,
         "stored_status": ti.status, "moved_reason": ti.moved_reason, "due_date": ti.due_date.isoformat(),
         "due_until": ti.due_until.isoformat(), "late_until": ti.late_until.isoformat(),
         "day": (ti.due_date - fc.sowing_date).days, "weather_condition": row.get("weather_condition") or "none",
         "is_check": row.get("is_check_task") == "yes", "inputs": task_inputs(row, fc, crop, plan),
         "stage": row.get("stage"), "if_missed": row.get("if_missed"), "late_day": (ti.late_until - fc.sowing_date).days,
         "weather_need": row.get("weather_need"), **refdata.meta(row)}
    stg = refdata.one("crop_stages", crop_id=fc.crop_id, stage_id=row.get("stage")) if row.get("stage") else None
    if stg:
        v["stage_en"], v["stage_ta"] = stg["stage_en"], stg["stage_ta"]
    v["catch"] = catch_up(v["status"], row.get("if_missed"))
    if v["is_check"] and row.get("pest_id"):
        pest = refdata.one("pests", pest_id=row["pest_id"])
        if pest:
            v["pest"] = pest_view(pest)
    return v


def catch_up(status, if_missed):
    """Which catch-up advice (texts in ta.json / en.json farm.catch.*) fits a missed task. Rules come from if_missed in the calendar."""
    if status == "skipped":
        return "too_late"
    if status != "late_ok":
        return None
    return {"skip": "skip", "do_now": "do_late", "do_late": "do_late", "do_now_reduce_note": "do_late_check",
            "shift_schedule": "shift", "note": "note"}.get(if_missed or "", "do_late")


def stage_list(crop_id, day):
    out = []
    for r in refdata.stages(crop_id):
        out.append({"stage_id": r["stage_id"], "stage_en": r["stage_en"], "stage_ta": r["stage_ta"], "from_day": r["from_day"],
                    "to_day": r["to_day"], "estimated": str(r.get("is_estimated") or "").startswith("yes")})
    cur = refdata.stage_at(crop_id, day)
    for x in out:
        x["current"] = bool(cur) and x["stage_id"] == cur["stage_id"]
        x["done"] = day > x["to_day"]
    return out


def crop_facts(crop):
    """Basic-plan crops: facts straight from crops.csv (no daily tasks)."""
    return {k: crop.get(k) for k in ("variety", "duration_days", "seed_rate_kg_per_acre", "npk_n_kg_per_ha", "npk_p_kg_per_ha",
                                      "npk_k_kg_per_ha", "water_need", "organic_inputs", "notes", "sowing_months")} | refdata.meta(crop)


def pest_view(p):
    return {"pest_id": p["pest_id"], "name_en": p["name_en"], "name_ta": p["name_ta"], "threshold_en": p.get("threshold_text"),
            "threshold_ta": p.get("threshold_text_ta"), "ipm_en": p.get("ipm_bio_options"), "ipm_ta": p.get("ipm_bio_options_ta"), "threshold_not_stated": bool(p.get("threshold_not_stated")),
            "symptoms_en": p.get("symptoms_en"), "symptoms_ta": p.get("symptoms_ta"), **refdata.meta(p)}


def crop_summary(s: Session, fc: FarmCrop, profile: Profile, full=False):
    crop = crop_row(fc.crop_id, fc.variety)
    today = clock.today()
    plan = fert_plan(fc, profile)
    tis = s.exec(select(TaskInstance).where(TaskInstance.farm_crop_id == fc.id).order_by(TaskInstance.due_date)).all()
    tasks = [v for v in (task_view(t, fc, crop, plan, today) for t in tis) if v]
    method = resolve_method(fc.crop_id, fc.method)
    built = schedule.build_tasks(calendar(fc.crop_id, method), fc.crop_id, method, crop["duration_days"], fc.sowing_date)
    prog = schedule.progress(fc.sowing_date, crop["duration_days"], today)
    st_row = refdata.stage_at(fc.crop_id, prog["day"])
    stage = st_row["stage_id"] if st_row else schedule.stage_for_day(built, prog["day"], crop["duration_days"])
    in7 = today + timedelta(days=7)
    out = {
        "id": fc.id, "crop_id": fc.crop_id, "variety": fc.variety, "acres": fc.acres, "method": method, "path": fc.path,
        "status": fc.status, "water_source": fc.water_source, "sowing_date": fc.sowing_date.isoformat(), "today": today.isoformat(),
        "name_en": crop["name_en"], "name_ta": crop["name_ta"], **prog, "stage": stage,
        "stage_en": st_row["stage_en"] if st_row else None, "stage_ta": st_row["stage_ta"] if st_row else None,
        "support_level": crop.get("support_level") or "full",
        "has_plan": bool(calendar(fc.crop_id, fc.method)), "stages": stage_list(fc.crop_id, prog["day"]),
        "next_task": next(({"text_en": t["text_en"], "text_ta": t["text_ta"], "day": t["day"], "due_date": t["due_date"], "status": t["status"]}
                           for t in tasks if t["status"] in ("do_now", "late_ok", "upcoming")), None),
        # today = open tasks + ones finished whose window is still open (so a tick stays visible today)
        "today_tasks": [t for t in tasks if t["status"] in ("do_now", "late_ok")
                        or (t["status"] in ("done", "no_problem", "problem") and t["due_date"] <= today.isoformat() <= t["due_until"])],
        # missed = recently late tasks only (older skipped ones are just noise for the farmer)
        "missed": [t for t in tasks if (t["status"] == "late_ok") or (t["status"] == "skipped" and t["stored_status"] != "skipped"
                   and date.fromisoformat(t["late_until"]) >= today - timedelta(days=7))],
        "next7": [t for t in tasks if t["status"] in ("upcoming", "do_now", "problem") and date.fromisoformat(t["due_date"]) <= in7],
    }
    if full:
        out["tasks"] = tasks
        out["facts"] = crop_facts(crop)
        active_checks = [t["pest"]["pest_id"] for t in tasks if t.get("pest") and t["status"] in ("do_now", "late_ok", "upcoming")
                         and date.fromisoformat(t["due_date"]) <= today + timedelta(days=14)]
        watch = [p for p in refdata.where("pests", crop_id=pest_crop(fc.crop_id))
                 if p["type"] != "healthy" and pest_days(p, fc.crop_id)[0] <= prog["day"] <= pest_days(p, fc.crop_id)[1]]
        watch.sort(key=lambda p: (p["pest_id"] not in active_checks, active_checks.index(p["pest_id"]) if p["pest_id"] in active_checks else 0))
        out["watch_out"] = [pest_view(p) for p in watch[:4]]
        out["still_needed"] = merge_inputs([i for t in tasks if t["status"] in ("upcoming", "do_now", "late_ok") for i in t["inputs"]])
    return out


# ---- shopping list: crop-specific purchase guide -----------------------------------------------------------------
# Amounts come only from data: calendar qty_per_acre x acres, crops.csv seed rate, the fertiliser plan (bags from
# fertilisers.csv). Items with no reliable amount have qty None. Prices are None (the repo has no input prices).
PURPOSE = {
    "seed": ("For sowing", "விதைப்புக்கு"),
    "fym": ("Organic matter for the soil", "மண்ணுக்கு அங்ககச் சத்து"),
    "trichoderma": ("Seed treatment against seed and soil-borne diseases", "விதை, மண் வழி நோய்களைத் தடுக்க விதை நேர்த்தி"),
    "pseudomonas": ("Seed treatment against blast and other diseases", "குலை நோய் முதலியவற்றைத் தடுக்க விதை நேர்த்தி"),
    "rhizo_pb": ("Seed treatment: adds nitrogen to roots and frees phosphorus", "விதை நேர்த்தி: வேருக்கு தழைச்சத்து தரும், மணிச்சத்தைக் கிடைக்கச் செய்யும்"),
    "rhizobium": ("Seed treatment: adds nitrogen to roots", "விதை நேர்த்தி: வேருக்கு தழைச்சத்து தரும்"),
    "azos": ("Biofertiliser: supplies nitrogen and phosphorus", "உயிர் உரம்: தழை, மணிச்சத்து தரும்"),
    "biofert": ("Biofertiliser for seedling root dip", "நாற்று வேர் நனைக்க உயிர் உரம்"),
    "azospirillum": ("Biofertiliser: supplies nitrogen", "உயிர் உரம்: தழைச்சத்து தரும்"),
    "gypsum": ("Calcium and sulphur for the crop", "பயிருக்கு சுண்ணாம்பு, கந்தகச் சத்து"),
    "dap_foliar": ("2% spray at flowering (20 g per litre of water)", "பூக்கும் போது 2% தெளிப்பு (1 லிட்டர் தண்ணீருக்கு 20 கிராம்)"),
    "Urea": ("Nitrogen", "தழைச்சத்து"),
    "DAP": ("Phosphorus and some nitrogen", "மணிச்சத்து, சிறிது தழைச்சத்து"),
    "MOP": ("Potassium", "சாம்பல் சத்து"),
    "SSP": ("Phosphorus", "மணிச்சத்து"),
}
KIND_GROUP = {"seed": "seeds", "manure": "organic", "bio": "organic", "amendment": "amendment", "foliar": "fertiliser"}
TNAU_PADDY_SB = "https://agritech.tnau.ac.in/expert_system/paddy/cppests_SB.html"
TNAU_FAW = "https://agritech.tnau.ac.in/crop_protection/pdf/2023/CPPS-PSR-August%202023.pdf"
# Non-chemical monitoring items per crop (no pesticide doses). qty only where TNAU data in the repo gives a rate.
PEST_ITEMS = {
    "paddy": [("pheromone_sb", "Pheromone traps (yellow stem borer)", "இனக்கவர்ச்சிப் பொறி (குருத்துப்பூச்சி)", 10, "Watch stem borer moths (TNAU: 10-12 traps per ha)",
               "குருத்துப்பூச்சி அந்துப்பூச்சிகளைக் கண்காணிக்க (ஹெக்டேருக்கு 10-12 பொறிகள்)", TNAU_PADDY_SB)],
    "maize": [("neem_cake", "Neem cake (at last ploughing)", "வேப்பம் புண்ணாக்கு (கடைசி உழவில்)", None, "Soil health; TNAU advice against fall armyworm (250 kg/ha)",
               "மண் வளம்; படைப்புழுவுக்கு எதிராக TNAU பரிந்துரை (ஹெக்டேருக்கு 250 கிலோ)", TNAU_FAW),
              ("pheromone_faw", "Pheromone traps (fall armyworm)", "இனக்கவர்ச்சிப் பொறி (படைப்புழு)", None, "Watch fall armyworm moths", "படைப்புழு அந்துப்பூச்சிகளைக் கண்காணிக்க", TNAU_FAW)],
    "blackgram": [("yellow_sticky", "Yellow sticky traps", "மஞ்சள் ஒட்டும் பொறி", None, "Watch whitefly (spreads yellow mosaic)", "வெள்ளை ஈயைக் கண்காணிக்க (மஞ்சள் தேமல் பரப்பும்)", None)],
    "greengram": [("yellow_sticky", "Yellow sticky traps", "மஞ்சள் ஒட்டும் பொறி", None, "Watch whitefly (spreads yellow mosaic)", "வெள்ளை ஈயைக் கண்காணிக்க (மஞ்சள் தேமல் பரப்பும்)", None)],
    "soybean": [("yellow_sticky", "Yellow sticky traps", "மஞ்சள் ஒட்டும் பொறி", None, "Watch whitefly (spreads yellow mosaic)", "வெள்ளை ஈயைக் கண்காணிக்க (மஞ்சள் தேமல் பரப்பும்)", None)],
    "redgram": [("pheromone_hel", "Pheromone traps (gram pod borer)", "இனக்கவர்ச்சிப் பொறி (காய்ப்புழு)", None, "Watch pod borer moths", "காய்ப்புழு அந்துப்பூச்சிகளைக் கண்காணிக்க", None)],
    "bengalgram": [("pheromone_hel", "Pheromone traps (gram pod borer)", "இனக்கவர்ச்சிப் பொறி (காய்ப்புழு)", None, "Watch pod borer moths", "காய்ப்புழு அந்துப்பூச்சிகளைக் கண்காணிக்க", None)],
    "groundnut": [("pheromone_spod", "Pheromone traps (Spodoptera / leaf miner)", "இனக்கவர்ச்சிப் பொறி (புரோட்டீனியா / சுருள் பூச்சி)", None, "Watch leaf-eating caterpillar moths",
                   "இலை தின்னும் புழுக்களின் அந்துப்பூச்சிகளைக் கண்காணிக்க", None)],
}
PEST_ITEMS["paddy_samba"] = PEST_ITEMS["paddy"]


def _when(days, nursery):
    """[(from, until), ...] (days after sowing) -> short text in en / ta."""
    en, ta = [], []
    for f, u in sorted(set(days)):
        if u < 0:
            e, t = "Before sowing", "விதைப்புக்கு முன்"
        elif f <= 0:
            e, t = ("At nursery sowing", "நாற்றங்கால் விதைக்கும் போது") if nursery else ("At sowing", "விதைக்கும் போது")
        else:
            rng = f"{f}" if f == u else f"{f}–{u}"
            e = f"Day {rng}" + (" (after nursery sowing)" if nursery else "")
            t = (f"நாற்றங்கால் விதைத்த {rng}-ம் நாள்" if nursery else f"{rng}-ம் நாள்")
        if e not in en:
            en.append(e); ta.append(t)
    return (", ".join(en), ", ".join(ta)) if en else (None, None)


def _pending(ti_by_task, task_ids, today, planned):
    """Still to be bought/used: some task that needs it is not done/skipped and not past its late date."""
    if planned or not ti_by_task:
        return True
    for tid in task_ids:
        ti = ti_by_task.get(tid)
        if ti and ti.status not in ("done", "skipped") and ti.late_until >= today:
            return True
    return False


def shopping(fc: FarmCrop, profile: Profile, s: Session | None = None):
    crop = crop_row(fc.crop_id, fc.variety)
    plan = fert_plan(fc, profile)
    method = resolve_method(fc.crop_id, fc.method)
    cal = calendar(fc.crop_id, method)
    dur = crop["duration_days"]
    nursery = method == "transplanted" and (crop.get("nursery_days") or 0) > 0
    today = clock.today()
    day_no = (today - fc.sowing_date).days
    st_row = refdata.stage_at(fc.crop_id, day_no)
    ti_by_task = {}
    if s is not None and fc.id:
        ti_by_task = {t.task_id: t for t in s.exec(select(TaskInstance).where(TaskInstance.farm_crop_id == fc.id))}
    planned = fc.status == "planned"
    soil, _ = soil_rows(profile.district, profile.village)
    photo = ROOT / "frontend" / "public" / "crops" / f"{fc.crop_id}.jpg"
    win = lambda r: (schedule.parse_day(r["due_from_day"], dur), schedule.parse_day(r["due_until_day"], dur))

    def item(group, en, ta, qty, unit, purpose, rows, essential, meta, key, span=False, **extra):
        days = [win(r) for r in rows]
        if span and days:   # one window from the first to the last task (checks, sprays, harvest)
            days = [(min(d[0] for d in days), max(d[1] for d in days))]
        w_en, w_ta = _when(days, nursery) if rows else (extra.pop("when_en", None), extra.pop("when_ta", None))
        it = {"group": group, "key": key, "name_en": en, "name_ta": ta, "qty": qty, "unit": unit if qty is not None else None,
              "purpose_en": purpose[0] if purpose else None, "purpose_ta": purpose[1] if purpose else None,
              "when_en": w_en, "when_ta": w_ta, "essential": essential, "price": None, "image": None,
              "task_ids": [r["task_id"] for r in rows],
              "still_needed": _pending(ti_by_task, [r["task_id"] for r in rows], today, planned) if rows else day_no <= dur,
              **meta}
        it.update(extra)
        return it

    items = []
    # seeds: the calendar's sowing task (method-specific seed rate) or crops.csv
    seed_rows = [r for r in cal if (refdata.input_row(r.get("input_id")) or {}).get("kind") == "seed" and r.get("qty_per_acre")]
    seed_qty = seed_rows[0]["qty_per_acre"] * fc.acres if seed_rows else (crop.get("seed_rate_kg_per_acre") or 0) * fc.acres
    items.append(item("seeds", f"{crop['name_en']} seed ({crop['variety']})", f"{crop['name_ta']} விதை ({crop['variety']})", round(seed_qty, 1), "kg",
                      PURPOSE["seed"], seed_rows, True, refdata.meta(seed_rows[0] if seed_rows else crop), f"seed_{fc.crop_id}",
                      image=f"/crops/{fc.crop_id}.jpg" if photo.exists() else None))
    # fertilisers: season totals from the plan (same numbers as the task cards), bags from fertilisers.csv
    fert_sample = refdata.is_sample("fertilisers")
    per_task = (plan or {}).get("per_task", {})
    for p in (plan or {}).get("total", []):
        rows = [r for r in cal if any(x["product"] == p["product"] for x in per_task.get(r["task_id"], []))]
        basal = any(win(r)[0] <= 0 for r in rows) or any("basal" in r["task_id"] for r in rows)
        items.append(item("fertiliser", p["product"], p["name_ta"], p["kg"], "kg", PURPOSE.get(p["product"]), rows, True,
                          {"verified": False, "sample": fert_sample, "source_url": (rows[0].get("source_url") if rows else None)},
                          p["product"].lower(), bags=p["bags"], bag_kg=p["bag_kg"], basal=basal))
    # organic / bio / amendment / foliar inputs named in the calendar, added up across tasks
    by_input = {}
    for r in cal:
        ir = refdata.input_row(r.get("input_id"))
        if ir and ir["kind"] in KIND_GROUP and ir["kind"] != "seed":
            by_input.setdefault(r["input_id"], (ir, []))[1].append(r)
    for iid, (ir, rows) in by_input.items():
        ins = [i for r in rows for i in task_inputs(r, fc, crop, plan)]
        merged = merge_inputs(ins)
        qty, unit = (merged[0]["qty"], merged[0]["unit"]) if merged else (None, None)
        essential = ir["kind"] != "foliar"
        items.append(item(KIND_GROUP[ir["kind"]], ir["name_en"], ir["name_ta"], qty, unit, PURPOSE.get(iid), rows, essential,
                          refdata.meta(rows[0]), iid))
    # old sample layout: crops.csv organic_inputs as "name_en|name_ta|qty_per_acre|unit"
    for part in (crop.get("organic_inputs") or "").split(";"):
        bits = part.split("|")
        if len(bits) == 4:
            try:
                q = float(bits[2]) * fc.acres
            except ValueError:
                continue
            unit = bits[3]
            if unit == "kg" and q >= 1000:
                q, unit = q / 1000, "t"
            items.append(item("organic", bits[0], bits[1], round(q, 2), unit, None, [], True, refdata.meta(crop), bits[0].lower()))
    # soil amendments: only when the village soil value is outside the crop's range (crops.csv ph_min / ph_max / ec_max)
    soil_info = None
    if soil:
        soil_meta = refdata.meta(soil)
        soil_info = {"ph": soil.get("ph"), "ec": soil.get("ec"), "sample": soil_meta["sample"], "verified": soil_meta["verified"]}
        ph, ec = soil.get("ph"), soil.get("ec")
        before = ("Before sowing", "விதைப்புக்கு முன்")
        if ph is not None and crop.get("ph_min") is not None and ph < crop["ph_min"]:
            items.append(item("amendment", "Agricultural lime", "வேளாண் சுண்ணாம்பு", None, None,
                              (f"Soil pH {ph} is below {crop['ph_min']}: lime raises it (amount from a soil test)",
                               f"மண் கார அமிலத்தன்மை {ph}, {crop['ph_min']}-க்கு குறைவு: சுண்ணாம்பு உயர்த்தும் (அளவு மண் பரிசோதனைப்படி)"),
                              [], True, soil_meta, "lime", when_en=before[0], when_ta=before[1], based_on="soil"))
        high_ph = ph is not None and crop.get("ph_max") is not None and ph > crop["ph_max"]
        high_ec = ec is not None and crop.get("ec_max") is not None and ec > crop["ec_max"]
        if (high_ph or high_ec) and "gypsum" not in by_input:
            why = (f"Soil pH {ph} is above {crop['ph_max']}" if high_ph else f"Soil EC {ec} is above {crop['ec_max']}")
            why_ta = (f"மண் கார அமிலத்தன்மை {ph}, {crop['ph_max']}-க்கு அதிகம்" if high_ph else f"மண் உப்புத்தன்மை (EC) {ec}, {crop['ec_max']}-க்கு அதிகம்")
            items.append(item("amendment", "Gypsum", "ஜிப்சம்", None, None, (why + ": gypsum and good drainage help (amount from a soil test)",
                                                                           why_ta + ": ஜிப்சமும் நல்ல வடிகாலும் உதவும் (அளவு மண் பரிசோதனைப்படி)"),
                              [], True, soil_meta, "gypsum_soil", when_en=before[0], when_ta=before[1], based_on="soil"))
    # pest monitoring (non-chemical only)
    ha = fc.acres * 0.4047
    import math
    for key, en, ta, per_ha, p_en, p_ta, src in PEST_ITEMS.get(fc.crop_id, []):
        checks = [r for r in cal if r.get("is_check_task") == "yes"]
        qty = math.ceil(per_ha * ha) if per_ha else None
        items.append(item("pest", en, ta, qty, "traps" if qty else None, (p_en, p_ta), checks, False,
                          {"verified": False, "sample": False, "source_url": src}, key, span=True))
    # equipment: short, optional, only what this crop's tasks use
    sprays = [r for r in cal if r.get("weather_condition") == "spray" or (refdata.input_row(r.get("input_id")) or {}).get("kind") == "foliar"]
    foliar = [r for r in cal if (refdata.input_row(r.get("input_id")) or {}).get("kind") == "foliar"]
    harvest = [r for r in cal if r["task_id"] in ("harvest", "harvest2", "dry_grain", "dry_pods")]
    eq = {"verified": False, "sample": False, "source_url": None}
    if sprays:
        items.append(item("equipment", "Knapsack sprayer (if you do not have one)", "முதுகுத் தெளிப்பான் (இல்லையென்றால்)", None, None,
                          ("For foliar sprays; any pesticide only when the app's check says so", "இலைவழி தெளிப்புக்கு; பூச்சி மருந்து ஆப் சொல்லும்போது மட்டும்"),
                          sprays, False, eq, "sprayer", span=True))
    if foliar:
        items.append(item("equipment", "Measuring cup or small scale", "அளவுக் கோப்பை / சிறிய தராசு", None, None,
                          ("To weigh 20 g DAP per litre for the spray", "தெளிப்புக்கு லிட்டருக்கு 20 கிராம் டிஏபி அளக்க"), foliar, False, eq, "measure", span=True))
    if harvest:
        items.append(item("equipment", "Tarpaulin and gunny bags", "தார்ப்பாய், சாக்குப் பைகள்", None, None,
                          ("To dry and store the harvest", "அறுவடையைக் காயவைக்கவும் சேமிக்கவும்"), harvest, False, eq, "tarpaulin", span=True))
    return {"items": items, "need_kg": (plan or {}).get("need_kg"), "factors": (plan or {}).get("factors"),
            "sample": refdata.is_sample("crops"), "crop_id": fc.crop_id, "acres": fc.acres, "method": method,
            "day": day_no, "stage": st_row["stage_id"] if st_row else None, "stage_en": st_row["stage_en"] if st_row else None,
            "stage_ta": st_row["stage_ta"] if st_row else None, "soil": soil_info,
            "prices_available": False}


def suitability_for(fc_like: dict, profile: Profile):
    crop = crop_row(fc_like["crop_id"], fc_like.get("variety"))
    soil, dsoil = soil_rows(profile.district, profile.village)
    month = clock.today().month
    texture = dsoil.get("dominant_texture") if dsoil else None
    ev = suitability.evaluate(crop, soil, texture, fc_like.get("water_source"), month)
    ev["alternatives"] = suitability.alternatives(refdata.rows("crops"), crop["crop_id"], soil, texture, fc_like.get("water_source"), month) \
        if ev["colour"] == "red" else []
    ev["soil"] = {k: soil.get(k) for k in ("n", "p", "k", "ph", "ec", "oc", "n_rating", "p_rating", "k_rating", "year")} if soil else None
    ev["soil_meta"] = refdata.meta(soil) if soil else None
    ev["texture"] = texture
    ev["crop"] = {"name_en": crop["name_en"], "name_ta": crop["name_ta"], "variety": crop["variety"]}
    return ev
