"""Round 2 My Farm: crop search, add-crop dates (date / days ago / stage / transplant), starts empty."""
from datetime import timedelta
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client():
    from backend.app.main import app
    with TestClient(app) as c:
        c.post("/demo/reset")
        yield c


def ids(r):
    return [x["crop_id"] for x in r["items"]]


def test_farm_starts_empty(client):
    assert client.get("/profile").json()["crops"] == []


def test_search_tamil_english_tanglish(client):
    assert ids(client.get("/farm/crop-search", params={"q": "nel"}).json())[0] == "paddy"          # Tanglish alias
    assert "blackgram" in ids(client.get("/farm/crop-search", params={"q": "ulundu"}).json())
    assert "bengalgram" in ids(client.get("/farm/crop-search", params={"q": "kadalai"}).json())
    assert "paddy" in ids(client.get("/farm/crop-search", params={"q": "நெ"}).json())               # first Tamil letter
    assert "maize" in ids(client.get("/farm/crop-search", params={"q": "M"}).json())                # first English letter
    assert ids(client.get("/farm/crop-search", params={"q": "groundnt"}).json())[0] == "groundnut"   # typo
    empty = client.get("/farm/crop-search").json()
    assert len(empty["all"]) == 17 and "best" in empty
    assert next(x for x in empty["all"] if x["crop_id"] == "maize")["support_level"] == "full"   # every crop has a calendar now


def test_add_existing_by_stage_and_transplant_date(client):
    from backend.app import clock
    client.post("/profile", json={"district": "Thanjavur", "village": "Orathanadu"})
    fid = client.post("/farm/crops", json={"crop_id": "paddy", "acres": 2, "planted": True, "stage_id": "tillering"}).json()["id"]
    c = client.get(f"/farm/crops/{fid}/schedule").json()
    assert c["day"] == 35 and c["stage"] == "tillering" and c["has_plan"]
    assert any(x["current"] for x in c["stages"]) and c["missed"] is not None
    tp = (clock.today() - timedelta(days=10)).isoformat()
    fid2 = client.post("/farm/crops", json={"crop_id": "paddy", "acres": 1, "planted": True, "sowing_date": tp, "date_kind": "transplanted"}).json()["id"]
    assert client.get(f"/farm/crops/{fid2}/schedule").json()["day"] == 30      # 10 days after transplant + 20 nursery days


def test_pulse_crop_has_own_plan(client):
    """Blackgram used to be a basic plan (stages only); it now has its own TNAU calendar (direct sown)."""
    client.post("/profile", json={"district": "Thanjavur", "village": "Orathanadu"})
    fid = client.post("/farm/crops", json={"crop_id": "blackgram", "acres": 1, "planted": True, "days_ago": 20}).json()["id"]
    c = client.get(f"/farm/crops/{fid}/schedule").json()
    assert c["support_level"] == "full" and c["has_plan"] and c["method"] == "direct" and c["stages"] and c["facts"]["variety"]
    assert c["tasks"] and all(t["task_id"] in {"land_prep", "seed_treat_bio", "seed_rhizo", "sow", "life_irrigation", "weed1", "weed2",
                                                "dap_spray1", "dap_spray2", "water_critical", "check_ymv", "check_podborer", "harvest"}
                              or t["task_id"].startswith("fert_basal") for t in c["tasks"])


def test_missed_task_gets_catch_up_advice(client):
    client.post("/profile", json={"district": "Thanjavur", "village": "Orathanadu"})
    fid = client.post("/farm/crops", json={"crop_id": "paddy", "acres": 2, "planted": True, "days_ago": 25}).json()["id"]
    c = client.get(f"/farm/crops/{fid}/schedule").json()
    assert c["missed"] and all(m["catch"] in ("do_late", "do_late_check", "skip", "shift", "note", "too_late") for m in c["missed"])
