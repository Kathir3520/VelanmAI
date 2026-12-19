"""8.6 Mandi — per-kg conversion, consecutive-day trend, best market after transport (distance x Rs/km per quintal)."""
import math
from ..config import settings

# crop_id (crops.csv) -> commodity name in the mandi file (Agmarknet style). Crops not listed here have no price rows.
COMMODITY = {"paddy": "Paddy", "paddy_samba": "Paddy", "maize": "Maize", "ragi": "Ragi", "redgram": "Red Gram",
             "blackgram": "Black Gram", "greengram": "Green Gram", "groundnut": "Groundnut", "soybean": "Soybean",
             "wheat": "Wheat", "bengalgram": "Bengal Gram", "varagu": "Kodo Millet", "cowpea": "Cowpea"}


def haversine_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def trend(series):
    """series: modal prices oldest->newest. Returns ('rising'|'falling'|'steady', consecutive days)."""
    if len(series) < 2:
        return "steady", 0
    direction, n = None, 0
    for i in range(len(series) - 1, 0, -1):
        d = series[i] - series[i - 1]
        s = "rising" if d > 0 else "falling" if d < 0 else "steady"
        if direction is None:
            direction = s
        if s != direction or s == "steady":
            break
        n += 1
    return (direction or "steady") if n else "steady", n


def commodity_name(crop):
    return COMMODITY.get((crop or "").lower(), crop)


def summary(rows, markets, crop, market=None, origin=None, rate=None):
    rate = settings.transport_rs_per_km if rate is None else rate
    name = commodity_name(crop)
    rs = [r for r in rows if r["commodity"].lower() == (name or "").lower()]
    if not rs:
        return {"commodity": name, "markets": [], "error": "no_data"}
    mk = {m["market"]: m for m in markets}
    out = []
    for m in sorted({r["market"] for r in rs}):
        if market and m.lower() != market.lower():
            continue
        series = sorted((r for r in rs if r["market"] == m), key=lambda r: r["date"])
        last = series[-1]
        prev = series[-2] if len(series) > 1 else None
        tr, n = trend([r["modal_price"] for r in series])
        item = {"market": m, "market_ta": mk.get(m, {}).get("market_ta"), "district": last["district"], "date": last["date"],
                "modal": last["modal_price"], "min": last["min_price"], "max": last["max_price"],
                "modal_per_kg": round(last["modal_price"] / 100, 2), "min_per_kg": round(last["min_price"] / 100, 2), "max_per_kg": round(last["max_price"] / 100, 2),
                "change": round(last["modal_price"] - prev["modal_price"]) if prev else 0, "trend": tr, "trend_days": n,
                "history": [{"date": r["date"], "modal": r["modal_price"], "min": r["min_price"], "max": r["max_price"]} for r in series[-14:]]}
        if origin and m in mk:
            km = round(haversine_km(origin, (mk[m]["lat"], mk[m]["lon"])))
            item["distance_km"] = km
            item["transport_per_quintal"] = round(km * rate)
            item["net_modal"] = round(last["modal_price"] - km * rate)
        out.append(item)
    best = max(out, key=lambda x: x.get("net_modal", x["modal"])) if out else None
    return {"commodity": name, "markets": out, "best_market": best["market"] if best else None, "transport_rs_per_km": rate}
