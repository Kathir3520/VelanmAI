"""Speech -> text. ffmpeg -> 16 kHz mono WAV; faster-whisper detects language; Tamil -> IndicConformer, English -> Whisper."""
import logging, subprocess, tempfile, os
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import soundfile as sf
from ..config import settings
from .lazy import Lazy

log = logging.getLogger("stt")
MAX_SECONDS = 60
_pool = ThreadPoolExecutor(max_workers=1)
LAST_USED = {"t": 0.0}


def _load_whisper():
    from faster_whisper import WhisperModel
    return WhisperModel(settings.whisper_model, device="cpu", compute_type="int8")


def _load_conformer():
    from transformers import AutoModel
    return AutoModel.from_pretrained(settings.asr_ta_model, trust_remote_code=True)


WHISPER = Lazy("whisper", _load_whisper)
CONFORMER = Lazy("indic-conformer", _load_conformer)


class AudioError(Exception):
    pass


def to_wav16k(data: bytes) -> np.ndarray:
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in"), os.path.join(d, "out.wav")
        open(src, "wb").write(data)
        p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", "16000", "-t", str(MAX_SECONDS + 1), dst],
                           capture_output=True, timeout=30)
        if p.returncode != 0:
            raise AudioError("could not read audio")
        wav, sr = sf.read(dst, dtype="float32")
    if len(wav) / 16000 > MAX_SECONDS:
        raise AudioError("audio longer than 60 seconds")
    if len(wav) < 16000 * 0.3:
        raise AudioError("audio too short")
    return wav


def _transcribe(wav: np.ndarray, lang_hint: str):
    w = WHISPER.get()
    segs, info = w.transcribe(wav, beam_size=1, language=None)
    lang = info.language
    # The mic button defaults to the app language; detection is only a check.
    if lang not in ("ta", "en"):
        lang = lang_hint if lang_hint in ("ta", "en") else "ta"
    if lang == "en" and info.language_probability < 0.6 and lang_hint == "ta":
        lang = "ta"
    if lang == "en":
        text = " ".join(s.text.strip() for s in segs)
    else:
        import torch
        text = CONFORMER.get()(torch.from_numpy(wav).unsqueeze(0), "ta", "ctc")
        if isinstance(text, (list, tuple)):
            text = text[0]
    return {"lang": lang, "text": (text or "").strip(), "lang_prob": round(float(info.language_probability), 2)}


def transcribe(data: bytes, lang_hint: str = "ta", keepalive: bool = False):
    import time
    LAST_USED["t"] = time.time()
    wav = to_wav16k(data)
    return _pool.submit(_transcribe, wav, lang_hint).result(timeout=settings.asr_timeout)
