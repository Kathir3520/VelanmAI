"""Open-Meteo forecast (free, no key) with a per-village cache in SQLite."""
import json, logging
from datetime import datetime, timedelta
import httpx
from sqlmodel import Session
from .. import clock
from ..config import settings
from ..db import engine
from ..models.tables import WeatherCache

log = logging.getLogger("weather")
URL = "https://api.open-meteo.com/v1/forecast"


def fetch(lat, lon) -> dict:
    r = httpx.get(URL, params={
        "latitude": lat, "longitude": lon, "timezone": "Asia/Kolkata", "forecast_days": 8,
        "hourly": "temperature_2m,relative_humidity_2m,precipitation_probability,precipitation,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max",
    }, timeout=settings.weather_timeout)
    r.raise_for_status()
    return r.json()


def get_raw(key: str, lat: float, lon: float, max_age_h: float = 0.5, force=False):
    """Returns (raw_json, fetched_at, stale). Uses cache if fresh or if the network fails."""
    with Session(engine) as s:
        c = s.get(WeatherCache, key)
        if c and not force and datetime.now() - c.fetched_at < timedelta(hours=max_age_h):
            return json.loads(c.json_text), c.fetched_at, False
        try:
            raw = fetch(lat, lon)
            c = c or WeatherCache(village_key=key, fetched_at=datetime.now(), json_text="")
            c.fetched_at, c.json_text = datetime.now(), json.dumps(raw)
            s.add(c); s.commit()
            return raw, c.fetched_at, False
        except Exception as e:
            log.warning("open-meteo failed for %s: %s", key, e)
            if c:
                return json.loads(c.json_text), c.fetched_at, True
            raise


def normalise(raw: dict, simulate_rain: bool):
    """Hourly + daily lists. In demo mode the forecast is shifted so its first day = the app's (demo) today."""
    shift = timedelta(days=clock.offset_days())
    H = raw["hourly"]
    hours = [{"time": datetime.fromisoformat(t) + shift, "temp": H["temperature_2m"][i], "hum": H["relative_humidity_2m"][i],
              "prob": H["precipitation_probability"][i] or 0, "mm": H["precipitation"][i] or 0, "wind": H["wind_speed_10m"][i] or 0}
             for i, t in enumerate(H["time"])]
    if simulate_rain:
        # Demo: heavy rain from 3 hours from now until the end of tomorrow.
        now = clock.now()
        end = datetime.combine((now + timedelta(days=1)).date(), datetime.max.time())
        for h in hours:
            if now + timedelta(hours=3) <= h["time"] <= end:
                h["prob"], h["mm"], h["wind"], h["hum"] = 90, 4.0, max(h["wind"], 18), max(h["hum"], 92)
    D = raw["daily"]
    days = []
    for i, d in enumerate(D["time"]):
        day = datetime.fromisoformat(d).date() + shift
        hs = [h for h in hours if h["time"].date() == day]
        days.append({"date": day.isoformat(), "code": D["weather_code"][i], "tmax": D["temperature_2m_max"][i], "tmin": D["temperature_2m_min"][i],
                     "mm": round(sum(h["mm"] for h in hs), 1) if hs else D["precipitation_sum"][i],
                     "prob": max((h["prob"] for h in hs), default=D["precipitation_probability_max"][i] or 0),
                     "wind": max((h["wind"] for h in hs), default=D["wind_speed_10m_max"][i]),
                     "hum": round(sum(h["hum"] for h in hs) / len(hs)) if hs else None})
        if simulate_rain and hs and days[-1]["mm"] > 10:
            days[-1]["code"] = 63
    return hours, days
