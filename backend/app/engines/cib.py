"""Official pesticide uses (CIB&RC "Major Uses of Pesticides", Govt of India) — lookup and per-acre / per-tank amounts.
Data: data/pesticides/cib_major_uses.csv made by backend/scripts/import_cib.py. Only rows that passed the import checks
(check = ok …) are used for amounts; "text_only" rows are shown exactly as printed; rejected rows are never used.
Plain code, no AI: every number comes from the official table; conversions are arithmetic only.
"""
import csv, math, re
from functools import lru_cache
from pathlib import Path

CSV = Path(__file__).resolve().parents[3] / "data" / "pesticides" / "cib_major_uses.csv"
HA_PER_ACRE = 0.4047
SOURCE_URL = "https://ppqs.gov.in/divisions/cib-rc/major-uses-of-pesticides"
USABLE = ("ok", "ok_unchecked", "ok_no_water")

# crop names as printed in the CIB tables → app crop key, English and Tamil names
CROPS = [
    ("rice", r"\b(rice|paddy)\b", "Rice (paddy)", "நெல்"), ("tomato", r"tomato", "Tomato", "தக்காளி"), ("brinjal", r"brinjal|egg ?plant", "Brinjal", "கத்தரி"),
    ("chilli", r"chill?i|capsicum|pepper", "Chilli", "மிளகாய்"), ("okra", r"okra|bhindi", "Okra (bhendi)", "வெண்டை"), ("cotton", r"cotton", "Cotton", "பருத்தி"),
    ("banana", r"banana", "Banana", "வாழை"), ("maize", r"maize|corn\b", "Maize", "மக்காச்சோளம்"), ("groundnut", r"groundnut|peanut", "Groundnut", "நிலக்கடலை"),
    ("sugarcane", r"sugarcane", "Sugarcane", "கரும்பு"), ("blackgram", r"black ?gram|urd", "Blackgram", "உளுந்து"), ("greengram", r"green ?gram|mung|moong", "Greengram", "பாசிப்பயறு"),
    ("redgram", r"red ?gram|pigeon ?pea|arhar|tur\b", "Redgram", "துவரை"), ("bengalgram", r"bengal ?gram|chick ?pea|gram\b", "Bengalgram", "கொண்டைக்கடலை"),
    ("cabbage", r"cabbage", "Cabbage", "முட்டைகோஸ்"), ("cauliflower", r"cauliflower", "Cauliflower", "காலிஃபிளவர்"), ("onion", r"onion", "Onion", "வெங்காயம்"),
    ("potato", r"potato", "Potato", "உருளைக்கிழங்கு"), ("mango", r"mango", "Mango", "மா"), ("coconut", r"coconut", "Coconut", "தென்னை"),
    ("grapes", r"grape", "Grapes", "திராட்சை"), ("soybean", r"soya?bean", "Soybean", "சோயாபீன்ஸ்"), ("wheat", r"wheat", "Wheat", "கோதுமை"),
    ("tea", r"\btea\b", "Tea", "தேயிலை"), ("cucumber", r"cucumber", "Cucumber", "வெள்ளரி"), ("bittergourd", r"bitter ?gourd", "Bitter gourd", "பாகற்காய்"),
    ("sorghum", r"sorghum|jowar", "Sorghum", "சோளம்"), ("ragi", r"ragi|finger millet", "Ragi", "கேழ்வரகு"), ("turmeric", r"turmeric", "Turmeric", "மஞ்சள்"),
]
# farmer words (Tamil / Tanglish / English) → crop key
CROP_WORDS = {"rice": ("நெல்", "paddy", "rice", "nel"), "tomato": ("தக்காளி", "tomato", "thakkali"), "brinjal": ("கத்தரி", "brinjal", "kathari"),
              "chilli": ("மிளகாய்", "chilli", "chili", "milagai", "capsicum"), "okra": ("வெண்டை", "okra", "bhindi", "vendai", "lady"),
              "cotton": ("பருத்தி", "cotton", "paruthi"), "banana": ("வாழை", "banana", "vazhai"), "maize": ("மக்காச்சோள", "maize", "corn", "makka"),
              "groundnut": ("நிலக்கடலை", "கடலை", "groundnut", "kadalai"), "sugarcane": ("கரும்பு", "sugarcane", "karumbu"),
              "blackgram": ("உளுந்து", "blackgram", "black gram", "ulundu"), "greengram": ("பாசிப்பயறு", "greengram", "green gram", "pasi payaru"),
              "redgram": ("துவரை", "redgram", "red gram", "thuvarai"), "cabbage": ("முட்டைகோஸ்", "cabbage"), "onion": ("வெங்காய", "onion", "vengayam"),
              "potato": ("உருளை", "potato"), "mango": ("மாம", "mango"), "coconut": ("தென்னை", "coconut", "thennai"), "cucumber": ("வெள்ளரி", "cucumber")}
ML_FORMS = {"EC", "SC", "SL", "EW", "OD", "SE", "CS", "ZC", "ME", "FS", "AS", "LF", "DC", "SS", "L", "OL", "UL"}


def crop_key(raw: str):
    t = (raw or "").lower()
    for key, rx, en, ta in CROPS:
        if re.search(rx, t):
            return key
    return None


def crop_name(key, lang):
    for k, _, en, ta in CROPS:
        if k == key:
            return ta if lang == "ta" else en
    return key


def crop_from_text(text: str):
    t = (text or "").lower()
    for key, words in CROP_WORDS.items():
        if any((w in text) if re.search(r"[\u0B80-\u0BFF]", w) else re.search(rf"\b{re.escape(w)}", t) for w in words):
            return key
    return None


def _f(x):
    try:
        return float(x) if x not in ("", None) else None
    except ValueError:
        return None


@lru_cache(maxsize=1)
def rows() -> tuple:
    if not CSV.exists():
        return ()
    out = []
    with open(CSV, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["check"].startswith("rejected"):
                continue
            for k in ("ai_min", "ai_max", "form_min", "form_max", "water_min", "water_max", "strength_pct"):
                r[k] = _f(r[k])
            r["waiting_days"] = int(r["waiting_days"]) if (r["waiting_days"] or "").isdigit() else None
            r["crop"] = crop_key(r["crop_raw"])
            out.append(r)
    return tuple(out)


def loaded() -> bool:
    return bool(rows())


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


@lru_cache(maxsize=1)
def chemicals() -> dict:
    """normalised name → official chemical name (longest names first when matching)."""
    out = {}
    for r in rows():
        n = r["chemical"].strip()
        if len(_norm(n)) >= 5:
            out.setdefault(_norm(n), n)
    return out


def match_chemical(text: str):
    """The official chemical named in the farmer's words or on a label (spelling-tolerant), or None."""
    from rapidfuzz import fuzz, process
    t = _norm(text)
    for key in sorted(chemicals(), key=len, reverse=True):
        if t and key in t:
            return chemicals()[key]
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z\-]{5,}", text or "")]
    for w in words:
        m = process.extractOne(_norm(w), list(chemicals()), scorer=fuzz.ratio, score_cutoff=85)
        if m:
            return chemicals()[m[0]]
    # Tamil script: the official table is English only, so compare consonant sounds (மோனோகுரோட்டோபாஸ் = m n k r t p s = Monocrotophos)
    skels = _skeletons()
    ta = re.findall(r"[\u0B80-\u0BFF]{3,}", text or "")
    for a, b in zip(ta, ta[1:]):                                # two-word names (எமாமெக்டின் பென்சோயேட்): exact sounds only
        s = skel_ta(a + b)
        if len(s) >= 7 and s in skels:
            return skels[s]
    for w in ta:
        s = skel_ta(w)
        if len(s) in (4, 5) and s in skels and len(w) >= 7 and _first_vowel_ta(w) == _first_vowel_en(skels[s]):
            return skels[s]                                     # short names (பிப்ரோனில் = prnl): exact sounds + same first vowel
        if len(s) < 6:
            continue
        m = process.extractOne(s, [k for k in skels if len(k) >= 6], scorer=fuzz.ratio, score_cutoff=88)
        if m:
            return skels[m[0]]
    return None


# Tamil script has one letter for k/g, t/d, p/b/f, s/c/ch/j, so both sides are reduced to the same consonant skeleton.
TA_CONS = {"க": "k", "ங": "n", "ச": "s", "ஞ": "n", "ட": "t", "ண": "n", "த": "t", "ந": "n", "ப": "p", "ம": "m", "ய": "", "ர": "r",
           "ல": "l", "வ": "v", "ழ": "l", "ள": "l", "ற": "r", "ன": "n", "ஜ": "s", "ஷ": "s", "ஸ": "s", "ஹ": "", "ஃ": ""}


TA_VOWEL = {"அ": "a", "ஆ": "a", "இ": "i", "ஈ": "i", "ஐ": "i", "உ": "u", "ஊ": "u", "எ": "e", "ஏ": "e", "ஒ": "o", "ஓ": "o", "ஔ": "o",
            "ா": "a", "ி": "i", "ீ": "i", "ை": "i", "ு": "u", "ூ": "u", "ெ": "e", "ே": "e", "ொ": "o", "ோ": "o", "ௌ": "o"}


def _first_vowel_ta(word):
    """'-' + vowel when the word starts with a vowel letter, else the vowel after the first consonant (inherent 'a' if none)."""
    if word and word[0] in TA_VOWEL:
        return "-" + TA_VOWEL[word[0]]
    nxt = word[1:2]
    return TA_VOWEL.get(nxt, "" if nxt == "்" else "a")


def _first_vowel_en(name):
    n = (name or "").lower()
    if n[:1] in "aeiou":
        return "-" + n[0]
    m = re.search(r"[aeiouy]", n[1:])
    return {"y": "i"}.get(m.group(0), m.group(0)) if m else ""


def _collapse(s):
    return re.sub(r"(.)\1+", r"\1", s)


def skel_ta(word):
    return _collapse("".join(TA_CONS.get(ch, "") for ch in word))


def skel_en(name):
    s = (name or "").lower()
    s = re.sub(r"ch(?=[lr])", "k", s)                       # chlor-, chrys- : k
    s = re.sub(r"ph", "p", s)
    s = re.sub(r"c(?=[eiy])", "s", s)                       # acetamiprid, cyper- : s
    s = s.replace("x", "ks").replace("q", "k")
    for a, b in (("c", "k"), ("g", "k"), ("b", "p"), ("f", "p"), ("d", "t"), ("j", "s"), ("z", "s"), ("w", "v")):
        s = s.replace(a, b)
    s = re.sub(r"[^a-z]", "", s)
    s = re.sub(r"[aeiouyh]", "", s)
    return _collapse(s)


@lru_cache(maxsize=1)
def _skeletons() -> dict:
    out = {}
    for n in chemicals().values():
        if "+" not in n and len(skel_en(n)) >= 4:          # single chemicals only; mixtures are named in English on the label
            out.setdefault(skel_en(n), n)
    return out


def uses(chemical=None, crop=None, pest_words=None, strength=None, formulation=None):
    """Approved uses, filtered. strength / formulation (from a label) narrow to that exact product when it exists."""
    rs = [r for r in rows() if (not chemical or _norm(r["chemical"]) == _norm(chemical)) and (not crop or r["crop"] == crop)]
    if strength and rs:
        same = [r for r in rs if r["strength_pct"] and abs(r["strength_pct"] - strength) < 0.05]
        rs = same or rs
    if formulation and rs:
        same = [r for r in rs if (r["formulation"] or "").upper() == formulation.upper()]
        rs = same or rs
    if pest_words:
        words = [w for w in re.findall(r"[a-z]{3,}", pest_words.lower()) if w not in ("and", "the", "for", "how", "much", "what", "use", "spray", "with")]
        scored = [(sum(w in r["pest"].lower() for w in words), r) for r in rs]
        best = max((s for s, _ in scored), default=0)
        if best:
            rs = [r for s, r in scored if s == best]
    return rs


def amounts(r, acres=1.0, tank_l=15.0):
    """Per acre and per tank from one official row. Ranges: the table range is shown; the tank amount uses the minimum dose and
    the minimum water (same rule as the rice dose engine). None when the row has no water volume (not a tank spray)."""
    unit = "ml" if (r["formulation"] or "").upper() in ML_FORMS else "g"
    lo, hi = r["form_min"], r["form_max"]
    if lo is None:
        return None
    out = {"unit": unit, "per_acre_min": round(lo * HA_PER_ACRE * acres, 1), "per_acre_max": round(hi * HA_PER_ACRE * acres, 1),
           "per_ha_min": lo, "per_ha_max": hi, "acres": acres, "tank_l": tank_l}
    if r["water_min"]:
        out["water_per_acre"] = round(r["water_min"] * HA_PER_ACRE * acres)
        out["per_tank"] = round(lo / r["water_min"] * tank_l, 1)
        out["tanks"] = math.ceil(round(r["water_min"] * HA_PER_ACRE * acres / tank_l, 6))
    return out


def is_bio(r):
    return r["kind"].startswith("bio")
