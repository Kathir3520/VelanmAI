"""Ask flow tests. The LLM and TTS are replaced by fakes so tests are fast and repeatable;
the real models were checked by hand (see PROGRESS.md)."""
import json
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(monkeypatch, tmp_path):
    from backend.app.ai import llm, tts, agent
    monkeypatch.setattr(tts, "synth", lambda text, lang, name=None: None)
    monkeypatch.setattr(agent, "profile_defaults", lambda: {})

    def fake_stream(messages, **kw):
        # a hallucinating model: invents "999 ml" -> must be blocked by the number guard
        yield "முதலில் கயிறு இழுத்து புழுக்களை உதிர்க்கவும். "
        yield "999 மில்லி அடிக்கவும். "
    monkeypatch.setattr(llm, "stream", fake_stream)
    monkeypatch.setattr(llm, "chat_json", lambda *a, **k: {})
    from backend.app.main import app
    with TestClient(app) as c:
        yield c


def events(resp_text):
    out = []
    for block in resp_text.strip().split("\n\n"):
        lines = block.split("\n")
        out.append((lines[0][7:], json.loads(lines[1][6:])))
    return out


def text_of(evs):
    return "".join(d["text"] for e, d in evs if e == "token").strip()


def test_quick_understanding():
    from backend.app.ai import interpreter as i
    r = i.quick("ரெண்டு ஏக்கர் நெல்லுக்கு சுருட்டுப்புழு மருந்து எவ்ளோ அடிக்கணும்? 16 லிட்டர் டேங்க்")
    assert r["type"] == "dose" and r["pest"] == "leaf_folder" and r["acres"] == 2 and r["tank_l"] == 16
    assert i.quick("நெல் விலை இன்னைக்கு என்ன?")["type"] == "price"
    assert i.quick("When can I spray today?")["type"] == "when_to_spray"
    # unknown chemical words (maybe banned) must go to the full interpreter, never the shortcut
    assert i.quick("2 acre paddy stem borer monocrotophos how much? 15 litre tank") is None


def test_guards():
    from backend.app.ai import guards
    allowed = guards.allowed_numbers({"per_tank": 4.8, "tanks": 26}, ["2 ஏக்கர்"])
    assert not guards.bad_numbers("4.8 மில்லி, 26 டேங்க், 2 ஏக்கர்", allowed)
    assert guards.bad_numbers("999 மில்லி", allowed) == {"999"}
    assert guards.unsafe_phrases("use the bottle cap to measure")


def test_dose_flow_one_question_readback_and_guard(client):
    cid = client.post("/ask/chats", json={}).json()["id"]
    evs = events(client.post(f"/ask/chats/{cid}/messages", json={"text": "நெல்லுக்கு சுருட்டுப்புழு மருந்து எவ்ளோ? 2 ஏக்கர்"}).text)
    q = [d for e, d in evs if e == "question"]
    assert q and q[0]["slot"] == "tank_l"                      # exactly one question, the missing one
    evs = events(client.post(f"/ask/chats/{cid}/messages", json={"text": "16 லிட்டர்"}).text)
    rb = [d for e, d in evs if e == "readback"]
    assert rb and "16" in rb[0]["summary"]                     # read-back before any dose
    assert not [e for e, _ in evs if e == "dose"]
    evs = events(client.post(f"/ask/readback/{rb[0]['message_id']}/confirm", json={"ok": True}).text)
    cards = [d for e, d in evs if e == "dose"][0]["cards"]
    assert cards[0]["type"] in ("bio", "bio_release")             # bio options first
    chl = next(c for c in cards if c["chemical"] == "Chlorantraniliprole")
    assert chl["per_tank"] == 4.8 and chl["tanks"] == 26 and chl["waiting_days"] == 47
    egg = next(c for c in cards if c["type"] == "bio_release")
    assert egg["instruction_only"] and egg["per_tank"] is None   # egg cards are not a spray
    txt = text_of(evs)
    assert "999" not in txt                                     # invented number blocked
    assert "53.3" in txt and "அளவுக் கோப்பை" in txt and "லேபிளில் இல்லை" in txt  # first spray (bio) + measuring cup + unknown wait
    assert [d for e, d in evs if e == "sources"][0]["sources"]


def test_max_three_questions(client):
    cid = client.post("/ask/chats", json={}).json()["id"]
    asked = 0
    for msg in ["மருந்து எவ்ளோ அடிக்கணும்", "தெரியாது", "தெரியாது", "தெரியாது", "தெரியாது"]:
        evs = events(client.post(f"/ask/chats/{cid}/messages", json={"text": msg}).text)
        asked += len([1 for e, _ in evs if e == "question"])
    assert asked <= 3


def test_price_is_code_written_and_marked_sample(client):
    cid = client.post("/ask/chats", json={}).json()["id"]
    evs = events(client.post(f"/ask/chats/{cid}/messages", json={"text": "நெல் விலை இன்னைக்கு என்ன?"}).text)
    txt = text_of(evs)
    assert txt.startswith("மாதிரி தரவு") and "குவிண்டாலுக்கு" in txt
