# Tamil speech models compared (Round 3)

Test data: **30 real recorded Tamil sentences** from Google FLEURS (`ta_in`, test split, read speech by native speakers, news-style sentences) and **10 farming sentences** spoken by the app's own Tamil voice (MMS-TTS: a synthetic voice, so easier than real farmers).
Every clip went through the app's clean-up first: 16 kHz mono, loudness normalised, silence removed (silero-vad).
WER = word error rate, CER = character error rate (lower is better; punctuation removed). Tamil WER is harsh: one wrong letter or a split compound word (குருத்துப்பூச்சி / குருத்துப் பூச்சி) counts as a whole wrong word, so CER shows closeness better.
Speed = median seconds of work per 10 s of speech on this Mac (16 GB, with Gemma unloaded during the test; with Gemma loaded the Mac swaps and every model is slower).

| Model | FLEURS WER | FLEURS CER | Speed per 10 s (median) | Farm sentences WER | Farm CER | Farm, s per clip |
|---|---|---|---|---|---|---|
| A. IndicConformer 600M — RNNT decoding | 26.9 % | 13.1 % | 1.04 s | 22.6 % | 3.4 % | 0.31 s |
| A. IndicConformer 600M — CTC decoding (was the app default) | 29.2 % | 13.5 % | 1.22 s | 24.5 % | 3.6 % | 0.21 s |
| B. vasista22/whisper-tamil-medium (transformers, Apple GPU) | 30.3 % | 14.1 % | 24.49 s | 30.2 % | 6.2 % | 5.80 s |
| C. whisper-large-v3-turbo (MLX, language=ta) | 62.6 % | 20.0 % | 1.61 s | 56.6 % | 11.7 % | 1.35 s |

## Decision
- **Default: IndicConformer with RNNT decoding** (`ASR_TA_ENGINE=conformer`, `ASR_CONFORMER_DECODER=rnnt`): lowest errors on both sets and about 1 s per 10 s of speech (limit was 5 s).
- **Fallback: IndicConformer with CTC decoding** (`ASR_TA_FALLBACK=conformer_ctc`): the next best result, and it uses the same model already in memory, so it costs no extra RAM or disk. It runs if the main decoding fails or returns nothing.
- **Not kept:** B (Tamil Whisper medium) was not more accurate and took 10–50 s per clip here (far over 5 s). C (large-v3-turbo) is fast but makes about twice the errors on Tamil (it even writes Greek letters and digits for Tamil words). Both downloads (4.7 GB) were deleted afterwards.
- **English speech:** Whisper base with a short spelling hint of farm words (`paddy, urea, Thanjavur…`). 5 English sentences: base 33 % WER → base + hint 11 % (0.4 s); turbo 19 %, turbo + hint 14 % (1.3 s). Mixed Tamil + English speech goes to the Tamil model (the app language decides).

## Through the real app (browser → webm/opus → backend → input box)
Headless Chrome played each farm sentence as its microphone; the Ask screen recorded it with MediaRecorder and sent it like a phone would. Tamil, 10 sentences: **WER 22.6 %, CER 4.4 %**, 4/10 word-perfect; the text appeared in the input box 4–6 s after the farmer stopped (about 1.5 s speech model + about 2.5 s Gemma 'what did the farmer mean' clean-up). After the clean-up, 8 of the 10 sentences would be understood correctly. One example of a remaining error: தஞ்சாவூர்ல நெல் → "தன்சாவூர்ல தில்".

| Said | Shown in the input box |
|---|---|
| நெல்லில் குருத்துப்பூச்சிக்கு என்ன மருந்து அடிக்கணும் | நெல்லில் குருத்துப் பூச்சிக்கு என்ன மருந்து தெளிக்க வேண்டும் |
| இரண்டு ஏக்கர் நெல்லுக்கு எவ்வளவு யூரியா போடணும் | இரண்டு ஏக்கர் நென்னுக்கு எவ்வளவு யூரியா போடணும் |
| நெல் இலை மஞ்சளா மாறுது என்ன செய்யணும் | நெல் இலை மஞ்சளா மாறுது என்ன செய்யணும் |
| சம்பா நெல் எப்போது நடவு செய்யணும் | சம்பா நெல் எப்போது நடவு செய்யணும்? |
| புகையான் பூச்சியை மருந்து இல்லாமல் கட்டுப்படுத்துவது எப்படி | புகையான் பூச்சியை மருந்து இல்லாமல் கட்டுப்படுத்துவது எப்படி |
| இன்னைக்கு மருந்து தெளிக்கலாமா | இன்னைக்கு மருந்து தெளிக்கலாமா |
| தஞ்சாவூர்ல நெல் விலை என்ன | தன்சாவூர்ல தில் விலை என்ன |
| பயிர் காப்பீடு இழப்பீடு எப்படி வாங்குறது | பயிர் காப்பீடு இழப்பீடு எப்படி வாங்குவது |
| இலைச்சுருட்டுப் புழுவுக்கு ஒரு டேங்குக்கு எவ்வளவு மருந்து | இலை சுருட்டுப் புழுவுக்கு ஒரு டேங்குக்கு எவ்வளவு மருந்து |
| மழையால் என் வயல் முழுவதும் தண்ணீர் தேங்கி இருக்கு | மழையால் என் வயல் முழுவதும் தண்ணீர் தேங்கியிருக்கு |

## Bug found in the audio path
Every clip the backend receives is now saved with what ffprobe says about it (`data/uploads/voice_debug/`, last 30, `VOICE_DEBUG=1`). The browser sends webm/opus, 48 kHz, mono; the old code converted it correctly but had no volume normalisation, no silence trimming and accepted 0.3 s of anything. Also found and fixed:
- The mic button stopped on `pointerleave` and lost the recording when the first tap happened during the microphone permission prompt (release came before recording started). Now: tap to start / tap to stop, or hold and release; a live timer; stops itself at 30 s.
- The glossary 'fixed' English words into Tamil ("are" → ஏக்கர், "urea" → யூரியா). Now English speech and English questions skip the Tamil glossary.
- Clips with under 0.5 s of speech now get "I didn't hear you, please try again" instead of a wrong guess.

Re-run: `.venv/bin/python -m backend.scripts.compare_asr <engine>` and `.venv/bin/python -m backend.scripts.voice_ui_check tests/voice/farm ta` (raw results in `tests/voice/results/`).

FLEURS clips are not in git (26 MB): `tests/voice/fleurs/` holds the first 30 `.wav` files of `data/ta_in/audio/test.tar.gz` from https://huggingface.co/datasets/google/fleurs plus `test.tsv` (CC-BY 4.0).
