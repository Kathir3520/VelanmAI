import csv
from backend.scripts import import_all
from backend.app.refschema import DATASETS


def test_bad_rows_rejected(tmp_path, monkeypatch):
    spec = DATASETS["pesticide_use"]
    f = tmp_path / "pesticide_use.csv"
    cols = list(spec["columns"])
    with f.open("w", newline="") as fh:
        w = csv.DictWriter(fh, cols)
        w.writeheader()
        good = dict(crop_id="paddy", pest_id="leaf_folder", chemical="X", formulation="5 SC", dose_form_per_ha="100", unit="ml",
                    water_l_per_ha="500", waiting_days="7", type="insecticide", combination_allowed="no", source_url="u", verified="yes")
        w.writerow(good)
        w.writerow({**good, "unit": "cups"})            # bad enum
        w.writerow({**good, "dose_form_per_ha": "abc"}) # bad number
        w.writerow({**good, "water_l_per_ha": "0"})     # must be positive
        w.writerow({**good, "chemical": ""})            # required
    monkeypatch.setattr(import_all.settings, "data_dir", tmp_path)
    rep, rows = import_all.load_dataset("pesticide_use", spec)
    assert rep["loaded"] == 1 and rep["rejected"] == 4
    assert rows[0].verified is True and rows[0].is_sample is False


def test_sample_fallback_marks_unverified():
    reps = {r["dataset"]: r for r in import_all.run(verbose=False)}
    assert reps["crops"]["loaded"] > 0
    assert reps["mandi"]["sample"] is True
