"""Build the photo-matching index from the Paddy Doctor photos.

Images: data/paddy_doctor/<folder>/*.jpg. Folders map to pest_id via pests.csv paddy_doctor_label
(blast→blast, brown_spot→brown_spot, bacterial_leaf_blight→blb, dead_heart→stem_borer, normal→healthy).
Per folder, a fixed random 20 photos are held out for testing (data/test_sets/paddy_doctor_holdout.csv) and
up to 200 of the rest go into the index. Run:  .venv/bin/python -m backend.scripts.build_photo_index
"""
import csv, random, sys
import numpy as np
from backend.app.ai import vision

PER_CLASS = 200
HOLDOUT = 20
BATCH = 16
HOLDOUT_CSV = vision.ROOT / "data" / "test_sets" / "paddy_doctor_holdout.csv"


def split(files, seed=42):
    files = sorted(files)
    random.Random(seed).shuffle(files)
    return files[HOLDOUT:HOLDOUT + PER_CLASS], files[:HOLDOUT]


def main():
    l2p = vision.label_to_pest()
    folders = [d for d in sorted(vision.REF_DIR.iterdir()) if d.is_dir()] if vision.REF_DIR.exists() else []
    if not folders:
        print(f"No reference photos in {vision.REF_DIR} — photo matching stays 'data not loaded'. See NEEDS_FROM_YOU.md.")
        return 1
    embs, labels, paths, held = [], [], [], []
    for d in folders:
        pest = l2p.get(d.name)
        if not pest:
            print(f"skip folder '{d.name}': no pests.csv row has paddy_doctor_label={d.name}")
            continue
        use, hold = split([p for p in d.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png")])
        held += [(str(f.relative_to(vision.REF_DIR)), pest) for f in hold]
        for i in range(0, len(use), BATCH):
            chunk = use[i:i + BATCH]
            embs.append(vision.embed([vision.open_image(f) for f in chunk]))
            labels += [pest] * len(chunk)
            paths += [str(f.relative_to(vision.REF_DIR)) for f in chunk]
        print(f"{d.name:24s} -> {pest:12s} {len(use)} in index, {len(hold)} held out for testing", flush=True)
    if not labels:
        print("No usable folders.")
        return 1
    vision.INDEX.parent.mkdir(parents=True, exist_ok=True)
    np.savez(vision.INDEX, emb=np.concatenate(embs).astype(np.float32), labels=np.array(labels), paths=np.array(paths))
    HOLDOUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with HOLDOUT_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["image", "expected_label"])
        w.writerows(held)
    print(f"Saved {len(labels)} photos to {vision.INDEX}; {len(held)} test photos listed in {HOLDOUT_CSV}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
