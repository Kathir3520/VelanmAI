import json
from datetime import date, timedelta
from typing import Optional, Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select
from .. import refdata, clock
from ..db import get_session
from ..models.tables import FarmCrop, TaskInstance
from ..services import farm as svc
from ..engines import dose as dose_engine

router = APIRouter(prefix="/farm", tags=["farm"])
PHOTO_DIR = svc.ROOT / "frontend" / "public" / "crops"


def crop_item(c):
    photo = PHOTO_DIR / f"{c['crop_id']}.jpg"
    return {"crop_id": c["crop_id"], "name_en": c["name_en"], "name_ta": c["name_ta"], "variety": c["variety"],
            "support_level": c.get("support_level") or "full", "aliases": c.get("aliases") or [],
            "duration_days": c["duration_days"], "nursery_days": c.get("nursery_days") or 0,
            "photo": f"/crops/{c['crop_id']}.jpg" if photo.exists() else None, **refdata.meta(c)}


def _score(q, c):
    """0-100: how well the typed text matches a crop's Tamil / English name or a local alias."""
    from rapidfuzz import fuzz
    q = q.strip().lower()
    names = [c["name_en"].lower(), c["name_ta"], c["crop_id"].replace("_", " ")] + [a.lower() for a in (c.get("aliases") or [])]
    words = [w for n in names for w in n.replace("(", " ").replace(")", " ").replace("-", " ").split()]
    if any(n.startswith(q) for n in names + words):
        return 100
    if len(q) < 3:
        return 0
    return max(max(fuzz.partial_ratio(q, n) for n in names), max(fuzz.ratio(q, w) for w in words))


@router.get("/crop-search")
def crop_search(q: str = "", s: Session = Depends(get_session)):
    """Typed text → suggestions (Tamil, English or Tanglish). Empty text → 'best for your land now' + all crops A–Z."""
    crops = list(refdata.rows("crops"))
    if q.strip():
        ranked = sorted(((_score(q, c), c) for c in crops), key=lambda x: (-x[0], x[1]["name_en"]))
        return {"items": [crop_item(c) for sc, c in ranked if sc >= 70][:8]}
    p = svc.get_profile(s)
    soil, dsoil = svc.soil_rows(p.district, p.village) if p and p.village else (None, None)
    from ..engines import suitability
    best = suitability.alternatives(crops, None, soil, dsoil.get("dominant_texture") if dsoil else None, None, clock.today().month, n=4)
    by_id = {c["crop_id"]: c for c in crops}
    return {"best": [{**crop_item(by_id[b["crop_id"]]), "colour": b["colour"]} for b in best if b["colour"] in ("green", "yellow")],
            "all": [crop_item(c) for c in sorted(crops, key=lambda c: c["name_en"])],
            "soil_sample": bool(soil and soil.get("_sample"))}


@router.get("/options")
def options():
    districts = {}
    for d in refdata.rows("district_soil"):
        districts[d["district"]] = {"district": d["district"], "district_ta": d.get("district_ta") or d["district"], "villages": [], **refdata.meta(d)}
    for v in refdata.rows("soil_village"):
        dd = districts.setdefault(v["district"], {"district": v["district"], "district_ta": v["district"], "villages": []})
        dd["villages"].append({"village": v["village"], "village_ta": v.get("village_ta") or v["village"],
                               "block": v.get("block") or None, "block_ta": v.get("block_ta") or v.get("block") or None})  # block: optional column
    cal_crops = {r["crop_id"] for r in refdata.rows("crop_calendar")}
    crops = {}
    for c in refdata.rows("crops"):
        if c["crop_id"] not in cal_crops:
            continue
        cc = crops.setdefault(c["crop_id"], {"crop_id": c["crop_id"], "name_en": c["name_en"], "name_ta": c["name_ta"], "varieties": []})
        cc["varieties"].append({"variety": c["variety"], "duration_days": c["duration_days"]})
    tasks = {}
    for r in refdata.rows("crop_calendar"):
        tasks.setdefault(f'{r["crop_id"]}:{r["method"]}', []).append({"task_id": r["task_id"], "text_en": r["task_en"], "text_ta": r["task_ta"],
                                                                     "day_from": r["due_from_day"], "is_check": r.get("is_check_task") == "yes"})
    return {"districts": list(districts.values()), "crops": list(crops.values()), "tasks": tasks,
            "sample": refdata.is_sample("soil_village") or refdata.is_sample("crops")}


@router.get("/stages/{crop_id}")
def crop_stages(crop_id: str):
    return {"stages": svc.stage_list(crop_id, -1)}


class CropIn(BaseModel):
    crop_id: str = Field(max_length=40)
    variety: Optional[str] = Field(default=None, max_length=60)
    acres: float = Field(gt=0, le=1000)
    method: Optional[Literal["transplanted", "direct"]] = None   # None -> the method the crop's calendar has
    water_source: Optional[Literal["borewell", "canal", "rain"]] = None
    planted: bool = False
    days_ago: Optional[int] = Field(default=None, ge=0, le=400)
    tasks_done: list[str] = []
    sowing_date: Optional[date] = None          # new farmer: planned sowing date; existing: date sown / transplanted
    date_kind: Literal["sown", "transplanted"] = "sown"
    stage_id: Optional[str] = Field(default=None, max_length=40)   # existing farmer picked the stage instead of a date


def _get_fc(s, fid) -> FarmCrop:
    fc = s.get(FarmCrop, fid)
    if not fc:
        raise HTTPException(404, "crop not found")
    return fc


def _profile(s):
    p = svc.get_profile(s)
    if not p or not p.village:
        raise HTTPException(400, "set up profile first")
    return p


@router.post("/crops")
def add_crop(body: CropIn, s: Session = Depends(get_session)):
    _profile(s)
    crop = svc.crop_row(body.crop_id, body.variety)
    if not crop:
        raise HTTPException(400, "unknown crop/variety")
    today = clock.today()
    if body.planted:
        if body.stage_id:
            st = refdata.one("crop_stages", crop_id=body.crop_id, stage_id=body.stage_id)
            if not st:
                raise HTTPException(400, "unknown stage")
            sowing = today - timedelta(days=st["from_day"])
        elif body.sowing_date:
            sowing = body.sowing_date
        else:
            sowing = today - timedelta(days=body.days_ago or 0)
        if body.date_kind == "transplanted":   # plan days count from nursery sowing (data pack: transplant ~ nursery_days)
            sowing -= timedelta(days=crop.get("nursery_days") or 0)
        if sowing > today:
            raise HTTPException(400, "sowing date is in the future")
    else:
        sowing = body.sowing_date or today
    method = svc.resolve_method(body.crop_id, body.method)
    fc = FarmCrop(crop_id=body.crop_id, variety=crop["variety"], acres=body.acres, method=method, water_source=body.water_source,
                  sowing_date=sowing, status="active" if body.planted else "planned", path="existing" if body.planted else "new",
                  tasks_done_json=json.dumps(body.tasks_done))
    s.add(fc); s.commit(); s.refresh(fc)
    svc.create_tasks(s, fc, set(body.tasks_done))
    return {"id": fc.id}


@router.delete("/crops/{fid}")
def delete_crop(fid: int, s: Session = Depends(get_session)):
    fc = _get_fc(s, fid)
    for t in s.exec(select(TaskInstance).where(TaskInstance.farm_crop_id == fid)):
        s.delete(t)
    s.delete(fc); s.commit()
    return {"ok": True}


@router.post("/crops/{fid}/start")
def start_schedule(fid: int, s: Session = Depends(get_session)):
    """New farmer pressed 'Start my schedule': Day 0 = the planned sowing date (today if it has already passed)."""
    fc = _get_fc(s, fid)
    fc.sowing_date = max(fc.sowing_date, clock.today()); fc.status = "active"
    s.add(fc); s.commit(); s.refresh(fc)
    svc.create_tasks(s, fc)
    return {"ok": True}


@router.get("/crops/{fid}/suitability")
def get_suitability(fid: int, s: Session = Depends(get_session)):
    fc = _get_fc(s, fid)
    return svc.suitability_for(fc.model_dump(), _profile(s))


@router.get("/crops/{fid}/shopping")
def get_shopping(fid: int, s: Session = Depends(get_session)):
    return svc.shopping(_get_fc(s, fid), _profile(s), s)


@router.get("/crops/{fid}/schedule")
def get_schedule(fid: int, s: Session = Depends(get_session)):
    fc = _get_fc(s, fid)
    p = _profile(s)
    out = svc.crop_summary(s, fc, p, full=True)
    soil, dsoil = svc.soil_rows(p.district, p.village)
    out["soil"] = ({k: soil.get(k) for k in ("n", "p", "k", "ph", "ec", "oc", "n_rating", "p_rating", "k_rating", "year")} | refdata.meta(soil)) if soil else None
    out["price"] = latest_price(out["name_en"])
    return out


def latest_price(commodity):
    rows = [r for r in refdata.rows("mandi") if r["commodity"].lower() == commodity.lower()]
    if not rows:
        return None
    last = max(r["date"] for r in rows)
    today_rows = [r for r in rows if r["date"] == last]
    avg = sum(r["modal_price"] for r in today_rows) / len(today_rows)
    return {"date": last, "modal_avg": round(avg), "per_kg": round(avg / 100, 2), "sample": True}


class TaskStatusIn(BaseModel):
    status: Literal["done", "skipped", "pending", "problem", "no_problem"]


@router.post("/tasks/{tid}/status")
def set_task_status(tid: int, body: TaskStatusIn, s: Session = Depends(get_session)):
    t = s.get(TaskInstance, tid)
    if not t:
        raise HTTPException(404, "task not found")
    t.status = body.status
    t.done_at = clock.now() if body.status in ("done", "no_problem", "problem") else None
    s.add(t); s.commit()
    return {"ok": True}


@router.get("/tasks/{tid}/steps")
def task_steps(tid: int, lang: Literal["ta", "en"] = "ta", s: Session = Depends(get_session)):
    """How to do this task, step by step (Gemma from the task's data + TNAU pages, checked by code; saved after the first time)."""
    from ..ai import task_steps as ts
    t = s.get(TaskInstance, tid)
    if not t:
        raise HTTPException(404, "task not found")
    fc = _get_fc(s, t.farm_crop_id)
    crop = svc.crop_row(fc.crop_id, fc.variety)
    v = svc.task_view(t, fc, crop, svc.fert_plan(fc, _profile(s)), clock.today())
    if not v:
        raise HTTPException(404, "task not in the plan")
    return ts.steps_for(v, crop, fc.acres, svc.resolve_method(fc.crop_id, fc.method), lang)


@router.get("/tasks/{tid}/dose")
def task_dose(tid: int, tank_l: float = 16, s: Session = Depends(get_session)):
    """Dose cards for a 'Problem found' check task: every approved option, bio first."""
    t = s.get(TaskInstance, tid)
    if not t:
        raise HTTPException(404, "task not found")
    fc = _get_fc(s, t.farm_crop_id)
    row = next((r for r in svc.calendar(fc.crop_id, fc.method) if r["task_id"] == t.task_id), None)
    pest_id = row and row.get("pest_id")
    if not pest_id:
        if row and row.get("is_check_task") == "yes":   # field check without a pest in pests.csv (non-paddy crops): no dose data
            return {"pest": None, "options": [], "acres": fc.acres, "tank_l": tank_l}
        raise HTTPException(400, "not a check task")
    rows = refdata.rows("pesticide_use")
    opts = []
    dose_crop = svc.pest_crop(fc.crop_id)
    for r in dose_engine.approved_for(rows, dose_crop, pest_id):
        opts.append(dose_engine.calc_dose(rows, dose_crop, pest_id, r["chemical"], fc.acres, tank_l))
    pest = refdata.one("pests", pest_id=pest_id)
    return {"pest": svc.pest_view(pest) if pest else None, "options": opts, "acres": fc.acres, "tank_l": tank_l}
