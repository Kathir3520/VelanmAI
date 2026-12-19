"""Round 4 photo diagnosis in Ask: knowledge file, crop words, decision rules (never forced), app language, safety lines."""
import io, json, re
import pytest
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient
from backend.app.ai import disease


def test_every_label_has_sourced_knowledge_and_no_doses():
    for lab, r in disease.labels().items():
        k = disease.knowledge(lab)
        assert k, lab
        assert r["crop"] in disease.CROPS and r["name_ta"] and r["name_en"]
        if r["kind"] != "healthy":
            assert k.get("symptoms") and (k.get("source") or {}).get("url"), lab
        assert not re.search(r"\d\s*(g|ml|kg|%|l\b|lit)", k.get("chemicals") or "", re.I), f"{lab}: no dose amounts in chemical advice"


def test_crop_words_tamil_tanglish_english():
    assert disease.crop_from_text("என் தக்காளி இலையில் புள்ளி") == "tomato"
    assert disease.crop_from_text("ena vyathi ithuku en vazhai ku") == "banana"
    assert disease.crop_from_text("my cotton leaves are curling") == "cotton"
    assert disease.crop_from_text("என் நெல் பயிருக்கு என்ன ஆச்சு") == "rice"
    assert disease.crop_from_text("ena vyathi ithuku") is None


def _fake(monkeypatch, fused, top_sim=0.9, gemma="UNSURE", crop="unknown", is_plant=True):
    monkeypatch.setattr(disease, "model_scores", lambda im: {"fused": fused, "knn": fused, "knn_crops": {}, "top_sim": top_sim, "neighbours": [],
                                                            "pv": {}, "pv_other": 0, "cv": {}, "cv_other": 0, "cv_invalid": 0})
    monkeypatch.setattr(disease, "vision_check", lambda im, c, h: {"is_plant": is_plant, "crop": crop, "seen": "spots", "answer": gemma})


@pytest.fixture()
def leaf(tmp_path):
    im = Image.new("RGB", (640, 480), (60, 140, 50)); d = ImageDraw.Draw(im)
    for i in range(0, 640, 16):
        d.line([(i, 0), (i + 40, 480)], fill=(30, 100, 20), width=3)
        d.ellipse([i, (i * 7) % 440, i + 14, (i * 7) % 440 + 14], fill=(120, 80, 30))
    p = tmp_path / "leaf.jpg"; im.save(p); return p


def test_gate(monkeypatch, leaf):
    _fake(monkeypatch, {"cotton_leaf_curl": 0.8, "cotton_jassid": 0.1, "cotton_healthy": 0.1}, gemma="cotton_leaf_curl")
    d = disease.diagnose(leaf)
    assert d["status"] == "confident" and d["final"] == "cotton_leaf_curl" and d["confidence_level"] == "fairly_sure"
    _fake(monkeypatch, {"cotton_leaf_curl": 0.8, "cotton_jassid": 0.1, "cotton_healthy": 0.1}, gemma="cotton_jassid")   # Gemma disagrees
    d = disease.diagnose(leaf)
    assert d["status"] == "uncertain" and d["final"] is None and {c["pest_id"] for c in d["candidates"]} == {"cotton_leaf_curl", "cotton_jassid"}
    _fake(monkeypatch, {"tomato_early_blight": 0.8, "tomato_septoria": 0.1, "tomato_healthy": 0.1}, gemma="UNSURE")   # strict crop needs agreement
    assert disease.diagnose(leaf)["status"] == "uncertain"
    _fake(monkeypatch, {"blb": 0.6, "blast": 0.3, "healthy": 0.1}, gemma="UNSURE")   # not clear enough to accept UNSURE
    assert disease.diagnose(leaf)["status"] == "uncertain"
    _fake(monkeypatch, {"blb": 0.42, "blast": 0.38, "healthy": 0.2}, gemma="blb")    # small lead over the second
    assert disease.diagnose(leaf)["status"] == "uncertain"
    _fake(monkeypatch, {"blb": 0.5, "maize_healthy": 0.3, "blast": 0.2}, gemma="UNSURE")   # options stay within one crop
    assert [c["pest_id"] for c in disease.diagnose(leaf)["candidates"]] == ["blb", "blast"]
    _fake(monkeypatch, {"blb": 0.9, "blast": 0.1}, top_sim=0.12, gemma="UNSURE", is_plant=False)
    assert disease.diagnose(leaf)["status"] == "not_plant"
    _fake(monkeypatch, {"maize_leaf_blight": 0.6, "maize_healthy": 0.4}, top_sim=0.42)
    assert disease.diagnose(leaf)["status"] == "unsupported"


def test_common_problem_instead_of_disease(monkeypatch, leaf):
    """Dry / yellow / eaten leaves: a non-disease answer when the photo models do not clearly point to a disease."""
    _fake(monkeypatch, {"cotton_jassid": 0.4, "cotton_healthy": 0.35, "cotton_leaf_curl": 0.25}, top_sim=0.55, gemma="cond:water_shortage")
    d = disease.diagnose(leaf)
    assert d["status"] == "condition" and d["condition"] == "water_shortage" and d["candidates"] == []
    _fake(monkeypatch, {"blast": 0.8, "brown_spot": 0.1, "healthy": 0.1}, gemma="cond:old_leaves")   # models clearly say blast
    d = disease.diagnose(leaf)
    assert d["status"] == "uncertain" and d["condition"] == "old_leaves" and d["final"] is None
    _fake(monkeypatch, {"potato_early_blight": 0.55, "potato_late_blight": 0.28, "potato_healthy": 0.17}, gemma="potato_early_blight")
    assert disease.diagnose(leaf)["status"] == "uncertain"          # field-photo look-alike in second place: not sure
    for cid in disease._conditions()["conditions"]:
        c = disease.condition(cid)
        assert c["source"]["url"] and c["name_ta"] and not re.search(r"\d\s*(g|ml|kg|%)\b", c["care"])


def test_common_problem_answer_both_languages(fake_sections):
    from backend.app.ai import agent
    d = {"engine": "disease", "status": "condition", "condition": "water_shortage", "candidates": [], "crop": "maize", "crop_certain": True, "seen": "dry rolled leaves"}
    for lang, word in (("ta", "தண்ணீர் பற்றாக்குறை"), ("en", "Water shortage")):
        _, _, text, extra, src = agent.answer_photo({"slots": {}}, lang, d)
        assert word in text and "1551" in text and src
    assert "How to check in the field:" in text and "No pesticide names" in fake_sections[-1]
    _, _, text, _, _ = agent.answer_photo({"slots": {}}, "en", {**d, "status": "uncertain", "condition": "old_leaves",
                                                               "candidates": [{"pest_id": "blast"}, {"pest_id": "brown_spot"}], "crop": "rice"})
    assert "Old leaves drying naturally" in text


def test_typed_dry_leaf_question_finds_common_problem_pages():
    from backend.app.ai import answer
    hits, _, _ = answer.retrieve("my maize leaves are drying, no water for 10 days", "my maize leaves are drying, no water for 10 days", None)
    assert any(h["id"] == "condition:water_shortage" for h in hits)


def test_blurry_photo_asks_for_retake(tmp_path):
    Image.new("RGB", (640, 480), (90, 140, 70)).save(tmp_path / "flat.jpg")
    d = disease.diagnose(tmp_path / "flat.jpg")
    assert d["retake"] and d["status"] == "retake"


@pytest.fixture()
def fake_sections(monkeypatch):
    """Gemma's section writer, faked: one line per asked section, plus one line with an invented dose that must be dropped."""
    from backend.app.ai import llm
    calls = []

    def chat_json(messages, temperature=0.1, schema=None):
        calls.append(messages[0]["content"])
        keys = schema["required"]
        return {k: [f"{k} line from facts.", "Spray 999 ml per tank."] for k in keys}
    monkeypatch.setattr(llm, "chat_json", chat_json)
    return calls


def test_answer_sections_language_safety_and_no_dose(fake_sections):
    from backend.app.ai import agent
    d = {"engine": "disease", "status": "confident", "final": "tomato_late_blight", "candidates": [{"pest_id": "tomato_late_blight"}],
         "crop": "tomato", "crop_certain": True, "gemma_agrees": True, "seen": "brown patches", "confidence_level": "likely"}
    for lang, heads in (("ta", ["இது என்ன", "ஏன் வருகிறது", "இப்போது என்ன செய்ய வேண்டும்", "தடுப்பு முறை", "பாதுகாப்பும் உதவியும்"]),
                        ("en", ["What it is:", "Signs to look for:", "Why it happens:", "What to do now:", "Prevention:", "Safety and help:"])):
        facts, rules, text, extra, src = agent.answer_photo({"slots": {}}, lang, d)
        assert extra["template_only"] and extra["blocks"]
        assert all(h in text for h in heads), text                         # the answer is in labelled sections
        assert ("தக்காளி" in text) == (lang == "ta") and "1551" in text and src and src[0]["url"]
        assert "999" not in text                                            # an invented dose from the model is dropped
        assert not re.search(r"\d+\s*(g|ml|kg)\b", text)                    # never a dose
        assert "Phytophthora infestans" in text                             # scientific name kept in English
    assert "Write in simple spoken Tamil" in fake_sections[0]
    _, _, text, extra, _ = agent.answer_photo({"slots": {}}, "en", {**d, "status": "not_plant"})
    assert extra["template_only"] and "not look like" in text
    d2 = {**d, "status": "uncertain", "final": None, "candidates": [{"pest_id": "tomato_late_blight"}, {"pest_id": "tomato_early_blight"}]}
    _, _, text, extra, _ = agent.answer_photo({"slots": {}}, "en", d2)
    assert "may be" in text and "How to tell them apart:" in text and extra["photo_request"]
    assert "Do NOT name any chemical" in fake_sections[-1]


def test_photo_in_ask_uses_app_language_and_asks_nothing(monkeypatch, leaf):
    from backend.app.ai import llm, tts, agent
    monkeypatch.setattr(tts, "synth", lambda text, lang, name=None: None)
    monkeypatch.setattr(agent, "profile_defaults", lambda: {"crop": "paddy"})        # the farm's paddy must not steer a cotton photo
    monkeypatch.setattr(llm, "stream", lambda messages, **kw: iter(["- Leaves curl upward.\n", "- Remove infected plants.\n"]))
    monkeypatch.setattr(llm, "chat_json", lambda *a, **k: {})
    seen = {}

    def fake_diag(path, hint=None, **kw):
        seen["hint"] = hint
        return {"engine": "disease", "retake": False, "status": "confident", "final": "cotton_leaf_curl", "candidates": [{"pest_id": "cotton_leaf_curl"}],
                "crop": "cotton", "crop_certain": True, "gemma_agrees": True, "seen": "curled leaves", "confidence_level": "fairly_sure",
                "matches": [{"url": "/api/diseaserefs/x.jpg", "label": "cotton_leaf_curl"}]}
    monkeypatch.setattr(disease, "diagnose", fake_diag)
    monkeypatch.setattr(disease, "available", lambda: True)   # works on a fresh clone too (models/photos are downloaded, not in git)
    from backend.app.main import app
    with TestClient(app) as c:
        pid = c.post("/photos", files={"file": ("l.jpg", leaf.read_bytes(), "image/jpeg")}, data={"purpose": "ask"}).json()["id"]
        cid = c.post("/ask/chats", json={}).json()["id"]
        r = c.post(f"/ask/chats/{cid}/messages", json={"text": "என்ன நோய் இது?", "image_id": pid, "lang": "en"}).text
    evs = [(e.split("\n")[0][7:], json.loads(e.split("\ndata: ")[1])) for e in r.strip().split("\n\n") if e.startswith("event:")]
    names = [e for e, _ in evs]
    text = "".join(d["text"] for e, d in evs if e == "token")
    assert "question" not in names and names[-1] == "done"
    assert "Cotton leaf curl virus" in text and "1551" in text and not re.search(r"[\u0B80-\u0BFF]", text)   # English app → English answer
    assert seen["hint"] is None                                                                           # no crop named, no default paddy
    m = [d for e, d in evs if e == "matches"][0]
    assert m["photos"][0]["label"] == "Cotton leaf curl virus"
