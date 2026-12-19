"""Every crop in crops.csv has its own TNAU-based calendar; the schedule, alerts and shopping guide work for all of them."""
import csv
import re
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.config import settings
from backend.app.engines import schedule

TAMIL = re.compile(r"[\u0B80-\u0BFF]")
STATUSES = {"upcoming", "do_now", "late_ok", "skipped", "done", "problem", "no_problem"}


def _csv(name):
    with open(settings.data_dir / name, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


CROPS = {r["crop_id"]: r for r in _csv("crops.csv")}
CAL = _csv("crop_calendar.csv")
STAGES = _csv("crop_stages.csv")
INPUTS = {r["input_id"]: r for r in _csv("inputs.csv")}
FERTS = {"dap": (18, 46, 0), "urea": (46, 0, 0), "mop": (0, 0, 60)}   # data/sample/fertilisers_sample.csv
NON_PADDY = [c for c in CROPS if c != "paddy"]


def rows(cid):
    return [r for r in CAL if r["crop_id"] == cid]


def test_every_crop_has_calendar_rows():
    for cid in CROPS:
        assert len(rows(cid)) >= 8, f"{cid}: {len(rows(cid))} calendar rows"


def test_non_paddy_tasks_are_not_paddy_copies():
    paddy_texts = {r["task_en"] for r in rows("paddy")} | {r["task_ta"] for r in rows("paddy")}
    for cid in NON_PADDY:
        if cid == "paddy_samba":
            continue   # Samba is paddy: same practices, but its own timings (checked below)
        copies = [r["task_id"] for r in rows(cid) if r["task_en"] in paddy_texts or r["task_ta"] in paddy_texts]
        assert not copies, f"{cid} copies paddy texts: {copies}"
    paddy_days = {r["task_id"]: r["due_from_day"] for r in rows("paddy")}
    samba = rows("paddy_samba")
    moved = [r for r in samba if r["due_from_day"] != paddy_days.get(r["task_id"])]
    assert len(moved) >= len(samba) - 3, "Samba must use its own (longer) timings"


def test_days_fit_duration():
    for cid in NON_PADDY:
        dur = int(CROPS[cid]["duration_days"])
        for r in rows(cid):
            f, u, l = (schedule.parse_day(r[k], dur) for k in ("due_from_day", "due_until_day", "late_until_day"))
            assert -10 <= f <= u <= l, (cid, r["task_id"], f, u, l)
            assert u <= dur and l <= dur + 10, (cid, r["task_id"], u, l, dur)


def test_stages_valid_and_inputs_exist_and_tamil_present():
    for cid in NON_PADDY:
        stage_ids = {s["stage_id"] for s in STAGES if s["crop_id"] == cid}
        assert stage_ids, cid
        for r in rows(cid):
            assert r["stage"] in stage_ids, (cid, r["task_id"], r["stage"])
            assert not r["input_id"] or r["input_id"] in INPUTS, (cid, r["task_id"], r["input_id"])
            assert TAMIL.search(r["task_ta"]) and r["task_en"], (cid, r["task_id"])
            assert r["source_url"].startswith("https://agritech.tnau.ac.in/") and r["verified"] == "no", (cid, r["task_id"])
            assert "DAS" in r["day_basis"], (cid, r["task_id"])
            assert r["is_check_task"] in ("yes", "no")
            if r["pest_id"]:
                assert r["pest_id"] in {p["pest_id"] for p in _csv("pests.csv")}
        assert len({r["task_id"] for r in rows(cid)}) == len(rows(cid)), f"{cid}: duplicate task ids"
    for iid in {r["input_id"] for r in CAL if r["input_id"]}:
        assert TAMIL.search(INPUTS[iid]["name_ta"]), iid


def test_calendar_fertiliser_matches_crop_npk():
    """Fertiliser rows per acre supply crops.csv N/P2O5/K2O per acre (DAP may add a little extra N for P-heavy pulses)."""
    for cid in NON_PADDY:
        c = CROPS[cid]
        target = {k: float(c[f"npk_{k}_kg_per_ha"]) * 0.4047 for k in ("n", "p", "k")}
        got = {"n": 0.0, "p": 0.0, "k": 0.0}
        dap_n = 0.0
        for r in rows(cid):
            if r["input_id"] in FERTS and r["qty_per_acre"]:
                q = float(r["qty_per_acre"])
                n, p, k = FERTS[r["input_id"]]
                got["n"] += q * n / 100; got["p"] += q * p / 100; got["k"] += q * k / 100
                dap_n += q * n / 100 if r["input_id"] == "dap" else 0
        assert abs(got["p"] - target["p"]) <= 0.5 and abs(got["k"] - target["k"]) <= 0.5, (cid, got, target)
        assert target["n"] - 0.5 <= got["n"] <= max(target["n"], dap_n) + 0.5, (cid, got, target)


def test_crop_specific_operations_present():
    ids = lambda cid: {r["task_id"] for r in rows(cid)}
    assert "gypsum_earthing" in ids("groundnut")
    assert {"fert_top25_urea", "fert_top45_urea", "earthing_up"} <= ids("maize")
    for cid in ("blackgram", "greengram", "cowpea", "redgram", "soybean"):
        assert {"dap_spray1", "dap_spray2", "seed_rhizo"} <= ids(cid), cid
    assert {"nursery_sow", "transplant", "root_dip"} <= ids("ragi")
    assert {r["method"] for r in rows("ragi")} == {"transplanted"} and {r["method"] for r in rows("maize")} == {"direct"}


@pytest.fixture()
def client():
    from backend.app.main import app
    with TestClient(app) as c:
        c.post("/demo/reset")
        c.post("/profile", json={"district": "Thanjavur", "village": "Orathanadu"})
        yield c


@pytest.mark.parametrize("cid", list(CROPS))
def test_schedule_for_crop_sown_30_days_ago(client, cid):
    fid = client.post("/farm/crops", json={"crop_id": cid, "acres": 1, "planted": True, "days_ago": 30}).json()["id"]
    c = client.get(f"/farm/crops/{fid}/schedule").json()
    assert c["day"] == 30 and c["support_level"] == "full" and c["has_plan"]
    assert c["method"] == {r["method"] for r in rows(cid)}.pop()
    mine = {r["task_id"] for r in rows(cid)}
    assert c["tasks"] and {t["task_id"] for t in c["tasks"]} == mine
    st = {t["status"] for t in c["tasks"]}
    assert st <= STATUSES and "upcoming" in st and st & {"skipped", "late_ok", "do_now"}, st
    for t in c["tasks"]:
        exp = schedule.classify(*(datetime.fromisoformat(t[k]).date() for k in ("due_date", "due_until", "late_until")), "", datetime.fromisoformat(c["today"]).date())
        assert t["status"] == exp
        assert t["stage"] in {s["stage_id"] for s in STAGES if s["crop_id"] == cid}
    assert c["stage"] in {s["stage_id"] for s in STAGES if s["crop_id"] == cid}


def test_alerts_created_for_all_crops(client, monkeypatch):
    """Dry forecast: every crop with a task due today gets a 'task today' alert; no paddy pest alerts on other crops."""
    from backend.app import clock
    from backend.app.models.tables import Alert
    from backend.app.services import alerts
    from backend.app.db import engine
    from sqlmodel import Session, select
    now = datetime.combine(clock.today(), datetime.min.time())
    hours = [{"time": now + timedelta(hours=h), "temp": 28, "hum": 60, "prob": 0, "mm": 0, "wind": 5} for h in range(24 * 7)]
    days = [{"date": (clock.today() + timedelta(days=d)).isoformat(), "tmax": 32, "tmin": 24, "hum": 60} for d in range(7)]
    monkeypatch.setattr(alerts, "village_weather", lambda p, force=False: {"hours": hours, "days": days})
    monkeypatch.setattr(alerts, "pregen_audio", lambda ids: None)
    fids = {cid: client.post("/farm/crops", json={"crop_id": cid, "acres": 1, "planted": True, "days_ago": 30}).json()["id"] for cid in CROPS}
    alerts.run_rules()
    with Session(engine) as s:
        got = [a for a in s.exec(select(Alert)).all()]
    import json
    by_fc = {}
    for a in got:
        by_fc.setdefault(json.loads(a.data_json).get("farm_crop_id"), []).append(a)
    for cid, fid in fids.items():
        c = client.get(f"/farm/crops/{fid}/schedule").json()
        due_today = [t for t in c["tasks"] if t["status"] == "do_now"]
        if due_today:
            assert any(a.type == "task_today" for a in by_fc.get(fid, [])), cid
        assert not any(a.type == "pest_weather" for a in by_fc.get(fid, [])) or cid in ("paddy", "paddy_samba")


def _shop(client, cid, acres=2.0):
    fid = client.post("/farm/crops", json={"crop_id": cid, "acres": acres, "planted": True, "days_ago": 10}).json()["id"]
    return client.get(f"/farm/crops/{fid}/shopping").json()


ITEM_KEYS = {"group", "name_en", "name_ta", "qty", "unit", "purpose_en", "purpose_ta", "when_en", "when_ta", "essential", "price", "image"}
GROUPS = {"seeds", "fertiliser", "organic", "amendment", "pest", "irrigation", "equipment"}


def test_shopping_pulse_blackgram(client):
    r = _shop(client, "blackgram")
    items = r["items"]
    for i in items:
        assert ITEM_KEYS <= set(i) and i["group"] in GROUPS and i["price"] is None
        assert TAMIL.search(i["name_ta"])
        assert (i["qty"] is None) == (i["unit"] is None)
    g = {i["key"]: i for i in items}
    seed = g["seed_blackgram"]
    assert seed["group"] == "seeds" and seed["qty"] == round(8.1 * 2, 1) and seed["essential"] and seed["when_en"] == "At sowing"
    dap = g["dap"]
    assert dap["group"] == "fertiliser" and dap["qty"] == 88.0 and dap["bags"] == 2 and dap["essential"] and dap["basal"]
    assert g["rhizo_pb"]["group"] == "organic" and g["rhizo_pb"]["qty"] == 0.48
    tri = g["trichoderma"]
    assert tri["unit"] == "g" and tri["qty"] == round(4 * 8.1 * 2, 1)
    foliar = g["dap_foliar"]
    assert foliar["qty"] is None and not foliar["essential"] and foliar["when_en"] == "Day 32–36, Day 47–51"
    assert g["yellow_sticky"]["group"] == "pest" and not g["yellow_sticky"]["essential"]
    assert {"sprayer", "measure", "tarpaulin"} <= set(g) and not any(g[k]["essential"] for k in ("sprayer", "measure", "tarpaulin"))
    assert not any("paddy" in (i["name_en"] or "").lower() for i in items)
    assert r["stage"] == "vegetative" and r["acres"] == 2.0


def test_shopping_cereal_maize(client):
    items = {i["key"]: i for i in _shop(client, "maize", 1.0)["items"]}
    assert items["seed_maize"]["qty"] == 8.1
    urea = items["urea"]
    assert urea["essential"] and urea["when_en"] == "At sowing, Day 25–27, Day 45–47"
    assert round(urea["qty"], 1) == round(29.2 + 110.0 + 55.0, 1) and urea["bags"] == 5
    assert items["azospirillum"]["qty"] == 0.81
    assert items["pheromone_faw"]["group"] == "pest" and items["pheromone_faw"]["qty"] is None
    assert "dap_foliar" not in items and "measure" not in items


def test_shopping_existing_fields_kept_for_paddy(client):
    items = _shop(client, "paddy")["items"]
    assert {"seeds", "fertiliser", "organic"} <= {i["group"] for i in items}
    f = next(i for i in items if i["group"] == "fertiliser")
    assert {"name_en", "name_ta", "qty", "unit", "bags"} <= set(f)
    sb = next(i for i in items if i["key"] == "pheromone_sb")
    assert sb["qty"] == 9   # 10 per ha x 2 acres (0.81 ha), rounded up


def test_problem_on_check_without_pest_data_gives_empty_dose_card(client):
    fid = client.post("/farm/crops", json={"crop_id": "blackgram", "acres": 1, "planted": True, "days_ago": 20}).json()["id"]
    t = next(t for t in client.get(f"/farm/crops/{fid}/schedule").json()["tasks"] if t["task_id"] == "check_ymv")
    r = client.get(f"/farm/tasks/{t['id']}/dose")
    assert r.status_code == 200 and r.json()["options"] == [] and r.json()["pest"] is None


def test_samba_uses_paddy_pest_data_on_its_own_days(client):
    fid = client.post("/farm/crops", json={"crop_id": "paddy_samba", "acres": 1, "planted": True, "days_ago": 60}).json()["id"]
    c = client.get(f"/farm/crops/{fid}/schedule").json()
    t = next(t for t in c["tasks"] if t["task_id"] == "check_stemborer")
    assert t["pest"]["pest_id"] == "stem_borer" and c["stage"] == "tillering"
    assert client.get(f"/farm/tasks/{t['id']}/dose").json()["options"]   # paddy doses apply to Samba paddy


def test_suitability_checks_have_value_and_range(client):
    fid = client.post("/farm/crops", json={"crop_id": "groundnut", "acres": 1}).json()["id"]
    ev = client.get(f"/farm/crops/{fid}/suitability").json()
    ph = next(c for c in ev["checks"] if c["check"] == "ph")
    ec = next(c for c in ev["checks"] if c["check"] == "ec")
    assert ph["value"] is not None and ph["range"] == [6.0, 7.5]
    assert ec["value"] is not None and ec["limit"] == 2.0
