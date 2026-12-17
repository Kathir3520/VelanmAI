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
async def transcribe(audio: UploadFile = File(...), lang_hint: str = Form("ta"), interpret: str = Form("0")):
    data = await audio.read()
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "audio too large")
    try:
        r = await run_in_threadpool(stt.transcribe, data, lang_hint if lang_hint in ("ta", "en") else "ta")
    except stt.AudioError as e:
        raise HTTPException(400, str(e))
    except Exception:
        log.exception("transcribe failed")  # never log audio content
        raise HTTPException(503, "speech recognition unavailable — please type")
    fixed, fixes = glossary.correct(r["text"])
    out = {"lang": r["lang"], "text": fixed, "raw": r["text"], "corrections": fixes}
    if interpret == "1" and fixed:
        from ..ai import interpreter
        out["intent"] = await run_in_threadpool(interpreter.interpret, fixed)
    return out


class TTSIn(BaseModel):
    text: str = Field(max_length=2000)
    lang: Literal["ta", "en"] = "ta"


@router.post("/tts")
async def speak(body: TTSIn):
    files = await run_in_threadpool(tts.synth_sentences, body.text, body.lang)
    return {"urls": [f"/api/audio/{f}" for f in files]}


_warming = {"busy": False}


@router.post("/warm")
def warm():
    """Called when the Ask screen opens: load speech + AI models in the background so the first question is quick."""
    if _warming["busy"]:
        return {"warming": True}

    def run():
        _warming["busy"] = True
        try:
            from ..ai import llm
            for m in (stt.WHISPER, stt.CONFORMER, tts.MODELS["ta"]):
                m.get()
            llm.chat([{"role": "user", "content": "hi"}], temperature=0)
        except Exception as e:
            log.warning("warm-up failed: %s", e)
        finally:
            _warming["busy"] = False
    import threading
    threading.Thread(target=run, daemon=True).start()
    return {"warming": True}
