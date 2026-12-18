import logging
from typing import Literal
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from ..ai import tts, stt, glossary

router = APIRouter(prefix="/speech", tags=["speech"])
log = logging.getLogger("speech")
MAX_AUDIO_BYTES = 6 * 1024 * 1024


@router.post("/transcribe")
async def transcribe(audio: UploadFile = File(...), lang_hint: str = Form("ta"), clean: str = Form("1")):
    """Clip from the mic → text for the input box (the farmer checks it before sending).
    Errors: 400 {code: too_short | unreadable | too_long}."""
    import uuid
    data = await audio.read()
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "audio too large")
    name = uuid.uuid4().hex[:6]
    try:
        r = await run_in_threadpool(stt.transcribe, data, lang_hint if lang_hint in ("ta", "en") else "ta", name)
    except stt.AudioError as e:
        from ..ai import audio as _a
        _a.debug_note(name, error=e.code)
        raise HTTPException(400, {"code": e.code})
    except Exception:
        log.exception("transcribe failed")  # never log audio content
        raise HTTPException(503, "speech recognition unavailable — please type")
    fixed, fixes = glossary.correct(r["text"]) if r["lang"] == "ta" else (r["text"], [])  # English speech stays English
    out = {"lang": r["lang"], "text": fixed, "raw": r["text"], "corrections": fixes, "engine": r["engine"],
           "stt_seconds": r["seconds"], "audio": r["audio"], "clear": True}
    if clean == "1" and fixed and r["lang"] == "ta":
        c = await run_in_threadpool(meaning, fixed)
        if c:
            out["text"], out["clear"] = c["text"] or fixed, bool(c["clear"])
    from ..ai import audio as _a
    _a.debug_note(name, raw=r["text"], text=out["text"], engine=r["engine"], stt_seconds=r["seconds"])
    log.info("speech %s: %.1fs audio, %.1fs speech, %s %.2fs", name, r["audio"].get("decoded_s", 0), r["audio"].get("speech_s", 0), r["engine"], r["seconds"])
    return out


MEANING_SCHEMA = {"type": "object", "properties": {"text": {"type": "string"}, "clear": {"type": "boolean"}}, "required": ["text", "clear"]}


def meaning(text: str):
    """Gemma reads the transcript as a farmer's question. It may contain speech errors: fix obvious mis-heard words, keep the meaning.
    clear=false when the meaning is still not clear (Ask then confirms once: "You said: …, correct?")."""
    from ..ai import llm
    terms = "; ".join(f"{r.get('local_term')} = {r.get('standard_ta')} ({r.get('standard_en') or r.get('english') or ''})" for r in glossary.relevant(text, 10))
    prompt = ("This text came from Tamil speech recognition of a farmer in Tamil Nadu talking about farming. It may contain speech errors "
              "(wrong or broken words, missing spaces). Interpret the farmer's meaning and rewrite it as the farmer's question in correct, simple Tamil. "
              "Keep the farmer's own words where they are right; never add facts, numbers or crops that were not said. "
              "Set clear=false if you cannot tell what the farmer means.\n"
              + (f"Local farm words: {terms}\n" if terms else "") + f"Text: {text}")
    try:
        import concurrent.futures as cf
        with cf.ThreadPoolExecutor(1) as ex:
            r = ex.submit(llm.chat_json, [{"role": "user", "content": prompt}], 0.0, MEANING_SCHEMA).result(timeout=8)
        out = (r.get("text") or "").strip()
        from ..ai.guards import numbers_in
        if not out or numbers_in(out) - numbers_in(text):  # never let it add numbers
            return {"text": text, "clear": bool(r.get("clear", True))}
        return {"text": out, "clear": bool(r.get("clear", True))}
    except Exception as e:
        log.warning("meaning check skipped: %s", e)
        return None


class TTSIn(BaseModel):
    text: str = Field(max_length=2000)
    lang: Literal["ta", "en"] = "ta"


@router.post("/tts")
async def speak(body: TTSIn):
    files = await run_in_threadpool(tts.synth_sentences, body.text, body.lang)
    return {"urls": [f"/api/audio/{f}" for f in files]}


@router.post("/warm")
def warm():
    """Called when the Ask screen opens. The backend already warms up at start; this only starts it if it has not run."""
    from .. import warmup
    warmup.start()
    return {"warming": not warmup.STATE["ready"]}
