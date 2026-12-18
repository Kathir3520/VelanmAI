"""Validate every data file and load it into the database.

Run: .venv/bin/python -m backend.scripts.import_all
- Uses data/<file> if it has data rows, otherwise data/sample/<stem>_sample.<ext> (marked SAMPLE).
- Rejects rows with missing required values, wrong types or values not in the allowed list.
- Prints a report: rows loaded / rejected / unverified per file.
"""
import csv, json, sys
from pathlib import Path
from sqlmodel import Session, delete
from backend.app.config import settings
from backend.app.db import engine, init_db
from backend.app.models.tables import RefRow
from backend.app.refschema import DATASETS
from backend.app import refdata
from backend.app.refadapt import derive


class RowError(Exception):
    pass


def convert(val: str, typ: str, col: str):
    val = (val or "").strip()
    if val == "":
        return None
    try:
        if typ == "float":
            return float(val)
        if typ == "int":
            return int(float(val))
        if typ == "yesno":
            v = val.lower()
            if v not in ("yes", "no"):
                raise ValueError
            return v
        if typ == "json":
            return json.loads(val)
        if typ == "list":
            return [x.strip() for x in val.split(";") if x.strip()]
    except (ValueError, json.JSONDecodeError):
        raise RowError(f"{col}: '{val}' is not a valid {typ}")
    return val


def pick_file(spec) -> tuple[Path | None, bool]:
    real = settings.data_dir / spec["file"]
    stem, ext = spec["file"].rsplit(".", 1)
    sample = settings.data_dir / "sample" / (stem if stem.endswith("_sample") else f"{stem}_sample") .__add__(f".{ext}")
    if real.exists():
        with real.open(encoding="utf-8-sig") as f:
            n = sum(1 for _ in csv.DictReader(f))
        if n > 0:
            return real, spec.get("always_sample", False)
    if sample.exists():
        return sample, True
    return None, True


def load_dataset(name, spec, loaded=None):
    path, is_sample = pick_file(spec)
    if spec.get("also_sample") and path and not is_sample:
        rep1, rows1 = _load_file(name, spec, path, False, loaded)
        stem, ext = spec["file"].rsplit(".", 1)
        sp = settings.data_dir / "sample" / f"{stem}_sample.{ext}"
        if sp.exists():
            rep2, rows2 = _load_file(name, spec, sp, True, loaded)
            have = {json.loads(r.row_json).get("local_term") for r in rows1}
            rows2 = [r for r in rows2 if json.loads(r.row_json).get("local_term") not in have]
            rep1["loaded"] += len(rows2); rep1["unverified"] += len(rows2); rep1["errors"] += rep2["errors"]
            rep1["file"] += " + sample"
            rows1 += rows2
        return rep1, rows1
    return _load_file(name, spec, path, is_sample, loaded)


def _load_file(name, spec, path, is_sample, loaded):
    report = {"dataset": name, "file": str(path.relative_to(settings.data_dir)) if path else "-", "loaded": 0, "rejected": 0,
              "unverified": 0, "sample": is_sample, "errors": []}
    if not path:
        report["errors"].append("no file found")
        return report, []
    out = []
    with path.open(encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing_cols = [c for c in spec["required"] if c not in (reader.fieldnames or [])]
        if missing_cols:
            report["errors"].append(f"missing columns: {missing_cols}")
            return report, []
        for i, raw in enumerate(reader, start=2):
            try:
                if None in raw:
                    raise RowError("too many values in row (check commas; put text with commas in quotes)")
                row = {}
                for col, typ in spec["columns"].items():
                    row[col] = convert(raw.get(col, ""), typ, col)
                for col in spec["required"]:
                    if row.get(col) in (None, "", []):
                        raise RowError(f"{col} is required")
                for col, allowed in spec.get("enums", {}).items():
                    if row.get(col) not in (None,) and row.get(col) not in allowed:
                        raise RowError(f"{col}: '{row.get(col)}' not one of {sorted(allowed)}")
                for col in spec.get("positive", []):
                    if row.get(col) is not None and row[col] <= 0 and not (spec.get("positive_unless_notes") and row.get("notes")):
                        raise RowError(f"{col} must be > 0")
                extra = [c for c in (reader.fieldnames or []) if c not in spec["columns"]]
                for c in extra:  # keep unknown extra columns as plain text instead of dropping them
                    row[c] = (raw.get(c) or "").strip() or None
                row = derive(name, row, loaded or {})
                verified = row.get("verified") == "yes" if "verified" in spec["columns"] else not is_sample
                out.append(RefRow(dataset=name, row_json=json.dumps(row, ensure_ascii=False), verified=verified, is_sample=is_sample))
                report["loaded"] += 1
                report["unverified"] += 0 if verified else 1
            except RowError as e:
                report["rejected"] += 1
                report["errors"].append(f"line {i}: {e}")
    return report, out


def run(verbose=True):
    init_db()
    reports = []
    loaded = {}
    order = sorted(DATASETS, key=lambda n: (n not in ("inputs", "crop_stages", "glossary"), 0))  # pests/calendar use these
    with Session(engine) as s:
        s.exec(delete(RefRow))
        for name in order:
            spec = DATASETS[name]
            rep, rows = load_dataset(name, spec, loaded)
            loaded[name] = [json.loads(r.row_json) for r in rows]
            s.add_all(rows)
            reports.append(rep)
        s.commit()
    refdata.reload()
    cr = refdata.claim_rules()
    if verbose:
        print(f"{'dataset':22} {'file':38} {'loaded':>6} {'rejected':>8} {'unverif':>7}  sample")
        for r in reports:
            print(f"{r['dataset']:22} {r['file']:38} {r['loaded']:>6} {r['rejected']:>8} {r['unverified']:>7}  {'SAMPLE' if r['sample'] else 'real'}")
            for e in r["errors"][:10]:
                print(f"    ! {e}")
        print(f"claim_rules: {'SAMPLE' if cr.get('_sample') else 'real'} ({len(cr.get('tasks', {}))} tasks, verified={cr.get('verified')})")
    return reports


if __name__ == "__main__":
    reps = run()
    sys.exit(1 if any(r["loaded"] == 0 for r in reps) else 0)
