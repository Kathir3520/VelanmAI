"""Background jobs: weather at 05:00 + every 3 h (rules re-run), idle model unloading every minute."""
import logging
from apscheduler.schedulers.background import BackgroundScheduler

log = logging.getLogger("scheduler")
_sched = BackgroundScheduler(timezone="Asia/Kolkata")


def _weather_job():
    from . import alerts
    try:
        alerts.run_rules(force_fetch=True)
    except Exception as e:
        log.warning("weather job failed: %s", e)


def _sweep():
    from ..ai import lazy
    lazy.sweep()


def _claim_reminders():
    try:
        from . import claim
        claim.reminders()
    except Exception as e:
        log.warning("claim reminders failed: %s", e)


def _keep_hot():
    from .. import warmup
    warmup.keep_hot()


def start():
    if _sched.running:
        return
    _sched.add_job(_weather_job, "cron", hour=5, minute=0, id="weather_0500")
    _sched.add_job(_weather_job, "interval", hours=3, id="weather_3h")
    _sched.add_job(_sweep, "interval", minutes=1, id="sweep")
    _sched.add_job(_keep_hot, "interval", seconds=20, id="keep_hot", max_instances=1, coalesce=True)
    _sched.add_job(_claim_reminders, "interval", hours=1, id="claim_reminders")
    _sched.start()


def stop():
    if _sched.running:
        _sched.shutdown(wait=False)
