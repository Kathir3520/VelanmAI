import json
from datetime import datetime, timedelta
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select
from .. import clock
from ..db import get_session
from ..models.tables import Alert, Profile
from ..services import alerts as svc

router = APIRouter(prefix="/alerts", tags=["alerts"])
ORDER = {"red": 0, "yellow": 1, "green": 2}


def view(a: Alert):
    d = json.loads(a.data_json)
    return {"id": a.id, "level": a.level, "type": a.type, "status": a.status, "for_date": a.for_date, "text": d.get("text"), "claim_id": d.get("claim_id"),
            "audio_ta": [f"/api/audio/{f}" for f in json.loads(a.audio_path_ta or "[]")],
            "audio_en": [f"/api/audio/{f}" for f in json.loads(a.audio_path_en or "[]")],
            "data": d, "created_at": a.created_at}


@router.get("")
def list_alerts(s: Session = Depends(get_session)):
    rows = s.exec(select(Alert).where(Alert.for_date == clock.today()).where(Alert.status != "ok")).all()
    rows = sorted(rows, key=lambda a: (a.status == "later", ORDER.get(a.level, 3), -a.id))
    return {"alerts": [view(a) for a in rows], "today": clock.today()}


@router.post("/refresh")
def refresh():
    return {"new": svc.run_rules()}


class StatusIn(BaseModel):
    status: Literal["ok", "later", "new"]


@router.post("/{aid}/status")
def set_status(aid: int, body: StatusIn, s: Session = Depends(get_session)):
    a = s.get(Alert, aid)
    if not a:
        raise HTTPException(404, "alert not found")
    a.status = body.status  # stored for the learning loop (6.5)
    s.add(a); s.commit()
    return {"ok": True}


@router.get("/{aid}/investigate")
def investigate(aid: int, s: Session = Depends(get_session)):
    a = s.get(Alert, aid)
    if not a:
        raise HTTPException(404, "alert not found")
    p = s.get(Profile, 1)
    out = view(a)
    try:
        wx = svc.village_weather(p)
        now = clock.now()
        out["hours"] = [{"time": h["time"].isoformat(), "prob": h["prob"], "mm": h["mm"], "wind": h["wind"]}
                        for h in wx["hours"] if now - timedelta(hours=1) <= h["time"] <= now + timedelta(hours=48)]
    except Exception:
        out["hours"] = []
    d = out["data"]
    if d.get("task_type"):
        rr = svc.rule_for(d["task_type"])
        out["rule"] = rr["rule_json"] if rr else None
    return out
