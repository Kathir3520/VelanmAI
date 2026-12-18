"""Photo test: for each of your own test photos, is the diagnosis correct, unsure, or wrong?

Test set: data/test_sets/photos/*.jpg + labels.csv (image, expected_label = a pest_id, e.g. blast, brown_spot, healthy).
"Unsure" is a safe outcome (the app says so and sends the farmer to the officer); "wrong" is the one to keep near zero.
Run:  .venv/bin/python -m backend.scripts.eval_photos             (your own photos)
      .venv/bin/python -m backend.scripts.eval_photos --holdout   (the 100 Paddy Doctor photos kept out of the index)
"""
import csv, sys, time
from pathlib import Path
from backend.app.ai import vision

DIR = Path(__file__).resolve().parents[2] / "data" / "test_sets" / "photos"


def main():
    base, labels = DIR, DIR / "labels.csv"
    if "--holdout" in sys.argv:
        base, labels = vision.REF_DIR, DIR.parent / "paddy_doctor_holdout.csv"
    rows = [r for r in csv.DictReader(open(labels, encoding="utf-8")) if (base / r["image"]).exists()] if labels.exists() else []
    st = vision.index_status()
    print(f"Reference photo index: {'loaded, ' + str(st['images']) + ' photos, classes ' + ', '.join(st['classes']) if st['loaded'] else 'NOT LOADED (data not loaded)'}")
    if not rows:
        print("No test photos yet in data/test_sets/photos (see NEEDS_FROM_YOU.md). Nothing to score.")
        return 1
    counts = {"correct": 0, "unsure": 0, "wrong": 0, "retake": 0}
    for r in rows:
        t = time.time()
        d = vision.diagnose(base / r["image"])
        if d.get("retake"):
            out = "retake"
        elif not d.get("final"):
            out = "unsure"
        else:
            out = "correct" if d["final"] == r["expected_label"] else "wrong"
        counts[out] += 1
        print(f"{out:8s} {r['image']:30s} want {r['expected_label']:22s} got {d.get('final') or '-':22s} "
              f"(match {d.get('retrieval') and d['retrieval'][0]['pest_id']}, sim {d.get('top_sim')}, vision {d.get('verifier')}) {time.time()-t:.1f}s",
              flush=True)
    n = len(rows)
    print(f"\n{n} photos: correct {counts['correct']} | unsure {counts['unsure']} | wrong {counts['wrong']} | retake asked {counts['retake']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
