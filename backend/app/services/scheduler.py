"""Background jobs (APScheduler). Jobs are registered in later phases."""
from apscheduler.schedulers.background import BackgroundScheduler

_sched = BackgroundScheduler()
JOBS = []  # list of (func, trigger_kwargs)

def start():
    for fn, kw in JOBS:
        _sched.add_job(fn, **kw)
    if not _sched.running:
        _sched.start()

def stop():
    if _sched.running:
        _sched.shutdown(wait=False)
