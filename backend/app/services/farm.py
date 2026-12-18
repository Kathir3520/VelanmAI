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


def calendar(crop_id, method):
    return [r for r in refdata.rows("crop_calendar") if r["crop_id"] == crop_id and r["method"] == method]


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
        v["qty"] = round(v["qty"], 2 if v["unit"] == "t" else 1)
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
    return [{"name_en": en, "name_ta": ta, "qty": round(total, 1), "unit": unit}]


def create_tasks(s: Session, fc: FarmCrop, done_ids=()):
    for t in s.exec(select(TaskInstance).where(TaskInstance.farm_crop_id == fc.id)):
        s.delete(t)
    crop = crop_row(fc.crop_id, fc.variety)
    for t in schedule.build_tasks(calendar(fc.crop_id, fc.method), fc.crop_id, fc.method, crop["duration_days"], fc.sowing_date):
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
    built = schedule.build_tasks(calendar(fc.crop_id, fc.method), fc.crop_id, fc.method, crop["duration_days"], fc.sowing_date)
    prog = schedule.progress(fc.sowing_date, crop["duration_days"], today)
    st_row = refdata.stage_at(fc.crop_id, prog["day"])
    stage = st_row["stage_id"] if st_row else schedule.stage_for_day(built, prog["day"], crop["duration_days"])
    in7 = today + timedelta(days=7)
    out = {
        "id": fc.id, "crop_id": fc.crop_id, "variety": fc.variety, "acres": fc.acres, "method": fc.method, "path": fc.path,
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
        watch = [p for p in refdata.where("pests", crop_id=fc.crop_id)
                 if p["type"] != "healthy" and (p.get("stage_days_from") or 0) <= prog["day"] <= (p.get("stage_days_to") or 999)]
        watch.sort(key=lambda p: (p["pest_id"] not in active_checks, active_checks.index(p["pest_id"]) if p["pest_id"] in active_checks else 0))
        out["watch_out"] = [pest_view(p) for p in watch[:4]]
        out["still_needed"] = merge_inputs([i for t in tasks if t["status"] in ("upcoming", "do_now", "late_ok") for i in t["inputs"]])
    return out


def shopping(fc: FarmCrop, profile: Profile):
    crop = crop_row(fc.crop_id, fc.variety)
    plan = fert_plan(fc, profile)
    items = []
    seed = (crop.get("seed_rate_kg_per_acre") or 0) * fc.acres
    items.append({"group": "seeds", "name_en": f"{crop['name_en']} seed ({crop['variety']})", "name_ta": f"{crop['name_ta']} விதை ({crop['variety']})",
                  "qty": round(seed, 1), "unit": "kg", **refdata.meta(crop)})
    fert_names = {f["product"] for f in refdata.rows("fertilisers")}
    fert_items = [{"name_en": p["product"], "name_ta": p["name_ta"], "qty": p["kg"], "unit": "kg"} for p in (plan or {}).get("total", [])]
    for row in calendar(fc.crop_id, fc.method):
        fert_items += [i for i in task_inputs(row, fc, crop, plan) if i["name_en"] in fert_names
                       and not (row.get("input_id") or "").startswith("fert_") and not fert_product(row.get("input_id"))]
    for i in merge_inputs(fert_items):
        items.append({"group": "fertiliser", **i, "verified": False, "sample": refdata.is_sample("fertilisers")})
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
            items.append({"group": "organic", "name_en": bits[0], "name_ta": bits[1], "qty": round(q, 2), "unit": unit, **refdata.meta(crop)})
    other = []
    for row in calendar(fc.crop_id, fc.method):
        ir = refdata.input_row(row.get("input_id"))
        if ir and ir["kind"] in ("manure", "bio"):   # seed is listed above from crops.csv; fertilisers above
            other += [{**i, "_meta": refdata.meta(row)} for i in task_inputs(row, fc, crop, plan)]
    for i in merge_inputs([{k: v for k, v in i.items() if k != "_meta"} for i in other]):
        items.append({"group": "organic", **i, **next(o["_meta"] for o in other if o["name_en"] == i["name_en"])})
    return {"items": items, "need_kg": (plan or {}).get("need_kg"), "factors": (plan or {}).get("factors"),
            "sample": refdata.is_sample("crops")}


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
