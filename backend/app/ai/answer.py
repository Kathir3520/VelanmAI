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
    (r"காப்பீ|insur|pmfby|பிரதம", "crop insurance PMFBY scheme"),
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
]
WEATHER_RX = re.compile(r"மழை|வானிலை|காற்று|வெயில்|rain|weather|wind|forecast", re.I)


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
    return hits, crop, pest


def facts_block(hits, lang):
    out = []
    for i, h in enumerate(hits, 1):
        body = (h.get("text_en") or "").strip()
        if lang == "ta" and h.get("text_ta") and h["text_ta"] != body:
            body = (h["text_ta"].strip() + "\n" + body).strip()
        out.append(f"[{i}] {h['title']}\n{body[:1100]}")
    return "\n\n".join(out)


def system_prompt(lang, problem: bool, has_photo_hint: bool):
    lang_rule = ("Reply ONLY in simple spoken Tamil (Tamil script), the way a village agriculture officer talks. "
                 "Common farm words like urea, DAP, tank, spray, acre may stay as they are." if lang == "ta"
                 else "Reply ONLY in simple, plain English.")
    rules = [
        "You are Uzhavan Thunai, a friendly and expert farm advisor for farmers in Tamil Nadu. " + lang_rule,
        "Answer the farmer's latest message directly and helpfully, like a good chat assistant, using the chat so far for context.",
        "Length: 3 to 6 short sentences, or a short list of at most 5 lines that each start with '- '. No headings, no bold, no tables.",
        "Facts: every number, date, dose, price, chemical name and scheme rule must come from FACTS. Never invent one.",
        "If FACTS do not cover the question, say honestly what you do not know and suggest the agriculture officer or Kisan Call Centre 1551. "
        "You may still give simple common good practice without numbers.",
        "Never give a pesticide dose; say the app can calculate the exact dose if they tell the acres and tank size. "
        "When you name a pesticide, also give its waiting days before harvest from FACTS. Mention non-chemical options first.",
        "Do not write the source or links; the app shows the source under the answer.",
    ]
    if problem:
        rules.append("The farmer describes a crop problem: give the likely causes from FACTS in simple words, what to look for to tell them apart, "
                     "and safe first steps. If the crop or the symptom is not clear, ask ONE short question instead. "
                     "End with one sentence asking for a clear photo of the affected leaf or plant.")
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
    if extra_facts:
        facts += "\n\n[data] " + json.dumps(extra_facts, ensure_ascii=False, default=str)[:2500]
    user = (f"FACTS:\n{facts or '(nothing found in the data for this question)'}\n\n"
            f"Farmer's message: {text}" + (f"\n(Standard words: {standard})" if standard != text else "")
            + ("\n(This message came from speech recognition and may contain speech errors – interpret the farmer's meaning.)" if st.get("spoke") else ""))
    msgs = [{"role": "system", "content": system_prompt(lang, problem, False)}, *chat_history(hist, text), {"role": "user", "content": user}]
    return hits, crop, pest, msgs, sources, facts
