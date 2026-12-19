"""Build the DINOv2 photo index for disease diagnosis from data/disease/refs (made by setup_disease_models).
Test photos (data/disease/test_sets/*.csv) are left out. Rice keeps its own index (data/indexes/photos.npz, Paddy Doctor).
    .venv/bin/python -m backend.scripts.build_disease_index
"""
import csv
import numpy as np
from backend.app.ai import disease, vision

BATCH = 16


def main():
    held = set()
    for f in disease.TESTS.glob("*_test.csv"):
        with open(f, encoding="utf-8") as fh:
            held |= {r["image"] for r in csv.DictReader(fh)}
    files = sorted(p for p in disease.REFS.rglob("*.jpg") if str(p.relative_to(disease.REFS)) not in held)
    if not files:
        print("No reference photos — run backend.scripts.setup_disease_models first.")
        return 1
    embs, labels, paths = [], [], []
    for i in range(0, len(files), BATCH):
        chunk = files[i:i + BATCH]
        embs.append(vision.embed([vision.open_image(f) for f in chunk]))
        labels += [f.parent.name for f in chunk]
        paths += [str(f.relative_to(disease.REFS)) for f in chunk]
        if i % (BATCH * 20) == 0:
            print(f"  {i + len(chunk)}/{len(files)}")
    disease.INDEX.parent.mkdir(parents=True, exist_ok=True)
    np.savez(disease.INDEX, emb=np.concatenate(embs).astype(np.float32), labels=np.array(labels), paths=np.array(paths))
    print(f"index: {len(labels)} photos, {len(set(labels))} labels → {disease.INDEX} ({len(held)} test photos left out)")


if __name__ == "__main__":
    raise SystemExit(main())
