from datetime import datetime, date, timedelta
from backend.app.engines import weather_rules as wr

SPRAY = {"rain_prob_gt": 60, "within_hours": 12, "wind_kmh_gt": 15}


def hours(start, n, prob=0, mm=0, wind=5, rain_from=None, rain_to=None):
    out = []
    for i in range(n):
        t = start + timedelta(hours=i)
        rainy = rain_from is not None and rain_from <= i < rain_to
        out.append({"time": t, "prob": 90 if rainy else prob, "mm": 4 if rainy else mm, "wind": wind, "hum": 80, "temp": 27})
    return out


def test_spray_blocked_by_rain_within_12h():
    s = datetime(2027, 1, 1, 6)
    h = hours(s, 72, rain_from=8, rain_to=30)
    ev = wr.evaluate(SPRAY, h, s)
    assert ev["blocked"] and "rain_prob" in ev["reasons"] and ev["first_rain"] == s + timedelta(hours=8)


def test_spray_ok_when_dry_and_calm():
    s = datetime(2027, 1, 1, 6)
    assert not wr.evaluate(SPRAY, hours(s, 24), s)["blocked"]


def test_wind_blocks_spray():
    s = datetime(2027, 1, 1, 6)
    assert wr.evaluate(SPRAY, hours(s, 24, wind=20), s)["reasons"] == ["wind"]


def test_next_ok_day_after_rain():
    s = datetime(2027, 1, 1, 0)
    h = hours(s, 24 * 5, rain_from=0, rain_to=40)   # rain until day 2, 16:00
    assert wr.next_ok_day(SPRAY, h, date(2027, 1, 1), date(2027, 1, 5)) == date(2027, 1, 3)


def test_irrigation_rain_mm():
    s = datetime(2027, 1, 1, 0)
    ev = wr.evaluate({"rain_mm_gt": 10, "within_hours": 24}, hours(s, 24, rain_from=0, rain_to=3), s)
    assert ev["blocked"] and ev["rain_mm"] == 12


def test_pest_risk_consecutive_days():
    days = [{"hum": 92, "tmin": 21, "tmax": 27}, {"hum": 93, "tmin": 22, "tmax": 26}, {"hum": 60, "tmin": 22, "tmax": 30}]
    assert wr.pest_risk({"humidity_min": 90, "temp_min": 20, "temp_max": 28, "days": 2}, days)
    assert not wr.pest_risk({"humidity_min": 90, "temp_min": 20, "temp_max": 28, "days": 3}, days)
