from typing import Optional
from .. import refdata
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from .. import clock
from ..db import get_session
from ..models.tables import Profile, Alert
from ..services import alerts as alert_svc

router = APIRouter(tags=["weather"])


@router.get("/weather")
def weather(village: Optional[str] = None, s: Session = Depends(get_session)):
    p = s.get(Profile, 1)
    if not p or not p.village:
        raise HTTPException(400, "setup first")
    if village and village != p.village:
        p = Profile(district=p.district, village=village)
    try:
        wx = alert_svc.village_weather(p)
    except Exception:
        raise HTTPException(503, "weather unavailable")
    if not wx:
        raise HTTPException(404, "village not found")
    now = clock.now()
    today = clock.today().isoformat()
    hours_today = [h for h in wx["hours"] if h["time"].date().isoformat() == today]
    current = min(wx["hours"], key=lambda h: abs((h["time"] - now).total_seconds()))
    advice = [a.data_json for a in s.exec(select(Alert).where(Alert.for_date == clock.today()).where(Alert.status != "ok"))]
    import json
    return {
        "village": wx["village"], "village_ta": (refdata.one("soil_village", village=wx["village"]) or {}).get("village_ta") or wx["village"], "district": wx["district"], "fetched_at": wx["fetched_at"].isoformat(), "stale": wx["stale"],
        "simulated_rain": clock.get_state("simulate_rain", "0") == "1", "demo_offset": clock.offset_days(),
        "current": {**current, "time": current["time"].isoformat()},
        "hourly_today": [{**h, "time": h["time"].isoformat()} for h in hours_today],
        "days": [d for d in wx["days"] if d["date"] >= today][:8],
        "advice": [json.loads(a).get("text") for a in advice if json.loads(a).get("text")],
        "source_url": "https://open-meteo.com",
    }
