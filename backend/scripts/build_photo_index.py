"""Build the photo-matching index from verified Paddy Doctor photos.

Put images in data/paddy_doctor/<paddy_doctor_label>/*.jpg (folder names = paddy_doctor_label column in pests.csv,
e.g. normal, blast, brown_spot, bacterial_leaf_blight, hispa). At most 100 per folder are used.
Run:  .venv/bin/python -m backend.scripts.build_photo_index
"""
import sys
from pathlib import Path
import numpy as np
from backend.app.ai import vision

PER_CLASS = 100
BATCH = 16


def main():
    l2p = vision.label_to_pest()
    folders = [d for d in sorted(vision.REF_DIR.iterdir()) if d.is_dir()] if vision.REF_DIR.exists() else []
    if not folders:
        print(f"No reference photos in {vision.REF_DIR} — photo matching stays 'data not loaded'. See NEEDS_FROM_YOU.md.")
        return 1
    embs, labels, paths = [], [], []
    for d in folders:
        pest = l2p.get(d.name)
        if not pest:
            print(f"skip folder '{d.name}': no pests.csv row has paddy_doctor_label={d.name}")
            continue
        files = sorted(p for p in d.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))[:PER_CLASS]
        for i in range(0, len(files), BATCH):
            chunk = files[i:i + BATCH]
            embs.append(vision.embed([vision.open_image(f) for f in chunk]))
            labels += [pest] * len(chunk)
            paths += [str(f.relative_to(vision.REF_DIR)) for f in chunk]
        print(f"{d.name:24s} -> {pest:22s} {len(files)} photos")
    if not labels:
        print("No usable folders.")
        return 1
    vision.INDEX.parent.mkdir(parents=True, exist_ok=True)
    np.savez(vision.INDEX, emb=np.concatenate(embs).astype(np.float32), labels=np.array(labels), paths=np.array(paths))
    print(f"Saved {len(labels)} photos to {vision.INDEX}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
