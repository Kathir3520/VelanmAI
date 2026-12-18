"""Fixed sentences must come from ta.json / en.json (bot.*), never from Python code or the LLM."""
import json, re
from pathlib import Path
import pytest
from backend.app.texts import T, DIR

APP = Path(__file__).resolve().parents[1] / "app"
TA = re.compile(r"[\u0B80-\u0BFF]")


def _flat(d, pre=""):
    out = {}
    for k, v in d.items():
        out.update(_flat(v, f"{pre}{k}.") if isinstance(v, dict) else {f"{pre}{k}": v})
    return out


def test_same_bot_keys_in_both_languages():
    ta = _flat(json.loads((DIR / "ta.json").read_text())["bot"])
    en = _flat(json.loads((DIR / "en.json").read_text())["bot"])
    assert set(ta) == set(en)
    for k in ta:  # same {{placeholders}} in both
        assert set(re.findall(r"\{\{(\w+)\}\}", ta[k])) == set(re.findall(r"\{\{(\w+)\}\}", en[k])), k


def test_every_literal_key_used_in_code_exists():
    keys = set()
    for f in APP.rglob("*.py"):
        keys |= set(re.findall(r"""\bTP?\(\s*["'](bot\.[\w.]+)["']""", f.read_text()))
    assert len(keys) > 40
    for k in keys:
        T(k, "ta"); T(k, "en")


def test_no_tamil_sentences_left_in_python():
    """Tamil may appear in word-matching patterns and month names, but no sentence (ends with . or ?) may be written in code."""
    bad = []
    for f in APP.rglob("*.py"):
        for i, line in enumerate(f.read_text().splitlines(), 1):
            if "not shown to farmers" in line:
                continue
            for lit in re.findall(r'"([^"]*)"', line):
                if TA.search(lit) and re.search(r"[.?]\s*$", lit) and "|" not in lit:
                    bad.append(f"{f.name}:{i}: {lit[:50]}")
    assert not bad, bad


def test_dose_answer_written_by_code_without_llm(monkeypatch):
    from backend.app.ai import agent, llm
    monkeypatch.setattr(llm, "stream", lambda *a, **k: (_ for _ in ()).throw(AssertionError("LLM must not write dose answers")))
    st = {"slots": {"crop": "paddy", "pest": "leaf_folder", "acres": 2, "tank_l": 16}, "type": "dose"}
    facts, rules, text, extra, sources = agent.answer_dose(st, "ta")
    assert extra["template_only"] and extra["dose_cards"]
    assert "அளவுக் கோப்பை" in text and "காத்திருங்கள்" in text   # measuring cup + waiting period, from ta.json


def test_photo_disease_answer_head_and_safety_tail():
    from backend.app.ai import agent
    st = {"slots": {"crop": "paddy", "crop_age_days": 45}}
    diag = {"final": None, "candidates": [{"pest_id": "brown_spot"}], "matches": [], "seen": "spots", "index_loaded": False}
    facts, rules, fb, extra, src = agent.answer_disease(st, "ta", diag)
    assert extra["head"].startswith("புகைப்படத்தில்")
    assert "1551" in extra["tail"] and "5 நாள்" in extra["tail"]
    assert "Do NOT mention the photo" in rules
