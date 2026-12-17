# Progress log

## Phase 0 — Machine & model checks (done)
- Mac: Apple M2 (arm64), 16 GB RAM. Free disk at start 22 GB. Ollama 0.40.21, Python 3.11, Node 25, ffmpeg present.
- Models all ran once (`python -m backend.scripts.check_models`):
  - gemma4:e4b (already installed, 9.4 GB): Tamil question answered correctly. Cold first answer 22.6 s (includes model loading); warm: first word in 0.1–0.5 s, 22–25 tokens/s, a 2-sentence Tamil answer in ~2.5 s. Under the 15 s limit → keeping e4b.
  - IndicConformer 600M (ONNX, CTC): transcribed our Tamil TTS clip almost exactly (இலைச் → எலை) in 1.9 s; load 14 s. Needed torch 2.8 (torch 2.16 removed `torch.jit.load`).
  - faster-whisper base: detected Tamil with p=1.00 in 1.9 s.
  - mms-tts-tam: 5 s of Tamil speech made in 1.1 s.
  - dinov2-small: 384-dim embedding in 1.4 s.
- Memory: Python process with ASR+TTS+Whisper+DINOv2 peaked at 1.4 GB; Gemma uses ~9.4 GB GPU memory. Together they push macOS into swap (swap rose to 5 GB) → models load lazily and unload after 5 min idle.
- Indic-Transcribe (recommended on the IndicConformer page) is gated with a custom licence form and would add GBs of disk → not downloaded; IndicConformer is good enough.
- Disk used by project so far: venv 1.0 GB + models 3.2 GB = ~4.2 GB. Free disk now 14 GB (the rest of the drop is macOS swap, which shrinks again later).

## Phase 1 — Skeleton & design system (done)
- React+Vite+TS+Tailwind PWA (frontend/) and FastAPI (backend/) skeleton; language screen, Tamil/English i18n (key-parity test), 4-tab bottom nav, red Disaster Claim pill, UI kit (BigButton, Card, ListenButton, MicButton, StepProgress, OfflineBanner, badges).
- Tested in the browser at 390 px: all 4 tabs navigable in Tamil and English. shadcn/ui CLI not used — equivalent small components written by hand to avoid extra downloads.

## Phase 2 — Data layer (done)
- All section-9 tables (SQLModel/SQLite) + `RefRow` read-only reference table; `import_all` validates types, required fields, allowed values and positive doses, then prints loaded/rejected/unverified per file (tested: 4 bad rows rejected, 1 good loaded).
- Empty header-only templates for every CSV in `data/`, `data/README.md`, and SAMPLE placeholders in `data/sample/*_sample.*` (all verified=no, used automatically until real files have rows). Sample mandi generator. `GET /data/status` drives the Sample/Unverified badges.
