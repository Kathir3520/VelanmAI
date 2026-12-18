"""Mandi prices (SAMPLE data, Agmarknet format). Per kg, trend, best market after transport from the farmer's village."""
from fastapi import APIRouter, Depends
from sqlmodel import Session, select
from ..db import get_session
from ..models.tables import Profile, FarmCrop
from ..engines import mandi as eng
from .. import refdata

router = APIRouter(tags=["mandi"])
CROP_TA = {"Paddy": "நெல்", "Black Gram": "உளுந்து", "Groundnut": "நிலக்கடலை"}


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
    mine = {eng.commodity_name(fc.crop_id) for fc in s.exec(select(FarmCrop)).all()}
    crops = sorted({r["commodity"] for r in rows}, key=lambda c: (c not in mine, c))
    out = []
    for c in crops:
        sm = eng.summary(rows, markets, c, origin=origin)
        sm.update(name_ta=CROP_TA.get(c), mine=c in mine)
        out.append(sm)
    return {"crops": out, "sample": refdata.is_sample("mandi"), "loaded": bool(rows), "from_village": village if origin else None,
            "transport_rs_per_km": out[0]["transport_rs_per_km"] if out else None}
