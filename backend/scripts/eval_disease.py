"""Evaluate plant disease diagnosis on held-out photos (never used as reference photos).
    .venv/bin/python -m backend.scripts.eval_disease              # image models only, all test photos
    .venv/bin/python -m backend.scripts.eval_disease --llm 6      # full pipeline incl. Gemma, 6 photos per source
Test sets: PlantDoc test split (real field photos), banana + cotton held-out photos, rice Paddy Doctor holdout.
Writes data/disease/eval_results.json.
"""
import argparse, csv, json, random, time
from collections import Counter, defaultdict
from pathlib import Path
from backend.app.ai import disease, vision

RICE_HOLDOUT = vision.ROOT / "data" / "test_sets" / "paddy_doctor_holdout.csv"


def test_rows():
    out = []
    for f in sorted(disease.TESTS.glob("*_test.csv")):
        src = f.stem.replace("_test", "")
        with open(f, encoding="utf-8") as fh:
            out += [(src, disease.REFS / r["image"], r["expected_label"]) for r in csv.DictReader(fh)]
    if RICE_HOLDOUT.exists():
        with open(RICE_HOLDOUT, encoding="utf-8") as fh:
            out += [("rice", vision.REF_DIR / r["image"], r["expected_label"]) for r in csv.DictReader(fh)]
    return out


def best(d):
    return max(d, key=d.get) if d else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", type=int, default=0, help="photos per source for the full pipeline with Gemma (0 = models only)")
    a = ap.parse_args()
    rows = test_rows()
    labs = disease.labels()
    res = defaultdict(Counter)
    per_label = defaultdict(Counter)
    t0 = time.time()
    for src, path, exp in rows:
        ms = disease.model_scores(vision.open_image(path))
        crop = labs[exp]["crop"]
        r = res[src]
        r["n"] += 1
        f = ms["fused"]
        top3 = list(f)[:3]
        r["fused_top1"] += top3[0] == exp
        r["fused_top3"] += exp in top3
        r["crop_right"] += labs[top3[0]]["crop"] == crop
        r["knn_top1"] += best(ms["knn"]) == exp
        if labs[exp].get("pv_class"):
            r["pv_n"] += 1; r["pv_top1"] += best(ms["pv"]) == exp
        if labs[exp].get("cropvit_class"):
            r["cv_n"] += 1; r["cv_top1"] += best(ms["cv"]) == exp
        s = list(f.values())
        gate = s[0] >= disease.SCORE_MIN and s[0] - s[1] >= disease.MARGIN_MIN
        r["gate_pass"] += gate
        r["gate_pass_right"] += gate and top3[0] == exp
        per_label[exp]["n"] += 1; per_label[exp]["right"] += top3[0] == exp
    secs = (time.time() - t0) / max(1, len(rows))
    out = {"models_only": {k: dict(v) for k, v in res.items()}, "per_label": {k: dict(v) for k, v in per_label.items()}, "seconds_per_photo": round(secs, 2)}
    print(f"\nIMAGE MODELS ONLY ({len(rows)} held-out photos, {secs:.2f} s per photo)")
    print(f"{'source':9} {'n':>4} {'fused top1':>10} {'top3':>6} {'crop':>6} {'kNN':>6} {'PlantVil':>9} {'CropViT':>8} {'gate pass':>10} {'pass→right':>11}")
    pct = lambda a_, b_: f"{100 * a_ / b_:.0f}%" if b_ else "–"
    for src, r in res.items():
        print(f"{src:9} {r['n']:>4} {pct(r['fused_top1'], r['n']):>10} {pct(r['fused_top3'], r['n']):>6} {pct(r['crop_right'], r['n']):>6} "
              f"{pct(r['knn_top1'], r['n']):>6} {pct(r['pv_top1'], r['pv_n']):>9} {pct(r['cv_top1'], r['cv_n']):>8} "
              f"{pct(r['gate_pass'], r['n']):>10} {pct(r['gate_pass_right'], r['gate_pass']):>11}")
    if a.llm:
        by = defaultdict(list)
        for row in rows:
            by[row[0]].append(row)
        rnd = random.Random(1)
        full = defaultdict(Counter)
        for src, items in by.items():
            for _, path, exp in rnd.sample(items, min(a.llm, len(items))):
                t = time.time()
                d = disease.diagnose(path, check_quality=src != "banana")   # banana dataset photos are 150 px (the app would ask for a retake)
                f = full[src]
                f["n"] += 1
                f["secs"] += time.time() - t
                st = d.get("status")
                if st == "confident":
                    f["confident_right" if d["final"] == exp else "confident_wrong"] += 1
                else:
                    f[st] += 1
                    f["right_in_candidates"] += exp in [c["pest_id"] for c in d.get("candidates", [])]
                print(f"  {src:8} expected {exp:24} → {st:10} {d.get('final') or [c['pest_id'] for c in d.get('candidates', [])]}  gemma={d.get('verifier')}")
        other = disease.TESTS / "other" / "credits.csv"   # unsupported crops and non-plant photos (get_disease_test_photos)
        if other.exists():
            with open(other, encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    d = disease.diagnose(other.parent / r["image"])
                    st = d.get("status")
                    full["edge"]["n"] += 1
                    # acceptable = no disease name: "not a plant", "not in our data", "not sure", or "send a clear leaf photo"
                    full["edge"]["right"] += st == r["expected"] or st in ("unsupported", "not_plant", "uncertain", "retake")
                    full["edge"]["confident_wrong"] += st == "confident"
                    print(f"  edge     expected {r['expected']:24} → {st:10} {d.get('final') or ''}  ({r['image']})")
            e = full["edge"]
            print(f"edge photos: {e['right']}/{e['n']} handled as expected (never a confident wrong name: {e['confident_wrong'] == 0})")
        out["full_pipeline"] = {k: dict(v) for k, v in full.items()}
        print("\nFULL PIPELINE (with Gemma)")
        for src, f in full.items():
            if src == "edge":
                continue
            print(f"{src:9} n={f['n']}  confident right {f['confident_right']}  confident WRONG {f['confident_wrong']}  "
                  f"not sure {f['uncertain']} (right one among the shown options {f['right_in_candidates']})  "
                  f"common-problem answer {f['condition']}  other {f['not_plant'] + f['unsupported'] + f['retake']}  {f['secs'] / f['n']:.1f} s/photo")
    (disease.BASE / "eval_results.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
