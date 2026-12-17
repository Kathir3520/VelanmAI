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


@lru_cache(maxsize=None)
def claim_rules() -> dict:
    for name in ("claim_rules.json", "sample/claim_rules_sample.json"):
        p = settings.data_dir / name
        if p.exists() and p.stat().st_size > 10:
            d = json.loads(p.read_text())
            d["_sample"] = name.startswith("sample")
            return d
    return {}


def reload():
    rows.cache_clear()
    claim_rules.cache_clear()


def where(dataset: str, **kw):
    return [r for r in rows(dataset) if all(str(r.get(k)) == str(v) for k, v in kw.items())]


def one(dataset: str, **kw):
    m = where(dataset, **kw)
    return m[0] if m else None


def meta(row: dict) -> dict:
    """Small provenance dict to attach to API answers."""
    return {"verified": bool(row.get("_verified")), "sample": bool(row.get("_sample")), "source_url": row.get("source_url") or row.get("official_url")}
