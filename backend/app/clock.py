"""'Today' for the app. Demo controls can move the date forward (AppState key 'day_offset')."""
from datetime import date, datetime, timedelta
from sqlmodel import Session
from .db import engine
from .models.tables import AppState


def get_state(key: str, default: str = "") -> str:
    with Session(engine) as s:
        r = s.get(AppState, key)
        return r.value if r else default


def set_state(key: str, value: str):
    with Session(engine) as s:
        r = s.get(AppState, key) or AppState(key=key, value=value)
        r.value = value
        s.add(r); s.commit()


def offset_days() -> int:
    try:
        return int(get_state("day_offset", "0"))
    except ValueError:
        return 0


def today() -> date:
    return date.today() + timedelta(days=offset_days())


def now() -> datetime:
    return datetime.now() + timedelta(days=offset_days())
