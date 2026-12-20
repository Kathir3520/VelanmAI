"""Weather questions in Ask ("இன்னைக்கு மழை வருமா?", "How is the weather in Madurai?") answered by code from the live
Open-Meteo forecast: the same data and the same cache as the Weather screen, so the numbers always match. No LLM, so dates,
rain chances and temperatures cannot be misread.

Rain words follow the India Meteorological Department (IMD) rainfall categories for 24 hours:
very light < 2.5 mm, light 2.5-15.5 mm, moderate 15.6-64.4 mm, heavy >= 64.5 mm.
"""
import csv, logging, re, unicodedata
from datetime import date, datetime, timedelta
from functools import lru_cache
import httpx
from .. import clock, refdata
from ..config import settings
from ..texts import T
from . import interpreter, tools

log = logging.getLogger("weather_answer")

WX_RX = re.compile(r"மழை|வானிலை|வெப்பநிலை|வெயில்|வெப்பம்|குளிர்|காற்று|ஈரப்பதம்|தூறல்|புயல்|மேகம்|"
                   r"\brain|weather|temperature|forecast|\bwind|humid|\bhot\b|\bcold\b|storm|cyclone|drizzle|"
                   r"mazhai|mazha\b|malai varuma|vaanilai|vanilai|veyil", re.I)
NOT_WX_RX = re.compile(r"காலம்|காலத்|பருவ|season|மழைக்குப் பிறகு|மழைக்கு பிறகு|after rain|மானாவாரி|rainfed|"
                       r"இழப்பீ|காப்பீ|claim|insurance|damage|சேதம்", re.I)
SPRAY_RX = re.compile(r"அடிக்க|தெளிக்க|தெளிப்ப|spray|மருந்து|marunthu|pesticide", re.I)
FERT_RX = re.compile(r"உரம்|யூரியா|பொட்டாஷ்|டிஏபி|urea|fertili[sz]er|\bdap\b|potash", re.I)
TEMP_RX = re.compile(r"வெப்பநிலை|வெயில்|வெப்பம்|சூடு|குளிர்|temperature|\bhot\b|\bcold\b|heat|veyil", re.I)
STORM_RX = re.compile(r"புயல்|cyclone|storm", re.I)
DAY2_RX = re.compile(r"நாளை ?மறுநாள்|நாளை ?மறு ?நாள்|day after tomorrow", re.I)
DAY1_RX = re.compile(r"நாளை|tomorrow|naalai|nalaiku|naalaiku|naliku", re.I)
WEEK_RX = re.compile(r"வாரம்|வாரத்|week|அடுத்த சில நாள்|அடுத்த \d+ நாள்|வரும் நாட்கள்|next few days|coming days|7 days|ஏழு நாள்|7 நாள்", re.I)

WEEKDAYS_TA = ["திங்கள்", "செவ்வாய்", "புதன்", "வியாழன்", "வெள்ளி", "சனி", "ஞாயிறு"]
MONTHS_TA = ["ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"]


def is_weather_question(text: str) -> bool:
    """A question about the weather itself (rain, temperature, wind), not about seasons, claims or how to spray."""
    t = text or ""
    return bool(WX_RX.search(t)) and not NOT_WX_RX.search(t) and len(t.split()) <= 16


# ---------------------------------------------------------------- places
def _latin_key(s: str) -> str:
    s = re.sub(r"[^a-z]", "", (s or "").lower()).replace("h", "")
    return re.sub(r"(.)\1+", r"\1", s)  # Viluppuram / Villupuram, Virudhunagar / Virudunagar


@lru_cache(maxsize=1)
def _places():
    p = settings.data_dir / "places_tn.csv"
    if not p.exists():
        return []
    return [{**r, "lat": float(r["lat"]), "lon": float(r["lon"]), "ta": [x for x in r["place_ta"].split("|") if x]}
            for r in csv.DictReader(p.open(encoding="utf-8"))]


def _loc(row, name_en, name_ta):
    return {"name": name_en, "name_ta": name_ta, "lat": row["lat"], "lon": row["lon"], "district": row["district"]}


def place_from_text(text: str):
    """(location or None, a place word the farmer said that we could not find or None)."""
    from .answer import place_in_text
    hit = place_in_text(text)  # the app's own villages and markets first
    if hit:
        loc = tools.find_place(hit["name"])
        if loc:
            return loc, None
    tn = interpreter.ta_norm
    words = re.findall(r"[\w\u0B80-\u0BFF]+", text)
    for w in words:
        for r in _places():
            if any(len(tn(ta)) >= 3 and tn(w).startswith(tn(ta)) for ta in r["ta"]) or \
                    (not re.search(r"[\u0B80-\u0BFF]", w) and len(w) > 3 and _latin_key(w) in (_latin_key(r["place"]), _latin_key(r["district"]))):
                return _loc(r, r["place"], r["ta"][0]), None
    # an English place name we do not list ("weather in Kodaikanal"): ask the free Open-Meteo geocoder
    m = re.search(r"\b(?:in|at|for|near)\s+([A-Z][a-zA-Z]+(?:\s[A-Z][a-zA-Z]+)?)", text)
    if m and m.group(1).lower() not in ("tamil", "india", "my", "the"):
        name = m.group(1)
        try:
            res = httpx.get("https://geocoding-api.open-meteo.com/v1/search",
                            params={"name": name, "count": 5, "countryCode": "IN", "language": "en"}, timeout=settings.weather_timeout).json()
            r = next((x for x in res.get("results") or [] if x.get("admin1") in ("Tamil Nadu", "Puducherry", "Kerala", "Karnataka", "Andhra Pradesh")),
                     (res.get("results") or [None])[0])
            if r:
                return {"name": _plain(r["name"]), "name_ta": None, "lat": r["latitude"], "lon": r["longitude"], "district": r.get("admin2") or r["name"]}, None
        except Exception as e:
            log.warning("geocode %s: %s", name, e)
        return None, name
    return None, None


# ---------------------------------------------------------------- wording
def _n(x):
    x = round(float(x), 1)
    return str(int(x)) if x == int(x) else str(x)


def _day_name(d: date, lang: str) -> str:
    diff = (d - clock.today()).days
    if diff == 0:
        return T("bot.ask.today", lang)
    if diff == 1:
        return T("bot.ask.tomorrow", lang)
    if diff == 2:
        return T("bot.wx.dayAfter", lang)
    return WEEKDAYS_TA[d.weekday()] if lang == "ta" else d.strftime("%A")


def _date(d: date, lang: str) -> str:
    return f"{MONTHS_TA[d.month - 1]} {d.day}" if lang == "ta" else d.strftime("%-d %B")


def _sky(code, lang):
    c = int(code or 0)
    b = 0 if c == 0 else c if c <= 3 else 45 if c < 50 else 51 if c < 60 else 61 if c <= 61 else 63 if c <= 63 else 65 if c < 70 else 80 if c < 95 else 95
    try:
        return T(f"wx.{b}", lang)
    except Exception:
        return ""


def rain_line(prob, mm, lang):
    prob, mm = int(round(prob or 0)), float(mm or 0)
    if mm < 0.5 and prob < 40:
        key = "rainNone"
    elif mm < 2.5:
        key = "rainDrizzle"
    elif mm < 15.6:
        key = "rainLight"
    elif mm < 64.5:
        key = "rainModerate"
    else:
        key = "rainHeavy"
    return T(f"bot.wx.{key}", lang, prob=prob, mm=_n(mm)), key


def _hour_word(t: datetime, lang: str) -> str:
    return t.strftime("%H:%M")


def clock_words(hhmm: str, lang: str) -> str:
    """'07:00' -> morning 7 o'clock / '7 am'; '16:00' -> evening 4 o'clock / '4 pm' (read aloud naturally)."""
    h = int(hhmm.split(":")[0])
    return T("bot.wx.morning" if h < 12 else "bot.wx.evening", lang, h=h if h <= 12 else h - 12)


def _plain(name: str) -> str:
    return unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode() or name


# ---------------------------------------------------------------- answer
def which_days(text: str):
    if WEEK_RX.search(text):
        return "week"
    if DAY2_RX.search(text):
        return 2
    if DAY1_RX.search(text):
        return 1
    return 0


def farm_lines(w, lang):
    """Spray and fertiliser advice from the app's weather rules (data/weather_rules.csv) on the same forecast."""
    from ..engines import weather_rules as wr
    out = []
    nc = w.get("now_check") or {}
    place = (w.get("place_ta") or w["place"]) if lang == "ta" else w["place"]
    if nc:
        if nc.get("ok_to_spray_now"):
            out.append(T("bot.wx.sprayOk", lang, hours=nc["next_hours_checked"], rain=_n(nc["max_rain_chance_pct"] or 0)))
        else:
            why = []
            if nc.get("max_rain_chance_pct") is not None and (w.get("spray_rule") or {}).get("rain_prob_gt", 60) < nc["max_rain_chance_pct"]:
                why.append(T("bot.ask.whyRain", lang, n=_n(nc["max_rain_chance_pct"])))
            if nc.get("max_wind_kmh") is not None and (w.get("spray_rule") or {}).get("wind_kmh_gt", 15) < nc["max_wind_kmh"]:
                why.append(T("bot.ask.whyWind", lang, n=_n(round(nc["max_wind_kmh"]))))
            line = T("bot.wx.sprayNo", lang, hours=nc.get("next_hours_checked", 12), why=", ".join(why) or T("bot.wx.badWeather", lang))
            win = (w.get("good_spray_windows") or [None])[0]
            if win:
                line += " " + T("bot.ask.goodTime", lang, day=_day_name(date.fromisoformat(win["date"]), lang), time=clock_words(win["time"], lang))
            out.append(line)
    fr = refdata.one("weather_rules", task_type="fertiliser")
    if fr and w.get("hours"):
        ev = wr.evaluate(fr["rule_json"], w["hours"], clock.now())
        if ev.get("known"):
            out.append(T("bot.wx.fertWait" if ev["blocked"] else "bot.wx.fertOk", lang, hours=fr["rule_json"].get("within_hours", 24), mm=_n(ev["rain_mm"])))
    return out


def answer(st, lang, text):
    """Returns the agent's result tuple (template answer) or None when there is no place / no forecast."""
    loc, unknown = place_from_text(text)
    note = None
    if not loc:
        from .agent import profile_defaults
        home = st["slots"].get("place") or profile_defaults().get("place")
        loc = tools.find_place(home) if home else None
        if loc and unknown:
            note = T("bot.wx.placeUnknown", lang, name=unknown, place=(loc.get("name_ta") or loc["name"]) if lang == "ta" else loc["name"])
    if not loc:
        msg = T("bot.wx.whichPlace", lang)
        return {}, "", msg, {"template_only": True}, []
    w = tools.get_weather_at(loc, full=True)
    place = (w.get("place_ta") or w["place"]) if lang == "ta" else w["place"]
    days = [d for d in w["all_days"] if d["date"] >= clock.today().isoformat()]
    now = clock.now()
    cur = min(w["hours"], key=lambda h: abs((h["time"] - now).total_seconds()))
    which = which_days(text)
    lines = []
    if note:
        lines.append(note)
    if which == "week":
        lines.append(T("bot.wx.headWeek", lang, place=place, n=min(7, len(days))))
        rainy = []
        for d in days[:7]:
            dd = date.fromisoformat(d["date"])
            rl, key = rain_line(d["prob"], d["mm"], lang)
            lines.append("- " + T("bot.wx.dayLine", lang, day=_day_name(dd, lang), sky=_sky(d["code"], lang), tmin=round(d["tmin"]), tmax=round(d["tmax"]),
                                   prob=int(d["prob"] or 0), mm=T("bot.wx.dayMm", lang, mm=_n(d["mm"])) if (d["mm"] or 0) >= 0.5 else ""))
            if key in ("rainLight", "rainModerate", "rainHeavy"):
                rainy.append(_day_name(dd, lang))
        lines.append(T("bot.sec.points", lang))
        lines.append("- " + (T("bot.wx.rainyDays", lang, days=", ".join(rainy)) if rainy else T("bot.wx.noRainWeek", lang)))
    else:
        d = days[min(which, len(days) - 1)]
        dd = date.fromisoformat(d["date"])
        lines.append(T("bot.wx.head", lang, place=place, day=_day_name(dd, lang), date=_date(dd, lang)))
        sky = _sky(d["code"], lang)
        if which == 0:
            lines.append("- " + T("bot.wx.now", lang, sky=sky, temp=round(cur["temp"]), hum=int(cur["hum"])))
        else:
            lines.append("- " + T("bot.wx.sky", lang, sky=sky))
        lines.append("- " + T("bot.wx.temps", lang, tmin=round(d["tmin"]), tmax=round(d["tmax"])))
        lines.append("- " + rain_line(d["prob"], d["mm"], lang)[0])
        lines.append("- " + T("bot.wx.wind", lang, wind=round(d["wind"] or 0)))
        if which == 0 and len(days) > 1:   # one line about tomorrow, farmers plan a day ahead
            t1 = days[1]
            lines.append("- " + T("bot.wx.tomorrowLine", lang, rain=rain_line(t1["prob"], t1["mm"], lang)[0]))
    fl = farm_lines(w, lang)
    if fl:
        lines.append(T("bot.sec.farmwork", lang))
        lines += ["- " + x for x in fl]
    if STORM_RX.search(text):
        lines.append(T("bot.wx.storm", lang))
    upd = datetime.fromisoformat(w["fetched_at"])
    lines.append(T("bot.wx.stale" if w.get("stale") else "bot.wx.source", lang, time=_hour_word(upd, lang), date=_date(upd.date(), lang)))
    sources = [{"title": "Open-Meteo live forecast", "url": "https://open-meteo.com", "verified": True}]
    return {}, "", "\n".join(lines), {"template_only": True, "blocks": True}, sources
