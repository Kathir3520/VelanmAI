import json
from pathlib import Path

I18N = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n"

def keys(d, p=""):
    out = set()
    for k, v in d.items():
        out |= keys(v, f"{p}{k}.") if isinstance(v, dict) else {p + k}
    return out

def test_tamil_and_english_have_same_keys():
    ta = keys(json.loads((I18N / "ta.json").read_text()))
    en = keys(json.loads((I18N / "en.json").read_text()))
    assert ta - en == set(), f"only in ta: {ta - en}"
    assert en - ta == set(), f"only in en: {en - ta}"
