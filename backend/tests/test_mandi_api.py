from fastapi.testclient import TestClient


def test_mandi_endpoint_per_kg_and_sample():
    from backend.app.main import app
    with TestClient(app) as c:
        d = c.get("/mandi").json()
    assert d["loaded"] and d["sample"] is True
    paddy = next(x for x in d["crops"] if x["commodity"] == "Paddy")
    m = paddy["markets"][0]
    assert m["modal_per_kg"] == round(m["modal"] / 100, 2)
    assert len(m["history"]) <= 14 and m["trend"] in ("rising", "falling", "steady")
    assert paddy["best_market"] in {x["market"] for x in paddy["markets"]}


def test_all_app_crops_listed_and_my_crops_pinned():
    """Round 4: every crop the app knows is listed; my greengram / ragi / samba paddy are pinned; no invented prices."""
    from backend.app.main import app
    with TestClient(app) as c:
        c.post("/demo/reset")
        c.post("/profile", json={"district": "Thanjavur", "village": "Orathanadu"})
        for crop in ("greengram", "ragi", "paddy_samba"):
            c.post("/farm/crops", json={"crop_id": crop, "acres": 1, "planted": True, "days_ago": 10})
        d = c.get("/mandi").json()
        c.post("/demo/reset")
    by = {x["commodity"]: x for x in d["crops"]}
    assert len(d["crops"]) == 16                                   # 17 app crops, Samba paddy shares Paddy's prices
    assert {k for k, x in by.items() if x["mine"]} == {"Green Gram", "Ragi", "Paddy"}
    assert [x["mine"] for x in d["crops"]][:3] == [True, True, True]   # my crops first
    for name in ("Maize", "Wheat", "Red Gram", "Bengal Gram", "Soybean", "Kodo Millet", "Cowpea"):
        assert len(by[name]["markets"]) == 5 and not by[name]["no_price"]
    for x in d["crops"]:
        assert x["name_ta"] and x["name_en"]
        if x["no_price"]:
            assert x["markets"] == [] and x["best_market"] is None      # "Price not available yet", never a made-up price
    assert {x["commodity"] for x in d["crops"] if x["no_price"]} == {"Field bean (Avarai)", "Foxtail millet (Tenai)", "Horsegram (Kollu)", "Little millet (Samai)"}
