"""Round 4: pesticide uses and doses from the official CIB&RC 'Major Uses of Pesticides' table (never invented)."""
import re
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from backend.app.engines import cib
from backend.app.ai import pesticide as P
from backend.tests.test_ask import events, text_of

TA = re.compile(r"[\u0B80-\u0BFF]")


def test_table_is_loaded_and_rejected_rows_are_never_used():
    rs = cib.rows()
    assert len(rs) > 1000
    assert all(r["check"] in cib.USABLE + ("text_only",) for r in cib.uses("Chlorantraniliprole"))
    assert cib.uses("Chlorantraniliprole", crop="tomato", pest_words="fruit borer")


def test_amounts_are_plain_arithmetic():
    r = {"formulation": "SC", "form_min": 150.0, "form_max": 200.0, "water_min": 500.0, "check": "ok"}
    a = cib.amounts(r, acres=2, tank_l=16)
    assert a["unit"] == "ml" and a["per_acre_min"] == round(150 * 0.4047 * 2, 1) and a["per_acre_max"] == round(200 * 0.4047 * 2, 1)
    assert a["water_per_acre"] == round(500 * 0.4047 * 2)
    assert a["per_tank"] == round(150 / 500 * 16, 1)                   # the lowest dose of the range
    assert a["tanks"] == 26                                            # 404.7 L / 16 L, rounded up
    assert cib.amounts({**r, "formulation": "WG"})["unit"] == "g"
    assert "per_tank" not in cib.amounts({**r, "water_min": None})      # not a tank spray: no tank amount


def test_routing_words():
    assert P.wants_pesticide("How much Chlorantraniliprole for tomato fruit borer?")["chemical"] == "Chlorantraniliprole"
    q = P.wants_pesticide("தக்காளி காய்ப்புழுவுக்கு என்ன மருந்து அடிக்கணும்?")
    assert q["crop"] == "tomato" and "fruit borer" in q["pest"]
    assert P.wants_pesticide("What is PMFBY?") is None
    assert P.wants_pesticide("When should I sow tomato?") is None


def test_tamil_chemical_names_match_by_sound_and_plain_tamil_does_not():
    for ta, en in [("மோனோகுரோட்டோபாஸ்", "Monocrotophos"), ("குளோரான்ட்ரானிலிப்ரோல்", "Chlorantraniliprole"), ("இமிடாகுளோப்ரிட்", "Imidacloprid"),
                   ("மான்கோசெப்", "Mancozeb"), ("எமாமெக்டின் பென்சோயேட்", "Emamectin benzoate"), ("பிப்ரோனில்", "Fipronil")]:
        assert cib.match_chemical(f"{ta} எதுக்கு பயன்படும்?") == en
    for plain in ["புகைப்படம் பார்த்தேன்", "பூச்சி அல்லது நோய் பரவுவதைப் பார்த்தால் மட்டும் தெளியுங்கள்", "இன்றைய வேலை, தவறிய வேலைகளைப் பாருங்கள்",
                  "இந்தப் பருவத்தில் கவனிக்க வேண்டியவை", "பயிர்க் கடன்"]:
        assert cib.match_chemical(plain) is None
    assert cib.uses("Tricyclazole") and cib.uses("Tricyclazole")[0]["product"] == "Tricyclazole 75% WP"   # PDF spaces restored


def test_answer_english_has_dose_waiting_days_and_reference():
    t, src = P.answer("en", "Chlorantraniliprole", "tomato", "fruit borer", acres=2, tank_l=16)
    assert "Tomato" in t and "days before harvest" in t and "16 litre tank" in t
    assert "60.7 ml per acre" in t and "121.4 ml in all" in t          # uses stay per 1 acre; the field line has the 2-acre total
    assert "30.09.2026" in t and src[0]["url"].startswith("https://ppqs.gov.in")
    assert not TA.search(t)


def test_answer_tamil():
    t, _ = P.answer("ta", None, "tomato", "fruit borer")
    assert TA.search(t) and "ஏக்கருக்கு" in t and "அறுவடைக்கு" in t


def test_not_approved_crop_says_so():
    t, _ = P.answer("en", "Imidacloprid", "banana", None)
    assert "NOT approved for Banana" in t and "per acre" not in t


def test_unknown_chemical_gives_no_dose():
    t, _ = P.answer("en", "Superkillex", None, None)
    assert "per acre" not in t and "1551" in t
    t, _ = P.answer("ta", "Superkillex", None, None)
    assert "ஏக்கருக்கு" not in t and "1551" in t


def test_label_strength_picks_the_matching_product():
    t, _ = P.answer("en", "Chlorantraniliprole", "tomato", None, label={"strength_pct": 18.5, "formulation": "SC", "chemical_raw": "Chlorantraniliprole"})
    assert "18.50 % SC" in t and "35 % WG" not in t


@pytest.fixture()
def client(monkeypatch):
    from backend.app.ai import llm, tts, agent
    monkeypatch.setattr(tts, "synth", lambda text, lang, name=None: None)
    monkeypatch.setattr(agent, "profile_defaults", lambda: {})
    monkeypatch.setattr(llm, "stream", lambda messages, **kw: iter(()))
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {"content": ""})
    monkeypatch.setattr(llm, "chat_json", lambda *a, **k: {})
    from backend.app.main import app
    with TestClient(app) as c:
        yield c


def test_typed_question_in_ask(client):
    cid = client.post("/ask/chats", json={}).json()["id"]
    evs = events(client.post(f"/ask/chats/{cid}/messages", json={"text": "How much Chlorantraniliprole for tomato fruit borer, 2 acres, 16 litre tank?"}).text)
    t = text_of(evs)
    assert "Tomato" in t and "16 litre tank" in t and not [d for e, d in evs if e == "question"]


def test_rice_dose_flow_still_reads_back(client):
    cid = client.post("/ask/chats", json={}).json()["id"]
    evs = events(client.post(f"/ask/chats/{cid}/messages", json={"text": "I bought Tricyclazole, how much per tank?"}).text)
    assert [d for e, d in evs if e == "question"][0]["slot"] == "tank_l"


def test_label_photo_in_ask(client, monkeypatch, tmp_path):
    from backend.app.ai import vision
    monkeypatch.setattr(vision, "read_label_for_chat", lambda image_id: {
        "readable": True, "chemical": "Chlorantraniliprole", "chemical_raw": "Chlorantraniliprole", "strength": "18.5%", "formulation": "SC"})
    p = tmp_path / "b.jpg"; Image.new("RGB", (640, 480), (200, 200, 210)).save(p)
    pid = client.post("/photos", files={"file": ("b.jpg", p.read_bytes(), "image/jpeg")}, data={"purpose": "ask"}).json()["id"]
    cid = client.post("/ask/chats", json={}).json()["id"]
    evs = events(client.post(f"/ask/chats/{cid}/messages", json={"text": "இந்த மருந்தை தக்காளிக்கு எவ்வளவு அடிக்கணும்?", "image_id": pid, "lang": "ta"}).text)
    t = text_of(evs)
    assert "Chlorantraniliprole 18.50 % SC" in t and "ஏக்கருக்கு" in t and "35 % WG" not in t


def test_bottle_photo_without_words(client, monkeypatch, tmp_path):
    """A photo with no leaf colours and no text: read it as a label; if nothing is readable, ask for a leaf photo as before."""
    from backend.app.ai import vision
    label = {"readable": True, "chemical": "Imidacloprid", "chemical_raw": "Imidacloprid", "strength": "70%", "formulation": "WG"}
    monkeypatch.setattr(vision, "read_label_for_chat", lambda image_id: label)
    from PIL import ImageDraw
    im = Image.new("RGB", (640, 480), (40, 90, 160)); d = ImageDraw.Draw(im)
    for y in range(40, 460, 24):                                       # sharp black-and-white "text" lines, no leaf colours
        d.rectangle([60, y, 580, y + 10], fill=(250, 250, 250)); d.line([(60, y + 5), (580, y + 5)], fill=(0, 0, 0), width=2)
    p = tmp_path / "b.jpg"; im.save(p)
    send = lambda: events(client.post(f"/ask/chats/{client.post('/ask/chats', json={}).json()['id']}/messages", json={
        "text": "", "image_id": client.post("/photos", files={"file": ("b.jpg", p.read_bytes(), "image/jpeg")}, data={"purpose": "ask"}).json()["id"],
        "lang": "en"}).text)
    evs = send()
    assert "Imidacloprid 70 % WG" in text_of(evs) and "photo_request" not in [e for e, _ in evs]
    label.clear(); label["readable"] = False
    evs = send()
    assert "photo_request" in [e for e, _ in evs]
