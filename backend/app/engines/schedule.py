"""8.4 Schedule generator + catch-up logic.

Calendar day values: integer days after sowing, or 'H-10' / 'H+3' relative to harvest (= variety duration).
Status on a given day:
  upcoming  - before due_from
  do_now    - inside due_from..due_until
  late_ok   - after due_until but on/before late_until  ("late but still OK this week")
  skipped   - after late_until ("too late - skip & adjust"; if_missed says how the plan adjusts)
"""
from datetime import date, timedelta


def parse_day(v, duration: int) -> int:
    v = str(v).strip().upper()
    if v.startswith("H"):
        return duration + int(v[1:] or 0)
    return int(float(v))


def build_tasks(calendar_rows, crop_id, method, duration, sowing: date):
    out = []
    for r in calendar_rows:
        if r["crop_id"] != crop_id or r["method"] != method:
            continue
        f, u, l = (parse_day(r[k], duration) for k in ("due_from_day", "due_until_day", "late_until_day"))
        out.append({"task_id": r["task_id"], "day_from": f, "day_until": u, "day_late": l,
                    "due_date": sowing + timedelta(days=f), "due_until": sowing + timedelta(days=u),
                    "late_until": sowing + timedelta(days=l), "row": r})
    return sorted(out, key=lambda t: (t["day_from"], t["day_until"]))


def classify(due_from: date, due_until: date, late_until: date, if_missed: str, today: date, stored_status: str = "pending"):
    if stored_status in ("done", "skipped", "problem", "no_problem"):
        return stored_status
    if today < due_from:
        return "upcoming"
    if today <= due_until:
        return "do_now"
    if today <= late_until:
        return "late_ok"
    return "skipped"


def stage_for_day(tasks, day: int, duration: int):
    """Stage = stage of the latest task that has started by this day."""
    stage = None
    for t in tasks:
        if t["day_from"] <= day and t["row"].get("stage"):
            stage = t["row"]["stage"]
    if day >= duration - 3:
        stage = "harvest"
    return stage or "nursery"


def progress(sowing: date, duration: int, today: date):
    day = (today - sowing).days
    return {"day": day, "duration": duration, "days_to_harvest": max(0, duration - day),
            "pct": max(0, min(100, round(100 * day / duration))) if duration else 0}
