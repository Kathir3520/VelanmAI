"""Voice test: speech-to-text accuracy + did we understand the question type?

Real test set: data/test_sets/voice/labels.csv (audio,expected_text,expected_intent,region) + the audio files.
If it is empty, we make SYNTHETIC clips with our own Tamil/English TTS. Synthetic clips are clean robot speech,
so the score is an upper bound — real farmers' voice notes are needed for a true number (see NEEDS_FROM_YOU.md).

Run:  .venv/bin/python -m backend.scripts.eval_voice
"""
import csv, sys, time
from pathlib import Path
from rapidfuzz.distance import Levenshtein
from backend.app.ai import stt, tts, glossary, interpreter
from backend.app.config import settings

ROOT = Path(__file__).resolve().parents[2]
VOICE = ROOT / "data" / "test_sets" / "voice"

SYNTHETIC = [  # (text, expected type, lang)
    ("நெல்லுக்கு சுருட்டுப்புழு மருந்து எவ்வளவு அடிக்கணும்", "dose", "ta"),
    ("இன்னைக்கு மருந்து அடிக்கலாமா", "when_to_spray", "ta"),
    ("நெல் விலை இன்னைக்கு என்ன", "price", "ta"),
    ("நெல்லுக்கு யூரியா எப்போ போடணும்", "fertiliser", "ta"),
    ("நெல் இலை பழுப்பா மாறுது என்ன பண்றது", "disease", "ta"),
    ("How much medicine for leaf folder in two acres", "dose", "en"),
    ("When can I spray today", "when_to_spray", "en"),
    ("What is the paddy price today", "price", "en"),
]


def cer(ref, hyp):
    ref, hyp = ref.replace(" ", ""), hyp.replace(" ", "")
    return Levenshtein.distance(ref, hyp) / max(1, len(ref))


def load_real():
    rows = list(csv.DictReader(open(VOICE / "labels.csv", encoding="utf-8")))
    return [(VOICE / r["audio"], r["expected_text"], r["expected_intent"], r.get("region", "")) for r in rows if (VOICE / r["audio"]).exists()]


def main():
    real = load_real()
    synthetic = not real
    items = []
    if synthetic:
        print("No real voice notes yet -> using SYNTHETIC TTS clips (upper bound, not a real-world score).\n")
        for text, typ, lang in SYNTHETIC:
            f = tts.synth(text, lang)
            items.append((settings.audio_dir / f, text, typ, f"synthetic-{lang}"))
    else:
        items = real
    n = ok_type = 0
    cers = []
    for path, ref, typ, region in items:
        t = time.time()
        r = stt.transcribe(Path(path).read_bytes(), "ta")
        fixed, _ = glossary.correct(r["text"])
        it = interpreter.interpret(fixed)
        c = cer(ref, r["text"])
        cers.append(c)
        good = it["type"] == typ
        n += 1; ok_type += good
        print(f"{'✓' if good else '✗'} [{region}] {time.time()-t:4.1f}s CER {c:.2f}  heard: {r['text']}  -> {it['type']} (want {typ})")
    print(f"\n{'SYNTHETIC' if synthetic else 'REAL'} set: {n} clips | mean character error {sum(cers)/max(1,n):.2f} | question type correct {ok_type}/{n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
