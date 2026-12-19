"""One-time setup for plant disease diagnosis in Ask (run once; the app never downloads anything at start-up).

    .venv/bin/python -m backend.scripts.setup_disease_models          # download + prepare (skips what is already there)
    .venv/bin/python -m backend.scripts.setup_disease_models --check  # only verify

What it gets (all free, licences checked 19 Dec 2026):
  Models (Hugging Face, saved under data/disease/models/<name>/):
    - rodynaemad/plant-disease-dinov2-small  DINOv2-small fine-tuned on PlantVillage, 38 classes        CC BY-SA 4.0
    - wambugu71/crop_leaf_diseases_vit       ViT-tiny: rice, maize, potato, wheat diseases + "Invalid"  MIT / Apache-2.0
  Datasets (Hugging Face parquet → resized JPEGs under data/disease/refs/<label>/, parquet deleted after use):
    - geraldmc/plantdoc-full (PlantDoc, Singh et al. 2020; real field photos; upstream train/test split)   CC BY 4.0
    - Project-AgML/banana_leaf_disease_classification (Genet et al. 2024; Mendeley 10.17632/rjykr62kdh.1)    CC BY 4.0
    - Project-AgML/cotton_leaf_disease_classification_bangladesh_2 (raw config)                             CC BY 4.0
  Rice photos come from data/paddy_doctor (already on this Mac).
Only crops the app has verified knowledge for are kept (see data/disease/labels.csv); other PlantDoc hosts are skipped.
A fixed held-out test set per class is written to data/disease/test_sets/*.csv (never used as reference photos).
"""
import argparse, csv, hashlib, io, json, os, random, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "data" / "disease"
MODELS = BASE / "models"
REFS = BASE / "refs"
TESTS = BASE / "test_sets"
TMP = BASE / "_download"
MANIFEST = BASE / "manifest.json"
SIDE = 512                       # reference photos are stored at most 512 px (enough for DINOv2, small on disk)
MIN_FREE_GB = 8.0

MODEL_REPOS = {
    "plantvillage_dinov2": ("rodynaemad/plant-disease-dinov2-small", ["config.json", "model.safetensors", "preprocessor_config.json"]),
    "crop_vit": ("wambugu71/crop_leaf_diseases_vit", ["config.json", "model.safetensors", "preprocessor_config.json"]),
}
DATASETS = {
    "plantdoc": ("geraldmc/plantdoc-full", "data/"),
    "banana": ("Project-AgML/banana_leaf_disease_classification", "data/"),
    "cotton": ("Project-AgML/cotton_leaf_disease_classification_bangladesh_2", "raw/"),
}
HOLDOUT = {"plantdoc": None, "banana": 20, "cotton": 20}   # PlantDoc ships its own test split


def free_gb():
    st = os.statvfs(str(ROOT))
    return st.f_bavail * st.f_frsize / 1e9


def need_disk(gb):
    if free_gb() - gb < MIN_FREE_GB:
        sys.exit(f"Not enough free disk: {free_gb():.1f} GB free, need {gb:.1f} GB and must keep {MIN_FREE_GB} GB.")


def labels():
    """data/disease/labels.csv: one row per class the app can name (label_id, crop, source class names …)."""
    with open(BASE / "labels.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def source_map(column):
    out = {}
    for r in labels():
        for name in (r.get(column) or "").split("|"):
            if name.strip():
                out[name.strip()] = r["label_id"]
    return out


def hf():
    os.environ["HF_HUB_OFFLINE"] = "0"   # the app runs offline; this script is the one place that may download
    import huggingface_hub
    return huggingface_hub


# ---------------------------------------------------------------- models
def get_models(manifest):
    h = hf()
    for name, (repo, files) in MODEL_REPOS.items():
        dst = MODELS / name
        if all((dst / f).exists() for f in files):
            print(f"model {name}: already here")
            continue
        need_disk(0.3)
        print(f"model {name}: downloading {repo}")
        h.snapshot_download(repo_id=repo, allow_patterns=files, local_dir=str(dst))
        manifest.setdefault("models", {})[name] = {"repo": repo, "files": {f: sha256(dst / f) for f in files}}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ---------------------------------------------------------------- datasets → resized reference photos
def save_jpg(img_bytes, dst):
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(img_bytes))).convert("RGB")
    im.thumbnail((SIDE, SIDE))
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, "JPEG", quality=85)


def get_dataset(key, manifest):
    done = manifest.setdefault("datasets", {})
    if done.get(key, {}).get("images"):
        print(f"dataset {key}: already prepared ({done[key]['images']} photos)")
        return
    import pyarrow.parquet as pq
    h = hf()
    repo, prefix = DATASETS[key]
    files = [f for f in h.list_repo_files(repo, repo_type="dataset") if f.startswith(prefix) and f.endswith(".parquet")]
    size = sum(i.size or 0 for i in h.HfApi().get_paths_info(repo, files, repo_type="dataset")) / 1e9
    need_disk(size + 0.3)
    print(f"dataset {key}: downloading {len(files)} file(s), {size:.2f} GB from {repo}")
    tmp = TMP / key
    paths = [h.hf_hub_download(repo, f, repo_type="dataset", local_dir=str(tmp)) for f in files]
    m = source_map(f"{key}_class")
    rows, kept = [], {}
    for p in paths:
        t = pq.read_table(p)
        names = None
        if key != "plantdoc":   # class index → name from the dataset card's ClassLabel
            meta = json.loads(t.schema.metadata[b"huggingface"]) if t.schema.metadata and b"huggingface" in t.schema.metadata else {}
            names = (meta.get("info", {}).get("features", {}).get("label", {}) or {}).get("names")
        for rec in t.to_pylist():
            if key == "plantdoc":
                cls, split = rec["class_label"], rec["split"]
            else:
                cls, split = names[rec["label"]] if names else str(rec["label"]), None
            lab = m.get(cls)
            if not lab:
                continue
            kept[lab] = kept.get(lab, 0) + 1
            rows.append((lab, split, rec["image"]["bytes"]))
    random.Random(42).shuffle(rows)
    test_rows, n_ref, per = [], 0, {}
    for lab, split, data in rows:
        i = per[lab] = per.get(lab, 0) + 1
        hold = split == "test" if HOLDOUT[key] is None else i <= HOLDOUT[key]
        rel = Path(key) / lab / f"{key}_{lab}_{i:04d}.jpg"
        try:
            save_jpg(data, REFS / rel)
        except Exception as e:
            print("  skip unreadable photo:", e)
            continue
        if hold:
            test_rows.append((str(rel), lab))
        else:
            n_ref += 1
    TESTS.mkdir(parents=True, exist_ok=True)
    with open(TESTS / f"{key}_test.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["image", "expected_label"]); w.writerows(test_rows)
    shutil.rmtree(tmp, ignore_errors=True)     # parquet no longer needed
    done[key] = {"repo": repo, "images": n_ref + len(test_rows), "reference": n_ref, "test": len(test_rows), "per_label": kept}
    print(f"dataset {key}: {n_ref} reference + {len(test_rows)} test photos kept; per label {kept}")


# ---------------------------------------------------------------- verify
def check(manifest):
    ok = True
    for name, (repo, files) in MODEL_REPOS.items():
        miss = [f for f in files if not (MODELS / name / f).exists()]
        print(f"model {name} ({repo}):", "OK" if not miss else f"MISSING {miss}")
        ok &= not miss
        if not miss:
            try:
                from transformers import AutoConfig
                cfg = AutoConfig.from_pretrained(str(MODELS / name))
                print(f"   loads: {cfg.architectures[0]}, {len(cfg.id2label)} classes")
            except Exception as e:
                print("   does not load:", e); ok = False
    for key in DATASETS:
        d = (manifest.get("datasets") or {}).get(key)
        n = len(list((REFS / key).rglob("*.jpg"))) if (REFS / key).exists() else 0
        print(f"dataset {key}:", f"{n} photos on disk" if n else "MISSING", f"(manifest {d['images']})" if d else "")
        ok &= bool(n)
    print("free disk:", f"{free_gb():.1f} GB")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    if not a.check:
        get_models(manifest)
        for key in DATASETS:
            get_dataset(key, manifest)
            MANIFEST.write_text(json.dumps(manifest, indent=1))
        shutil.rmtree(TMP, ignore_errors=True)
        MANIFEST.write_text(json.dumps(manifest, indent=1))
    sys.exit(0 if check(manifest) else 1)


if __name__ == "__main__":
    main()
