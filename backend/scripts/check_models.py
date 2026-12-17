"""Phase 0: run every model once and report speed + memory.
Run: .venv/bin/python -m backend.scripts.check_models
"""
import json, os, time, resource, sys
import httpx

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "data", "phase0_check")
os.makedirs(OUT, exist_ok=True)

def rss_mb():
    # macOS reports bytes
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6

def gemma():
    q = "நெல் பயிரில் இலைச் சுருட்டுப் புழு என்றால் என்ன? மூன்று சிறிய வாக்கியங்களில் சொல்லுங்கள்."
    t = time.time()
    r = httpx.post("http://localhost:11434/api/chat", json={"model": os.getenv("LLM_MODEL", "gemma4:e4b"),
        "messages": [{"role": "user", "content": q}], "stream": False, "think": False,
        "options": {"num_ctx": 8192, "temperature": 0.2}, "keep_alive": "10m"}, timeout=180)
    d = r.json()
    total = time.time() - t
    ev = d.get("eval_count", 0); evd = d.get("eval_duration", 1) / 1e9
    print(f"[gemma] {total:.1f}s total, {ev/evd:.1f} tokens/s\n  Q: {q}\n  A: {d['message']['content'][:400]}")
    return total

def tts():
    import torch, soundfile as sf
    from transformers import VitsModel, AutoTokenizer
    t = time.time()
    tok = AutoTokenizer.from_pretrained("facebook/mms-tts-tam"); m = VitsModel.from_pretrained("facebook/mms-tts-tam")
    load = time.time() - t
    text = "இலைச் சுருட்டுப் புழு தாக்குதல் இருக்கிறதா என்று வயலைப் பாருங்கள்"
    t = time.time()
    with torch.no_grad():
        wav = m(**tok(text, return_tensors="pt")).waveform[0].numpy()
    path = os.path.join(OUT, "tts_ta.wav"); sf.write(path, wav, m.config.sampling_rate)
    print(f"[mms-tts-tam] load {load:.1f}s, speak {time.time()-t:.2f}s for {len(wav)/m.config.sampling_rate:.1f}s audio -> {path}")
    return path, text

def asr(path, ref):
    import torch, torchaudio
    from transformers import AutoModel
    t = time.time()
    m = AutoModel.from_pretrained("ai4bharat/indic-conformer-600m-multilingual", trust_remote_code=True)
    load = time.time() - t
    wav, sr = torchaudio.load(path); wav = torch.mean(wav, 0, keepdim=True)
    if sr != 16000: wav = torchaudio.transforms.Resample(sr, 16000)(wav)
    t = time.time(); out = m(wav, "ta", "ctc")
    print(f"[indic-conformer] load {load:.1f}s, transcribe {time.time()-t:.2f}s\n  expected: {ref}\n  heard:    {out}")

def whisper(path):
    from faster_whisper import WhisperModel
    t = time.time(); m = WhisperModel("base", device="cpu", compute_type="int8")
    segs, info = m.transcribe(path, beam_size=1)
    list(segs)
    print(f"[faster-whisper base] {time.time()-t:.1f}s, detected lang={info.language} p={info.language_probability:.2f}")

def dino():
    import torch, numpy as np
    from PIL import Image
    from transformers import AutoImageProcessor, AutoModel
    t = time.time()
    p = AutoImageProcessor.from_pretrained("facebook/dinov2-small"); m = AutoModel.from_pretrained("facebook/dinov2-small")
    img = Image.fromarray((np.random.rand(224, 224, 3) * 255).astype("uint8"))
    with torch.no_grad():
        e = m(**p(images=img, return_tensors="pt")).pooler_output
    print(f"[dinov2-small] {time.time()-t:.1f}s, embedding size {tuple(e.shape)}")

if __name__ == "__main__":
    which = sys.argv[1:] or ["gemma", "tts", "asr", "whisper", "dino"]
    path, text = os.path.join(OUT, "tts_ta.wav"), ""
    if "gemma" in which: gemma()
    if "tts" in which: path, text = tts()
    if "asr" in which: asr(path, text)
    if "whisper" in which: whisper(path)
    if "dino" in which: dino()
    print(f"[python process peak memory] {rss_mb():.0f} MB")
