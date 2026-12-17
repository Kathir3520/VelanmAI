"""8.5 Weather rules engine — pure functions over normalised hourly forecast.

hours: [{"time": datetime, "prob": %, "mm": mm, "wind": km/h, "hum": %, "temp": C}, ...]
rule (from weather_rules.csv rule_json): rain_prob_gt, rain_mm_gt, wind_kmh_gt, within_hours
"""
from datetime import datetime, timedelta, date, time


def window(hours, start: datetime, within_h: float):
    end = start + timedelta(hours=within_h)
    return [h for h in hours if start <= h["time"] < end]


def evaluate(rule: dict, hours, start: datetime):
    w = window(hours, start, rule.get("within_hours", 24))
    if not w:
        return {"blocked": False, "known": False}
    max_prob = max((h["prob"] or 0) for h in w)
    mm = round(sum((h["mm"] or 0) for h in w), 1)
    max_wind = max((h["wind"] or 0) for h in w)
    reasons = []
    if "rain_prob_gt" in rule and max_prob > rule["rain_prob_gt"]:
        reasons.append("rain_prob")
    if "rain_mm_gt" in rule and mm > rule["rain_mm_gt"]:
        reasons.append("rain_mm")
    if "wind_kmh_gt" in rule and max_wind > rule["wind_kmh_gt"]:
        reasons.append("wind")
    first_rain = next((h["time"] for h in w if (h["prob"] or 0) > rule.get("rain_prob_gt", 60) or (h["mm"] or 0) >= 1), None)
    return {"blocked": bool(reasons), "known": True, "reasons": reasons, "max_prob": max_prob, "rain_mm": mm,
            "max_wind": round(max_wind, 1), "first_rain": first_rain, "rule": rule}


def next_ok_day(rule: dict, hours, after: date, until: date, at_hour: int = 7):
    d = after + timedelta(days=1)
    while d <= until:
        ev = evaluate(rule, hours, datetime.combine(d, time(at_hour)))
        if not ev["known"]:
            return None
        if not ev["blocked"]:
            return d
        d += timedelta(days=1)
    return None


def pest_risk(cond: dict, days) -> bool:
    """days: [{"hum": mean %, "tmin": C, "tmax": C}], consecutive days meeting the condition >= cond['days']."""
    run = best = 0
    for d in days:
        tavg = (d["tmin"] + d["tmax"]) / 2
        ok = d["hum"] >= cond.get("humidity_min", 0) and cond.get("temp_min", -99) <= tavg <= cond.get("temp_max", 99)
        run = run + 1 if ok else 0
        best = max(best, run)
    return best >= cond.get("days", 1)
