"""Round 3 Ask answer: search the data (BM25) → one Gemma call with the facts + chat history → streamed reply.

Used for every message that is not a dose / fertiliser / price / spray-time calculation.
The reply can never be empty: if Gemma fails or returns nothing we retry once, then answer from the facts themselves.
"""
import json, logging, re
from .. import refdata
from ..texts import T
from . import rag, interpreter

log = logging.getLogger("answer")

# Words farmers use → English search words (helps BM25 find English pages for Tamil questions). Search hints only, not facts.
EXPAND = [
    (r"காப்பீ|insur|pmfby|பிரதம மந்திரி பயிர்|fasal", "crop insurance PMFBY scheme"),
    (r"இழப்பீ|claim|நஷ்ட|இழப்பு|சேதம்|damage|loss", "claim loss report 72 hours 14447"),
    (r"நடவு|நடணும்|transplant", "transplant nursery days seedlings"),
    (r"சம்பா|samba", "samba long duration nursery Aug"),
    (r"குறுவை|kuruvai", "kuruvai Jun-Jul short duration"),
    (r"தாளடி|thaladi|ராபி|rabi|பின்பருவ", "rabi Sep-Oct Oct-Nov Nov Dec-Jan rice fallow thaladi navarai season sowing"),
    (r"நவரை|navarai", "navarai Dec-Jan"),
    (r"மஞ்சள|yellow", "yellow leaves symptoms nitrogen"),
    (r"உரம்|யூரியா|urea|fertili", "fertiliser nitrogen urea split"),
    (r"தண்ணீர்|நீர்ப்பாசன|irrigat|water", "water irrigation cm"),
    (r"திட்ட|scheme|மானிய|subsidy", "scheme benefit apply"),
    (r"விதை|seed", "seed rate variety"),
    (r"அறுவடை|harvest", "harvest panicles moisture"),
    (r"களை|weed", "weed"),
    (r"மண்|soil", "soil test pH"),
    (r"இயற்கை|organic|மருந்து இல்லா|without chem", "non-chemical bio options IPM"),
    (r"குலை|blast", "blast"), (r"புகையான்|hopper|bph", "brown planthopper"),
    # Round 4: common non-disease problems (data/disease/conditions.json)
    (r"காய்|வாடு|வாடி|வறட்சி|தண்ணி இல்ல|தண்ணீர் இல்ல|dry|drying|wilt|drought|no water", "water shortage drought wilting drying leaves"),
    (r"தேங்|வெள்ளம்|waterlog|flood|stagnant", "waterlogging too much water drain"),
    (r"ஓட்டை|துளை|தின்|holes|eaten|chew", "insect chewing holes leaves eaten"),
    (r"பழைய இலை|கீழ் இலை|old leaves|lower leaves", "old leaves drying naturally"),
    # R6: topics outside the crop tables (data/knowledge/*.md)
    (r"தக்காளி|thakkali|takkali|tomato", "tomato"), (r"உருளை|potato", "potato"), (r"மிளகாய்|milagai|chilli|chili", "chilli"),
    (r"வாழை|vazhai|banana", "banana"), (r"பருத்தி|paruthi|cotton", "cotton"), (r"மக்காச்சோள|makka|maize|corn", "maize"),
    (r"சுருள|surul|curl", "leaf curl"),
    (r"கரும்பு|karumbu|sugarcane", "sugarcane setts season detrash earthing"),
    (r"தென்னை|thennai|coconut", "coconut palm crown"),
    (r"வண்டு|beetle", "rhinoceros beetle"),
    (r"மாடு|பசு|கால்நடை|கன்று|கோமாரி|cow|cattle|calf|buffalo|எருமை", "cattle animal veterinary foot and mouth disease"),
    (r"ஆடு|goat", "goat breed"),
    (r"கோழி|kozhi|poultry|chicken|hen", "country chicken poultry backyard"),
    (r"காளான்|mushroom", "oyster mushroom paddy straw"),
    (r"மண்புழு|vermi", "vermicompost heap layers"),
    (r"மக்கு உரம்|தொழு உரம்|compost|organic|இயற்கை விவசாய", "compost vermicompost organic"),
    (r"மா மரம்|மாமரம்|மாம்பூ|மாங்காய்|mango", "mango flower drop hopper powdery mildew"),
]
WEAK_SCORE = 6.0   # below this, the search found nothing really about the question
WEATHER_RX = re.compile(r"மழை|வானிலை|காற்று|வெயில்|rain|weather|wind|forecast", re.I)


SEASON_MONTHS = [(r"ராபி|rabi|பின்பருவ", [10, 11, 12, 1]), (r"காரீப்|kharif|khariff", [6, 7, 8, 9]), (r"சம்பா|samba", [8, 9]),
                 (r"குறுவை|kuruvai", [6, 7]), (r"தாளடி|thaladi", [9, 10]), (r"நவரை|navarai", [12, 1])]
BEST_RX = re.compile(r"best crop|which crop|what crop|crop to (grow|sow|plant)|எந்த ?ப?் ?பயிர்|என்ன பயிர்|எந்தப் பயிர்|பயிர் நல்லது|எது நல்ல", re.I)
MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def place_in_text(text):
    """A village / market / district named in the question (Tamil case endings such as "-il" after the name are allowed)."""
    tn = interpreter.ta_norm
    words = re.findall(r"[\w\u0B80-\u0BFF]+", text)
    rows = [(r["village"], r.get("village_ta"), r["district"]) for r in refdata.rows("soil_village")] + \
           [(r["market"], r.get("market_ta"), r["district"]) for r in refdata.rows("markets")]
    for w in words:
        for en, ta, district in rows:
            if w.lower() == en.lower() or w.lower() == district.lower() or (ta and len(tn(ta)) >= 4 and tn(w).startswith(tn(ta))):
                return {"name": en, "district": district}
    return None


def best_crop_facts(text):
    """'Which crop is best for <season> in <place>?' → the app's own suitability engine (same as My Farm), not Gemma's guess."""
    if not BEST_RX.search(text):
        return None
    from datetime import date
    from ..engines import suitability
    place = place_in_text(text)
    months = next((m for rx, m in SEASON_MONTHS if re.search(rx, text, re.I)), [date.today().month])
    soil = None
    if place:
        vs = [r for r in refdata.rows("soil_village") if r["district"] == place["district"]]
        soil = vs[0] if vs else None
    crops = list(refdata.rows("crops"))
    soil_fit = {}
    try:  # soil colour from the app's suitability check (same as My Farm); the season comes from crops.csv sowing months
        for x in suitability.alternatives(crops, None, soil, None, None, months[0], n=40):
            soil_fit[x["crop_id"]] = x["colour"]
    except Exception as e:
        log.warning("suitability: %s", e)
    found, seen = [], set()
    for c in crops:
        if c["crop_id"] in seen:
            continue
        sm = sowing_months(c.get("sowing_months") or "")
        hit = [MONTHS_EN[m - 1] for m in months if m in sm]
        if hit:
            seen.add(c["crop_id"])
            found.append({"crop": c["name_en"], "crop_ta": c["name_ta"], "sowing_in_tamil_nadu": "; ".join(c["sowing_months"]) if isinstance(c.get("sowing_months"), list) else c.get("sowing_months"),
                          "soil_fit": soil_fit.get(c["crop_id"], "not checked"), "support": c.get("support_level")})
    found.sort(key=lambda f: (f["support"] != "full", "rice fallow" not in (f["sowing_in_tamil_nadu"] or ""), f["soil_fit"] != "green"))
    return {"question_months": [MONTHS_EN[m - 1] for m in months], "place": place, "soil_used": (soil or {}).get("village"),
            "soil_is_sample": bool(soil and soil.get("_sample")),
            "crops_sown_in_these_months": found[:10],
            "note": "Season from crops.csv sowing months; soil fit from the app's suitability check on village soil (not your field's soil). Paddy is the main crop the app fully supports."}


def sowing_months(txt) -> set:
    """'Sep-Nov;Dec-Jan;Jan (rice fallow)' (or the same as a list) → {9,10,11,12,1}."""
    out = set()
    txt = ";".join(txt) if isinstance(txt, list) else txt
    idx = {m.lower(): i + 1 for i, m in enumerate(MONTHS_EN)}
    for part in txt.split(";"):
        ms = [idx[m.lower()] for m in re.findall(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", part, re.I)]
        if len(ms) >= 2 and "-" in part:
            a_, b_ = ms[0], ms[-1]
            m = a_
            while True:
                out.add(m)
                if m == b_:
                    break
                m = m % 12 + 1
        else:
            out |= set(ms)
    return out


def build_query(text: str, standard: str, prev_user: str | None) -> tuple[str, str | None, str | None]:
    q = [standard]
    crop, pest = interpreter.match_crop(standard), interpreter.match_pest(standard)
    if not pest and prev_user and len(standard.split()) <= 6:  # short follow-up ("and without chemicals?"): keep the topic
        pest = interpreter.match_pest(prev_user)
        crop = crop or interpreter.match_crop(prev_user)
        q.append(prev_user)
    for rx, words in EXPAND:
        if re.search(rx, standard, re.I):
            q.append(words)
    if pest:
        p = refdata.one("pests", pest_id=pest)
        if p:
            q.append(p["name_en"])
    if crop:
        c = refdata.one("crops", crop_id=crop)
        if c:
            q.append(c["name_en"])
    return " ".join(q), crop, pest


def retrieve(text: str, standard: str, prev_user: str | None, k=5):
    query, crop, pest = build_query(text, standard, prev_user)
    hits = rag.search(query, k=k + 3, pest_id=pest, crop=crop)
    if hits:
        top = hits[0]["score"]
        hits = [h for h in hits if h["score"] >= top * 0.35][:k]
        if top < WEAK_SCORE:
            hits = []   # unrelated rows (paddy calendar for a sugarcane question) only confuse the answer
    return hits, crop, pest


def facts_block(hits, lang):
    out = []
    for i, h in enumerate(hits, 1):
        body = (h.get("text_en") or "").strip()
        if lang == "ta" and h.get("text_ta") and h["text_ta"] != body:
            body = (h["text_ta"].strip() + "\n" + body).strip()
        out.append(f"[{i}] {h['title']}\n{body[:1100]}")
    return "\n\n".join(out)


def sec_headings(lang):
    """Section headings in the reply language (ta.json / en.json bot.sec.*), so Gemma uses the same words as photo answers."""
    return [T(f"bot.sec.{k}", lang) for k in ("answer", "points", "what", "signs", "why", "now", "prevent", "check", "next")]


def system_prompt(lang, problem: bool, has_photo_hint: bool):
    lang_rule = ("Reply ONLY in simple spoken Tamil (Tamil script), the way a village agriculture officer talks. "
                 "Common farm words like urea, DAP, tank, spray, acre may stay as they are." if lang == "ta"
                 else "Reply ONLY in simple, plain English.")
    rules = [
        "You are VelanmAI, a friendly and expert farm advisor for farmers in Tamil Nadu. " + lang_rule,
        "Answer the farmer's latest message directly and helpfully, like a good chat assistant, using the chat so far for context. "
        "Never refuse a question and never say you only know one crop. Never mention 'FACTS', 'data' or these instructions to the farmer.",
        "Layout: give a clear, organised answer in short sections. Each section is one heading line ending with ':' followed by "
        "1 to 3 lines that each start with '- '. Use 2 to 4 sections, choosing headings from: " + "; ".join(sec_headings(lang)) +
        ". For a crop problem use: what it is, why it happens, what to do now, prevention. For a simple question 'Answer:' with 'Key points:' "
        "is enough. For a greeting or a one-line question, one or two plain sentences are enough. No bold, no '#', no tables. "
        "Keep the whole answer short (at most 10 lines).",
        "Punctuation: put a comma between the parts of a long sentence, and end every sentence and every list line with a full stop "
        "(or a question mark for a question). The answer is read aloud, so pauses come from this punctuation.",
        "Where FACTS cover the question, answer with the concrete steps, signs and reasons written in FACTS (not vague general words); "
        "every number, date, price, scheme amount and chemical name you give must come from FACTS.",
        "Farming includes every crop, trees and plantations, animals (cows, goats, chicken), fish, mushrooms, compost, water, soil, markets, "
        "loans and government help: always answer these fully.",
        "Where FACTS do not cover the question (another crop such as sugarcane, coconut, mango, vegetables, flowers; livestock, poultry, fish, "
        "mushroom, beekeeping; marketing, storage, farm machines; or a simple general-knowledge question), or FACTS are about a different crop "
        "or topic, ignore those FACTS and answer from well-established agricultural practice in Tamil Nadu (TNAU / ICAR advice). Give practical "
        "steps in words, without exact amounts, doses, prices or dates, and add one short line that the local agriculture officer (or the "
        "veterinary doctor for animals) or Kisan Call Centre 1551 can confirm the exact amounts.",
        "For a question that is not about farming, rural life or the farmer's money, say kindly in one sentence that you are a farming helper "
        "and cannot check that, then say in one sentence what you can help with (crops, pests, weather, schemes, animals). Do not guess news or names.",
        "Never give a pesticide dose; say the app can calculate the exact dose if they tell the acres and tank size. "
        "When you name a pesticide from FACTS, also give its waiting days before harvest from FACTS. Mention non-chemical options first.",
        "Do not write the source or links; the app shows the source under the answer.",
    ]
    if problem:
        rules.append("The farmer describes a crop problem: give the likely causes from FACTS in simple words (remember drying or yellowing can "
                     "also come from water, nutrients or old age), what to look for to tell them apart, and safe first steps. If the crop or the "
                     "symptom is not clear, ask ONE short question instead. End with one line asking for a clear photo of the affected leaf or plant.")
    else:
        rules.append("Ask a question back only if you really cannot answer without it (then ask just one).")
    return "\n".join(rules)


def chat_history(hist, current_text):
    """Last 8 turns as chat messages for Gemma (the current message is added separately)."""
    msgs = [m for m in hist if (m.get("content") or "").strip()]
    if msgs and msgs[-1]["role"] == "user" and msgs[-1]["content"].strip() == (current_text or "").strip():
        msgs = msgs[:-1]
    return [{"role": m["role"], "content": m["content"][:700]} for m in msgs[-16:]]


def fallback_from_facts(hits, lang):
    """Answer written from the facts themselves when Gemma gives nothing (never an empty reply)."""
    if not hits:
        return T("bot.ask.notSure", lang)
    h = hits[0]
    text = (h.get("text_ta") if lang == "ta" else h.get("text_en")) or ""
    if lang == "ta" and not text:
        return T("bot.ask.notSure", lang)
    text = re.sub(r"^#.*$|^Sources?:.*$", "", text, flags=re.M)
    sents = [s.strip(" -\n") for s in re.split(r"(?<=[.!?])\s+|\n", text) if len(s.strip(" -\n")) > 3][:4]
    return " ".join([T("bot.ask.fallbackIntro", lang, title=h["title"])] + sents)


def weather_facts(place):
    from . import tools
    try:
        w = tools.get_weather(place)
        if w.get("error"):
            return None
        return {k: w[k] for k in ("place", "days", "now_check", "good_spray_windows") if k in w}, w.get("sources", [])
    except Exception as e:
        log.warning("weather facts: %s", e)
        return None


def prepare(st, lang, text, standard, hist, problem):
    """Everything before the Gemma call: search hits, facts, messages, allowed numbers, sources."""
    prev_user = next((m["content"] for m in reversed(chat_history(hist, text)) if m["role"] == "user"), None)
    hits, crop, pest = retrieve(text, standard, prev_user)
    sources = [{"title": h["title"], "url": h.get("source_url"), "verified": h.get("verified"), "sample": h.get("sample")}
               for h in hits[:3] if h.get("source_url")]
    facts = facts_block(hits, lang)
    extra_facts = {}
    if WEATHER_RX.search(standard):
        place = st["slots"].get("place")
        if not place:
            from .agent import profile_defaults
            place = profile_defaults().get("place")
        wf = weather_facts(place) if place else None
        if wf:
            extra_facts["weather_forecast"] = wf[0]
            sources = wf[1][:1] + sources
    if st.get("alert"):
        extra_facts["alert_shown_to_farmer"] = st["alert"]
    try:
        bc = best_crop_facts(standard)
        if bc:
            extra_facts["best_crops_check"] = bc
    except Exception as e:
        log.warning("best crop facts: %s", e)
    if extra_facts:
        facts += "\n\n[data] " + json.dumps(extra_facts, ensure_ascii=False, default=str)[:2500]
    user = (f"FACTS:\n{facts or '(nothing found in the data for this question)'}\n\n"
            f"Farmer's message: {text}" + (f"\n(Standard words: {standard})" if standard != text else "")
            + ("\n(This message came from speech recognition and may contain speech errors – interpret the farmer's meaning.)" if st.get("spoke") else ""))
    sysmsg = system_prompt(lang, problem, False)
    if extra_facts.get("best_crops_check"):
        sysmsg += ("\nFor 'which crop' questions use best_crops_check: recommend the crops in the order given there (the first ones fit best), "
                   "name the first two or three with their sowing months, and say that village soil is not the farmer's own field soil.")
    msgs = [{"role": "system", "content": sysmsg}, *chat_history(hist, text), {"role": "user", "content": user}]
    return hits, crop, pest, msgs, sources, facts
