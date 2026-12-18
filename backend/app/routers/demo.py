"""Hidden demo controls (long-press the logo)."""
from datetime import timedelta
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select, delete
from .. import clock
from ..config import settings
from ..db import engine
from ..models import tables as T
from ..services import alerts as alert_svc

router = APIRouter(prefix="/demo", tags=["demo"])


def _guard():
    if not settings.demo_mode:
        raise HTTPException(403, "demo mode off")


def _state():
    return {"today": clock.today().isoformat(), "offset": clock.offset_days(), "simulate_rain": clock.get_state("simulate_rain", "0") == "1"}


@router.get("/state")
def state():
    return _state()


class RainIn(BaseModel):
    on: bool


@router.post("/simulate-rain")
def simulate_rain(body: RainIn):
    _guard()
    clock.set_state("simulate_rain", "1" if body.on else "0")
    return {**_state(), "new_alerts": alert_svc.run_rules()}


class SkipIn(BaseModel):
    days: int = Field(default=1, ge=1, le=200)


@router.post("/skip-day")
def skip_day(body: SkipIn = SkipIn()):
    _guard()
    clock.set_state("day_offset", str(clock.offset_days() + body.days))
    return {**_state(), "new_alerts": alert_svc.run_rules()}


class SkipToIn(BaseModel):
    day: int = Field(ge=0, le=250)
    farm_crop_id: Optional[int] = None


@router.post("/skip-to-day")
def skip_to_day(body: SkipToIn):
    _guard()
    with Session(engine) as s:
        q = select(T.FarmCrop).where(T.FarmCrop.status == "active")
        fc = s.get(T.FarmCrop, body.farm_crop_id) if body.farm_crop_id else s.exec(q.order_by(T.FarmCrop.id)).first()
        if not fc:
            raise HTTPException(400, "no active crop")
        from datetime import date
        target = fc.sowing_date + timedelta(days=body.day)
        clock.set_state("day_offset", str(max(0, (target - date.today()).days)))
    return {**_state(), "new_alerts": alert_svc.run_rules()}


class DemoCropIn(BaseModel):
    day: int = Field(default=40, ge=0, le=150)


@router.post("/load-crop")
def load_crop(body: DemoCropIn = DemoCropIn()):
    """Demo only (hidden panel): Orathanadu farmer with 2 acres of paddy planted `day` days ago. Never added by default."""
    _guard()
    from ..services import farm as farm_svc
    with Session(engine) as s:
        p = s.get(T.Profile, 1) or T.Profile(id=1)
        p.district, p.village = p.district or "Thanjavur", p.village or "Orathanadu"
        s.add(p); s.commit()
        crop = farm_svc.crop_row("paddy")
        fc = T.FarmCrop(crop_id="paddy", variety=crop["variety"], acres=2, method="transplanted", water_source="canal",
                        sowing_date=clock.today() - timedelta(days=body.day), status="active", path="existing")
        s.add(fc); s.commit(); s.refresh(fc)
        farm_svc.create_tasks(s, fc)
        fid = fc.id
    return {**_state(), "farm_crop_id": fid, "new_alerts": alert_svc.run_rules()}


@router.get("/followups")
def followups_all():
    """Demo check only: every follow-up saved so far (due or not)."""
    _guard()
    from ..services import followups as fsvc
    with Session(engine) as s:
        rows = s.exec(select(T.Followup)).all()
        return {"count": len(rows), "followups": [fsvc.view(f) for f in rows]}


@router.post("/reset")
def reset():
    _guard()
    with Session(engine) as s:
        for tbl in (T.TaskInstance, T.FarmCrop, T.Alert, T.Profile, T.Chat, T.Message, T.Photo, T.Diagnosis, T.Claim,
                    T.ClaimMessage, T.ClaimTask, T.Followup, T.AppState):
            s.exec(delete(tbl))
        s.commit()
    return _state()
