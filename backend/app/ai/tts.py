"""Text -> speech. Saves WAV files in data/audio and caches by text hash.

Voices, best first:
  1. Neural voice (TTS_NEURAL=edge): Microsoft Edge "Read aloud" neural voices — Tamil ta-IN-PallaviNeural, English
     en-IN-NeerjaNeural. Free, no key, natural rhythm and punctuation; needs internet.
  2. Offline Tamil: the Mac voice (TTS_TA_ENGINE=mac_say, "Vani") or MMS; offline English: MMS.
If the neural voice fails (no internet), the app keeps talking with the offline voice and retries the neural voice later.
"""
import asyncio, hashlib, logging, subprocess, tempfile, threading, time
import numpy as np
import soundfile as sf
from ..config import settings
from .lazy import Lazy
from .textnorm import clean_for_speech, for_tts, split_sentences
log = logging.getLogger("tts")


def _loader(model_name):
    def load():
        import torch
        from transformers import VitsModel, AutoTokenizer
        torch.set_num_threads(4)
        return AutoTokenizer.from_pretrained(model_name), VitsModel.from_pretrained(model_name).eval()
    return load


MODELS = {"ta": Lazy("tts-ta", _loader(settings.tts_ta_model)), "en": Lazy("tts-en", _loader(settings.tts_en_model))}
NEURAL_DOWN = {"until": 0.0}          # after a failure, skip the neural voice for a minute (no waiting on every clip offline)
_lock = threading.Lock()


def _engine(lang: str) -> str:
    if settings.tts_neural == "edge" and time.time() >= NEURAL_DOWN["until"]:
        return "edge"
    return "mac_say" if lang == "ta" and settings.tts_ta_engine == "mac_say" else "mms"


def pause_after(text: str) -> float:
    """Silence at the end of a clip, from its last punctuation (each sentence or comma part is its own clip)."""
    end = text.rstrip()[-1:]
    if end in (",", ";", ":"):
        return 0.3
    return 0.5  # . ? ! or a list line without punctuation = end of a sentence


def _ffmpeg(src, dst, extra_filter="", pause=0.0):
    af = ",".join(x for x in (extra_filter, f"apad=pad_dur={pause}" if pause else "") if x)
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", str(src)] + (["-af", af] if af else []) + ["-ar", "24000", "-ac", "1", str(dst)]
    subprocess.run(cmd, check=True, capture_output=True, timeout=settings.tts_timeout)


def _edge(spoken: str, lang: str, path, pause: float):
    import edge_tts
    voice = settings.tts_ta_neural_voice if lang == "ta" else settings.tts_en_neural_voice

    async def run(mp3):
        await asyncio.wait_for(edge_tts.Communicate(spoken, voice, rate=settings.tts_neural_rate).save(mp3), timeout=12)
    with tempfile.TemporaryDirectory() as d:
        mp3 = f"{d}/n.mp3"
        asyncio.run(run(mp3))
        _ffmpeg(mp3, path, pause=pause)


def _mac_say(spoken: str, path, pause: float):
    """The Mac's built-in Tamil voice (TTS_TA_VOICE), slowed by ffmpeg atempo (the voice ignores say's own rate setting)."""
    with tempfile.TemporaryDirectory() as d:
        raw = f"{d}/raw.aiff"
        subprocess.run(["say", "-v", settings.tts_ta_voice, "-o", raw, "--", spoken], check=True, capture_output=True, timeout=settings.tts_timeout)
        speed = min(max(settings.tts_ta_speed, 0.5), 2.0)
        _ffmpeg(raw, path, f"atempo={speed}", pause)


def spoken_text(text: str, lang: str, engine: str) -> str:
    """What the voice reads. Neural voices read Tamil numbers and English words themselves well, but our number words are
    checked, so numbers are written out in words for every engine."""
    return for_tts(clean_for_speech(text, lang), lang)


def synth(text: str, lang: str, name: str | None = None) -> str | None:
    """Speak one piece of text; returns file name inside data/audio (or None if nothing speakable)."""
    lang = "ta" if lang == "ta" else "en"
    eng = _engine(lang)
    spoken = spoken_text(text, lang, eng)
    if not spoken or not any(c.isalnum() for c in spoken):
        return None
    pause = 0.25 if eng == "edge" else pause_after(text)   # the neural voice already pauses at its own punctuation
    fname = name or _fname(lang, eng, spoken, pause)
    path = settings.audio_dir / fname
    if path.exists():
        return fname
    if eng == "edge":
        try:
            _edge(spoken, lang, path, pause)
            return fname
        except Exception as e:
            with _lock:
                NEURAL_DOWN["until"] = time.time() + 60
            log.warning("neural voice failed (offline?), using the offline voice for 1 minute: %s", e)
            eng = "mac_say" if lang == "ta" and settings.tts_ta_engine == "mac_say" else "mms"
            pause = pause_after(text)
            fname = name or _fname(lang, eng, spoken, pause)
            path = settings.audio_dir / fname
            if path.exists():
                return fname
    if eng == "mac_say":
        try:
            _mac_say(spoken, path, pause)
            return fname
        except Exception as e:  # voice missing / say failed → the open-source MMS voice
            log.warning("mac voice failed, using MMS: %s", e)
    import torch
    tok, model = MODELS[lang].get()
    inputs = tok(spoken, return_tensors="pt")
    if inputs["input_ids"].shape[1] < 2:
        return None
    with torch.no_grad():
        wav = model(**inputs).waveform[0].numpy()
    wav = np.concatenate([wav, np.zeros(int(0.15 * model.config.sampling_rate), dtype=wav.dtype)])  # short pause
    sf.write(path, wav, model.config.sampling_rate)
    return fname


def _fname(lang, eng, spoken, pause):
    if eng == "edge":
        voice = f"edge:{settings.tts_ta_neural_voice if lang == 'ta' else settings.tts_en_neural_voice}:{settings.tts_neural_rate}:p{pause}:"
    elif eng == "mac_say":
        voice = f"{eng}:{settings.tts_ta_voice}:{settings.tts_ta_speed}:p{pause}:"
    else:
        voice = ""
    key = hashlib.sha1(f"{lang}:{voice}{spoken}".encode()).hexdigest()[:16]
    return f"tts_{lang}_{key}.wav"


def neural() -> bool:
    return _engine("ta") == "edge"


def synth_sentences(text: str, lang: str) -> list[str]:
    """Long text → one clip per sentence (in order, a few at a time for the neural voice)."""
    from concurrent.futures import ThreadPoolExecutor
    parts = [s for s in speech_sentences(text) if s]
    if not parts:
        return []

    def one(s):
        try:
            return synth(s, lang)
        except Exception as e:  # never break the app because of voice
            log.warning("tts failed: %s", e)
            return None
    workers = 4 if neural() else 1
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return [f for f in ex.map(one, parts) if f]


def speech_sentences(text: str) -> list[str]:
    """Sentences for speaking. A heading line ('What to do now:') joins the next line so it is said as one phrase;
    list lines without an end mark get a full stop so the voice pauses."""
    out = []
    for s in split_sentences(text or ""):
        s = s.strip()
        if not s:
            continue
        if s[-1] not in ".?!:;,।":
            s += "."
        if out and out[-1].endswith(":") and len(out[-1]) < 40:
            out[-1] = out[-1] + " " + s
        else:
            out.append(s)
    return out
