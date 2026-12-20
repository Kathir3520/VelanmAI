"""Interpreter: messy Tamil / Tanglish / English -> standard text + slots (JSON). Code fallbacks for numbers and names."""
import re
from .. import refdata
from . import llm, glossary

TYPES = ["dose", "disease", "fertiliser", "when_to_spray", "price", "scheme", "general", "greeting"]
TA_RE = re.compile(r"[஀-௿]")
TANGLISH = {"enna", "epdi", "eppadi", "evlo", "evvalavu", "marunthu", "marundhu", "nellu", "nel", "payir", "pochi", "poochi", "adikanum",
            "adikkanum", "panna", "pannanum", "irukku", "illa", "sollunga", "ethana", "yeppo", "eppo", "vayal", "urakku", "uram", "acre",
            "tankku", "ku", "la", "kitta", "venum", "vendum", "puzhu"}

SCHEMA = {
    "type": "object",
    "properties": {
        "lang": {"type": "string", "enum": ["ta", "en"]},
        "english_query": {"type": "string"},
        "type": {"type": "string", "enum": TYPES},
        "crop": {"type": ["string", "null"]},
        "pest": {"type": ["string", "null"]},
        "chemical": {"type": ["string", "null"]},
        "acres": {"type": ["number", "null"]},
        "tank_l": {"type": ["number", "null"]},
        "crop_age_days": {"type": ["number", "null"]},
        "place": {"type": ["string", "null"]},
        "symptoms": {"type": ["string", "null"]},
    },
    "required": ["lang", "english_query", "type"],
}


def detect_lang(text: str) -> str:
    if TA_RE.search(text):
        return "ta"
    words = set(re.findall(r"[a-z]+", text.lower()))
    return "ta" if len(words & TANGLISH) >= 1 and not ({"the", "is", "what", "how", "my"} & words and len(words & TANGLISH) < 2) else "en"


def crop_ids():
    return sorted({r["crop_id"] for r in refdata.rows("crops")})


def match_crop(text: str):
    t = text.lower()
    for r in refdata.rows("crops"):
        if r["name_en"].lower() in t or r["name_ta"] in text or r["crop_id"] in t:
            return r["crop_id"]
    if re.search(r"\bnel+u?\b|நெல்லு|அரிசி|rice", t):
        return "paddy"
    return None


def ta_norm(x: str) -> str:
    """Spelling-tolerant form: no spaces, doubled Tamil consonants at word joins collapsed (இலைச் சுருட்டுப் புழு == இலை சுருட்டு புழு)."""  # not shown to farmers
    x = re.sub(r"\s+", "", x.lower())
    return re.sub(r"([\u0b95-\u0bb9])\u0bcd(?=\1)", "", x).replace("\u0bcd", "")


def match_pest(text: str):
    t = text.lower()
    tn = ta_norm(text)
    best = None
    for p in refdata.rows("pests"):
        if p["type"] == "healthy":
            continue
        names = [p["name_en"].lower(), p["name_ta"], p["pest_id"].replace("_", " ")] + [n.lower() for n in (p.get("local_names") or [])]
        for n in names:
            if n and (n in t or n in text or (len(ta_norm(n)) >= 4 and ta_norm(n) in tn)):
                if not best or len(n) > best[1]:
                    best = (p["pest_id"], len(n))
    return best[0] if best else None


def match_chemical(text: str):
    t = text.lower()
    for r in refdata.rows("pesticide_use"):
        if r["chemical"].lower() in t or (r.get("chemical_ta") and r["chemical_ta"] in text):
            return r["chemical"]
    # Tamil spellings vary (ட்ரைசைக்ளசோல் / டிரைசைக்ளசோல்): fuzzy match each Tamil word against the Tamil names
    from rapidfuzz import fuzz
    words = [w for w in re.findall(r"[\u0B80-\u0BFF]{5,}", text)]
    best = None
    for r in refdata.rows("pesticide_use"):
        ta = (r.get("chemical_ta") or "").split(" (")[0].split()[0] if r.get("chemical_ta") else ""
        if len(ta) < 5:
            continue
        for w in words:
            sc = fuzz.ratio(ta_norm(w), ta_norm(ta))
            if sc >= 75 and (not best or sc > best[0]):
                best = (sc, r["chemical"])
    return best[1] if best else None


def parse_number_for(slot: str, text: str):
    m = re.search(r"\d+(?:\.\d+)?", text)
    words = {"அரை": 0.5, "ஒன்றரை": 1.5, "ஒரு": 1, "ஒன்று": 1, "இரண்டு": 2, "ரெண்டு": 2, "மூன்று": 3, "மூணு": 3, "நான்கு": 4, "நாலு": 4,
             "ஐந்து": 5, "அஞ்சு": 5, "பத்து": 10, "half": 0.5, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10}
    if m:
        return float(m.group(0))
    for w, n in words.items():
        if w in text.lower():
            return float(n)
    return None


NUM_WORDS = {"அரை": 0.5, "ஒன்றரை": 1.5, "இரண்டரை": 2.5, "ரெண்டரை": 2.5, "ஒரு": 1, "ஒன்று": 1, "ஒண்ணு": 1, "இரண்டு": 2, "ரெண்டு": 2,
             "மூன்று": 3, "மூணு": 3, "நான்கு": 4, "நாலு": 4, "ஐந்து": 5, "அஞ்சு": 5, "ஆறு": 6, "பத்து": 10, "பதினைந்து": 15, "பதினாறு": 16,
             "இருபது": 20, "half": 0.5, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "fifteen": 15, "sixteen": 16, "twenty": 20,
             "rendu": 2, "moonu": 3, "naalu": 4, "anju": 5, "pathu": 10}


def words_to_digits(text: str) -> str:
    for w in sorted(NUM_WORDS, key=len, reverse=True):
        text = re.sub(rf"(?<![\w\u0B80-\u0BFF]){w}(?=\s)", str(NUM_WORDS[w]).rstrip("0").rstrip(".") if NUM_WORDS[w] % 1 else str(int(NUM_WORDS[w])), text, flags=re.I)
    return text


def code_slots(text: str) -> dict:
    """Cheap extraction without the LLM (used to cross-check / fill gaps)."""
    out = {"crop": match_crop(text), "pest": match_pest(text), "chemical": match_chemical(text)}
    text = words_to_digits(text)
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:acres?|ஏக்கர்|ஏக்ரா|ஏக்கரு)", text, re.I)
    if m:
        out["acres"] = float(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:l\b|litre|liter|லிட்டர்|லி\b)", text, re.I)
    if m:
        out["tank_l"] = float(m.group(1))
    m = re.search(r"(\d+)\s*(?:days?|நாள்)", text, re.I)
    if m:
        out["crop_age_days"] = float(m.group(1))
    return {k: v for k, v in out.items() if v is not None}


QUICK = [
    ("price", re.compile(r"விலை|ரேட்|\brate\b|\bprice\b|\bvilai\b|மார்க்கெட்", re.I)),
    ("when_to_spray", re.compile(r"(எப்போ|எப்ப|எப்பொழுது|when|eppo|can i|இன்னைக்கு|இன்று|today).*(அடிக்க|தெளிக்க|spray)|(spray|அடிக்க|தெளிக்க).*(எப்போ|எப்ப|when|today|இன்று|இன்னைக்கு)", re.I)),
]


DOSE_RX = re.compile(r"மருந்து|பூச்சிக்கொல்லி|பூஞ்சைக்கொல்லி|எவ்வளவு|எவ்ளோ|எவ்ளவு|அளவு|\bdose\b|how much|evlo|marunthu", re.I)
FERT_RX = re.compile(r"யூரியா|உரம்|பொட்டாஷ்|டிஏபி|\burea\b|fertili[sz]er|\bdap\b|potash|\bmop\b", re.I)


CHEM_HINT = re.compile(r"[a-z]{3,}(phos|fos|thrin|zole|carb|fen|mide|cide|zeb|prid|ram|sulf|xam|ate)\b|பாஸ்|ஃபாஸ்|த்ரின்|சோல்|கார்ப்|மைடு|சைடு|பிரிட்|சல்ஃப", re.I)


def quick(text: str):
    """Very clear questions are understood by code alone (no LLM wait):
    price, spray time, and dose / fertiliser questions where code can already see the pest or fertiliser word."""
    if len(text.split()) > 14:
        return None
    fixed, fixes = glossary.correct(text)
    cs = code_slots(fixed)
    base = {"lang": "ta" if TA_RE.search(text) else detect_lang(text), "standard_text": fixed, "english_query": fixed,
            "pest": None, "chemical": None, "acres": None, "tank_l": None, "crop_age_days": None,
            "place": None, "symptoms": None, "corrections": fixes, "quick": True}
    if CHEM_HINT.search(fixed) and not cs.get("chemical"):
        return None  # looks like a chemical name the code does not know (maybe a banned one): let the full interpreter read it
    if cs.get("pest") and DOSE_RX.search(fixed) and not FERT_RX.search(fixed):
        return {**base, **cs, "type": "dose"}
    if FERT_RX.search(fixed) and not cs.get("pest") and not cs.get("chemical"):
        return {**base, **{k: v for k, v in cs.items() if k in ("crop", "acres", "crop_age_days")}, "type": "fertiliser"}
    if len(text.split()) > 8:
        return None
    for typ, rx in QUICK:
        if rx.search(fixed):
            if typ == "when_to_spray" and re.search(r"எவ்ளோ|எவ்வளவு|how much|அளவு", fixed, re.I):
                return None  # that is a dose question
            return {**base, "crop": cs.get("crop"), "type": typ}
    return None


def needs_llm(text: str, context: dict | None = None) -> bool:
    """True when interpret() will have to wait for Gemma (the code-only quick path cannot read it)."""
    return bool(context) or quick(text) is None


def interpret(text: str, context: dict | None = None) -> dict:
    if not context:
        q = quick(text)
        if q:
            return q
    fixed, fixes = glossary.correct(text)
    gl = glossary.relevant(text)
    pests = [f"{p['pest_id']} = {p['name_en']} / {p['name_ta']} / {', '.join(p.get('local_names') or [])}" for p in refdata.rows("pests") if p["type"] != "healthy"]
    sys = (
        "You convert a farmer's message (Tamil, Tanglish or English, often spoken and messy) into JSON.\n"
        "lang: 'ta' if the farmer wrote Tamil or Tanglish (Tamil in English letters), else 'en'.\n"
        "english_query: a short English search query for the farming question.\n"
        "type: dose (how much pesticide/medicine to use), disease (crop looks sick, identify problem), fertiliser (fertiliser/urea amount or timing), "
        "when_to_spray (is it OK to spray / weather for spraying), price (market rate), scheme (government scheme/subsidy/insurance), general, greeting.\n"
        f"crop: one of {crop_ids()} or null. pest: one of these ids or null:\n" + "\n".join(pests) + "\n"
        "chemical: pesticide product/chemical name if mentioned, else null. acres, tank_l (litres), crop_age_days: numbers if said, else null. "
        "place: village/town if said. symptoms: short English description of symptoms if described.\n"
        "Never guess values that were not said. Use null.\n"
    )
    # The system text stays the same on every call, so Ollama reuses its cached work; what changes goes in the user message.
    user = (("Local words: " + "; ".join(f"{g['local_term']} = {g['standard_ta']} ({g['english']})" for g in gl) + "\n" if gl else "")
            + (f"Conversation so far (for context): {context}\n" if context else "") + f"Farmer's message: {fixed}")
    try:
        out = llm.chat_json([{"role": "system", "content": sys}, {"role": "user", "content": user}], schema=SCHEMA)
    except Exception:
        out = {}
    out = out or {}
    out.setdefault("lang", detect_lang(text))
    if TA_RE.search(text):
        out["lang"] = "ta"
    out.setdefault("standard_text", fixed)
    out.setdefault("english_query", fixed)
    if out.get("type") not in TYPES:
        out["type"] = "general"
    # Code cross-check: values the code can see in the text win; values the text does not contain are dropped.
    cs = code_slots(fixed)
    digits = words_to_digits(fixed)
    for k in ("acres", "tank_l", "crop_age_days"):
        v = out.get(k)
        if v is not None and str(v).rstrip("0").rstrip(".") not in re.sub(r"(\d)\.0\b", r"\1", digits) and k not in cs:
            out[k] = None
        if k in cs:
            out[k] = cs[k]
    valid_pests = {p["pest_id"] for p in refdata.rows("pests")}
    if out.get("pest") not in valid_pests:
        out["pest"] = None
    for k in ("crop", "pest", "chemical"):
        if cs.get(k):
            out[k] = cs[k]
    if out.get("crop") not in crop_ids():
        out["crop"] = None
    out["corrections"] = fixes
    return out


# ---------------------------------------------------------------- Round 3: code-only routing (no Gemma call before the answer)
NO_CHEM_RX = re.compile(r"இல்லாமல்|இல்லாம|without|no chemical|organic|இயற்கை|உயிரியல்|bio\b|natural", re.I)
AMOUNT_RX = re.compile(r"எவ்வளவு|எவ்ளோ|எவ்ளவு|எத்தனை|அளவு|how much|how many|evlo|\bkg\b|கிலோ|per tank|டேங்க", re.I)
CHEM_WORD = re.compile(r"\b([a-z]{3,}(?:phos|fos|thrin|zole|carb|fen|mide|cide|zeb|prid|ram|sulf|xam|ate))\b", re.I)
PROBLEM_RX = re.compile(r"மஞ்சள|புள்ளி|காய்ந்|காய்ஞ்|கருக|வாடி|வாடு|அழுக|ஓட்டை|துளை|பூச்சி|புழு|நோய|சுருண்|சுருட்ட|வெள்ளை|பழுப்ப|"
                        r"yellow|spot|dry|drying|wilt|rot|hole|insect|pest|worm|disease|curl|white|brown|dying|damage|problem", re.I)


def route(text: str) -> dict:
    """Decide by code what kind of message this is. Only dose / fertiliser / price / spray-time need data tools;
    everything else is answered by search + one Gemma call. Returns the same shape as quick()."""
    lang = "ta" if TA_RE.search(text) else detect_lang(text)
    fixed, fixes = glossary.correct(text) if lang == "ta" else (text, [])  # glossary = Tamil / Tanglish words only
    cs = code_slots(fixed)
    base = {"lang": lang, "standard_text": fixed, "english_query": fixed, "pest": None, "chemical": None, "acres": None, "tank_l": None,
            "crop_age_days": None, "place": None, "symptoms": None, "corrections": fixes, "crop": None}
    no_chem = bool(NO_CHEM_RX.search(fixed))
    chem = cs.get("chemical")
    if not chem and not no_chem:
        m = CHEM_WORD.search(fixed)
        if m and AMOUNT_RX.search(fixed):
            chem = m.group(1).capitalize()  # a product the data does not list: the dose engine says it is not approved
    if not no_chem and (chem or cs.get("pest")) and (DOSE_RX.search(fixed) or AMOUNT_RX.search(fixed)) and not FERT_RX.search(fixed):
        return {**base, **cs, "chemical": chem, "type": "dose"}
    if FERT_RX.search(fixed) and AMOUNT_RX.search(fixed) and not cs.get("pest") and not chem:
        return {**base, **{k: v for k, v in cs.items() if k in ("crop", "acres", "crop_age_days")}, "type": "fertiliser"}
    for typ, rx in QUICK:
        if rx.search(fixed) and len(text.split()) <= 12:
            if typ == "when_to_spray" and AMOUNT_RX.search(fixed):
                break
            return {**base, "crop": cs.get("crop"), "type": typ}
    from . import weather_answer
    if weather_answer.is_weather_question(fixed) and not PROBLEM_RX.search(fixed):
        return {**base, "crop": cs.get("crop"), "type": "weather"}  # live forecast, written by code
    problem = bool(PROBLEM_RX.search(fixed)) and not re.search(r"என்றால் என்ன|என்ன நோய் இது|what is|explain", fixed, re.I)
    return {**base, **{k: v for k, v in cs.items() if k in ("crop", "pest")}, "type": "general", "problem": problem}
