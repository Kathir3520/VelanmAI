"""Round 3: code routing, never-empty answers, speech clean-up, English kept English."""
import io, json
import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient
from backend.tests.test_ask import events, text_of


@pytest.fixture()
def client_empty_llm(monkeypatch):
    """A model that returns NO text (the old cause of replies that were only 'OK, let me check.')."""
    from backend.app.ai import llm, tts, agent
    monkeypatch.setattr(tts, "synth", lambda text, lang, name=None: None)
    monkeypatch.setattr(agent, "profile_defaults", lambda: {})
    monkeypatch.setattr(llm, "stream", lambda messages, **kw: iter(()))
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {"content": ""})
    monkeypatch.setattr(llm, "chat_json", lambda *a, **k: {})
    from backend.app.main import app
    with TestClient(app) as c:
        yield c


def test_route_by_code():
    from backend.app.ai import interpreter as i
    assert i.route("நெல்லில் குருத்துப்பூச்சிக்கு என்ன மருந்து எவ்வளவு அடிக்கணும்?")["type"] == "dose"
    assert i.route("2 ஏக்கர் நெல்லுக்கு எவ்வளவு யூரியா போடணும்?")["type"] == "fertiliser"
    r = i.route("நான் ட்ரைசைக்ளசோல் வாங்கினேன், ஒரு டேங்குக்கு எவ்வளவு?")   # Tamil spelling differs from the data
    assert r["type"] == "dose" and r["chemical"] == "Tricyclazole"
    assert i.route("புகையான் பூச்சியை மருந்து இல்லாமல் எப்படி கட்டுப்படுத்துவது?")["type"] == "general"  # "without chemicals" is not a dose
    assert i.route("What is PMFBY?")["type"] == "general"
    assert i.route("நெல் இலை மஞ்சளா மாறுது")["problem"] is True
    assert i.route("What is blast disease in paddy?")["problem"] is False
    assert i.route("Can I spray today?")["type"] == "when_to_spray"


def test_general_answer_never_empty_and_no_placeholder(client_empty_llm):
    c = client_empty_llm
    cid = c.post("/ask/chats", json={}).json()["id"]
    evs = events(c.post(f"/ask/chats/{cid}/messages", json={"text": "What is blast disease in paddy?"}).text)
    txt = text_of(evs)
    assert txt and "let me check" not in txt.lower()
    assert "Blast" in txt                                        # answered from the facts themselves
    assert [d for e, d in evs if e == "sources"][0]["sources"]
    assert [e for e, _ in evs][-1] == "done"
    hist = c.get(f"/ask/chats/{cid}").json()
    assert hist["messages"][-1]["text"].strip() == txt.strip()   # what was shown is what is saved


def test_tricyclazole_infers_blast_and_asks_one_question(client_empty_llm):
    c = client_empty_llm
    cid = c.post("/ask/chats", json={}).json()["id"]
    evs = events(c.post(f"/ask/chats/{cid}/messages", json={"text": "I bought Tricyclazole, how much per tank?"}).text)
    q = [d for e, d in evs if e == "question"]
    assert len(q) == 1 and q[0]["slot"] == "tank_l"
    evs = events(c.post(f"/ask/chats/{cid}/messages", json={"text": "15 litre"}).text)
    rb = [d for e, d in evs if e == "readback"]
    assert rb and "Blast" in rb[0]["summary"] and "15" in rb[0]["summary"]


def test_unclear_speech_confirms_once(client_empty_llm):
    c = client_empty_llm
    cid = c.post("/ask/chats", json={}).json()["id"]
    evs = events(c.post(f"/ask/chats/{cid}/messages", json={"text": "நெல் குலை நோய்", "spoke": True, "unclear": True}).text)
    assert [d for e, d in evs if e == "question"][0]["slot"] == "confirm_speech"
    evs = events(c.post(f"/ask/chats/{cid}/messages", json={"text": "ஆம்", "spoke": True}).text)
    assert "குலை" in text_of(evs) or "Blast" in text_of(evs)       # answered the confirmed question


def _wav_bytes(x, sr=16000):
    b = io.BytesIO(); sf.write(b, x, sr, format="WAV"); return b.getvalue()


def test_silence_is_rejected_as_too_short():
    from backend.app.ai import audio
    with pytest.raises(audio.AudioError) as e:
        audio.prepare(_wav_bytes(np.zeros(16000 * 2, dtype=np.float32)))
    assert e.value.code == "too_short"


def test_real_tamil_clip_is_kept_and_trimmed():
    from pathlib import Path
    from backend.app.ai import audio
    clips = sorted(Path("tests/voice/farm").glob("*.wav"))
    if not clips:
        pytest.skip("test clips not present")
    wav, info = audio.prepare(clips[0].read_bytes())
    assert info["sample_rate"] == 48000 and info["channels"] == 1
    assert 2.0 < info["speech_s"] < info["duration_s"]            # silence before/after removed
    assert wav.dtype == np.float32 and len(wav) / 16000 >= info["speech_s"]


def test_glossary_leaves_english_alone():
    from backend.app.ai import glossary
    assert glossary.correct("My paddy leaves are turning yellow")[0] == "My paddy leaves are turning yellow"
    assert glossary.correct("நெல்லு இலை")[0].startswith("நெல்")


def test_chat_history_list_rename_delete(client_empty_llm):
    c = client_empty_llm
    cid = c.post("/ask/chats", json={}).json()["id"]
    empty = c.post("/ask/chats", json={}).json()["id"]
    c.post(f"/ask/chats/{cid}/messages", json={"text": "What is PMFBY?"})
    chats = c.get("/ask/chats").json()["chats"]
    row = next(x for x in chats if x["id"] == cid)
    assert row["title"] == "What is PMFBY?" and all(x["id"] != empty for x in chats)   # title = first question; empty chats hidden
    assert c.patch(f"/ask/chats/{cid}", json={"title": "Insurance"}).json()["ok"]
    assert next(x for x in c.get("/ask/chats").json()["chats"] if x["id"] == cid)["title"] == "Insurance"
    c.delete(f"/ask/chats/{cid}")
    assert all(x["id"] != cid for x in c.get("/ask/chats").json()["chats"])
    assert c.get(f"/ask/chats/{cid}").status_code == 200   # kept in the database (follow-ups still open it)
