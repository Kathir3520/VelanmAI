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


def synth(text: str, lang: str, name: str | None = None) -> str | None:
    """Speak one piece of text; returns file name inside data/audio (or None if nothing speakable)."""
    lang = "ta" if lang == "ta" else "en"
    spoken = for_tts(text, lang)
    if not spoken:
        return None
    key = hashlib.sha1(f"{lang}:{spoken}".encode()).hexdigest()[:16]
    fname = name or f"tts_{lang}_{key}.wav"
    path = settings.audio_dir / fname
    if path.exists():
        return fname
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
