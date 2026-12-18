"""Ask agent.

Code drives the flow (required info, max 3 questions, read-back, tool calls, safety checks).
Gemma does the language work: understanding (interpreter), choosing tools on general questions
(Ollama function calling), and writing the final reply from tool results.

Yields (event, data) tuples which the router turns into Server-Sent Events:
  step {key} · token {text} · audio {url, n} · question {text, options, photo, slot} · readback {summary, message_id}
  dose {cards} · photo_request {reason} · sources [..] · done {message_id} · error {message}
"""
import json, logging, re, time
from concurrent.futures import ThreadPoolExecutor
from sqlmodel import Session
from .. import refdata
from ..db import engine
from ..models.tables import Chat, Message
from . import interpreter, tools, llm, guards, tts, textnorm
from .. import clock

log = logging.getLogger("agent")
_tts_pool = ThreadPoolExecutor(max_workers=1)
MAX_QUESTIONS = 3
NOT_SURE_SCORE = 2.0

REQUIRED = {
    "dose": ["crop", "pest", "acres", "tank_l"],
    "fertiliser": ["crop", "acres", "crop_age_days"],
    "disease": ["crop", "symptoms", "crop_age_days"],
    "when_to_spray": ["crop", "place"],
}
READBACK_TYPES = {"dose", "fertiliser"}

Q = {
    "crop": ("எந்த பயிருக்கு?", "Which crop is it for?"),
    "pest": ("எந்த பூச்சி அல்லது நோய்? தெரியவில்லை என்றால் புகைப்படம் அனுப்புங்கள்.", "Which pest or disease? If you don't know, send a photo."),
    "acres": ("எத்தனை ஏக்கருக்கு?", "For how many acres?"),
    "tank_l": ("உங்கள் ஸ்ப்ரே டேங்க் எத்தனை லிட்டர்?", "How many litres is your spray tank?"),
    "crop_age_days": ("பயிர் விதைத்து எத்தனை நாள் ஆச்சு?", "How many days since sowing?"),
    "place": ("எந்த ஊர்?", "Which village or town?"),
    "symptoms": ("பயிரின் புகைப்படம் அனுப்புங்கள், அல்லது இலையில் என்ன தெரிகிறது என்று சொல்லுங்கள்.", "Send a photo of the crop, or tell me what you see on the leaves."),
}
NOT_SURE = ("எனக்கு உறுதியாகத் தெரியவில்லை. உங்கள் உதவி வேளாண் அலுவலரைக் கேளுங்கள், அல்லது கிசான் அழைப்பு மையம் 1551 அழையுங்கள்.",
            "I am not sure about this. Please ask your Assistant Agriculture Officer or call the Kisan Call Centre 1551.")


def L(pair, lang):
    return pair[0] if lang == "ta" else pair[1]


# ---------------------------------------------------------------- state helpers
def load(chat_id):
    with Session(engine) as s:
        c = s.get(Chat, chat_id)
        if not c:
            raise KeyError("chat")
        return json.loads(c.state_json or "{}")


def save_state(chat_id, st):
    with Session(engine) as s:
        c = s.get(Chat, chat_id)
        c.state_json = json.dumps(st, ensure_ascii=False, default=str)
        s.add(c); s.commit()


def save_msg(chat_id, role, text, lang, audio=None, sources=None, extra=None) -> int:
    with Session(engine) as s:
        m = Message(chat_id=chat_id, role=role, text=text, lang=lang, audio_paths_json=json.dumps(audio or []),
                    sources_json=json.dumps(sources or [], ensure_ascii=False), extra_json=json.dumps(extra or {}, ensure_ascii=False, default=str))
        s.add(m); s.commit(); s.refresh(m)
        return m.id


def history(chat_id, n=6):
    from sqlmodel import select
    with Session(engine) as s:
        ms = s.exec(select(Message).where(Message.chat_id == chat_id).order_by(Message.id.desc()).limit(n)).all()
    return [{"role": m.role, "content": m.text} for m in reversed(ms)]


# ---------------------------------------------------------------- options for chips
def options_for(slot, st, lang):
    ta = lang == "ta"
    if slot == "crop":
        seen, out = set(), []
        for r in refdata.rows("crops"):
            if r["crop_id"] not in seen and any(c["crop_id"] == r["crop_id"] for c in refdata.rows("crop_calendar")):
                seen.add(r["crop_id"]); out.append({"label": r["name_ta"] if ta else r["name_en"], "value": r["name_ta"] if ta else r["name_en"]})
        return out
    if slot == "pest":
        crop = st["slots"].get("crop")
        pests = [p for p in refdata.rows("pests") if p["type"] != "healthy" and (not crop or p["crop_id"] == crop)]
        chem = (st["slots"].get("chemical") or "").lower()
        if chem:  # a known product: list the problems it is approved for first (others stay available)
            ok = {r["pest_id"] for r in refdata.rows("pesticide_use") if r["chemical"].lower() == chem}
            pests.sort(key=lambda p: p["pest_id"] not in ok)
        return [{"label": p["name_ta"] if ta else p["name_en"], "value": p["name_ta"] if ta else p["name_en"]} for p in pests][:8]
    if slot == "acres":
        return [{"label": f"{n} {'ஏக்கர்' if ta else 'acre'}", "value": f"{n} {'ஏக்கர்' if ta else 'acres'}"} for n in (0.5, 1, 2, 3, 5)]
    if slot == "tank_l":
        return [{"label": f"{n} {'லிட்டர்' if ta else 'L'}", "value": f"{n} {'லிட்டர்' if ta else 'litre'}"} for n in (10, 15, 16, 20)]
    if slot == "crop_age_days":
        return [{"label": f"{n} {'நாள்' if ta else 'days'}", "value": f"{n} {'நாள்' if ta else 'days'}"} for n in (15, 30, 45, 60, 90)]
    if slot == "place":
        return [{"label": (r.get("village_ta") if ta else r["village"]) or r["village"], "value": r["village"]} for r in refdata.rows("soil_village")][:8]
    return []


def fill_awaited(slot, text, st):
    """Try to read the answer to the question we just asked without the LLM."""
    t = interpreter.words_to_digits(text)
    if slot in ("acres", "tank_l", "crop_age_days"):
        n = interpreter.parse_number_for(slot, t)
        return n
    if slot == "crop":
        return interpreter.match_crop(text)
    if slot == "pest":
        return interpreter.match_pest(text)
    if slot == "place":
        p = tools.find_place(text)
        return p["name"] if p else None
    if slot == "symptoms":
        return text if len(text.split()) >= 2 else None
    return None


def profile_defaults():
    """The farmer's own crop and village from My Farm, if set (only used when the question does not say)."""
    try:
        from ..services import farm
        with Session(engine) as ses:
            prof = farm.get_profile(ses)
            if not prof:
                return {}
            from sqlmodel import select
            from ..models.tables import FarmCrop
            crops = ses.exec(select(FarmCrop).where(FarmCrop.status == "active")).all()
            out = {"place": prof.village} if getattr(prof, "village", None) else {}
            ids = {c.crop_id for c in crops}
            if len(ids) == 1:
                out["crop"] = ids.pop()
            return out
    except Exception as e:
        log.warning("profile defaults: %s", e)
        return {}


def infer(st):
    s = st["slots"]
    if st.get("type") in REQUIRED or st.get("type") == "price":
        for k, v in profile_defaults().items():
            if k in REQUIRED.get(st.get("type"), ["crop"]) and not s.get(k):
                s[k] = v
    if not s.get("crop") and s.get("pest"):
        p = refdata.one("pests", pest_id=s["pest"])
        if p:
            s["crop"] = p["crop_id"]


def missing(st):
    s = st["slots"]
    req = REQUIRED.get(st.get("type"), [])
    out = []
    for k in req:
        if k == "symptoms":
            if not (s.get("symptoms") or st.get("photo_ids") or s.get("pest")):
                out.append(k)
        elif s.get(k) in (None, "", 0):
            out.append(k)
    return out


def readback_text(st, lang):
    s = st["slots"]
    ta = lang == "ta"
    parts = []
    if s.get("crop"):
        c = refdata.one("crops", crop_id=s["crop"])
        parts.append(c["name_ta"] if ta else c["name_en"])
    if s.get("pest"):
        p = refdata.one("pests", pest_id=s["pest"])
        parts.append(p["name_ta"] if ta else p["name_en"])
    if s.get("chemical"):
        parts.append(s["chemical"])
    if s.get("acres"):
        parts.append(f"{fmt(s['acres'])} {'ஏக்கர்' if ta else 'acres'}")
    if s.get("tank_l"):
        parts.append(f"{fmt(s['tank_l'])} {'லிட்டர் டேங்க்' if ta else 'litre tank'}")
    if s.get("crop_age_days") is not None and st["type"] == "fertiliser":
        parts.append(f"{fmt(s['crop_age_days'])} {'நாள் பயிர்' if ta else 'days old'}")
    what = ("மருந்து அளவு" if st["type"] == "dose" else "உர அளவு") if ta else ("spray dose" if st["type"] == "dose" else "fertiliser amount")
    return (f"நீங்க கேட்டது: {what} — {', '.join(parts)}. சரியா?" if ta else f"You asked: {what} — {', '.join(parts)}. Is that right?")


def fmt(n):
    return str(int(n)) if float(n) == int(float(n)) else str(n)


# ---------------------------------------------------------------- streaming helpers
class Speaker:
    """Speaks sentences in order in a background thread; yields audio events as they finish."""

    def __init__(self, lang, msg_key):
        self.lang, self.futs, self.sent, self.files = lang, [], 0, []

    def add(self, sentence):
        if sentence.strip():
            self.futs.append(_tts_pool.submit(tts.synth, sentence, self.lang))

    def ready(self, wait=False):
        while self.sent < len(self.futs):
            f = self.futs[self.sent]
            if not wait and not f.done():
                return
            try:
                name = f.result(timeout=tts_timeout())
            except Exception as e:
                log.warning("tts: %s", e); name = None
            self.sent += 1
            if name:
                self.files.append(name)
                yield ("audio", {"url": f"/api/audio/{name}", "n": len(self.files)})


def tts_timeout():
    from ..config import settings
    return settings.tts_timeout


def emit_text(text, speaker: Speaker | None):
    """Stream a fixed text word by word, sentence audio queued as each sentence finishes."""
    for sent in textnorm.split_sentences(text):
        words = sent.split(" ")
        for i, w in enumerate(words):
            yield ("token", {"text": w + (" " if i < len(words) - 1 else "")})
            time.sleep(0.015)
        yield ("token", {"text": " "})
        if speaker:
            speaker.add(sent)
            yield from speaker.ready()


SENT_END = re.compile(r"[.?!।](?=\s)|\n")  # a dot inside 21.6 is not an end


def guarded_stream(messages, allowed, speaker, fallback_text):
    """Stream the LLM answer sentence by sentence; every sentence is checked before it is shown.
    A sentence with a number that is not in the tool results is blocked: we regenerate once (temperature 0);
    if that also fails we finish with the safe template text built from the tool results."""
    shown = []
    buf = ""

    def check(sentence):
        return not guards.bad_numbers(sentence, allowed) and not guards.unsafe_phrases(sentence)

    try:
        for piece in llm.stream(messages):
            buf += piece
            while True:
                m = SENT_END.search(buf)
                if not m:
                    break
                sent, buf = buf[:m.end()].strip(), buf[m.end():]
                if not sent:
                    continue
                if not check(sent):
                    raise ValueError(f"blocked: {guards.bad_numbers(sent, allowed)}")
                shown.append(sent)
                yield from emit_text(sent, speaker)
        if buf.strip():
            if not check(buf):
                raise ValueError("blocked tail")
            shown.append(buf.strip())
            yield from emit_text(buf.strip(), speaker)
    except ValueError as e:
        log.warning("answer %s — regenerating", e)
        yield ("step", {"key": "guard"})
        try:
            retry = llm.chat(messages + [{"role": "assistant", "content": " ".join(shown)},
                                         {"role": "user", "content": "Continue the answer. Use ONLY numbers that appear in FACTS. Do not repeat what you already said."}],
                             temperature=0.0)["content"]
            sents = textnorm.split_sentences(retry)
            if all(check(x) for x in sents):
                for x in sents:
                    shown.append(x)
                    yield from emit_text(x, speaker)
                return " ".join(shown)
        except Exception as e2:
            log.warning("retry failed: %s", e2)
        # template answer from tool results; skip sentences the reader has already seen
        rest = [x for x in textnorm.split_sentences(fallback_text) if x not in shown] if shown else [fallback_text]
        for x in rest:
            shown.append(x)
            yield from emit_text(x, speaker)
    except Exception as e:  # LLM down / timeout -> template answer
        log.warning("llm failed: %s", e)
        shown.append(fallback_text)
        yield from emit_text(fallback_text, speaker)
    return " ".join(shown)


def system_prompt(lang, kind_rules, pesticide=True):
    lang_rule = ("Reply ONLY in simple spoken Tamil (Tamil script). Keep common farmer English words like tank, spray, urea, acre, DAP in Tamil letters or as-is."
                 if lang == "ta" else "Reply ONLY in simple English.")
    return (
        "You are a friendly farm helper for Tamil Nadu farmers. " + lang_rule + "\n"
        "Rules: short sentences (max 15 words each). Write numbers as digits. Every number, dose, price, date and pest/disease name you say MUST come "
        "from FACTS below — never invent one. If FACTS do not answer the question, say you are not sure and suggest the agriculture officer or Kisan Call Centre 1551. "
        + ("Tell them to use a measuring cup (Tamil: அளவுக் கோப்பை); never suggest measuring with a bottle cap. Always mention the waiting days before harvest when you mention a pesticide. "
           "Mention non-chemical options before chemicals. Do not mix pesticides unless FACTS say mixing is allowed. " if pesticide else "") +
        "Answer only what was asked; no extra advice. No markdown, no bullet symbols, no headings. Maximum 7 sentences.\n" + kind_rules
    )


# ---------------------------------------------------------------- answers per type
def answer_dose(st, lang):
    s = st["slots"]
    res = tools.calc_dose(s["crop"], s["pest"], s.get("chemical"), float(s["acres"]), float(s["tank_l"]))
    pest = res.get("pest") or {}
    ta = lang == "ta"
    cards = res["doses"]
    fb, tail = [], []
    if not res["approved"]:
        fb.append(f"{res['asked_chemical']} இந்தப் பிரச்சனைக்கு அனுமதிக்கப்பட்ட மருந்து அல்ல. இதைப் பயன்படுத்தாதீர்கள்." if ta
                  else f"{res['asked_chemical']} is not approved for this problem. Do not use it.")
    if pest.get("ipm_ta"):
        fb.append(("முதலில்: " + pest["ipm_ta"]) if ta else ("First try: " + pest["ipm_en"]))
    if pest.get("threshold_ta"):
        fb.append(("இப்படி இருந்தால் மட்டும் தெளியுங்கள்: " + pest["threshold_ta"]) if ta else ("Spray only if: " + pest["threshold_en"]))
    for d in cards[:1]:
        u = "மில்லி" if d["unit"] == "ml" else "கிராம்"
        tail.append(f"{d['chemical_ta']} {d['formulation']}: ஒரு {fmt(d['tank_l'])} லிட்டர் டேங்குக்கு {d['per_tank']} {u}. {d['tanks']} டேங்க். அறுவடைக்கு முன் {d['waiting_days']} நாள் காத்திருங்கள்."
                  if ta else f"{d['chemical']} {d['formulation']}: {d['per_tank']} {d['unit']} per {fmt(d['tank_l'])} litre tank. {d['tanks']} tanks. Wait {d['waiting_days']} days before harvest.")
    tail.append("அளவுக் கோப்பை பயன்படுத்துங்கள்." if ta else "Use a measuring cup.")
    if len(cards) > 1:
        tail.append("வேறு அனுமதிக்கப்பட்ட மருந்தும் கீழே உள்ளது." if ta else "Another approved option is shown below.")
    facts = {"question": "pesticide dose", "pest": pest, "approved_for_asked_chemical": res["approved"], "asked_chemical": res.get("asked_chemical"),
             "dose_cards": [{k: (fmt(d[k]) if k == "tank_l" else d[k]) for k in ("chemical", "chemical_ta", "formulation", "type", "unit", "per_tank", "tank_l", "tanks", "total_product", "acres", "waiting_days", "mixing_allowed")} for d in cards]}
    facts = {"approved_for_asked_chemical": res["approved"], "asked_chemical": res.get("asked_chemical"),
             "pest": {k: pest.get(k) for k in ("name_en", "name_ta", "ipm_en", "ipm_ta", "threshold_en", "threshold_ta")}}
    rules = ("Write at most 3 short sentences and NO dose numbers (the exact dose is added after your text by the app): "
             "(1) only if approved_for_asked_chemical is false: say clearly not to use the asked chemical; (2) the non-chemical option first (ipm); "
             "(3) spray only if the threshold is crossed.")
    return facts, rules, " ".join(fb), {"dose_cards": cards, "tail": " ".join(tail)}, res["sources"]


def answer_fertiliser(st, lang):
    s = st["slots"]
    res = tools.calc_fertiliser(s["crop"], float(s["acres"]), s.get("crop_age_days"))
    if res.get("error"):
        return None
    ta = lang == "ta"
    nxt = res.get("next_step")
    fb = []
    if nxt:
        prods = ", ".join(f"{p['name_ta'] if ta else p['product']} {p['kg']} {'கிலோ' if ta else 'kg'} ({p['bags']} {'மூட்டை' if ta else 'bags'})" for p in nxt["products"])
        tail_f = (f"அடுத்த உரம்: {nxt['task_ta']} — நாள் {nxt['day_from']} முதல் {nxt['day_until']} வரை. {prods}." if ta
                  else f"Next fertiliser: {nxt['task_en']} — day {nxt['day_from']} to {nxt['day_until']}. {prods}.")
    else:
        tail_f = ""
    fb.append("இது மண் பரிசோதனை இல்லாத பொது அளவு. மண் பரிசோதனை செய்தால் சரியான அளவு தெரியும்." if ta else "This is the standard amount without a soil test. A soil test gives the exact amount.")
    rules = ("Write at most 2 short sentences and NO numbers (the app adds the exact amounts after your text): what this fertiliser step does for the crop, "
             "and that this is a standard amount without a soil test.")
    return {k: v for k, v in res.items() if k != "sources"}, rules, " ".join(fb), {"tail": tail_f}, res["sources"]


def answer_disease(st, lang, diagnosis=None):
    s = st["slots"]
    ta = lang == "ta"
    facts = {"crop": s.get("crop"), "crop_age_days": s.get("crop_age_days"), "farmer_says": s.get("symptoms"), "new_photo_after_days": 5}
    sources = []
    if diagnosis:
        facts["photo_result"] = {"seen_in_photo": diagnosis.get("seen"), "matched_verified_photos": bool(diagnosis.get("matches")),
                                 "confident": bool(diagnosis.get("final"))}
        if not diagnosis.get("index_loaded"):
            facts["note"] = ("Reference photo matching data is not loaded, so this is only a possibility from looking at the photo. "
                             "Say clearly you are not sure and suggest the agriculture officer or 1551.")
        cands = [c["pest_id"] for c in diagnosis.get("candidates", [])][:2]
        final = diagnosis.get("final")
    else:
        q = f"{s.get('crop') or ''} {s.get('symptoms') or ''}"
        res = tools.search_knowledge(q, crop=s.get("crop"))
        sources += res["sources"]
        hits = [h for h in tools.rag.search(q, k=5, crop=s.get("crop")) if h.get("kind") == "pest"]
        cands = [h["pest_id"] for h in hits][:2]
        if s.get("pest") and s["pest"] not in cands:
            cands = [s["pest"]] + cands[:1]
        final = cands[0] if hits and (len(hits) == 1 or hits[0]["score"] > 1.5 * hits[1]["score"]) else None
        facts["note"] = "Diagnosis from the farmer's words only (no photo) — say it is a possibility and ask for a photo."
    infos = [tools.pest_info(c) for c in cands if tools.pest_info(c)]
    facts["candidates"] = infos
    facts["likely"] = final
    facts["approved_treatments"] = [{"chemical": r["chemical"], "type": r["type"]} for r in refdata.rows("pesticide_use") if final and r["pest_id"] == final]
    sources += [i["source"] for i in infos if i["source"].get("url")]
    if not infos:
        return None
    p = infos[0]
    if final:
        fb = [f"இது {p['name_ta']} ஆக இருக்கலாம். {p['symptoms_ta']}" if ta else f"This looks like {p['name_en']}. {p['symptoms_en']}",
              (f"முதலில்: {p['ipm_ta']}" if ta else f"First try: {p['ipm_en']}") if p.get("ipm_en") else "",
              (f"இப்படி இருந்தால் மட்டும் மருந்து: {p['threshold_ta']}" if ta else f"Use a chemical only if: {p['threshold_en']}") if p.get("threshold_en") else "",
              "5 நாள் கழித்து புதிய புகைப்படம் அனுப்புங்கள்." if ta else "Send a new photo in 5 days."]
    else:
        names = " அல்லது ".join(i["name_ta"] for i in infos) if ta else " or ".join(i["name_en"] for i in infos)
        fb = [f"இது {names} ஆக இருக்கலாம். உறுதியாகச் சொல்ல முடியவில்லை." if ta else f"It may be {names}. I cannot be sure.", L(NOT_SURE, lang)]
    rules = ("Answer in this order: what it is and why (name only from candidates; if 'likely' is null say it may be one of the two candidates and you are not sure), "
             "what to do today, organic/bio option first, a chemical only if needed above the threshold (the farmer can tap 'Get dose' for exact amounts), "
             "prevention, then 'send a new photo in 5 days'. If photo_result exists, first say what was seen in the photo. "
             "If likely is null also suggest the agriculture officer or 1551.")
    extra = {"dose_offer": {"pest": final, "text": (f"{p['name_ta']} மருந்து எவ்வளவு?" if ta else f"How much medicine for {p['name_en']}?")}
                           if final and facts["approved_treatments"] else None}
    return facts, rules, " ".join(x for x in fb if x), extra, sources


def day_words(iso, lang):
    from datetime import date
    d = date.fromisoformat(iso); diff = (d - clock.today()).days
    if diff == 0:
        return "இன்று" if lang == "ta" else "today"
    if diff == 1:
        return "நாளை" if lang == "ta" else "tomorrow"
    ta_m = ["ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"]
    return f"{d.day} {ta_m[d.month-1]}" if lang == "ta" else d.strftime("%-d %B")


def answer_spray_time(st, lang):
    """Pure data answer: code writes it from the weather rule (no LLM, so dates and numbers cannot be wrong)."""
    s = st["slots"]
    res = tools.get_weather(s["place"])
    if res.get("error"):
        return None
    ta = lang == "ta"
    place = (res.get("place_ta") or res["place"]) if ta else res["place"]
    nc = res.get("now_check") or {}
    w = res["good_spray_windows"]
    out = []
    if nc.get("ok_to_spray_now"):
        out.append(f"{place}: இப்போது தெளிக்கலாம். அடுத்த {nc['next_hours_checked']} மணி நேரத்தில் மழை வாய்ப்பு {fmt(nc['max_rain_chance_pct'])}% தான்." if ta
                   else f"{place}: you can spray now. Rain chance in the next {nc['next_hours_checked']} hours is only {fmt(nc['max_rain_chance_pct'])}%.")
    else:
        why_ta, why_en = [], []
        if nc.get("max_rain_chance_pct") is not None:
            why_ta.append(f"மழை வாய்ப்பு {fmt(nc['max_rain_chance_pct'])}%"); why_en.append(f"rain chance {fmt(nc['max_rain_chance_pct'])}%")
        if nc.get("max_wind_kmh") is not None:
            why_ta.append(f"காற்று மணிக்கு {fmt(round(nc['max_wind_kmh']))} கி.மீ"); why_en.append(f"wind {fmt(round(nc['max_wind_kmh']))} km/h")
        out.append(f"{place}: இப்போது தெளிக்க வேண்டாம். அடுத்த {nc.get('next_hours_checked', 12)} மணி நேரத்தில் {', '.join(why_ta)}. மருந்து மழையில் கழுவிப் போகும்." if ta
                   else f"{place}: do not spray now. In the next {nc.get('next_hours_checked', 12)} hours: {', '.join(why_en)}. Rain would wash the spray off.")
        if w:
            first = w[0]
            out.append(f"நல்ல நேரம்: {day_words(first['date'], lang)} {first['time']}." if ta else f"Good time: {day_words(first['date'], lang)} at {first['time']}.")
        else:
            out.append("அடுத்த சில நாட்களில் ஏற்ற நேரம் இல்லை." if ta else "No good time in the next few days.")
    out.append("காலை அல்லது மாலையில் தெளியுங்கள்." if ta else "Spray in the early morning or evening.")
    return {}, "", " ".join(out), {"template_only": True}, res["sources"]


TREND_TA = {"rising": "ஏறுகிறது", "falling": "இறங்குகிறது", "steady": "மாற்றம் இல்லை", "up": "ஏறுகிறது", "down": "இறங்குகிறது"}


def answer_price(st, lang):
    """Pure data answer from the (sample) mandi table, written by code."""
    crop = st["slots"].get("crop") or "paddy"
    res = tools.get_mandi(crop)
    if res.get("error") or not res.get("markets"):
        return None
    ta = lang == "ta"
    ms = sorted(res["markets"], key=lambda m: -m["modal"])[:3]
    out = ["மாதிரி தரவு, உண்மையான விலை அல்ல." if ta else "Sample data, not real prices."]
    for m in ms:
        tr = m.get("trend") or "steady"
        if ta:
            out.append(f"{m.get('market_ta') or m['market']}: குவிண்டாலுக்கு {fmt(m['modal'])} ரூபாய், கிலோ {m['modal_per_kg']} ரூபாய். விலை {TREND_TA.get(tr, tr)}.")
        else:
            out.append(f"{m['market']}: {fmt(m['modal'])} rupees per quintal, {m['modal_per_kg']} per kg. Price {tr}.")
    return {}, "", " ".join(out), {"template_only": True}, res["sources"]


def answer_general(st, lang, text, english_query):
    """Gemma chooses tools (function calling); code runs them; then Gemma writes the answer from the results."""
    facts = {}
    sources = []
    if st.get("alert"):
        facts["alert_shown_to_farmer"] = st["alert"]
    msgs = [{"role": "system", "content": "Decide which tools are needed to answer the farmer. Call tools with English arguments. "
                                          "For any farming fact, call search_knowledge."},
            *history(st["chat_id"], 4), {"role": "user", "content": f"{text}\n(English: {english_query})"}]
    steps = []
    try:
        m = llm.chat(msgs, tools=tools.TOOL_SPECS, temperature=0.2)
        calls = (m.get("tool_calls") or [])[:3]
    except Exception as e:
        log.warning("tool choice failed: %s", e)
        calls = []
    if not calls and not st.get("alert"):
        calls = [{"function": {"name": "search_knowledge", "arguments": {"query": english_query}}}]
    for c in calls:
        name = c["function"]["name"]
        args = c["function"].get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = {}
        if name not in tools.RUNNERS:
            continue
        steps.append({"search_knowledge": "search", "find_schemes": "search", "get_weather": "weather", "get_mandi": "search"}[name])
        try:
            r = tools.RUNNERS[name](args)
        except Exception as e:
            r = {"error": str(e)}
        facts[name] = r
        sources += r.get("sources", []) if isinstance(r, dict) else []
    top = max([facts[k].get("top_score", 99) for k in facts if k == "search_knowledge"] or [99])
    if not facts or (list(facts) == ["search_knowledge"] and top < NOT_SURE_SCORE):
        return None, steps
    rules = "Answer the farmer's question using FACTS only. If FACTS are not about the question, say you are not sure and suggest the officer or 1551."
    return (facts, rules, L(NOT_SURE, lang), {}, sources), steps


# ---------------------------------------------------------------- main entry
def handle(chat_id: int, text: str, image_id: int | None = None, spoke: bool = False, confirm: bool = False):
    st = load(chat_id)
    st["chat_id"] = chat_id
    st.setdefault("slots", {})
    st.setdefault("questions", 0)
    lang = st.get("lang", "ta")
    if not confirm:
        lang = interpreter.detect_lang(text) if text else lang
        st["lang"] = lang
        img_url = None
        if image_id:
            from ..models.tables import Photo
            with Session(engine) as ses:
                ph = ses.get(Photo, image_id)
                img_url = f"/api/uploads/{ph.path}" if ph else None
        save_msg(chat_id, "user", text or ("📷" if image_id else ""), lang, extra={"image_id": image_id, "image_url": img_url, "spoke": spoke})
    st["spoke"] = spoke if not confirm else st.get("spoke", False)
    speaker = Speaker(lang, chat_id)
    english_query = text
    steps_done = []

    if not confirm:
        filled = False
        aw = st.get("awaiting")
        if aw and text:
            v = fill_awaited(aw, text, st)
            if v is not None:
                st["slots"][aw] = v
                filled = True
        if not filled or len(text.split()) > 4:
            yield ("step", {"key": "understand"})
            label_photo = False
            if image_id and text:
                try:
                    from . import vision as _v
                    label_photo = _v.looks_like_label_request(text, st)
                except Exception:
                    pass
            if label_photo:  # "I bought this, how much?" + bottle photo: the photo says what it is; no need to wait for the interpreter
                it = {**interpreter.code_slots(text), "type": "dose", "lang": "ta" if interpreter.TA_RE.search(text) else interpreter.detect_lang(text)}
            else:
                it = interpreter.interpret(text, context={"type": st.get("type"), "slots": st["slots"]} if st.get("type") else None) if text else {}
            english_query = it.get("english_query", text)
            new_type = it.get("type")
            keep = aw and st.get("type") and len(text.split()) <= 4  # a short reply to our question is not a new question
            if keep:
                pass
            elif new_type in REQUIRED or new_type in ("price",):
                if st.get("type") and new_type != st.get("type") and not aw:
                    st["slots"] = {"crop": st["slots"].get("crop")}
                    st["questions"] = 0
                    st.pop("readback", None)
                st["type"] = new_type
            elif (not st.get("type") and st.get("last_type") in ("price", "when_to_spray") and len(text.split()) <= 3
                  and (it.get("place") or it.get("crop"))):
                st["type"] = st["last_type"]  # "Thanjavur" right after a price answer = same question, new place
                if it.get("place"):
                    st["slots"].pop("place", None)
            elif not st.get("type") or (not aw and new_type in ("general", "scheme", "greeting")):
                st["type"] = "general" if new_type != "scheme" else "general"
            for k in ("crop", "pest", "chemical", "acres", "tank_l", "crop_age_days", "place", "symptoms"):
                if it.get(k) not in (None, ""):
                    if k == "pest" and st.get("type") == "disease" and not st["slots"].get("symptoms"):
                        st["slots"]["symptoms"] = it.get("symptoms") or text
                        continue  # the interpreter's guess is not a diagnosis
                    st["slots"][k] = it[k]
            if st.get("type") == "disease" and not st["slots"].get("symptoms") and it.get("symptoms"):
                st["slots"]["symptoms"] = it["symptoms"]
            if it.get("lang") and not interpreter.TA_RE.search(text or ""):
                lang = st["lang"] = it["lang"]
                speaker.lang = lang
        st["awaiting"] = None
        st.pop("readback_ok", None) if st.get("type") not in READBACK_TYPES else None

    # ---- photo
    diagnosis = None
    if image_id and not confirm:
        st.setdefault("photo_ids", []).append(image_id)
        yield ("step", {"key": "photo"})
        try:
            from . import vision
            if vision.looks_like_label_request(text, st):
                lab = vision.read_label_for_chat(image_id)
                st["label"] = lab
                if lab.get("chemical"):
                    st["slots"]["chemical"] = lab["chemical"]
                    st["type"] = "dose"
                else:
                    msg = ("லேபிள் தெளிவாக இல்லை. இன்னும் தெளிவான புகைப்படம் அனுப்புங்கள், அல்லது மருந்தின் பெயரை எழுதுங்கள்." if lang == "ta"
                           else "I cannot read the label. Please send a clearer photo or type the product name.")
                    yield from emit_text(msg, speaker)
                    mid = save_msg(chat_id, "assistant", msg, lang, extra={"photo_request": True})
                    save_state(chat_id, st); yield ("photo_request", {"reason": "label"})
                    yield ("done", {"message_id": mid}); return
            else:
                st["type"] = "disease"
                diagnosis = vision.diagnose_for_chat(image_id, st["slots"].get("crop") or "paddy")
                st["diagnosis"] = diagnosis
                if diagnosis.get("retake"):
                    msg = diagnosis["retake_text"][lang]
                    yield from emit_text(msg, speaker)
                    mid = save_msg(chat_id, "assistant", msg, lang, extra={"photo_request": True, "quality": diagnosis.get("quality")})
                    save_state(chat_id, st); yield ("photo_request", {"reason": "retake"})
                    yield ("done", {"message_id": mid}); return
                if diagnosis.get("final"):
                    st["slots"]["pest"] = diagnosis["final"]
                st["slots"]["symptoms"] = st["slots"].get("symptoms") or "photo"
        except Exception as e:
            log.warning("photo failed: %s", e)
    elif st.get("diagnosis") and st.get("type") == "disease":
        diagnosis = st["diagnosis"]

    infer(st)

    # ---- ask what is missing (one question at a time, max 3)
    miss = missing(st) if st.get("type") in REQUIRED else []
    if miss and st["questions"] < MAX_QUESTIONS:
        slot = miss[0]
        q = L(Q[slot], lang)
        lab = st.get("label") or {}
        if lab.get("chemical") and not st.get("label_said"):  # say what we read on the label (use the photo in the answer)
            what = " ".join(x for x in (lab.get("chemical_raw") or lab["chemical"], lab.get("strength"), lab.get("formulation")) if x)
            q = (f"லேபிளில் படித்தது: {what}. " if lang == "ta" else f"I read on the label: {what}. ") + q
            st["label_said"] = True
        st["awaiting"] = slot
        st["questions"] += 1
        opts = options_for(slot, st, lang)
        photo = slot in ("symptoms", "pest")
        yield ("question", {"text": q, "options": opts, "photo": photo, "slot": slot})
        yield from emit_text(q, speaker)
        yield from speaker.ready(wait=True)
        mid = save_msg(chat_id, "assistant", q, lang, audio=speaker.files, extra={"question": {"slot": slot, "options": opts, "photo": photo}})
        save_state(chat_id, st)
        yield ("done", {"message_id": mid})
        return
    if miss:  # questions used up: use sensible display defaults, said openly
        for k in miss:
            if k == "acres":
                st["slots"]["acres"] = 1
            elif k == "tank_l":
                st["slots"]["tank_l"] = 15
            elif k == "crop_age_days":
                st["slots"]["crop_age_days"] = None
        if [k for k in missing(st) if k not in ("crop_age_days",)]:
            msg = L(NOT_SURE, lang)
            yield from emit_text(msg, speaker)
            mid = save_msg(chat_id, "assistant", msg, lang)
            st["type"] = None; st["questions"] = 0; save_state(chat_id, st)
            yield ("done", {"message_id": mid}); return

    # ---- read-back before any dose / money answer
    if st.get("type") in READBACK_TYPES and not confirm:
        summary = readback_text(st, lang)
        yield from emit_text(summary, speaker)
        yield from speaker.ready(wait=True)
        mid = save_msg(chat_id, "assistant", summary, lang, audio=speaker.files, extra={"readback": {"summary": summary}})
        st["readback_msg"] = mid
        save_state(chat_id, st)
        yield ("readback", {"summary": summary, "message_id": mid})
        yield ("done", {"message_id": mid})
        return

    # ---- tools + answer
    typ = st.get("type") or "general"
    result, extra_steps = None, []
    try:
        if typ == "dose":
            yield ("step", {"key": "dose"}); result = answer_dose(st, lang)
        elif typ == "fertiliser":
            yield ("step", {"key": "dose"}); result = answer_fertiliser(st, lang)
        elif typ == "disease":
            yield ("step", {"key": "search"}); result = answer_disease(st, lang, diagnosis)
        elif typ == "when_to_spray":
            yield ("step", {"key": "weather"}); result = answer_spray_time(st, lang)
        elif typ == "price":
            yield ("step", {"key": "search"}); result = answer_price(st, lang)
        else:
            result, extra_steps = answer_general(st, lang, text, english_query)
            for k in extra_steps:
                yield ("step", {"key": k})
    except Exception as e:
        log.exception("tool error: %s", e)
        result = None

    if not result:
        msg = L(NOT_SURE, lang)
        yield from emit_text(msg, speaker)
        yield from speaker.ready(wait=True)
        mid = save_msg(chat_id, "assistant", msg, lang, audio=speaker.files, extra={"not_sure": True})
        st["type"] = None; st["questions"] = 0; st["slots"] = {}
        save_state(chat_id, st)
        yield ("done", {"message_id": mid})
        return

    facts, rules, fallback, extra, sources = result
    if extra.get("dose_cards"):
        yield ("dose", {"cards": extra["dose_cards"]})
    if diagnosis and diagnosis.get("matches"):
        yield ("matches", {"photos": diagnosis["matches"], "final": diagnosis.get("final"), "seen": diagnosis.get("seen")})
    tail = extra.pop("tail", "") if isinstance(extra, dict) else ""
    if extra.get("template_only"):
        yield from emit_text(fallback, speaker)
        final_text = fallback
        extra = {k: v for k, v in extra.items() if k != "template_only"}
    else:
        final_text = None
    user_texts = [m["content"] for m in history(chat_id, 8) if m["role"] == "user"]
    allowed = guards.allowed_numbers(facts, user_texts)
    msgs = [{"role": "system", "content": system_prompt(lang, rules, typ in ("dose", "disease", "general"))},
            {"role": "user", "content": f"FACTS (JSON):\n{json.dumps(facts, ensure_ascii=False, default=str)[:6000]}\n\nFarmer's question: {text or '(see earlier)'}"}]
    if final_text is None:
        gen = guarded_stream(msgs, allowed, speaker, fallback)
        try:
            while True:
                ev = next(gen)
                yield ev
        except StopIteration as stop:
            final_text = stop.value or ""
    if tail:
        yield from emit_text(tail, speaker)
        final_text = (final_text + " " + tail).strip()
    yield from speaker.ready(wait=True)
    dedup = []
    for s_ in sources:
        if s_ and s_.get("url") and s_["url"] not in [d["url"] for d in dedup]:
            dedup.append(s_)
    if extra.get("dose_offer"):
        yield ("dose_offer", extra["dose_offer"])
    yield ("sources", {"sources": dedup})
    extra_save = {k: v for k, v in extra.items() if v}
    if diagnosis:
        extra_save["diagnosis"] = {k: diagnosis.get(k) for k in ("final", "matches", "seen", "candidates")}
    mid = save_msg(chat_id, "assistant", final_text, lang, audio=speaker.files, sources=dedup, extra=extra_save)
    # finished one question: keep crop (and place) for the next one
    st = {**st, "last_type": typ, "type": None, "questions": 0, "awaiting": None, "slots": {k: st["slots"].get(k) for k in ("crop", "place", "acres", "tank_l") if st["slots"].get(k)}}
    st.pop("diagnosis", None)
    save_state(chat_id, st)
    yield ("done", {"message_id": mid, "audio": [f"/api/audio/{f}" for f in speaker.files]})
