"""R2-5 crop health follow-ups (the LLM classifier is replaced by a fixed stand-in so the test is exact)."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client():
    from backend.app.main import app
    with TestClient(app) as c:
        c.post("/demo/reset")
        yield c


def problem(q, topic):
    return {"is_crop_problem": True, "crop": "rice", "problem_summary_ta": "இலைப் புள்ளிகள் 25", "problem_summary_en": "leaf spots"}


def general(q, topic):
    return {"is_crop_problem": False, "crop": None, "problem_summary_ta": "", "problem_summary_en": ""}


def new_chat(c):
    return c.post("/ask/chats", json={}).json()["id"]


def test_problem_creates_followup_general_does_not(client):
    from backend.app.services import followups as f
    cid = new_chat(client)
    fid = f.create_from_answer(cid, "nel ilaila pulli irukku", "disease", "paddy", classifier=problem)
    assert fid
    assert f.create_from_answer(cid, "same again", "disease", "paddy", classifier=problem) is None   # no duplicate within 2 days
    assert f.create_from_answer(new_chat(client), "thanjavur nel vilai", "general", None, classifier=general) is None
    assert f.create_from_answer(new_chat(client), "price?", "price", None, classifier=problem) is None  # price never asks the model


def test_card_due_after_two_days_then_reply_answered(client):
    from backend.app.services import followups as f
    cid = new_chat(client)
    fid = f.create_from_answer(cid, "leaf spots on my paddy", "disease", None, classifier=problem)
    assert client.get("/followups/due").json()["followups"] == []
    client.post("/demo/skip-day", json={"days": 1})
    assert client.get("/followups/due").json()["followups"] == []
    client.post("/demo/skip-day", json={"days": 1})
    due = client.get("/followups/due").json()["followups"]
    assert len(due) == 1 and due[0]["id"] == fid and due[0]["crop"] == "paddy"
    assert due[0]["problem_ta"] == "இலைப் புள்ளிகள்" and due[0]["status"] == "shown"   # numbers from the model are removed
    r = client.post(f"/followups/{fid}/reply", json={"outcome": "worse", "lang": "ta"}).json()
    assert r["status"] == "answered" and r["outcome"] == "worse"
    msgs = client.get(f"/ask/chats/{cid}").json()["messages"]
    assert "இலைப் புள்ளிகள்" in msgs[-3]["text"] and msgs[-3]["extra"]["notice"]
    assert msgs[-1]["extra"].get("photo_request") and "1551" in msgs[-1]["text"]
    assert client.get("/followups/due").json()["followups"] == []


def test_dismiss(client):
    from backend.app.services import followups as f
    fid = f.create_from_answer(new_chat(client), "worms in paddy", "dose", "paddy", classifier=problem)
    client.post("/demo/skip-day", json={"days": 2})
    assert client.post(f"/followups/{fid}/dismiss").json()["ok"]
    assert client.get("/followups/due").json()["followups"] == []
