"""Load heavy models only when needed; unload after settings.model_idle_unload_s idle (saves RAM on 16 GB Mac)."""
import gc, threading, time, logging
from ..config import settings

log = logging.getLogger("lazy")
_ALL = []


class Lazy:
    def __init__(self, name, loader):
        self.name, self.loader = name, loader
        self.obj, self.last = None, 0.0
        self.lock = threading.Lock()
        _ALL.append(self)

    def get(self):
        with self.lock:
            if self.obj is None:
                t = time.time()
                self.obj = self.loader()
                log.info("loaded %s in %.1fs", self.name, time.time() - t)
            self.last = time.time()
            return self.obj

    def unload_if_idle(self):
        with self.lock:
            if self.name in settings.keep_loaded:
                return  # pinned in .env KEEP_LOADED
            if self.obj is not None and time.time() - self.last > settings.model_idle_unload_s:
                self.obj = None
                gc.collect()
                log.info("unloaded %s (idle)", self.name)


def sweep():
    for m in _ALL:
        m.unload_if_idle()


def loaded():
    return [m.name for m in _ALL if m.obj is not None]
