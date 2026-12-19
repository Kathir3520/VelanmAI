"""All settings come from .env (see .env.example). Model names are never hardcoded elsewhere."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
os.environ.setdefault("HF_HUB_OFFLINE", "1")  # models are already downloaded; never hang on the network

def _get(k, d=None):
    return os.getenv(k, d)

class Settings:
    ollama_url = _get("OLLAMA_URL", "http://localhost:11434")
    llm_model = _get("LLM_MODEL", "gemma4:e4b")
    hf_token = _get("HF_TOKEN") or None
    tts_ta_model = _get("TTS_TA_MODEL", "facebook/mms-tts-tam")
    tts_en_model = _get("TTS_EN_MODEL", "facebook/mms-tts-eng")
    # Round 4: Tamil voice engine. mms = TTS_TA_MODEL above (open-source); mac_say = the Mac's built-in Tamil voice (free, offline)
    tts_ta_engine = _get("TTS_TA_ENGINE", "mms")
    tts_ta_voice = _get("TTS_TA_VOICE", "Vani")
    tts_ta_speed = float(_get("TTS_TA_SPEED", "0.85"))  # 1.0 = normal; 0.85 = 15 % slower (pitch unchanged)
    # VelanmAI voice: neural voices (edge = Microsoft Edge "Read aloud" neural voices, free, no key, needs internet).
    # When it fails (no internet), the voice falls back to TTS_TA_ENGINE above (Tamil) / MMS (English).
    tts_neural = _get("TTS_NEURAL", "edge")                    # edge | off
    tts_ta_neural_voice = _get("TTS_TA_NEURAL_VOICE", "ta-IN-PallaviNeural")
    tts_en_neural_voice = _get("TTS_EN_NEURAL_VOICE", "en-IN-NeerjaNeural")
    tts_neural_rate = _get("TTS_NEURAL_RATE", "-8%")         # a little slower than normal for farmers
    asr_ta_model = _get("ASR_TA_MODEL", "ai4bharat/indic-conformer-600m-multilingual")
    whisper_model = _get("WHISPER_MODEL", "base")
    # Round 3 speech: which engine reads Tamil / English speech (names of engines in ai/stt.py; models from the lines above/below)
    asr_ta_engine = _get("ASR_TA_ENGINE", "conformer")        # conformer | whisper_ta | mlx_whisper
    asr_conformer_decoder = _get("ASR_CONFORMER_DECODER", "ctc")  # ctc | rnnt
    asr_ta_fallback = _get("ASR_TA_FALLBACK", "")             # used if the main Tamil engine fails
    asr_en_engine = _get("ASR_EN_ENGINE", "faster_whisper")   # faster_whisper (WHISPER_MODEL) | mlx_whisper
    asr_whisper_ta_model = _get("ASR_WHISPER_TA_MODEL", "vasista22/whisper-tamil-medium")
    asr_mlx_model = _get("ASR_MLX_MODEL", "mlx-community/whisper-large-v3-turbo")
    voice_debug = _get("VOICE_DEBUG", "1") == "1"             # keep the last 30 received clips in data/uploads/voice_debug
    vision_embed_model = _get("VISION_EMBED_MODEL", "facebook/dinov2-small")
    min_free_disk_gb = float(_get("MIN_FREE_DISK_GB", "8"))
    db_path = str((ROOT / _get("DB_PATH", "./data/app.db")).resolve())
    demo_mode = _get("DEMO_MODE", "true").lower() == "true"
    transport_rs_per_km = float(_get("TRANSPORT_RS_PER_KM", "10"))
    frontend_origin = _get("FRONTEND_ORIGIN", "http://localhost:5173")
    data_dir = ROOT / "data"
    audio_dir = ROOT / "data" / "audio"
    upload_dir = ROOT / "data" / "uploads"
    # timeouts (seconds)
    llm_timeout = 60
    asr_timeout = 30
    tts_timeout = 20
    weather_timeout = 10
    model_idle_unload_s = 300
    # Kept in memory all the time (no cold start): Ollama keep_alive (-1 = forever) and local models never unloaded when idle
    llm_keep_alive = _get("LLM_KEEP_ALIVE", "-1")
    keep_loaded = {x.strip() for x in _get("KEEP_LOADED", "whisper,indic-conformer,tts-ta").split(",") if x.strip()}
    warmup_on_start = _get("WARMUP_ON_START", "true").lower() == "true"

settings = Settings()
for d in (settings.audio_dir, settings.upload_dir):
    d.mkdir(parents=True, exist_ok=True)
