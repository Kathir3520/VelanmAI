"""Warm-up at backend start: load Gemma + speech models and run each once, so the farmer's first question is not slow.
(The first real run of the Tamil speech model takes ~10 s; after that ~0.3 s.)"""
import logging, threading, time
from .config import settings

log = logging.getLogger("warmup")
STATE = {"ready": False, "busy": False, "done": [], "error": None, "seconds": None}
_clip = {"bytes": None}
_lock = threading.Lock()


def _run():
    t0 = time.time()
    try:
        from .ai import llm, stt, tts, interpreter
        llm.chat([{"role": "user", "content": "hi"}], temperature=0)                 # load Gemma, keep it loaded
        STATE["done"].append("llm")
        interpreter.interpret("நெல் வயலில் களை எப்போது எடுக்க வேண்டும்?")  # not shown to farmers: sample input that caches the interpreter instructions
        STATE["done"].append("interpreter")
        f = tts.synth("வணக்கம், இன்று என்ன கேள்வி?", "ta")  # not shown to farmers: loads the Tamil voice
        STATE["done"].append("tts")
        _clip["bytes"] = (settings.audio_dir / f).read_bytes()
        stt.transcribe(_clip["bytes"], "ta")                                          # load + first run of speech-to-text
        STATE["done"].append("stt")
    except Exception as e:  # the app still works; the first answer is just slower
        log.warning("warm-up failed: %s", e)
        STATE["error"] = str(e)[:200]
    finally:
        STATE.update(ready=True, busy=False, seconds=round(time.time() - t0, 1))
        log.info("warm-up finished in %ss: %s", STATE["seconds"], STATE["done"])


def start():
    with _lock:
        if STATE["busy"] or STATE["ready"]:
            return
        STATE["busy"] = True
    threading.Thread(target=_run, daemon=True, name="warmup").start()


def keep_hot():
    """Every 20 s (when idle): run speech-to-text once on the short warm-up clip (~0.3 s of work).
    On a 16 GB Mac with Gemma always loaded, macOS otherwise moves the idle speech model to swap, and the next
    spoken question waits 3-16 s while it is read back."""
    from .ai import stt
    if not STATE["ready"] or not _clip["bytes"] or "stt" not in STATE["done"]:
        return
    if time.time() - stt.LAST_USED["t"] < 15:
        return  # used recently: already in memory
    try:
        stt.transcribe(_clip["bytes"], "ta", keepalive=True)
    except Exception as e:
        log.warning("keep-hot failed: %s", e)
