"""In-memory access to reference data (loaded from the RefRow table)."""
import json
from functools import lru_cache
from sqlmodel import Session, select
from .db import engine
from .models.tables import RefRow
from .config import settings


@lru_cache(maxsize=None)
def rows(dataset: str) -> tuple:
    with Session(engine) as s:
        out = []
        for r in s.exec(select(RefRow).where(RefRow.dataset == dataset)):
            d = json.loads(r.row_json)
            d["_verified"] = r.verified
            d["_sample"] = r.is_sample
            out.append(d)
        return tuple(out)


def is_sample(dataset: str) -> bool:
    rs = rows(dataset)
    return bool(rs) and all(r["_sample"] for r in rs)


def _load_json(name):
    p = settings.data_dir / name
    return json.loads(p.read_text()) if p.exists() and p.stat().st_size > 10 else None


@lru_cache(maxsize=None)
def claim_rules() -> dict:
    """Real claim_rules.json gives deadlines, documents, photos and relief rules; the to-do task list
    (texts + paths) still comes from the sample file, so the result stays labelled SAMPLE until real tasks arrive."""
    real, sample = _load_json("claim_rules.json"), _load_json("sample/claim_rules_sample.json")
    if real and "tasks" in real:
        return {**real, "_sample": False}
    if not real:
        return {**sample, "_sample": True} if sample else {}
    d = dict(sample or {})
    d.update({k: v for k, v in real.items() if k not in ("verified",)})
    if real.get("report_within_hours"):
        d["deadlines_hours"] = real["report_within_hours"]
    relief = real.get("state_relief_tn") or {}
    if relief.get("damage_threshold_pct") is not None:
        d["relief_threshold_pct"] = relief["damage_threshold_pct"]
    if relief.get("note_en"):
        d["latest_relief_note_en"], d["latest_relief_note_ta"] = relief["note_en"], relief.get("note_ta")
    phone = next((c.get("phone") for c in real.get("report_channels", []) if c.get("phone")), None)
    if phone:
        d["helplines"] = {**d.get("helplines", {}), "pmfby": phone}
    d["verified"] = str(real.get("verified")).lower() == "yes"
    d["_sample"] = True          # task texts are still sample
    d["_real_parts"] = ["deadlines_hours", "documents", "photos_required", "relief", "call_script"]
    return d


def reload():
    rows.cache_clear()
    claim_rules.cache_clear()


def stages(crop_id):
    return sorted(where("crop_stages", crop_id=crop_id), key=lambda r: r["from_day"])


def stage_at(crop_id, day):
    """Stage row for a day number (the last stage that has started); None if the crop has no stage data."""
    st = stages(crop_id)
    cur = None
    for r in st:
        if day >= r["from_day"]:
            cur = r
    return cur or (st[0] if st else None)


def input_row(input_id):
    return one("inputs", input_id=input_id) if input_id else None


def where(dataset: str, **kw):
    return [r for r in rows(dataset) if all(str(r.get(k)) == str(v) for k, v in kw.items())]


def one(dataset: str, **kw):
    m = where(dataset, **kw)
    return m[0] if m else None


def meta(row: dict) -> dict:
    """Small provenance dict to attach to API answers."""
    return {"verified": bool(row.get("_verified")), "sample": bool(row.get("_sample")), "source_url": row.get("source_url") or row.get("official_url")}
