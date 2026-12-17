"""Re-generate Tamil + English audio for today's alerts (normally done automatically when an alert is created).
Run: .venv/bin/python -m backend.scripts.pregen_alert_audio
"""
from sqlmodel import Session, select
from backend.app.db import engine, init_db
from backend.app.models.tables import Alert
from backend.app.services.alerts import pregen_audio

if __name__ == "__main__":
    init_db()
    with Session(engine) as s:
        ids = [a.id for a in s.exec(select(Alert))]
    pregen_audio(ids)
    print(f"audio ready for {len(ids)} alerts")
