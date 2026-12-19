"""Mandi prices (SAMPLE data, Agmarknet format). Per kg, trend, best market after transport from the farmer's village."""
from fastapi import APIRouter, Depends
from sqlmodel import Session, select
from ..db import get_session
from ..models.tables import Profile, FarmCrop
from ..engines import mandi as eng
from .. import refdata
from ..config import settings

router = APIRouter(tags=["mandi"])


def _crop_list():
    """One entry per crop the app knows (crops.csv), in the order of the file; Samba paddy shares Paddy's prices."""
    out, seen = [], {}
    for c in refdata.rows("crops"):
        com = eng.COMMODITY.get(c["crop_id"]) or c["name_en"]
        if com in seen:
            seen[com]["crop_ids"].append(c["crop_id"])
            continue
        seen[com] = {"commodity": com, "crop_ids": [c["crop_id"]], "name_en": c["name_en"], "name_ta": c["name_ta"],
                     "photo": f"/crops/{c['crop_id']}.jpg"}
        out.append(seen[com])
    return out


def _origin(s: Session):
    p = s.exec(select(Profile)).first()
    if not p or not p.village:
        return None, None
    v = refdata.one("soil_village", village=p.village)
    return ((v["lat"], v["lon"]) if v and v.get("lat") is not None else None), {"ta": (v or {}).get("village_ta") or p.village, "en": p.village}


@router.get("/mandi")
def mandi(s: Session = Depends(get_session)):
    rows, markets = refdata.rows("mandi"), refdata.rows("markets")
    origin, village = _origin(s)
    my_ids = {fc.crop_id for fc in s.exec(select(FarmCrop)).all()}
    have = {r["commodity"] for r in rows}
    crops = _crop_list() + [{"commodity": c, "crop_ids": [], "name_en": c, "name_ta": None, "photo": None}  # in the price file only
                            for c in sorted(have - {e["commodity"] for e in _crop_list()})]
    out = []
    for c in crops:
        sm = eng.summary(rows, markets, c["commodity"], origin=origin) if c["commodity"] in have else \
            {"commodity": c["commodity"], "markets": [], "best_market": None, "transport_rs_per_km": settings.transport_rs_per_km}
        sm.pop("error", None)
        sm.update(c, mine=bool(my_ids & set(c["crop_ids"])), no_price=not sm["markets"])
        out.append(sm)
    out.sort(key=lambda x: (not x["mine"], x["no_price"], x["name_en"]))  # my crops first; crops with prices before the rest
    return {"crops": out, "sample": refdata.is_sample("mandi"), "loaded": bool(rows), "from_village": village if origin else None,
            "transport_rs_per_km": out[0]["transport_rs_per_km"] if out else None}
