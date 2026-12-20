"""Tools the Ask agent can use. All facts come from data files / engines; every result carries sources."""
import math
from datetime import datetime, timedelta, time
from .. import refdata, clock
from ..engines import dose as dose_engine, fertiliser, weather_rules as wr, mandi as mandi_engine
from . import rag


def _src(row):
    return {"url": row.get("source_url") or row.get("official_url"), "verified": bool(row.get("_verified")), "sample": bool(row.get("_sample"))}


def search_knowledge(query: str, pest_id=None, crop=None, k=3):
    hits = rag.search(query, k=k, pest_id=pest_id, crop=crop)
    return {"results": [{"title": h["title"], "text_en": h["text_en"][:900], "text_ta": h["text_ta"][:700], "score": h["score"]} for h in hits],
            "sources": [{"title": h["title"], "url": h.get("source_url"), "verified": h.get("verified"), "sample": h.get("sample")} for h in hits if h.get("source_url")],
            "top_score": hits[0]["score"] if hits else 0}


def pest_info(pest_id):
    p = refdata.one("pests", pest_id=pest_id)
    if not p:
        return None
    return {"pest_id": p["pest_id"], "name_en": p["name_en"], "name_ta": p["name_ta"], "type": p["type"],
            "symptoms_en": p.get("symptoms_en"), "symptoms_ta": p.get("symptoms_ta"), "threshold_en": p.get("threshold_text"),
            "threshold_ta": p.get("threshold_text_ta"), "ipm_en": p.get("ipm_bio_options"), "ipm_ta": p.get("ipm_bio_options_ta"), "threshold_not_stated": bool(p.get("threshold_not_stated")),
            "source": _src(p)}


def calc_dose(crop, pest, chemical, acres, tank_l):
    rows = refdata.rows("pesticide_use")
    approved = dose_engine.approved_for(rows, crop, pest)
    if chemical:
        try:
            d = dose_engine.calc_dose(rows, crop, pest, chemical, acres, tank_l)
            return {"approved": True, "doses": [d], "pest": pest_info(pest), "sources": [{"url": d["source_url"], "verified": d["verified"], "sample": d["sample"]}]}
        except dose_engine.DoseError as e:
            if e.code != "not_approved":
                raise
            alts = [dose_engine.calc_dose(rows, crop, pest, r["chemical"], acres, tank_l) for r in approved]
            return {"approved": False, "asked_chemical": chemical, "doses": alts, "pest": pest_info(pest),
                    "sources": [{"url": d["source_url"], "verified": d["verified"], "sample": d["sample"]} for d in alts]}
    ds = [dose_engine.calc_dose(rows, crop, pest, r["chemical"], acres, tank_l) for r in approved]
    return {"approved": True, "doses": ds, "pest": pest_info(pest), "sources": [{"url": d["source_url"], "verified": d["verified"], "sample": d["sample"]} for d in ds[:2]]}


def calc_fertiliser(crop, acres, crop_age_days=None, method="transplanted"):
    crops = refdata.where("crops", crop_id=crop)
    if not crops:
        return {"error": "crop_not_in_data"}
    c = crops[0]
    cal = [r for r in refdata.rows("crop_calendar") if r["crop_id"] == crop and r["method"] == method]
    from ..services.farm import fert_product
    from ..engines.schedule import parse_day
    ferts = refdata.rows("fertilisers")
    fixed = [r for r in cal if fert_product(r.get("input_id"))]
    if fixed:
        plan = fertiliser.fixed_plan(fixed, acres, ferts, fert_product)
        groups = {}
        for r in fixed:   # tasks on the same days = one step (e.g. basal DAP + urea + potash)
            groups.setdefault((r["due_from_day"], r["due_until_day"]), []).append(r)
        steps = []
        for (f, u), rs in groups.items():
            d0 = parse_day(f, c["duration_days"])
            stg = refdata.one("crop_stages", crop_id=crop, stage_id=rs[0].get("stage")) or refdata.stage_at(crop, d0)
            one = len(rs) == 1
            steps.append({"task_en": rs[0]["task_en"] if one or not stg else stg["stage_en"],
                          "task_ta": rs[0]["task_ta"] if one or not stg else stg["stage_ta"],
                          "day_from": d0, "day_until": parse_day(u, c["duration_days"]),
                          "products": [p for r in rs for p in plan["per_task"].get(r["task_id"], [])]})
        steps.sort(key=lambda x: x["day_from"])
    else:
        splits = [{"task_id": r["task_id"], "n": r.get("split_n_pct") or 0, "p": r.get("split_p_pct") or 0, "k": r.get("split_k_pct") or 0}
                  for r in cal if (r.get("input_id") or "").startswith("fert_")]
        plan = fertiliser.calc_splits(c, acres, {"N": 1.0, "P": 1.0, "K": 1.0}, splits, ferts)
        rows = {r["task_id"]: r for r in cal}
        steps = []
        for sp in splits:
            r = rows[sp["task_id"]]
            steps.append({"task_en": r["task_en"], "task_ta": r["task_ta"], "day_from": parse_day(r["due_from_day"], c["duration_days"]),
                          "day_until": parse_day(r["due_until_day"], c["duration_days"]), "products": plan["per_task"][sp["task_id"]]})
    nxt = None
    if crop_age_days is not None:
        nxt = next((s for s in steps if s["day_until"] >= crop_age_days), None)
    return {"crop": c["name_en"], "variety_assumed": c["variety"], "duration_days": c["duration_days"], "acres": acres,
            "soil_test_used": False, "need_kg": plan["need_kg"], "season_total": plan["total"], "steps": steps, "next_step": nxt,
            "crop_age_days": crop_age_days, "sources": [_src(c)]}


def find_place(place: str):
    if not place:
        return None
    p = place.strip().lower()
    for r in refdata.rows("soil_village"):
        if p in (r["village"].lower(), (r.get("village_ta") or "").lower()) or r["village"].lower() in p or (r.get("village_ta") and r["village_ta"] in place):
            return {"name": r["village"], "name_ta": r.get("village_ta"), "lat": r["lat"], "lon": r["lon"], "district": r["district"]}
    for r in refdata.rows("markets"):
        if p in (r["market"].lower(), (r.get("market_ta") or "").lower()) or r["market"].lower() in p or (r.get("market_ta") and r["market_ta"] in place):
            return {"name": r["market"], "name_ta": r.get("market_ta"), "lat": r["lat"], "lon": r["lon"], "district": r["district"]}
    return None


def get_weather(place: str):
    loc = find_place(place)
    if not loc:
        return {"error": "place_unknown", "known_places": [r["village"] for r in refdata.rows("soil_village")]}
    return get_weather_at(loc)


def get_weather_at(loc: dict, full: bool = False):
    """Live Open-Meteo forecast (cached 30 min) + the spray rule check for a place {name, name_ta, lat, lon, district}."""
    from ..services import open_meteo
    raw, fetched, stale = open_meteo.get_raw(f"{loc['district']}|{loc['name']}", loc["lat"], loc["lon"])
    hours, days = open_meteo.normalise(raw, clock.get_state("simulate_rain", "0") == "1")
    rule_row = refdata.one("weather_rules", task_type="spray")
    windows = []
    if rule_row:
        today = clock.today()
        for i in range(0, 6):
            d = today + timedelta(days=i)
            for hr in (7, 16):
                start = datetime.combine(d, time(hr))
                if start < clock.now():
                    continue
                ev = wr.evaluate(rule_row["rule_json"], hours, start)
                if ev["known"] and not ev["blocked"]:
                    windows.append({"date": d.isoformat(), "time": f"{hr:02d}:00"})
            if len(windows) >= 3:
                break
    now_check = None
    if rule_row:
        ev = wr.evaluate(rule_row["rule_json"], hours, clock.now())
        now_check = {"ok_to_spray_now": ev["known"] and not ev["blocked"], "next_hours_checked": rule_row["rule_json"].get("within_hours"),
                     "max_rain_chance_pct": ev.get("max_prob"), "rain_mm": ev.get("rain_mm"), "max_wind_kmh": ev.get("max_wind"),
                     "rain_starts": ev["first_rain"].strftime("%Y-%m-%d %H:%M") if hasattr(ev.get("first_rain"), "strftime") else ev.get("first_rain")}
    out = {"place": loc["name"], "place_ta": loc.get("name_ta"), "days": days[:5], "good_spray_windows": windows[:3], "now_check": now_check,
           "spray_rule": rule_row["rule_json"] if rule_row else None, "fetched_at": fetched.isoformat(), "stale": stale,
           "sources": [{"url": "https://open-meteo.com", "verified": True}, *([_src(rule_row)] if rule_row else [])]}
    if full:  # the code-written weather answer also needs every hour and all 8 days
        out["hours"], out["all_days"] = hours, days
    return out


def get_mandi(crop: str, market: str | None = None):
    out = mandi_engine.summary(refdata.rows("mandi"), refdata.rows("markets"), crop, market)
    out["sample"] = True
    out["note"] = "Sample data — production would use Agmarknet/eNAM."
    out["sources"] = [{"url": "https://agmarknet.gov.in", "sample": True, "verified": False}]
    return out


def find_schemes(query: str):
    hits = rag.search(query + " scheme", k=3)
    hits = [h for h in hits if h["kind"] == "scheme"]
    return {"results": [{"title": h["title"], "text_en": h["text_en"], "text_ta": h["text_ta"]} for h in hits],
            "sources": [{"title": h["title"], "url": h["source_url"], "verified": h["verified"], "sample": h["sample"]} for h in hits]}


# Ollama tool definitions for the general path (the model picks; code runs them).
TOOL_SPECS = [
    {"type": "function", "function": {"name": "search_knowledge", "description": "Search TNAU-based farming knowledge (pests, diseases, crop tasks, fertiliser timing, schemes). Query in English.",
                                      "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "get_weather", "description": "Weather forecast and good spray windows for a village or town.",
                                      "parameters": {"type": "object", "properties": {"place": {"type": "string"}}, "required": ["place"]}}},
    {"type": "function", "function": {"name": "get_mandi", "description": "Market prices (sample data) for a crop.",
                                      "parameters": {"type": "object", "properties": {"crop": {"type": "string"}}, "required": ["crop"]}}},
    {"type": "function", "function": {"name": "find_schemes", "description": "Government schemes for farmers.",
                                      "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
]
RUNNERS = {"search_knowledge": lambda a: search_knowledge(a.get("query", "")), "get_weather": lambda a: get_weather(a.get("place", "")),
           "get_mandi": lambda a: get_mandi(a.get("crop", "paddy")), "find_schemes": lambda a: find_schemes(a.get("query", ""))}
