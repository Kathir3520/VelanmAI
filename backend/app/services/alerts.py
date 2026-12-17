"""Builds alerts from weather rules + schedule. Templates only (no LLM); audio pre-generated in the background."""
import json, logging, threading
from datetime import date, datetime, timedelta
from sqlmodel import Session, select
from .. import refdata, clock
from ..db import engine
from ..models.tables import Alert, FarmCrop, TaskInstance, Profile
from ..engines import weather_rules as wr, schedule
from . import open_meteo, farm as farm_svc

log = logging.getLogger("alerts")
MONTHS_TA = ["ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"]


def fmt_date(d: date, lang: str):
    return f"{MONTHS_TA[d.month - 1]} {d.day}" if lang == "ta" else d.strftime("%d %b")


def village_weather(profile: Profile, force=False):
    soil = refdata.one("soil_village", district=profile.district, village=profile.village)
    if not soil:
        return None
    key = f"{profile.district}|{profile.village}"
    raw, fetched_at, stale = open_meteo.get_raw(key, soil["lat"], soil["lon"], force=force)
    hours, days = open_meteo.normalise(raw, clock.get_state("simulate_rain", "0") == "1")
    return {"hours": hours, "days": days, "fetched_at": fetched_at, "stale": stale, "village": profile.village, "district": profile.district,
            "lat": soil["lat"], "lon": soil["lon"]}


def rule_for(task_type):
    return refdata.one("weather_rules", task_type=task_type)


def _add_alert(s: Session, level, typ, key, data, for_date):
    if s.exec(select(Alert).where(Alert.dedupe_key == key)).first():
        return None
    a = Alert(level=level, type=typ, text_key=typ, data_json=json.dumps(data, ensure_ascii=False, default=str), for_date=for_date, dedupe_key=key)
    s.add(a); s.commit(); s.refresh(a)
    return a


def run_rules(force_fetch=False) -> list[int]:
    """Check every active crop's tasks against the forecast. Moves blocked tasks and creates alerts. Returns new alert ids."""
    new_ids = []
    with Session(engine) as s:
        p = s.get(Profile, 1)
        if not p or not p.village:
            return []
        try:
            wx = village_weather(p, force=force_fetch)
        except Exception as e:
            log.warning("no weather: %s", e)
            return []
        if not wx:
            return []
        today, now = clock.today(), clock.now()
        for fc in s.exec(select(FarmCrop).where(FarmCrop.status == "active")).all():
            crop = farm_svc.crop_row(fc.crop_id, fc.variety)
            cal = {r["task_id"]: r for r in farm_svc.calendar(fc.crop_id, fc.method)}
            for ti in s.exec(select(TaskInstance).where(TaskInstance.farm_crop_id == fc.id)).all():
                row = cal.get(ti.task_id)
                if not row:
                    continue
                st = schedule.classify(ti.due_date, ti.due_until, ti.late_until, row.get("if_missed"), today,
                                       "pending" if ti.status == "moved" else ti.status)
                active = st in ("do_now", "late_ok") or ti.status == "problem"
                if not active:
                    continue
                cond = row.get("weather_condition") or "none"
                task_text = {"en": row["task_en"], "ta": row["task_ta"]}
                rule_row = rule_for(cond) if cond != "none" else None
                if rule_row:
                    start = now if ti.due_date <= today else datetime.combine(ti.due_date, datetime.min.time()).replace(hour=7)
                    ev = wr.evaluate(rule_row["rule_json"], wx["hours"], start)
                    if ev["blocked"]:
                        data = {"task_id": ti.id, "farm_crop_id": fc.id, "task": task_text, "task_type": cond,
                                "max_prob": ev["max_prob"], "rain_mm": ev["rain_mm"], "max_wind": ev["max_wind"],
                                "first_rain": ev["first_rain"].isoformat() if ev["first_rain"] else None,
                                "alert": {"en": rule_row["alert_en"], "ta": rule_row["alert_ta"]},
                                "advice": {"en": rule_row.get("advice_en"), "ta": rule_row.get("advice_ta")},
                                "source_url": rule_row.get("source_url"), "verified": bool(rule_row.get("_verified"))}
                        if cond != "harvest":
                            limit = max(ti.late_until, today + timedelta(days=7))
                            nd = wr.next_ok_day(rule_row["rule_json"], wx["hours"], today, limit) or today + timedelta(days=2)
                            gap = (ti.late_until - ti.due_until).days
                            ti.due_date = nd
                            ti.due_until = max(ti.due_until, nd)
                            ti.late_until = max(ti.late_until, ti.due_until + timedelta(days=max(gap, 1)))
                            ti.status = "moved"
                            ti.moved_reason = "rain" if "wind" not in ev["reasons"] else "wind"
                            s.add(ti); s.commit()
                            data["next_date"] = nd.isoformat()
                        data["text"] = render_block(data)
                        a = _add_alert(s, "red", "weather_block", f"block:{ti.id}:{today}", data, today)
                        if a:
                            new_ids.append(a.id)
                        continue
                if st == "do_now" and ti.due_date <= today <= ti.due_until and ti.status not in ("problem",):
                    inputs = farm_svc.task_inputs(row, fc, crop, farm_svc.fert_plan(fc, p))
                    data = {"task_id": ti.id, "farm_crop_id": fc.id, "task": task_text, "inputs": inputs,
                            "source_url": row.get("source_url"), "verified": bool(row.get("_verified"))}
                    data["text"] = render_task(data)
                    a = _add_alert(s, "yellow", "task_today", f"task:{ti.id}:{today}", data, today)
                    if a:
                        new_ids.append(a.id)
            # pest-favourable weather (info)
            day_no = (today - fc.sowing_date).days
            for pr in refdata.rows("pest_weather_rules"):
                pest = refdata.one("pests", pest_id=pr["pest_id"])
                if not pest or not ((pest.get("stage_days_from") or 0) <= day_no <= (pest.get("stage_days_to") or 999)):
                    continue
                days = [d for d in wx["days"] if d["hum"] is not None and d["date"] >= today.isoformat()][:5]
                if wr.pest_risk(pr["condition"], days):
                    data = {"pest_id": pr["pest_id"], "farm_crop_id": fc.id, "pest": {"en": pest["name_en"], "ta": pest["name_ta"]},
                            "alert": {"en": pr["alert_en"], "ta": pr["alert_ta"]}, "source_url": pr.get("source_url"),
                            "verified": bool(pr.get("_verified"))}
                    data["text"] = {"en": pr["alert_en"], "ta": pr["alert_ta"]}
                    a = _add_alert(s, "green", "pest_weather", f"pest:{fc.id}:{pr['pest_id']}:{today}", data, today)
                    if a:
                        new_ids.append(a.id)
    if new_ids:
        threading.Thread(target=pregen_audio, args=(new_ids,), daemon=True).start()
    return new_ids


def render_block(d):
    out = {}
    for lang in ("en", "ta"):
        task = d["task"][lang]
        if d.get("next_date"):
            nd = fmt_date(date.fromisoformat(d["next_date"]), lang)
            moved = f"“{task}” — moved to {nd}." if lang == "en" else f"“{task}” — {nd} அன்றைக்கு மாற்றப்பட்டது."
        else:
            moved = f"“{task}”."
        out[lang] = f"{d['alert'][lang]} {moved} {d['advice'][lang] or ''}".strip()
    return out


def render_task(d):
    out = {}
    for lang in ("en", "ta"):
        unit = {"kg": "கிலோ", "g": "கிராம்", "t": "டன்"} if lang == "ta" else {}
        parts = []
        for i in d["inputs"]:
            q = f"{i['qty']} {unit.get(i['unit'], i['unit'])}"
            if i.get("bags"):
                q = f"{i['bags']} மூட்டை ({q})" if lang == "ta" else f"{i['bags']} bags ({q})"
            parts.append(f"{i['name_ta' if lang == 'ta' else 'name_en']}: {q}")
        head = "இன்றைய வேலை: " if lang == "ta" else "Today's task: "
        out[lang] = head + d["task"][lang] + (". " + ". ".join(parts) if parts else "") + "."
    return out


def pregen_audio(ids):
    from ..ai import tts
    for aid in ids:
        with Session(engine) as s:
            a = s.get(Alert, aid)
            if not a:
                continue
            text = json.loads(a.data_json).get("text", {})
            try:
                ta = tts.synth_sentences(text.get("ta", ""), "ta")
                en = tts.synth_sentences(text.get("en", ""), "en")
                a.audio_path_ta, a.audio_path_en = json.dumps(ta), json.dumps(en)
                s.add(a); s.commit()
            except Exception as e:
                log.warning("alert audio failed: %s", e)
