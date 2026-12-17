from typing import Literal
from fastapi import APIRouter
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from ..ai import tts

router = APIRouter(prefix="/speech", tags=["speech"])


class TTSIn(BaseModel):
    text: str = Field(max_length=2000)
    lang: Literal["ta", "en"] = "ta"


@router.post("/tts")
async def speak(body: TTSIn):
    files = await run_in_threadpool(tts.synth_sentences, body.text, body.lang)
    return {"urls": [f"/api/audio/{f}" for f in files]}
