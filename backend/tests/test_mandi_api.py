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
