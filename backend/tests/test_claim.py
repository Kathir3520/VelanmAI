"""Disaster Claim tests (AI faked: story extraction returns nothing, so code must read the facts itself)."""
from datetime import timedelta
import io
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from backend.app.services import claim as svc
from backend.app import clock


@pytest.fixture()
def client(monkeypatch):
    from backend.app.ai import llm, tts
    monkeypatch.setattr(llm, "chat_json", lambda *a, **k: {})
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {"content": "{}"})
    monkeypatch.setattr(tts, "synth_sentences", lambda text, lang: [])
    from backend.app.main import app
    with TestClient(app) as c:
        yield c


def test_parsers():
    assert svc.parse_yes_no("ஆம்") == "yes" and svc.parse_yes_no("இல்லை") == "no" and svc.parse_yes_no("தெரியாது") == "dont_know"
    assert svc.parse_cause("நேத்து பெய்த கனமழை") == "heavy_rain" and svc.parse_cause("புயல் காற்று") == "cyclone"
    assert svc.parse_date("நேற்று").date() == clock.today() - timedelta(days=1)
    assert svc.parse_date("3 நாள் முன்").date() == clock.today() - timedelta(days=3)


def test_story_then_only_missing_questions(client):
    v = client.post("/claims", json={"lang": "ta"}).json()
    cid = v["id"]
    v = client.post(f"/claims/{cid}/answer", json={"text": "நேத்து பெய்த கனமழையில என் ரெண்டு ஏக்கர் நெல் சாய்ஞ்சு போச்சு. ஊர் ஒரத்தநாடு."}).json()
    asked = [m["extra"].get("slot") for m in v["messages"] if m["role"] == "assistant"]
    assert asked[-1] == "farmer_name"
    for a in ["முருகன்", "123/4B", "ஆம்", "இல்லை"]:
        v = client.post(f"/claims/{cid}/answer", json={"text": a}).json()
    slots = [m["extra"].get("slot") for m in v["messages"] if m["role"] == "assistant" and m["extra"].get("slot")]
    assert len(slots) == len(set(slots))                     # never asked twice
    assert not {"village", "crop", "acres", "cause", "event_at"} & set(slots)   # already said in the story
    assert v["status"] == "photos"
    r = client.post(f"/claims/{cid}/report").json()
    assert (r["acres"], r["crop"], r["cause"], r["insured"], r["loanee"], r["survey_no"]) == (2.0, "paddy", "heavy_rain", "yes", "no", "123/4B")
    t = client.get(f"/claims/{cid}/tasks").json()
    assert t["claim"]["path"] == "insured_on_time" and t["tasks"][0]["key"] == "call_14447"


def _claim(client, insured, days_ago):
    cid = client.post("/claims", json={}).json()["id"]
    from sqlmodel import Session
    from backend.app.db import engine
    from backend.app.models.tables import Claim
    with Session(engine) as s:
        c = s.get(Claim, cid)
        c.insured, c.event_at, c.status = insured, clock.now() - timedelta(days=days_ago), "photos"
        s.add(c); s.commit()
    client.post(f"/claims/{cid}/report")
    return cid


def test_paths(client):
    assert client.get(f"/claims/{_claim(client, 'yes', 1)}/tasks").json()["claim"]["path"] == "insured_on_time"
    assert client.get(f"/claims/{_claim(client, 'yes', 5)}/tasks").json()["claim"]["path"] == "insured_late"
    assert client.get(f"/claims/{_claim(client, 'no', 1)}/tasks").json()["claim"]["path"] == "not_insured"


def test_help_updates_and_complete(client):
    cid = _claim(client, "yes", 1)
    r = client.post(f"/claims/{cid}/help", json={"text": "அடங்கல் கொண்டு வர சொன்னாங்க"}).json()
    assert r["situation"] == "bring_documents" and {"op": "add", "task": "bring_adangal"} in r["ops"]
    r = client.post(f"/claims/{cid}/help", json={"text": "காப்பீடு இல்லைன்னு சொல்றாங்க"}).json()
    keys = {t["key"]: t["status"] for t in r["tasks"]["tasks"]}
    assert keys["call_14447"] == "done" and "insure_next" in keys
    tid = [t for t in r["tasks"]["tasks"] if t["status"] == "pending"][0]["id"]
    t = client.post(f"/claims/{cid}/tasks/{tid}/complete", json={"done": True}).json()
    assert [x for x in t["tasks"] if x["id"] == tid][0]["status"] == "done"
    # anything the AI cannot place -> "ask the AAO" (never a made-up answer)
    assert client.post(f"/claims/{cid}/help", json={"text": "xyz"}).json()["situation"] == "unknown"


def test_photo_retake(client):
    cid = client.post("/claims", json={}).json()["id"]
    buf = io.BytesIO(); Image.new("RGB", (800, 600), (90, 140, 60)).save(buf, "JPEG")
    r = client.post(f"/claims/{cid}/photos", files={"file": ("a.jpg", buf.getvalue(), "image/jpeg")}, data={"slot": "field"}).json()
    assert not r["quality"]["ok"] and r["retake_text"]["ta"]
    assert client.post(f"/claims/{cid}/photos", files={"file": ("a.jpg", buf.getvalue(), "image/jpeg")}, data={"slot": "bad"}).status_code == 400
