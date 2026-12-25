"""First-time setup: download the open-source speech, voice and photo models (about 3 GB) from Hugging Face.

    .venv/bin/python -m backend.scripts.download_models

Model names come from .env (see .env.example). Gemma is not downloaded here: run `ollama pull gemma4:e4b`.
The plant-disease models and reference photos have their own script: backend.scripts.setup_disease_models.
IndicConformer is a gated model: accept its terms on huggingface.co once and run `hf auth login` first.
"""
import os
import sys

os.environ["HF_HUB_OFFLINE"] = "0"   # the app itself runs offline; this one script is allowed to download

from dotenv import load_dotenv
from huggingface_hub import snapshot_download

load_dotenv()

MODELS = [
    ("Tamil speech to text (IndicConformer)", os.getenv("ASR_TA_MODEL", "ai4bharat/indic-conformer-600m-multilingual")),
    ("English speech + language detection (faster-whisper)", "Systran/faster-whisper-" + os.getenv("WHISPER_MODEL", "base")),
    ("Tamil voice (MMS-TTS)", os.getenv("TTS_TA_MODEL", "facebook/mms-tts-tam")),
    ("English voice (MMS-TTS)", os.getenv("TTS_EN_MODEL", "facebook/mms-tts-eng")),
    ("Photo matching (DINOv2-small)", os.getenv("VISION_EMBED_MODEL", "facebook/dinov2-small")),
]


def main() -> int:
    failed = []
    for label, repo in MODELS:
        print(f"- {label}: {repo} ...", flush=True)
        try:
            path = snapshot_download(repo)
            print(f"  ok  {path}")
        except Exception as e:  # gated model without login, no internet, etc.
            print(f"  FAILED: {e}")
            failed.append(repo)
    if failed:
        print("\nNot downloaded:", ", ".join(failed))
        print("For ai4bharat models: open the model page on huggingface.co, accept the terms, run `hf auth login`, then run this again.")
        return 1
    print("\nAll models are on this computer. Next: ollama pull " + os.getenv("LLM_MODEL", "gemma4:e4b"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
