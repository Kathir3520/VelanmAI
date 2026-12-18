"""8.3 Suitability — each check returns ok / warn / fail with a reason key. Overall colour = worst.

Thresholds for 'slightly off' are code constants (documented here), not AI guesses:
- pH within PH_WARN_MARGIN outside the crop range -> warn (lime if low, gypsum if high); further -> fail
- EC up to EC_WARN_FACTOR x crop limit -> warn; above -> fail
"""
PH_WARN_MARGIN = 0.5
EC_WARN_FACTOR = 1.5
RANK = {"ok": 0, "warn": 1, "fail": 2}
COLOUR = {0: "green", 1: "yellow", 2: "red"}
WATER_RANK = {"low": 0, "medium": 1, "high": 2}


def check_ph(crop, ph):
    if ph is None:
        return {"check": "ph", "result": "unknown", "reason": "no_data"}
    lo, hi = crop["ph_min"], crop["ph_max"]
    base = {"check": "ph", "value": ph, "range": [lo, hi]}
    if lo <= ph <= hi:
        return {**base, "result": "ok", "reason": "ph_ok"}
    if ph < lo:
        return {**base, "result": "warn" if lo - ph <= PH_WARN_MARGIN else "fail", "reason": "ph_low", "fix": "lime"}
    return {**base, "result": "warn" if ph - hi <= PH_WARN_MARGIN else "fail", "reason": "ph_high", "fix": "gypsum"}


def check_ec(crop, ec):
    if ec is None or crop.get("ec_max") is None:
        return {"check": "ec", "result": "unknown", "reason": "no_data"}
    base = {"check": "ec", "value": ec, "limit": crop["ec_max"]}
    if ec <= crop["ec_max"]:
        return {**base, "result": "ok", "reason": "ec_ok"}
    if ec <= crop["ec_max"] * EC_WARN_FACTOR:
        return {**base, "result": "warn", "reason": "ec_high", "fix": "drainage_gypsum"}
    return {**base, "result": "fail", "reason": "ec_too_high"}


def check_soil(crop, texture):
    if not texture:
        return {"check": "soil", "result": "unknown", "reason": "no_data"}
    prefs = crop.get("soil_pref") or []
    return {"check": "soil", "value": texture, "prefs": prefs, "result": "ok" if texture in prefs else "warn",
            "reason": "soil_ok" if texture in prefs else "soil_diff"}


def check_water(crop, source):
    need = crop.get("water_need") or "medium"
    base = {"check": "water", "value": source, "need": need}
    if source in ("borewell", "canal"):
        return {**base, "result": "ok", "reason": "water_ok"}
    if source == "rain":
        r = {"high": "fail", "medium": "warn", "low": "ok"}[need]
        return {**base, "result": r, "reason": "water_rain_" + r}
    return {**base, "result": "unknown", "reason": "no_data"}


def check_season(crop, month):
    months = crop.get("sowing_month_nums") or [int(m) for m in (crop.get("sowing_months") or []) if str(m).isdigit()]
    if not months:
        return {"check": "season", "result": "unknown", "reason": "no_data"}
    ok = month in months
    return {"check": "season", "value": month, "months": months, "result": "ok" if ok else "warn",
            "reason": "season_ok" if ok else "season_off"}


def nutrient_info(soil):
    if not soil:
        return {"check": "npk", "result": "unknown", "reason": "no_data"}
    return {"check": "npk", "result": "info", "reason": "npk_info",
            "value": {"N": soil.get("n_rating"), "P": soil.get("p_rating"), "K": soil.get("k_rating")}}


def evaluate(crop, soil, texture, water_source, month):
    checks = [check_ph(crop, soil and soil.get("ph")), check_ec(crop, soil and soil.get("ec")),
              check_soil(crop, texture), check_water(crop, water_source), check_season(crop, month), nutrient_info(soil)]
    worst = max((RANK[c["result"]] for c in checks if c["result"] in RANK), default=0)
    score = sum({"ok": 2, "warn": 1, "fail": 0}.get(c["result"], 1) for c in checks if c["check"] != "npk")
    return {"colour": COLOUR[worst], "checks": checks, "score": score,
            "fixes": [c["fix"] for c in checks if c.get("fix") and c["result"] == "warn"]}


def alternatives(all_crops, current_crop_id, soil, texture, water_source, month, n=3):
    best = {}
    for c in all_crops:
        if c["crop_id"] == current_crop_id:
            continue
        ev = evaluate(c, soil, texture, water_source, month)
        if ev["colour"] == "red":
            continue
        key = (RANK[{"green": "ok", "yellow": "warn"}[ev["colour"]]], -ev["score"])
        if c["crop_id"] not in best or key < best[c["crop_id"]][0]:
            best[c["crop_id"]] = (key, c, ev)
    ranked = sorted(best.values(), key=lambda x: x[0])[:n]
    return [{"crop_id": c["crop_id"], "name_en": c["name_en"], "name_ta": c["name_ta"], "variety": c["variety"],
             "colour": ev["colour"], "score": ev["score"]} for _, c, ev in ranked]
