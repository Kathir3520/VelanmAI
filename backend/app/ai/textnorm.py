"""Make text speakable for MMS-TTS: numbers -> words, Latin words -> Tamil letters (Tamil voice only reads Tamil script)."""
import re

ONES = ["பூஜ்ஜியம்", "ஒன்று", "இரண்டு", "மூன்று", "நான்கு", "ஐந்து", "ஆறு", "ஏழு", "எட்டு", "ஒன்பது", "பத்து",
        "பதினொன்று", "பன்னிரண்டு", "பதிமூன்று", "பதினான்கு", "பதினைந்து", "பதினாறு", "பதினேழு", "பதினெட்டு", "பத்தொன்பது"]
TENS = {2: ("இருபது", "இருபத்து"), 3: ("முப்பது", "முப்பத்து"), 4: ("நாற்பது", "நாற்பத்து"), 5: ("ஐம்பது", "ஐம்பத்து"),
        6: ("அறுபது", "அறுபத்து"), 7: ("எழுபது", "எழுபத்து"), 8: ("எண்பது", "எண்பத்து"), 9: ("தொண்ணூறு", "தொண்ணூற்று")}
HUND = {1: ("நூறு", "நூற்று"), 2: ("இருநூறு", "இருநூற்று"), 3: ("முன்னூறு", "முன்னூற்று"), 4: ("நானூறு", "நானூற்று"),
        5: ("ஐநூறு", "ஐநூற்று"), 6: ("அறுநூறு", "அறுநூற்று"), 7: ("எழுநூறு", "எழுநூற்று"), 8: ("எண்ணூறு", "எண்ணூற்று"),
        9: ("தொள்ளாயிரம்", "தொள்ளாயிரத்து")}


def ta_int(n: int) -> str:
    if n < 20:
        return ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return TENS[t][0] if o == 0 else f"{TENS[t][1]} {ONES[o]}"
    if n < 1000:
        h, r = divmod(n, 100)
        return HUND[h][0] if r == 0 else f"{HUND[h][1]} {ta_int(r)}"
    if n < 100000:
        th, r = divmod(n, 1000)
        head = "ஆயிரம்" if th == 1 else f"{ta_int(th)} ஆயிரம்"
        return head if r == 0 else f"{head[:-2]}த்து {ta_int(r)}" if head.endswith("ம்") else f"{head} {ta_int(r)}"
    lakh, r = divmod(n, 100000)
    head = f"{ta_int(lakh)} லட்சம்"
    return head if r == 0 else f"{head} {ta_int(r)}"


EN_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
EN_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def en_int(n: int) -> str:
    if n < 20:
        return EN_ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return EN_TENS[t] + ("" if o == 0 else " " + EN_ONES[o])
    if n < 1000:
        h, r = divmod(n, 100)
        return EN_ONES[h] + " hundred" + ("" if r == 0 else " " + en_int(r))
    if n < 1000000:
        th, r = divmod(n, 1000)
        return en_int(th) + " thousand" + ("" if r == 0 else " " + en_int(r))
    return str(n)


def number_words(m: str, lang: str) -> str:
    m = m.replace(",", "")
    whole, _, frac = m.partition(".")
    f = ta_int if lang == "ta" else en_int
    out = f(int(whole or 0))
    if frac and frac.strip("0"):
        point = " புள்ளி " if lang == "ta" else " point "
        out += point + " ".join(f(int(d)) for d in frac.rstrip("0"))
    return out


# Common Latin words in Tamil answers -> Tamil script.
TA_WORDS = {
    "ml": "மில்லி", "g": "கிராம்", "kg": "கிலோ", "l": "லிட்டர்", "L": "லிட்டர்", "litre": "லிட்டர்", "liter": "லிட்டர்",
    "tank": "டேங்க்", "spray": "ஸ்ப்ரே", "urea": "யூரியா", "dap": "டிஏபி", "mop": "எம்ஓபி", "acre": "ஏக்கர்", "acres": "ஏக்கர்",
    "sc": "எஸ்சி", "ec": "ஈசி", "wp": "டபிள்யூபி", "wg": "டபிள்யூஜி", "sl": "எஸ்எல்", "pmfby": "பிஎம்எஃப்பிஒய்", "tnau": "டிஎன்ஏயு",
    "km/h": "கிலோமீட்டர் வேகம்", "mm": "மில்லிமீட்டர்", "%": "சதவீதம்", "₹": "ரூபாய்", "rs": "ரூபாய்", "ph": "பிஎச்",
    "cibrc": "சிஐபிஆர்சி", "kvk": "கேவிகே", "co": "கோ", "adt": "ஏடிடி", "bpt": "பிபிடி", "vao": "விஏஓ", "aao": "ஏஏஓ", "pdf": "பிடிஎஃப்",
}
LETTERS = {"a": "ஏ", "b": "பி", "c": "சி", "d": "டி", "e": "ஈ", "f": "எஃப்", "g": "ஜி", "h": "ஹெச்", "i": "ஐ", "j": "ஜே", "k": "கே",
           "l": "எல்", "m": "எம்", "n": "என்", "o": "ஓ", "p": "பி", "q": "க்யூ", "r": "ஆர்", "s": "எஸ்", "t": "டி", "u": "யு",
           "v": "வி", "w": "டபிள்யூ", "x": "எக்ஸ்", "y": "ஒய்", "z": "இசட்"}


HELPLINES = {"1551", "1800", "112", "108", "100", "1100", "14447"}


def clean_for_speech(text: str, lang: str) -> str:
    """Screen text → text a person would say: no Markdown, links, bullets, brackets of codes or symbols read aloud.
    Nothing is added or dropped except formatting; ranges become 'X to Y'."""
    t = text or ""
    t = re.sub(r"<[^>]+>", " ", t)                                  # HTML tags
    t = re.sub(r"https?://\S+|www\.\S+", " ", t)                      # links are not spoken
    t = re.sub(r"[*_`#>|~]+", " ", t)                                 # Markdown marks
    t = re.sub(r"(?m)^\s*(?:[-•▪●◦]|\d{1,2}[.)])\s+", "", t)          # list bullets / numbers at line start
    t = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", " ", t)       # emoji
    to = " முதல் {} வரை" if lang == "ta" else " to {}"
    t = re.sub(r"(\d(?:[\d.,]*\d)?)\s*[–-]\s*(\d(?:[\d.,]*\d)?)", lambda m: m.group(1) + to.format(m.group(2)), t)  # 24.3–28.3
    t = re.sub(r"\bCIB\s*&\s*RC\b", "CIBRC" if lang == "ta" else "C I B R C", t)
    t = t.replace("&", " மற்றும் " if lang == "ta" else " and ")
    per = {"ha": ("ஹெக்டேருக்கு", "per hectare"), "acre": ("ஏக்கருக்கு", "per acre"), "kg": ("கிலோவுக்கு", "per kilo"),
           "l": ("லிட்டருக்கு", "per litre"), "tank": ("டேங்குக்கு", "per tank")}
    t = re.sub(r"/\s*(ha|acre|kg|l|tank)\b", lambda m: " " + per[m.group(1).lower()][0 if lang == "ta" else 1], t, flags=re.I)
    t = re.sub(r"(?<=[A-Za-z\u0B80-\u0BFF])\s*/\s*(?=[A-Za-z\u0B80-\u0BFF])", " அல்லது " if lang == "ta" else " or ",
               t.replace("km/h", "km_per_h")).replace("km_per_h", "km/h")
    t = re.sub(r"\s*[—–]\s*", ", ", t)                                # a dash in a sentence = a short pause
    t = re.sub(r"[()\[\]{}\"“”]", " ", t)
    t = re.sub(r"\s+([,.;:?!])", r"\1", t)
    t = re.sub(r"([,;:])\1+", r"\1", t)
    return re.sub(r"\s+", " ", t).strip(" ,;")


def _digits(m, lang):
    f = ta_int if lang == "ta" else en_int
    return " " + " ".join(f(int(d)) for d in m) + " "


def for_tts(text: str, lang: str) -> str:
    t = re.sub(r"(?<![\d.])(\d{5,}|" + "|".join(sorted(HELPLINES, key=len, reverse=True)) + r")(?![\d.,])",
               lambda m: _digits(m.group(1), lang), text)                 # phone / helpline numbers: digit by digit
    t = t.replace("₹", " ₹ ").replace("%", " % ").replace("–", " ").replace("—", " ")
    t = re.sub(r"\d[\d,]*(?:\.\d+)?", lambda m: " " + number_words(m.group(0), lang) + " ", t)
    if lang == "ta":
        t = t.replace("கி.மீ", "கிலோமீட்டர்").replace("Open-Meteo", "ஓப்பன் மீட்டியோ")   # R6 weather answers
        def latin(m):
            w = m.group(0)
            k = w.lower()
            if k in TA_WORDS or w in TA_WORDS:
                return TA_WORDS.get(w, TA_WORDS.get(k))
            if len(w) <= 4:
                return "".join(LETTERS.get(c, "") for c in k)
            return w  # longer English words: leave (voice will skip them); text still shows them
        t = re.sub(r"km/h|[A-Za-z]+|%|₹", latin, t)
    else:
        t = t.replace("₹", " rupees ").replace("%", " percent ")
        units = {"kg": "kilos", "ml": "millilitres", "g": "grams", "l": "litres", "ha": "hectare", "mm": "millimetres", "km/h": "kilometres per hour"}
        t = re.sub(r"(?<=\s)(kg|ml|g|l|ha|mm|km/h)(?=[\s.,;:]|$)", lambda m: units[m.group(1).lower()], t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip()


SENT_END = re.compile(r"(?<=[.?!।\n])\s+")


def split_sentences(text: str):
    parts = [p.strip() for p in SENT_END.split(text) if p.strip()]
    return parts or ([text.strip()] if text.strip() else [])
