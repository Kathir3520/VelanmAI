"""Speech -> text (Round 3).

audio.prepare(): browser clip → 16 kHz mono WAV, loudness normalised, silence removed (silero-vad), < 0.5 s speech rejected.
Language = the app language (Tamil app → Tamil engine, also for mixed Tamil + English words; English app → English engine).
Engines (chosen in .env, see MODEL_COMPARE.md):
  conformer    ai4bharat IndicConformer (CTC)
  whisper_ta   vasista22/whisper-tamil-medium (transformers, Apple GPU / MPS)
  mlx_whisper  mlx-community/whisper-large-v3-turbo (MLX, Apple GPU)
  faster_whisper  WHISPER_MODEL (CPU, English)
"""
import logging, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from ..config import settings
from .lazy import Lazy
from .audio import AudioError, prepare  # noqa: F401  (AudioError is used by the router)

log = logging.getLogger("stt")
_pool = ThreadPoolExecutor(max_workers=1)
LAST_USED = {"t": 0.0}


def _load_whisper():
    from faster_whisper import WhisperModel
    return WhisperModel(settings.whisper_model, device="cpu", compute_type="int8")


def _load_conformer():
    from transformers import AutoModel
    return AutoModel.from_pretrained(settings.asr_ta_model, trust_remote_code=True)


def _load_whisper_ta():
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    proc = WhisperProcessor.from_pretrained(settings.asr_whisper_ta_model)
    model = WhisperForConditionalGeneration.from_pretrained(settings.asr_whisper_ta_model, dtype=torch.float16 if dev == "mps" else torch.float32).to(dev)
    model.eval()
    # this fine-tuned model ships an old generation config: add the language / task token ids from its own tokenizer
    tok, gc = proc.tokenizer, model.generation_config
    gc.lang_to_id = {f"<|{l}|>": tok.convert_tokens_to_ids(f"<|{l}|>") for l in ("ta", "en")}
    gc.task_to_id = {k: tok.convert_tokens_to_ids(f"<|{k}|>") for k in ("transcribe", "translate")}
    gc.no_timestamps_token_id = tok.convert_tokens_to_ids("<|notimestamps|>")
    gc.is_multilingual, gc.forced_decoder_ids = True, None
    model.config.forced_decoder_ids = None
    return proc, model, dev


def _load_mlx():
    import mlx_whisper  # weights load on first call and stay cached inside mlx_whisper
    return mlx_whisper


WHISPER = Lazy("whisper", _load_whisper)
CONFORMER = Lazy("indic-conformer", _load_conformer)
WHISPER_TA = Lazy("whisper-ta", _load_whisper_ta)
MLX = Lazy("mlx-whisper", _load_mlx)


# ---------------------------------------------------------------- engines: wav (16 kHz float32) → text
def run_conformer(wav, lang="ta", decoder=None):
    import torch
    text = CONFORMER.get()(torch.from_numpy(wav).unsqueeze(0), lang, decoder or settings.asr_conformer_decoder)
    return (text[0] if isinstance(text, (list, tuple)) else text) or ""


def run_whisper_ta(wav, lang="ta"):
    import torch
    proc, model, dev = WHISPER_TA.get()
    feats = proc(wav, sampling_rate=16000, return_tensors="pt").input_features.to(dev, dtype=model.dtype)
    with torch.no_grad():
        ids = model.generate(feats, language="ta", task="transcribe", max_new_tokens=200, num_beams=1)
    row = [i for i in ids[0].tolist() if 0 <= i < len(proc.tokenizer)]  # drop padding ids (-100) some outputs carry
    return proc.decode(row, skip_special_tokens=True)


def run_mlx(wav, lang="ta"):
    m = MLX.get()
    r = m.transcribe(wav, path_or_hf_repo=settings.asr_mlx_model, language=lang, task="transcribe",
                     condition_on_previous_text=False, temperature=0.0, verbose=None)
    return r.get("text") or ""


# Spelling hint for English speech (words farmers say; not facts). With it Whisper base writes "paddy", not "patty":
# 5 test sentences: 33 % → 11 % word errors (tests/voice/MODEL_COMPARE.md).
EN_HINT = "Farmer question about paddy, urea, DAP, pesticide, spray, acres, samba, kuruvai, Thanjavur, Tamil Nadu, leaf folder, stem borer."


def run_faster_whisper(wav, lang="en"):
    segs, _ = WHISPER.get().transcribe(wav, beam_size=1, language=lang, initial_prompt=EN_HINT if lang == "en" else None)
    return " ".join(s.text.strip() for s in segs)


ENGINES = {"conformer": run_conformer, "conformer_ctc": lambda w, l="ta": run_conformer(w, l, "ctc"),
           "conformer_rnnt": lambda w, l="ta": run_conformer(w, l, "rnnt"), "whisper_ta": run_whisper_ta, "mlx_whisper": run_mlx, "faster_whisper": run_faster_whisper}


def run(engine: str, wav: np.ndarray, lang: str) -> str:
    return (ENGINES[engine](wav, lang) or "").strip()


def _transcribe(wav: np.ndarray, lang: str):
    t = time.time()
    if lang == "en":
        engine, fb = settings.asr_en_engine, "faster_whisper"
    else:
        engine, fb = settings.asr_ta_engine, settings.asr_ta_fallback
    try:
        text = run(engine, wav, lang)
    except Exception as e:
        log.warning("stt %s failed: %s", engine, e)
        text, engine = "", engine + " (failed)"
    if not text and fb and fb in ENGINES:
        engine = fb
        text = run(fb, wav, lang)
    return {"lang": lang, "text": text, "engine": engine, "seconds": round(time.time() - t, 2)}


def transcribe(data: bytes, lang_hint: str = "ta", debug_name: str | None = None):
    LAST_USED["t"] = time.time()
    wav, info = prepare(data, debug_name)
    lang = lang_hint if lang_hint in ("ta", "en") else "ta"
    out = _pool.submit(_transcribe, wav, lang).result(timeout=settings.asr_timeout)
    out["audio"] = info
    return out


def warm():
    """Load the chosen engines once (called at start-up)."""
    silent = np.zeros(16000, dtype=np.float32)
    for eng, lang in ((settings.asr_ta_engine, "ta"), (settings.asr_en_engine, "en")):
        try:
            run(eng, silent, lang)
        except Exception as e:
            log.warning("warm %s: %s", eng, e)
