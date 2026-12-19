"""Text -> speech with MMS-TTS (Tamil / English). Saves WAV files in data/audio and caches by text hash."""
import hashlib, logging
import numpy as np
import soundfile as sf
from ..config import settings
from .lazy import Lazy
from .textnorm import for_tts, split_sentences

log = logging.getLogger("tts")


def _loader(model_name):
    def load():
        import torch
        from transformers import VitsModel, AutoTokenizer
        torch.set_num_threads(4)
        return AutoTokenizer.from_pretrained(model_name), VitsModel.from_pretrained(model_name).eval()
    return load


MODELS = {"ta": Lazy("tts-ta", _loader(settings.tts_ta_model)), "en": Lazy("tts-en", _loader(settings.tts_en_model))}


def _engine(lang: str) -> str:
    return "mac_say" if lang == "ta" and settings.tts_ta_engine == "mac_say" else "mms"


def pause_after(text: str) -> float:
    """Silence at the end of a clip, from its last punctuation. The Mac voice ignores full stops (same length with or without)
    and pauses only ~0.2 s at a comma, so the pauses are added here. Each sentence (or comma part) is its own clip."""
    end = text.rstrip()[-1:]
    if end in (",", ";", ":"):
        return 0.3
    return 0.5  # . ? ! or a list line without punctuation = end of a sentence


def _mac_say(spoken: str, path, pause: float):
    """The Mac's built-in Tamil voice (TTS_TA_VOICE), slowed by ffmpeg atempo (the voice ignores say's own rate setting)."""
    import subprocess, tempfile
    with tempfile.TemporaryDirectory() as d:
        raw = f"{d}/raw.aiff"
        subprocess.run(["say", "-v", settings.tts_ta_voice, "-o", raw, "--", spoken], check=True, capture_output=True, timeout=settings.tts_timeout)
        speed = min(max(settings.tts_ta_speed, 0.5), 2.0)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", raw, "-af", f"atempo={speed},apad=pad_dur={pause}", "-ar", "22050", "-ac", "1",
                        str(path)], check=True, capture_output=True, timeout=settings.tts_timeout)


def synth(text: str, lang: str, name: str | None = None) -> str | None:
    """Speak one piece of text; returns file name inside data/audio (or None if nothing speakable)."""
    lang = "ta" if lang == "ta" else "en"
    spoken = for_tts(text, lang)
    if not spoken:
        return None
    eng = _engine(lang)
    pause = pause_after(text)
    voice = f"{eng}:{settings.tts_ta_voice}:{settings.tts_ta_speed}:p{pause}:" if eng == "mac_say" else ""  # new voice/speed/pause → new file
    key = hashlib.sha1(f"{lang}:{voice}{spoken}".encode()).hexdigest()[:16]
    fname = name or f"tts_{lang}_{key}.wav"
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


def synth_sentences(text: str, lang: str) -> list[str]:
    out = []
    for s in split_sentences(text):
        try:
            f = synth(s, lang)
            if f:
                out.append(f)
        except Exception as e:  # never break the app because of voice
            log.warning("tts failed: %s", e)
    return out
