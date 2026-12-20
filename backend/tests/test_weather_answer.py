"""R6: weather questions in Ask are answered by code from the live forecast (no LLM); spray-time no longer asks for the crop."""
from datetime import datetime, timedelta
from backend.app import clock
from backend.app.ai import interpreter, weather_answer as wa, agent, tools


def fake_weather(loc, full=False):
    now = clock.now().replace(minute=0, second=0, microsecond=0)
    hours = [{"time": now + timedelta(hours=i), "temp": 27, "hum": 80, "prob": 90 if 20 <= i <= 30 else 5,
              "mm": 3.0 if 20 <= i <= 30 else 0, "wind": 6} for i in range(0, 8 * 24)]
    days = []
    for d in range(8):
        day = (clock.today() + timedelta(days=d))
        hs = [h for h in hours if h["time"].date() == day]
        days.append({"date": day.isoformat(), "code": 63 if d == 1 else 1, "tmax": 31, "tmin": 23, "mm": round(sum(h["mm"] for h in hs), 1),
                     "prob": max(h["prob"] for h in hs) if hs else 0, "wind": 6, "hum": 80})
    out = {"place": loc["name"], "place_ta": loc.get("name_ta"), "days": days[:5], "good_spray_windows": [{"date": clock.today().isoformat(), "time": "16:00"}],
           "now_check": {"ok_to_spray_now": True, "next_hours_checked": 12, "max_rain_chance_pct": 5, "rain_mm": 0, "max_wind_kmh": 6},
           "spray_rule": {"rain_prob_gt": 60, "within_hours": 12, "wind_kmh_gt": 15}, "fetched_at": datetime.now().isoformat(), "stale": False,
           "sources": [{"url": "https://open-meteo.com", "verified": True}]}
    if full:
        out["hours"], out["all_days"] = hours, days
    return out


def test_weather_questions_are_routed_to_the_live_forecast():
    for q in ["இன்னைக்கு மழை வருமா?", "இன்று வானிலை எப்படி இருக்கு?", "நாளைக்கு மழை பெய்யுமா?", "இப்போ வெப்பநிலை என்ன?",
              "Is it going to rain today?", "How is the weather in Madurai?", "mazhai varuma"]:
        assert interpreter.route(q)["type"] == "weather", q
    for q in ["மழைக்காலத்தில் நெல் சாகுபடி எப்படி?", "மழையால் பயிர் சேதம், இழப்பீடு எப்படி?"]:
        assert interpreter.route(q)["type"] != "weather", q


def test_place_named_in_tamil_or_english():
    assert wa.place_from_text("சென்னையில் இன்று மழை வருமா?")[0]["name"] == "Chennai"
    assert wa.place_from_text("மதுரைல நாளை மழையா")[0]["name"] == "Madurai"
    assert wa.place_from_text("weather in Thanjavur")[0]["district"] == "Thanjavur"


def test_tomorrow_answer_written_from_forecast(monkeypatch):
    monkeypatch.setattr(tools, "get_weather_at", fake_weather)
    st = {"slots": {"place": "Pattukkottai"}}
    _, _, text, extra, sources = wa.answer(st, "ta", "நாளைக்கு மழை பெய்யுமா?")
    assert extra["template_only"] and "நாளை" in text and "மழை வாய்ப்பு 90%" in text
    assert "Open-Meteo" in text and sources[0]["url"] == "https://open-meteo.com"
    _, _, text, _, _ = wa.answer(st, "en", "What is the weather this week?")
    assert text.count("\n- ") >= 7   # one line per day


def test_spray_time_needs_no_crop_and_says_when():
    st = {"slots": {}, "type": "when_to_spray"}
    assert "crop" not in agent.missing(st) and agent.missing(st) == ["place"]
