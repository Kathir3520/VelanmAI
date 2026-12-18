"""Audio clean-up before speech recognition (Round 3).

browser webm/opus (or any file) → ffmpeg: 16 kHz mono WAV + loudness normalised (loudnorm)
→ silero-vad keeps only the speech parts (silence at start/end and long pauses removed)
→ less than 0.5 s of speech = "I didn't hear you".
"""
import json, logging, os, subprocess, tempfile, time
from pathlib import Path
import numpy as np
import soundfile as sf
from ..config import settings
from .lazy import Lazy

log = logging.getLogger("audio")
SR = 16000
MAX_SECONDS = 30
MIN_SPEECH = 0.5


class AudioError(Exception):
    def __init__(self, code, msg=""):
        super().__init__(msg or code)
        self.code = code  # too_short | unreadable | too_long


def _load_vad():
    from silero_vad import load_silero_vad
    return load_silero_vad()  # small model shipped inside the pip package (no download)


VAD = Lazy("vad", _load_vad)


def probe(path: str) -> dict:
    """Duration, sample rate, channels, codec and volume of the file exactly as received."""
    info = {}
    try:
        p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,sample_rate,channels:format=duration,format_name",
                            "-of", "json", path], capture_output=True, text=True, timeout=15)
        j = json.loads(p.stdout or "{}")
        s = (j.get("streams") or [{}])[0]
        info = {"codec": s.get("codec_name"), "sample_rate": int(s.get("sample_rate") or 0), "channels": s.get("channels"),
                "container": (j.get("format") or {}).get("format_name"), "duration_s": float((j.get("format") or {}).get("duration") or 0)}
        v = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True, timeout=20)
        for line in v.stderr.splitlines():
            if "mean_volume" in line:
                info["mean_db"] = float(line.split(":")[1].split()[0])
            if "max_volume" in line:
                info["max_db"] = float(line.split(":")[1].split()[0])
    except Exception as e:
        info["probe_error"] = str(e)[:100]
    return info


def decode(path: str, normalise=True) -> np.ndarray:
    with tempfile.TemporaryDirectory() as d:
        dst = os.path.join(d, "out.wav")
        af = ["-af", "loudnorm=I=-20:TP=-2:LRA=11"] if normalise else []
        p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, *af, "-ac", "1", "-ar", str(SR), "-t", str(MAX_SECONDS + 1), dst],
                           capture_output=True, timeout=30)
        if p.returncode != 0:
            raise AudioError("unreadable", p.stderr.decode(errors="ignore")[:200])
        wav, sr = sf.read(dst, dtype="float32")
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    return wav


def speech_only(wav: np.ndarray) -> tuple[np.ndarray, float]:
    """Keep the speech parts (with 0.2 s padding). Returns (speech audio, seconds of speech)."""
    import torch
    from silero_vad import get_speech_timestamps
    ts = get_speech_timestamps(torch.from_numpy(wav), VAD.get(), sampling_rate=SR, min_silence_duration_ms=400, speech_pad_ms=200)
    if not ts:
        return wav[:0], 0.0
    parts = [wav[t["start"]:t["end"]] for t in ts]
    gap = np.zeros(int(0.15 * SR), dtype=np.float32)
    out = np.concatenate([x for p in parts for x in (p, gap)][:-1])
    return out, sum(len(p) for p in parts) / SR


def prepare(data: bytes, debug_name: str | None = None) -> tuple[np.ndarray, dict]:
    """Bytes from the browser → clean 16 kHz mono speech. Saves the received file for checking when VOICE_DEBUG=1."""
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "in")
        Path(src).write_bytes(data)
        info = probe(src)
        info["bytes"] = len(data)
        if debug_name and settings.voice_debug:
            save_debug(data, info, debug_name)
        wav = decode(src)
    info["decoded_s"] = round(len(wav) / SR, 2)
    if len(wav) / SR > MAX_SECONDS + 0.5:
        raise AudioError("too_long")
    speech, secs = speech_only(wav)
    info["speech_s"] = round(secs, 2)
    if secs < MIN_SPEECH:
        raise AudioError("too_short")
    return speech, info


DEBUG_DIR = settings.data_dir / "uploads" / "voice_debug"


def save_debug(data: bytes, info: dict, name: str):
    """Keep the last 30 received clips + what ffprobe says about them (for finding audio bugs)."""
    try:
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)
        stem = time.strftime("%Y%m%d-%H%M%S") + f"-{name}"
        (DEBUG_DIR / f"{stem}.webm").write_bytes(data)
        (DEBUG_DIR / f"{stem}.json").write_text(json.dumps(info))
        files = sorted(DEBUG_DIR.glob("*.webm"))
        for f in files[:-30]:
            f.unlink(missing_ok=True); f.with_suffix(".json").unlink(missing_ok=True)
    except Exception as e:
        log.warning("voice debug save: %s", e)


def debug_note(name: str, **kw):
    """Add the transcript etc. to the saved clip's note."""
    if not settings.voice_debug:
        return
    try:
        f = sorted(DEBUG_DIR.glob(f"*-{name}.json"))[-1]
        j = json.loads(f.read_text()); j.update(kw); f.write_text(json.dumps(j, ensure_ascii=False))
    except Exception:
        pass
