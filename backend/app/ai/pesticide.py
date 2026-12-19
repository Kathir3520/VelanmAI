"""Pesticide questions in Ask, answered ONLY from the official CIB&RC "Major Uses of Pesticides" table (engines/cib.py).

  "what is this / how much / what is it used for" + a label photo  → the product's approved uses (crop, pest, dose, water, waiting days)
  "how much Chlorantraniliprole for tomato fruit borer?"            → that product for that crop (+ per acre / per tank)
  "what to spray for fruit borer in tomato?"                         → approved products for that crop + pest (bio first)
Every number is written by code from the table (per hectare → per acre → per tank is arithmetic). A crop the product is NOT
approved for is said clearly. Nothing here comes from the AI.
"""
import re
from ..engines import cib
from ..texts import T

# farmer words (Tamil / Tanglish) → English pest words used in the CIB tables
TA_PEST = [(r"காய்ப்புழு|kaai puzhu|kai puzhu", "fruit borer"), (r"தண்டு ?த்?துளைப்பான்|தண்டுப்புழு", "stem borer"), (r"குருத்து", "shoot borer stem borer"),
           (r"இலை ?ச்?சுருட்டு", "leaf folder"), (r"அசுவினி|asuvini", "aphid"), (r"வெள்ளை ?ஈ|vellai ee", "whitefly"), (r"இலைப்பேன்|பேன்", "thrips"),
           (r"தத்துப்பூச்சி|தத்துப் பூச்சி", "jassid leafhopper"), (r"புகையான்", "brown plant hopper"), (r"சிலந்தி", "mite"), (r"படைப்புழு", "armyworm"),
           (r"கரையான்", "termite"), (r"மாவுப்பூச்சி", "mealybug"), (r"நூற்புழு", "nematode"), (r"கம்பளிப்புழு", "caterpillar"),
           (r"புழு|puzhu", "caterpillar borer"), (r"குலை ?நோய்", "blast"), (r"இலைப்புள்ளி|புள்ளி", "leaf spot"), (r"கருகல்", "blight"),
           (r"அடிச்சாம்பல்", "downy mildew"), (r"சாம்பல் ?நோய்", "powdery mildew"), (r"வாடல்", "wilt"), (r"அழுகல்", "rot"), (r"துரு", "rust")]
AMOUNT_RX = re.compile(r"எவ்வளவு|எவ்ளோ|அளவு|how much|dose|dosage|per tank|டேங்க|evlo|எத்தனை", re.I)
USE_RX = re.compile(r"எதுக்கு|எதற்கு|எதுக்கு பயன்|பயன்பாடு|what (is it|is this)|what for|used for|use of|how to use|எப்படி பயன்படுத்த|என்ன செய்ய|what to do with", re.I)
SPRAY_RX = re.compile(r"என்ன மருந்து|எந்த மருந்து|மருந்து|spray|pesticide|insecticide|fungicide|what to (spray|use|apply)|which (medicine|chemical)|marunthu", re.I)
MAX_LINES = 5


GENERIC = set("my the and for how much what which should can use using spray sprayed medicine chemical pesticide insecticide fungicide dose dosage "
              "per tank acre acres leaf leaves plant plants crop field give apply need want this that with about there have has are tell please "
              "litre liter water when best good".split())


def pest_words(text):
    words = [en for rx, en in TA_PEST if re.search(rx, text or "", re.I)]
    eng = [w for w in re.findall(r"[A-Za-z]{3,}", text or "") if w.lower() not in GENERIC and not cib.crop_from_text(w)]
    return " ".join(words + eng).strip()


def wants_pesticide(text: str, crop_hint=None) -> dict | None:
    """Code routing for pesticide questions. Returns {chemical, crop, pest} or None (then Ask answers as before).
    A product named in the words → that product. No product, but a crop + 'what to spray / how much' + a pest the
    official table lists for that crop → the approved products for it."""
    if not cib.loaded() or not text:
        return None
    chem = cib.match_chemical(text)
    crop = cib.crop_from_text(text) or crop_hint
    pw = pest_words(text)
    if chem:
        return {"chemical": chem, "crop": crop, "pest": pw}
    if crop and pw and (AMOUNT_RX.search(text) or SPRAY_RX.search(text)):
        rs = cib.uses(crop=crop, pest_words=pw)
        if rs and len(rs) < len(cib.uses(crop=crop)):   # the pest words really narrowed it down
            return {"chemical": None, "crop": crop, "pest": pw}
    return None


def label_strength(label):
    m = re.search(r"(\d+(?:\.\d+)?)", (label or {}).get("strength") or "")
    return float(m.group(1)) if m else None


def _fmt(n):
    return str(int(n)) if float(n) == int(float(n)) else f"{n:g}"


def _amount_text(a, lang):
    u = T(f"bot.unit.{a['unit']}", lang)
    rng = _fmt(a["per_acre_min"]) if a["per_acre_min"] == a["per_acre_max"] else f"{_fmt(a['per_acre_min'])}–{_fmt(a['per_acre_max'])}"
    return f"{rng} {u}"


def use_line(r, lang, acres=1.0, tank_l=15.0):
    """One approved use as a sentence (official numbers; per acre by arithmetic)."""
    crop = cib.crop_name(r["crop"], lang) if r["crop"] else r["crop_raw"]
    wait = (T("bot.pest.wait", lang, n=r["waiting_days"]) if r["waiting_days"] is not None
            else T("bot.pest.waitText", lang, text=r["waiting_text"]) if r["waiting_text"] not in ("", "-", "–") else T("bot.pest.waitUnknown", lang))
    a = cib.amounts(r, 1.0, tank_l) if r["check"].startswith("ok") else None   # the official use, always per 1 acre
    if not a:
        return T("bot.pest.lineAsPrinted", lang, crop=crop, pest=r["pest"], dose=r["dose_text"], wait=wait)
    water = T("bot.pest.inWater", lang, n=a["water_per_acre"]) if a.get("water_per_acre") else ""
    return T("bot.pest.line", lang, crop=crop, pest=r["pest"], amount=_amount_text(a, lang), water=water, wait=wait)


def answer(lang, chemical=None, crop=None, pest=None, label=None, acres=None, tank_l=None):
    """Returns (text, sources). The text is in sections (headings from bot.sec.*), every number from the official table."""
    from .agent import layout
    acres_v, tank_v = float(acres or 1), float(tank_l or 15)
    src = [{"title": f"CIB&RC Major Uses of Pesticides (as on {cib_as_on()})", "url": cib.SOURCE_URL, "verified": True}]
    strength = (label or {}).get("strength_pct")
    form = (label or {}).get("formulation")
    if chemical:
        all_rows = cib.uses(chemical, strength=strength, formulation=form)
        if not all_rows:
            return layout([("what", [T("bot.pest.notListed", lang, name=chemical)]), ("help", [T("bot.pest.askOfficer", lang)])], lang), src
        product = all_rows[0]["product"]
        kind = T(f"bot.pest.kind.{all_rows[0]['kind']}", lang)
        rs = cib.uses(chemical, crop=crop, pest_words=pest, strength=strength, formulation=form) if crop else all_rows
        what = [T("bot.pest.product", lang, product=product, kind=kind)]
        if label and label.get("chemical_raw") and cib._norm(label["chemical_raw"]) != cib._norm(chemical):
            what.append(T("bot.pest.labelRead", lang, raw=label["chemical_raw"]))
        if crop and not rs:
            crops = sorted({cib.crop_name(r["crop"], lang) if r["crop"] else r["crop_raw"] for r in all_rows})[:8]
            return layout([("what", what), ("notApproved", [T("bot.pest.notForCrop", lang, product=product, crop=cib.crop_name(crop, lang)),
                                                            T("bot.pest.approvedCrops", lang, crops=", ".join(crops))]),
                           ("help", [T("bot.pest.askOfficer", lang)])], lang), src
        rs = sorted(rs, key=lambda r: (not r["check"].startswith("ok"), r["product"] != product, r["crop"] or "zz"))
        many = len({r["product"] for r in rs[:MAX_LINES]}) > 1   # same chemical, different strengths: name the product on every line
        lines = [T("bot.pest.productLine", lang, product=r["product"], use=use_line(r, lang, acres_v, tank_v)) if many else use_line(r, lang, acres_v, tank_v)
                 for r in rs[:MAX_LINES]]
        if many:
            what = [T("bot.pest.manyProducts", lang, name=chemical, kind=kind)] + what[1:]
        if len(rs) > MAX_LINES:
            lines.append(T("bot.pest.more", lang, n=len(rs) - MAX_LINES))
        blocks = [("what", what), ("uses", lines)]
        one = [r for r in rs if r["check"].startswith("ok") and r["water_min"]]
        if crop and one:
            a = cib.amounts(one[0], acres_v, tank_v)
            blocks.append(("field", [T("bot.pest.tank", lang, tank=_fmt(tank_v), amount=_fmt(a["per_tank"]), unit=T(f"bot.unit.{a['unit']}", lang),
                                       tanks=a["tanks"], acres=_fmt(acres_v), total=_fmt(a["per_acre_min"]),
                                       acre_word=T("bot.pest.acre" if acres_v == 1 else "bot.pest.acres", lang), crop=cib.crop_name(crop, lang), pest=one[0]["pest"], product=one[0]["product"]),
                                     T("bot.pest.defaults", lang) if not (acres and tank_l) else T("bot.pest.checkMatch", lang)]))
        blocks.append(("help", safety(lang, rs)))
        return layout(blocks, lang), src
    # no product named: approved products for this crop + pest
    rs = cib.uses(crop=crop, pest_words=pest)
    if not rs or not pest:
        return layout([("what", [T("bot.pest.noMatch", lang, crop=cib.crop_name(crop, lang))]), ("help", [T("bot.pest.askOfficer", lang)])], lang), src
    rs = sorted(rs, key=lambda r: (not cib.is_bio(r), not r["check"].startswith("ok"), r["product"]))
    seen, pick = set(), []
    for r in rs:
        if r["product"] not in seen:
            seen.add(r["product"]); pick.append(r)
    lines = [T("bot.pest.productLine", lang, product=r["product"], use=use_line(r, lang, acres_v, tank_v)) for r in pick[:MAX_LINES]]
    blocks = [("what", [T("bot.pest.forPest", lang, crop=cib.crop_name(crop, lang), pest=pick[0]["pest"])]),
              ("now", [T("bot.pest.firstNonChem", lang)]), ("options", lines), ("help", safety(lang, pick))]
    return layout(blocks, lang), src


def safety(lang, rs):
    out = [T("bot.ask.measuringCup", lang), T("bot.pest.noMix", lang), T("bot.pest.protect", lang)]
    pages = sorted({r["page"] for r in rs[:MAX_LINES]})[:4]
    out.append(T("bot.pest.reference", lang, date=cib_as_on(), pages=", ".join(pages)))
    return out


def cib_as_on():
    return "30.09.2026"
