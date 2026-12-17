from typing import Optional
from fastapi import APIRouter, Depends
from sqlmodel import Session, select
from .. import refdata
from ..db import get_session
from ..models.tables import FarmCrop, Profile
from ..engines import schemes as engine

router = APIRouter(prefix="/schemes", tags=["schemes"])


def _view(r):
    return {k: r.get(k) for k in ("scheme_id", "name_en", "name_ta", "benefit_en", "benefit_ta", "category", "who_en", "who_ta",
                                   "documents", "documents_ta", "last_date", "where_to_apply", "where_to_apply_ta", "official_url")} | refdata.meta(r)


@router.get("")
def all_schemes(category: Optional[str] = None):
    rs = [r for r in refdata.rows("schemes") if not category or category == "all" or r["category"] == category]
    return {"schemes": [_view(r) for r in rs], "sample": refdata.is_sample("schemes")}


@router.get("/for-me")
def for_me(owner: Optional[bool] = None, s: Session = Depends(get_session)):
    p = s.get(Profile, 1)
    crops = s.exec(select(FarmCrop)).all()
    if not p or not crops:
        return {"setup": False, "schemes": []}
    farmer = {"district": p.district, "crops": [c.crop_id for c in crops], "acres": sum(c.acres for c in crops), "owner": owner}
    out = []
    for r in refdata.rows("schemes"):
        m = engine.match(r, farmer)
        if m["eligible"] is False:
            continue
        out.append({**_view(r), **m})
    questions = sorted({q for o in out for q in o["missing"]})
    return {"setup": True, "schemes": out, "questions": questions, "sample": refdata.is_sample("schemes")}
